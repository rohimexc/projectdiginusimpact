"""Centralized security helpers: HTML sanitization, encryption at rest, access decorators, upload verification, and rate limiting."""
import base64
import hashlib
import hmac
import os
import re
import secrets
from functools import wraps
from io import BytesIO

import nh3
from PIL import Image
from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

# Allowlist HTML untuk konten CKEditor 5 agar format, gambar, tabel, dan tautan tetap terjaga tanpa celah XSS.
CKEDITOR_ALLOWED_TAGS = {
    "p", "br", "hr", "div", "span",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "strong", "b", "em", "i", "u", "s", "sub", "sup", "code", "pre",
    "blockquote", "ul", "ol", "li",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption",
    "figure", "figcaption", "img", "a",
}

CKEDITOR_ALLOWED_ATTRIBUTES = {
    "*": {"class", "id"},
    "a": {"href", "title", "target"},
    "img": {"src", "alt", "title", "width", "height"},
    "th": {"colspan", "rowspan", "scope"},
    "td": {"colspan", "rowspan"},
    "ol": {"start", "type"},
}

CKEDITOR_ALLOWED_URL_SCHEMES = {"http", "https", "mailto", "tel"}

_SENSITIVE_PATTERNS = [
    (re.compile(r"AIza[0-9A-Za-z\-_]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(password|kata_sandi|raw_password|api_key|token|secret|totp_secret|recovery_code)\s*[:=]\s*['\"]?[^\s,;'\"]+"), r"\1=[REDACTED]"),
    (re.compile(r"enc:v1:[A-Za-z0-9+/=_-]+"), "[REDACTED_SECRET]"),
]


def sanitize_html(raw_html):
    """Sanitasi konten rich text CKEditor sebelum disimpan atau ditampilkan ke publik."""
    if not raw_html:
        return ""
    return nh3.clean(
        str(raw_html),
        tags=CKEDITOR_ALLOWED_TAGS,
        attributes=CKEDITOR_ALLOWED_ATTRIBUTES,
        url_schemes=CKEDITOR_ALLOWED_URL_SCHEMES,
        link_rel="noopener noreferrer",
        strip_comments=True,
    )


def redact_sensitive_text(value):
    """Hapus kredensial, token, API key, dan kode MFA sebelum dicatat ke log."""
    if not value:
        return ""
    text = str(value)
    for pattern, replacement in _SENSITIVE_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def get_client_ip(request):
    """Ambil alamat IP klien secara aman."""
    if not request:
        return "-"
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()[:50]
    return (request.META.get("REMOTE_ADDR") or "-")[:50]


