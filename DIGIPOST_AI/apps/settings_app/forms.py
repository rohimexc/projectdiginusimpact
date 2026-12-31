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
            'whitelist_wa_numbers',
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
            'whitelist_wa_numbers': forms.Textarea(attrs={'rows': 2, 'class': 'mono', 'placeholder': '6281234567890, 6289876543210'}),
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
