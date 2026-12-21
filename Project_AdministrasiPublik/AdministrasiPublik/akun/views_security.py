"""Views untuk Autentikasi Multifaktor (MFA), Pengaturan Keamanan, dan Pemantauan Keamanan."""
from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .mfa import (
    build_provisioning_uri,
    consume_recovery_code,
    generate_qr_data_uri,
    generate_recovery_codes,
    get_or_create_mfa_device,
    get_plain_totp_secret,
    is_mfa_enforced,
    verify_totp_code,
)
from .models import SecurityEvent, SecuritySettings, UserMFADevice, UserRecoveryCode
from .security import log_security_event, safe_next_url, staff_admin_required, superuser_required


def _post_mfa_target(request):
    raw_next = request.POST.get("next") or request.GET.get("next") or request.session.pop("mfa_next_url", "")
    fallback = reverse("landing:dashboard_admin")
    if not raw_next or raw_next in ("/", ""):
        return fallback
    return safe_next_url(request, raw_next, fallback)


@staff_admin_required
def mfa_setup_view(request):
    """Aktivasi Authenticator TOTP pertama kali dengan QR code dan verifikasi kode awal."""
    device = get_or_create_mfa_device(request.user)
    if device.is_verified and request.session.get("mfa_verified", False) and request.GET.get("reconfigure") != "1":
        return redirect("landing:keamanan")

    secret = get_plain_totp_secret(device)
    uri = build_provisioning_uri(request.user, secret)
    qr_data_uri = generate_qr_data_uri(uri)
    raw_next = request.GET.get("next") or request.POST.get("next") or request.session.get("mfa_next_url", "")

    if request.method == "POST":
        otp_code = (request.POST.get("otp_code") or "").strip()
        if verify_totp_code(secret, otp_code):
            device.is_verified = True
            device.activated_at = timezone.now()
            device.last_used_at = timezone.now()
            device.save(update_fields=["is_verified", "activated_at", "last_used_at", "updated_at"])

            request.session["mfa_verified"] = True
            recovery_codes = generate_recovery_codes(request.user, count=8)
            log_security_event(
                request,
                event_type="mfa_enrolled",
                summary=f"Perangkat Authenticator MFA diaktifkan oleh '{request.user.username}'",
                severity="info",
                actor=request.user,
                target_username=request.user.username,
            )
            messages.success(request, "Authenticator berhasil dihubungkan! Simpan 8 kode pemulihan sekali pakai di bawah ini.")
            return render(
                request,
                "landing/Login/mfa_recovery_codes.html",
                {
                    "recovery_codes": recovery_codes,
                    "next_url": _post_mfa_target(request),
                    "is_initial_setup": True,
                },
            )
        log_security_event(
            request,
            event_type="mfa_failed",
            summary=f"Verifikasi kode aktivasi MFA gagal oleh '{request.user.username}'",
            severity="warning",
            actor=request.user,
            target_username=request.user.username,
        )
        messages.error(request, "Kode Authenticator tidak valid atau sudah kedaluwarsa. Pastikan waktu perangkat Anda sinkron.")

    return render(
        request,
        "landing/Login/mfa_setup.html",
        {
            "qr_data_uri": qr_data_uri,
            "manual_secret": secret,
            "next_url": raw_next,
            "is_reconfigure": device.is_verified,
        },
    )


