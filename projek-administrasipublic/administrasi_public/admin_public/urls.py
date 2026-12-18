from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views

# Import view dari core.views
from core.views import (
    home,
    galeri_list,
    berita_list,
    berita_detail,
    berita_like,
    berita_share,
    komentar_edit,
    komentar_hapus,
    berita_create,
    berita_update,
    berita_delete,
    tenaga_pendidik_list,
    tenaga_pendidik_detail,
    tenaga_kependidikan_list,
    tenaga_kependidikan_detail,
    tenaga_kependidikan_create,
    tenaga_kependidikan_update,
    tenaga_kependidikan_delete,
    dosen_create,
    dosen_update,
    dosen_delete,
    tendik_create,
    tendik_update,
    tendik_delete,
    user_register,
    user_login,
    user_logout,
    CustomPasswordResetView,
    CustomPasswordResetDoneView,
    admin_dashboard,
    admin_kelola_sambutan,
    admin_kelola_berita,
    admin_kelola_dosen,
    admin_kelola_tendik,
    admin_kelola_user,
    user_toggle_status,
    user_create,
    user_update,
    user_delete,
    admin_kelola_tentang,
    tentang_detail,
    admin_kelola_visi_misi,
    akademik_detail,
    admin_kelola_akademik,
    admin_hapus_dokumen_akademik,
    admin_kelola_galeri,
    galeri_create,
    galeri_update,
    galeri_delete,
    admin_kelola_hero,
    event_list,
    event_detail,
    admin_kelola_event,
    event_create,
    event_update,
    event_delete,
    event_toggle_status,
    admin_kelola_pengaturan,
)
from core.security_views import (
    mfa_setup,
    mfa_verify,
    admin_kelola_keamanan,
)
from core.ai_views import (
    api_ai_chat,
    api_ai_test,
    admin_kelola_ai,
)
from core.translation_views import (
    set_language_pref,
    admin_kelola_terjemahan,
)
from core.excel_views import (
    excel_template,
    excel_export,
    excel_import,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('ckeditor5/', include('django_ckeditor_5.urls')),
    path('', include('cms.urls')),

    # 1. Halaman Publik Utama
    path('', home, name='home'),
    path('galeri/', galeri_list, name='galeri_list'),
    path('event/', event_list, name='event_list'),
    path('event/<slug:slug>/', event_detail, name='event_detail'),
    # 1. Halaman Berita Publik (Mendukung lowercase 'berita/' dan uppercase 'Berita/')
    path('berita/', berita_list, name='berita_list'),
    path('berita/<int:pk>/', berita_detail, name='berita_detail'),
    path('berita/<int:pk>/like/', berita_like, name='berita_like'),
    path('berita/<int:pk>/share/', berita_share, name='berita_share'),
    # Alias backwards compatibility untuk URL berawalan huruf kapital
    path('Berita/', berita_list),
    path('Berita/<int:pk>/', berita_detail),
    path('Berita/<int:pk>/like/', berita_like),
    path('Berita/<int:pk>/share/', berita_share),

    # 2. Aksi AJAX Komentar
    path('komentar/<int:pk>/edit/', komentar_edit, name='komentar_edit'),
    path('komentar/<int:pk>/hapus/', komentar_hapus, name='komentar_hapus'),

    # 3. Publik Staf, Tentang & Akademik
    path('staf/tenaga-pengajar/', tenaga_pendidik_list, name='tenaga_pendidik_list'),
    path('staf/tenaga-pengajar/<int:pk>/', tenaga_pendidik_detail, name='tenaga_pendidik_detail'),
    path('staf/tenaga-kependidikan/', tenaga_kependidikan_list, name='tenaga_kependidikan_list'),
    path('staf/tenaga-kependidikan/<int:pk>/', tenaga_kependidikan_detail, name='tenaga_kependidikan_detail'),

    # Shortcut & Alias URL Publik untuk Staf (Dosen & Tenaga Kependidikan)
    path('kependidikan/', tenaga_kependidikan_list, name='kependidikan_list'),
    path('kependidikan/<int:pk>/', tenaga_kependidikan_detail, name='kependidikan_detail'),
    path('Kependidikan/', tenaga_kependidikan_list),
    path('Kependidikan/<int:pk>/', tenaga_kependidikan_detail),
    path('tendik/', tenaga_kependidikan_list, name='tendik_list'),
    path('tendik/<int:pk>/', tenaga_kependidikan_detail, name='tendik_detail'),
    path('Tendik/', tenaga_kependidikan_list),
    path('Tendik/<int:pk>/', tenaga_kependidikan_detail),
    path('dosen/', tenaga_pendidik_list, name='dosen_list'),
    path('dosen/<int:pk>/', tenaga_pendidik_detail, name='dosen_detail'),
    path('Dosen/', tenaga_pendidik_list),
    path('Dosen/<int:pk>/', tenaga_pendidik_detail),

    path('tentang/<str:kategori>/', tentang_detail, name='tentang_detail'),
    path('akademik/<str:kategori>/', akademik_detail, name='akademik_detail'),

    # 4. Auth
    path('register/', user_register, name='user_register'),
    path('login/', user_login, name='user_login'),
    path('logout/', user_logout, name='user_logout'),

    # Password Reset
    path('password-reset/', CustomPasswordResetView.as_view(), name='password_reset'),
    path('password-reset/done/', CustomPasswordResetDoneView.as_view(), name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='core/auth/password_reset_confirm.html',
        success_url='/password-reset-complete/'
    ), name='password_reset_confirm'),
    path('password-reset-complete/', auth_views.PasswordResetCompleteView.as_view(
        template_name='core/auth/password_reset_complete.html'
    ), name='password_reset_complete'),

    # 5. Dashboard Admin
    path('dashboard/', admin_dashboard, name='admin_dashboard'),
    path('dashboard/sambutan/', admin_kelola_sambutan, name='admin_kelola_sambutan'),
    path('dashboard/visi-misi/', admin_kelola_visi_misi, name='admin_kelola_visi_misi'),
    path('dashboard/tentang/<str:kategori>/', admin_kelola_tentang, name='admin_kelola_tentang'),
    path('dashboard/akademik/', admin_kelola_akademik, name='admin_kelola_akademik'),
    path('dashboard/akademik/<str:kategori>/', admin_kelola_akademik, name='admin_kelola_akademik_kategori'),
    path('dashboard/akademik/hapus-dokumen/<int:pk>/', admin_hapus_dokumen_akademik, name='admin_hapus_dokumen_akademik'),

    # 6. Admin Kelola Data
    path('dashboard/berita/', admin_kelola_berita, name='admin_kelola_berita'),
    path('dashboard/berita/tambah/', berita_create, name='berita_create'),
    path('dashboard/berita/edit/<int:pk>/', berita_update, name='berita_update'),
    path('dashboard/berita/hapus/<int:pk>/', berita_delete, name='berita_delete'),

    path('dashboard/dosen/', admin_kelola_dosen, name='admin_kelola_dosen'),
    path('dashboard/dosen/tambah/', dosen_create, name='dosen_create'),
    path('dashboard/dosen/edit/<int:pk>/', dosen_update, name='dosen_update'),
    path('dashboard/dosen/hapus/<int:pk>/', dosen_delete, name='dosen_delete'),

    path('dashboard/tendik/', admin_kelola_tendik, name='admin_kelola_tendik'),
    path('dashboard/tendik/tambah/', tendik_create, name='tendik_create'),
    path('dashboard/tendik/edit/<int:pk>/', tendik_update, name='tendik_update'),
    path('dashboard/tendik/hapus/<int:pk>/', tendik_delete, name='tendik_delete'),

    path('dashboard/user/', admin_kelola_user, name='admin_kelola_user'),
    path('dashboard/user/tambah/', user_create, name='user_create'),
    path('dashboard/user/edit/<int:pk>/', user_update, name='user_update'),
    path('dashboard/user/hapus/<int:pk>/', user_delete, name='user_delete'),
    path('dashboard/user/toggle/<int:pk>/', user_toggle_status, name='user_toggle_status'),

    # 7. Admin Kelola Hero (Tunggal)
    path('dashboard/hero/', admin_kelola_hero, name='admin_kelola_hero'),

    # 8. Admin Kelola Galeri (Foto & Urutan)
    path('dashboard/galeri/', admin_kelola_galeri, name='admin_kelola_galeri'),
    path('dashboard/galeri/tambah/', galeri_create, name='galeri_create'),
    path('dashboard/galeri/edit/<int:pk>/', galeri_update, name='galeri_update'),
    path('dashboard/galeri/hapus/<int:pk>/', galeri_delete, name='galeri_delete'),

    # 9. Admin Kelola Event & Agenda (Poster 4:5)
    path('dashboard/event/', admin_kelola_event, name='admin_kelola_event'),
    path('dashboard/event/tambah/', event_create, name='event_create'),
    path('dashboard/event/edit/<int:pk>/', event_update, name='event_update'),
    path('dashboard/event/hapus/<int:pk>/', event_delete, name='event_delete'),
    path('dashboard/event/toggle/<int:pk>/', event_toggle_status, name='event_toggle_status'),

    # 10. Admin Pengaturan Situs (Site Settings, Footer, Kontak, Sosmed, Tautan Cepat)
    path('dashboard/pengaturan/', admin_kelola_pengaturan, name='admin_kelola_pengaturan'),

    # 11. MFA & Keamanan
    path('mfa/setup/', mfa_setup, name='mfa_setup'),
    path('mfa/verify/', mfa_verify, name='mfa_verify'),
    path('dashboard/keamanan/', admin_kelola_keamanan, name='admin_kelola_keamanan'),
    path('manajemen/keamanan/', admin_kelola_keamanan, name='manajemen_keamanan'),

    # 12. AI Assistant Gemini & Terjemahan ID/EN
    path('api/ai/chat/', api_ai_chat, name='api_ai_chat'),
    path('api/ai/test/', api_ai_test, name='api_ai_test'),
    path('dashboard/ai/', admin_kelola_ai, name='admin_kelola_ai'),
    path('lang/set/', set_language_pref, name='set_language_pref'),
    path('dashboard/terjemahan/', admin_kelola_terjemahan, name='admin_kelola_terjemahan'),

    # 13. Excel Import/Export/Template
    path('dashboard/excel/<str:entity>/template/', excel_template, name='excel_template'),
    path('dashboard/excel/<str:entity>/export/', excel_export, name='excel_export'),
    path('dashboard/excel/<str:entity>/import/', excel_import, name='excel_import'),
]

# Static & Media URL
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)