from django.urls import path
from . import views

app_name = "messaging"

urlpatterns = [
    path("send/", views.send_message_page_view, name="send"),
    path("autoreply/", views.autoreply_list_view, name="autoreply"),
    path("autoreply/simulate/", views.autoreply_simulate_view, name="autoreply_simulate"),
    path("autoreply/<int:pk>/toggle/", views.autoreply_toggle_view, name="autoreply_toggle"),
    path("autoreply/<int:pk>/delete/", views.autoreply_delete_view, name="autoreply_delete"),
    path("broadcast/", views.broadcast_list_view, name="broadcast_list"),
    path("broadcast/<int:pk>/", views.broadcast_detail_view, name="broadcast_detail"),
    path("broadcast/<int:pk>/run/", views.broadcast_run_now_view, name="broadcast_run"),
    path("broadcast/<int:pk>/retry/", views.broadcast_retry_failed_view, name="broadcast_retry"),
    path("inbox/", views.inbox_view, name="inbox"),
    path("inbox/poll/", views.inbox_poll_api_view, name="inbox_poll"),
    path("inbox/delete/", views.inbox_delete_view, name="inbox_delete"),
    path("tools/converter/", views.tool_converter_view, name="tool_converter"),
    path("tools/flyer/", views.tool_flyer_view, name="tool_flyer"),
    path("tools/invoice/", views.tool_invoice_view, name="tool_invoice"),
]
