from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Admin configuration for custom User with quota fields."""

    list_display = (
        "username",
        "email",
        "role",
        "max_devices",
        "messages_sent_today",
        "daily_message_quota",
        "is_account_active",
    )
    list_filter = ("role", "is_account_active", "is_staff")
    fieldsets = BaseUserAdmin.fieldsets + (
        (
            "Peran & Kuota DigiHub WA",
            {
                "fields": (
                    "role",
                    "company_name",
                    "max_devices",
                    "daily_message_quota",
                    "messages_sent_today",
                    "quota_reset_date",
                    "is_account_active",
                )
            },
        ),
    )
