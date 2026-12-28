"""
Business logic for REST API authentication, message dispatch to wa_engine,
HMAC-SHA256 webhook signing, DigiPost AI forwarding, and activity logging.
"""
import hashlib
import hmac
import json
from typing import Any
import requests
from django.conf import settings
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import sync_daily_quota_if_needed
from apps.devices.models import WhatsAppDevice
from apps.devices.services import ENGINE_OFFLINE_MSG
from .models import MessageLog, WebhookLog


def authenticate_api_key(auth_header: str) -> User | None:
    """Validate 'Authorization: Bearer <API_KEY>' header and return active User."""
    if not auth_header:
        return None
    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    if not token:
        return None
    return User.objects.filter(api_key=token, is_account_active=True, is_active=True).first()


def sign_webhook_payload(secret: str, raw_body: bytes) -> str:
    """Compute HMAC-SHA256 hex signature for X-Digihub-Signature header."""
    return hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()


def send_message_via_engine(
    user: User,
    device: WhatsAppDevice,
    to: str,
    msg_type: str = "text",
    message: str = "",
    media_url: str = "",
) -> dict[str, Any]:
    """
    Validate daily quota, forward outbound message to Node.js wa_engine,
    record MessageLog, and update user quota/onboarding state.
    """
    sync_daily_quota_if_needed(user)
    if user.messages_sent_today >= user.daily_message_quota:
        MessageLog.objects.create(
            user=user,
            device=device,
            direction=MessageLog.Direction.OUTBOUND,
            to_or_from=to,
            msg_type=msg_type,
            message=message,
            media_url=media_url,
            status=MessageLog.Status.FAILED,
            http_status=429,
            error_detail="Kuota pesan harian telah habis.",
        )
        return {
            "ok": False,
            "http_status": 429,
            "error": "Kuota pesan harian Anda telah habis.",
        }

    engine_url = f"{settings.WA_ENGINE_URL.rstrip('/')}/messages/send"
    headers = {
        "X-Internal-Secret": settings.WA_ENGINE_SHARED_SECRET,
        "Content-Type": "application/json",
    }
    payload = {
        "device_id": device.device_id,
        "to": to,
        "type": msg_type,
        "message": message,
        "media_url": media_url,
    }

    try:
        resp = requests.post(engine_url, json=payload, headers=headers, timeout=15)
        data = resp.json()
    except requests.RequestException:
        MessageLog.objects.create(
            user=user,
            device=device,
            direction=MessageLog.Direction.OUTBOUND,
            to_or_from=to,
            msg_type=msg_type,
            message=message,
            media_url=media_url,
            status=MessageLog.Status.FAILED,
            http_status=502,
            error_detail=ENGINE_OFFLINE_MSG,
        )
        return {"ok": False, "http_status": 502, "error": ENGINE_OFFLINE_MSG}
    except ValueError:
        MessageLog.objects.create(
            user=user,
            device=device,
            direction=MessageLog.Direction.OUTBOUND,
            to_or_from=to,
            msg_type=msg_type,
            message=message,
            media_url=media_url,
            status=MessageLog.Status.FAILED,
            http_status=502,
            error_detail="Respon tidak valid dari Engine WhatsApp.",
        )
        return {
            "ok": False,
            "http_status": 502,
            "error": "Respon tidak valid dari Engine WhatsApp.",
        }

    if not resp.ok or not data.get("ok"):
        err_msg = data.get("error", "Gagal mengirim pesan, pastikan WhatsApp masih terhubung.")
        MessageLog.objects.create(
            user=user,
            device=device,
            direction=MessageLog.Direction.OUTBOUND,
            to_or_from=to,
            msg_type=msg_type,
            message=message,
            media_url=media_url,
            status=MessageLog.Status.FAILED,
            http_status=resp.status_code or 400,
            error_detail=err_msg,
        )
        return {"ok": False, "http_status": resp.status_code or 400, "error": err_msg}

    user.messages_sent_today += 1
    user.has_sent_test_message = True
    user.save(update_fields=["messages_sent_today", "has_sent_test_message"])

    MessageLog.objects.create(
        user=user,
        device=device,
        direction=MessageLog.Direction.OUTBOUND,
        to_or_from=data.get("to", to),
        msg_type=msg_type,
        message=message,
        media_url=media_url,
        status=MessageLog.Status.SUCCESS,
        http_status=200,
    )

    return {
        "ok": True,
        "http_status": 200,
        "message_id": data.get("message_id", ""),
        "device_id": device.device_id,
        "to": data.get("to", to),
        "type": msg_type,
        "status": "sent",
    }


