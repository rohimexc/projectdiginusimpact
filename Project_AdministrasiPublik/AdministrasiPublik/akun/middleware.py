"""Middleware penegak MFA ketika admin mengakses Manajemen atau Django Admin secara langsung."""
from urllib.parse import quote

from django.shortcuts import redirect
from django.urls import reverse

from .mfa import is_mfa_enforced
from .models import UserMFADevice


class MFAEnforcementMiddleware:
    EXEMPT_PREFIXES = (
        "/static/",
        "/media/",
        "/login/",
        "/logout/",
        "/register/",
        "/set-language/",
        "/set-theme/",
        "/admin-portal/mfa/",
        "/admin-portal/password-reset/",
        "/admin-portal/reset/",
    )

    PROTECTED_PREFIXES = (
        "/admin/",
        "/admin",
        "/dashboard-admin/",
        "/dashboard/",
        "/admin-portal/",
        "/berita/tambah/",
        "/ckeditor5/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def _is_protected_path(self, path):
        if path.startswith("/admin/") or path == "/admin":
            return True
        if path.startswith(("/dashboard-admin/", "/dashboard/", "/admin-portal/", "/berita/tambah/", "/ckeditor5/")):
            return True
        if path.startswith("/berita/") and (path.endswith("/edit/") or path.endswith("/hapus/")):
            return True
        return False

    def __call__(self, request):
        path = request.path or "/"

        if path.startswith(self.EXEMPT_PREFIXES):
            return self.get_response(request)

        user = getattr(request, "user", None)
        if user and user.is_authenticated and (user.is_staff or user.is_superuser):
            if self._is_protected_path(path) and is_mfa_enforced():
                if not request.session.get("mfa_verified", False):
                    device = UserMFADevice.objects.filter(user=user).first()
                    next_param = quote(request.get_full_path(), safe="/?=&")
                    if device and device.is_verified:
                        verify_url = reverse("landing:mfa_verify")
                        return redirect(f"{verify_url}?next={next_param}")
                    setup_url = reverse("landing:mfa_setup")
                    return redirect(f"{setup_url}?next={next_param}")

        return self.get_response(request)
