import base64
import json
import logging
import textwrap
import uuid
from io import BytesIO
from pathlib import Path

from django.conf import settings
from PIL import Image, ImageDraw, ImageFont

from apps.settings_app.models import AppConfig

logger = logging.getLogger(__name__)


def generate_text(prompt: str, system_prompt: str = '') -> str:
    """Panggil AI provider aktif (Gemini atau OpenAI) sesuai AppConfig."""
    config = AppConfig.get_solo()
    provider = config.ai_provider

    try:
        if provider == AppConfig.PROVIDER_OPENAI and config.openai_api_key:
            from openai import OpenAI

            client = OpenAI(api_key=config.openai_api_key)
            messages = []
            if system_prompt:
                messages.append({'role': 'system', 'content': system_prompt})
            messages.append({'role': 'user', 'content': prompt})
            resp = client.chat.completions.create(
                model='gpt-4o-mini',
                messages=messages,
                temperature=0.7,
            )
            return (resp.choices[0].message.content or '').strip()

        if provider == AppConfig.PROVIDER_GEMINI and config.gemini_api_key:
            from google import genai

            client = genai.Client(api_key=config.gemini_api_key)
            full_prompt = f'{system_prompt}\n\n{prompt}'.strip() if system_prompt else prompt
            resp = client.models.generate_content(
                model='gemini-3.5-flash-lite',
                contents=full_prompt,
            )
            return (resp.text or '').strip()
    except Exception as exc:
        logger.warning('AI provider (%s) error, menggunakan fallback: %s', provider, exc)

    # Fallback aman saat API key belum diisi atau gagal (mode dev/testing)
    return ''


