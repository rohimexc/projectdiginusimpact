import json
from datetime import date
from io import BytesIO
from unittest.mock import patch

import pyotp
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from akun.mfa import get_or_create_mfa_device, get_plain_totp_secret
from akun.models import SecurityEvent, SecuritySettings, UserMFADevice, UserPreference, UserProfile
from akun.security import redact_sensitive_text, sanitize_html
from cms.models import GeminiConfig, Menu, Page, SiteSetting
from landing.models import AkademikPage, Berita, Dosen, EventTerdekat, MisiItem, TenagaPendidik, TentangPage, VisiMisiTujuan


class SecurityHardeningTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.regular_user = User.objects.create_user(username="mhs1", password="Password123!", is_staff=False, is_superuser=False)
        self.staff_user = User.objects.create_user(username="staf1", password="Password123!", is_staff=True, is_superuser=False)
        self.super_user = User.objects.create_superuser(username="super1", email="super1@untad.ac.id", password="Password123!")

    def test_role_access_controls(self):
        protected_staff = [
            reverse("landing:dashboard_admin"),
            reverse("landing:berita_create"),
            reverse("landing:dashboard_dosen"),
            reverse("landing:tenaga_pendidik"),
            reverse("landing:dashboard_tentang"),
            reverse("landing:dashboard_visi_misi_tujuan"),
            reverse("landing:dashboard_akademik"),
            reverse("landing:dashboard_galeri"),
            reverse("landing:dashboard_hero"),
            reverse("landing:dashboard_event"),
            reverse("landing:keamanan"),
            reverse("landing:pemantauan_keamanan"),
            reverse("cms:dashboard_terjemahan_list"),
        ]
        for url in protected_staff:
            res_anon = self.client.get(url)
            self.assertEqual(res_anon.status_code, 302, f"Anon must redirect on {url}")

        self.client.force_login(self.regular_user)
        for url in protected_staff:
            res_user = self.client.get(url)
            self.assertIn(res_user.status_code, (302, 403), f"Regular user blocked on {url}")
            if res_user.status_code == 302:
                self.assertIn(res_user.url.split("?")[0], ("/", "/login/"))

        self.client.force_login(self.staff_user)
        super_only = [
            reverse("landing:manajemen_user"),
            reverse("landing:user_create"),
            reverse("cms:dashboard_ai_settings"),
            reverse("cms:dashboard_menu_list"),
            reverse("landing:excel_export", args=["users"]),
            reverse("landing:excel_export", args=["cms_page"]),
        ]
        for url in super_only:
            res_staff = self.client.get(url)
            self.assertIn(res_staff.status_code, (302, 403), f"Non-superuser staff must be blocked on {url}")

        self.client.force_login(self.super_user)
        res_ok = self.client.get(reverse("cms:dashboard_ai_settings"))
        self.assertEqual(res_ok.status_code, 200)

    def test_open_redirect_and_rate_limit_and_no_raw_password(self):
        # Register does not store raw_password and blocks external next URL
        res_reg = self.client.post(
            reverse("landing:register"),
            {
                "nama_lengkap": "Budi Santoso",
                "username": "budi123",
                "email": "budi123@example.com",
                "password": "Password123!",
                "password_confirm": "Password123!",
                "next": "https://evil.example.com/phish",
            },
        )
        self.assertEqual(res_reg.status_code, 302)
        self.assertFalse(res_reg.url.startswith("https://evil.example.com"))
        prof = UserProfile.objects.get(user__username="budi123")
        self.assertEqual(prof.raw_password or "", "")
        self.client.logout()

        # Rate limit after 5 failed logins
        for _ in range(5):
            self.client.post(reverse("landing:login"), {"username": "super1", "password": "wrong"})
        res_limited = self.client.post(reverse("landing:login"), {"username": "super1", "password": "wrong"})
        self.assertEqual(res_limited.status_code, 429)
        self.assertTrue(SecurityEvent.objects.filter(event_type="failed_login").exists())
        self.assertTrue(SecurityEvent.objects.filter(event_type="rate_limited").exists())

        # CMS Page open redirect guard
        bad_page = Page.objects.create(title="Evil", slug="evil-link", content_type="external_link", external_url="javascript:alert(1)", status="published")
        res_bad = self.client.get(reverse("cms:page_detail", args=[bad_page.slug]))
        self.assertEqual(res_bad.status_code, 404)

    def test_html_sanitization_upload_checks_and_redaction(self):
        dirty = '<p><strong>Halo</strong> <a href="https://untad.ac.id">Link</a><img src="/media/a.jpg" onerror="alert(1)"><script>alert(9)</script></p>'
        clean = sanitize_html(dirty)
        self.assertIn("<strong>Halo</strong>", clean)
        self.assertIn("https://untad.ac.id", clean)
        self.assertNotIn("<script", clean)
        self.assertNotIn("onerror", clean)

        # Redaction removes secrets
        redacted = redact_sensitive_text("api_key=AIzaSy123456789 secret=mysecret password=pass")
        self.assertNotIn("AIzaSy123456789", redacted)
        self.assertNotIn("mysecret", redacted)
        self.assertIn("[REDACTED]", redacted)

        # Reject fake PDF & malicious SVG on SiteSetting / AkademikPage
        self.client.force_login(self.super_user)
        fake_pdf = SimpleUploadedFile("fake.pdf", b"NOT_A_PDF_HEADER", content_type="application/pdf")
        res_ak = self.client.post(
            reverse("landing:akademik_create"),
            {"judul": "Uji PDF", "slug": "uji-pdf", "file_utama": fake_pdf, "urutan": 1, "is_active": "on"},
        )
        self.assertEqual(AkademikPage.objects.filter(slug="uji-pdf").count(), 0)

        # Role-scoped security monitoring view
        SecurityEvent.objects.create(event_type="failed_login", severity="warning", summary="Login gagal anonim", target_username="super1")
        SecurityEvent.objects.create(event_type="excel_export", severity="info", actor=self.staff_user, summary="Export excel dosen")
        self.client.force_login(self.staff_user)
        res_staff_mon = self.client.get(reverse("landing:pemantauan_keamanan"))
        self.assertEqual(res_staff_mon.status_code, 200)
        self.assertNotContains(res_staff_mon, "Login gagal anonim")
        self.assertContains(res_staff_mon, "Export excel dosen")


