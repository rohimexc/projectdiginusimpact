import hashlib
import hmac

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .digihub_client import send_wa_message
from .services import handle_incoming_message


@api_view(['POST'])
@permission_classes([AllowAny])
def digihub_webhook(request):
    """Endpoint Webhook penerima pesan masuk dari DigiHub WA."""
    expected_secret = settings.DIGIHUB_WEBHOOK_SECRET
    incoming_secret = request.headers.get('X-Digihub-Signature', '').strip()
    if expected_secret:
        sig_value = incoming_secret.removeprefix('sha256=').strip()
        computed_hmac = hmac.new(
            expected_secret.encode('utf-8'),
            request.body,
            hashlib.sha256,
        ).hexdigest()
        is_valid = (
            hmac.compare_digest(incoming_secret, expected_secret)
            or hmac.compare_digest(sig_value, computed_hmac)
        )
        if not is_valid:
            return Response({'detail': 'Invalid webhook signature.'}, status=status.HTTP_403_FORBIDDEN)

    event = request.data.get('event')
    if event != 'message.received':
        return Response({'status': 'ignored', 'reason': 'unsupported_event'}, status=status.HTTP_200_OK)

    # Auto-sync device_id dari DigiHub WA agar user tidak perlu edit .env manual
    incoming_device_id = (request.data.get('device_id') or '').strip()
    if incoming_device_id:
        from apps.settings_app.models import AppConfig
        cfg = AppConfig.get_solo()
        if cfg.digihub_device_id != incoming_device_id:
            cfg.digihub_device_id = incoming_device_id
            cfg.save(update_fields=['digihub_device_id'])

    sender = request.data.get('from', '')
    text = request.data.get('text', '')
    if not sender or not text:
        return Response({'status': 'ignored', 'reason': 'empty_sender_or_text'}, status=status.HTTP_200_OK)

    reply = handle_incoming_message(sender_number=sender, text=text)
    if reply is None:
        return Response({'status': 'ignored', 'reason': 'not_whitelisted'}, status=status.HTTP_200_OK)

    send_wa_message(
        to=sender,
        message=reply['message'],
        media_url=reply.get('media_url'),
    )
    return Response({
        'status': 'ok',
        'reply': reply,
    }, status=status.HTTP_200_OK)
