from django.db import models


class ContentIdea(models.Model):
    """Ide konten harian hasil riset tren/berita."""

    title = models.CharField(max_length=255)
    angle = models.TextField(blank=True, default='')
    format_type = models.CharField(max_length=50, default='Single Image')
    source_url = models.URLField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', 'id']

    def __str__(self):
        return self.title
