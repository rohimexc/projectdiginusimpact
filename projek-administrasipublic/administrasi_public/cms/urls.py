from django.urls import path
from .views import (
    page_detail,
    reorder_menus,
    cms_admin_menu_list,
    cms_admin_menu_create,
    cms_admin_menu_update,
    cms_admin_menu_delete,
    cms_admin_menu_toggle,
    cms_admin_page_list,
    cms_admin_page_create,
    cms_admin_page_update,
    cms_admin_page_delete,
    cms_admin_page_toggle,
)

urlpatterns = [
    # Dynamic Page Routing by Slug
    path('page/<slug:slug>/', page_detail, name='cms_page_detail'),
    # API Drag & Drop Reordering
    path('cms/api/reorder-menus/', reorder_menus, name='cms_reorder_menus'),

    # Admin Portal CMS Routes
    path('dashboard/cms/menus/', cms_admin_menu_list, name='cms_admin_menu_list'),
    path('dashboard/cms/menus/tambah/', cms_admin_menu_create, name='cms_admin_menu_create'),
    path('dashboard/cms/menus/edit/<int:pk>/', cms_admin_menu_update, name='cms_admin_menu_update'),
    path('dashboard/cms/menus/hapus/<int:pk>/', cms_admin_menu_delete, name='cms_admin_menu_delete'),
    path('dashboard/cms/menus/toggle/<int:pk>/', cms_admin_menu_toggle, name='cms_admin_menu_toggle'),

    path('dashboard/cms/pages/', cms_admin_page_list, name='cms_admin_page_list'),
    path('dashboard/cms/pages/tambah/', cms_admin_page_create, name='cms_admin_page_create'),
    path('dashboard/cms/pages/edit/<int:pk>/', cms_admin_page_update, name='cms_admin_page_update'),
    path('dashboard/cms/pages/hapus/<int:pk>/', cms_admin_page_delete, name='cms_admin_page_delete'),
    path('dashboard/cms/pages/toggle/<int:pk>/', cms_admin_page_toggle, name='cms_admin_page_toggle'),
]
