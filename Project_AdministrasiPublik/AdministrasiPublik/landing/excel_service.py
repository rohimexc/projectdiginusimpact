"""Layanan terpadu Unduh Template, Import (.xlsx) atomik dengan pratinjau, dan Export (.xlsx) untuk seluruh tabel Manajemen."""
from datetime import date, datetime
from io import BytesIO
import re

from django.contrib.auth.models import Group, User
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from akun.models import AuditLog as AkunAuditLog, SecurityEvent, UserProfile
from akun.security import is_safe_http_or_relative_url, log_security_event, redact_sensitive_text, sanitize_html
from cms.models import Menu, Page
from landing.models import (
    AkademikPage,
    AuditLog,
    Berita,
    Dosen,
    EventTerdekat,
    Galeri,
    GOLONGAN_PPPK_CHOICES,
    JABATAN_DOSEN_CHOICES,
    MisiItem,
    PANGKAT_GOLONGAN_PNS_CHOICES,
    TenagaPendidik,
    TentangPage,
    TujuanItem,
    VisiMisiTujuan,
)


def _safe_excel_cell(val):
    """Cegah Excel formula injection & lindungi dari data sensitif."""
    if val is None:
        return ""
    if isinstance(val, bool):
        return "Ya" if val else "Tidak"
    if isinstance(val, datetime):
        return timezone.localtime(val).strftime("%Y-%m-%d %H:%M") if timezone.is_aware(val) else val.strftime("%Y-%m-%d %H:%M")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    text = redact_sensitive_text(str(val))
    if text and text[0] in ("=", "+", "@"):
        return "'" + text
    return text


def _parse_bool(raw, default=True):
    if raw is None or str(raw).strip() == "":
        return default
    val = str(raw).strip().lower()
    if val in ("1", "true", "ya", "yes", "aktif", "y"):
        return True
    if val in ("0", "false", "tidak", "no", "nonaktif", "n"):
        return False
    raise ValueError(f"Nilai boolean tidak valid: '{raw}' (gunakan Ya/Tidak).")


def _parse_int(raw, label, default=None):
    if raw is None or str(raw).strip() == "":
        if default is not None:
            return default
        raise ValueError(f"{label} wajib berupa angka.")
    try:
        return int(float(str(raw).strip()))
    except Exception:
        raise ValueError(f"{label} harus berupa angka bulat: '{raw}'.")


def _parse_date(raw, label):
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    s = str(raw or "").strip()
    if not s:
        raise ValueError(f"{label} wajib diisi (format YYYY-MM-DD).")
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Format {label} tidak valid: '{s}' (gunakan YYYY-MM-DD).")


def _str(val):
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def _valid_digits(val, length, label):
    s = _str(val)
    if not s:
        return ""
    if not s.isdigit() or len(s) != length:
        raise ValueError(f"{label} harus tepat {length} digit angka.")
    return s


# ==========================================
# HANDLER PER ENTITAS TABEL MANAJEMEN
# ==========================================

def _qs_berita(request):
    qs = Berita.objects.all().order_by("-post_date")
    q = _str(request.GET.get("q"))
    if q:
        qs = qs.filter(Q(judul__icontains=q) | Q(slug__icontains=q) | Q(konten__icontains=q))
    return qs


def _row_berita(obj):
    return [obj.id, obj.judul, obj.slug, obj.konten, obj.post_date]


