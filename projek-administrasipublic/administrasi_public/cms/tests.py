import json
from django.test import TestCase, Client, RequestFactory
from django.urls import reverse
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from cms.models import Page, Menu
from cms.context_processors import cms_navigation

User = get_user_model()


class CMSModelTests(TestCase):
    def setUp(self):
        self.staff_user = User.objects.create_user(
            username='admin_staff',
            password='Password123!',
            is_staff=True
        )

    def test_page_validations(self):
        # 1. Reserved slug check
        page_reserved = Page(title='Test Admin', slug='admin', content_type='html')
        with self.assertRaises(ValidationError):
            page_reserved.full_clean()

        # 2. HTML Published without content or only whitespace/nbsp tags should raise error
        page_html_empty = Page(title='Test HTML', slug='test-html', content_type='html', status='published', html_content='<p>&nbsp;</p>')
        with self.assertRaises(ValidationError):
            page_html_empty.full_clean()

        # 2b. HTML with <script> tag should be rejected
        page_html_xss = Page(title='Test XSS', slug='test-xss', content_type='html', status='draft', html_content='<p>Hi</p><script>alert(1)</script>')
        with self.assertRaises(ValidationError):
            page_html_xss.full_clean()

        # 3. PDF without file should raise error
        page_pdf = Page(title='Test PDF', slug='test-pdf', content_type='pdf')
        with self.assertRaises(ValidationError):
            page_pdf.full_clean()

        # 4. PDF with wrong extension
        fake_txt = SimpleUploadedFile("dokumen.txt", b"isi dokumen", content_type="text/plain")
        page_wrong_pdf = Page(title='Test PDF', slug='test-pdf', content_type='pdf', pdf_file=fake_txt)
        with self.assertRaises(ValidationError):
            page_wrong_pdf.full_clean()

        # 5. External link without http/https
        page_ext = Page(title='Test Ext', slug='test-ext', content_type='external_link', external_url='ftp://siga.com')
        with self.assertRaises(ValidationError):
            page_ext.full_clean()

        # 6. Internal link without starting slash or with double slash
        page_int = Page(title='Test Int', slug='test-int', content_type='internal_link', internal_url='berita/')
        with self.assertRaises(ValidationError):
            page_int.full_clean()

        page_int_double = Page(title='Test Int 2', slug='test-int-2', content_type='internal_link', internal_url='//evil.com')
        with self.assertRaises(ValidationError):
            page_int_double.full_clean()

        # 7. File download disallowed extension check
        bad_exe = SimpleUploadedFile("malware.exe", b"MZ...", content_type="application/octet-stream")
        page_bad_dl = Page(title='Test DL', slug='test-dl', content_type='file_download', file_download=bad_exe)
        with self.assertRaises(ValidationError):
            page_bad_dl.full_clean()

    def test_menu_circular_parent_prevention(self):
        menu_a = Menu.objects.create(title='Menu A', order=1)
        menu_b = Menu.objects.create(title='Menu B', parent=menu_a, order=2)
        menu_c = Menu.objects.create(title='Menu C', parent=menu_b, order=3)

        # 1. Self parent prevention
        menu_a.parent = menu_a
        with self.assertRaises(ValidationError):
            menu_a.clean()

        # 2. Circular reference: A -> B -> C -> A (both clean and save)
        menu_a.parent = menu_c
        with self.assertRaises(ValidationError):
            menu_a.clean()
        with self.assertRaises(ValidationError):
            menu_a.save()

    def test_menu_dynamic_url_resolution_all_types(self):
        page_html = Page.objects.create(
            title='Halaman Statis',
            slug='halaman-statis',
            content_type='html',
            status='published',
            html_content='<p>Konten</p>'
        )
        page_pdf = Page.objects.create(
            title='Dokumen PDF',
            slug='dokumen-pdf',
            content_type='pdf',
            status='published',
            pdf_file=SimpleUploadedFile('panduan.pdf', b'%PDF-1.4 test', content_type='application/pdf')
        )
        page_dl = Page.objects.create(
            title='Berkas Unduh',
            slug='berkas-unduh',
            content_type='file_download',
            status='published',
            file_download=SimpleUploadedFile('formulir.docx', b'docx bytes', content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        )
        page_ext = Page.objects.create(
            title='Halaman Luar',
            slug='halaman-luar',
            content_type='external_link',
            external_url='https://siga-8.untad.ac.id'
        )
        page_int = Page.objects.create(
            title='Halaman Dalam',
            slug='halaman-dalam',
            content_type='internal_link',
            internal_url='/berita/'
        )
        page_dd = Page.objects.create(
            title='Dropdown Induk',
            slug='dropdown-induk',
            content_type='dropdown_only'
        )

        menu_html = Menu.objects.create(title='Menu HTML', page=page_html)
        menu_pdf = Menu.objects.create(title='Menu PDF', page=page_pdf)
        menu_dl = Menu.objects.create(title='Menu DL', page=page_dl)
        menu_ext = Menu.objects.create(title='Menu Ext', page=page_ext)
        menu_int = Menu.objects.create(title='Menu Int', page=page_int)
        menu_dd = Menu.objects.create(title='Menu DD', page=page_dd)
        menu_override = Menu.objects.create(title='Menu Override', url_override='https://untad.ac.id')

        self.assertEqual(menu_html.get_url(), reverse('cms_page_detail', kwargs={'slug': 'halaman-statis'}))
        self.assertEqual(menu_pdf.get_url(), reverse('cms_page_detail', kwargs={'slug': 'dokumen-pdf'}))
        self.assertEqual(menu_dl.get_url(), reverse('cms_page_detail', kwargs={'slug': 'berkas-unduh'}))
        self.assertEqual(menu_ext.get_url(), 'https://siga-8.untad.ac.id')
        self.assertEqual(menu_ext.get_target(), '_blank')
        self.assertEqual(menu_int.get_url(), '/berita/')
        self.assertEqual(menu_dd.get_url(), '#')
        self.assertEqual(menu_override.get_url(), 'https://untad.ac.id')


class CMSViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.factory = RequestFactory()
        self.staff_user = User.objects.create_user(
            username='staff_cms',
            password='StaffPassword123!',
            is_staff=True
        )
        self.published_page = Page.objects.create(
            title='Profil Mahasiswa',
            slug='profil-mahasiswa',
            content_type='html',
            status='published',
            html_content='<h2>Profil Mahasiswa FISIP</h2>'
        )
        self.draft_page = Page.objects.create(
            title='Draft Dokumen',
            slug='draft-dokumen',
            content_type='html',
            status='draft',
            html_content='<h2>Dokumen Masih Rahasia</h2>'
        )
        self.pdf_page = Page.objects.create(
            title='Kurikulum PDF',
            slug='kurikulum-pdf',
            content_type='pdf',
            status='published',
            pdf_file=SimpleUploadedFile('kurikulum.pdf', b'%PDF-1.4 content', content_type='application/pdf')
        )
        self.download_page = Page.objects.create(
            title='Unduh Formulir',
            slug='unduh-formulir',
            content_type='file_download',
            status='published',
            file_download=SimpleUploadedFile('form_kp.pdf', b'%PDF-1.4 form', content_type='application/pdf')
        )
        self.dropdown_page = Page.objects.create(
            title='Induk Dropdown',
            slug='induk-dropdown',
            content_type='dropdown_only',
            status='published'
        )

    def test_published_page_accessible(self):
        url = reverse('cms_page_detail', kwargs={'slug': 'profil-mahasiswa'})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Profil Mahasiswa FISIP')

    def test_pdf_file_download_and_dropdown_views(self):
        resp_pdf = self.client.get(reverse('cms_page_detail', kwargs={'slug': 'kurikulum-pdf'}))
        self.assertEqual(resp_pdf.status_code, 200)
        self.assertContains(resp_pdf, 'Kurikulum PDF')

        resp_dl = self.client.get(reverse('cms_page_detail', kwargs={'slug': 'unduh-formulir'}))
        self.assertEqual(resp_dl.status_code, 200)
        self.assertIn('attachment', resp_dl.get('Content-Disposition', ''))

        resp_dd = self.client.get(reverse('cms_page_detail', kwargs={'slug': 'induk-dropdown'}))
        self.assertRedirects(resp_dd, reverse('home'), fetch_redirect_response=False)

    def test_draft_page_public_404_and_staff_preview_200(self):
        url = reverse('cms_page_detail', kwargs={'slug': 'draft-dokumen'})

        # Public visitor gets 404
        response_anon = self.client.get(url)
        self.assertEqual(response_anon.status_code, 404)

        # Staff with ?preview=1 gets 200
        self.client.login(username='staff_cms', password='StaffPassword123!')
        response_staff = self.client.get(url + '?preview=1')
        self.assertEqual(response_staff.status_code, 200)
        self.assertContains(response_staff, 'Dokumen Masih Rahasia')
        self.assertContains(response_staff, 'Mode Pratinjau (Draft)')

    def test_external_and_internal_link_redirects(self):
        Page.objects.create(
            title='Redirect Ext',
            slug='redirect-ext',
            content_type='external_link',
            external_url='https://siga-8.untad.ac.id'
        )
        Page.objects.create(
            title='Redirect Int',
            slug='redirect-int',
            content_type='internal_link',
            internal_url='/event/'
        )

        resp_ext = self.client.get(reverse('cms_page_detail', kwargs={'slug': 'redirect-ext'}))
        self.assertRedirects(resp_ext, 'https://siga-8.untad.ac.id', fetch_redirect_response=False)

        resp_int = self.client.get(reverse('cms_page_detail', kwargs={'slug': 'redirect-int'}))
        self.assertRedirects(resp_int, '/event/', fetch_redirect_response=False)

    def test_multilevel_navigation_and_visibility_filtering(self):
        root = Menu.objects.create(title='Akademik', order=1, is_active=True, page=self.dropdown_page)
        lvl2 = Menu.objects.create(title='Dokumen', parent=root, order=1, is_active=True, page=self.published_page)
        lvl3 = Menu.objects.create(title='Kurikulum', parent=lvl2, order=1, is_active=True, page=self.pdf_page)
        Menu.objects.create(title='Sub Draft', parent=lvl2, order=2, is_active=True, page=self.draft_page)
        Menu.objects.create(title='Menu Nonaktif', order=2, is_active=False, page=self.published_page)

        req_anon = self.factory.get('/page/kurikulum-pdf/')
        req_anon.user = AnonymousUser()
        ctx_anon = cms_navigation(req_anon)

        menus = ctx_anon['cms_menus']
        self.assertEqual(len(menus), 1)
        self.assertEqual(menus[0].title, 'Akademik')
        self.assertTrue(menus[0].is_active_link)
        self.assertEqual(len(menus[0].children_list), 1)
        self.assertEqual([c.title for c in menus[0].children_list[0].children_list], ['Kurikulum'])

        # Staff sees Draft menu in context
        req_staff = self.factory.get('/')
        req_staff.user = self.staff_user
        ctx_staff = cms_navigation(req_staff)
        self.assertEqual(len(ctx_staff['cms_menus'][0].children_list[0].children_list), 2)

    def test_ajax_menu_reorder(self):
        m1 = Menu.objects.create(title='Menu 1', order=1)
        m2 = Menu.objects.create(title='Menu 2', order=2)

        self.client.login(username='staff_cms', password='StaffPassword123!')
        url = reverse('cms_reorder_menus')
        payload = {
            'items': [
                {'id': m1.id, 'order': 10},
                {'id': m2.id, 'order': 5},
            ]
        }
        response = self.client.post(url, data=json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 200)

        m1.refresh_from_db()
        m2.refresh_from_db()
        self.assertEqual(m1.order, 10)
        self.assertEqual(m2.order, 5)

    def test_navbar_renders_multilevel_and_admin_cms_views(self):
        root = Menu.objects.create(title='Menu Utama', order=1, is_active=True, page=self.dropdown_page)
        lvl2 = Menu.objects.create(title='Submenu Level 2', parent=root, order=1, is_active=True, page=self.published_page)
        Menu.objects.create(title='Submenu Level 3', parent=lvl2, order=1, is_active=True, page=self.pdf_page)
        Menu.objects.create(title='Menu Tersembunyi', order=2, is_active=False, page=self.published_page)
        Menu.objects.create(title='Menu Draft Publik', order=3, is_active=True, page=self.draft_page)

        resp_home = self.client.get(reverse('home'))
        self.assertEqual(resp_home.status_code, 200)
        self.assertContains(resp_home, 'Menu Utama')
        self.assertContains(resp_home, 'Submenu Level 2')
        self.assertContains(resp_home, 'Submenu Level 3')
        self.assertNotContains(resp_home, 'Menu Tersembunyi')
        self.assertNotContains(resp_home, 'Menu Draft Publik')

        User.objects.create_superuser(
            username='super_cms',
            email='super@untad.ac.id',
            password='SuperPassword123!'
        )
        self.client.login(username='super_cms', password='SuperPassword123!')
        self.assertEqual(self.client.get(reverse('admin:cms_menu_changelist')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:cms_page_changelist')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:cms_page_change', args=[self.draft_page.pk])).status_code, 200)

    def test_admin_portal_cms_crud_and_permissions(self):
        non_admin = User.objects.create_user(username='mahasiswa', password='UserPass123!', role='USER')
        self.client.login(username='mahasiswa', password='UserPass123!')
        resp_denied = self.client.get(reverse('cms_admin_menu_list'))
        self.assertRedirects(resp_denied, reverse('user_login'), fetch_redirect_response=False)

        self.client.login(username='staff_cms', password='StaffPassword123!')
        self.assertEqual(self.client.get(reverse('cms_admin_menu_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('cms_admin_page_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('cms_admin_menu_create')).status_code, 200)
        self.assertEqual(self.client.get(reverse('cms_admin_page_create')).status_code, 200)

        # Create page via Admin Portal
        resp_create_page = self.client.post(reverse('cms_admin_page_create'), {
            'title': 'Panduan Portal',
            'slug': 'panduan-portal',
            'content_type': 'html',
            'status': 'published',
            'html_content': '<p>Panduan Portal CMS</p>',
            'meta_description': 'Ringkasan panduan portal',
            'action': 'save',
        })
        self.assertRedirects(resp_create_page, reverse('cms_admin_page_list'))
        created_page = Page.objects.get(slug='panduan-portal')

        # Edit & Toggle status
        self.assertEqual(self.client.get(reverse('cms_admin_page_update', args=[created_page.pk])).status_code, 200)
        self.client.post(reverse('cms_admin_page_toggle', args=[created_page.pk]))
        created_page.refresh_from_db()
        self.assertEqual(created_page.status, 'draft')

        # Create parent and child menu via Admin Portal
        self.client.post(reverse('cms_admin_menu_create'), {
            'title': 'Menu Portal Induk',
            'target': '_self',
            'order': 1,
            'is_active': 'on',
            'url_override': '#',
        })
        parent_menu = Menu.objects.get(title='Menu Portal Induk')
        self.client.post(reverse('cms_admin_menu_create'), {
            'title': 'Submenu Portal',
            'parent': parent_menu.pk,
            'page': created_page.pk,
            'target': '_self',
            'order': 1,
            'is_active': 'on',
        })
        sub_menu = Menu.objects.get(title='Submenu Portal')
        self.assertEqual(self.client.get(reverse('cms_admin_menu_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('cms_admin_menu_update', args=[sub_menu.pk])).status_code, 200)

        # Toggle & Delete menu/page
        self.client.post(reverse('cms_admin_menu_toggle', args=[sub_menu.pk]))
        sub_menu.refresh_from_db()
        self.assertFalse(sub_menu.is_active)
        self.client.post(reverse('cms_admin_menu_delete', args=[parent_menu.pk]))
        self.assertFalse(Menu.objects.filter(pk=parent_menu.pk).exists())
        self.client.post(reverse('cms_admin_page_delete', args=[created_page.pk]))
        self.assertFalse(Page.objects.filter(pk=created_page.pk).exists())
