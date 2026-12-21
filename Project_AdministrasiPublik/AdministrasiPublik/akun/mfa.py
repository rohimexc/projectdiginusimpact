"""Layanan TOTP Authenticator (RFC 6238), QR Code, dan Recovery Code sekali pakai."""
import base64
import secrets
from io import BytesIO

import pyotp
import qrcode
from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from .models import SecuritySettings, UserMFADevice, UserRecoveryCode
from .security import decrypt_secret, encrypt_secret


def is_mfa_enforced():
    """Cek apakah pengaturan MFA global sedang aktif."""
    try:
        return SecuritySettings.get_solo().mfa_enabled
    except Exception:
        return False


def get_or_create_mfa_device(user):
    """Ambil atau buat perangkat TOTP user dengan secret terenkripsi."""
    device, _ = UserMFADevice.objects.get_or_create(user=user)
    if not device.secret_encrypted:
        device.secret_encrypted = encrypt_secret(pyotp.random_base32())
        device.is_verified = False
        device.save()
    return device


def get_plain_totp_secret(device):
    return decrypt_secret(device.secret_encrypted)


def build_provisioning_uri(user, secret, issuer="Portal Administrasi Publik"):
    label = user.email or user.username
    return pyotp.TOTP(secret).provisioning_uri(name=label, issuer_name=issuer)


def generate_qr_data_uri(provisioning_uri):
    """Bangun QR code PNG dalam format data URI base64."""
    qr = qrcode.QRCode(version=1, box_size=6, border=2)
    qr.add_data(provisioning_uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0b4f52", back_color="#ffffff")
    buf = BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def verify_totp_code(secret, code):
    """Verifikasi kode TOTP 6 digit (valid_window=1 untuk toleransi selisih waktu 30 detik)."""
    clean_code = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(clean_code) != 6 or not secret:
        return False
    totp = pyotp.TOTP(secret)
    return bool(totp.verify(clean_code, valid_window=1))


def normalize_recovery_code(code):
    return re_alnum(code).upper()


def re_alnum(value):
    return "".join(ch for ch in str(value or "") if ch.isalnum())


def generate_recovery_codes(user, count=8):
    """Buat ulang daftar kode pemulihan sekali pakai dan simpan versi hash di DB."""
    UserRecoveryCode.objects.filter(user=user).delete()
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    plain_codes = []
    for _ in range(count):
        part1 = "".join(secrets.choice(alphabet) for _ in range(4))
        part2 = "".join(secrets.choice(alphabet) for _ in range(4))
        formatted = f"{part1}-{part2}"
        plain_codes.append(formatted)
        UserRecoveryCode.objects.create(
            user=user,
            code_hash=make_password(normalize_recovery_code(formatted)),
        )
    return plain_codes


def consume_recovery_code(user, code_input):
    """Verifikasi dan tandai satu kode pemulihan sekali pakai sebagai sudah dipakai."""
    normalized = normalize_recovery_code(code_input)
    if len(normalized) < 6:
        return False
    unused = UserRecoveryCode.objects.filter(user=user, used_at__isnull=True)
    for item in unused:
        if check_password(normalized, item.code_hash):
            item.used_at = timezone.now()
            item.save(update_fields=["used_at"])
            return True
    return False