def _load_font(size: int, bold: bool = False):
    """Muat font sistem atau fallback ke default Pillow."""
    candidates = [
        'C:/Windows/Fonts/arialbd.ttf' if bold else 'C:/Windows/Fonts/arial.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _get_canvas_size(ratio: str) -> tuple[int, int]:
    """Kembalikan ukuran piksel Instagram sesuai rasio yang dipilih."""
    if ratio == AppConfig.RATIO_9_16:
        return (1080, 1920)
    if ratio == AppConfig.RATIO_1_1:
        return (1080, 1080)
    return (1080, 1350)  # Default 4:5 (Post IG)


def _generate_ai_background(topic: str, config: AppConfig) -> Image.Image | None:
    """Hasilkan gambar latar belakang AI (Gemini / OpenAI) sesuai tema warna & catatan."""
    provider = config.ai_provider
    theme_hint = config.color_theme or 'Diginus Navy & Gold'
    notes_hint = f' Style notes: {config.design_notes}.' if config.design_notes else ''
    prompt = (
        f'Modern Instagram flyer background illustration about "{topic}". '
        f'Color palette: {theme_hint}.{notes_hint} '
        'Clean composition, no text, no words, no letters, high contrast, professional.'
    )

    try:
        if provider == AppConfig.PROVIDER_GEMINI and config.gemini_api_key:
            from google import genai

            client = genai.Client(api_key=config.gemini_api_key)
            resp = client.models.generate_content(
                model='gemini-2.5-flash-image',
                contents=prompt,
                config={'response_modalities': ['IMAGE']},
            )
            for candidate in getattr(resp, 'candidates', []) or []:
                for part in getattr(candidate.content, 'parts', []) or []:
                    inline = getattr(part, 'inline_data', None)
                    if inline and getattr(inline, 'data', None):
                        return Image.open(BytesIO(inline.data)).convert('RGB')

        if provider == AppConfig.PROVIDER_OPENAI and config.openai_api_key:
            from openai import OpenAI

            client = OpenAI(api_key=config.openai_api_key)
            size = '1024x1536' if config.design_ratio in (AppConfig.RATIO_4_5, AppConfig.RATIO_9_16) else '1024x1024'
            resp = client.images.generate(
                model='gpt-image-1',
                prompt=prompt,
                size=size,
            )
            b64 = resp.data[0].b64_json
            if b64:
                return Image.open(BytesIO(base64.b64decode(b64))).convert('RGB')
    except Exception as exc:
        logger.warning('AI image generation (%s) gagal, pakai background solid: %s', provider, exc)

    return None


def generate_post_design(headline: str, subtext: str = '', filename: str | None = None, topic: str = '') -> str:
    """Buat gambar flyer Instagram (4:5, 9:16, atau 1:1) dengan logo header, footer & tema Diginus."""
    config = AppConfig.get_solo()
    drafts_dir = Path(settings.MEDIA_ROOT) / 'drafts'
    drafts_dir.mkdir(parents=True, exist_ok=True)

    fname = filename or f'post_{uuid.uuid4().hex[:10]}.png'
    out_path = drafts_dir / fname

    width, height = _get_canvas_size(config.design_ratio)
    bg_img = _generate_ai_background(topic or headline, config)
    if bg_img is not None:
        img = bg_img.resize((width, height), Image.Resampling.LANCZOS).convert('RGBA')
        overlay = Image.new('RGBA', (width, height), (15, 15, 20, 95))
        img = Image.alpha_composite(img, overlay).convert('RGB')
    else:
        img = Image.new('RGB', (width, height), '#142B50')  # Diginus Navy

    draw = ImageDraw.Draw(img)

    # Aksen geometris brand Diginus
    draw.rectangle([0, 0, width, 24], fill='#0A829E')  # Teal top bar
    draw.rectangle([0, height - 24, width, height], fill='#FFBA49')  # Gold bottom bar

    font_badge = _load_font(26, bold=True)
    font_title = _load_font(56, bold=True)
    font_sub = _load_font(34, bold=False)
    font_footer = _load_font(24, bold=False)

    # Logo header (gambar jika diupload, atau badge teks)
    logo_drawn = False
    if config.logo_header and Path(config.logo_header.path).exists():
        try:
            logo = Image.open(config.logo_header.path).convert('RGBA')
            target_h = 72
            target_w = max(1, int(logo.width * (target_h / logo.height)))
            logo = logo.resize((target_w, target_h), Image.Resampling.LANCZOS)
            img.paste(logo, (72, 84), logo)
            logo_drawn = True
        except Exception:
            logo_drawn = False

    if not logo_drawn:
        header_label = (config.header_text or 'DIGINUS AI').strip()
        draw.rounded_rectangle([64, 96, 340, 152], radius=12, fill='#1454E9')
        draw.text((88, 108), header_label[:20], fill='#FFFFFF', font=font_badge)

    wrapped_title = textwrap.wrap(headline.strip(), width=24)[:5]
    y_cursor = 260 if config.design_ratio == AppConfig.RATIO_9_16 else 240
    for line in wrapped_title:
        draw.text((72, y_cursor), line, fill='#F0F7FC', font=font_title)
        y_cursor += 76

    if subtext:
        y_cursor += 30
        wrapped_sub = textwrap.wrap(subtext.strip(), width=38)[:4]
        for line in wrapped_sub:
            draw.text((72, y_cursor), line, fill='#CFE3F3', font=font_sub)
            y_cursor += 48

    footer_label = (config.footer_text or '@diginus.id  •  Insight & Teknologi').strip()
    draw.text((72, height - 96), footer_label[:60], fill='#FFBA49', font=font_footer)
    img.save(out_path, format='PNG')
    return f'drafts/{fname}'


def generate_caption_and_visual(topic: str, revision_instruction: str = '') -> dict:
    """Hasilkan headline visual, caption Instagram, dan file gambar draft."""
    prompt = (
        f'Topik konten Instagram: "{topic}".\n'
        f'Instruksi revisi (jika ada): "{revision_instruction}".\n'
        'Balas HANYA dalam format JSON valid dengan key: '
        '"headline" (maks 8 kata, bahasa Indonesia menarik), '
        '"subtext" (maks 15 kata), '
        '"image_prompt" (deskripsi visual detail dalam bahasa Inggris untuk AI image generator, tanpa teks/tulisan), dan '
        '"caption" (caption Instagram bahasa Indonesia yang engaging + 5 hashtag relevan).'
    )
    raw = generate_text(
        prompt,
        system_prompt='Kamu adalah social media strategist untuk Diginus. Gunakan bahasa Indonesia yang jelas dan profesional.',
    )

    data = {}
    if raw:
        cleaned = raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            data = {}

    headline = data.get('headline') or topic[:60]
    subtext = data.get('subtext') or (revision_instruction[:80] if revision_instruction else 'Insight digital terbaru untuk bisnis Anda.')
    caption = data.get('caption') or (
        f'{topic}\n\n'
        f'{"Catatan revisi: " + revision_instruction + chr(10) + chr(10) if revision_instruction else ""}'
        'Bagaimana pendapatmu? Tulis di kolom komentar!\n\n'
        '#Diginus #Teknologi #BisnisDigital #AI #KontenOtomatis'
    )

    image_prompt = data.get('image_prompt') or topic
    media_rel_path = generate_post_design(headline=headline, subtext=subtext, topic=image_prompt)
    public_base = settings.PUBLIC_MEDIA_BASE_URL.rstrip('/')
    public_url = f'{public_base}/{media_rel_path}'

    return {
        'headline': headline,
        'subtext': subtext,
        'caption': caption,
        'media_path': media_rel_path,
        'media_url': public_url,
    }
