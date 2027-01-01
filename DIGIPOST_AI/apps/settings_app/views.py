import json
from datetime import datetime
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.generator.services import generate_caption_and_visual, render_flyer_from_spec
from apps.publisher.gas_sync import sync_post_to_gas
from apps.publisher.models import ScheduledPost
from apps.research.models import ContentIdea
from apps.research.services import generate_daily_ideas
from .forms import AppConfigForm
from .models import AppConfig


@login_required
def config_view(request):
    """Halaman konfigurasi 4-tab DigiPost AI (Brand Kit, Rekomendasi, Kalender, Buat Flyer)."""
    config = AppConfig.get_solo()
    if request.method == 'POST':
        form = AppConfigForm(request.POST, request.FILES, instance=config)
        if form.is_valid():
            obj = form.save(commit=False)
            raw_kit = request.POST.get('brand_kit_json')
            if raw_kit:
                try:
                    obj.brand_kit_json = json.loads(raw_kit)
                except json.JSONDecodeError:
                    pass
            obj.save()
            messages.success(request, 'Brand Kit & Konfigurasi DigiPost AI berhasil disimpan.')
            return redirect('settings_app:config')
        messages.error(request, f'Periksa kembali kolom yang masih salah: {", ".join(form.errors.keys())}')
    else:
        form = AppConfigForm(instance=config)

    scheduled_posts = ScheduledPost.objects.all()[:20]
    recent_ideas = ContentIdea.objects.all()[:10]
    return render(request, 'settings_app/config.html', {
        'form': form,
        'config': config,
        'brand_kit_json_str': json.dumps(config.brand_kit_json or {}),
        'scheduled_posts': scheduled_posts,
        'recent_ideas': recent_ideas,
    })


@login_required
@require_POST
def preview_flyer_api(request):
    """Render contoh flyer live preview sesuai Brand Kit saat ini."""
    sample_spec = {
        'headline': 'Judul Utama Flyer Anda',
        'highlight_words': ['Flyer'],
        'subtitle': 'Subjudul ringkas yang menjelaskan manfaat utama konten.',
        'cards': [
            {'title': 'Otomatis & Cepat', 'desc': 'Poin penting pertama yang padat.'},
            {'title': 'Rapi & Terstruktur', 'desc': 'Poin kedua mudah dibaca.'},
            {'title': 'Hemat Biaya', 'desc': 'Solusi efisien untuk bisnis.'},
            {'title': 'Siap Pakai', 'desc': 'Terintegrasi dengan WhatsApp.'},
        ],
        'cta_text': 'Hubungi Kami Sekarang',
        'cta_bg_color': '#FFBA49',
        'card_shadow': True,
        'title_align': 'center',
    }
    rel_path = render_flyer_from_spec(sample_spec, filename='live_preview.png')
    return JsonResponse({'media_url': f'/media/{rel_path}?t={int(timezone.now().timestamp())}'})


@login_required
@require_POST
def buat_flyer_api(request):
    """Generate & render flyer langsung dari tab Buat Flyer."""
    data = json.loads(request.body or '{}')
    topic = (data.get('topic') or '').strip()
    if not topic:
        return JsonResponse({'error': 'Topik atau konsep flyer tidak boleh kosong.'}, status=400)

    result = generate_caption_and_visual(topic=topic)
    post = ScheduledPost.objects.create(
        topic=topic[:255],
        caption=result['caption'],
        flyer_spec=result['spec'],
        media_path=result['media_path'],
        media_url=result['media_url'],
        status=ScheduledPost.STATUS_DRAFT,
    )
    sync_post_to_gas(post)
    return JsonResponse({
        'id': post.id,
        'media_url': f'/media/{result["media_path"]}',
        'caption': result['caption'],
    })


@login_required
@require_POST
def revisi_flyer_api(request):
    """Revisi flyer yang sudah dirender berkali-kali dari Studio Flyer."""
    data = json.loads(request.body or '{}')
    post_id = data.get('id')
    instruction = (data.get('instruction') or '').strip()
    if not post_id or not instruction:
        return JsonResponse({'error': 'ID flyer dan instruksi revisi wajib diisi.'}, status=400)

    try:
        post = ScheduledPost.objects.get(pk=post_id)
    except ScheduledPost.DoesNotExist:
        return JsonResponse({'error': 'Draft flyer tidak ditemukan.'}, status=404)

    result = generate_caption_and_visual(
        topic=post.topic,
        revision_instruction=instruction,
        current_spec=post.flyer_spec or None,
    )
    post.caption = result['caption']
    post.flyer_spec = result['spec']
    post.media_path = result['media_path']
    post.media_url = result['media_url']
    post.save(update_fields=['caption', 'flyer_spec', 'media_path', 'media_url'])
    sync_post_to_gas(post)

    return JsonResponse({
        'id': post.id,
        'media_url': f'/media/{result["media_path"]}',
        'caption': result['caption'],
    })


@login_required
@require_POST
def tambah_kalender_api(request):
    """Tambahkan jadwal konten baru dari tab Kalender Konten."""
    data = json.loads(request.body or '{}')
    topic = (data.get('topic') or '').strip()
    date_str = data.get('date') or ''
    time_str = data.get('time') or '09:00'
    if not topic or not date_str:
        return JsonResponse({'error': 'Tanggal dan judul konten wajib diisi.'}, status=400)

    dt = timezone.make_aware(datetime.strptime(f'{date_str} {time_str}', '%Y-%m-%d %H:%M'))
    post = ScheduledPost.objects.create(
        topic=topic[:255],
        caption=topic,
        media_path='',
        media_url='http://localhost:8000/media/drafts/pending.png',
        status=ScheduledPost.STATUS_SCHEDULED,
        scheduled_at=dt,
    )
    return JsonResponse({'id': post.id, 'status': 'ok'})


@login_required
@require_POST
def hapus_kalender_api(request, post_id):
    """Hapus satu jadwal/draft konten dari tabel Kalender Konten."""
    ScheduledPost.objects.filter(pk=post_id).delete()
    return JsonResponse({'status': 'ok'})


@login_required
@require_POST
def riset_ide_api(request):
    """Jalankan riset ide konten harian dari tab Rekomendasi Ide."""
    ideas = generate_daily_ideas(count=5)
    return JsonResponse({
        'ideas': [
            {
                'id': i.id,
                'title': i.title,
                'angle': i.angle,
                'format_type': i.format_type,
            }
            for i in ideas
        ]
    })
