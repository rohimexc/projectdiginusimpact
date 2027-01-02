import json
from django.conf import settings
import secrets
from django.utils.text import slugify
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .forms import DeviceCreateForm
from .models import WhatsAppDevice
from .services import (
    can_add_device,
    delete_device,
    disconnect_device,
    get_device_status,
    start_device_session,
)


@login_required
def device_list_view(request):
    """List user's WhatsApp devices (multi-tenant isolated) and handle creation."""
    devices = WhatsAppDevice.objects.filter(user=request.user)
    can_add = can_add_device(request.user)
    form = DeviceCreateForm(request.POST or None)

    if request.method == "POST":
        if not can_add:
            messages.error(
                request,
                f"Batas maksimal perangkat ({request.user.max_devices}) sudah tercapai.",
            )
            return redirect("devices:list")
        if form.is_valid():
            device = form.save(commit=False)
            device.user = request.user
            base_slug = slugify(device.label) or "device"
            candidate = base_slug[:40]
            while WhatsAppDevice.objects.filter(device_id=candidate).exists():
                candidate = f"{base_slug[:34]}-{secrets.token_hex(2)}"
            device.device_id = candidate
            device.save()
            # Langsung mulai sesi QR supaya pengguna tidak perlu klik tombol tambahan
            start_device_session(device, method="qr")
            return redirect("devices:connect", pk=device.pk)

    outbound_count = 0
    inbound_count = 0
    pending_queue = 0
    if hasattr(request.user, "api_logs"):
        outbound_count = request.user.api_logs.filter(direction="outbound", status="success").count()
        inbound_count = request.user.api_logs.filter(direction="inbound").count()
    if hasattr(request.user, "broadcast_campaigns"):
        from apps.messaging.models import BroadcastRecipient

        pending_queue = BroadcastRecipient.objects.filter(
            campaign__user=request.user,
            status=BroadcastRecipient.Status.PENDING,
        ).count()

    return render(
        request,
        "devices/device_list.html",
        {
            "page_title": "Devices",
            "devices": devices,
            "form": form,
            "can_add": can_add,
            "outbound_count": outbound_count,
            "inbound_count": inbound_count,
            "pending_queue": pending_queue,
        },
    )


@login_required
def device_connect_view(request, pk: int):
    """Connect a WhatsApp device via Scan QR Code or Pairing Code."""
    device = get_object_or_404(WhatsAppDevice, pk=pk, user=request.user)
    active_tab = "pairing" if request.GET.get("tab") == "pairing" else "qr"
    session_data = {}

    if request.method == "POST":
        method = request.POST.get("method", "qr")
        phone_number = request.POST.get("phone_number", "").strip()
        active_tab = "pairing" if method == "pairing" else "qr"
        session_data = start_device_session(device, method=active_tab, phone_number=phone_number)
        if not session_data.get("ok"):
            messages.error(request, session_data.get("error", "Gagal memulai sesi WhatsApp."))
        return redirect(f"{request.path}?tab={active_tab}")
    else:
        session_data = get_device_status(device)
        if (
            active_tab == "qr"
            and device.status != WhatsAppDevice.Status.CONNECTED
            and not session_data.get("qr_data_url")
            and not session_data.get("error")
        ):
            started = start_device_session(device, method="qr")
            if started.get("qr_data_url") or started.get("error"):
                session_data = started

    return render(
        request,
        "devices/device_connect.html",
        {
            "page_title": f"Hubungkan — {device.label}",
            "device": device,
            "active_tab": active_tab,
            "session_data": session_data,
        },
    )


@login_required
def device_status_api_view(request, pk: int):
    """JSON endpoint polled by the browser every few seconds to refresh status/QR."""
    device = get_object_or_404(WhatsAppDevice, pk=pk, user=request.user)
    data = get_device_status(device)
    data["status_label"] = device.get_status_display()
    data["phone_number"] = device.phone_number or data.get("phone_number", "")
    return JsonResponse(data)


@require_POST
@login_required
def device_disconnect_view(request, pk: int):
    """Disconnect active WhatsApp session for a device."""
    device = get_object_or_404(WhatsAppDevice, pk=pk, user=request.user)
    result = disconnect_device(device)
    if result.get("ok", True):
        messages.success(request, f"Koneksi perangkat '{device.label}' telah diputuskan.")
    else:
        messages.warning(
            request,
            f"Status perangkat diubah ke Terputus. ({result.get('error', '')})",
        )
    return redirect("devices:list")


@require_POST
@login_required
def device_delete_view(request, pk: int):
    """Disconnect and delete a WhatsApp device."""
    device = get_object_or_404(WhatsAppDevice, pk=pk, user=request.user)
    label = device.label
    delete_device(device)
    messages.success(request, f"Perangkat '{label}' berhasil dihapus.")
    return redirect("devices:list")


@csrf_exempt
@require_POST
def internal_wa_webhook_view(request):
    """
    Internal endpoint receiving incoming WhatsApp events from Node.js wa_engine.
    Will be wired to auto-reply, inbox, and DigiPost AI webhook forwarding in Tahap 3 & 4.
    """
    secret = request.headers.get("X-Internal-Secret", "")
    if not secret or secret != settings.WA_ENGINE_SHARED_SECRET:
        return JsonResponse({"ok": False, "error": "Unauthorized"}, status=401)

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Invalid JSON"}, status=400)

    return JsonResponse({"ok": True, "received_device": payload.get("device_id", "")})
