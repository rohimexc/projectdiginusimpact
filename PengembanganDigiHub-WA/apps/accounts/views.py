import random
import secrets
import time
from urllib.parse import urlencode
import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import AdminUserQuotaForm, LoginForm, ProfileUpdateForm, RegisterForm
from .models import User
from .services import (
    get_onboarding_checklist,
    get_quota_summary,
    register_client_account,
    update_user_quota_and_role,
)


def landing_view(request):
    """Public landing page showcasing DigiHub WA features, tools, and API integration."""
    return render(request, "accounts/landing.html")


CAPTCHA_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ"


def _set_new_captcha(request) -> str:
    code = "".join(random.choices(CAPTCHA_CHARS, k=5))
    request.session["login_captcha"] = code
    return code


def login_captcha_view(request):
    """Generate a 5-letter SVG CAPTCHA image stored in the user's session."""
    code = _set_new_captcha(request)
    colors = ["#142b50", "#1454e9", "#0a829e", "#059669", "#1e3b6b"]
    letters_svg = []
    for idx, ch in enumerate(code):
        x = 18 + idx * 24
        y = random.randint(25, 31)
        rot = random.randint(-14, 14)
        col = colors[idx % len(colors)]
        letters_svg.append(
            f'<text x="{x}" y="{y}" fill="{col}" font-family="JetBrains Mono, monospace" '
            f'font-size="20" font-weight="700" transform="rotate({rot} {x} {y})">{ch}</text>'
        )

    line_y1 = random.randint(10, 32)
    line_y2 = random.randint(10, 32)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="142" height="42" viewBox="0 0 142 42">'
        '<rect width="142" height="42" rx="8" fill="#f0f7fc"/>'
        f'<line x1="8" y1="{line_y1}" x2="134" y2="{line_y2}" stroke="#8faad0" stroke-width="1.2"/>'
        + "".join(letters_svg)
        + "</svg>"
    )
    resp = HttpResponse(svg, content_type="image/svg+xml")
    resp["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp


def login_view(request):
    """Authenticate user (by username or email) with 5-letter CAPTCHA verification."""
    if request.user.is_authenticated:
        return redirect("devices:list")

    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST":
        captcha_input = request.POST.get("captcha", "").strip().upper()
        expected_captcha = request.session.get("login_captcha", "").upper()

        if not expected_captcha or captcha_input != expected_captcha:
            messages.error(request, "Kode verifikasi (CAPTCHA) tidak sesuai.")
            _set_new_captcha(request)
            return render(request, "accounts/login.html", {"form": form})

        identifier = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=identifier, password=password)

        # Fallback: allow login by email
        if user is None and "@" in identifier:
            matched = User.objects.filter(email__iexact=identifier).first()
            if matched:
                user = authenticate(request, username=matched.username, password=password)

        if user is not None:
            if not user.is_account_active:
                messages.error(
                    request,
                    "Akun Anda sedang dinonaktifkan oleh Admin. Silakan hubungi tim Diginus.",
                )
            else:
                request.session.pop("login_captcha", None)
                login(request, user)
                messages.success(request, f"Selamat datang kembali, {user.username}!")
                return redirect("devices:list")
        else:
            messages.error(request, "Username atau password tidak sesuai.")
            _set_new_captcha(request)

    return render(request, "accounts/login.html", {"form": form})


def _normalize_phone(raw: str) -> str:
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    return digits


def _find_user_by_phone(phone: str):
    """Find an active user matching the normalized WA number."""
    alt_local = "0" + phone[2:] if phone.startswith("62") else phone
    candidates = {phone, alt_local}
    user = User.objects.filter(company_name__in=candidates, is_active=True).first()
    if user:
        return user
    user = User.objects.filter(username__in=candidates, is_active=True).first()
    if user:
        return user
    from apps.devices.models import WhatsAppDevice

    dev = WhatsAppDevice.objects.select_related("user").filter(phone_number__in=candidates).first()
    return dev.user if dev else None


