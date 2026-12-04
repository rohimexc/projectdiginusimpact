import io
from PIL import Image
from django.test import TestCase, Client, override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError

from .models import (
    SiteSetting, SocialMedia, QuickLink,
    SOCIAL_PLATFORM_CHOICES, PLATFORM_ICONS, PLATFORM_FA_ICONS,
    normalize_social_platform,
)
from .forms import SocialMediaForm
from .validators import validate_favicon_file, validate_site_logo_file
from .context_processors import site_settings_processor

User = get_user_model()


class SiteSettingModelTest(TestCase):
    def setUp(self):
        self.setting = SiteSetting.get_settings()

    def test_singleton_pattern(self):
        """Memastikan hanya ada 1 record konfigurasi dengan pk=1"""
        self.assertEqual(self.setting.pk, 1)

        # Mencoba membuat instance baru dengan pk berbeda
        new_setting = SiteSetting(header_title="Test Titik Dua")
        new_setting.save()
        self.assertEqual(new_setting.pk, 1)
        self.assertEqual(SiteSetting.objects.count(), 1)

        # Delete tidak boleh menghapus instance
        new_setting.delete()
        self.assertEqual(SiteSetting.objects.count(), 1)

    def test_clean_whatsapp_property(self):
        """Memastikan konversi nomor WhatsApp ke format wa.me (628xxx) bekerja akurat"""
        self.setting.contact_whatsapp = "085330144401"
        self.assertEqual(self.setting.clean_whatsapp, "6285330144401")

        self.setting.contact_whatsapp = "+62 811-450-000"
        self.assertEqual(self.setting.clean_whatsapp, "62811450000")

        self.setting.contact_whatsapp = "85211223344"
        self.assertEqual(self.setting.clean_whatsapp, "6285211223344")

        self.setting.contact_whatsapp = ""
        self.assertEqual(self.setting.clean_whatsapp, "6285330144401")

    def test_social_media_mapping(self):
        """Memastikan mapping ikon bawaan untuk platform sosial media bekerja benar"""
        fb = SocialMedia.objects.create(
            site_setting=self.setting,
            platform='facebook',
            url='https://facebook.com/untad',
            order=1,
            is_active=True
        )
        self.assertEqual(fb.get_icon_class(), 'bi bi-facebook')
        self.assertEqual(fb.get_fa_icon_class(), 'fab fa-facebook-f')

        ig = SocialMedia.objects.create(
            site_setting=self.setting,
            platform='instagram',
            url='https://instagram.com/untad',
            order=2,
            is_active=True
        )
        self.assertEqual(ig.get_icon_class(), 'bi bi-instagram')

    def test_quick_link_urls(self):
        """Memastikan get_url() mengembalikan URL tautan web atau berkas unduhan"""
        ql_web = QuickLink.objects.create(
            site_setting=self.setting,
            title='SIGA-8',
            url='https://siga-8.untad.ac.id',
            open_in_new_tab=True
        )
        self.assertEqual(ql_web.get_url(), 'https://siga-8.untad.ac.id')
        self.assertFalse(ql_web.is_file)


class SiteSettingContextProcessorTest(TestCase):
    def setUp(self):
        self.setting = SiteSetting.get_settings()
        self.client = Client()

        # Tambahkan akun sosial media aktif dan tidak aktif
        SocialMedia.objects.create(
            site_setting=self.setting,
            platform='instagram',
            url='https://instagram.com/active',
            is_active=True
        )
        SocialMedia.objects.create(
            site_setting=self.setting,
            platform='youtube',
            url='https://youtube.com/inactive',
            is_active=False
        )
        SocialMedia.objects.create(
            site_setting=self.setting,
            platform='tiktok',
            url='',  # URL kosong
            is_active=True
        )

        QuickLink.objects.create(
            site_setting=self.setting,
            title='Link Aktif',
            url='/akademik/',
            is_active=True
        )
        QuickLink.objects.create(
            site_setting=self.setting,
            title='Link Nonaktif',
            url='/secret/',
            is_active=False
        )

    def test_context_processor_output(self):
        """Memastikan context processor hanya memuat item aktif dan terisi URL-nya"""
        class MockRequest:
            pass

        data = site_settings_processor(MockRequest())
        self.assertIn('site_settings', data)
        self.assertIn('social_medias', data)
        self.assertIn('quick_links', data)

        social_urls = [s.url for s in data['social_medias']]
        self.assertIn('https://instagram.com/active', social_urls)
        self.assertNotIn('https://youtube.com/inactive', social_urls)
        self.assertNotIn('', social_urls)

        quick_titles = [q.title for q in data['quick_links']]
        self.assertIn('Link Aktif', quick_titles)
        self.assertNotIn('Link Nonaktif', quick_titles)


