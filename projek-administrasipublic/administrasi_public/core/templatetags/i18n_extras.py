from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def tr_field(context, obj, field_name):
    """Mengembalikan teks Bahasa Inggris jika site_lang == 'en' dan terjemahan tersedia, atau teks asli."""
    if not obj:
        return ''
    original = getattr(obj, field_name, '') or ''
    request = context.get('request')
    lang = request.session.get('site_lang', 'id') if request else 'id'
    if lang != 'en':
        return original

    try:
        from core.models import ContentTranslation
        trans = ContentTranslation.objects.filter(
            model_name=obj.__class__.__name__,
            object_id=obj.pk,
            field_name=field_name,
        ).first()
        if trans and trans.translated_text:
            return trans.translated_text
    except Exception:
        pass
    return original


@register.simple_tag(takes_context=True)
def lang_text(context, id_text, en_text):
    """Mengembalikan teks EN jika site_lang == 'en', selain itu ID."""
    request = context.get('request')
    lang = request.session.get('site_lang', 'id') if request else 'id'
    return en_text if lang == 'en' else id_text


NAV_EN_MAP = {
    'beranda': 'Home',
    'tentang': 'About',
    'galeri': 'Gallery',
    'berita': 'News',
    'event': 'Events',
    'akademik': 'Academics',
    'staf': 'Staff',
    'kemahasiswaan & alumni': 'Student Affairs & Alumni',
    'sejarah & dasar hukum': 'History & Legal Basis',
    'visi, misi & tujuan': 'Vision, Mission & Goals',
    'visi & misi': 'Vision & Mission',
    'struktur organisasi': 'Organizational Structure',
    'profil program studi': 'Study Program Profile',
    'kurikulum': 'Curriculum',
    'jadwal kuliah': 'Class Schedule',
    'kalender akademik': 'Academic Calendar',
    'dosen': 'Lecturers',
    'tenaga kependidikan': 'Educational Staff',
    'organisasi mahasiswa': 'Student Organizations',
    'prestasi mahasiswa': 'Student Achievements',
    'alumni': 'Alumni',
}


@register.simple_tag(takes_context=True)
def tr_nav(context, title):
    """Menerjemahkan judul menu navbar ke EN jika site_lang == 'en'."""
    if not title:
        return ''
    request = context.get('request')
    lang = request.session.get('site_lang', 'id') if request else 'id'
    if lang != 'en':
        return title
    return NAV_EN_MAP.get(title.strip().lower(), title)