def wa_otp_login_view(request):
    """Quick login via 6-digit WhatsApp OTP sent through a connected WA device."""
    if request.user.is_authenticated:
        return redirect("devices:list")

    step = request.session.get("wa_otp_step", "phone")

    if request.method == "POST":
        action = request.POST.get("action", "send_otp")

        if action == "reset":
            for k in ("wa_otp_code", "wa_otp_user_id", "wa_otp_exp", "wa_otp_step", "wa_otp_phone"):
                request.session.pop(k, None)
            return redirect("accounts:wa_login")

        if action == "send_otp":
            phone = _normalize_phone(request.POST.get("phone", ""))
            if len(phone) < 8:
                messages.error(request, "Masukkan nomor WhatsApp yang valid (contoh: 081234567890).")
                return redirect("accounts:wa_login")

            user = _find_user_by_phone(phone)
            if not user:
                messages.error(
                    request,
                    "Nomor WhatsApp tersebut belum terdaftar pada akun mana pun. Silakan daftar terlebih dahulu.",
                )
                return redirect("accounts:wa_login")
            if not user.is_account_active:
                messages.error(request, "Akun Anda sedang dinonaktifkan oleh Admin.")
                return redirect("accounts:wa_login")

            from apps.devices.models import WhatsAppDevice

            sender_dev = WhatsAppDevice.objects.filter(status=WhatsAppDevice.Status.CONNECTED).first()
            if not sender_dev:
                messages.error(
                    request,
                    "Belum ada perangkat WhatsApp yang terhubung di sistem untuk mengirim kode OTP.",
                )
                return redirect("accounts:wa_login")

            otp_code = f"{random.randint(100000, 999999)}"
            try:
                resp = requests.post(
                    f"{settings.WA_ENGINE_URL.rstrip('/')}/messages/send",
                    json={
                        "device_id": sender_dev.device_id,
                        "to": phone,
                        "type": "text",
                        "message": f"*DigiHub WA — Kode OTP Login*\n\nKode verifikasi Anda: *{otp_code}*\nBerlaku 5 menit. Jangan bagikan kode ini kepada siapa pun.",
                    },
                    headers={
                        "X-Internal-Secret": settings.WA_ENGINE_SHARED_SECRET,
                        "Content-Type": "application/json",
                    },
                    timeout=10,
                )
                data = resp.json()
            except Exception:
                data = {"ok": False}

            if not data.get("ok"):
                messages.error(request, "Gagal mengirim kode OTP ke WhatsApp. Pastikan WA Engine aktif.")
                return redirect("accounts:wa_login")

            request.session["wa_otp_code"] = otp_code
            request.session["wa_otp_user_id"] = user.pk
            request.session["wa_otp_exp"] = time.time() + 300
            request.session["wa_otp_phone"] = phone
            request.session["wa_otp_step"] = "verify"
            messages.success(request, f"Kode OTP 6 digit telah dikirim ke WhatsApp {phone}.")
            return redirect("accounts:wa_login")

        if action == "verify_otp":
            entered = request.POST.get("otp_code", "").strip()
            expected = request.session.get("wa_otp_code", "")
            exp = request.session.get("wa_otp_exp", 0)
            uid = request.session.get("wa_otp_user_id")

            if not expected or time.time() > exp:
                messages.error(request, "Kode OTP sudah kedaluwarsa. Silakan minta ulang.")
                request.session["wa_otp_step"] = "phone"
                return redirect("accounts:wa_login")

            if entered != expected:
                messages.error(request, "Kode OTP tidak sesuai.")
                return redirect("accounts:wa_login")

            user = User.objects.filter(pk=uid, is_active=True, is_account_active=True).first()
            if not user:
                messages.error(request, "Akun tidak ditemukan atau tidak aktif.")
                return redirect("accounts:login")

            for k in ("wa_otp_code", "wa_otp_user_id", "wa_otp_exp", "wa_otp_step", "wa_otp_phone"):
                request.session.pop(k, None)
            login(request, user)
            messages.success(request, f"Selamat datang kembali, {user.username}!")
            return redirect("devices:list")

    return render(
        request,
        "accounts/wa_login.html",
        {
            "step": step,
            "wa_phone": request.session.get("wa_otp_phone", ""),
        },
    )


