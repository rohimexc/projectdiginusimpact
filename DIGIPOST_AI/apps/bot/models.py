from django.db import models
from apps.publisher.models import ScheduledPost


class BotSession(models.Model):
    """Menyimpan state percakapan bot WhatsApp per nomor admin."""

    STATE_IDLE = 'idle'
    STATE_AWAITING_IDEA = 'awaiting_idea'
    STATE_AWAITING_REVIEW = 'awaiting_review'
    STATE_AWAITING_SCHEDULE = 'awaiting_schedule'

    STATE_CHOICES = [
        (STATE_IDLE, 'Idle'),
        (STATE_AWAITING_IDEA, 'Menunggu Pilihan Ide'),
        (STATE_AWAITING_REVIEW, 'Menunggu Review / Revisi'),
        (STATE_AWAITING_SCHEDULE, 'Menunggu Jadwal Tayang'),
    ]

    wa_number = models.CharField(max_length=30, unique=True)
    state = models.CharField(max_length=30, choices=STATE_CHOICES, default=STATE_IDLE)
    current_post = models.ForeignKey(
        ScheduledPost,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.wa_number} ({self.state})'
