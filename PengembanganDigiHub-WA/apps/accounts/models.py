import secrets
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


def generate_api_key() -> str:
    return f"dgw_{secrets.token_hex(20)}"


def generate_webhook_secret() -> str:
    return f"whsec_{secrets.token_hex(20)}"


class User(AbstractUser):
    """Custom user model with multi-tenant role and daily gateway quota."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        CLIENT = "CLIENT", "User / Client"

    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        default=Role.CLIENT,
        verbose_name="Peran",
    )
    company_name = models.CharField(
        max_length=120,
        blank=True,
        verbose_name="Nama Bisnis / Divisi",
    )
    max_devices = models.PositiveIntegerField(
        default=2,
        verbose_name="Batas Maksimal Perangkat WA",
    )
    daily_message_quota = models.PositiveIntegerField(
        default=500,
        verbose_name="Kuota Pesan Harian",
    )
    messages_sent_today = models.PositiveIntegerField(
        default=0,
        verbose_name="Pesan Terkirim Hari Ini",
    )
    quota_reset_date = models.DateField(
        default=timezone.localdate,
        verbose_name="Tanggal Reset Kuota",
    )
    is_account_active = models.BooleanField(
        default=True,
        verbose_name="Status Akun Aktif",
    )
    api_key = models.CharField(
        max_length=64,
        unique=True,
        default=generate_api_key,
        verbose_name="API Key",
    )
    webhook_url = models.URLField(
        max_length=500,
        blank=True,
        verbose_name="URL Webhook DigiPost AI",
    )
    webhook_secret = models.CharField(
        max_length=64,
        default=generate_webhook_secret,
        verbose_name="Webhook Secret",
    )
    has_sent_test_message = models.BooleanField(
        default=False,
        verbose_name="Sudah Kirim Pesan Uji Coba",
    )
    has_added_contact = models.BooleanField(
        default=False,
        verbose_name="Sudah Tambah Kontak",
    )

    class Meta:
        verbose_name = "Pengguna"
        verbose_name_plural = "Daftar Pengguna"
        ordering = ["-date_joined"]

    @property
    def is_admin_role(self) -> bool:
        """Return True if the user has Admin privileges."""
        return self.role == self.Role.ADMIN or self.is_superuser

    def __str__(self) -> str:
        return f"{self.username} ({self.get_role_display()})"
