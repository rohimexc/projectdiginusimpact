import json
import feedparser

from apps.generator.services import generate_text
from apps.settings_app.models import AppConfig
from .models import ContentIdea


def fetch_rss_headlines(limit: int = 10) -> list[dict]:
    """Ambil berita terbaru dari daftar RSS di AppConfig."""
    config = AppConfig.get_solo()
    urls = [u.strip() for u in (config.rss_feeds or '').splitlines() if u.strip()]
    headlines = []
    for url in urls:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:5]:
                headlines.append({
                    'title': getattr(entry, 'title', '').strip(),
                    'link': getattr(entry, 'link', '').strip(),
                })
                if len(headlines) >= limit:
                    return headlines
        except Exception:
            continue
    return headlines


def generate_daily_ideas(count: int = 5) -> list[ContentIdea]:
    """Riset tren/berita harian dan simpan 3-5 ide konten ke database."""
    headlines = fetch_rss_headlines(limit=10)
    headline_text = '\n'.join(f'- {h["title"]}' for h in headlines) if headlines else '- Tren AI untuk UMKM Indonesia\n- Otomasi WhatsApp untuk Bisnis\n- Keamanan Data di Era Digital'

    prompt = (
        f'Berikut berita/tren terbaru:\n{headline_text}\n\n'
        f'Pilih dan buatkan {count} ide konten Instagram (Single Image) untuk Diginus. '
        'Balas HANYA dalam format JSON array of objects dengan key: "title", "angle", "format_type".'
    )
    raw = generate_text(
        prompt,
        system_prompt='Kamu adalah content researcher Diginus. Balas hanya JSON array valid.',
    )

    items = []
    if raw:
        cleaned = raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, list):
                items = parsed[:count]
        except json.JSONDecodeError:
            items = []

    if not items:
        # Fallback jika offline atau API key belum diisi
        items = [
            {
                'title': h['title'][:120] or 'Tren Teknologi Terbaru untuk Bisnis',
                'angle': 'Edukasi singkat dan tips praktis untuk audiens Diginus.',
                'format_type': 'Single Image',
                'source_url': h.get('link', ''),
            }
            for h in (headlines[:count] or [
                {'title': 'Otomasi Konten Instagram dengan AI', 'link': ''},
                {'title': 'Strategi WhatsApp Marketing untuk UMKM', 'link': ''},
                {'title': 'Tips Keamanan Akun Bisnis Digital', 'link': ''},
            ])
        ]

    created = []
    for item in items[:count]:
        idea = ContentIdea.objects.create(
            title=str(item.get('title', 'Ide Konten Diginus'))[:255],
            angle=str(item.get('angle', '')),
            format_type=str(item.get('format_type', 'Single Image'))[:50],
            source_url=str(item.get('source_url', ''))[:200],
        )
        created.append(idea)
    return created
