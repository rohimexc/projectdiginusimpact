from urllib.parse import quote
from django.shortcuts import redirect
from django.urls import reverse
from core.models import SiteSetting


class MFARequiredMiddleware:
    """
    Memastikan pengguna yang mengakses halaman Manajemen atau Django Admin
    sudah melewati verifikasi MFA jika MFA diaktifkan secara global.
    """
    PROTECTED_PREFIXES = ('/manajemen/', '/dashboard/', '/kelola/', '/admin/')
    EXEMPT_PREFIXES = ('/mfa/', '/login/', '/logout/', '/static/', '/media/')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            path = request.path
            if not any(path.startswith(p) for p in self.EXEMPT_PREFIXES):
                if any(path.startswith(p) for p in self.PROTECTED_PREFIXES):
                    try:
                        site_setting = SiteSetting.get_settings()
                        mfa_enabled = site_setting.mfa_enabled
                    except Exception:
                        mfa_enabled = False

                    if mfa_enabled and not request.session.get('mfa_verified', False):
                        next_param = quote(request.get_full_path(), safe='')
                        if not getattr(request.user, 'mfa_is_confirmed', False):
                            return redirect(f"{reverse('mfa_setup')}?next={next_param}")
                        return redirect(f"{reverse('mfa_verify')}?next={next_param}")

        return self.get_response(request)