def _import_berita(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    judul = _str(row_map.get("judul"))
    slug_val = _str(row_map.get("slug"))
    konten = sanitize_html(_str(row_map.get("konten")))
    if not judul:
        raise ValueError("Judul berita wajib diisi.")
    if not konten:
        raise ValueError("Isi konten berita wajib diisi.")

    obj = None
    if pk:
        obj = Berita.objects.filter(pk=pk).first()
    if not obj and slug_val:
        obj = Berita.objects.filter(slug=slug_val).first()

    action = "update" if obj else "create"
    if not obj:
        obj = Berita(post_date=timezone.now())
    obj.judul = judul
    if slug_val:
        if not re.match(r"^[-a-z0-9_]+$", slug_val):
            raise ValueError("Slug hanya boleh huruf kecil, angka, '-' atau '_'.")
        obj.slug = slug_val
    elif not obj.slug:
        obj.slug = slugify(judul) or "berita"
    obj.konten = konten
    return action, obj, f"{judul} ({obj.slug})"


def _qs_dosen(request):
    qs = Dosen.objects.all().order_by("-id")
    q = _str(request.GET.get("q"))
    if q:
        qs = qs.filter(
            Q(nama__icontains=q)
            | Q(nip__icontains=q)
            | Q(nidn__icontains=q)
            | Q(nidk__icontains=q)
            | Q(nuptk__icontains=q)
            | Q(bidang_ilmu__icontains=q)
            | Q(jabatan__icontains=q)
            | Q(status__icontains=q)
        )
    return qs


def _row_dosen(obj):
    jk = "Laki-laki" if obj.jenis_kelamin == "L" else ("Perempuan" if obj.jenis_kelamin == "P" else "")
    return [
        obj.id, obj.nama, obj.nip or "", obj.nidn or "", obj.nidk or "", obj.nuptk or "",
        jk, obj.bidang_ilmu or "", obj.jabatan or "", obj.pangkat_golongan or "",
        obj.status or "", obj.email or "", obj.no_hp or "",
    ]


def _import_dosen(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    nama = _str(row_map.get("nama"))
    if not nama:
        raise ValueError("Nama lengkap dosen wajib diisi.")

    jk_raw = _str(row_map.get("jenis_kelamin")).lower()
    if jk_raw in ("l", "laki-laki", "laki"):
        jk = "L"
    elif jk_raw in ("p", "perempuan"):
        jk = "P"
    else:
        raise ValueError("Jenis Kelamin wajib Laki-laki (L) atau Perempuan (P).")

    bidang = _str(row_map.get("bidang_ilmu"))
    if not bidang:
        raise ValueError("Bidang Keilmuan wajib diisi.")

    status = _str(row_map.get("status"))
    if status not in ("PNS", "PPPK", "Non-ASN"):
        raise ValueError("Status Kepegawaian wajib PNS, PPPK, atau Non-ASN.")

    nip = "" if status == "Non-ASN" else _valid_digits(row_map.get("nip"), 18, "NIP")
    nidn = _valid_digits(row_map.get("nidn"), 10, "NIDN")
    nidk = _valid_digits(row_map.get("nidk"), 10, "NIDK")
    nuptk = _valid_digits(row_map.get("nuptk"), 16, "NUPTK")

    jabatan = _str(row_map.get("jabatan"))
    valid_jabatan = {k for k, _ in JABATAN_DOSEN_CHOICES if k}
    if jabatan not in valid_jabatan:
        raise ValueError(f"Jabatan Fungsional tidak valid: '{jabatan}'.")

    pangkat = "" if status == "Non-ASN" else _str(row_map.get("pangkat_golongan"))
    if pangkat:
        valid_set = {k for k, _ in (PANGKAT_GOLONGAN_PNS_CHOICES if status == "PNS" else GOLONGAN_PPPK_CHOICES) if k}
        if pangkat not in valid_set:
            raise ValueError(f"Pangkat/Golongan '{pangkat}' tidak cocok untuk status {status}.")

    email = _str(row_map.get("email"))
    if email:
        validate_email(email)
    no_hp = _str(row_map.get("no_hp")).replace(" ", "").replace("-", "")
    if no_hp and not re.match(r"^\+?\d{8,20}$", no_hp):
        raise ValueError("Nomor WhatsApp harus 8-20 digit angka.")

    obj = None
    if pk:
        obj = Dosen.objects.filter(pk=pk).first()
    if not obj and nip:
        obj = Dosen.objects.filter(nip=nip).first()
    if not obj and nidn:
        obj = Dosen.objects.filter(nidn=nidn).first()

    action = "update" if obj else "create"
    if not obj:
        obj = Dosen()
    obj.nama = nama
    obj.nip = nip or None
    obj.nidn = nidn or None
    obj.nidk = nidk or None
    obj.nuptk = nuptk or None
    obj.jenis_kelamin = jk
    obj.bidang_ilmu = bidang
    obj.jabatan = jabatan
    obj.pangkat_golongan = pangkat or None
    obj.status = status
    obj.email = email or None
    obj.no_hp = no_hp or None
    return action, obj, nama


def _qs_tendik(request):
    qs = TenagaPendidik.objects.all().order_by("nama")
    q = _str(request.GET.get("q"))
    if q:
        qs = qs.filter(
            Q(nama__icontains=q)
            | Q(nip__icontains=q)
            | Q(jabatan__icontains=q)
            | Q(unit_kerja__icontains=q)
            | Q(status__icontains=q)
        )
    return qs


def _row_tendik(obj):
    jk = "Laki-laki" if obj.jk == "L" else ("Perempuan" if obj.jk == "P" else "")
    return [
        obj.id, obj.nama, jk, obj.jabatan or "", obj.unit_kerja or "",
        obj.status or "", obj.pangkat or "", obj.nip or "", obj.email or "", obj.telepon or "",
    ]


def _import_tendik(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    nama = _str(row_map.get("nama"))
    if not nama:
        raise ValueError("Nama lengkap tendik wajib diisi.")

    jk_raw = _str(row_map.get("jk")).lower()
    if jk_raw in ("l", "laki-laki", "laki"):
        jk = "L"
    elif jk_raw in ("p", "perempuan"):
        jk = "P"
    else:
        raise ValueError("Jenis Kelamin wajib Laki-laki (L) atau Perempuan (P).")

    jabatan = _str(row_map.get("jabatan"))
    unit_kerja = _str(row_map.get("unit_kerja"))
    if not jabatan or not unit_kerja:
        raise ValueError("Jabatan dan Unit Kerja wajib diisi.")

    status = _str(row_map.get("status"))
    if status not in ("PNS", "PPPK", "Non-ASN"):
        raise ValueError("Status Kepegawaian wajib PNS, PPPK, atau Non-ASN.")

    nip = "" if status == "Non-ASN" else _valid_digits(row_map.get("nip"), 18, "NIP")
    pangkat = "" if status == "Non-ASN" else _str(row_map.get("pangkat"))
    if pangkat:
        valid_set = {k for k, _ in (PANGKAT_GOLONGAN_PNS_CHOICES if status == "PNS" else GOLONGAN_PPPK_CHOICES) if k}
        if pangkat not in valid_set:
            raise ValueError(f"Pangkat/Golongan '{pangkat}' tidak cocok untuk status {status}.")

    email = _str(row_map.get("email"))
    if email:
        validate_email(email)
    telepon = _str(row_map.get("telepon")).replace(" ", "").replace("-", "")
    if telepon and not re.match(r"^\+?\d{8,20}$", telepon):
        raise ValueError("Nomor WhatsApp harus 8-20 digit angka.")

    obj = None
    if pk:
        obj = TenagaPendidik.objects.filter(pk=pk).first()
    if not obj and nip:
        obj = TenagaPendidik.objects.filter(nip=nip).first()

    action = "update" if obj else "create"
    if not obj:
        obj = TenagaPendidik()
    obj.nama = nama
    obj.jk = jk
    obj.jabatan = jabatan
    obj.unit_kerja = unit_kerja
    obj.kategori = jabatan
    obj.status = status
    obj.pangkat = pangkat or None
    obj.nip = nip or None
    obj.email = email or None
    obj.telepon = telepon or None
    return action, obj, nama


def _qs_users(request):
    qs = User.objects.all().select_related("userprofile").prefetch_related("groups").order_by("-date_joined")
    q = _str(request.GET.get("q"))
    role = _str(request.GET.get("role"))
    status = _str(request.GET.get("status"))
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q))
    if role:
        if role == "Super Admin":
            qs = qs.filter(is_superuser=True)
        else:
            qs = qs.filter(Q(userprofile__role__icontains=role) | Q(groups__name__icontains=role)).distinct()
    if status == "Aktif":
        qs = qs.filter(is_active=True)
    elif status == "Nonaktif":
        qs = qs.filter(is_active=False)
    return qs


def _row_users(obj):
    role = ""
    if hasattr(obj, "userprofile") and obj.userprofile:
        role = obj.userprofile.role
    if not role and obj.groups.exists():
        role = obj.groups.first().name
    if not role:
        role = "Admin" if obj.is_superuser else "USER"
    return [
        obj.id, obj.username, obj.first_name or "", obj.last_name or "",
        obj.email or "", role, obj.is_superuser, obj.is_staff, obj.is_active,
    ]


def _import_users(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    username = _str(row_map.get("username"))
    if not username or " " in username:
        raise ValueError("Username wajib diisi tanpa spasi.")
    first_name = _str(row_map.get("first_name"))
    last_name = _str(row_map.get("last_name"))
    email = _str(row_map.get("email"))
    if email:
        validate_email(email)
    role = _str(row_map.get("role")) or "USER"
    is_super = _parse_bool(row_map.get("is_superuser"), default=False)
    is_staff = _parse_bool(row_map.get("is_staff"), default=(is_super or role != "USER"))
    is_active = _parse_bool(row_map.get("is_active"), default=True)

    obj = User.objects.filter(pk=pk).first() if pk else None
    if not obj:
        obj = User.objects.filter(username=username).first()

    action = "update" if obj else "create"
    if not obj:
        obj = User(username=username)
        obj.set_unusable_password()
    else:
        obj.username = username
    obj.first_name = first_name
    obj.last_name = last_name
    obj.email = email
    obj.is_superuser = is_super
    obj.is_staff = is_staff or is_super
    obj.is_active = is_active
    obj._excel_role = role
    return action, obj, username


def _post_save_user(obj, is_create):
    role = getattr(obj, "_excel_role", "USER")
    prof, _ = UserProfile.objects.get_or_create(user=obj)
    prof.role = "Admin" if obj.is_superuser else role
    prof.raw_password = ""
    prof.save(update_fields=["role", "raw_password"])
    grp, _ = Group.objects.get_or_create(name=role)
    obj.groups.add(grp)


def _qs_tentang(request):
    return TentangPage.objects.exclude(slug__in=["visi", "tujuan", "visimisi", "visi-misi"]).order_by("id")


def _row_tentang(obj):
    return [obj.id, obj.judul, obj.slug, obj.konten or ""]


def _import_tentang(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    judul = _str(row_map.get("judul"))
    slug_val = _str(row_map.get("slug"))
    konten = sanitize_html(_str(row_map.get("konten")))
    if not judul:
        raise ValueError("Judul sub-menu Tentang wajib diisi.")
    obj = TentangPage.objects.filter(pk=pk).first() if pk else None
    if not obj and slug_val:
        obj = TentangPage.objects.filter(slug=slug_val).first()
    action = "update" if obj else "create"
    if not obj:
        obj = TentangPage()
    obj.judul = judul
    obj.slug = slug_val or slugify(judul)
    obj.konten = konten
    return action, obj, judul


def _qs_misi(request):
    return MisiItem.objects.all().order_by("urutan", "id")


def _row_misi(obj):
    return [obj.id, obj.urutan, obj.deskripsi]


def _import_misi(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    urutan = _parse_int(row_map.get("urutan"), "Urutan", default=1)
    deskripsi = _str(row_map.get("deskripsi"))
    if not deskripsi:
        raise ValueError("Deskripsi poin misi wajib diisi.")
    obj = MisiItem.objects.filter(pk=pk).first() if pk else None
    action = "update" if obj else "create"
    if not obj:
        obj = MisiItem(visi_misi=VisiMisiTujuan.objects.first())
    obj.urutan = max(1, urutan)
    obj.deskripsi = deskripsi
    return action, obj, f"Misi #{obj.urutan}"


def _qs_tujuan(request):
    return TujuanItem.objects.all().order_by("urutan", "id")


def _row_tujuan(obj):
    return [obj.id, obj.urutan, obj.judul, obj.subjudul or "", obj.deskripsi]


def _import_tujuan(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    urutan = _parse_int(row_map.get("urutan"), "Urutan", default=1)
    judul = _str(row_map.get("judul"))
    subjudul = _str(row_map.get("subjudul"))
    deskripsi = _str(row_map.get("deskripsi"))
    if not judul or not deskripsi:
        raise ValueError("Judul dan Deskripsi Tujuan wajib diisi.")
    obj = TujuanItem.objects.filter(pk=pk).first() if pk else None
    action = "update" if obj else "create"
    if not obj:
        obj = TujuanItem(visi_misi=VisiMisiTujuan.objects.first())
    obj.urutan = max(1, urutan)
    obj.judul = judul
    obj.subjudul = subjudul or None
    obj.deskripsi = deskripsi
    return action, obj, judul


def _qs_akademik(request):
    return AkademikPage.objects.all().order_by("urutan", "id")


def _row_akademik(obj):
    return [obj.id, obj.urutan, obj.judul, obj.slug, obj.subjudul or "", obj.link_eksternal or "", obj.konten or "", obj.is_active]


def _import_akademik(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    urutan = _parse_int(row_map.get("urutan"), "Urutan", default=1)
    judul = _str(row_map.get("judul"))
    slug_val = _str(row_map.get("slug"))
    subjudul = _str(row_map.get("subjudul"))
    link = _str(row_map.get("link_eksternal"))
    konten = sanitize_html(_str(row_map.get("konten")))
    is_active = _parse_bool(row_map.get("is_active"), default=True)
    if not judul:
        raise ValueError("Judul sub-menu akademik wajib diisi.")
    if link and not is_safe_http_or_relative_url(link):
        raise ValueError("Link eksternal harus diawali http:// atau https://.")
    obj = AkademikPage.objects.filter(pk=pk).first() if pk else None
    if not obj and slug_val:
        obj = AkademikPage.objects.filter(slug=slug_val).first()
    action = "update" if obj else "create"
    if not obj:
        obj = AkademikPage()
    obj.urutan = max(1, urutan)
    obj.judul = judul
    obj.slug = slug_val or slugify(judul)
    obj.subjudul = subjudul or None
    obj.link_eksternal = link or None
    obj.konten = konten
    obj.is_active = is_active
    return action, obj, judul


def _qs_galeri(request):
    qs = Galeri.objects.all().order_by("urutan", "-tanggal", "-id")
    q = _str(request.GET.get("q"))
    if q:
        qs = qs.filter(judul__icontains=q)
    return qs


def _row_galeri(obj):
    return [obj.id, obj.urutan, obj.judul or "", obj.tanggal]


def _import_galeri(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    urutan = _parse_int(row_map.get("urutan"), "Urutan", default=1)
    judul = _str(row_map.get("judul"))
    if not pk:
        raise ValueError("Baris Galeri baru wajib diunggah melalui form agar foto dapat dilampirkan. Isi ID untuk memperbarui judul/urutan.")
    obj = Galeri.objects.filter(pk=pk).first()
    if not obj:
        raise ValueError(f"Data Galeri ID {pk} tidak ditemukan.")
    obj.urutan = max(1, urutan)
    obj.judul = judul
    return "update", obj, judul or f"Foto #{pk}"


def _qs_event(request):
    qs = EventTerdekat.objects.all().order_by("urutan", "tanggal_event", "id")
    q = _str(request.GET.get("q"))
    if q:
        qs = qs.filter(Q(nama_mahasiswa__icontains=q) | Q(nim__icontains=q) | Q(kategori__icontains=q) | Q(lokasi__icontains=q))
    return qs


def _row_event(obj):
    return [obj.id, obj.urutan, obj.nama_mahasiswa, obj.nim or "", obj.kategori, obj.tanggal_event, obj.waktu or "", obj.lokasi or "", obj.is_active]


def _import_event(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    urutan = _parse_int(row_map.get("urutan"), "Urutan", default=1)
    nama = _str(row_map.get("nama_mahasiswa"))
    nim = _str(row_map.get("nim"))
    kategori = _str(row_map.get("kategori")) or "Komprehensif"
    tgl = _parse_date(row_map.get("tanggal_event"), "Tanggal Event")
    waktu = _str(row_map.get("waktu"))
    lokasi = _str(row_map.get("lokasi"))
    is_active = _parse_bool(row_map.get("is_active"), default=True)
    if not nama:
        raise ValueError("Nama mahasiswa/peserta wajib diisi.")
    if not pk:
        raise ValueError("Event baru wajib menyertakan poster flyer melalui form admin. Isi ID untuk memperbarui data event.")
    obj = EventTerdekat.objects.filter(pk=pk).first()
    if not obj:
        raise ValueError(f"Event ID {pk} tidak ditemukan.")
    obj.urutan = max(1, urutan)
    obj.nama_mahasiswa = nama
    obj.nim = nim or None
    obj.kategori = kategori
    obj.tanggal_event = tgl
    obj.waktu = waktu or None
    obj.lokasi = lokasi or None
    obj.is_active = is_active
    return "update", obj, f"{nama} ({kategori})"


def _qs_cms_menu(request):
    return Menu.objects.all().select_related("parent", "page").order_by("order", "id")


def _row_cms_menu(obj):
    return [
        obj.id, obj.order, obj.title, obj.parent.title if obj.parent else "",
        obj.page.slug if obj.page else "", obj.custom_url or "", obj.target, obj.is_active,
    ]


def _import_cms_menu(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    order = _parse_int(row_map.get("order"), "Urutan", default=1)
    title = _str(row_map.get("title"))
    parent_title = _str(row_map.get("parent_title"))
    page_slug = _str(row_map.get("page_slug"))
    custom_url = _str(row_map.get("custom_url"))
    target = _str(row_map.get("target")) or "_self"
    is_active = _parse_bool(row_map.get("is_active"), default=True)

    if not title:
        raise ValueError("Nama menu wajib diisi.")
    if target not in ("_self", "_blank"):
        raise ValueError("Target harus '_self' atau '_blank'.")
    if custom_url and not (is_safe_http_or_relative_url(custom_url) or custom_url.startswith("#")):
        raise ValueError("URL Kustom tidak valid.")

    parent = None
    if parent_title:
        parent = Menu.objects.filter(title__iexact=parent_title).first()
        if not parent:
            raise ValueError(f"Menu induk '{parent_title}' tidak ditemukan.")

    page = None
    if page_slug:
        page = Page.objects.filter(slug=page_slug).first()
        if not page:
            raise ValueError(f"Halaman CMS slug '{page_slug}' tidak ditemukan.")

    obj = Menu.objects.filter(pk=pk).first() if pk else None
    action = "update" if obj else "create"
    if not obj:
        obj = Menu()
    obj.order = max(1, order)
    obj.title = title
    obj.parent = parent
    obj.page = page
    obj.custom_url = custom_url or None
    obj.target = target
    obj.is_active = is_active
    return action, obj, title


def _qs_cms_page(request):
    qs = Page.objects.all().order_by("-updated_at")
    status_f = _str(request.GET.get("status"))
    type_f = _str(request.GET.get("type"))
    q = _str(request.GET.get("q"))
    if status_f:
        qs = qs.filter(status=status_f)
    if type_f:
        qs = qs.filter(content_type=type_f)
    if q:
        qs = qs.filter(title__icontains=q)
    return qs


def _row_cms_page(obj):
    return [
        obj.id, obj.title, obj.slug, obj.content_type, obj.status,
        obj.meta_description or "", obj.external_url or "", obj.internal_url or "", obj.html_content or "",
    ]


def _import_cms_page(row_map):
    pk = _parse_int(row_map.get("id"), "ID", default=0)
    title = _str(row_map.get("title"))
    slug_val = _str(row_map.get("slug"))
    ctype = _str(row_map.get("content_type")) or "html"
    status = _str(row_map.get("status")) or "published"
    meta = _str(row_map.get("meta_description"))
    ext_url = _str(row_map.get("external_url"))
    int_url = _str(row_map.get("internal_url"))
    html_content = sanitize_html(_str(row_map.get("html_content")))

    if not title:
        raise ValueError("Judul halaman wajib diisi.")
    if ctype not in ("html", "pdf", "external_link", "internal_link", "dropdown", "file_download"):
        raise ValueError(f"Jenis konten tidak valid: '{ctype}'.")
    if status not in ("draft", "published"):
        raise ValueError("Status publikasi harus 'draft' atau 'published'.")
    if ctype == "external_link" and not is_safe_http_or_relative_url(ext_url):
        raise ValueError("External URL wajib diisi (http/https) untuk External Link.")

    obj = Page.objects.filter(pk=pk).first() if pk else None
    if not obj and slug_val:
        obj = Page.objects.filter(slug=slug_val).first()
    action = "update" if obj else "create"
    if not obj:
        obj = Page()
    obj.title = title
    obj.slug = slug_val or slugify(title)
    obj.content_type = ctype
    obj.status = status
    obj.meta_description = meta
    obj.external_url = ext_url or None
    obj.internal_url = int_url or None
    obj.html_content = html_content
    return action, obj, f"{title} ({obj.slug})"


def _qs_keamanan(request):
    qs = SecurityEvent.objects.select_related("actor").all().order_by("-created_at")
    if not request.user.is_superuser:
        qs = qs.filter(
            event_type__in=("excel_import", "excel_export", "mfa_verified", "mfa_enrolled", "mfa_failed")
        ).filter(Q(actor=request.user) | Q(target_username=request.user.username))
    q = _str(request.GET.get("q"))
    ev_type = _str(request.GET.get("event_type"))
    sev = _str(request.GET.get("severity"))
    if q:
        qs = qs.filter(Q(summary__icontains=q) | Q(target_username__icontains=q) | Q(ip_address__icontains=q) | Q(actor__username__icontains=q))
    if ev_type:
        qs = qs.filter(event_type=ev_type)
    if sev:
        qs = qs.filter(severity=sev)
    return qs


def _row_keamanan(obj):
    return [
        obj.id, obj.created_at, obj.get_event_type_display(), obj.get_severity_display(),
        obj.actor.username if obj.actor else "-", obj.target_username or "-",
        redact_sensitive_text(obj.summary), obj.ip_address or "-",
    ]


def _qs_audit_log(request):
    qs = AuditLog.objects.select_related("user").all().order_by("-waktu")
    q = _str(request.GET.get("q"))
    if q:
        qs = qs.filter(Q(aktivitas__icontains=q) | Q(keterangan__icontains=q) | Q(user__username__icontains=q) | Q(ip_address__icontains=q))
    return qs


def _row_audit_log(obj):
    return [obj.id, obj.waktu, obj.user.username if obj.user else "Sistem", redact_sensitive_text(obj.aktivitas), redact_sensitive_text(obj.keterangan or "-"), obj.ip_address or "-"]


EXCEL_REGISTRY = {
    "berita": {
        "label": "Berita",
        "filename": "data_berita",
        "superuser_only": False,
        "allow_import": True,
        "columns": [
            ("id", "ID (Kosongkan utk Tambah)", 16),
            ("judul", "Judul Berita *", 40),
            ("slug", "Slug URL (Unik)", 28),
            ("konten", "Isi Konten HTML *", 50),
            ("post_date", "Tanggal Post", 20),
        ],
        "example": ["", "Kuliah Umum Tata Kelola Publik", "kuliah-umum-tata-kelola", "<p>Kegiatan kuliah umum dilaksanakan di aula FISIP.</p>", "2026-12-10 09:00"],
        "notes": "Isi ID atau Slug yang sudah ada untuk memperbarui baris; kosongkan ID dan pakai Slug unik untuk menambah data baru.",
        "queryset": _qs_berita,
        "row": _row_berita,
        "import_row": _import_berita,
    },
    "dosen": {
        "label": "Dosen",
        "filename": "data_dosen",
        "superuser_only": False,
        "allow_import": True,
        "columns": [
            ("id", "ID (Kosongkan utk Tambah)", 16),
            ("nama", "Nama Lengkap & Gelar *", 34),
            ("nip", "NIP (18 digit)", 22),
            ("nidn", "NIDN (10 digit)", 14),
            ("nidk", "NIDK (10 digit)", 14),
            ("nuptk", "NUPTK (16 digit)", 20),
            ("jenis_kelamin", "Jenis Kelamin (L/P) *", 20),
            ("bidang_ilmu", "Bidang Keilmuan *", 26),
            ("jabatan", "Jabatan Fungsional *", 22),
            ("pangkat_golongan", "Pangkat / Golongan", 20),
            ("status", "Status (PNS/PPPK/Non-ASN) *", 24),
            ("email", "Email", 26),
            ("no_hp", "Nomor WhatsApp", 18),
        ],
        "example": ["", "Dr. Ahmad Fauzi, M.Si.", "198501012015041001", "0001018501", "", "1234567890123456", "Laki-laki", "Kebijakan Publik", "Lektor", "III/c", "PNS", "ahmad@untad.ac.id", "081234567890"],
        "notes": "Gunakan format teks agar angka 0 di awal NIP/NIDN/HP tidak hilang. Non-ASN otomatis mengosongkan NIP dan Pangkat.",
        "queryset": _qs_dosen,
        "row": _row_dosen,
        "import_row": _import_dosen,
    },
    "tendik": {
        "label": "Tenaga Kependidikan",
        "filename": "data_tendik",
        "superuser_only": False,
        "allow_import": True,
        "columns": [
            ("id", "ID (Kosongkan utk Tambah)", 16),
            ("nama", "Nama Lengkap *", 32),
            ("jk", "Jenis Kelamin (L/P) *", 20),
            ("jabatan", "Jabatan / Posisi *", 24),
            ("unit_kerja", "Unit Kerja *", 24),
            ("status", "Status (PNS/PPPK/Non-ASN) *", 24),
            ("pangkat", "Pangkat / Golongan", 20),
            ("nip", "NIP (18 digit)", 22),
            ("email", "Email", 26),
            ("telepon", "Nomor WhatsApp", 18),
        ],
        "example": ["", "Siti Aminah, S.Sos.", "Perempuan", "Staf Administrasi Akademik", "Sekretariat Prodi", "PPPK", "Golongan IX", "199002022022032001", "siti@untad.ac.id", "081298765432"],
        "notes": "Cocokkan berdasarkan ID atau NIP. Non-ASN tidak memerlukan NIP dan Pangkat/Golongan.",
        "queryset": _qs_tendik,
        "row": _row_tendik,
        "import_row": _import_tendik,
    },
    "users": {
        "label": "Manajemen User",
        "filename": "data_user_tanpa_kredensial",
        "superuser_only": True,
        "allow_import": True,
        "columns": [
            ("id", "ID", 10),
            ("username", "Username (Unik) *", 22),
            ("first_name", "Nama Depan", 22),
            ("last_name", "Nama Belakang", 22),
            ("email", "Email", 28),
            ("role", "Role", 18),
            ("is_superuser", "Superuser (Ya/Tidak)", 20),
            ("is_staff", "Staff Admin (Ya/Tidak)", 20),
            ("is_active", "Aktif (Ya/Tidak)", 18),
        ],
        "example": ["", "staf_prodi_1", "Budi", "Santoso", "budi@untad.ac.id", "Operator", "Tidak", "Ya", "Ya"],
        "notes": "Demi keamanan, kata sandi, token, API key, dan rahasia MFA tidak disertakan di file Excel. Akun baru dibuat tanpa password (reset via Manajemen User).",
        "queryset": _qs_users,
        "row": _row_users,
        "import_row": _import_users,
        "post_save": _post_save_user,
    },
    "tentang": {
        "label": "Menu Tentang",
        "filename": "data_menu_tentang",
        "superuser_only": False,
        "allow_import": True,
        "columns": [
            ("id", "ID", 10),
            ("judul", "Nama Sub-Menu *", 28),
            ("slug", "Slug URL (Unik) *", 22),
            ("konten", "Isi Konten HTML", 50),
        ],
        "example": ["", "Profil Program Studi", "profil", "<p>Profil lengkap Program Studi Administrasi Publik.</p>"],
        "notes": "Cocokkan berdasarkan ID atau Slug unik.",
        "queryset": _qs_tentang,
        "row": _row_tentang,
        "import_row": _import_tentang,
    },
    "misi": {
        "label": "Poin Misi",
        "filename": "data_poin_misi",
        "superuser_only": False,
        "allow_import": True,
        "columns": [
            ("id", "ID", 10),
            ("urutan", "Urutan *", 12),
            ("deskripsi", "Deskripsi Misi *", 60),
        ],
        "example": ["", 1, "Menyelenggarakan pendidikan berkualitas di bidang administrasi publik."],
        "notes": "Isi ID untuk memperbarui poin misi yang ada, atau kosongkan untuk menambah poin baru.",
        "queryset": _qs_misi,
        "row": _row_misi,
        "import_row": _import_misi,
    },
    "tujuan": {
        "label": "Poin Tujuan",
        "filename": "data_poin_tujuan",
        "superuser_only": False,
        "allow_import": True,
        "columns": [
            ("id", "ID", 10),
            ("urutan", "Urutan *", 12),
            ("judul", "Judul Tujuan *", 28),
            ("subjudul", "Subjudul", 24),
            ("deskripsi", "Deskripsi Tujuan *", 50),
        ],
        "example": ["", 1, "Employabilitas", "Employability", "Menghasilkan lulusan berdaya saing tinggi."],
        "notes": "Isi ID untuk memperbarui poin tujuan yang ada.",
        "queryset": _qs_tujuan,
        "row": _row_tujuan,
        "import_row": _import_tujuan,
    },
    "akademik": {
        "label": "Menu Akademik",
        "filename": "data_menu_akademik",
        "superuser_only": False,
        "allow_import": True,
        "columns": [
            ("id", "ID", 10),
            ("urutan", "Urutan *", 12),
            ("judul", "Nama Sub-Menu *", 26),
            ("slug", "Slug URL (Unik) *", 22),
            ("subjudul", "Subjudul", 26),
            ("link_eksternal", "Link Eksternal", 32),
            ("konten", "Isi Konten HTML", 48),
            ("is_active", "Aktif (Ya/Tidak)", 16),
        ],
        "example": ["", 2, "Kurikulum", "kurikulum", "Kurikulum Berbasis OBE", "", "<p>Struktur kurikulum prodi.</p>", "Ya"],
        "notes": "Cocokkan berdasarkan ID atau Slug unik.",
        "queryset": _qs_akademik,
        "row": _row_akademik,
        "import_row": _import_akademik,
    },
    "galeri": {
        "label": "Galeri Foto",
        "filename": "data_galeri",
        "superuser_only": False,
        "allow_import": True,
        "columns": [
            ("id", "ID (Wajib untuk Update)", 22),
            ("urutan", "Urutan Tampil *", 16),
            ("judul", "Judul / Keterangan Foto", 40),
            ("tanggal", "Tanggal", 18),
        ],
        "example": [1, 1, "Dokumentasi Yudisium Periode II", "2026-12-01"],
        "notes": "Import Excel pada Galeri memperbarui urutan & keterangan berdasarkan ID (unggahan berkas foto tetap melalui modal upload).",
        "queryset": _qs_galeri,
        "row": _row_galeri,
        "import_row": _import_galeri,
    },
    "event": {
        "label": "Event Terdekat",
        "filename": "data_event_terdekat",
        "superuser_only": False,
        "allow_import": True,
        "columns": [
            ("id", "ID (Wajib untuk Update)", 22),
            ("urutan", "Urutan *", 12),
            ("nama_mahasiswa", "Nama Mahasiswa / Peserta *", 30),
            ("nim", "NIM", 16),
            ("kategori", "Kategori *", 20),
            ("tanggal_event", "Tanggal Event (YYYY-MM-DD) *", 26),
            ("waktu", "Waktu", 20),
            ("lokasi", "Lokasi / Ruangan", 28),
            ("is_active", "Aktif (Ya/Tidak)", 16),
        ],
        "example": [1, 1, "Ririn Puspita", "G81122014", "Komprehensif", "2026-12-22", "09:00 WITA", "Ruang Ujian FISIP", "Ya"],
        "notes": "Import Excel Event memperbarui jadwal event yang sudah memiliki poster berdasarkan ID.",
        "queryset": _qs_event,
        "row": _row_event,
        "import_row": _import_event,
    },
    "cms_menu": {
        "label": "CMS Menu Navigasi",
        "filename": "data_cms_menu",
        "superuser_only": True,
        "allow_import": True,
        "columns": [
            ("id", "ID", 10),
            ("order", "Urutan *", 12),
            ("title", "Nama Menu *", 26),
            ("parent_title", "Induk Menu (Opsional)", 24),
            ("page_slug", "Slug Halaman CMS", 24),
            ("custom_url", "URL Kustom", 28),
            ("target", "Target (_self/_blank)", 20),
            ("is_active", "Aktif (Ya/Tidak)", 16),
        ],
        "example": ["", 1, "Panduan Skripsi", "Akademik", "panduan-skripsi", "", "_self", "Ya"],
        "notes": "Cocokkan menu induk berdasarkan nama dan halaman CMS berdasarkan slug.",
        "queryset": _qs_cms_menu,
        "row": _row_cms_menu,
        "import_row": _import_cms_menu,
    },
    "cms_page": {
        "label": "CMS Halaman Dinamis",
        "filename": "data_cms_halaman",
        "superuser_only": True,
        "allow_import": True,
        "columns": [
            ("id", "ID", 10),
            ("title", "Judul Halaman *", 32),
            ("slug", "Slug URL (Unik) *", 26),
            ("content_type", "Jenis (html/pdf/external_link/internal_link/dropdown)", 38),
            ("status", "Status (published/draft)", 22),
            ("meta_description", "Ringkasan", 36),
            ("external_url", "External URL", 30),
            ("internal_url", "Internal URL", 26),
            ("html_content", "Isi Konten HTML", 48),
        ],
        "example": ["", "Kalender Akademik", "kalender-akademik", "html", "published", "Jadwal perkuliahan tahun 2026", "", "", "<p>Kalender akademik semester ganjil.</p>"],
        "notes": "Cocokkan berdasarkan ID atau Slug unik.",
        "queryset": _qs_cms_page,
        "row": _row_cms_page,
        "import_row": _import_cms_page,
    },
    "keamanan": {
        "label": "Pemantauan Keamanan",
        "filename": "log_pemantauan_keamanan",
        "superuser_only": False,
        "allow_import": False,
        "columns": [
            ("id", "ID", 10),
            ("created_at", "Waktu", 20),
            ("event_type", "Jenis Peristiwa", 26),
            ("severity", "Tingkat", 14),
            ("actor", "Aktor", 20),
            ("target_username", "Target", 20),
            ("summary", "Ringkasan", 48),
            ("ip_address", "Alamat IP", 18),
        ],
        "example": [],
        "notes": "Log keamanan bersifat baca-saja (tidak dapat diimport) dan otomatis disensor dari kata sandi/token/API key/kode MFA.",
        "queryset": _qs_keamanan,
        "row": _row_keamanan,
    },
    "audit_log": {
        "label": "Audit Log Aktivitas",
        "filename": "log_aktivitas_admin",
        "superuser_only": False,
        "allow_import": False,
        "columns": [
            ("id", "ID", 10),
            ("waktu", "Waktu", 20),
            ("user", "Admin User", 20),
            ("aktivitas", "Aktivitas", 40),
            ("keterangan", "Keterangan", 36),
            ("ip_address", "Alamat IP", 18),
        ],
        "example": [],
        "notes": "Log aktivitas bersifat baca-saja.",
        "queryset": _qs_audit_log,
        "row": _row_audit_log,
    },
}


def build_template_response(entity_key):
    cfg = EXCEL_REGISTRY[entity_key]
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"

    header_fill = PatternFill(start_color="0F6B6B", end_color="0F6B6B", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    example_fill = PatternFill(start_color="F0FDFA", end_color="F0FDFA", fill_type="solid")
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col_idx, (_, label, width) in enumerate(cfg["columns"], start=1):
        cell = ws.cell(row=1, column=col_idx, value=label)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = border
        ws.column_dimensions[cell.column_letter].width = width
    ws.row_dimensions[1].height = 28
    ws.freeze_panes = "A2"

    if cfg.get("example"):
        for col_idx, val in enumerate(cfg["example"], start=1):
            cell = ws.cell(row=2, column=col_idx, value=_safe_excel_cell(val))
            cell.fill = example_fill
            cell.border = border
            cell.number_format = "@"

    ws_info = wb.create_sheet(title="Petunjuk")
    ws_info["A1"] = f"Template Import Excel - {cfg['label']}"
    ws_info["A1"].font = Font(bold=True, size=13, color="0F6B6B")
    ws_info["A3"] = cfg.get("notes", "")
    ws_info["A4"] = "Kolom bertanda (*) wajib diisi. Baris ke-2 pada sheet 'Data' dapat diubah atau ditambah baris baru di bawahnya."

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    resp = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="template_{cfg["filename"]}.xlsx"'
    return resp


def build_export_response(request, entity_key):
    cfg = EXCEL_REGISTRY[entity_key]
    mode = request.GET.get("mode", "all")
    if mode == "filtered":
        qs = cfg["queryset"](request)
    else:
        qs = cfg["queryset"](_MockEmptyRequest(request.user))

    wb = Workbook()
    ws = wb.active
    ws.title = cfg["label"][:30]

    header_fill = PatternFill(start_color="0F6B6B", end_color="0F6B6B", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    thin = Side(border_style="thin", color="E2E8F0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col_idx, (_, label, width) in enumerate(cfg["columns"], start=1):
        clean_label = label.replace(" (Kosongkan utk Tambah)", "").replace(" (Wajib untuk Update)", "").replace(" *", "")
        cell = ws.cell(row=1, column=col_idx, value=clean_label)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = border
        ws.column_dimensions[cell.column_letter].width = width
    ws.freeze_panes = "A2"

    row_count = 0
    for row_idx, obj in enumerate(qs, start=2):
        values = cfg["row"](obj)
        for col_idx, val in enumerate(values, start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=_safe_excel_cell(val))
            c.border = border
            c.number_format = "@"
        row_count += 1

    log_security_event(
        request,
        event_type="excel_export",
        severity="info",
        actor=request.user,
        target_username=cfg["label"],
        summary=f"Export Excel {cfg['label']} ({mode}, {row_count} baris)",
    )

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    suffix = "terfilter" if mode == "filtered" else "semua"
    resp = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = f'attachment; filename="{cfg["filename"]}_{suffix}.xlsx"'
    return resp


class _MockEmptyRequest:
    def __init__(self, user):
        self.user = user
        self.GET = {}


def _match_header_to_key(header_text, columns):
    norm = re.sub(r"[^a-z0-9]", "", str(header_text or "").lower())
    for key, label, _ in columns:
        k_norm = re.sub(r"[^a-z0-9]", "", key.lower())
        l_norm = re.sub(r"[^a-z0-9]", "", label.split("(")[0].replace("*", "").lower())
        if norm == k_norm or norm == l_norm or (l_norm and norm.startswith(l_norm)):
            return key
    return None


def process_excel_import(request, entity_key, uploaded_file, commit=False):
    """Baca file .xlsx, buat pratinjau data baru/update/error, dan simpan secara atomik bila commit=True."""
    cfg = EXCEL_REGISTRY[entity_key]
    if not cfg.get("allow_import", True):
        return {"ok": False, "errors": [{"row": 0, "message": "Tabel ini tidak mengizinkan import data."}]}

    if not uploaded_file or not uploaded_file.name.lower().endswith(".xlsx"):
        return {"ok": False, "errors": [{"row": 0, "message": "File harus berformat .xlsx."}]}
    if uploaded_file.size > 5 * 1024 * 1024:
        return {"ok": False, "errors": [{"row": 0, "message": "Ukuran file Excel maksimal 5 MB."}]}

    try:
        wb = load_workbook(uploaded_file, data_only=True, read_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        header_row = next(rows_iter, None)
    except Exception:
        return {"ok": False, "errors": [{"row": 0, "message": "Berkas .xlsx rusak atau tidak dapat dibaca."}]}

    if not header_row:
        return {"ok": False, "errors": [{"row": 0, "message": "File Excel kosong (tidak ada baris header)."}]}

    col_index_map = {}
    for idx, h in enumerate(header_row):
        matched = _match_header_to_key(h, cfg["columns"])
        if matched:
            col_index_map[idx] = matched

    if not col_index_map:
        return {"ok": False, "errors": [{"row": 1, "message": "Header kolom tidak sesuai template. Gunakan Unduh Template terlebih dahulu."}]}

    new_items = []
    update_items = []
    errors = []
    parsed_objects = []

    for row_num, raw_vals in enumerate(rows_iter, start=2):
        if raw_vals is None or all(v is None or str(v).strip() == "" for v in raw_vals):
            continue
        row_map = {key: raw_vals[idx] for idx, key in col_index_map.items() if idx < len(raw_vals)}
        try:
            action, obj, label = cfg["import_row"](row_map)
            parsed_objects.append((action, obj, label, row_num))
            entry = {"row": row_num, "action": "Baru" if action == "create" else "Perbarui", "label": label}
            if action == "create":
                new_items.append(entry)
            else:
                update_items.append(entry)
        except Exception as exc:
            errors.append({"row": row_num, "message": str(exc)})

    if not parsed_objects and not errors:
        errors.append({"row": 0, "message": "Tidak ada baris data yang ditemukan pada file Excel."})

    if errors or not commit:
        return {
            "ok": len(errors) == 0,
            "committed": False,
            "new_count": len(new_items),
            "update_count": len(update_items),
            "error_count": len(errors),
            "preview_rows": (new_items + update_items)[:50],
            "errors": errors,
        }

    # Commit atomik: jika ada satu saja kegagalan DB/save, seluruh transaksi dibatalkan otomatis.
    try:
        with transaction.atomic():
            for action, obj, _, _ in parsed_objects:
                obj.save()
                if "post_save" in cfg:
                    cfg["post_save"](obj, action == "create")
    except Exception as exc:
        return {
            "ok": False,
            "committed": False,
            "new_count": len(new_items),
            "update_count": len(update_items),
            "error_count": 1,
            "preview_rows": [],
            "errors": [{"row": 0, "message": f"Import dibatalkan seluruhnya: {exc}"}],
        }

    log_security_event(
        request,
        event_type="excel_import",
        severity="info",
        actor=request.user,
        target_username=cfg["label"],
        summary=f"Import Excel {cfg['label']}: {len(new_items)} baru, {len(update_items)} diperbarui",
    )

    return {
        "ok": True,
        "committed": True,
        "new_count": len(new_items),
        "update_count": len(update_items),
        "error_count": 0,
        "preview_rows": (new_items + update_items)[:50],
        "errors": [],
    }
