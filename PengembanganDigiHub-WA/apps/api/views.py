import json
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.accounts.models import generate_api_key, generate_webhook_secret
from apps.devices.models import WhatsAppDevice
from .forms import WebhookConfigForm
from .models import MessageLog, WebhookLog
from .services import (
    authenticate_api_key,
    process_inbound_wa_webhook,
    retry_webhook_log,
    send_dummy_webhook_test,
    send_message_via_engine,
)

ALLOWED_MESSAGE_TYPES = {"text", "image", "file", "document"}


@api_view(["POST"])
def send_message_api_view(request):
    """
    Public REST API endpoint (DigiPost AI contract):
    POST /api/v1/messages/send
    Header: Authorization: Bearer <API_KEY>
    """
    user = authenticate_api_key(request.headers.get("Authorization", ""))
    if not user:
        return Response(
            {"ok": False, "error": "API Key tidak valid atau akun sedang nonaktif."},
            status=401,
        )

    device_id = str(request.data.get("device_id", "")).strip()
    to = str(request.data.get("to", "")).strip()
    msg_type = str(request.data.get("type", "text")).strip().lower()
    message = str(request.data.get("message", ""))
    media_url = str(request.data.get("media_url", "")).strip()

    if not device_id or not to:
        return Response(
            {"ok": False, "error": "Field 'device_id' dan 'to' wajib diisi."},
            status=400,
        )

    if msg_type not in ALLOWED_MESSAGE_TYPES:
        return Response(
            {
                "ok": False,
                "error": "Tipe pesan tidak valid. Gunakan: text, image, file, atau document.",
            },
            status=400,
        )

    if msg_type in {"image", "file", "document"} and not media_url:
        return Response(
            {"ok": False, "error": f"Field 'media_url' wajib diisi untuk tipe '{msg_type}'."},
            status=400,
        )

    if msg_type == "text" and not message.strip():
        return Response(
            {"ok": False, "error": "Field 'message' wajib diisi untuk tipe 'text'."},
            status=400,
        )

    device = WhatsAppDevice.objects.filter(user=user, device_id=device_id).first()
    if not device:
        return Response(
            {
                "ok": False,
                "error": f"Perangkat '{device_id}' tidak ditemukan pada akun Anda.",
            },
            status=400,
        )

    result = send_message_via_engine(
        user=user,
        device=device,
        to=to,
        msg_type=msg_type,
        message=message,
        media_url=media_url,
    )
    http_status = result.pop("http_status", 200 if result.get("ok") else 400)
    return Response(result, status=http_status)


@csrf_exempt
@require_POST
def internal_wa_webhook_view(request):
    """
    Internal endpoint receiving incoming WhatsApp messages from Node.js wa_engine
    and forwarding them to the owner's DigiPost AI webhook_url with HMAC-SHA256.
    """
    secret = request.headers.get("X-Internal-Secret", "")
    if not secret or secret != settings.WA_ENGINE_SHARED_SECRET:
        return JsonResponse({"ok": False, "error": "Unauthorized"}, status=401)

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Invalid JSON"}, status=400)

    result = process_inbound_wa_webhook(payload)
    return JsonResponse(result, status=200 if result.get("ok") else 404)


@login_required
def api_index_view(request):
    """Main API & Webhook page with Playground, Tester/Docs, and Activity Logs."""
    active_tab = request.GET.get("tab", "playground")
    status_filter = request.GET.get("status", "all")

    webhook_form = WebhookConfigForm(request.POST or None, instance=request.user)
    if request.method == "POST":
        action = request.POST.get("action", "save_webhook")
        if action == "save_webhook" and webhook_form.is_valid():
            webhook_form.save()
            messages.success(request, "URL Webhook DigiPost AI berhasil disimpan.")
            return redirect("/api-webhook/?tab=webhook")
        if action == "regen_api_key":
            request.user.api_key = generate_api_key()
            request.user.save(update_fields=["api_key"])
            messages.success(request, "API Key baru berhasil dibuat.")
            return redirect("/api-webhook/?tab=playground")
        if action == "regen_webhook_secret":
            request.user.webhook_secret = generate_webhook_secret()
            request.user.save(update_fields=["webhook_secret"])
            messages.success(request, "Webhook Secret baru berhasil dibuat.")
            return redirect("/api-webhook/?tab=webhook")

    devices = WhatsAppDevice.objects.filter(user=request.user)
    message_logs = MessageLog.objects.filter(user=request.user).select_related("device")
    webhook_logs = WebhookLog.objects.filter(user=request.user).select_related("device")

    if status_filter == "success":
        message_logs = message_logs.filter(status=MessageLog.Status.SUCCESS)
        webhook_logs = webhook_logs.filter(is_success=True)
    elif status_filter == "failed":
        message_logs = message_logs.filter(status=MessageLog.Status.FAILED)
        webhook_logs = webhook_logs.filter(is_success=False)

    return render(
        request,
        "api/index.html",
        {
            "page_title": "API & Webhook",
            "active_tab": active_tab,
            "status_filter": status_filter,
            "webhook_form": webhook_form,
            "devices": devices,
            "message_logs": message_logs[:50],
            "webhook_logs": webhook_logs[:50],
        },
    )


@require_POST
@login_required
def playground_send_view(request):
    """Execute API Playground test send from browser and return status code + JSON."""
    try:
        body = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"http_status": 400, "body": {"ok": False, "error": "Payload JSON tidak valid."}})

    device_id = str(body.get("device_id", "")).strip()
    to = str(body.get("to", "")).strip()
    msg_type = str(body.get("type", "text")).strip().lower()
    message = str(body.get("message", ""))
    media_url = str(body.get("media_url", "")).strip()

    device = WhatsAppDevice.objects.filter(user=request.user, device_id=device_id).first()
    if not device:
        return JsonResponse(
            {
                "http_status": 400,
                "body": {"ok": False, "error": f"Perangkat '{device_id}' tidak ditemukan."},
            }
        )

    if not to:
        return JsonResponse(
            {"http_status": 400, "body": {"ok": False, "error": "Nomor tujuan wajib diisi."}}
        )

    result = send_message_via_engine(
        user=request.user,
        device=device,
        to=to,
        msg_type=msg_type,
        message=message,
        media_url=media_url,
    )
    http_status = result.pop("http_status", 200 if result.get("ok") else 400)
    return JsonResponse({"http_status": http_status, "body": result})


@require_POST
@login_required
def webhook_test_view(request):
    """Send dummy DigiPost AI webhook payload to user's configured webhook_url."""
    if not request.user.webhook_url:
        return JsonResponse(
            {"ok": False, "error": "Simpan URL Webhook DigiPost AI terlebih dahulu."}
        )
    log = send_dummy_webhook_test(request.user)
    return JsonResponse(
        {
            "ok": log.is_success,
            "response_status": log.response_status,
            "response_body": log.response_body,
            "target_url": log.target_url,
        }
    )


@require_POST
@login_required
def webhook_retry_view(request, log_id: int):
    """Retry a failed WebhookLog with 1 click."""
    old_log = get_object_or_404(WebhookLog, pk=log_id, user=request.user)
    new_log = retry_webhook_log(old_log)
    if new_log.is_success:
        messages.success(
            request,
            f"Webhook berhasil dikirim ulang (HTTP {new_log.response_status}).",
        )
    else:
        messages.error(
            request,
            f"Kirim ulang webhook gagal (HTTP {new_log.response_status}).",
        )
    return redirect("/api-webhook/?tab=logs")
