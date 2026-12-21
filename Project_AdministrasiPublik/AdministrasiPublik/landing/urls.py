from django.urls import path, include
from . import views, views_excel
from akun.views import manajemen_user_view, audit_log_view
from akun import views_security
from django.contrib.auth import views as auth_views

app_name = 'landing'
urlpatterns = [
    path('', views.index, name='landing_home'),
    path('berita/', views.berita_list_view, name='berita_list'),
    path('berita/tambah/', views.berita_create_view, name='berita_create'),
    path("ckeditor5/", include('django_ckeditor_5.urls')),
    path('berita/<slug:slug>/', views.berita_detail_view, name='berita_detail'),
    path('berita/<slug:slug>/like/', views.berita_like_view, name='berita_like'),
    path('berita/<slug:slug>/komentar/', views.berita_komentar_view, name='berita_komentar'),
    path('berita/<slug:slug>/share/', views.berita_share_view, name='berita_share'),
    path('dashboard/berita/komentar/<int:pk>/hapus/', views.komentar_delete_view, name='komentar_delete'),
    path('berita/<slug:slug>/edit/', views.berita_update_view, name='berita_update'),
    path('berita/<slug:slug>/hapus/', views.berita_delete_view, name='berita_delete'),
    
    path('tenaga-pendidik/', views.tenaga_pendidik_beranda_view, name='tenaga_pendidik_beranda'),
    path('tenaga-pengajar/', views.dosen_beranda_view, name='dosen_beranda'),
    path('galeri-kegiatan/', views.galeri_kegiatan_view, name='galeri_list'),
    path('dashboard/tendik/', views.tenaga_pendidik_view, name='tenaga_pendidik'),
    path('dashboard/tendik/tambah/', views.tendik_create_view, name='tendik_create'),
    path('dashboard/tendik/<int:pk>/ubah/', views.tendik_update_view, name='tendik_update'),
    path('dashboard/tendik/<int:pk>/hapus/', views.tendik_delete_view, name='tendik_delete'),
    
    # --- URL HALAMAN LOGIN & ADMIN ---
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard-admin/', views.dashboard_admin_khusus, name='dashboard_admin'),
    path('dashboard/berita/', views.dashboard_berita_view, name='dashboard_berita'),
    
    # Rute Manajemen User & Audit Log
    path('dashboard/manajemen-user/', manajemen_user_view, name='manajemen_user'),
    path('dashboard/audit-log/', audit_log_view, name='audit_log'),
    path('admin-portal/user/tambah/', views.user_create_view, name='user_create'),
    path('admin-portal/user/edit/<int:pk>/', views.user_update_view, name='user_update'),
    path('admin-portal/user/hapus/<int:pk>/', views.user_delete_view, name='user_delete'),

    path('admin-portal/dosen/', views.dashboard_dosen, name='dashboard_dosen'),
    path('admin-portal/dosen/tambah/', views.dosen_create, name='dosen_create'),
    path('admin-portal/dosen/ubah/<int:pk>/', views.dosen_update, name='dosen_update'),
    path('admin-portal/dosen/hapus/<int:pk>/', views.dosen_delete, name='dosen_delete'),

    # Rute Manajemen Galeri Foto
    path('admin-portal/galeri/', views.dashboard_galeri, name='dashboard_galeri'),
    path('admin-portal/galeri/tambah/', views.galeri_create, name='galeri_create'),
    path('admin-portal/galeri/<int:pk>/ubah/', views.galeri_update, name='galeri_update'),
    path('admin-portal/galeri/<int:pk>/hapus/', views.galeri_delete, name='galeri_delete'),

    # Rute Manajemen Hero Banner
    path('admin-portal/hero/', views.dashboard_hero, name='dashboard_hero'),
    path('admin-portal/hero/tambah/', views.hero_create, name='hero_create'),
    path('admin-portal/hero/<int:pk>/ubah/', views.hero_update, name='hero_update'),
    path('admin-portal/hero/<int:pk>/hapus/', views.hero_delete, name='hero_delete'),

# --- URL PASSWORD RESET ---
    path('admin-portal/password-reset/', 
         auth_views.PasswordResetView.as_view(
             template_name='landing/User/password_reset_form.html',
             email_template_name='landing/User/password_reset_email.html',
             success_url='/admin-portal/password-reset/done/'
         ), 
         name='password_reset'),
    
    path('admin-portal/password-reset/done/', 
         auth_views.PasswordResetDoneView.as_view(
             template_name='landing/User/password_reset_done.html'
         ), 
         name='password_reset_done'),
    
    path('admin-portal/reset/<uidb64>/<token>/', 
         auth_views.PasswordResetConfirmView.as_view(
             template_name='landing/User/password_reset_confirm.html',
             success_url='/admin-portal/reset/done/'
         ), 
         name='password_reset_confirm'),
    
    path('admin-portal/reset/done/', 
         auth_views.PasswordResetCompleteView.as_view(
             template_name='landing/User/password_reset_complete.html'
         ), 
         name='password_reset_complete'),
    # URL untuk Manajemen Menu Tentang (Profil, Visi, Misi, dll)
    path('admin-portal/tentang/', views.dashboard_tentang, name='dashboard_tentang'),
    path('admin-portal/tentang/<int:pk>/edit/', views.dashboard_tentang_edit, name='dashboard_tentang_edit'),
    path('admin-portal/visi-misi-tujuan/', views.dashboard_visi_misi_tujuan, name='dashboard_visi_misi_tujuan'),
    path('admin-portal/misi/tambah/', views.misi_create, name='misi_create'),
    path('admin-portal/misi/<int:pk>/edit/', views.misi_update, name='misi_update'),
    path('admin-portal/misi/<int:pk>/hapus/', views.misi_delete, name='misi_delete'),
    path('admin-portal/tujuan/tambah/', views.tujuan_create, name='tujuan_create'),
    path('admin-portal/tujuan/<int:pk>/edit/', views.tujuan_update, name='tujuan_update'),
    path('admin-portal/tujuan/<int:pk>/hapus/', views.tujuan_delete, name='tujuan_delete'),
    path('tentang/<str:jenis>/', views.detail_tentang, name='detail_tentang'),

    # URL untuk Menu & Manajemen Akademik (SIGA-8, Kurikulum, Jadwal, RPS, Panduan)
    path('akademik/', views.akademik, name='akademik_index'),
    path('akademik/<slug:slug>/', views.detail_akademik, name='detail_akademik'),
    path('admin-portal/akademik/', views.dashboard_akademik, name='dashboard_akademik'),
    path('admin-portal/akademik/tambah/', views.akademik_create, name='akademik_create'),
    path('admin-portal/akademik/<int:pk>/edit/', views.dashboard_akademik_edit, name='dashboard_akademik_edit'),
    path('admin-portal/akademik/<int:pk>/hapus/', views.akademik_delete, name='akademik_delete'),
    path('admin-portal/akademik/<int:pk>/dokumen/tambah/', views.akademik_dokumen_add, name='akademik_dokumen_add'),
    path('admin-portal/akademik/dokumen/<int:pk>/hapus/', views.akademik_dokumen_delete, name='akademik_dokumen_delete'),

    # Rute Manajemen Event Terdekat
    path('admin-portal/event/', views.dashboard_event, name='dashboard_event'),
    path('admin-portal/event/tambah/', views.event_create, name='event_create'),
    path('admin-portal/event/<int:pk>/ubah/', views.event_update, name='event_update'),
    path('admin-portal/event/<int:pk>/hapus/', views.event_delete, name='event_delete'),

    # Rute Keamanan, MFA & Pemantauan Keamanan
    path('admin-portal/keamanan/', views_security.keamanan_view, name='keamanan'),
    path('admin-portal/pemantauan-keamanan/', views_security.pemantauan_keamanan_view, name='pemantauan_keamanan'),
    path('admin-portal/mfa/setup/', views_security.mfa_setup_view, name='mfa_setup'),
    path('admin-portal/mfa/verify/', views_security.mfa_verify_view, name='mfa_verify'),

    # Rute Terpadu Excel (.xlsx): Template, Export, & Import Atomik
    path('admin-portal/excel/<str:entity_key>/template/', views_excel.excel_template_view, name='excel_template'),
    path('admin-portal/excel/<str:entity_key>/export/', views_excel.excel_export_view, name='excel_export'),
    path('admin-portal/excel/<str:entity_key>/import/', views_excel.excel_import_view, name='excel_import'),
]