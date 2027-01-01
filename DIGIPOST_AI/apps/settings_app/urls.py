from django.urls import path
from . import views

app_name = 'settings_app'

urlpatterns = [
    path('', views.config_view, name='config'),
    path('api/preview-flyer/', views.preview_flyer_api, name='preview_flyer_api'),
    path('api/buat-flyer/', views.buat_flyer_api, name='buat_flyer_api'),
    path('api/revisi-flyer/', views.revisi_flyer_api, name='revisi_flyer_api'),
    path('api/kalender/tambah/', views.tambah_kalender_api, name='tambah_kalender_api'),
    path('api/kalender/hapus/<int:post_id>/', views.hapus_kalender_api, name='hapus_kalender_api'),
    path('api/riset-ide/', views.riset_ide_api, name='riset_ide_api'),
]
