from django import forms
from apps.accounts.models import User


class WebhookConfigForm(forms.ModelForm):
    """Form to configure outgoing DigiPost AI webhook URL."""

    class Meta:
        model = User
        fields = ("webhook_url",)
        labels = {
            "webhook_url": "URL Webhook DigiPost AI",
        }
        widgets = {
            "webhook_url": forms.URLInput(
                attrs={
                    "class": "form-control mono",
                    "placeholder": "https://post.domain-diginus.com/api/webhook/digihub/",
                }
            ),
        }
