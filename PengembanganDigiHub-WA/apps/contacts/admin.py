from django.contrib import admin
from .models import Contact, ContactLabel, MessageTemplate


@admin.register(ContactLabel)
class ContactLabelAdmin(admin.ModelAdmin):
    list_display = ("name", "color_token", "user")
    list_filter = ("color_token",)


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ("name", "phone_number", "greeting", "user", "created_at")
    search_fields = ("name", "phone_number", "user__username")


@admin.register(MessageTemplate)
class MessageTemplateAdmin(admin.ModelAdmin):
    list_display = ("title", "msg_type", "user", "created_at")
    list_filter = ("msg_type",)
