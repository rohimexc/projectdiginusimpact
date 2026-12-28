from django.contrib import admin
from .models import MessageLog, WebhookLog


@admin.register(MessageLog)
class MessageLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "device", "direction", "to_or_from", "msg_type", "status", "http_status")
    list_filter = ("direction", "status", "msg_type")
    search_fields = ("to_or_from", "message", "user__username")


@admin.register(WebhookLog)
class WebhookLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "target_url", "response_status", "is_success")
    list_filter = ("is_success",)
    search_fields = ("target_url", "user__username")
