"""
Root URL configuration for DigiHub WA.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from apps.api.views import internal_wa_webhook_view, send_message_api_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.accounts.urls")),
    path("devices/", include("apps.devices.urls")),
    path("contacts/", include("apps.contacts.urls")),
    path("messaging/", include("apps.messaging.urls")),
    path("hub/", include("apps.hub.urls")),
    path("api-webhook/", include("apps.api.urls")),
    path("api/v1/messages/send", send_message_api_view, name="api_send_message"),
    path("api/internal/wa-webhook/", internal_wa_webhook_view, name="internal_wa_webhook"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