def dispatch_webhook_to_digipost(
    user: User,
    device: WhatsAppDevice | None,
    payload: dict[str, Any],
    target_url: str | None = None,
) -> WebhookLog:
    """Send signed JSON webhook payload to DigiPost AI and record WebhookLog."""
    url = (target_url or user.webhook_url or "").strip()
    raw_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    signature = sign_webhook_payload(user.webhook_secret, raw_bytes)

    headers = {
        "Content-Type": "application/json",
        "X-Digihub-Signature": signature,
    }

    response_status = None
    response_body = ""
    is_success = False

    try:
        resp = requests.post(
            url,
            data=raw_bytes,
            headers=headers,
            timeout=settings.WEBHOOK_TIMEOUT_SECONDS,
        )
        response_status = resp.status_code
        response_body = resp.text[:1000]
        is_success = 200 <= resp.status_code < 300
    except requests.RequestException as exc:
        response_status = 0
        response_body = f"Koneksi gagal: {exc}"
        is_success = False

    return WebhookLog.objects.create(
        user=user,
        device=device,
        target_url=url,
        payload=payload,
        response_status=response_status,
        response_body=response_body,
        is_success=is_success,
    )


def process_inbound_wa_webhook(raw_payload: dict[str, Any]) -> dict[str, Any]:
    """
    Process incoming message from Node.js wa_engine, log it to MessageLog,
    and forward to the device owner's webhook_url using exact DigiPost AI contract.
    """
    device_id = str(raw_payload.get("device_id", "")).strip()
    device = WhatsAppDevice.objects.select_related("user").filter(device_id=device_id).first()
    if not device:
        return {"ok": False, "error": f"Device '{device_id}' tidak ditemukan."}

    user = device.user
    sender = str(raw_payload.get("from", ""))
    msg_type = str(raw_payload.get("type", "text"))
    text = str(raw_payload.get("text", ""))
    message_id = str(raw_payload.get("message_id", ""))
    timestamp = str(raw_payload.get("timestamp") or timezone.localtime().isoformat())

    MessageLog.objects.create(
        user=user,
        device=device,
        direction=MessageLog.Direction.INBOUND,
        to_or_from=sender,
        msg_type=msg_type,
        message=text,
        status=MessageLog.Status.SUCCESS,
        http_status=200,
        is_read=False,
    )

    outbound_payload = {
        "event": "message.received",
        "device_id": device.device_id,
        "from": sender,
        "message_id": message_id,
        "type": msg_type,
        "text": text,
        "timestamp": timestamp,
    }

    webhook_sent = False
    if user.webhook_url:
        log = dispatch_webhook_to_digipost(user, device, outbound_payload)
        webhook_sent = log.is_success

    auto_replied = False
    if msg_type == "text" and text:
        from apps.messaging.services import handle_auto_reply_for_inbound

        auto_replied = handle_auto_reply_for_inbound(user, device, sender, text)

    return {"ok": True, "webhook_forwarded": webhook_sent, "auto_replied": auto_replied}


def send_dummy_webhook_test(user: User) -> WebhookLog | None:
    """Send a dummy DigiPost AI message.received payload to user's configured webhook_url."""
    if not user.webhook_url:
        return None
    device = user.wa_devices.first()
    payload = {
        "event": "message.received",
        "device_id": device.device_id if device else "diginus-bot-01",
        "from": "6281234567890",
        "message_id": f"WA_TEST_{int(timezone.now().timestamp())}",
        "type": "text",
        "text": "Revisi caption dibuat lebih santai dan singkat (Uji Coba Webhook)",
        "timestamp": timezone.localtime().isoformat(),
    }
    return dispatch_webhook_to_digipost(user, device, payload)


def retry_webhook_log(webhook_log: WebhookLog) -> WebhookLog:
    """Retry sending a previously failed WebhookLog."""
    return dispatch_webhook_to_digipost(
        user=webhook_log.user,
        device=webhook_log.device,
        payload=webhook_log.payload,
        target_url=webhook_log.target_url,
    )