@staff_admin_required
def mfa_verify_view(request):
    """Verifikasi kode Authenticator TOTP atau kode pemulihan sekali pakai."""
    if not is_mfa_enforced():
        request.session["mfa_verified"] = True
        return redirect(_post_mfa_target(request))

    device = UserMFADevice.objects.filter(user=request.user).first()
    if not device or not device.is_verified:
        return redirect("landing:mfa_setup")

    raw_next = request.GET.get("next") or request.POST.get("next") or request.session.get("mfa_next_url", "")
    unused_recovery_count = UserRecoveryCode.objects.filter(user=request.user, used_at__isnull=True).count()

    if request.method == "POST":
        mode = request.POST.get("mode", "totp")
        code_input = (request.POST.get("code") or "").strip()

        if mode == "recovery":
            if consume_recovery_code(request.user, code_input):
                request.session["mfa_verified"] = True
                device.last_used_at = timezone.now()
                device.save(update_fields=["last_used_at", "updated_at"])
                log_security_event(
                    request,
                    event_type="mfa_recovery_used",
                    summary=f"Login MFA memakai kode pemulihan sekali pakai oleh '{request.user.username}'",
                    severity="warning",
                    actor=request.user,
                    target_username=request.user.username,
                )
                messages.warning(request, "Verifikasi berhasil menggunakan kode pemulihan sekali pakai. Kode tersebut tidak dapat dipakai lagi.")
                return redirect(_post_mfa_target(request))
            log_security_event(
                request,
                event_type="mfa_failed",
                summary=f"Percobaan kode pemulihan MFA gagal oleh '{request.user.username}'",
                severity="warning",
                actor=request.user,
                target_username=request.user.username,
            )
            messages.error(request, "Kode pemulihan tidak valid atau sudah pernah digunakan.")
        else:
            secret = get_plain_totp_secret(device)
            if verify_totp_code(secret, code_input):
                request.session["mfa_verified"] = True
                device.last_used_at = timezone.now()
                device.save(update_fields=["last_used_at", "updated_at"])
                log_security_event(
                    request,
                    event_type="mfa_verified",
                    summary=f"Verifikasi MFA berhasil oleh '{request.user.username}'",
                    severity="info",
                    actor=request.user,
                    target_username=request.user.username,
                )
                messages.success(request, "Verifikasi Authenticator berhasil.")
                return redirect(_post_mfa_target(request))
            log_security_event(
                request,
                event_type="mfa_failed",
                summary=f"Kode Authenticator MFA salah oleh '{request.user.username}'",
                severity="warning",
                actor=request.user,
                target_username=request.user.username,
            )
            messages.error(request, "Kode Authenticator salah atau sudah kedaluwarsa.")

    return render(
        request,
        "landing/Login/mfa_verify.html",
        {
            "next_url": raw_next,
            "unused_recovery_count": unused_recovery_count,
        },
    )


