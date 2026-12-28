from django.conf import settings
from django.db import models
from apps.devices.models import WhatsAppDevice


class MessageLog(models.Model):
    """Log aktivitas pengiriman (outbound) dan penerimaan (inbound) pesan API/WA."""

    class Direction(models.TextChoices):
        OUTBOUND = "outbound", "Keluar (API)"
        INBOUND = "inbound", "Masuk (WA)"

    class Status(models.TextChoices):
        SUCCESS = "success", "Berhasil"
        FAILED = "failed", "Gagal"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="api_logs",
        verbose_name="Pemilik Akun",
    )
    device = models.ForeignKey(
        WhatsAppDevice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="message_logs",
        verbose_name="Perangkat WA",
    )
    direction = models.CharField(
        max_length=16,
        choices=Direction.choices,
        default=Direction.OUTBOUND,
        verbose_name="Arah",
    )
    to_or_from = models.CharField(
        max_length=32,
        verbose_name="Nomor Tujuan / Pengirim",
    )
    msg_type = models.CharField(
        max_length=16,
        default="text",
        verbose_name="Tipe Pesan",
    )
    message = models.TextField(
        blank=True,
        verbose_name="Isi Pesan",
    )
    media_url = models.URLField(
        max_length=500,
        blank=True,
        verbose_name="URL Media",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.SUCCESS,
        verbose_name="Status",
    )
    http_status = models.PositiveIntegerField(
        default=200,
        verbose_name="HTTP Status",
    )
    error_detail = models.TextField(
        blank=True,
        verbose_name="Detail Error",
    )
    is_read = models.BooleanField(
        default=True,
        verbose_name="Sudah Dibaca",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Waktu",
    )

    class Meta:
        verbose_name = "Log Pesan API"
        verbose_name_plural = "Log Pesan API"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.direction}] {self.to_or_from} ({self.status})"


class WebhookLog(models.Model):
    """Log pengiriman webhook keluar ke sistem DigiPost AI."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="webhook_logs",
        verbose_name="Pemilik Akun",
    )
    device = models.ForeignKey(
        WhatsAppDevice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="webhook_logs",
        verbose_name="Perangkat WA",
    )
    target_url = models.URLField(
        max_length=500,
        verbose_name="URL Target Webhook",
    )
    payload = models.JSONField(
        verbose_name="Payload JSON",
    )
    response_status = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="HTTP Status Tujuan",
    )
    response_body = models.TextField(
        blank=True,
        verbose_name="Respon Tujuan",
    )
    is_success = models.BooleanField(
        default=False,
        verbose_name="Berhasil",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Waktu",
    )

    class Meta:
        verbose_name = "Log Webhook"
        verbose_name_plural = "Log Webhook"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Webhook -> {self.target_url} ({'OK' if self.is_success else 'FAIL'})"