class SiteSettingValidatorTest(TestCase):
    def test_favicon_validator(self):
        """Memastikan validasi ukuran file dan ekstensi favicon"""
        # Ekstensi salah
        bad_file = SimpleUploadedFile("test.exe", b"fake binary data", content_type="application/octet-stream")
        with self.assertRaises(ValidationError):
            validate_favicon_file(bad_file)

        # Ukuran melebihi 500 KB
        large_content = b"x" * (600 * 1024)
        large_file = SimpleUploadedFile("large.png", large_content, content_type="image/png")
        with self.assertRaises(ValidationError):
            validate_favicon_file(large_file)

    def test_logo_validator(self):
        """Memastikan validasi ukuran logo maksimal 2 MB"""
        large_content = b"x" * (3 * 1024 * 1024)
        large_file = SimpleUploadedFile("large_logo.png", large_content, content_type="image/png")
        with self.assertRaises(ValidationError):
            validate_site_logo_file(large_file)


class SiteSettingAdminViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            username='admin_site',
            email='admin@untad.ac.id',
            password='password123'
        )
        self.regular_user = User.objects.create_user(
            username='regular_user',
            password='password123'
        )

    def test_access_denied_for_regular_user(self):
        """User non-admin dialihkan ke login dan tidak bisa mengakses dashboard pengaturan"""
        self.client.login(username='regular_user', password='password123')
        response = self.client.get(reverse('admin_kelola_pengaturan'))
        self.assertEqual(response.status_code, 302)

    def test_access_granted_for_admin(self):
        """Admin berhasil membuka dashboard pengaturan website"""
        self.client.login(username='admin_site', password='password123')
        response = self.client.get(reverse('admin_kelola_pengaturan'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Pengaturan Website (Site Settings)')
        self.assertContains(response, 'Identitas & Header')
        self.assertContains(response, 'Pengaturan Footer')

    def test_post_update_settings(self):
        """Admin berhasil mengirimkan pembaruan konfigurasi via POST"""
        self.client.login(username='admin_site', password='password123')
        post_data = {
            'header_title': 'Administrasi Publik Unggul',
            'header_subtitle': 'FISIP Universitas Tadulako 2026',
            'footer_title': 'Administrasi Publik Footer',
            'footer_subtitle': 'FISIP UNTAD',
            'footer_description': 'Deskripsi baru yang diperbarui.',
            'footer_short_address': 'Palu, Sulawesi Tengah',
            'contact_title': 'Hubungi Kami',
            'contact_subtitle': 'Sekretariat Prodi',
            'contact_address': 'Kampus Tondo Palu',
            'contact_phone': '0451-999999',
            'contact_whatsapp': '081234567890',
            'contact_email': 'info@untad.ac.id',
            # Management forms untuk formsets
            'social-TOTAL_FORMS': '0',
            'social-INITIAL_FORMS': '0',
            'social-MIN_NUM_FORMS': '0',
            'social-MAX_NUM_FORMS': '1000',
            'quick-TOTAL_FORMS': '0',
            'quick-INITIAL_FORMS': '0',
            'quick-MIN_NUM_FORMS': '0',
            'quick-MAX_NUM_FORMS': '1000',
            'active_tab': 'identitas',
        }
        response = self.client.post(reverse('admin_kelola_pengaturan'), post_data)
        self.assertEqual(response.status_code, 302)

        setting = SiteSetting.get_settings()
        self.assertEqual(setting.header_title, 'Administrasi Publik Unggul')
        self.assertEqual(setting.clean_whatsapp, '6281234567890')

    def test_site_settings_rejects_oversized_images_and_renders_preview_guard(self):
        """Favicon > 500 KB & Logo > 2 MB ditolak form dan template memiliki revert preview"""
        from django.core.files.uploadedfile import SimpleUploadedFile
        from core.forms import SiteSettingForm

        self.client.login(username='admin_site', password='password123')
        resp = self.client.get(reverse('admin_kelola_pengaturan'))
        html = resp.content.decode('utf-8')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('data-max-bytes="512000"', html)
        self.assertIn('data-max-bytes="2097152"', html)
        self.assertIn('revertSitePreview', html)

        oversized_favicon = SimpleUploadedFile('big_fav.png', b'x' * (501 * 1024), content_type='image/png')
        oversized_logo = SimpleUploadedFile('big_logo.png', b'x' * (2 * 1024 * 1024 + 1024), content_type='image/png')
        form = SiteSettingForm(
            data={
                'header_title': 'Administrasi Publik',
                'header_subtitle': 'FISIP UNTAD',
                'footer_title': 'Administrasi Publik',
                'footer_subtitle': 'FISIP UNTAD',
                'footer_description': 'Desc',
                'footer_short_address': 'Palu',
                'contact_title': 'Kontak',
                'contact_subtitle': 'Prodi',
                'contact_address': 'Kampus',
                'contact_phone': '0451',
                'contact_whatsapp': '628123',
                'contact_email': 'info@untad.ac.id',
            },
            files={'favicon': oversized_favicon, 'header_logo': oversized_logo, 'footer_logo': oversized_logo},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('favicon', form.errors)
        self.assertIn('header_logo', form.errors)
        self.assertIn('footer_logo', form.errors)


class BeritaUrlRoutingTest(TestCase):
    def setUp(self):
        self.client = Client()

    def test_berita_url_lowercase_and_uppercase(self):
        """Memastikan baik /berita/ (lowercase) maupun /Berita/ (uppercase) dapat diakses dan tidak 404"""
        res_lower = self.client.get('/berita/')
        self.assertEqual(res_lower.status_code, 200)

        res_upper = self.client.get('/Berita/')
        self.assertEqual(res_upper.status_code, 200)

    def test_berita_slider_carousel_rendered(self):
        """Memastikan fitur slider/carousel sorotan berita dirender dengan benar seperti galeri"""
        response = self.client.get('/berita/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('sorotan_berita', response.context)
        self.assertIn('berita-sorotan-swiper', response.content.decode('utf-8'))
        self.assertIn('sorotan-berita-prev', response.content.decode('utf-8'))
        self.assertIn('sorotan-berita-next', response.content.decode('utf-8'))


class DosenJabatanAkademikTest(TestCase):
    def setUp(self):
        self.client = Client()
        from core.models import TenagaPendidik
        TenagaPendidik.objects.create(jenis='DOSEN', nama='Dosen A', bidang_ilmu='Kebijakan Publik', jabatan_fungsional='Asisten Ahli')
        TenagaPendidik.objects.create(jenis='DOSEN', nama='Dosen B', bidang_ilmu='Manajemen Publik', jabatan_fungsional='Lektor')
        TenagaPendidik.objects.create(jenis='DOSEN', nama='Dosen C', bidang_ilmu='Tata Kelola', jabatan_fungsional='Lektor Kepala')
        TenagaPendidik.objects.create(jenis='DOSEN', nama='Prof. D', bidang_ilmu='Administrasi Negara', jabatan_fungsional='Profesor', status='PROFESOR')

    def test_jabatan_akademik_choices_and_filter(self):
        from core.models import TenagaPendidik
        choices = [c[0] for c in TenagaPendidik.JABATAN_FUNGSIONAL_CHOICES]
        self.assertEqual(choices, ['Asisten Ahli', 'Lektor', 'Lektor Kepala', 'Profesor', 'Tenaga Pengajar'])

        resp = self.client.get('/dosen/')
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('Asisten Ahli (1)', html)
        self.assertIn('Lektor (1)', html)
        self.assertIn('Lektor Kepala (1)', html)
        self.assertIn('Profesor (1)', html)
        self.assertNotIn('Guru Besar', html)

        resp_prof = self.client.get('/dosen/?jabatan=Profesor')
        self.assertEqual(resp_prof.status_code, 200)
        self.assertContains(resp_prof, 'Prof. D')
        self.assertNotContains(resp_prof, 'Dosen A')


class DosenTendikFormAndKepegawaianTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(
            username='admin_kepegawaian',
            email='admin_peg@untad.ac.id',
            password='password123',
            role='Admin Prodi',
            is_staff=True,
            is_superuser=True,
        )
        from core.models import PangkatGolongan
        self.pangkat_pns = PangkatGolongan.objects.filter(kategori='PNS').first()
        self.pangkat_pppk = PangkatGolongan.objects.filter(kategori='PPPK').first()

    def test_dosen_form_preserves_leading_zero_and_validates_digits(self):
        from core.forms import DosenForm
        from core.models import TenagaPendidik

        self.assertIn('Tenaga Pengajar', [c[0] for c in TenagaPendidik.JABATAN_FUNGSIONAL_CHOICES])

        valid_form = DosenForm(data={
            'nama': 'Dr. Andi, S.Sos., M.Si.',
            'jenis_kelamin': 'L',
            'bidang_ilmu': 'Kebijakan Publik',
            'status_kepegawaian': 'PNS',
            'nip': '001980010120050110',
            'pangkat_golongan': self.pangkat_pns.pk,
            'nuptk': '0012345678901234',
            'nidn': '0001018001',
            'nidk': '0987654321',
            'jabatan_fungsional': 'Tenaga Pengajar',
            'no_hp': '081234567890',
        })
        self.assertTrue(valid_form.is_valid(), valid_form.errors)
        dosen = valid_form.save()
        self.assertEqual(dosen.jenis, 'DOSEN')
        self.assertEqual(dosen.nip, '001980010120050110')
        self.assertEqual(dosen.nuptk, '0012345678901234')
        self.assertEqual(dosen.nidn, '0001018001')
        self.assertEqual(dosen.nidk, '0987654321')
        self.assertEqual(dosen.no_hp, '081234567890')

        # Validasi jumlah digit salah & kategori pangkat salah
        invalid_form = DosenForm(data={
            'nama': 'Dosen Salah',
            'jenis_kelamin': 'P',
            'bidang_ilmu': 'Tata Kelola',
            'status_kepegawaian': 'PNS',
            'nip': '12345',
            'pangkat_golongan': self.pangkat_pppk.pk,
            'nuptk': '123',
            'nidn': '12345',
            'nidk': 'abc1234567',
        })
        self.assertFalse(invalid_form.is_valid())
        self.assertIn('nip', invalid_form.errors)
        self.assertIn('pangkat_golongan', invalid_form.errors)
        self.assertIn('nuptk', invalid_form.errors)
        self.assertIn('nidn', invalid_form.errors)
        self.assertIn('nidk', invalid_form.errors)

    def test_non_asn_clears_nip_and_pangkat_for_dosen_and_tendik(self):
        from core.forms import DosenForm, TendikForm

        dosen_non_asn = DosenForm(data={
            'nama': 'Dosen Non-ASN',
            'jenis_kelamin': 'P',
            'bidang_ilmu': 'Administrasi Negara',
            'status_kepegawaian': 'Non-ASN',
            'nip': '001980010120050110',
            'pangkat_golongan': self.pangkat_pns.pk,
            'jabatan_fungsional': 'Asisten Ahli',
        })
        self.assertTrue(dosen_non_asn.is_valid(), dosen_non_asn.errors)
        saved_dosen = dosen_non_asn.save()
        self.assertIsNone(saved_dosen.nip)
        self.assertIsNone(saved_dosen.pangkat_golongan)

        # TendikForm tidak memiliki NIDN, NIDK, NUPTK, atau jabatan fungsional
        tendik_form = TendikForm()
        for excluded in ('nidn', 'nidk', 'nuptk', 'jabatan_fungsional'):
            self.assertNotIn(excluded, tendik_form.fields)

        tendik_valid = TendikForm(data={
            'nama': 'Staf PPPK',
            'jenis_kelamin': 'L',
            'bidang_ilmu': 'Pengadministrasi Umum',
            'unit_kerja': 'Subbagian Tata Usaha FISIP',
            'status_kepegawaian': 'PPPK',
            'nip': '001995050520242110',
            'pangkat_golongan': self.pangkat_pppk.pk,
            'no_hp': '085200001234',
        })
        self.assertTrue(tendik_valid.is_valid(), tendik_valid.errors)
        saved_tendik = tendik_valid.save()
        self.assertEqual(saved_tendik.jenis, 'TENDIK')
        self.assertEqual(saved_tendik.unit_kerja, 'Subbagian Tata Usaha FISIP')
        self.assertEqual(saved_tendik.nip, '001995050520242110')
        self.assertIsNone(saved_tendik.nidn)

    def test_admin_dosen_and_tendik_views_render_dynamic_kepegawaian(self):
        self.client.login(username='admin_kepegawaian', password='password123')
        resp_dosen = self.client.get(reverse('dosen_create'))
        self.assertEqual(resp_dosen.status_code, 200)
        dosen_html = resp_dosen.content.decode('utf-8')
        self.assertIn('data-kategori="PNS"', dosen_html)
        self.assertIn('data-kategori="PPPK"', dosen_html)
        self.assertIn('pegawai-form.js', dosen_html)

        resp_tendik = self.client.get(reverse('tendik_create'))
        self.assertEqual(resp_tendik.status_code, 200)
        tendik_html = resp_tendik.content.decode('utf-8')
        self.assertIn('Unit Kerja', tendik_html)
        self.assertIn('data-kategori="PPPK"', tendik_html)
        self.assertNotIn('id_nidn', tendik_html)
        self.assertNotIn('id_nuptk', tendik_html)
        self.assertNotIn('id_nidk', tendik_html)


class PasswordResetFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='pemulihan_user',
            email='pemulihan@untad.ac.id',
            password='password123',
        )

    def test_password_reset_page_renders_auth_shell_and_views(self):
        resp = self.client.get(reverse('password_reset'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('id="view-forgot"', html)
        self.assertIn('id="view-forgot-sent"', html)
        self.assertIn('Lupa Kata Sandi?', html)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_password_reset_json_rejects_unregistered_and_invalid_email(self):
        from django.core import mail

        resp_invalid = self.client.post(
            reverse('password_reset'),
            data={'email': 'bukan-email'},
            content_type='application/json',
        )
        self.assertEqual(resp_invalid.status_code, 400)
        self.assertFalse(resp_invalid.json()['registered'])

        resp_missing = self.client.post(
            reverse('password_reset'),
            data={'email': 'tidakada@untad.ac.id'},
            content_type='application/json',
        )
        self.assertEqual(resp_missing.status_code, 404)
        self.assertFalse(resp_missing.json()['registered'])
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_password_reset_json_and_done_page_for_registered_email(self):
        from django.core import mail

        resp = self.client.post(
            reverse('password_reset'),
            data={'email': 'PEMULIHAN@untad.ac.id'},
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload['registered'])
        self.assertTrue(payload['sent'])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/password-reset-confirm/', mail.outbox[0].body)

        done_resp = self.client.get(reverse('password_reset_done'))
        self.assertEqual(done_resp.status_code, 200)
        self.assertIn('PEMULIHAN@untad.ac.id', done_resp.content.decode('utf-8'))

        complete_resp = self.client.get(reverse('password_reset_complete'))
        self.assertEqual(complete_resp.status_code, 200)
        self.assertIn('Kata Sandi Berhasil Diubah!', complete_resp.content.decode('utf-8'))


class SocialMediaFooterRenderingTests(TestCase):
    EXPECTED_PLATFORMS = [
        'facebook', 'instagram', 'whatsapp', 'tiktok', 'youtube', 'x',
        'linkedin', 'telegram', 'threads', 'pinterest', 'snapchat',
        'discord', 'reddit', 'line', 'kaskus', 'twitch',
    ]

    def setUp(self):
        self.setting = SiteSetting.get_settings()

    def test_all_16_platforms_have_valid_mappings_and_render_in_footer(self):
        choice_keys = [key for key, _ in SOCIAL_PLATFORM_CHOICES]
        for key in self.EXPECTED_PLATFORMS:
            self.assertIn(key, choice_keys)
            self.assertIn(key, PLATFORM_ICONS)
            self.assertIn(key, PLATFORM_FA_ICONS)
            self.assertTrue(PLATFORM_ICONS[key])
            self.assertTrue(PLATFORM_FA_ICONS[key])

        SocialMedia.objects.filter(site_setting=self.setting).delete()
        for idx, key in enumerate(self.EXPECTED_PLATFORMS, start=1):
            SocialMedia.objects.create(
                site_setting=self.setting,
                platform=key,
                url=f'https://example.com/{key}',
                order=idx,
                is_active=True,
            )

        # Baris tidak aktif atau URL kosong/spasi tidak boleh tampil
        SocialMedia.objects.create(
            site_setting=self.setting,
            platform='facebook',
            url='https://example.com/inactive-fb',
            order=99,
            is_active=False,
        )
        SocialMedia.objects.create(
            site_setting=self.setting,
            platform='instagram',
            url='   ',
            order=100,
            is_active=True,
        )

        resp = self.client.get(reverse('home'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('font-awesome/6.5.1/css/all.min.css', html)

        for key in self.EXPECTED_PLATFORMS:
            self.assertIn(f'https://example.com/{key}', html)
            self.assertIn(PLATFORM_FA_ICONS[key], html)

        self.assertNotIn('https://example.com/inactive-fb', html)

        # Pastikan urutan sesuai kolom Urut
        positions = [html.index(f'https://example.com/{key}') for key in self.EXPECTED_PLATFORMS]
        self.assertEqual(positions, sorted(positions))

    def test_platform_normalization_aliases_and_fallback(self):
        self.assertEqual(normalize_social_platform('  X (Twitter)  '), 'x')
        self.assertEqual(normalize_social_platform('Twitter'), 'x')
        self.assertEqual(normalize_social_platform('X'), 'x')
        self.assertEqual(normalize_social_platform('  FACEBOOK  '), 'facebook')
        self.assertEqual(normalize_social_platform('Tik Tok'), 'tiktok')
        self.assertEqual(normalize_social_platform('LINE Official'), 'line')

        sm_alias = SocialMedia.objects.create(
            site_setting=self.setting,
            platform='  Twitter ',
            url='https://x.com/untad_test',
            order=1,
            is_active=True,
        )
        self.assertEqual(sm_alias.platform, 'x')
        self.assertEqual(sm_alias.get_fa_icon_class(), 'fab fa-x-twitter')
        self.assertEqual(sm_alias.get_icon_class(), 'bi bi-twitter-x')
        self.assertEqual(sm_alias.get_platform_label(), 'X (Twitter)')

        form = SocialMediaForm(data={
            'platform': '  X (Twitter) ',
            'url': 'https://x.com/prodi',
            'order': 2,
            'is_active': True,
        })
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['platform'], 'x')

        sm_unknown = SocialMedia(
            site_setting=self.setting,
            platform='unknown_net',
            url='https://example.com/unknown',
            order=3,
            is_active=True,
        )
        self.assertEqual(sm_unknown.get_fa_icon_class(), 'fas fa-globe')
        self.assertEqual(sm_unknown.get_icon_class(), 'bi bi-globe')
        self.assertEqual(sm_unknown.get_platform_label(), 'Unknown_Net')



