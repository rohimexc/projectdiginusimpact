from django.urls import path
from . import views

app_name = "devices"

urlpatterns = [
    path("", views.device_list_view, name="list"),
    path("<int:pk>/connect/", views.device_connect_view, name="connect"),
    path("<int:pk>/status/", views.device_status_api_view, name="status_api"),
    path("<int:pk>/disconnect/", views.device_disconnect_view, name="disconnect"),
    path("<int:pk>/delete/", views.device_delete_view, name="delete"),
]