def safe_next_url(request, candidate, fallback):
    """Validasi URL redirect agar hanya mengarah ke host internal yang sah."""
    if not candidate:
        return fallback
    candidate = str(candidate).strip()
    if candidate.startswith("//") or "\\" in candidate:
        return fallback
    if url_has_allowed_host_and_scheme(
        url=candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return fallback


def is_safe_http_or_relative_url(url):
    """Pastikan tautan menu/halaman hanya memakai path relatif aman atau skema http/https."""
    if not url:
        return False
    val = str(url).strip()
    if val.startswith("/") and not val.startswith("//"):
        return True
    lower = val.lower()
    return lower.startswith("https://") or lower.startswith("http://")


def _derive_key_bytes(purpose):
    secret = settings.SECRET_KEY.encode("utf-8")
    return hashlib.sha256(secret + b":" + purpose.encode("utf-8")).digest()


def encrypt_secret(plaintext):
    """Enkripsi rahasia server (API key Gemini / TOTP secret) menggunakan kunci turunan SECRET_KEY."""
    if not plaintext:
        return ""
    if str(plaintext).startswith("enc:v1:"):
        return str(plaintext)
    raw = str(plaintext).encode("utf-8")
    nonce = secrets.token_bytes(16)
    enc_key = _derive_key_bytes("stream")
    mac_key = _derive_key_bytes("hmac")

    keystream = bytearray()
    counter = 0
    while len(keystream) < len(raw):
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        keystream.extend(block)
        counter += 1
    cipher = bytes(a ^ b for a, b in zip(raw, keystream[: len(raw)]))
    sig = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
    payload = base64.urlsafe_b64encode(nonce + sig + cipher).decode("ascii")
    return f"enc:v1:{payload}"


def decrypt_secret(token):
    """Dekripsi nilai yang disimpan oleh encrypt_secret."""
    if not token:
        return ""
    val = str(token)
    if not val.startswith("enc:v1:"):
        return val
    try:
        blob = base64.urlsafe_b64decode(val[len("enc:v1:"):].encode("ascii"))
        nonce = blob[:16]
        sig = blob[16:48]
        cipher = blob[48:]
        mac_key = _derive_key_bytes("hmac")
        expected_sig = hmac.new(mac_key, nonce + cipher, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, expected_sig):
            return ""
        enc_key = _derive_key_bytes("stream")
        keystream = bytearray()
        counter = 0
        while len(keystream) < len(cipher):
            block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
            keystream.extend(block)
            counter += 1
        plain = bytes(a ^ b for a, b in zip(cipher, keystream[: len(cipher)]))
        return plain.decode("utf-8")
    except Exception:
        return ""


def log_security_event(
    request,
    event_type,
    summary,
    severity="info",
    actor=None,
    target_username="",
    details="",
):
    """Catat peristiwa keamanan ke SecurityEvent dengan redaksi otomatis informasi sensitif."""
    try:
        from akun.models import SecurityEvent

        resolved_actor = actor
        if resolved_actor is None and request is not None and getattr(request, "user", None) and request.user.is_authenticated:
            resolved_actor = request.user

        ua = ""
        if request is not None:
            ua = (request.META.get("HTTP_USER_AGENT") or "")[:200]

        SecurityEvent.objects.create(
            event_type=event_type,
            severity=severity,
            actor=resolved_actor,
            target_username=redact_sensitive_text(target_username)[:150],
            summary=redact_sensitive_text(summary)[:255],
            details=redact_sensitive_text(details)[:2000],
            ip_address=get_client_ip(request),
            user_agent=ua,
        )
    except Exception:
        # Logging keamanan tidak boleh memutus alur aplikasi bila migrasi belum dijalankan
        pass


def validate_uploaded_image(file_obj, allowed_exts=("jpg", "jpeg", "png", "webp"), max_bytes=5 * 1024 * 1024):
    """Validasi ekstensi, ukuran, dan integritas gambar/SVG agar aman dari file palsu atau SVG XSS."""
    if not file_obj or not hasattr(file_obj, "name"):
        return
    ext = os.path.splitext(file_obj.name)[1].lstrip(".").lower()
    if ext not in [e.lower() for e in allowed_exts]:
        raise ValidationError(f"Format file '.{ext or '?'}' tidak diizinkan. Gunakan: {', '.join(allowed_exts)}.")
    if getattr(file_obj, "size", 0) > max_bytes:
        limit_mb = max_bytes / (1024 * 1024)
        raise ValidationError(f"Ukuran file melebihi batas maksimal {limit_mb:.1f} MB.")

    pos = file_obj.tell() if hasattr(file_obj, "tell") else None
    try:
        content = file_obj.read()
        if ext == "svg":
            svg_lower = content.decode("utf-8", errors="ignore").lower()
            if "<script" in svg_lower or "onload=" in svg_lower or "onerror=" in svg_lower or "javascript:" in svg_lower:
                raise ValidationError("Berkas SVG ditolak karena mengandung skrip aktif.")
        elif ext != "ico":
            img = Image.open(BytesIO(content))
            img.verify()
    except ValidationError:
        raise
    except Exception:
        raise ValidationError("Berkas gambar rusak atau tidak valid.")
    finally:
        if pos is not None and hasattr(file_obj, "seek"):
            file_obj.seek(pos)


def validate_uploaded_document(file_obj, allowed_exts=("pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "zip", "rar"), max_bytes=10 * 1024 * 1024):
    """Validasi berkas dokumen dan pastikan file .pdf benar-benar ber-header %PDF-."""
    if not file_obj or not hasattr(file_obj, "name"):
        return
    ext = os.path.splitext(file_obj.name)[1].lstrip(".").lower()
    if ext not in [e.lower() for e in allowed_exts]:
        raise ValidationError(f"Format dokumen '.{ext or '?'}' tidak diizinkan.")
    if getattr(file_obj, "size", 0) > max_bytes:
        limit_mb = max_bytes / (1024 * 1024)
        raise ValidationError(f"Ukuran dokumen melebihi batas maksimal {limit_mb:.1f} MB.")

    if ext == "pdf":
        pos = file_obj.tell() if hasattr(file_obj, "tell") else None
        try:
            header = file_obj.read(16)
            if not header.lstrip().startswith(b"%PDF-"):
                raise ValidationError("Berkas PDF tidak valid atau header tidak sesuai.")
        finally:
            if pos is not None and hasattr(file_obj, "seek"):
                file_obj.seek(pos)


def _login_rate_key(request, identifier):
    ip = get_client_ip(request)
    ident_hash = hashlib.sha256(f"{ip}:{(identifier or '').lower().strip()}".encode("utf-8")).hexdigest()[:24]
    return f"login_fail:{ident_hash}"


def is_login_rate_limited(request, identifier, max_attempts=5):
    """Cek apakah percobaan login melebihi ambang batas sementara."""
    key = _login_rate_key(request, identifier)
    return cache.get(key, 0) >= max_attempts


def record_failed_login(request, identifier, window_seconds=600):
    """Tambah hitungan login gagal pada cache sementara."""
    key = _login_rate_key(request, identifier)
    count = cache.get(key, 0) + 1
    cache.set(key, count, timeout=window_seconds)
    return count


def clear_login_rate_limit(request, identifier):
    """Reset hitungan login gagal setelah autentikasi berhasil."""
    cache.delete(_login_rate_key(request, identifier))


def staff_admin_required(view_func):
    """Decorator pengaman seluruh endpoint Portal Admin (wajib staff atau superuser)."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            login_url = reverse("landing:login")
            return redirect(f"{login_url}?next={request.get_full_path()}")
        if not (request.user.is_superuser or request.user.is_staff):
            log_security_event(
                request,
                event_type="security_access_denied",
                severity="warning",
                actor=request.user,
                target_username=request.user.username,
                summary=f"Akses tidak sah ditolak ke {request.path}",
            )
            messages.error(request, "Akses ditolak! Halaman ini khusus administrator.")
            return redirect("landing:landing_home")
        return view_func(request, *args, **kwargs)
    return _wrapped


def superuser_required(view_func):
    """Decorator pengaman khusus Super Admin."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            login_url = reverse("landing:login")
            return redirect(f"{login_url}?next={request.get_full_path()}")
        if not request.user.is_superuser:
            log_security_event(
                request,
                event_type="security_access_denied",
                severity="warning",
                actor=request.user,
                target_username=request.user.username,
                summary=f"Akses Super Admin ditolak ke {request.path}",
            )
            messages.error(request, "Akses ditolak! Fitur ini hanya untuk Super Admin.")
            return redirect("landing:dashboard_admin")
        return view_func(request, *args, **kwargs)
    return _wrapped
