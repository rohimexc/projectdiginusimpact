import base64
import logging
import os
from pathlib import Path

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def sync_post_to_gas(post) -> tuple[bool, str]:
    """Kirim data & gambar flyer ke Google Apps Script (Spreadsheet + Google Drive)."""
    from apps.settings_app.models import AppConfig

    config = AppConfig.get_solo()
    gas_url = (config.gas_web_app_url or os.getenv('GAS_WEB_APP_URL', '')).strip()
    if not gas_url:
        return False, 'GAS_WEB_APP_URL belum diisi (mode lokal).'

    image_b64 = ''
    filename = ''
    if post.media_path:
        full_path = Path(settings.MEDIA_ROOT) / post.media_path
        if full_path.exists():
            filename = full_path.name
            image_b64 = base64.b64encode(full_path.read_bytes()).decode('ascii')

    payload = {
        'topic': post.topic,
        'caption': post.caption,
        'status': post.status,
        'scheduled_at': post.scheduled_at.isoformat() if post.scheduled_at else '',
        'media_url': post.media_url,
        'filename': filename,
        'image_base64': image_b64,
    }

    try:
        resp = requests.post(gas_url, json=payload, timeout=30)
        if resp.status_code == 200:
            data = resp.json() if resp.content else {}
            return True, data.get('drive_url', '')
        return False, f'HTTP {resp.status_code}: {resp.text[:200]}'
    except Exception as exc:
        logger.warning('Sync ke Google Apps Script gagal: %s', exc)
        return False, str(exc)
