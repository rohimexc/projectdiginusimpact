from django import forms
from .models import WhatsAppDevice


class DeviceCreateForm(forms.ModelForm):
    """Form to register a new WhatsApp device; device_id is generated automatically."""

    class Meta:
        model = WhatsAppDevice
        fields = ("label",)
        labels = {
            "label": "Nama Perangkat",
        }
        widgets = {
            "label": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Contoh: Toko Utama / CS Sekolah",
                }
            ),
        }
