import requests
from django.utils import timezone

from apps.settings_app.models import AppConfig
from .models import ScheduledPost

GRAPH_API_BASE = 'https://graph.facebook.com/v21.0'


def publish_to_instagram(post: ScheduledPost) -> tuple[bool, str]:
    """Unggah Single Image ke Instagram Business/Creator via Instagram Graph API."""
    config = AppConfig.get_solo()
    token = config.ig_access_token.strip()
    ig_user_id = config.ig_business_account_id.strip()

    if not token or not ig_user_id:
        msg = 'Kredensial Instagram Graph API (Access Token / Business Account ID) belum diisi.'
        post.status = ScheduledPost.STATUS_FAILED
        post.error_message = msg
        post.save(update_fields=['status', 'error_message'])
        return False, msg

    try:
        # 1. Buat media container
        create_resp = requests.post(
            f'{GRAPH_API_BASE}/{ig_user_id}/media',
            data={
                'image_url': post.media_url,
                'caption': post.caption,
                'access_token': token,
            },
            timeout=30,
        )
        create_data = create_resp.json()
        if create_resp.status_code >= 400 or 'id' not in create_data:
            err = create_data.get('error', {}).get('message', create_resp.text)
            post.status = ScheduledPost.STATUS_FAILED
            post.error_message = f'Gagal membuat container IG: {err}'
            post.save(update_fields=['status', 'error_message'])
            return False, post.error_message

        creation_id = create_data['id']

        # 2. Publish media container
        pub_resp = requests.post(
            f'{GRAPH_API_BASE}/{ig_user_id}/media_publish',
            data={
                'creation_id': creation_id,
                'access_token': token,
            },
            timeout=30,
        )
        pub_data = pub_resp.json()
        if pub_resp.status_code >= 400 or 'id' not in pub_data:
            err = pub_data.get('error', {}).get('message', pub_resp.text)
            post.status = ScheduledPost.STATUS_FAILED
            post.error_message = f'Gagal publish IG: {err}'
            post.save(update_fields=['status', 'error_message'])
            return False, post.error_message

        post.status = ScheduledPost.STATUS_PUBLISHED
        post.ig_media_id = pub_data['id']
        post.published_at = timezone.now()
        post.error_message = ''
        post.save(update_fields=['status', 'ig_media_id', 'published_at', 'error_message'])
        return True, f'Konten berhasil tayang di Instagram (ID: {post.ig_media_id}).'

    except requests.RequestException as exc:
        post.status = ScheduledPost.STATUS_FAILED
        post.error_message = str(exc)
        post.save(update_fields=['status', 'error_message'])
        return False, str(exc)
