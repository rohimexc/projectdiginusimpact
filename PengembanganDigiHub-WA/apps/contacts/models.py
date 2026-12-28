import re
from django.conf import settings
from django.db import models


def normalize_wa_number(raw: str) -> str:
    """Normalize phone number into 628... format."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    return digits


class ContactLabel(models.Model):
    """Segment/label for grouping contacts using official Diginus color tokens."""

    class ColorToken(models.TextChoices):
        TEAL = "teal", "Teal"
        BRAND = "brand", "Brand Blue"
        GOLD = "gold", "Gold"
        NAVY = "navy", "Navy"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="contact_labels",
        verbose_name="Pemilik Akun",
    )
    name = models.CharField(max_length=60, verbose_name="Nama Label")
    color_token = models.CharField(
        max_length=16,
        choices=ColorToken.choices,
        default=ColorToken.TEAL,
        verbose_name="Warna Label",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Label Kontak"
        verbose_name_plural = "Daftar Label Kontak"
        unique_together = ("user", "name")
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Contact(models.Model):
    """Multi-tenant WhatsApp contact with auto-normalized number."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="contacts",
        verbose_name="Pemilik Akun",
    )
    name = models.CharField(max_length=120, verbose_name="Nama Kontak")
    phone_number = models.CharField(max_length=24, verbose_name="Nomor WhatsApp")
    greeting = models.CharField(
        max_length=32,
        blank=True,
        default="Kak",
        verbose_name="Sapaan",
    )
    labels = models.ManyToManyField(
        ContactLabel,
        blank=True,
        related_name="contacts",
        verbose_name="Label / Segmen",
    )
    notes = models.TextField(blank=True, verbose_name="Catatan")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Kontak"
        verbose_name_plural = "Daftar Kontak"
        unique_together = ("user", "phone_number")
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.phone_number = normalize_wa_number(self.phone_number)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.name} ({self.phone_number})"


class MessageTemplate(models.Model):
    """Reusable message template supporting dynamic variables."""

    class MsgType(models.TextChoices):
        TEXT = "text", "Teks"
        IMAGE = "image", "Gambar"
        FILE = "file", "Dokumen / File"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="message_templates",
        verbose_name="Pemilik Akun",
    )
    title = models.CharField(max_length=120, verbose_name="Judul Template")
    msg_type = models.CharField(
        max_length=16,
        choices=MsgType.choices,
        default=MsgType.TEXT,
        verbose_name="Tipe Pesan",
    )
    content = models.TextField(
        verbose_name="Isi Pesan",
        help_text="Gunakan variabel: {{nama}}, {{nomor}}, {{sapaan}}",
    )
    media_url = models.URLField(
        max_length=500,
        blank=True,
        verbose_name="URL Media (Opsional)",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Template Pesan"
        verbose_name_plural = "Daftar Template Pesan"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title
