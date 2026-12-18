import io
import json
from unittest.mock import patch
import openpyxl
import pyotp
from django.test import TestCase
from django.urls import reverse

from core.mfa_utils import generate_mfa_secret, generate_recovery_codes, verify_and_consume_recovery_code
from core.models import Berita, ContentTranslation, SiteSetting
from core.security_views import sanitize_log_text
from users.models import AuditLog, User


class SecurityAndMFATests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='admin_test',
            email='admin@untad.ac.id',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.setting = SiteSetting.get_settings()

    def test_open_redirect_blocked_on_login(self):
        resp = self.client.post(
            reverse('user_login') + '?next=https://evil.example/phish',
            {'email': 'admin_test', 'password': 'StrongPassword123!'},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('admin_dashboard'))

    def test_failed_login_logged_without_password(self):
        self.client.post(reverse('user_login') + '?next=', {'email': 'admin_test', 'password': 'WrongPassword!'})
        log = AuditLog.objects.filter(aksi='Login Gagal').first()
        self.assertIsNotNone(log)
        self.assertNotIn('WrongPassword!', log.deskripsi)

    def test_sanitize_log_text_redacts_secrets(self):
        raw = 'token=abc123456 password=mysecret AIzaSyDummyKey123456789012345'
        cleaned = sanitize_log_text(raw)
        self.assertNotIn('mysecret', cleaned)
        self.assertNotIn('abc123456', cleaned)
        self.assertNotIn('AIzaSyDummyKey', cleaned)

    def test_mfa_flow_and_middleware_protection(self):
        self.setting.mfa_enabled = True
        self.setting.save()

        # Login redirects to mfa_setup when not confirmed
        resp = self.client.post(reverse('user_login'), {'email': 'admin_test', 'password': 'StrongPassword123!'})
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('mfa_setup'), resp.url)

        # Direct access to dashboard is blocked by MFARequiredMiddleware
        dash_resp = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(dash_resp.status_code, 302)
        self.assertIn(reverse('mfa_setup'), dash_resp.url)

        # Complete setup with valid TOTP
        self.admin.refresh_from_db()
        secret = self.admin.mfa_secret or generate_mfa_secret()
        self.admin.mfa_secret = secret
        self.admin.save()
        code = pyotp.TOTP(secret).now()
        setup_resp = self.client.post(reverse('mfa_setup'), {'code': code})
        self.assertEqual(setup_resp.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.mfa_is_confirmed)

    def test_recovery_code_one_time_use(self):
        plain, hashed = generate_recovery_codes(2)
        self.admin.mfa_recovery_codes = hashed
        self.admin.save()
        self.assertTrue(verify_and_consume_recovery_code(self.admin, plain[0]))
        self.assertFalse(verify_and_consume_recovery_code(self.admin, plain[0]))


class AIAssistantAndLanguageTests(TestCase):
    def setUp(self):
        self.setting = SiteSetting.get_settings()

    def test_ai_disabled_falls_back_to_whatsapp(self):
        self.setting.ai_assistant_enabled = False
        self.setting.save()
        resp = self.client.post(
            reverse('api_ai_chat'),
            data=json.dumps({'question': 'Jadwal pendaftaran?'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertFalse(data['ok'])
        self.assertTrue(data['fallback_whatsapp'])

    @patch('core.gemini_service.call_gemini_api', return_value=(True, 'Pendaftaran dibuka bulan Juli.'))
    def test_ai_enabled_returns_answer(self, mock_gemini):
        self.setting.ai_assistant_enabled = True
        self.setting.gemini_api_key = 'dummy-key'
        self.setting.save()
        resp = self.client.post(
            reverse('api_ai_chat'),
            data=json.dumps({'question': 'Kapan pendaftaran?'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])
        self.assertIn('Juli', data['answer'])

    def test_language_switcher(self):
        resp = self.client.get(reverse('set_language_pref') + '?lang=en')
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.client.session.get('site_lang'), 'en')


class ExcelTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='excel_admin',
            email='excel@untad.ac.id',
            password='StrongPassword123!',
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.client.force_login(self.admin)

    def test_excel_template_and_export_excludes_secrets(self):
        t_resp = self.client.get(reverse('excel_template', args=['user']))
        self.assertEqual(t_resp.status_code, 200)
        self.assertIn('spreadsheetml', t_resp['Content-Type'])

        e_resp = self.client.get(reverse('excel_export', args=['user']) + '?scope=all')
        self.assertEqual(e_resp.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(e_resp.content))
        headers = [c.value for c in wb.active[1]]
        self.assertNotIn('password', headers)
        self.assertNotIn('mfa_secret', headers)
        self.assertNotIn('mfa_recovery_codes', headers)
