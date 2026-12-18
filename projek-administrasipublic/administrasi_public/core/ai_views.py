import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.gemini_service import ask_ai_assistant, test_gemini_connection
from core.models import SiteSetting
from core.security_views import _is_admin_role


@require_POST
def api_ai_chat(request):
    """Endpoint publik untuk chat AI Assistant Gemini."""
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST

    question = (data.get('question') or '').strip()
    lang = (data.get('lang') or request.session.get('site_lang') or 'id').lower()
    if not question:
        return JsonResponse({'ok': False, 'error': 'Pertanyaan tidak boleh kosong.'}, status=400)

    result = ask_ai_assistant(question[:1000], lang=lang)
    return JsonResponse(result)


@login_required
@require_POST
def api_ai_test(request):
    """Endpoint uji koneksi Gemini dari halaman Manajemen."""
    if not _is_admin_role(request.user):
        return JsonResponse({'ok': False, 'message': 'Tidak memiliki akses.'}, status=403)

    site_setting = SiteSetting.get_settings()
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        data = request.POST

    api_key = (data.get('gemini_api_key') or '').strip() or site_setting.gemini_api_key
    model = (data.get('gemini_model') or '').strip() or site_setting.gemini_model
    ok, msg = test_gemini_connection(api_key, model)
    return JsonResponse({'ok': ok, 'message': msg})


@login_required
def admin_kelola_ai(request):
    """Halaman Manajemen -> Pengaturan AI Assistant & Gemini."""
    if not _is_admin_role(request.user):
        messages.error(request, 'Anda tidak memiliki hak akses ke halaman ini.')
        return redirect('home')

    site_setting = SiteSetting.get_settings()
    if request.method == 'POST':
        site_setting.ai_assistant_enabled = request.POST.get('ai_assistant_enabled') == 'on'
        new_key = (request.POST.get('gemini_api_key') or '').strip()
        if new_key:
            site_setting.gemini_api_key = new_key
        site_setting.gemini_model = (request.POST.get('gemini_model') or 'gemini-2.5-flash').strip()
        site_setting.ai_instructions = (request.POST.get('ai_instructions') or '').strip()
        site_setting.ai_knowledge_sources = (request.POST.get('ai_knowledge_sources') or '').strip()
        site_setting.ai_greeting_id = (request.POST.get('ai_greeting_id') or '').strip()
        site_setting.ai_greeting_en = (request.POST.get('ai_greeting_en') or '').strip()
        site_setting.contact_whatsapp = (request.POST.get('contact_whatsapp') or '').strip()

        try:
            site_setting.ai_daily_limit = max(1, int(request.POST.get('ai_daily_limit', 100)))
        except ValueError:
            pass
        try:
            site_setting.translation_daily_limit = max(1, int(request.POST.get('translation_daily_limit', 200)))
        except ValueError:
            pass

        site_setting.save()
        messages.success(request, 'Pengaturan AI Assistant & Gemini berhasil disimpan.')
        return redirect('admin_kelola_ai')

    return render(request, 'core/admin/kelola_ai.html', {
        'site_setting': site_setting,
        'has_api_key': bool(site_setting.gemini_api_key),
    })
