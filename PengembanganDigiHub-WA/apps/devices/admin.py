from django.contrib import admin
from .models import WhatsAppDevice


@admin.register(WhatsAppDevice)
class WhatsAppDeviceAdmin(admin.ModelAdmin):
    list_display = ("device_id", "label", "user", "phone_number", "status", "last_seen")
    list_filter = ("status",)
    search_fields = ("device_id", "label", "phone_number", "user__username")