def google_login_view(request):
    """Redirect user to Google OAuth 2.0 consent screen when configured in .env."""
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        messages.info(
            request,
            "Login Google belum dikonfigurasi. Isi GOOGLE_CLIENT_ID dan GOOGLE_CLIENT_SECRET di file .env.",
        )
        return redirect("accounts:login")

    state = secrets.token_urlsafe(24)
    request.session["google_oauth_state"] = state
    redirect_uri = request.build_absolute_uri(reverse("accounts:google_callback"))
    params = urlencode(
        {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
    )
    return redirect(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


def google_callback_view(request):
    """Handle Google OAuth 2.0 callback, find/create Client user, and log in."""
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        return redirect("accounts:login")

    state = request.GET.get("state", "")
    expected_state = request.session.pop("google_oauth_state", "")
    code = request.GET.get("code", "")
    if not state or state != expected_state or not code:
        messages.error(request, "Sesi login Google tidak valid atau dibatalkan.")
        return redirect("accounts:login")

    redirect_uri = request.build_absolute_uri(reverse("accounts:google_callback"))
    try:
        token_resp = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=10,
        ).json()
        access_token = token_resp.get("access_token")
        if not access_token:
            raise ValueError("Missing access_token")

        userinfo = requests.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        ).json()
    except Exception:
        messages.error(request, "Gagal memverifikasi akun Google. Silakan coba lagi.")
        return redirect("accounts:login")

    email = (userinfo.get("email") or "").strip().lower()
    if not email:
        messages.error(request, "Email Google tidak tersedia.")
        return redirect("accounts:login")

    user = User.objects.filter(email__iexact=email).first()
    if not user:
        base_username = email.split("@")[0][:24]
        username = base_username
        while User.objects.filter(username=username).exists():
            username = f"{base_username}_{random.randint(100, 999)}"
        user = User.objects.create_user(
            username=username,
            email=email,
            first_name=(userinfo.get("name") or "")[:120],
            password=secrets.token_urlsafe(24),
        )
        register_client_account(user)

    if not user.is_account_active:
        messages.error(request, "Akun Anda sedang dinonaktifkan oleh Admin.")
        return redirect("accounts:login")

    login(request, user)
    messages.success(request, f"Berhasil masuk dengan Google ({email}).")
    return redirect("devices:list")


def register_view(request):
    """Register a new Client account with default multi-tenant quota."""
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        register_client_account(user, company_name=form.cleaned_data.get("company_name", ""))
        login(request, user)
        messages.success(
            request,
            "Akun berhasil dibuat! Ikuti checklist onboarding untuk mulai menggunakan DigiHub WA.",
        )
        return redirect("accounts:dashboard")

    return render(request, "accounts/register.html", {"form": form})


@require_POST
@login_required
def logout_view(request):
    """Log out the current user via POST for CSRF safety."""
    logout(request)
    messages.success(request, "Anda telah keluar dari DigiHub WA.")
    return redirect("accounts:login")


@login_required
def dashboard_view(request):
    """Main dashboard showing hero summary, KPI cards, onboarding checklist, and quota bar."""
    quota = get_quota_summary(request.user)
    onboarding = get_onboarding_checklist(request.user)

    device_count = request.user.wa_devices.count() if hasattr(request.user, "wa_devices") else 0
    pending_queue = 0
    outbound_count = 0
    inbound_count = 0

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
        "accounts/dashboard.html",
        {
            "page_title": "Dashboard",
            "quota": quota,
            "onboarding": onboarding,
            "device_count": device_count,
            "pending_queue": pending_queue,
            "outbound_count": outbound_count,
            "inbound_count": inbound_count,
        },
    )


@login_required
def profile_view(request):
    """Allow authenticated user to view quota details and update profile info."""
    form = ProfileUpdateForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profil akun berhasil diperbarui.")
        return redirect("accounts:profile")

    return render(
        request,
        "accounts/profile.html",
        {
            "page_title": "Profil & Kuota",
            "form": form,
            "quota": get_quota_summary(request.user),
        },
    )


@login_required
def user_list_view(request):
    """Admin-only view to list all registered accounts and their quotas."""
    if not request.user.is_admin_role:
        messages.error(request, "Anda tidak memiliki izin untuk mengakses halaman manajemen pengguna.")
        return redirect("accounts:dashboard")

    users = User.objects.all().order_by("-date_joined")
    return render(
        request,
        "accounts/user_list.html",
        {
            "page_title": "Kelola Pengguna",
            "users": users,
        },
    )


@login_required
def user_edit_view(request, user_id: int):
    """Admin-only view to update a user's role, device limit, daily quota, and status."""
    if not request.user.is_admin_role:
        messages.error(request, "Anda tidak memiliki izin untuk mengubah kuota pengguna.")
        return redirect("accounts:dashboard")

    target_user = get_object_or_404(User, pk=user_id)
    form = AdminUserQuotaForm(request.POST or None, instance=target_user)
    if request.method == "POST" and form.is_valid():
        update_user_quota_and_role(target_user, form.cleaned_data)
        messages.success(
            request,
            f"Pengaturan kuota & peran untuk {target_user.username} berhasil disimpan.",
        )
        return redirect("accounts:user_list")

    return render(
        request,
        "accounts/user_edit.html",
        {
            "page_title": f"Edit Pengguna — {target_user.username}",
            "target_user": target_user,
            "form": form,
        },
    )