@staff_admin_required
def keamanan_view(request):
    """Halaman Manajemen -> Keamanan: Toggle MFA global, status Authenticator, & kode pemulihan."""
    settings_obj = SecuritySettings.get_solo()
    my_device = UserMFADevice.objects.filter(user=request.user).first()
    unused_recovery_count = UserRecoveryCode.objects.filter(user=request.user, used_at__isnull=True).count()

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "toggle_global_mfa":
            if not request.user.is_superuser:
                messages.error(request, "Hanya Super Admin yang dapat mengubah status MFA global.")
                return redirect("landing:keamanan")

            new_state = request.POST.get("mfa_enabled") == "1"
            settings_obj.mfa_enabled = new_state
            settings_obj.updated_by = request.user
            settings_obj.save()

            log_security_event(
                request,
                event_type="mfa_enabled" if new_state else "mfa_disabled",
                summary=f"MFA global {'DIAKTIFKAN' if new_state else 'DINONAKTIFKAN'} oleh '{request.user.username}'",
                severity="warning" if not new_state else "info",
                actor=request.user,
            )
            if new_state:
                if not (my_device and my_device.is_verified):
                    request.session["mfa_verified"] = False
                    messages.info(request, "MFA global diaktifkan. Silakan hubungkan Authenticator Anda terlebih dahulu.")
                    return redirect("landing:mfa_setup")
                request.session["mfa_verified"] = True
                messages.success(request, "Autentikasi Multifaktor (MFA) berhasil DIAKTIFKAN untuk seluruh akses Manajemen & Django Admin.")
            else:
                request.session["mfa_verified"] = True
                messages.success(request, "Autentikasi Multifaktor (MFA) berhasil DINONAKTIFKAN.")
            return redirect("landing:keamanan")

        if action == "regenerate_recovery":
            if not (my_device and my_device.is_verified):
                messages.error(request, "Hubungkan perangkat Authenticator terlebih dahulu sebelum membuat kode pemulihan.")
                return redirect("landing:mfa_setup")
            recovery_codes = generate_recovery_codes(request.user, count=8)
            log_security_event(
                request,
                event_type="mfa_recovery_regenerated",
                summary=f"Kode pemulihan MFA dibuat ulang oleh '{request.user.username}'",
                severity="info",
                actor=request.user,
                target_username=request.user.username,
            )
            messages.success(request, "8 kode pemulihan baru berhasil dibuat. Kode lama sudah tidak berlaku.")
            return render(
                request,
                "landing/Login/mfa_recovery_codes.html",
                {
                    "recovery_codes": recovery_codes,
                    "next_url": reverse("landing:keamanan"),
                    "is_initial_setup": False,
                },
            )

        if action == "reset_device_mfa" and request.user.is_superuser:
            target_id = request.POST.get("target_user_id")
            target_user = get_object_or_404(User, pk=target_id)
            UserMFADevice.objects.filter(user=target_user).delete()
            UserRecoveryCode.objects.filter(user=target_user).delete()
            if target_user == request.user:
                request.session["mfa_verified"] = False
            log_security_event(
                request,
                event_type="role_changed",
                summary=f"Perangkat MFA akun '{target_user.username}' direset oleh '{request.user.username}'",
                severity="warning",
                actor=request.user,
                target_username=target_user.username,
            )
            messages.success(request, f"Perangkat MFA untuk akun '{target_user.username}' berhasil direset.")
            return redirect("landing:keamanan")

    staff_devices = []
    if request.user.is_superuser:
        staff_users = User.objects.filter(Q(is_superuser=True) | Q(is_staff=True)).order_by("username")
        device_map = {d.user_id: d for d in UserMFADevice.objects.filter(user__in=staff_users)}
        for u in staff_users:
            dev = device_map.get(u.id)
            staff_devices.append({
                "user": u,
                "device": dev,
                "is_verified": bool(dev and dev.is_verified),
                "last_used_at": dev.last_used_at if dev else None,
            })

    return render(
        request,
        "landing/admin/keamanan.html",
        {
            "mfa_settings": settings_obj,
            "my_device": my_device,
            "unused_recovery_count": unused_recovery_count,
            "staff_devices": staff_devices,
        },
    )


@staff_admin_required
def pemantauan_keamanan_view(request):
    """Halaman Manajemen -> Pemantauan Keamanan (role-scoped, tanpa rahasia/kredensial)."""
    events = SecurityEvent.objects.select_related("actor").all()

    # Pembatasan akses sesuai peran:
    # Super Admin melihat seluruh log; Staff Admin non-superuser hanya melihat aktivitasnya & import/export operasional.
    is_super = request.user.is_superuser
    if not is_super:
        events = events.filter(
            Q(actor=request.user)
            | Q(event_type__in=["excel_import", "excel_export"])
        )

    event_type = request.GET.get("event_type", "").strip()
    severity = request.GET.get("severity", "").strip()
    q = request.GET.get("q", "").strip()

    if event_type:
        events = events.filter(event_type=event_type)
    if severity:
        events = events.filter(severity=severity)
    if q:
        events = events.filter(
            Q(summary__icontains=q)
            | Q(target_username__icontains=q)
            | Q(actor__username__icontains=q)
            | Q(ip_address__icontains=q)
        )

    recent_events = events.order_by("-created_at", "-id")[:250]
    total_failed_logins = events.filter(event_type__in=["failed_login", "rate_limited"]).count() if is_super else 0
    total_mfa_events = events.filter(event_type__startswith="mfa_").count()
    total_excel_events = events.filter(event_type__in=["excel_import", "excel_export"]).count()

    return render(
        request,
        "landing/admin/pemantauan_keamanan.html",
        {
            "events": recent_events,
            "event_choices": SecurityEvent.EVENT_TYPES,
            "severity_choices": SecurityEvent.SEVERITY_CHOICES,
            "selected_event_type": event_type,
            "selected_severity": severity,
            "search_query": q,
            "is_super": is_super,
            "total_failed_logins": total_failed_logins,
            "total_mfa_events": total_mfa_events,
            "total_excel_events": total_excel_events,
        },
    )
