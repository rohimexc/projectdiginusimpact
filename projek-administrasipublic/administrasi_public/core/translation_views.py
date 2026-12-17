from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from cms.models import Page
from core.gemini_service import translate_html_to_en
from core.models import Berita, ContentTranslation, Event, HalamanAkademik, HalamanTentang
from core.security_views import _is_admin_role


TRANSLATABLE_MODELS = {
    'Berita': (Berita, ['judul', 'isi']),
    'Event': (Event, ['judul', 'deskripsi']),
    'HalamanTentang': (HalamanTentang, ['judul', 'isi']),
    'HalamanAkademik': (HalamanAkademik, ['judul', 'isi']),
    'Page': (Page, ['title', 'content']),
}


def set_language_pref(request):
    """Mengubah bahasa tampilan ID/EN dan tetap berada di halaman yang sama."""
    lang = (request.GET.get('lang') or request.POST.get('lang') or 'id').lower()
    if lang not in ('id', 'en'):
        lang = 'id'
    request.session['site_lang'] = lang

    from core.views import _get_safe_next_url
    referer = request.META.get('HTTP_REFERER', '')
    next_url = _get_safe_next_url(request, request.GET.get('next') or referer)
    response = redirect(next_url or 'home')
    if lang == 'en':
        response.set_cookie('googtrans', '/id/en', path='/')
    else:
        response.delete_cookie('googtrans', path='/')
    return response


def translate_object_fields(obj, field_names):
    """Menerjemahkan field konten publik ke Bahasa Inggris dan menyimpannya di ContentTranslation."""
    model_name = obj.__class__.__name__
    all_ok = True
    for field in field_names:
        source_val = getattr(obj, field, '') or ''
        if not str(source_val).strip():
            continue
        ok, translated = translate_html_to_en(source_val)
        ContentTranslation.objects.update_or_create(
            model_name=model_name,
            object_id=obj.pk,
            field_name=field,
            defaults={
                'translated_text': translated if ok else '',
                'status': 'translated' if ok else 'failed',
            },
        )
        if not ok:
            all_ok = False
    return all_ok


@login_required
def admin_kelola_terjemahan(request):
    """Halaman Manajemen -> Terjemahan ID/EN."""
    if not _is_admin_role(request.user):
        messages.error(request, 'Anda tidak memiliki hak akses ke halaman ini.')
        return redirect('home')

    if request.method == 'POST':
        action = request.POST.get('action', '')
        model_name = request.POST.get('model_name', '')
        object_id = request.POST.get('object_id', '')
        if model_name in TRANSLATABLE_MODELS and object_id.isdigit():
            model_cls, fields = TRANSLATABLE_MODELS[model_name]
            obj = model_cls.objects.filter(pk=int(object_id)).first()
            if obj:
                if action == 'retranslate':
                    ok = translate_object_fields(obj, fields)
                    if ok:
                        messages.success(request, f'Berhasil menerjemahkan ulang {model_name} #{object_id}.')
                    else:
                        messages.warning(request, f'Sebagian/seluruh terjemahan {model_name} #{object_id} gagal.')
                elif action == 'manual_save':
                    for f in fields:
                        val = request.POST.get(f'field_{f}', '')
                        ContentTranslation.objects.update_or_create(
                            model_name=model_name,
                            object_id=obj.pk,
                            field_name=f,
                            defaults={'translated_text': val, 'status': 'manual'},
                        )
                    messages.success(request, f'Terjemahan manual {model_name} #{object_id} disimpan.')
        return redirect('admin_kelola_terjemahan')

    items = []
    trans_map = {
        (t.model_name, t.object_id, t.field_name): t
        for t in ContentTranslation.objects.all()
    }
    for model_name, (model_cls, fields) in TRANSLATABLE_MODELS.items():
        for obj in model_cls.objects.order_by('-pk')[:15]:
            title = getattr(obj, 'judul', None) or getattr(obj, 'title', f'{model_name} #{obj.pk}')
            field_rows = []
            statuses = []
            for f in fields:
                t = trans_map.get((model_name, obj.pk, f))
                statuses.append(t.status if t else 'pending')
                field_rows.append({
                    'name': f,
                    'source': getattr(obj, f, '') or '',
                    'translated': t.translated_text if t else '',
                    'status': t.status if t else 'pending',
                })
            overall = 'manual' if 'manual' in statuses else ('translated' if all(s == 'translated' for s in statuses) else ('failed' if 'failed' in statuses else 'pending'))
            items.append({
                'model_name': model_name,
                'object_id': obj.pk,
                'title': title,
                'overall_status': overall,
                'fields': field_rows,
            })

    return render(request, 'core/admin/kelola_terjemahan.html', {'items': items})
