from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.bot.digihub_client import send_wa_message
from apps.publisher.models import ScheduledPost
from apps.publisher.services import publish_to_instagram


class Command(BaseCommand):
    help = 'Unggah semua konten Instagram yang sudah melewati jadwal tayangnya.'

    def handle(self, *args, **options):
        now = timezone.now()
        due_posts = ScheduledPost.objects.filter(
            status=ScheduledPost.STATUS_SCHEDULED,
            scheduled_at__lte=now,
        )
        for post in due_posts:
            ok, msg = publish_to_instagram(post)
            self.stdout.write(f'[{post.id}] {msg}')
            if post.admin_wa_number:
                prefix = '✅ *Auto-Upload Berhasil*' if ok else '❌ *Auto-Upload Gagal*'
                send_wa_message(
                    to=post.admin_wa_number,
                    message=f'{prefix}\nTopik: {post.topic}\n{msg}',
                )
