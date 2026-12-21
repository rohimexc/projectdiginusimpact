"""Template tags & filter untuk sanitasi HTML CKEditor dan rendering konten dwibahasa ID/EN."""
from django import template
from django.utils.safestring import mark_safe

from akun.security import sanitize_html

register = template.Library()

BUILTIN_EN_PHRASES = {
    "Beranda": "Home",
    "Tentang": "About",
    "Akademik": "Academics",
    "Staf": "Staff",
    "Berita": "News",
    "Galeri Kegiatan": "Activity Gallery",
    "Galeri": "Gallery",
    "Profil": "Profile",
    "Profil Program Studi": "Study Program Profile",
    "Sejarah & Dasar Hukum": "History & Legal Basis",
    "Visi, Misi & Tujuan": "Vision, Mission & Objectives",
    "Profil Lulusan": "Graduate Profile",
    "Sertifikat Akreditasi": "Accreditation Certificate",
    "Akreditasi": "Accreditation",
    "Kurikulum": "Curriculum",
    "Jadwal Perkuliahan": "Class Schedule",
    "Panduan Akademik": "Academic Guide",
    "Tenaga Pengajar": "Lecturers",
    "Tenaga Kependidikan": "Educational Staff",
    "Selamat Datang di Portal": "Welcome to the Portal",
    "Selamat Datang": "Welcome",
    "Administrasi Publik": "Public Administration",
    "Administrasi Publik FISIP Untad": "Public Administration FISIP Untad",
    "Fakultas Ilmu Sosial dan Ilmu Politik": "Faculty of Social and Political Sciences",
    "Universitas Tadulako": "Tadulako University",
    "FISIP Universitas Tadulako": "FISIP Tadulako University",
    "Sambutan Koordinator Program Studi": "Welcome Address from Study Program Coordinator",
    "Sambutan Koordinator Prodi": "Welcome Address from Program Coordinator",
    "Informasi Kontak": "Contact Information",
    "Program Studi Administrasi Publik": "Public Administration Study Program",
    "Program Studi Administrasi Publik Fakultas Ilmu Sosial dan Ilmu Politik Universitas Tadulako berorientasi pada integritas akademik, kualitas pendidikan, dan relevansi keprofesian.": "The Public Administration Study Program at FISIP Universitas Tadulako is committed to academic integrity, educational quality, and professional relevance.",
    "Website UNTAD": "UNTAD Website",
    "Portal SIGA-8": "SIGA-8 Portal",
    "Dosen Prodi": "Program Lecturers",
    "Komprehensif": "Comprehensive Exam",
    "Seminar Proposal": "Proposal Seminar",
    "Seminar Hasil": "Result Seminar",
    "Kuliah Umum": "Public Lecture",
}


def _fallback_builtin_en(id_val):
    text = (id_val or "").strip()
    if not text:
        return ""
    if text in BUILTIN_EN_PHRASES:
        return BUILTIN_EN_PHRASES[text]
    lines = text.splitlines()
    if len(lines) > 1:
        mapped = [BUILTIN_EN_PHRASES.get(ln.strip(), ln) for ln in lines]
        if mapped != lines:
            return "\n".join(mapped)
    return text


@register.filter(name="safe_rich_html")
def safe_rich_html(value):
    """Sanitasi konten HTML dari CKEditor sebelum ditampilkan."""
    if not value:
        return ""
    return mark_safe(sanitize_html(value))


@register.simple_tag(takes_context=True)
def t(context, id_text, en_text=""):
    """Terjemahan label UI statis sesuai bahasa aktif."""
    lang = context.get("current_lang", "id")
    if lang == "en" and en_text:
        return en_text
    return id_text


@register.simple_tag(takes_context=True)
def tr(context, obj, field_name):
    """Ambil field versi EN saat bahasa aktif EN, dengan fallback kamus UI & teks ID."""
    if not obj:
        return ""
    id_val = getattr(obj, field_name, "") or ""
    lang = context.get("current_lang", "id")
    if lang == "en":
        en_val = getattr(obj, f"{field_name}_en", "")
        if en_val and str(en_val).strip():
            return en_val
        return _fallback_builtin_en(str(id_val))
    return id_val


@register.simple_tag(takes_context=True)
def tr_html(context, obj, field_name):
    """Ambil & sanitasi field HTML versi EN atau fallback ID."""
    raw = tr(context, obj, field_name)
    return mark_safe(sanitize_html(raw))


@register.simple_tag
def needs_en_fallback(obj, *field_names):
    """True jika objek belum memiliki terjemahan EN untuk field yang diminta."""
    if not obj:
        return False
    for fname in field_names:
        id_val = getattr(obj, fname, "")
        en_val = getattr(obj, f"{fname}_en", "")
        if id_val and str(id_val).strip() and (not en_val or not str(en_val).strip()):
            return True
    return False
