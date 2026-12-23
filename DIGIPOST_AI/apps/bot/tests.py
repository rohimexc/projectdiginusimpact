from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.publisher.models import ScheduledPost
from apps.settings_app.models import AppConfig


@override_settings(DIGIHUB_WEBHOOK_SECRET='test-secret')
class DigiHubWebhookFlowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.config = AppConfig.get_solo()
        self.config.whitelist_wa_numbers = '6281234567890'
        self.config.save()
        self.url = '/api/v1/webhook/digihub/'
        self.headers = {'HTTP_X_DIGIHUB_SIGNATURE': 'test-secret'}

    def _post_wa(self, sender: str, text: str, headers=None):
        return self.client.post(
            self.url,
            {
                'event': 'message.received',
                'device_id': 'diginus-bot-01',
                'from': sender,
                'message_id': 'WA_MSG_001',
                'type': 'text',
                'text': text,
            },
            format='json',
            **(headers if headers is not None else self.headers),
        )

    def test_invalid_signature_rejected(self):
        resp = self._post_wa('6281234567890', 'HELP', headers={'HTTP_X_DIGIHUB_SIGNATURE': 'wrong'})
        self.assertEqual(resp.status_code, 403)

    def test_non_whitelisted_number_ignored(self):
        resp = self._post_wa('6289999999999', 'HELP')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['status'], 'ignored')
        self.assertEqual(resp.data['reason'], 'not_whitelisted')

    def test_end_to_end_content_flow(self):
        # 1. Riset ide
        r1 = self._post_wa('6281234567890', 'RISET')
        self.assertEqual(r1.status_code, 200)
        self.assertIn('Riset Ide Konten Harian', r1.data['reply']['message'])

        # 2. Pilih ide #1 -> generate desain & caption
        r2 = self._post_wa('6281234567890', '1')
        self.assertEqual(r2.status_code, 200)
        self.assertIsNotNone(r2.data['reply']['media_url'])
        self.assertEqual(ScheduledPost.objects.count(), 1)

        # 3. Revisi
        r3 = self._post_wa('6281234567890', 'REVISI buat caption lebih santai')
        self.assertEqual(r3.status_code, 200)
        self.assertIn('Preview Revisi Siap', r3.data['reply']['message'])

        # 4. Approve
        r4 = self._post_wa('6281234567890', 'APPROVE')
        self.assertEqual(r4.status_code, 200)
        self.assertIn('Konten disetujui', r4.data['reply']['message'])

        # 5. Jadwalkan
        r5 = self._post_wa('6281234567890', 'besok jam 09.00')
        self.assertEqual(r5.status_code, 200)
        self.assertIn('Konten Berhasil Dijadwalkan', r5.data['reply']['message'])

        post = ScheduledPost.objects.first()
        self.assertEqual(post.status, ScheduledPost.STATUS_SCHEDULED)
        self.assertIsNotNone(post.scheduled_at)

    def test_switch_ai_provider_via_chat(self):
        resp = self._post_wa('6281234567890', 'PROVIDER OPENAI')
        self.assertEqual(resp.status_code, 200)
        self.config.refresh_from_db()
        self.assertEqual(self.config.ai_provider, AppConfig.PROVIDER_OPENAI)
