import json
import logging
import textwrap
import uuid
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


def generate_flyer_spec(topic: str, revision_instruction: str = '', current_spec: dict | None = None) -> dict:
    """Hasilkan atau revisi struktur JSON flyer modern (headline, 4 card, CTA, styling)."""
    config = AppConfig.get_solo()
    kb_text = (config.knowledge_base or '').strip()
    kb_block = f'\n\nKnowledge Base Bisnis (WAJIB dijadikan acuan fakta & gaya bahasa):\n{kb_text}\n' if kb_text else ''

    if current_spec and revision_instruction:
        prompt = (
            f'Ini JSON desain flyer saat ini:\n{json.dumps(current_spec, ensure_ascii=False)}\n'
            f'{kb_block}\n'
            f'Instruksi revisi dari user: "{revision_instruction}".\n'
            'Ubah HANYA bagian yang diminta (misal layout "grid_2x2"|"list_stack"|"split_compare"|"hero_quote"|"clean_text", '
            'highlight_words, card_shadow, cta_bg_color hex, cta_text_color hex, '
            'title_align "left"|"center", atau teks). Jika user meminta "tanpa card" / "tanpa kotak" / "polos", gunakan layout "clean_text". '
            'Balas HANYA JSON valid dengan struktur yang sama.'
        )
    else:
        prompt = (
            f'Buat konten flyer Instagram profesional untuk topik: "{topic}".'
            f'{kb_block}\n'
            'Balas HANYA dalam format JSON valid dengan key:\n'
            '- "layout": pilih SATU yang paling cocok dengan topik agar tidak monoton: '
            '"grid_2x2" (4 poin fitur), "list_stack" (langkah/tips/berita berurutan), '
            '"split_compare" (perbandingan/sebelum vs sesudah), "hero_quote" (headline besar/insight/quote), '
            'atau "clean_text" (tanpa card/kotak putih, teks langsung di atas background)\n'
            '- "headline": string (maks 8 kata, bahasa Indonesia menarik)\n'
            '- "highlight_words": array of strings (1-3 kata dari headline yang diberi warna highlight)\n'
            '- "subtitle": string (maks 16 kata)\n'
            '- "cards": array berisi tepat 4 object {"title": string (maks 3 kata), "desc": string (maks 10 kata)}\n'
            '- "cta_text": string (maks 5 kata, WAJIB spesifik & relevan dengan topik/ide konten, misal untuk edukasi: "Bagikan Info Ini ke Teman", untuk berita: "Pantau Perkembangan Terbarunya", untuk promo: "Daftar Demo Gratis Sekarang")\n'
            '- "cta_bg_color": string hex (default "#059669")\n'
            '- "cta_text_color": string hex (default "#FFFFFF", harus kontras dengan cta_bg_color)\n'
            '- "card_shadow": boolean (default false)\n'
            '- "title_align": "center" atau "left" (default "center")\n'
            '- "caption": string (caption IG bahasa Indonesia + 5 hashtag)'
        )

    raw = generate_text(
        prompt,
        system_prompt='Kamu adalah desainer flyer & social media strategist Diginus. Balas HANYA JSON valid.',
    )

    data = {}
    if raw:
        cleaned = raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                data = parsed
        except json.JSONDecodeError:
            data = {}

    base = current_spec or {}
    cards = data.get('cards') or base.get('cards') or [
        {'title': 'Otomatis & Cepat', 'desc': 'Proses kerja lebih ringkas tanpa ribet.'},
        {'title': 'Rapi & Terstruktur', 'desc': 'Semua data tersimpan aman dan mudah dipantau.'},
        {'title': 'Hemat Biaya', 'desc': 'Solusi efisien untuk kebutuhan bisnis harian.'},
        {'title': 'Siap Pakai', 'desc': 'Langsung terintegrasi dengan alur kerja tim.'},
    ]

    return {
        'layout': data.get('layout') or base.get('layout') or 'list_stack',
        'headline': data.get('headline') or base.get('headline') or topic[:60],
        'highlight_words': data.get('highlight_words') if 'highlight_words' in data else base.get('highlight_words', []),
        'subtitle': data.get('subtitle') or base.get('subtitle') or 'Solusi praktis dan terintegrasi untuk kebutuhan digital Anda.',
        'cards': cards[:4],
        'cta_text': data.get('cta_text') or base.get('cta_text') or 'Chat Admin untuk Info Lengkap',
        'cta_bg_color': data.get('cta_bg_color') or base.get('cta_bg_color') or '#059669',
        'cta_text_color': data.get('cta_text_color') or base.get('cta_text_color') or '#FFFFFF',
        'card_shadow': bool(data.get('card_shadow', base.get('card_shadow', False))),
        'title_align': data.get('title_align') or base.get('title_align') or 'center',
        'caption': data.get('caption') or base.get('caption') or f'{topic}\n\n#Diginus #Digitalisasi #BisnisDigital #Teknologi #InfoTerkini',
    }


