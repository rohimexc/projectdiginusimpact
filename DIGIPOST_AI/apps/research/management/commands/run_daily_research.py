from django.core.management.base import BaseCommand

from apps.bot.digihub_client import send_wa_message
from apps.research.services import generate_daily_ideas
from apps.settings_app.models import AppConfig


class Command(BaseCommand):
    help = 'Jalankan riset ide konten harian dan kirim ke seluruh admin WA di whitelist.'

    def handle(self, *args, **options):
        ideas = generate_daily_ideas(count=5)
        lines = ['🌞 *Riset Ide Konten Harian Diginus*\n']
        for idx, idea in enumerate(ideas, start=1):
            lines.append(f'{idx}. *{idea.title}*\n   _{idea.angle}_ ({idea.format_type})')
        lines.append('\nBalas dengan *angka (1-5)* untuk memilih ide, atau ketik topik kustom Anda.')
        text = '\n'.join(lines)

        config = AppConfig.get_solo()
        for number in config.get_whitelisted_numbers():
            send_wa_message(to=number, message=text)

        self.stdout.write(self.style.SUCCESS(f'Berhasil membuat {len(ideas)} ide konten harian.'))
