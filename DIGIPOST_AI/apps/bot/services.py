import re
from datetime import datetime, timedelta
from django.utils import timezone

from apps.generator.services import generate_caption_and_visual
from apps.publisher.models import ScheduledPost
from apps.research.models import ContentIdea
from apps.research.services import generate_daily_ideas
from apps.settings_app.models import AppConfig
from .models import BotSession


def _parse_schedule_time(text: str) -> datetime:
    """Parse instruksi waktu seperti 'hari ini jam 19.00', 'besok jam 09:00', atau 'sekarang'."""
    now = timezone.localtime(timezone.now())
    lower = text.lower().strip()

    if 'sekarang' in lower or 'now' in lower:
        return now

    target_date = now.date()
    if 'besok' in lower:
        target_date = target_date + timedelta(days=1)

    match = re.search(r'(\d{1,2})[:.](\d{2})', lower)
    if match:
        hour = min(int(match.group(1)), 23)
        minute = min(int(match.group(2)), 59)
        dt = now.replace(year=target_date.year, month=target_date.month, day=target_date.day, hour=hour, minute=minute, second=0, microsecond=0)
        return dt

    # Default: 1 jam dari sekarang
    return now + timedelta(hours=1)


def handle_incoming_message(sender_number: str, text: str) -> dict | None:
    """Proses pesan masuk dari admin WA dan kembalikan dict balasan {message, media_url}."""
    normalized = sender_number.strip().lstrip('+')
    config = AppConfig.get_solo()
    whitelist = config.get_whitelisted_numbers()

    if whitelist and normalized not in whitelist:
        return None

    clean_text = (text or '').strip()
    upper_text = clean_text.upper()
    session, _ = BotSession.objects.get_or_create(wa_number=normalized)

    # Perintah global
    if upper_text in ('RESET', 'BATAL', 'BARU'):
        session.state = BotSession.STATE_IDLE
        session.current_post = None
        session.save(update_fields=['state', 'current_post'])
        return {
            'message': '🔄 Sesi direset. Silakan ketik *RISET* atau langsung kirim topik konten baru.',
            'media_url': None,
        }

    if upper_text in ('HELP', 'MENU', 'BANTUAN'):
        return {
            'message': (
                '🤖 *Menu DigiPost AI*\n'
                '- Ketik *RISET* untuk mencari 5 ide konten harian.\n'
                '- Ketik *PROVIDER GEMINI* atau *PROVIDER OPENAI* untuk ganti AI.\n'
                '- Ketik topik langsung untuk langsung membuat desain & caption.\n'
                '- Saat preview muncul, balas *REVISI <catatan>* atau *APPROVE*.'
            ),
            'media_url': None,
        }

    if upper_text in ('PROVIDER GEMINI', 'PROVIDER OPENAI'):
        new_provider = AppConfig.PROVIDER_GEMINI if 'GEMINI' in upper_text else AppConfig.PROVIDER_OPENAI
        config.ai_provider = new_provider
        config.save(update_fields=['ai_provider'])
        return {
            'message': f'✅ Provider AI berhasil diubah ke *{config.get_ai_provider_display()}*.',
            'media_url': None,
        }

    if upper_text in ('RISET', 'IDE'):
        ideas = generate_daily_ideas(count=5)
        lines = ['🌞 *Riset Ide Konten Harian*\n']
        for idx, idea in enumerate(ideas, start=1):
            lines.append(f'{idx}. *{idea.title}*\n   _{idea.angle}_')
        lines.append('\nBalas dengan *angka (1-5)* untuk memilih ide, atau ketik topik kustom.')
        session.state = BotSession.STATE_AWAITING_IDEA
        session.save(update_fields=['state'])
        return {'message': '\n'.join(lines), 'media_url': None}

    # State: AWAITING_REVIEW
    if session.state == BotSession.STATE_AWAITING_REVIEW and session.current_post:
        if upper_text in ('APPROVE', 'SETUJU', 'ACC', 'OK'):
            post = session.current_post
            post.status = ScheduledPost.STATUS_APPROVED
            post.save(update_fields=['status'])
            session.state = BotSession.STATE_AWAITING_SCHEDULE
            session.save(update_fields=['state'])
            return {
                'message': (
                    '✅ Konten disetujui!\n'
                    'Kapan konten ini ingin ditayangkan?\n'
                    'Contoh: _posting hari ini jam 19.00_, _besok jam 09.00_, atau _sekarang_.'
                ),
                'media_url': None,
            }

        # Anggap sebagai instruksi revisi
        revision_note = re.sub(r'^revisi\s*:?\s*', '', clean_text, flags=re.IGNORECASE).strip() or clean_text
        post = session.current_post
        result = generate_caption_and_visual(
            topic=post.topic,
            revision_instruction=revision_note,
            current_spec=post.flyer_spec or None,
        )
        post.caption = result['caption']
        post.flyer_spec = result['spec']
        post.media_path = result['media_path']
        post.media_url = result['media_url']
        post.save(update_fields=['caption', 'flyer_spec', 'media_path', 'media_url'])
        return {
            'message': (
                f'🎨 *Preview Revisi Siap*\n\n'
                f'{result["caption"]}\n\n'
                'Balas *REVISI <catatan>* untuk ubah lagi, atau *APPROVE* untuk setujui.'
            ),
            'media_url': result['media_url'],
        }

    # State: AWAITING_SCHEDULE
    if session.state == BotSession.STATE_AWAITING_SCHEDULE and session.current_post:
        scheduled_dt = _parse_schedule_time(clean_text)
        post = session.current_post
        post.scheduled_at = scheduled_dt
        post.status = ScheduledPost.STATUS_SCHEDULED
        post.save(update_fields=['scheduled_at', 'status'])

        session.state = BotSession.STATE_IDLE
        session.current_post = None
        session.save(update_fields=['state', 'current_post'])

        formatted_time = timezone.localtime(scheduled_dt).strftime('%d %b %Y pukul %H:%M WIB')
        return {
            'message': (
                f'📅 *Konten Berhasil Dijadwalkan!*\n'
                f'Topik: {post.topic}\n'
                f'Jadwal tayang: *{formatted_time}*\n'
                'Bot akan mengirim laporan setelah konten terunggah ke Instagram.'
            ),
            'media_url': None,
        }

    # State: IDLE atau AWAITING_IDEA -> pilih angka 1-5 atau topik kustom
    topic = clean_text
    if clean_text.isdigit():
        idx = int(clean_text)
        latest_ideas = list(ContentIdea.objects.all()[:5])
        if 1 <= idx <= len(latest_ideas):
            topic = latest_ideas[idx - 1].title

    result = generate_caption_and_visual(topic=topic)
    post = ScheduledPost.objects.create(
        topic=topic[:255],
        caption=result['caption'],
        flyer_spec=result['spec'],
        media_path=result['media_path'],
        media_url=result['media_url'],
        status=ScheduledPost.STATUS_DRAFT,
        admin_wa_number=normalized,
    )
    session.state = BotSession.STATE_AWAITING_REVIEW
    session.current_post = post
    session.save(update_fields=['state', 'current_post'])

    return {
        'message': (
            f'🖼️ *Preview Konten Siap Dicek*\n'
            f'Topik: *{post.topic}*\n\n'
            f'{result["caption"]}\n\n'
            'Balas *REVISI <catatan>* atau *APPROVE*.'
        ),
        'media_url': result['media_url'],
    }