def _hex_to_rgb(hex_color: str, fallback: tuple[int, int, int] = (20, 43, 80)) -> tuple[int, int, int]:
    """Konversi hex #RRGGBB ke tuple RGB."""
    h = (hex_color or '').strip().lstrip('#')
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except ValueError:
            pass
    return fallback


def _create_gradient_bg(width: int, height: int, c1_hex: str, c2_hex: str, mode: str = 'gradient') -> Image.Image:
    """Buat background solid atau diagonal gradient sesuai Brand Kit."""
    c1 = _hex_to_rgb(c1_hex, (20, 43, 80))
    if mode == 'solid':
        return Image.new('RGB', (width, height), c1)
    c2 = _hex_to_rgb(c2_hex, (10, 130, 158))
    base = Image.new('RGB', (width, height), c1)
    draw = ImageDraw.Draw(base)
    steps = max(width, height)
    for i in range(0, height, 4):
        t = i / max(1, height - 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        draw.rectangle([0, i, width, min(height, i + 4)], fill=(r, g, b))
    return base


def render_flyer_from_spec(spec: dict, filename: str | None = None) -> str:
    """Render flyer Instagram modern (header logo, headline highlight, 4 card, CTA) ke PNG."""
    config = AppConfig.get_solo()
    kit = config.brand_kit_json or {}
    drafts_dir = Path(settings.MEDIA_ROOT) / 'drafts'
    drafts_dir.mkdir(parents=True, exist_ok=True)

    fname = filename or f'post_{uuid.uuid4().hex[:10]}.png'
    out_path = drafts_dir / fname

    width, height = _get_canvas_size(config.design_ratio)
    bg_mode = kit.get('bg_mode', 'gradient')
    bg_c1 = kit.get('bg_color1', '#142b50')
    bg_c2 = kit.get('bg_color2', '#0a829e')
    img = _create_gradient_bg(width, height, bg_c1, bg_c2, mode=bg_mode)
    draw = ImageDraw.Draw(img)

    header_size = int(kit.get('header_size', 28) or 28)
    header_color = kit.get('header_color', '#ffffff')
    tagline_text = kit.get('tagline_text', 'Empowering Skills,\nElevating Digital Future')
    highlight_color = kit.get('highlight_color', '#FFBA49')
    top_bar_color = kit.get('top_bar_color', '#1454E9')
    cta_bg_default = kit.get('cta_bg_color', '#FFBA49')
    cta_text_color = kit.get('cta_text_color', '#ffffff')
    title_color = kit.get('title_color', '#ffffff')
    content_color = kit.get('content_color', '#cfe3f3')
    footer_text_color = kit.get('footer_text_color', '#ffffff')
    footer_bg_color = kit.get('footer_bg_color', '#0a162c')

    font_header = _load_font(header_size, bold=True)
    font_tagline = _load_font(20, bold=False)
    font_title = _load_font(50, bold=True)
    font_sub = _load_font(28, bold=False)
    font_card_title = _load_font(26, bold=True)
    font_card_desc = _load_font(21, bold=False)
    font_cta = _load_font(26, bold=True)
    font_footer = _load_font(22, bold=False)

    # Tanpa border/garis atas sesuai revisi Brand Kit

    # Header logo / badge kiri atas
    logo_drawn = False
    if config.logo_header and Path(config.logo_header.path).exists():
        try:
            logo = Image.open(config.logo_header.path).convert('RGBA')
            target_h = 64
            target_w = max(1, int(logo.width * (target_h / logo.height)))
            logo = logo.resize((target_w, target_h), Image.Resampling.LANCZOS)
            img.paste(logo, (64, 54), logo)
            logo_drawn = True
        except Exception:
            logo_drawn = False

    if not logo_drawn:
        header_label = (config.header_text or 'DIGINUS AI').strip()
        draw.text((64, 62), header_label[:24], fill=header_color, font=font_header)

    # Tagline kanan atas (abaikan jika isinya hanya kode hex warna)
    clean_tagline = (tagline_text or '').replace('\n', ' ').strip()
    if clean_tagline.startswith('#') and len(clean_tagline) <= 7:
        clean_tagline = 'Empowering Skills, Elevating Digital Future'
    tagline_lines = textwrap.wrap(clean_tagline, width=24)[:2]
    ty_tag = 60
    for tline in tagline_lines:
        tw = draw.textlength(tline, font=font_tagline)
        draw.text((width - 64 - tw, ty_tag), tline, fill=content_color, font=font_tagline)
        ty_tag += 26

    # Headline dengan highlight_words & alignment
    headline = spec.get('headline', '')
    highlight_set = {w.lower().strip('.,!?') for w in spec.get('highlight_words', [])}
    align = spec.get('title_align') or kit.get('title_align', 'center')
    lines = textwrap.wrap(headline, width=26)[:3]
    y_cursor = 185 if config.design_ratio != AppConfig.RATIO_9_16 else 240

    for line in lines:
        words = line.split()
        space_w = draw.textlength(' ', font=font_title)
        total_w = sum(draw.textlength(w, font=font_title) for w in words) + space_w * max(0, len(words) - 1)
        x_cursor = 64 if align == 'left' else (width - total_w) / 2
        for w in words:
            clean_w = w.lower().strip('.,!?')
            color = highlight_color if clean_w in highlight_set else title_color
            draw.text((x_cursor, y_cursor), w, fill=color, font=font_title)
            x_cursor += draw.textlength(w, font=font_title) + space_w
        y_cursor += 66

    # Subtitle
    y_cursor += 16
    sub_lines = textwrap.wrap(spec.get('subtitle', ''), width=48)[:2]
    for sline in sub_lines:
        sw = draw.textlength(sline, font=font_sub)
        sx = 64 if align == 'left' else (width - sw) / 2
        draw.text((sx, y_cursor), sline, fill=content_color, font=font_sub)
        y_cursor += 38

    # Dynamic Layout Section (agar tidak monoton grid 2x2)
    layout = spec.get('layout') or 'list_stack'
    cards = spec.get('cards', [])[:4]
    grid_top = y_cursor + 44
    card_shadow = spec.get('card_shadow', False)

    if layout == 'clean_text':
        # Tanpa card/kotak putih — teks langsung di atas background
        ty = grid_top + 10
        accent_hex = highlight_color or '#FFBA49'
        for idx, card in enumerate(cards):
            # Garis aksen kecil di kiri
            draw.rectangle([76, ty + 6, 84, ty + 76], fill=accent_hex)
            draw.text((104, ty + 2), f'{idx + 1}. {str(card.get("title", ""))[:38]}', fill=title_color, font=font_card_title)
            draw.text((104, ty + 42), str(card.get('desc', ''))[:64], fill=content_color, font=font_card_desc)
            ty += 116
        cta_y = ty + 32

    elif layout == 'list_stack':
        row_w = width - 128
        avail_h = max(360, (height - 190) - grid_top)
        gap_y = 18
        n_cards = max(1, len(cards))
        row_h = min(132, max(86, (avail_h - (n_cards - 1) * gap_y - 24) // n_cards))
        rx = 64
        for idx, card in enumerate(cards):
            ry = grid_top + idx * (row_h + gap_y)
            if card_shadow:
                draw.rounded_rectangle([rx + 5, ry + 6, rx + row_w + 5, ry + row_h + 6], radius=14, fill='#CBD5E1')
            draw.rounded_rectangle([rx, ry, rx + row_w, ry + row_h], radius=14, fill='#FFFFFF', outline='#DCE7F3', width=2)
            draw.rounded_rectangle([rx + 20, ry + (row_h - 52) // 2, rx + 72, ry + (row_h + 52) // 2], radius=12, fill='#0A829E')
            num_txt = str(idx + 1)
            nw = draw.textlength(num_txt, font=font_card_title)
            draw.text((rx + 46 - nw / 2, ry + (row_h - 26) // 2), num_txt, fill='#FFFFFF', font=font_card_title)
            draw.text((rx + 92, ry + 16), str(card.get('title', ''))[:40], fill='#142B50', font=font_card_title)
            draw.text((rx + 92, ry + 50), str(card.get('desc', ''))[:62], fill='#556D91', font=font_card_desc)
        cta_y = min(height - 168, grid_top + len(cards) * (row_h + gap_y) + 24)

    elif layout == 'split_compare':
        col_w = (width - 128 - 32) // 2
        col_h = 420
        for col in range(2):
            cx = 64 + col * (col_w + 32)
            cy = grid_top
            if card_shadow:
                draw.rounded_rectangle([cx + 6, cy + 8, cx + col_w + 6, cy + col_h + 8], radius=16, fill='#CBD5E1')
            draw.rounded_rectangle([cx, cy, cx + col_w, cy + col_h], radius=16, fill='#FFFFFF', outline='#DCE7F3', width=2)
            bar_color = '#0A829E' if col == 0 else '#FFBA49'
            draw.rounded_rectangle([cx, cy, cx + col_w, cy + 16], radius=8, fill=bar_color)
            pair = cards[col * 2: col * 2 + 2]
            py = cy + 44
            for item in pair:
                draw.text((cx + 28, py), str(item.get('title', ''))[:24], fill='#142B50', font=font_card_title)
                py += 40
                for dline in textwrap.wrap(str(item.get('desc', '')), width=28)[:3]:
                    draw.text((cx + 28, py), dline, fill='#556D91', font=font_card_desc)
                    py += 28
                py += 28
        cta_y = grid_top + col_h + 44

    elif layout == 'hero_quote':
        box_w = width - 128
        box_h = 340
        bx, by = 64, grid_top + 20
        if card_shadow:
            draw.rounded_rectangle([bx + 6, by + 8, bx + box_w + 6, by + box_h + 8], radius=20, fill='#CBD5E1')
        draw.rounded_rectangle([bx, by, bx + box_w, by + box_h], radius=20, fill='#FFFFFF', outline='#DCE7F3', width=2)
        draw.rectangle([bx, by + 36, bx + 10, by + box_h - 36], fill='#FFBA49')
        summary = ' • '.join(str(c.get('title', '')) for c in cards[:3])
        sy = by + 68
        for sline in textwrap.wrap(summary or spec.get('subtitle', ''), width=30)[:4]:
            sw = draw.textlength(sline, font=font_title)
            draw.text(((width - sw) / 2, sy), sline, fill='#142B50', font=font_title)
            sy += 64
        cta_y = by + box_h + 52

    else:  # grid_2x2
        card_w, card_h = 456, 210
        gap_x, gap_y = 40, 32
        start_x = (width - (card_w * 2 + gap_x)) // 2

        for idx, card in enumerate(cards):
            col = idx % 2
            row = idx // 2
            cx = start_x + col * (card_w + gap_x)
            cy = grid_top + row * (card_h + gap_y)

            if card_shadow:
                draw.rounded_rectangle([cx + 6, cy + 8, cx + card_w + 6, cy + card_h + 8], radius=16, fill='#CBD5E1')

            draw.rounded_rectangle([cx, cy, cx + card_w, cy + card_h], radius=16, fill='#FFFFFF', outline='#DCE7F3', width=2)
            # Icon badge
            draw.ellipse([cx + 24, cy + 24, cx + 62, cy + 62], fill='#E0F2FE')
            draw.ellipse([cx + 35, cy + 35, cx + 51, cy + 51], fill='#0A829E')

            draw.text((cx + 24, cy + 78), str(card.get('title', ''))[:26], fill='#142B50', font=font_card_title)
            desc_lines = textwrap.wrap(str(card.get('desc', '')), width=32)[:3]
            dy = cy + 116
            for dline in desc_lines:
                draw.text((cx + 24, dy), dline, fill='#556D91', font=font_card_desc)
                dy += 28

        cta_y = grid_top + 2 * card_h + gap_y + 42

    # CTA Button
    cta_w, cta_h = 760, 76
    cta_x = (width - cta_w) // 2
    cta_color = spec.get('cta_bg_color') or '#059669'
    draw.rounded_rectangle([cta_x, cta_y, cta_x + cta_w, cta_y + cta_h], radius=14, fill=cta_color)
    cta_text = spec.get('cta_text', 'Chat Admin untuk Gratis Demo')
    ctw = draw.textlength(cta_text, font=font_cta)
    cta_fg = spec.get('cta_text_color') or cta_text_color
    draw.text(((width - ctw) / 2, cta_y + 22), cta_text, fill=cta_fg, font=font_cta)

    # Footer bar dengan ikon sosial media
    draw.rectangle([0, height - 76, width, height], fill=footer_bg_color)
    socials = kit.get('socials') or []
    badge_colors = {
        'Instagram': ('#E1306C', 'IG'),
        'TikTok': ('#111827', 'TT'),
        'YouTube': ('#DC2626', 'YT'),
        'Facebook': ('#1877F2', 'f'),
        'WhatsApp': ('#16A34A', 'WA'),
        'Website': ('#0A829E', 'W'),
        'X / Twitter': ('#0F172A', 'X'),
        'LinkedIn': ('#0A66C2', 'in'),
    }
    if socials:
        font_badge_ico = _load_font(15, bold=True)
        items = [s for s in socials if str(s.get('handle', '')).strip()]
        item_gap = 28
        total_w = 0
        widths = []
        for s in items:
            h_txt = str(s.get('handle', '')).strip()
            tw = draw.textlength(h_txt, font=font_footer)
            iw = 32 + 8 + tw
            widths.append((s.get('platform', 'Website'), h_txt, iw))
            total_w += iw
        total_w += item_gap * max(0, len(widths) - 1)
        fx = max(24, (width - total_w) / 2)
        for plat, h_txt, iw in widths:
            bg_c, short_lbl = badge_colors.get(plat, ('#0A829E', '•'))
            by = height - 52
            x0, y0 = fx, by - 2
            x1, y1 = fx + 28, by + 26
            ic = footer_text_color
            if plat == 'Instagram':
                draw.rounded_rectangle([x0 + 4, y0 + 4, x1 - 4, y1 - 4], radius=6, outline=ic, width=2)
                draw.ellipse([x0 + 9, y0 + 9, x1 - 9, y1 - 9], outline=ic, width=2)
                draw.ellipse([x1 - 9, y0 + 7, x1 - 6, y0 + 10], fill=ic)
            elif plat == 'WhatsApp':
                draw.ellipse([x0 + 4, y0 + 4, x1 - 4, y1 - 4], outline=ic, width=2)
                draw.polygon([(x0 + 5, y1 - 5), (x0 + 11, y1 - 7), (x0 + 7, y1 - 12)], fill=ic)
            elif plat == 'Website':
                draw.ellipse([x0 + 4, y0 + 4, x1 - 4, y1 - 4], outline=ic, width=2)
                draw.line([x0 + 4, y0 + 14, x1 - 4, y0 + 14], fill=ic, width=2)
                draw.ellipse([x0 + 9, y0 + 4, x1 - 9, y1 - 4], outline=ic, width=2)
            elif plat == 'TikTok':
                # Minimalist music note icon
                draw.line([x0 + 16, y0 + 5, x0 + 16, y0 + 18], fill=ic, width=3)
                draw.line([x0 + 16, y0 + 6, x0 + 23, y0 + 9], fill=ic, width=3)
                draw.ellipse([x0 + 8, y0 + 15, x0 + 17, y0 + 24], outline=ic, width=3)
            elif plat == 'YouTube':
                draw.rounded_rectangle([x0 + 2, y0 + 6, x1 - 2, y1 - 6], radius=5, outline=ic, width=2)
                draw.polygon([(x0 + 11, y0 + 10), (x0 + 11, y1 - 10), (x1 - 8, y0 + 14)], fill=ic)
            else:
                lw = draw.textlength(short_lbl, font=font_badge_ico)
                draw.text((fx + 14 - lw / 2, by + 4), short_lbl, fill=ic, font=font_badge_ico)
            draw.text((fx + 34, by), h_txt[:28], fill=footer_text_color, font=font_footer)
            fx += iw + item_gap
    else:
        footer_label = (config.footer_text or '@diginus.id  •  Insight & Teknologi').strip()
        fw = draw.textlength(footer_label, font=font_footer)
        draw.text(((width - fw) / 2, height - 50), footer_label[:60], fill=footer_text_color, font=font_footer)

    img.save(out_path, format='PNG')
    return f'drafts/{fname}'


def generate_caption_and_visual(topic: str, revision_instruction: str = '', current_spec: dict | None = None) -> dict:
    """Hasilkan spec flyer, render PNG, dan kembalikan caption + media_url."""
    spec = generate_flyer_spec(
        topic=topic,
        revision_instruction=revision_instruction,
        current_spec=current_spec,
    )
    media_rel_path = render_flyer_from_spec(spec)
    public_base = settings.PUBLIC_MEDIA_BASE_URL.rstrip('/')
    public_url = f'{public_base}/{media_rel_path}'

    return {
        'spec': spec,
        'headline': spec['headline'],
        'subtext': spec['subtitle'],
        'caption': spec['caption'],
        'media_path': media_rel_path,
        'media_url': public_url,
    }
