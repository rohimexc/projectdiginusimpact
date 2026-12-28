from django import forms
from .models import Contact, ContactLabel, MessageTemplate, normalize_wa_number


class ContactForm(forms.ModelForm):
    """Form for creating/editing a WhatsApp contact."""

    class Meta:
        model = Contact
        fields = ("name", "phone_number", "greeting", "labels", "notes")
        labels = {
            "name": "Nama Kontak",
            "phone_number": "Nomor WhatsApp",
            "greeting": "Sapaan",
            "labels": "Label / Segmen",
            "notes": "Catatan",
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Contoh: Budi Santoso"}),
            "phone_number": forms.TextInput(attrs={"class": "form-control mono", "placeholder": "081234567890 atau 6281234567890"}),
            "greeting": forms.TextInput(attrs={"class": "form-control", "placeholder": "Kak / Pak / Bu"}),
            "labels": forms.SelectMultiple(attrs={"class": "form-select", "size": "3"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 1, "placeholder": "Catatan opsional"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields["labels"].queryset = ContactLabel.objects.filter(user=user)

    def clean_phone_number(self):
        phone = normalize_wa_number(self.cleaned_data.get("phone_number", ""))
        if len(phone) < 8:
            raise forms.ValidationError("Nomor WhatsApp tidak valid (minimal 8 digit).")
        return phone


class ContactLabelForm(forms.ModelForm):
    """Form for creating a contact label/segment."""

    class Meta:
        model = ContactLabel
        fields = ("name", "color_token")
        labels = {
            "name": "Nama Label",
            "color_token": "Warna Badge",
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Contoh: Pelanggan VIP"}),
            "color_token": forms.Select(attrs={"class": "form-select"}),
        }


class MessageTemplateForm(forms.ModelForm):
    """Form for creating a reusable message template."""

    class Meta:
        model = MessageTemplate
        fields = ("title", "msg_type", "media_url", "content")
        labels = {
            "title": "Judul Template",
            "msg_type": "Tipe Pesan",
            "media_url": "URL Media (jika Gambar/File)",
            "content": "Isi Pesan / Caption",
        }
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Contoh: Follow Up Promo"}),
            "msg_type": forms.Select(attrs={"class": "form-select"}),
            "media_url": forms.URLInput(attrs={"class": "form-control mono", "placeholder": "https://domain.com/gambar.png"}),
            "content": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Halo {{sapaan}} {{nama}}, ada promo spesial untuk nomor {{nomor}}!",
                }
            ),
        }
