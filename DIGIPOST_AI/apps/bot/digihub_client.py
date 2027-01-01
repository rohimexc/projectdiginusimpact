import logging
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def send_wa_message(to: str, message: str, media_url: str | None = None) -> tuple[bool, dict]:
    """Kirim pesan teks atau gambar ke WhatsApp melalui REST API DigiHub WA."""
    base_url = settings.DIGIHUB_API_BASE_URL.rstrip('/')
    endpoint = f'{base_url}/api/v1/messages/send'

    from apps.settings_app.models import AppConfig

    config = AppConfig.get_solo()
    device_id = (config.digihub_device_id or settings.DIGIHUB_DEVICE_ID).strip()

    payload = {
        'device_id': device_id,
        'to': to,
        'type': 'image' if media_url else 'text',
        'message': message,
    }
    if media_url:
        payload['media_url'] = media_url

    headers = {
        'Authorization': f'Bearer {settings.DIGIHUB_API_KEY}',
        'Content-Type': 'application/json',
    }

    try:
        resp = requests.post(endpoint, json=payload, headers=headers, timeout=15)
        data = resp.json() if resp.content else {}
        if resp.status_code >= 400:
            logger.warning('DigiHub WA error %s: %s', resp.status_code, data)
            return False, data
        return True, data
    except requests.RequestException as exc:
        # Aman saat DigiHub WA belum dihubungkan (mode dev/standby)
        logger.info('DigiHub WA belum terhubung (%s): %s', endpoint, exc)
        return False, {'error': str(exc)}
