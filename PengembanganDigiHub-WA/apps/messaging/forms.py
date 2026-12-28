from django import forms
from django.utils import timezone
from apps.contacts.models import ContactLabel
from apps.devices.models import WhatsAppDevice
from .models import AutoReplyRule, BroadcastCampaign


class AutoReplyRuleForm(forms.ModelForm):
    """Form for creating a keyword auto-reply rule."""

    class Meta:
        model = AutoReplyRule
        fields = ("device", "keyword", "match_type", "reply_text", "is_active", "use_ai_fallback")
        labels = {
            "device": "Perangkat WA",
            "keyword": "Kata Kunci",
            "match_type": "Tipe Pencocokan",
            "reply_text": "Pesan Balasan",
            "is_active": "Aktifkan Aturan",
            "use_ai_fallback": "Dukungan Balasan AI (Opsional)",
        }
        widgets = {
            "device": forms.Select(attrs={"class": "form-select"}),
            "keyword": forms.TextInput(attrs={"class": "form-control", "placeholder": "Contoh: harga, info, revisi"}),
            "match_type": forms.Select(attrs={"class": "form-select"}),
            "reply_text": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Terima kasih telah menghubungi kami..."}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "use_ai_fallback": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            devices = WhatsAppDevice.objects.filter(user=user)
            self.fields["device"].queryset = devices
            self.fields["device"].empty_label = None


class BroadcastCampaignForm(forms.ModelForm):
    """Form for creating a scheduled anti-ban broadcast campaign."""

    class Meta:
        model = BroadcastCampaign
        fields = (
            "device",
            "title",
            "target_label",
            "message_content",
            "media_url",
            "scheduled_at",
            "delay_min_sec",
            "delay_max_sec",
        )
        labels = {
            "device": "Perangkat Pengirim",
            "title": "Judul Campaign",
            "target_label": "Target Label / Segmen (Kosong = Semua Kontak)",
            "message_content": "Isi Pesan Broadcast",
            "media_url": "URL Gambar (Opsional)",
            "scheduled_at": "Jadwal Kirim",
            "delay_min_sec": "Jeda Minimal (detik)",
            "delay_max_sec": "Jeda Maksimal (detik)",
        }
        widgets = {
            "device": forms.Select(attrs={"class": "form-select"}),
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Contoh: Promo Akhir Tahun"}),
            "target_label": forms.Select(attrs={"class": "form-select"}),
            "message_content": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Halo {{sapaan}} {{nama}}, kami ada info terbaru!",
                }
            ),
            "media_url": forms.URLInput(attrs={"class": "form-control mono", "placeholder": "https://domain.com/promo.png"}),
            "scheduled_at": forms.DateTimeInput(
                attrs={"class": "form-control mono", "type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
            "delay_min_sec": forms.NumberInput(attrs={"class": "form-control mono", "min": 1}),
            "delay_max_sec": forms.NumberInput(attrs={"class": "form-control mono", "min": 1}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            devices = WhatsAppDevice.objects.filter(user=user)
            self.fields["device"].queryset = devices
            self.fields["device"].empty_label = None
            self.fields["target_label"].queryset = ContactLabel.objects.filter(user=user)
            self.fields["target_label"].empty_label = "Semua Kontak"
        if not self.is_bound:
            self.initial["scheduled_at"] = timezone.localtime().strftime("%Y-%m-%dT%H:%M")
