"""
Business logic for accounts, multi-tenant quota management, and onboarding progress.
"""
from typing import Any
from django.urls import reverse
from django.utils import timezone
from .models import User


def sync_daily_quota_if_needed(user: User) -> User:
    """Reset daily message counter when the local date has rolled over."""
    today = timezone.localdate()
    if user.quota_reset_date != today:
        user.messages_sent_today = 0
        user.quota_reset_date = today
        user.save(update_fields=["messages_sent_today", "quota_reset_date"])
    return user


def get_quota_summary(user: User) -> dict[str, Any]:
    """Return normalized daily quota metrics and warning flags for UI & checks."""
    sync_daily_quota_if_needed(user)
    daily_quota = max(user.daily_message_quota, 0)
    sent_today = user.messages_sent_today

    if daily_quota > 0:
        percent = min(round((sent_today / daily_quota) * 100), 100)
        remaining = max(daily_quota - sent_today, 0)
        is_over_limit = sent_today >= daily_quota
        is_near_limit = percent >= 80 and not is_over_limit
    else:
        percent = 100
        remaining = 0
        is_over_limit = True
        is_near_limit = False

    return {
        "sent_today": sent_today,
        "daily_quota": daily_quota,
        "remaining": remaining,
        "percent": percent,
        "is_near_limit": is_near_limit,
        "is_over_limit": is_over_limit,
        "max_devices": user.max_devices,
        "is_account_active": user.is_account_active,
    }


def get_onboarding_checklist(user: User) -> dict[str, Any]:
    """
    Build the 4-step new-user onboarding checklist for the dashboard.
    Safely checks downstream apps (devices, contacts, messaging, api) as they are added.
    """
    has_device = False
    has_contact = user.has_added_contact
    has_test_message = user.has_sent_test_message or user.messages_sent_today > 0
    has_api_or_webhook = bool(user.webhook_url)

    # Check related managers only when their apps are installed in later phases
    if hasattr(user, "wa_devices"):
        has_device = user.wa_devices.filter(status="connected").exists()
    if hasattr(user, "contacts"):
        has_contact = has_contact or user.contacts.exists()
    if hasattr(user, "api_logs"):
        has_test_message = has_test_message or user.api_logs.filter(status="success").exists()

    steps = [
        {
            "number": 1,
            "title": "Hubungkan Perangkat WhatsApp",
            "description": "Scan QR Code atau masukkan Pairing Code untuk menghubungkan nomor WA.",
            "done": has_device,
            "available": hasattr(user, "wa_devices"),
            "cta_label": "Hubungkan WA",
            "cta_url": reverse("devices:list"),
        },
        {
            "number": 2,
            "title": "Tambah Kontak Pertama",
            "description": "Simpan kontak manual atau import file CSV pelanggan Anda.",
            "done": has_contact,
            "available": True,
            "cta_label": "Kelola Kontak",
            "cta_url": reverse("contacts:index"),
        },
        {
            "number": 3,
            "title": "Kirim Pesan Uji Coba",
            "description": "Uji pengiriman pesan melalui Live Chat, Broadcast, atau API Playground.",
            "done": has_test_message,
            "available": True,
            "cta_label": "Uji Kirim",
            "cta_url": reverse("api:index"),
        },
        {
            "number": 4,
            "title": "Atur API Key & Webhook DigiPost AI",
            "description": "Salin API Key dan pasang URL Webhook untuk integrasi otomatis.",
            "done": has_api_or_webhook,
            "available": True,
            "cta_label": "Atur Integrasi",
            "cta_url": reverse("api:index"),
        },
    ]

    completed_count = sum(1 for step in steps if step["done"])
    return {
        "steps": steps,
        "completed_count": completed_count,
        "total_count": len(steps),
        "percent": round((completed_count / len(steps)) * 100),
    }


def register_client_account(user: User, company_name: str = "") -> User:
    """Apply default Client role and starter quota upon self-registration."""
    user.role = User.Role.CLIENT
    user.company_name = company_name.strip()
    user.max_devices = 2
    user.daily_message_quota = 500
    user.is_account_active = True
    user.save()
    return user


def update_user_quota_and_role(target_user: User, data: dict[str, Any]) -> User:
    """Update role, device limit, daily quota, and active status by an Admin."""
    target_user.role = data["role"]
    target_user.company_name = data.get("company_name", "").strip()
    target_user.max_devices = data["max_devices"]
    target_user.daily_message_quota = data["daily_message_quota"]
    target_user.is_account_active = data["is_account_active"]
    target_user.save(
        update_fields=[
            "role",
            "company_name",
            "max_devices",
            "daily_message_quota",
            "is_account_active",
        ]
    )
    return target_user
