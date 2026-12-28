from django.conf import settings
from django.db import models
from django.utils import timezone
from apps.contacts.models import Contact, ContactLabel
from apps.devices.models import WhatsAppDevice


class AutoReplyRule(models.Model):
    """Keyword-based auto-reply rule per WhatsApp device."""

    class MatchType(models.TextChoices):
        CONTAINS = "contains", "Mengandung Kata (Contains)"
        EXACT = "exact", "Sama Persis (Exact Match)"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="autoreply_rules",
        verbose_name="Pemilik Akun",
    )
    device = models.ForeignKey(
        WhatsAppDevice,
        on_delete=models.CASCADE,
        related_name="autoreply_rules",
        verbose_name="Perangkat WA",
    )
    keyword = models.CharField(max_length=120, verbose_name="Kata Kunci")
    match_type = models.CharField(
        max_length=16,
        choices=MatchType.choices,
        default=MatchType.CONTAINS,
        verbose_name="Tipe Pencocokan",
    )
    reply_text = models.TextField(verbose_name="Pesan Balasan Otomatis")
    is_active = models.BooleanField(default=True, verbose_name="Aktif")
    use_ai_fallback = models.BooleanField(
        default=False,
        verbose_name="Dukungan Balasan AI (Opsional)",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Aturan Auto-Reply"
        verbose_name_plural = "Daftar Aturan Auto-Reply"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.keyword} ({self.device.device_id})"


class BroadcastCampaign(models.Model):
    """Scheduled bulk broadcast campaign with anti-ban random delay."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SCHEDULED = "scheduled", "Terjadwal"
        RUNNING = "running", "Sedang Berjalan"
        COMPLETED = "completed", "Selesai"
        PAUSED = "paused", "Dijeda"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="broadcast_campaigns",
        verbose_name="Pemilik Akun",
    )
    device = models.ForeignKey(
        WhatsAppDevice,
        on_delete=models.CASCADE,
        related_name="broadcast_campaigns",
        verbose_name="Perangkat Pengirim",
    )
    title = models.CharField(max_length=150, verbose_name="Judul Campaign")
    target_label = models.ForeignKey(
        ContactLabel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="campaigns",
        verbose_name="Segmen / Label Target",
    )
    message_content = models.TextField(
        verbose_name="Isi Pesan",
        help_text="Mendukung variabel {{nama}}, {{nomor}}, {{sapaan}}",
    )
    media_url = models.URLField(
        max_length=500,
        blank=True,
        verbose_name="URL Gambar (Opsional)",
    )
    scheduled_at = models.DateTimeField(
        default=timezone.now,
        verbose_name="Jadwal Kirim",
    )
    delay_min_sec = models.PositiveIntegerField(
        default=5,
        verbose_name="Jeda Minimal (detik)",
    )
    delay_max_sec = models.PositiveIntegerField(
        default=15,
        verbose_name="Jeda Maksimal (detik)",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.SCHEDULED,
        verbose_name="Status",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Campaign Broadcast"
        verbose_name_plural = "Daftar Campaign Broadcast"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class BroadcastRecipient(models.Model):
    """Per-recipient delivery tracking for a BroadcastCampaign."""

    class Status(models.TextChoices):
        PENDING = "pending", "Menunggu"
        SENT = "sent", "Terkirim"
        FAILED = "failed", "Gagal"

    campaign = models.ForeignKey(
        BroadcastCampaign,
        on_delete=models.CASCADE,
        related_name="recipients",
        verbose_name="Campaign",
    )
    contact = models.ForeignKey(
        Contact,
        on_delete=models.CASCADE,
        related_name="broadcast_deliveries",
        verbose_name="Kontak",
    )
    rendered_message = models.TextField(verbose_name="Pesan Terpersonalisasi")
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Status",
    )
    error_detail = models.TextField(blank=True, verbose_name="Detail Error")
    sent_at = models.DateTimeField(null=True, blank=True, verbose_name="Waktu Terkirim")

    class Meta:
        verbose_name = "Penerima Broadcast"
        verbose_name_plural = "Daftar Penerima Broadcast"
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.contact.phone_number} ({self.status})"
