import os
from django.db import models


class AppConfig(models.Model):
    """Konfigurasi global DigiPost AI (singleton)."""

    PROVIDER_GEMINI = 'gemini'
    PROVIDER_OPENAI = 'openai'
    AI_PROVIDER_CHOICES = [
        (PROVIDER_GEMINI, 'Google Gemini'),
        (PROVIDER_OPENAI, 'OpenAI (ChatGPT)'),
    ]

    ai_provider = models.CharField(
        max_length=20,
        choices=AI_PROVIDER_CHOICES,
        default=PROVIDER_GEMINI,
    )
    openai_api_key = models.CharField(max_length=255, blank=True, default='')
    gemini_api_key = models.CharField(max_length=255, blank=True, default='')
    ig_access_token = models.TextField(blank=True, default='')
    ig_business_account_id = models.CharField(max_length=100, blank=True, default='')
    ig_username = models.CharField(max_length=100, blank=True, default='', help_text='Username IG tanpa @ untuk analisis profil.')
    ig_profile_analysis = models.TextField(blank=True, default='', help_text='Ringkasan niche, gaya konten, & audiens profil IG agar rekomendasi nyambung.')
    default_hashtags = models.TextField(blank=True, default='', help_text='Hashtag default yang otomatis ditambahkan di setiap postingan IG.')
    default_location = models.CharField(max_length=120, blank=True, default='')
    default_mentions = models.CharField(max_length=255, blank=True, default='', help_text='Akun yang ditag/mention (contoh: @diginus.id).')
    gas_web_app_url = models.URLField(max_length=500, blank=True, default='', help_text='URL Web App Google Apps Script untuk simpan file ke Google Drive & Spreadsheet.')
    whitelist_wa_numbers = models.TextField(
        blank=True,
        default='',
        help_text='Daftar nomor WA admin yang diizinkan (pisahkan dengan koma, contoh: 6281234567890,6289876543210).',
    )
    digihub_device_id = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text='Otomatis terisi saat webhook DigiHub WA masuk, atau bisa diubah manual.',
    )
    target_region = models.CharField(max_length=100, blank=True, default='Indonesia')
    niche_default = models.CharField(max_length=255, blank=True, default='UMKM, bisnis, teknologi, viral')
    daily_research_hour = models.TimeField(default='07:00')
    rss_feeds = models.TextField(
        blank=True,
        default='https://www.antaranews.com/rss/tekno.xml\nhttps://tekno.kompas.com/rss',
        help_text='Satu URL RSS per baris untuk riset tren/berita harian.',
    )

    RATIO_4_5 = '4:5'
    RATIO_9_16 = '9:16'
    RATIO_1_1 = '1:1'
    RATIO_CHOICES = [
        (RATIO_4_5, 'Post IG (4:5 — 1080x1350)'),
        (RATIO_9_16, 'Story IG (9:16 — 1080x1920)'),
        (RATIO_1_1, 'Square (1:1 — 1080x1080)'),
    ]

    design_ratio = models.CharField(max_length=10, choices=RATIO_CHOICES, default=RATIO_4_5)
    logo_header = models.ImageField(upload_to='branding/', blank=True, null=True)
    header_text = models.CharField(max_length=100, blank=True, default='DIGINUS AI')
    footer_text = models.CharField(max_length=150, blank=True, default='@diginus.id  •  Insight & Teknologi')
    color_theme = models.CharField(
        max_length=120,
        blank=True,
        default='Diginus Navy & Gold (#142B50, #0A829E, #FFBA49)',
    )
    design_notes = models.TextField(
        blank=True,
        default='',
        help_text='Catatan khusus untuk gaya desain flyer AI (misal: gaya minimalis, ilustrasi flat, dll).',
    )
    knowledge_base = models.TextField(
        blank=True,
        default='',
        help_text='Knowledge base untuk AI: profil bisnis, daftar produk/layanan, keunggulan, harga, CTA, dan gaya bahasa.',
    )
    brand_kit_json = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Konfigurasi DigiPost AI'
        verbose_name_plural = 'Konfigurasi DigiPost AI'

    def __str__(self):
        return f'Konfigurasi DigiPost AI ({self.get_ai_provider_display()})'

    @classmethod
    def get_solo(cls):
        """Ambil atau buat satu-satunya record konfigurasi dengan fallback .env."""
        obj, created = cls.objects.get_or_create(pk=1)
        if created:
            obj.ai_provider = os.getenv('DEFAULT_AI_PROVIDER', cls.PROVIDER_GEMINI)
            obj.openai_api_key = os.getenv('OPENAI_API_KEY', '')
            obj.gemini_api_key = os.getenv('GEMINI_API_KEY', '')
            obj.ig_access_token = os.getenv('IG_ACCESS_TOKEN', '')
            obj.ig_business_account_id = os.getenv('IG_BUSINESS_ACCOUNT_ID', '')
            obj.whitelist_wa_numbers = os.getenv('WHITELIST_WA_NUMBERS', '')
            obj.save()
        return obj

    def get_whitelisted_numbers(self):
        """Kembalikan set nomor WA yang terdaftar (dinormalisasi tanpa spasi/+)."""
        raw = self.whitelist_wa_numbers or ''
        return {
            num.strip().lstrip('+')
            for num in raw.split(',')
            if num.strip()
        }
