import re
from django import forms
from .models import WhatsAppDevice


class DeviceCreateForm(forms.ModelForm):
    """Form to register a new WhatsApp device with unique slug validation."""

    class Meta:
        model = WhatsAppDevice
        fields = ("label", "device_id")
        labels = {
            "label": "Nama Perangkat",
            "device_id": "Device ID",
        }
        widgets = {
            "label": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Contoh: CS Utama Diginus",
                }
            ),
            "device_id": forms.TextInput(
                attrs={
                    "class": "form-control mono",
                    "placeholder": "Contoh: diginus-bot-01",
                }
            ),
        }

    def clean_device_id(self):
        device_id = self.cleaned_data.get("device_id", "").strip().lower()
        if not re.match(r"^[a-z0-9][a-z0-9_-]*$", device_id):
            raise forms.ValidationError(
                "Device ID hanya boleh huruf kecil, angka, tanda hubung (-), atau garis bawah (_)."
            )
        return device_id
