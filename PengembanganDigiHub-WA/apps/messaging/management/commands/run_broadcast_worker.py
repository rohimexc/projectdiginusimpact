import time
from django.core.management.base import BaseCommand
from apps.messaging.services import process_due_campaigns


class Command(BaseCommand):
    help = "Jalankan worker antrean broadcast terjadwal dengan jeda anti-ban."

    def add_arguments(self, parser):
        parser.add_argument(
            "--once",
            action="store_true",
            help="Proses campaign yang jatuh tempo satu kali lalu keluar (cocok untuk cron).",
        )
        parser.add_argument(
            "--interval",
            type=int,
            default=5,
            help="Interval polling dalam detik saat mode loop (default: 5).",
        )

    def handle(self, *args, **options):
        run_once = options["once"]
        interval = max(2, options["interval"])

        if run_once:
            processed = process_due_campaigns()
            self.stdout.write(self.style.SUCCESS(f"Selesai memproses {processed} campaign."))
            return

        self.stdout.write(
            self.style.SUCCESS(f"Broadcast worker berjalan (polling tiap {interval} detik). Tekan Ctrl+C untuk berhenti.")
        )
        try:
            while True:
                processed = process_due_campaigns()
                if processed > 0:
                    self.stdout.write(f"Memproses {processed} campaign terjadwal.")
                time.sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write("Broadcast worker dihentikan.")