class MFATests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser(username="mfaadmin", email="mfa@untad.ac.id", password="Password123!")

    def test_mfa_flow_setup_verify_middleware_and_recovery(self):
        sec = SecuritySettings.get_solo()
        sec.mfa_enabled = False
        sec.save()

        # MFA OFF -> straight to dashboard
        res = self.client.post(reverse("landing:login"), {"username": "mfaadmin", "password": "Password123!"})
        self.assertRedirects(res, reverse("landing:dashboard_admin"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("landing:dashboard_admin")).status_code, 200)
        self.client.logout()

        # Turn MFA ON
        sec.mfa_enabled = True
        sec.save()

        # Login without device -> redirects to mfa_setup
        res_login = self.client.post(reverse("landing:login"), {"username": "mfaadmin", "password": "Password123!"})
        self.assertRedirects(res_login, reverse("landing:mfa_setup"), fetch_redirect_response=False)

        # Direct access to dashboard or /admin/ blocked by MFA middleware before verification
        res_dash = self.client.get(reverse("landing:dashboard_admin"))
        self.assertEqual(res_dash.status_code, 302)
        self.assertIn("/admin-portal/mfa/setup/", res_dash.url)

        res_djadmin = self.client.get("/admin/")
        self.assertEqual(res_djadmin.status_code, 302)
        self.assertIn("/admin-portal/mfa/", res_djadmin.url)

        # Setup QR screen
        res_setup_get = self.client.get(reverse("landing:mfa_setup"))
        self.assertEqual(res_setup_get.status_code, 200)
        self.assertContains(res_setup_get, "data:image/png;base64,")

        device = UserMFADevice.objects.get(user=self.admin)
        secret = get_plain_totp_secret(device)
        code = pyotp.TOTP(secret).now()

        res_confirm = self.client.post(reverse("landing:mfa_setup"), {"otp_code": code})
        self.assertEqual(res_confirm.status_code, 200)
        recovery_codes = res_confirm.context["recovery_codes"]
        self.assertEqual(len(recovery_codes), 8)
        self.assertTrue(UserMFADevice.objects.get(user=self.admin).is_verified)
        self.assertEqual(self.client.get(reverse("landing:dashboard_admin")).status_code, 200)

        # Log out and test single-use recovery code flow
        self.client.logout()
        res_login2 = self.client.post(reverse("landing:login"), {"username": "mfaadmin", "password": "Password123!"})
        self.assertRedirects(res_login2, reverse("landing:mfa_verify"), fetch_redirect_response=False)

        first_rec = recovery_codes[0]
        res_rec = self.client.post(reverse("landing:mfa_verify"), {"mode": "recovery", "code": first_rec})
        self.assertRedirects(res_rec, reverse("landing:dashboard_admin"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("landing:dashboard_admin")).status_code, 200)

        # Same recovery code cannot be reused
        self.client.logout()
        self.client.post(reverse("landing:login"), {"username": "mfaadmin", "password": "Password123!"})
        res_rec_reuse = self.client.post(reverse("landing:mfa_verify"), {"mode": "recovery", "code": first_rec})
        self.assertEqual(res_rec_reuse.status_code, 200)
        self.assertFalse(self.client.session.get("mfa_verified", False))


class AIAssistantAndThemeLanguageTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.super_user = User.objects.create_superuser(username="aiadmin", email="ai@untad.ac.id", password="Password123!")

    def test_ai_off_and_on_with_fallback_and_theme_and_lang(self):
        cfg = GeminiConfig.get_solo()
        cfg.ai_enabled = False
        cfg.whatsapp_number = "6287756297493"
        cfg.save()

        # AI Off -> homepage shows direct WA link, not Tanya AI panel
        res_home_off = self.client.get(reverse("landing:landing_home"))
        self.assertEqual(res_home_off.status_code, 200)
        self.assertContains(res_home_off, "https://wa.me/6287756297493")
        self.assertNotContains(res_home_off, 'id="aiChatPanel"')
        # Default selalu terang (light) dan tidak menampilkan ikon laptop/system
        self.assertContains(res_home_off, "serverTheme = \"light\"")
        self.assertNotContains(res_home_off, 'data-theme-option="system"')
        self.assertNotContains(res_home_off, 'fa-desktop')
        self.assertNotContains(res_home_off, '{% t ')

        # Switching ID -> EN on homepage immediately renders English UI
        home_url = reverse("landing:landing_home")
        self.client.post(reverse("cms:set_language"), {"lang": "en", "next": home_url})
        res_home_en = self.client.get(home_url)
        self.assertContains(res_home_en, "Explore More")
        self.assertContains(res_home_en, "Latest News")
        self.assertContains(res_home_en, "Contact Information")
        self.assertContains(res_home_en, "Home")
        self.assertNotContains(res_home_en, '{% t ')
        self.client.post(reverse("cms:set_language"), {"lang": "id", "next": home_url})

        # Turn AI ON + encrypted key stored securely
        self.client.force_login(self.super_user)
        res_save_ai = self.client.post(
            reverse("cms:dashboard_ai_settings"),
            {
                "ai_enabled": "on",
                "translation_enabled": "on",
                "model_name": "gemini-2.5-flash",
                "api_key": "DUMMY_SECRET_KEY_VALUE_123",
                "system_instruction": "Jawab resmi prodi.",
                "greeting_id": "Halo Prodi",
                "greeting_en": "Hello Study Program",
                "whatsapp_number": "087756297493",
                "include_kontak": "on",
                "ai_daily_limit": "50",
                "translate_daily_limit": "100",
            },
        )
        self.assertEqual(res_save_ai.status_code, 302)
        res_ai_page = self.client.get(reverse("cms:dashboard_ai_settings"))
        self.assertNotContains(res_ai_page, "DUMMY_SECRET_KEY_VALUE_123")

        res_home_on = self.client.get(reverse("landing:landing_home"))
        self.assertContains(res_home_on, 'id="aiChatPanel"')
        self.assertContains(res_home_on, "Tanya AI")
        self.assertContains(res_home_on, "Hubungi via WhatsApp")

        # Mock Gemini answer + fallback marker
        with patch("cms.gemini_service._call_gemini", return_value="Program Studi berada di FISIP UNTAD."):
            res_chat = self.client.post(
                reverse("cms:ai_chat_api"),
                data=json.dumps({"message": "Dimana lokasi prodi?"}),
                content_type="application/json",
            )
            payload = res_chat.json()
            self.assertTrue(payload["ok"])
            self.assertFalse(payload["show_whatsapp"])
            self.assertIn("FISIP UNTAD", payload["answer"])

        with patch("cms.gemini_service._call_gemini", side_effect=RuntimeError("API Timeout")):
            res_fail = self.client.post(
                reverse("cms:ai_chat_api"),
                data=json.dumps({"message": "Pertanyaan error?"}),
                content_type="application/json",
            )
            fail_payload = res_fail.json()
            self.assertFalse(fail_payload["ok"])
            self.assertTrue(fail_payload["show_whatsapp"])
            self.assertEqual(fail_payload["whatsapp_url"], "https://wa.me/6287756297493")

        # Uji Koneksi endpoint
        with patch("cms.views_features.test_gemini_connection", return_value=(True, "Koneksi OK")):
            res_test = self.client.post(reverse("cms:dashboard_ai_test"), data=json.dumps({}), content_type="application/json")
            self.assertEqual(res_test.status_code, 200)
            self.assertTrue(res_test.json()["ok"])

        # Theme switcher persists session & UserPreference
        res_theme = self.client.post(reverse("cms:set_theme"), data=json.dumps({"theme": "dark"}), content_type="application/json")
        self.assertEqual(res_theme.status_code, 200)
        self.assertEqual(UserPreference.objects.get(user=self.super_user).theme, "dark")

        # Language toggle keeps exact same page + triggers fallback notice / EN display
        berita_no_en = Berita.objects.create(judul="Seminar Nasional 2026", konten="<p>Isi berita Indonesia</p>", post_date=timezone.now())
        berita_url = reverse("landing:berita_detail", args=[berita_no_en.slug])
        res_lang = self.client.post(reverse("cms:set_language"), {"lang": "en", "next": berita_url})
        self.assertRedirects(res_lang, berita_url)

        res_en_fallback = self.client.get(berita_url)
        self.assertContains(res_en_fallback, "English translation is not yet available")
        self.assertContains(res_en_fallback, "Isi berita Indonesia")

        # Mock auto-translation with HTML preservation
        with patch("cms.gemini_service._call_gemini", return_value='{"judul": "National Seminar 2026", "konten": "<p>English news with <a href=\\"https://untad.ac.id\\">link</a></p>"}'):
            res_auto = self.client.post(reverse("cms:dashboard_terjemahan_auto", args=["berita", berita_no_en.pk]))
            self.assertEqual(res_auto.status_code, 302)

        berita_no_en.refresh_from_db()
        self.assertEqual(berita_no_en.translation_status, "auto")
        self.assertEqual(berita_no_en.judul_en, "National Seminar 2026")
        res_en_ok = self.client.get(berita_url)
        self.assertContains(res_en_ok, "National Seminar 2026")
        self.assertNotContains(res_en_ok, "English translation is not yet available")


class ExcelAndRegressionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.super_user = User.objects.create_superuser(username="exadmin", email="ex@untad.ac.id", password="Password123!")
        self.client.force_login(self.super_user)

    def test_excel_template_atomic_import_preview_and_filtered_export(self):
        # 1. Template download works cleanly for multiple entities
        for ent in ("dosen", "tendik", "berita", "event", "misi", "tujuan", "akademik", "users"):
            res_tpl = self.client.get(reverse("landing:excel_template", args=[ent]))
            self.assertEqual(res_tpl.status_code, 200)
            wb = load_workbook(BytesIO(res_tpl.content))
            self.assertGreaterEqual(wb.active.max_row, 2)

        # 2. Create existing Dosen for update test
        existing_dosen = Dosen.objects.create(nama="Dr. Lama", jenis_kelamin="L", bidang_ilmu="Kebijakan", status="PNS", nip="198001012005011001", nidn="0011223344", jabatan="Lektor")

        # Build workbook with 1 create + 1 update + 1 invalid row -> atomic abort!
        wb_bad = Workbook()
        ws = wb_bad.active
        ws.append(["ID (Kosong=Baru)", "Nama Lengkap & Gelar *", "Jenis Kelamin (L/P) *", "Bidang Keilmuan *", "Status (PNS/PPPK/Non-ASN)", "NIP (18 digit)", "Pangkat / Golongan", "NUPTK (16 digit)", "NIDN (10 digit)", "NIDK (10 digit)", "Jabatan Fungsional", "Email", "Nomor WhatsApp"])
        ws.append(["", "Dr. Baru", "P", "Administrasi Publik", "Non-ASN", "", "", "", "0099887766", "", "Asisten Ahli", "baru@untad.ac.id", "081234567890"])
        ws.append([existing_dosen.id, "Dr. Diperbarui", "L", "Manajemen Publik", "PNS", "198001012005011001", "IV/a", "", "0011223344", "", "Lektor Kepala", "", ""])
        ws.append(["", "Dr. Invalid", "L", "Publik", "PNS", "123_BAD_NIP", "", "", "", "", "Lektor", "", ""])

        buf_bad = BytesIO()
        wb_bad.save(buf_bad)
        buf_bad.seek(0)
        res_prev_bad = self.client.post(
            reverse("landing:excel_import", args=["dosen"]),
            {"file": SimpleUploadedFile("dosen_bad.xlsx", buf_bad.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        d_bad = res_prev_bad.json()
        self.assertFalse(d_bad["ok"])
        self.assertEqual(d_bad["error_count"], 1)

        buf_bad.seek(0)
        res_commit_bad = self.client.post(
            reverse("landing:excel_import", args=["dosen"]),
            {"file": SimpleUploadedFile("dosen_bad.xlsx", buf_bad.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), "confirm": "1"},
        )
        self.assertFalse(res_commit_bad.json()["committed"])
        self.assertFalse(Dosen.objects.filter(nama="Dr. Baru").exists())
        existing_dosen.refresh_from_db()
        self.assertEqual(existing_dosen.nama, "Dr. Lama")

        # 3. Valid atomic import -> creates Dr. Baru & updates Dr. Lama -> Dr. Diperbarui
        wb_ok = Workbook()
        ws2 = wb_ok.active
        ws2.append(["ID (Kosong=Baru)", "Nama Lengkap & Gelar *", "Jenis Kelamin (L/P) *", "Bidang Keilmuan *", "Status (PNS/PPPK/Non-ASN)", "NIP (18 digit)", "Pangkat / Golongan", "NUPTK (16 digit)", "NIDN (10 digit)", "NIDK (10 digit)", "Jabatan Fungsional", "Email", "Nomor WhatsApp"])
        ws2.append(["", "Dr. Baru", "P", "Administrasi Publik", "Non-ASN", "", "", "", "0099887766", "", "Asisten Ahli", "baru@untad.ac.id", "081234567890"])
        ws2.append([existing_dosen.id, "Dr. Diperbarui", "L", "Manajemen Publik", "PNS", "198001012005011001", "IV/a", "", "0011223344", "", "Lektor Kepala", "", ""])
        buf_ok = BytesIO()
        wb_ok.save(buf_ok)
        buf_ok.seek(0)

        res_commit_ok = self.client.post(
            reverse("landing:excel_import", args=["dosen"]),
            {"file": SimpleUploadedFile("dosen_ok.xlsx", buf_ok.read(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), "confirm": "1"},
        )
        ok_data = res_commit_ok.json()
        self.assertTrue(ok_data["committed"])
        self.assertEqual(ok_data["new_count"], 1)
        self.assertEqual(ok_data["update_count"], 1)
        self.assertTrue(Dosen.objects.filter(nama="Dr. Baru").exists())
        existing_dosen.refresh_from_db()
        self.assertEqual(existing_dosen.nama, "Dr. Diperbarui")
        self.assertTrue(SecurityEvent.objects.filter(event_type="excel_import").exists())

        # 4. Export filtered vs all & verify no credentials in users export
        res_exp_filtered = self.client.get(reverse("landing:excel_export", args=["dosen"]) + "?mode=filtered&q=Diperbarui")
        wb_exp = load_workbook(BytesIO(res_exp_filtered.content))
        self.assertEqual(wb_exp.active.max_row, 2)  # header + 1 filtered row

        res_exp_all = self.client.get(reverse("landing:excel_export", args=["dosen"]) + "?mode=all")
        wb_all = load_workbook(BytesIO(res_exp_all.content))
        self.assertEqual(wb_all.active.max_row, 3)  # header + 2 rows

        res_exp_users = self.client.get(reverse("landing:excel_export", args=["users"]) + "?mode=all")
        wb_users = load_workbook(BytesIO(res_exp_users.content))
        headers_lower = [str(c.value).lower() for c in wb_users.active[1]]
        self.assertFalse(any("password" in h or "secret" in h or "token" in h for h in headers_lower))
        self.assertTrue(SecurityEvent.objects.filter(event_type="excel_export").exists())

    def test_dynamic_cms_menu_pdf_preview_and_table_excel_buttons(self):
        # Dynamic CMS menu + Page PDF viewer renders consistently
        pdf_file = SimpleUploadedFile("panduan.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF", content_type="application/pdf")
        page = Page.objects.create(title="Panduan Mutu", slug="panduan-mutu", content_type="pdf", file=pdf_file, status="published")
        Menu.objects.create(title="Mutu Prodi", page=page, order=1, is_active=True)

        res_home = self.client.get(reverse("landing:landing_home"))
        self.assertContains(res_home, "Mutu Prodi")

        res_page = self.client.get(reverse("cms:page_detail", args=[page.slug]))
        self.assertEqual(res_page.status_code, 200)
        try:
            self.assertContains(res_page, page.file.url)
            self.assertContains(res_page, "pdfLoadingSpinner_cmspage")
        finally:
            page.file.delete(save=False)

        # Every admin table view renders Excel action controls
        admin_urls = [
            reverse("landing:dashboard_berita"),
            reverse("landing:dashboard_dosen"),
            reverse("landing:tenaga_pendidik"),
            reverse("landing:manajemen_user"),
            reverse("landing:audit_log"),
            reverse("landing:dashboard_tentang"),
            reverse("landing:dashboard_visi_misi_tujuan"),
            reverse("landing:dashboard_akademik"),
            reverse("landing:dashboard_galeri"),
            reverse("landing:dashboard_event"),
            reverse("landing:pemantauan_keamanan"),
            reverse("cms:dashboard_menu_list"),
            reverse("cms:dashboard_page_list"),
        ]
        for url in admin_urls:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f"Admin page failed: {url}")
            self.assertContains(res, "Export Excel", msg_prefix=f"Missing Excel Export in {url}")
            self.assertContains(res, "PORTAL_THEME", msg_prefix=f"Missing Theme JS in {url}")
