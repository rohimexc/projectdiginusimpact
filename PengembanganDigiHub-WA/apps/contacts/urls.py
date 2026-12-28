from django.urls import path
from . import views

app_name = "contacts"

urlpatterns = [
    path("", views.contacts_index_view, name="index"),
    path("export-csv/", views.contacts_export_csv_view, name="export_csv"),
    path("sample-csv/", views.contacts_sample_csv_view, name="sample_csv"),
    path("<int:pk>/edit/", views.contact_edit_view, name="contact_edit"),
    path("<int:pk>/delete/", views.contact_delete_view, name="contact_delete"),
    path("labels/<int:pk>/delete/", views.label_delete_view, name="label_delete"),
    path("templates/<int:pk>/delete/", views.template_delete_view, name="template_delete"),
]
