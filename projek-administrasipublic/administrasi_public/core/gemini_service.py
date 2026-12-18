import json
import logging
import urllib.error
import urllib.request
from datetime import date

from core.models import Berita, Event, SiteSetting, TenagaPendidik

logger = logging.getLogger(__name__)


def call_gemini_api(api_key, model, prompt, system_instruction=None, timeout=15):
    """Memanggil Gemini REST API tanpa dependensi eksternal."""
    if not api_key:
        return False, "API key Gemini belum dikonfigurasi."

    model_name = (model or "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"

    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 1024},
    }
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            candidates = data.get("candidates") or []
            if not candidates:
                return False, "Tidak ada respons dari Gemini."
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts).strip()
            if not text:
                return False, "Respons Gemini kosong."
            return True, text
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        logger.error("Gemini API HTTPError %s: %s", e.code, err_body)
        return False, f"HTTP Error {e.code} dari Gemini API: {err_body[:180]}"
    except Exception as e:
        logger.exception("Gagal menghubungi Gemini API: %s", e)
        return False, f"Gagal menghubungi Gemini API: {e}"


def test_gemini_connection(api_key, model):
    """Menguji koneksi ke Gemini API dari halaman Manajemen."""
    return call_gemini_api(api_key, model, "Balas singkat: OK", timeout=10)


def _build_public_context(site_setting):
    """Mengumpulkan informasi publik prodi untuk konteks AI Assistant."""
    parts = [
        f"Nama Instansi: {site_setting.header_title} - {site_setting.header_subtitle}",
        f"Alamat: {site_setting.contact_address}",
        f"Email: {site_setting.contact_email}",
        f"Telepon: {site_setting.contact_phone}",
        f"WhatsApp: {site_setting.contact_whatsapp}",
    ]
    if site_setting.ai_knowledge_sources:
        parts.append(f"Informasi Tambahan:\n{site_setting.ai_knowledge_sources}")

    berita_list = Berita.objects.order_by("-created_at")[:5]
    if berita_list:
        parts.append("Berita Terbaru:")
        for b in berita_list:
            parts.append(f"- {b.judul}")

    event_list = Event.objects.filter(is_active=True).order_by("-tanggal_mulai")[:5]
    if event_list:
        parts.append("Agenda / Event:")
        for ev in event_list:
            parts.append(f"- {ev.judul} ({ev.tanggal_mulai})")

    dosen_count = TenagaPendidik.objects.filter(jenis="dosen").count()
    tendik_count = TenagaPendidik.objects.filter(jenis="tendik").count()
    parts.append(f"Jumlah Dosen: {dosen_count}, Tenaga Kependidikan: {tendik_count}")
    return "\n".join(parts)


def ask_ai_assistant(question, lang="id"):
    """Menjawab pertanyaan pengguna menggunakan Gemini berdasarkan informasi publik prodi."""
    site_setting = SiteSetting.get_settings()
    wa_number = (site_setting.contact_whatsapp or "6285330144401").strip()
    wa_url = f"https://wa.me/{wa_number}"

    if not site_setting.ai_assistant_enabled or not site_setting.gemini_api_key:
        return {"ok": False, "fallback_whatsapp": True, "whatsapp_url": wa_url, "reason": "disabled"}

    today = date.today()
    if site_setting.ai_usage_date != today:
        site_setting.ai_usage_date = today
        site_setting.ai_daily_usage = 0
        site_setting.save(update_fields=["ai_usage_date", "ai_daily_usage"])

    if site_setting.ai_daily_usage >= site_setting.ai_daily_limit:
        return {"ok": False, "fallback_whatsapp": True, "whatsapp_url": wa_url, "reason": "limit_reached"}

    context = _build_public_context(site_setting)
    lang_note = "Jawab dalam bahasa Indonesia." if lang != "en" else "Answer in English."
    system_prompt = (
        f"{site_setting.ai_instructions}\n\n"
        "Kamu adalah ADPIA, asisten virtual resmi Program Studi Administrasi Publik FISIP Universitas Tadulako yang ramah, natural, dan membantu. "
        "Jawablah sapaan (seperti hi, halo, selamat pagi), pertanyaan umum seputar perkuliahan/administrasi publik, maupun pertanyaan spesifik prodi dengan sopan dan informatif. "
        f"{lang_note}\n"
        "Jika pengguna menanyakan data spesifik internal yang tidak ada di data publik berikut, sampaikan dengan ramah dan sarankan menghubungi admin melalui WhatsApp.\n\n"
        f"DATA PUBLIK PRODI:\n{context}"
    )

    ok, result = call_gemini_api(
        site_setting.gemini_api_key,
        site_setting.gemini_model,
        question,
        system_instruction=system_prompt,
    )
    if not ok:
        return {"ok": False, "fallback_whatsapp": True, "whatsapp_url": wa_url, "reason": "api_error"}

    site_setting.ai_daily_usage += 1
    site_setting.save(update_fields=["ai_daily_usage"])
    return {"ok": True, "answer": result, "whatsapp_url": wa_url}


def translate_html_to_en(content):
    """Menerjemahkan teks/HTML Indonesia ke Bahasa Inggris dengan mempertahankan tag HTML, gambar, dan tautan."""
    if not content or not str(content).strip():
        return True, ""

    site_setting = SiteSetting.get_settings()
    if not site_setting.gemini_api_key:
        return False, "API key Gemini belum dikonfigurasi."

    today = date.today()
    if site_setting.translation_usage_date != today:
        site_setting.translation_usage_date = today
        site_setting.translation_daily_usage = 0
        site_setting.save(update_fields=["translation_usage_date", "translation_daily_usage"])

    if site_setting.translation_daily_usage >= site_setting.translation_daily_limit:
        return False, "Batas pemakaian harian terjemahan Gemini telah tercapai."

    system_prompt = (
        "You are a professional academic translator. Translate the following Indonesian text or HTML into natural, "
        "formal English. Strictly preserve all HTML tags, attributes, image URLs, and links (<a href=...>, <img ...>) "
        "without altering them. Return ONLY the translated content without markdown code fences."
    )
    ok, result = call_gemini_api(
        site_setting.gemini_api_key,
        site_setting.gemini_model,
        str(content),
        system_instruction=system_prompt,
    )
    if ok:
        site_setting.translation_daily_usage += 1
        site_setting.save(update_fields=["translation_daily_usage"])
    return ok, result
