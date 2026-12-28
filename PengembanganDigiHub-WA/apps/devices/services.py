"""
Business logic & HTTP client for communicating with Node.js wa_engine microservice.
"""
from typing import Any
import requests
from django.conf import settings
from django.utils import timezone
from .models import WhatsAppDevice

ENGINE_OFFLINE_MSG = "Engine WhatsApp belum berjalan, pastikan server Node.js aktif."


def _engine_headers() -> dict[str, str]:
    return {
        "X-Internal-Secret": settings.WA_ENGINE_SHARED_SECRET,
        "Content-Type": "application/json",
    }


def _engine_url(path: str) -> str:
    base = settings.WA_ENGINE_URL.rstrip("/")
    return f"{base}{path}"


def can_add_device(user) -> bool:
    """Enforce multi-tenant device quota per user."""
    return user.wa_devices.count() < user.max_devices


def start_device_session(
    device: WhatsAppDevice,
    method: str = "qr",
    phone_number: str = "",
) -> dict[str, Any]:
    """Request wa_engine to initialize QR or Pairing Code session for a device."""
    try:
        resp = requests.post(
            _engine_url("/sessions/start"),
            json={
                "device_id": device.device_id,
                "method": method,
                "phone_number": phone_number,
            },
            headers=_engine_headers(),
            timeout=10,
        )
        data = resp.json()
    except requests.RequestException:
        return {"ok": False, "error": ENGINE_OFFLINE_MSG}
    except ValueError:
        return {"ok": False, "error": "Respon tidak valid dari Engine WhatsApp."}

    if not resp.ok or not data.get("ok"):
        return {
            "ok": False,
            "error": data.get("error", "Gagal memulai sesi WhatsApp."),
        }

    new_status = data.get("status", WhatsAppDevice.Status.CONNECTING)
    if new_status in dict(WhatsAppDevice.Status.choices):
        device.status = new_status
    if data.get("phone_number"):
        device.phone_number = data["phone_number"]
    if new_status == WhatsAppDevice.Status.CONNECTED:
        device.last_seen = timezone.now()
    device.save(update_fields=["status", "phone_number", "last_seen"])
    return data


def get_device_status(device: WhatsAppDevice) -> dict[str, Any]:
    """Poll real-time device status, QR code, or pairing code from wa_engine."""
    try:
        resp = requests.get(
            _engine_url(f"/sessions/{device.device_id}/status"),
            headers=_engine_headers(),
            timeout=6,
        )
        data = resp.json()
    except requests.RequestException:
        return {
            "ok": False,
            "status": device.status,
            "error": ENGINE_OFFLINE_MSG,
        }
    except ValueError:
        return {
            "ok": False,
            "status": device.status,
            "error": "Respon status tidak valid dari Engine WhatsApp.",
        }

    engine_status = data.get("status", WhatsAppDevice.Status.DISCONNECTED)
    if engine_status in dict(WhatsAppDevice.Status.choices):
        device.status = engine_status
    if data.get("phone_number"):
        device.phone_number = data["phone_number"]
    if engine_status == WhatsAppDevice.Status.CONNECTED:
        device.last_seen = timezone.now()
    device.save(update_fields=["status", "phone_number", "last_seen"])
    return data


def disconnect_device(device: WhatsAppDevice) -> dict[str, Any]:
    """Safely log out and clear session files for a device on wa_engine."""
    try:
        resp = requests.post(
            _engine_url(f"/sessions/{device.device_id}/logout"),
            headers=_engine_headers(),
            timeout=8,
        )
        data = resp.json()
    except requests.RequestException:
        device.status = WhatsAppDevice.Status.DISCONNECTED
        device.save(update_fields=["status"])
        return {"ok": False, "error": ENGINE_OFFLINE_MSG}
    except ValueError:
        data = {"ok": True}

    device.status = WhatsAppDevice.Status.DISCONNECTED
    device.save(update_fields=["status"])
    return data


def delete_device(device: WhatsAppDevice) -> None:
    """Disconnect active WA session (if engine is running) then delete DB record."""
    disconnect_device(device)
    device.delete()
