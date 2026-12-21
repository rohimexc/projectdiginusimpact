from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(
        max_length=50,
        choices=[('Admin', 'Admin'), ('Operator', 'Operator'), ('Dosen', 'Dosen'), ('USER', 'USER')],
        default='USER',
    )
    foto = models.ImageField(upload_to='images/user/', blank=True, null=True)
    no_telepon = models.CharField(max_length=20, blank=True, null=True)
    # Kolom legacy disimpan kosong agar tidak lagi menyimpan kata sandi plaintext.
    raw_password = models.CharField(max_length=128, blank=True, null=True, verbose_name="Password (Legacy)")

    def __str__(self):
        return f"{self.user.username} - {self.role}"


@receiver(post_save, sender=User)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    if created:
        role = 'Admin' if instance.is_superuser else 'USER'
        UserProfile.objects.get_or_create(user=instance, defaults={'role': role})


class RiwayatLogin(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    waktu_login = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} - {self.waktu_login}"


class AuditLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='akun_auditlogs')
    aktivitas = models.TextField()
    waktu = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        username = self.user.username if self.user else "Sistem"
        return f"[{self.waktu}] {username}: {self.aktivitas}"


class SecuritySettings(models.Model):
    """Pengaturan keamanan global (singleton) termasuk toggle MFA."""
    mfa_enabled = models.BooleanField(default=False, verbose_name="Aktifkan Autentikasi Multifaktor (MFA)")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='security_settings_updates')

    class Meta:
        verbose_name = "Pengaturan Keamanan"
        verbose_name_plural = "Pengaturan Keamanan"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return f"Keamanan Global (MFA={'Aktif' if self.mfa_enabled else 'Nonaktif'})"


class UserMFADevice(models.Model):
    """Perangkat Authenticator TOTP milik user (secret dienkripsi at-rest)."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='mfa_device')
    secret_encrypted = models.TextField(blank=True, default='')
    is_verified = models.BooleanField(default=False)
    activated_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        status = "Terverifikasi" if self.is_verified else "Belum Terverifikasi"
        return f"MFA {self.user.username} ({status})"


class UserRecoveryCode(models.Model):
    """Kode pemulihan sekali pakai (disimpan sebagai hash PBKDF2)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mfa_recovery_codes')
    code_hash = models.CharField(max_length=255)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    @property
    def is_used(self):
        return self.used_at is not None


class SecurityEvent(models.Model):
    """Rekam jejak pemantauan keamanan (login gagal, MFA, hak akses, import/export Excel)."""
    EVENT_TYPES = [
        ('failed_login', 'Login Gagal'),
        ('rate_limited', 'Blokir Percobaan Login'),
        ('mfa_enabled', 'MFA Diaktifkan'),
        ('mfa_disabled', 'MFA Dinonaktifkan'),
        ('mfa_enrolled', 'Aktivasi Perangkat MFA'),
        ('mfa_verified', 'Verifikasi MFA Berhasil'),
        ('mfa_failed', 'Verifikasi MFA Gagal'),
        ('mfa_recovery_used', 'Kode Pemulihan MFA Dipakai'),
        ('mfa_recovery_regenerated', 'Kode Pemulihan MFA Dibuat Ulang'),
        ('role_changed', 'Perubahan Hak Akses / Akun'),
        ('excel_import', 'Import Excel (.xlsx)'),
        ('excel_export', 'Export Excel (.xlsx)'),
        ('ai_config_changed', 'Perubahan Pengaturan AI/Gemini'),
        ('ai_connection_test', 'Uji Koneksi Gemini'),
        ('translation_run', 'Proses Terjemahan Gemini'),
        ('security_access_denied', 'Percobaan Akses Ditolak'),
    ]
    SEVERITY_CHOICES = [
        ('info', 'Info'),
        ('warning', 'Peringatan'),
        ('critical', 'Kritis'),
    ]

    event_type = models.CharField(max_length=40, choices=EVENT_TYPES, db_index=True)
    severity = models.CharField(max_length=15, choices=SEVERITY_CHOICES, default='info', db_index=True)
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='security_events')
    target_username = models.CharField(max_length=150, blank=True, default='')
    summary = models.CharField(max_length=255)
    details = models.TextField(blank=True, default='')
    ip_address = models.CharField(max_length=50, blank=True, default='-')
    user_agent = models.CharField(max_length=200, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = "Log Pemantauan Keamanan"
        verbose_name_plural = "Log Pemantauan Keamanan"

    def __str__(self):
        return f"[{self.created_at}] {self.get_event_type_display()} - {self.summary}"


class UserPreference(models.Model):
    """Preferensi tampilan tema & bahasa tersimpan untuk user yang login."""
    THEME_CHOICES = [('light', 'Terang'), ('dark', 'Gelap'), ('system', 'Ikuti Perangkat')]
    LANG_CHOICES = [('id', 'Indonesia'), ('en', 'English')]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='preference')
    theme = models.CharField(max_length=10, choices=THEME_CHOICES, default='system')
    language = models.CharField(max_length=5, choices=LANG_CHOICES, default='id')
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} ({self.theme}, {self.language})"
