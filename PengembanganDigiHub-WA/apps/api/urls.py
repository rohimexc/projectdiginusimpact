from django.urls import path
from . import views

app_name = "api"

urlpatterns = [
    path("", views.api_index_view, name="index"),
    path("playground/send/", views.playground_send_view, name="playground_send"),
    path("webhook/test/", views.webhook_test_view, name="webhook_test"),
    path("webhook/<int:log_id>/retry/", views.webhook_retry_view, name="webhook_retry"),
]
