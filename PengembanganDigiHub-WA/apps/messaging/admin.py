from django.contrib import admin
from .models import AutoReplyRule, BroadcastCampaign, BroadcastRecipient


@admin.register(AutoReplyRule)
class AutoReplyRuleAdmin(admin.ModelAdmin):
    list_display = ("keyword", "match_type", "device", "user", "is_active")
    list_filter = ("match_type", "is_active")


@admin.register(BroadcastCampaign)
class BroadcastCampaignAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "device", "status", "scheduled_at")
    list_filter = ("status",)


@admin.register(BroadcastRecipient)
class BroadcastRecipientAdmin(admin.ModelAdmin):
    list_display = ("campaign", "contact", "status", "sent_at")
    list_filter = ("status",)
