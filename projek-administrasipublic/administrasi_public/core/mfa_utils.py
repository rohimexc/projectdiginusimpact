import base64
import io
import secrets
import string
import pyotp
import qrcode
from django.contrib.auth.hashers import make_password, check_password


def generate_mfa_secret():
    """Membuat secret TOTP baru."""
    return pyotp.random_base32()


def get_totp_uri(user, secret):
    """Membuat URI otpauth:// untuk aplikasi Authenticator."""
    label = user.email or user.username
    return pyotp.totp.TOTP(secret).provisioning_uri(
        name=label,
        issuer_name="Prodi Administrasi Publik UNTAD"
    )


def generate_qr_base64(uri):
    """Menghasilkan gambar QR Code dalam format base64 PNG."""
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def verify_totp_code(secret, code):
    """Memverifikasi kode 6 digit TOTP dari Authenticator."""
    if not secret or not code:
        return False
    cleaned = str(code).strip().replace(" ", "")
    if not cleaned.isdigit():
        return False
    totp = pyotp.TOTP(secret)
    return totp.verify(cleaned, valid_window=1)


def generate_recovery_codes(count=8):
    """Menghasilkan kode pemulihan sekali pakai (plaintext untuk tampil sekali, hashed untuk disimpan)."""
    alphabet = string.ascii_uppercase + string.digits
    plaintext_codes = []
    hashed_codes = []
    for _ in range(count):
        part1 = ''.join(secrets.choice(alphabet) for _ in range(4))
        part2 = ''.join(secrets.choice(alphabet) for _ in range(4))
        code = f"{part1}-{part2}"
        plaintext_codes.append(code)
        hashed_codes.append(make_password(code))
    return plaintext_codes, hashed_codes


def verify_and_consume_recovery_code(user, code):
    """Memverifikasi kode pemulihan sekali pakai dan menghapusnya setelah dipakai."""
    if not code or not user.mfa_recovery_codes:
        return False
    cleaned = str(code).strip().upper()
    remaining = []
    matched = False
    for hashed in user.mfa_recovery_codes:
        if not matched and check_password(cleaned, hashed):
            matched = True
            continue
        remaining.append(hashed)
    if matched:
        user.mfa_recovery_codes = remaining
        user.save(update_fields=['mfa_recovery_codes'])
        return True
    return False
