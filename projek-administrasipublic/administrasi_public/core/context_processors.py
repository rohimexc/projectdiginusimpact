from django.utils import timezone
from .models import Pengunjung, PengunjungTotal, SiteSetting


def get_client_ip(request):
    """Mendapatkan alamat IP asli pengunjung meskipun berada di balik proxy / load balancer"""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip


def statistik_pengunjung(request):
    """
    Context processor otomatis untuk:
    1. Mencatat kunjungan pengunjung ke database setiap kali halaman dimuat / direfresh.
    2. Menyediakan variabel 'pengunjung_hari_ini' dan 'pengunjung_total' ke seluruh template secara global.
    """
    today = timezone.localdate()
    path = request.path_info or ''

    # Abaikan request internal / aset
    is_asset_or_admin = any(
        path.startswith(prefix) for prefix in (
            '/admin/', '/dashboard/', '/static/', '/media/', '/ckeditor5/', '/favicon.ico'
        )
    )

    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    if not is_asset_or_admin and request.method == 'GET' and not is_ajax:
        # Pastikan hanya tercatat 1 kali per HTTP request cycle
        if not getattr(request, '_pengunjung_recorded', False):
            request._pengunjung_recorded = True
            try:
                session_key = None
                if hasattr(request, 'session'):
                    if not request.session.session_key:
                        try:
                            request.session.save()
                        except Exception:
                            pass
                    session_key = request.session.session_key

                ip = get_client_ip(request)
                ua = request.META.get('HTTP_USER_AGENT', '')[:250]

                # Catat setiap refresh / kunjungan baru ke database
                Pengunjung.objects.create(
                    ip_address=ip,
                    session_key=session_key,
                    user_agent=ua,
                    path=path[:250],
                    tanggal=today
                )
            except Exception:
                pass

    # Hitung total kunjungan dan pengunjung hari ini (langsung mengikutsertakan kunjungan saat ini)
    try:
        config = PengunjungTotal.objects.first()
        base_total = config.total_awal if config else 6320
        base_today = config.hari_ini_awal if config else 24

        total_db = Pengunjung.objects.count()
        today_db = Pengunjung.objects.filter(tanggal=today).count()

        total_pengunjung = base_total + total_db
        hari_ini_pengunjung = base_today + today_db
    except Exception:
        total_pengunjung = 6320
        hari_ini_pengunjung = 24

    return {
        'pengunjung_hari_ini': f"{hari_ini_pengunjung:04d}",
        'pengunjung_total': f"{total_pengunjung:06d}",
    }


def site_settings_processor(request):
    """
    Context processor global untuk menyediakan:
    - site_settings: Objek konfigurasi tunggal SiteSetting (identitas, logo, kontak, whatsapp)
    - social_medias: Daftar akun sosial media resmi yang aktif dan terisi URL-nya
    - quick_links: Daftar tautan cepat yang aktif (Layanan & Portal kampus)
    """
    try:
        settings_obj = SiteSetting.get_settings()
        socials_qs = (
            settings_obj.social_medias.filter(is_active=True)
            .exclude(url__isnull=True)
            .exclude(url='')
            .order_by('order', 'id')
        )
        socials = [sm for sm in socials_qs if (sm.url or '').strip()]
        links = list(
            settings_obj.quick_links.filter(is_active=True)
            .order_by('order', 'id')
        )
        return {
            'site_settings': settings_obj,
            'social_medias': socials,
            'quick_links': links,
        }
    except Exception:
        return {
            'site_settings': None,
            'social_medias': [],
            'quick_links': [],
        }

