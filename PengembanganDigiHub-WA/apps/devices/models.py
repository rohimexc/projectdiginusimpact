from django.conf import settings
from django.db import models


class WhatsAppDevice(models.Model):
    """Multi-tenant WhatsApp device registered by a user."""

    class Status(models.TextChoices):
        DISCONNECTED = "disconnected", "Terputus"
        CONNECTING = "connecting", "Menghubungkan"
        QR_READY = "qr_ready", "Menunggu Scan QR"
        PAIRING = "pairing", "Menunggu Pairing Code"
        CONNECTED = "connected", "Terhubung"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wa_devices",
        verbose_name="Pemilik Akun",
    )
    device_id = models.SlugField(
        max_length=64,
        unique=True,
        verbose_name="Device ID",
        help_text="Slug unik tanpa spasi, contoh: diginus-bot-01",
    )
    label = models.CharField(
        max_length=100,
        verbose_name="Nama Perangkat",
    )
    phone_number = models.CharField(
        max_length=24,
        blank=True,
        verbose_name="Nomor WhatsApp",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DISCONNECTED,
        verbose_name="Status Koneksi",
    )
    last_seen = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Terakhir Terhubung",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Dibuat Pada",
    )

    class Meta:
        verbose_name = "Perangkat WhatsApp"
        verbose_name_plural = "Daftar Perangkat WhatsApp"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.label} ({self.device_id})"
