import re
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse

from core.mfa_utils import (
    generate_mfa_secret,
    generate_qr_base64,
    generate_recovery_codes,
    get_totp_uri,
    verify_and_consume_recovery_code,
    verify_totp_code,
)
from core.models import SiteSetting
from users.models import AuditLog


def _is_admin_role(user):
    role = getattr(user, 'role', '') or ''
    return user.is_superuser or user.is_staff or role.upper() in ('SUPERADMIN', 'ADMIN')


def _safe_next(request):
    from core.views import _get_safe_next_url
    return _get_safe_next_url(request, request.GET.get('next') or request.POST.get('next') or '')


def _redirect_after_mfa(request, next_url):
    if next_url:
        return redirect(next_url)
    if _is_admin_role(request.user):
        return redirect('admin_dashboard')
    return redirect('home')


def sanitize_log_text(text):
    """Menyaring kata sandi, token, API key, dan kode MFA dari teks log."""
    if not text:
        return ''
    patterns = [
        (r'(password|kata sandi|passwd|pwd)\s*[:=]\s*\S+', r'\1=[REDACTED]', re.IGNORECASE),
        (r'(api[_-]?key|token|secret|otp|mfa[_-]?code)\s*[:=]\s*\S+', r'\1=[REDACTED]', re.IGNORECASE),
        (r'AIza[0-9A-Za-z\-_]{20,}', '[REDACTED_API_KEY]', 0),
    ]
    cleaned = str(text)
    for pat, repl, flags in patterns:
        cleaned = re.sub(pat, repl, cleaned, flags=flags)
    return cleaned


@login_required
def mfa_setup(request):
    """Aktivasi MFA pertama kali: tampilkan QR dan verifikasi kode pertama."""
    user = request.user
    next_url = _safe_next(request)

    if not user.mfa_secret:
        user.mfa_secret = generate_mfa_secret()
        user.save(update_fields=['mfa_secret'])

    uri = get_totp_uri(user, user.mfa_secret)
    qr_base64 = generate_qr_base64(uri)

    if request.method == 'POST':
        code = request.POST.get('code', '').strip()
        if verify_totp_code(user.mfa_secret, code):
            plaintext_codes, hashed_codes = generate_recovery_codes(8)
            user.mfa_is_confirmed = True
            user.mfa_recovery_codes = hashed_codes
            user.save(update_fields=['mfa_is_confirmed', 'mfa_recovery_codes'])
            request.session['mfa_verified'] = True
            AuditLog.objects.create(
                user=user,
                aksi='Perubahan MFA',
                deskripsi=f"User {user.username} mengaktifkan Authenticator MFA."
            )
            return render(request, 'core/auth/mfa_recovery_codes.html', {
                'recovery_codes': plaintext_codes,
                'next_url': next_url or (reverse('admin_dashboard') if _is_admin_role(user) else reverse('home')),
            })
        messages.error(request, 'Kode Authenticator tidak valid. Pastikan waktu perangkat Anda sinkron.')

    return render(request, 'core/auth/mfa_setup.html', {
        'qr_base64': qr_base64,
        'secret_manual': user.mfa_secret,
        'next': next_url,
    })


@login_required
def mfa_verify(request):
    """Verifikasi kode Authenticator atau kode pemulihan sekali pakai."""
    user = request.user
    next_url = _safe_next(request)

    if not user.mfa_is_confirmed:
        return redirect('mfa_setup')

    if request.method == 'POST':
        code = request.POST.get('code', '').strip()
        use_recovery = request.POST.get('use_recovery') == '1'

        verified = False
        if use_recovery:
            verified = verify_and_consume_recovery_code(user, code)
            if verified:
                AuditLog.objects.create(
                    user=user,
                    aksi='Perubahan MFA',
                    deskripsi=f"User {user.username} masuk menggunakan kode pemulihan sekali pakai."
                )
        else:
            verified = verify_totp_code(user.mfa_secret, code)

        if verified:
            request.session['mfa_verified'] = True
            AuditLog.objects.create(
                user=user,
                aksi='Login Berhasil',
                deskripsi=f"User {user.username} lolos verifikasi MFA."
            )
            messages.success(request, f"Selamat datang kembali, {user.first_name or user.username}!")
            return _redirect_after_mfa(request, next_url)

        AuditLog.objects.create(
            user=user,
            aksi='Login Gagal',
            deskripsi=f"Verifikasi MFA gagal untuk user {user.username}."
        )
        messages.error(request, 'Kode verifikasi tidak valid atau sudah digunakan.')

    return render(request, 'core/auth/mfa_verify.html', {
        'next': next_url,
        'remaining_recovery': len(user.mfa_recovery_codes or []),
    })


@login_required
def admin_kelola_keamanan(request):
    """Halaman Manajemen -> Keamanan & Pemantauan Keamanan."""
    if not _is_admin_role(request.user):
        messages.error(request, 'Anda tidak memiliki hak akses ke halaman Keamanan.')
        return redirect('home')

    site_setting = SiteSetting.get_settings()

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'toggle_mfa':
            new_state = request.POST.get('mfa_enabled') == 'on'
            site_setting.mfa_enabled = new_state
            site_setting.save(update_fields=['mfa_enabled'])
            if new_state:
                request.session['mfa_verified'] = True
            AuditLog.objects.create(
                user=request.user,
                aksi='Perubahan MFA',
                deskripsi=f"Pengaturan MFA global diubah menjadi {'Aktif' if new_state else 'Nonaktif'} oleh {request.user.username}."
            )
            messages.success(request, f"MFA berhasil {'diaktifkan' if new_state else 'dinonaktifkan'}.")
            return redirect('admin_kelola_keamanan')

        elif action == 'regenerate_recovery':
            plaintext_codes, hashed_codes = generate_recovery_codes(8)
            request.user.mfa_recovery_codes = hashed_codes
            request.user.save(update_fields=['mfa_recovery_codes'])
            AuditLog.objects.create(
                user=request.user,
                aksi='Perubahan MFA',
                deskripsi=f"User {request.user.username} membuat ulang kode pemulihan MFA."
            )
            return render(request, 'core/auth/mfa_recovery_codes.html', {
                'recovery_codes': plaintext_codes,
                'next_url': reverse('admin_kelola_keamanan'),
            })

    # Pemantauan Keamanan (Filter Log)
    kategori = request.GET.get('kategori', '').strip()
    q = request.GET.get('q', '').strip()

    logs_qs = AuditLog.objects.select_related('user').all()
    if kategori == 'login_gagal':
        logs_qs = logs_qs.filter(aksi__icontains='Login Gagal')
    elif kategori == 'mfa':
        logs_qs = logs_qs.filter(aksi__icontains='MFA')
    elif kategori == 'hak_akses':
        logs_qs = logs_qs.filter(Q(aksi__icontains='Role') | Q(aksi__icontains='Hak Akses') | Q(aksi__icontains='User') | Q(aksi__icontains='Status'))
    elif kategori == 'excel':
        logs_qs = logs_qs.filter(Q(aksi__icontains='Import') | Q(aksi__icontains='Export'))

    if q:
        logs_qs = logs_qs.filter(Q(aksi__icontains=q) | Q(deskripsi__icontains=q) | Q(user__username__icontains=q))

    paginator = Paginator(logs_qs, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    for item in page_obj:
        item.deskripsi_aman = sanitize_log_text(item.deskripsi)

    return render(request, 'core/admin/kelola_keamanan.html', {
        'site_setting': site_setting,
        'page_obj': page_obj,
        'kategori': kategori,
        'q': q,
        'remaining_recovery': len(request.user.mfa_recovery_codes or []),
    })
