"""Context processor global untuk bahasa (ID/EN), pengaturan MFA, dan AI Assistant Gemini."""
from akun.models import SecuritySettings, UserPreference
from cms.models import GeminiConfig


def global_preferences_context(request):
    lang = "id"
    theme = "light"
    try:
        sess_lang = request.session.get("site_lang")
        cookie_lang = request.COOKIES.get("site_lang")
        if sess_lang in ("id", "en"):
            lang = sess_lang
        elif cookie_lang in ("id", "en"):
            lang = cookie_lang
        elif getattr(request, "user", None) and request.user.is_authenticated:
            pref = UserPreference.objects.filter(user=request.user).first()
            if pref and pref.language in ("id", "en"):
                lang = pref.language
    except Exception:
        lang = "id"

    try:
        sess_theme = request.session.get("site_theme")
        if sess_theme in ("light", "dark"):
            theme = sess_theme
        elif getattr(request, "user", None) and request.user.is_authenticated:
            pref = UserPreference.objects.filter(user=request.user).first()
            if pref and pref.theme in ("light", "dark"):
                theme = pref.theme
    except Exception:
        theme = "light"

    try:
        mfa_settings = SecuritySettings.get_solo()
    except Exception:
        mfa_settings = None

    try:
        gemini_config = GeminiConfig.get_solo()
        ai_enabled = bool(gemini_config.ai_enabled)
        ai_greeting = gemini_config.greeting_en if lang == "en" else gemini_config.greeting_id
        ai_whatsapp_url = gemini_config.get_whatsapp_url()
    except Exception:
        gemini_config = None
        ai_enabled = False
        ai_greeting = "Halo! Ada yang bisa saya bantu?"
        ai_whatsapp_url = "https://wa.me/6287756297493"

    return {
        "current_lang": lang,
        "current_theme": theme,
        "mfa_settings": mfa_settings,
        "gemini_config": gemini_config,
        "ai_enabled": ai_enabled,
        "ai_greeting": ai_greeting,
        "ai_whatsapp_url": ai_whatsapp_url,
    }
