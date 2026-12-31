from django.db import models


class ScheduledPost(models.Model):
    """Konten Instagram yang sudah disetujui dan dijadwalkan untuk tayang."""

    STATUS_DRAFT = 'draft'
    STATUS_APPROVED = 'approved'
    STATUS_SCHEDULED = 'scheduled'
    STATUS_PUBLISHED = 'published'
    STATUS_FAILED = 'failed'

    STATUS_CHOICES = [
        (STATUS_DRAFT, 'Draft'),
        (STATUS_APPROVED, 'Disetujui'),
        (STATUS_SCHEDULED, 'Dijadwalkan'),
        (STATUS_PUBLISHED, 'Tayang'),
        (STATUS_FAILED, 'Gagal'),
    ]

    topic = models.CharField(max_length=255)
    caption = models.TextField()
    flyer_spec = models.JSONField(default=dict, blank=True)
    media_path = models.CharField(max_length=255)
    media_url = models.URLField(max_length=500)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    ig_media_id = models.CharField(max_length=100, blank=True, default='')
    error_message = models.TextField(blank=True, default='')
    admin_wa_number = models.CharField(max_length=30, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.topic} ({self.get_status_display()})'
