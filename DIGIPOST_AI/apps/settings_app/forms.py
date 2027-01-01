from django import forms
from .models import AppConfig


class AppConfigForm(forms.ModelForm):
    """Form konfigurasi minimal DigiPost AI."""

    class Meta:
        model = AppConfig
        fields = [
            'ai_provider',
            'openai_api_key',
            'gemini_api_key',
            'ig_access_token',
            'ig_business_account_id',
            'ig_username',
            'ig_profile_analysis',
            'default_hashtags',
            'default_location',
            'default_mentions',
            'gas_web_app_url',
            'whitelist_wa_numbers',
            'digihub_device_id',
            'target_region',
            'niche_default',
            'daily_research_hour',
            'rss_feeds',
            'design_ratio',
            'logo_header',
            'header_text',
            'footer_text',
            'color_theme',
            'design_notes',
            'knowledge_base',
        ]
        widgets = {
            'openai_api_key': forms.PasswordInput(render_value=True, attrs={'class': 'mono', 'placeholder': 'sk-...'}),
            'gemini_api_key': forms.PasswordInput(render_value=True, attrs={'class': 'mono', 'placeholder': 'AIza...'}),
            'ig_access_token': forms.Textarea(attrs={'rows': 2, 'class': 'mono', 'placeholder': 'EAAG...'}),
            'ig_business_account_id': forms.TextInput(attrs={'class': 'mono', 'placeholder': '178414...'}),
            'ig_username': forms.TextInput(attrs={'placeholder': 'diginus.id'}),
            'ig_profile_analysis': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Contoh: Fokus edukasi UMKM, tips bisnis digital, tone ramah & praktis...'}),
            'default_hashtags': forms.Textarea(attrs={'rows': 2, 'placeholder': '#Diginus #UMKMIndonesia #BisnisDigital'}),
            'default_location': forms.TextInput(attrs={'placeholder': 'Denpasar, Bali'}),
            'default_mentions': forms.TextInput(attrs={'placeholder': '@diginus.id'}),
            'gas_web_app_url': forms.URLInput(attrs={'class': 'mono', 'placeholder': 'https://script.google.com/macros/s/.../exec'}),
            'whitelist_wa_numbers': forms.Textarea(attrs={'rows': 2, 'class': 'mono', 'placeholder': '6281234567890, 6289876543210'}),
            'digihub_device_id': forms.TextInput(attrs={'class': 'mono', 'placeholder': 'Otomatis terdeteksi dari DigiHub WA'}),
            'target_region': forms.TextInput(attrs={'placeholder': 'Indonesia'}),
            'niche_default': forms.TextInput(attrs={'placeholder': 'UMKM, bisnis, teknologi, viral'}),
            'daily_research_hour': forms.TimeInput(format='%H:%M', attrs={'type': 'time', 'class': 'mono'}),
            'rss_feeds': forms.Textarea(attrs={'rows': 3, 'class': 'mono'}),
            'header_text': forms.TextInput(attrs={'placeholder': 'DIGINUS AI'}),
            'footer_text': forms.TextInput(attrs={'placeholder': '@diginus.id  •  Insight & Teknologi'}),
            'color_theme': forms.TextInput(attrs={'placeholder': 'Diginus Navy & Gold (#142B50, #0A829E, #FFBA49)'}),
            'design_notes': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Misal: gaya editorial modern, bersih, tidak terlalu ramai'}),
            'knowledge_base': forms.Textarea(attrs={
                'rows': 10,
                'placeholder': 'Tulis informasi bisnis/produk, keunggulan, target audiens, FAQ, gaya bahasa, dan aturan konten agar AI selalu akurat...',
            }),
        }
