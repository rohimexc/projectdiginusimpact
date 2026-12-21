"""Integrasi terpusat Gemini API (REST) untuk AI Assistant Prodi & Terjemahan ID -> EN."""
import json
import re
import urllib.error
import urllib.request
from django.utils import timezone
from django.utils.html import strip_tags

from akun.security import sanitize_html
from cms.models import GeminiConfig, Page, QuickLink, SiteSetting, SocialMedia

GEMINI_ENDPOINT_TPL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _call_gemini(api_key, model_name, contents, system_instruction="", temperature=0.3, max_tokens=2048, timeout=25):
    """Panggil Gemini REST API tanpa membocorkan API key di query URL."""
    if not api_key:
        raise ValueError("API key Gemini belum dikonfigurasi di server.")
    url = GEMINI_ENDPOINT_TPL.format(model=model_name or "gemini-2.5-flash")
    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        },
    }
    if system_instruction:
        payload["systemInstruction"] = {
            "parts": [{"text": system_instruction}]
        }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {exc.code} dari Gemini API: {err_body[:240]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Gagal menghubungi server Gemini: {exc.reason}") from exc

    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini tidak mengembalikan respons.")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts).strip()
    if not text:
        raise RuntimeError("Respons teks Gemini kosong.")
    return text


def test_gemini_connection(api_key=None, model_name=None):
    """Uji koneksi API key & model Gemini di Manajemen."""
    cfg = GeminiConfig.get_solo()
    key = (api_key or "").strip() or cfg.get_api_key()
    model = model_name or cfg.model_name or "gemini-2.5-flash"
    if not key:
        return False, "API key Gemini belum diisi."
    try:
        reply = _call_gemini(
            api_key=key,
            model_name=model,
            contents=[{"role": "user", "parts": [{"text": "Balas singkat dengan kata: KONEKSI OK"}]}],
            temperature=0.0,
            max_tokens=30,
            timeout=15,
        )
        return True, f"Koneksi berhasil menggunakan {model} ({reply[:60]})."
    except Exception as exc:
        return False, str(exc)


def _clean_plain(html_text, limit=500):
    plain = re.sub(r"\s+", " ", strip_tags(html_text or "")).strip()
    if len(plain) > limit:
        return plain[:limit] + "..."
    return plain


def build_prodi_knowledge_context(config):
    """Kumpulkan informasi publik prodi sesuai sumber yang diaktifkan di Manajemen."""
    from landing.models import (
        AkademikPage,
        Akreditasi,
        Berita,
        Dosen,
        EventTerdekat,
        MisiItem,
        Sambutan,
        TenagaPendidik,
        TentangPage,
        TujuanItem,
        VisiMisiTujuan,
    )

    sections = []

    if config.include_kontak:
        s = SiteSetting.get_solo()
        socials = ", ".join(f"{x.get_platform_display()}: {x.url}" for x in SocialMedia.objects.filter(is_active=True))
        links = ", ".join(f"{q.title} ({q.get_url()})" for q in QuickLink.objects.filter(is_active=True))
        sections.append(
            f"[IDENTITAS & KONTAK PRODI]\n"
            f"Nama: {s.header_title} - {s.header_subtitle}\n"
            f"Alamat: {s.contact_address}\n"
            f"Telepon: {s.contact_phone} | WhatsApp: {config.whatsapp_number or s.get_whatsapp_clean} | Email: {s.contact_email}\n"
            f"Sosial Media: {socials or '-'}\n"
            f"Tautan Cepat: {links or '-'}"
        )

    if config.include_tentang:
        sam = Sambutan.objects.first()
        akred = Akreditasi.objects.first()
        tentang_lines = []
        if sam:
            tentang_lines.append(f"Sambutan ({sam.nama_koor}): {_clean_plain(sam.isi_sambutan, 400)}")
        if akred:
            tentang_lines.append(f"Akreditasi: {akred.status_akreditasi}, No SK: {akred.nomor_sk or '-'}")
        for tp in TentangPage.objects.all()[:8]:
            tentang_lines.append(f"- {tp.judul}: {_clean_plain(tp.konten, 400)}")
        if tentang_lines:
            sections.append("[TENTANG PRODI]\n" + "\n".join(tentang_lines))

    if config.include_visi_misi:
        vm = VisiMisiTujuan.objects.first()
        vm_lines = []
        if vm:
            vm_lines.append(f"Visi: {vm.visi}")
        for m in MisiItem.objects.all().order_by("urutan")[:10]:
            vm_lines.append(f"Misi {m.urutan}: {m.deskripsi}")
        for t in TujuanItem.objects.all().order_by("urutan")[:10]:
            vm_lines.append(f"Tujuan {t.urutan} ({t.judul}): {t.deskripsi}")
        if vm_lines:
            sections.append("[VISI, MISI & TUJUAN]\n" + "\n".join(vm_lines))

    if config.include_akademik:
        ak_lines = []
        for ak in AkademikPage.objects.filter(is_active=True).order_by("urutan")[:12]:
            info = f"- {ak.judul} (/akademik/{ak.slug}/)"
            if ak.subjudul:
                info += f" | {ak.subjudul}"
            if ak.link_eksternal:
                info += f" | Link: {ak.link_eksternal}"
            if ak.konten:
                info += f" | {_clean_plain(ak.konten, 300)}"
            ak_lines.append(info)
        if ak_lines:
            sections.append("[AKADEMIK]\n" + "\n".join(ak_lines))

    if config.include_dosen:
        d_lines = []
        for d in Dosen.objects.all().order_by("nama")[:60]:
            d_lines.append(f"- {d.nama} | Jabatan: {d.jabatan or '-'} | Bidang: {d.bidang_ilmu or '-'} | Status: {d.status or '-'}")
        if d_lines:
            sections.append("[DATA DOSEN]\n" + "\n".join(d_lines))

    if config.include_tendik:
        t_lines = []
        for td in TenagaPendidik.objects.all().order_by("nama")[:50]:
            t_lines.append(f"- {td.nama} | Jabatan: {td.jabatan or td.kategori or '-'} | Unit: {td.unit_kerja or '-'}")
        if t_lines:
            sections.append("[DATA TENAGA KEPENDIDIKAN]\n" + "\n".join(t_lines))

    if config.include_berita:
        b_lines = []
        for b in Berita.objects.all().order_by("-post_date")[:10]:
            b_lines.append(f"- {b.judul} ({b.post_date.strftime('%d %b %Y')}): {_clean_plain(b.konten, 260)}")
        if b_lines:
            sections.append("[BERITA TERBARU]\n" + "\n".join(b_lines))

    if config.include_event:
        e_lines = []
        for ev in EventTerdekat.objects.filter(is_active=True).order_by("urutan", "tanggal_event")[:10]:
            e_lines.append(f"- {ev.kategori}: {ev.nama_mahasiswa} | {ev.display_tanggal} {ev.waktu or ''} | {ev.lokasi or '-'}")
        if e_lines:
            sections.append("[EVENT TERDEKAT]\n" + "\n".join(e_lines))

    if config.include_pages:
        p_lines = []
        for p in Page.objects.filter(status="published")[:15]:
            p_lines.append(f"- {p.title} (/p/{p.slug}/): {_clean_plain(p.meta_description or p.html_content, 240)}")
        if p_lines:
            sections.append("[HALAMAN DINAMIS CMS]\n" + "\n".join(p_lines))

    return "\n\n".join(sections)


def ask_gemini_assistant(user_message, lang="id", history=None):
    """Jawab pertanyaan pengunjung berbasis data publik prodi dengan fallback WhatsApp yang aman."""
    cfg = GeminiConfig.get_solo()
    wa_url = cfg.get_whatsapp_url()

    if not cfg.ai_enabled:
        return {
            "ok": False,
            "show_whatsapp": True,
            "whatsapp_url": wa_url,
            "answer": "AI Assistant sedang tidak aktif. Silakan hubungi admin melalui WhatsApp." if lang != "en" else "AI Assistant is currently inactive. Please contact admin via WhatsApp.",
        }

    if not cfg.can_use_ai():
        return {
            "ok": False,
            "show_whatsapp": True,
            "whatsapp_url": wa_url,
            "answer": "Batas pemakaian AI Assistant hari ini sudah tercapai. Silakan hubungi admin melalui WhatsApp." if lang != "en" else "Daily AI Assistant usage limit reached. Please contact admin via WhatsApp.",
        }

    api_key = cfg.get_api_key()
    if not api_key:
        return {
            "ok": False,
            "show_whatsapp": True,
            "whatsapp_url": wa_url,
            "answer": "Layanan AI belum dikonfigurasi. Silakan hubungi admin melalui WhatsApp." if lang != "en" else "AI service is not configured yet. Please contact admin via WhatsApp.",
        }

    knowledge = build_prodi_knowledge_context(cfg)
    lang_directive = "Jawab dalam bahasa Inggris yang jelas dan sopan." if lang == "en" else "Jawab dalam bahasa Indonesia yang jelas dan sopan."
    fallback_marker = "[TIDAK_TERSEDIA]"
    sys_prompt = (
        f"{cfg.system_instruction}\n\n"
        f"{lang_directive}\n"
        f"ATURAN KETAT:\n"
        f"1. Jawab HANYA berdasarkan KONTEKS INFORMASI PRODI di bawah ini.\n"
        f"2. Jangan pernah mengarang data atau membocorkan data internal/admin.\n"
        f"3. Jika jawabannya tidak ada di konteks, awali jawaban persis dengan token {fallback_marker} lalu arahkan pengguna menghubungi WhatsApp Admin.\n\n"
        f"=== KONTEKS INFORMASI PRODI ===\n{knowledge}"
    )

    contents = []
    if history and isinstance(history, list):
        for turn in history[-6:]:
            role = "model" if turn.get("role") == "assistant" else "user"
            txt = str(turn.get("text") or "").strip()[:800]
            if txt:
                contents.append({"role": role, "parts": [{"text": txt}]})
    contents.append({"role": "user", "parts": [{"text": str(user_message).strip()[:1200]}]})

    try:
        raw_reply = _call_gemini(
            api_key=api_key,
            model_name=cfg.model_name,
            contents=contents,
            system_instruction=sys_prompt,
            temperature=0.2,
            max_tokens=1024,
        )
        cfg.consume_ai_quota()
        needs_wa = fallback_marker in raw_reply
        clean_reply = raw_reply.replace(fallback_marker, "").strip()
        return {
            "ok": True,
            "show_whatsapp": needs_wa,
            "whatsapp_url": wa_url,
            "answer": clean_reply,
        }
    except Exception:
        return {
            "ok": False,
            "show_whatsapp": True,
            "whatsapp_url": wa_url,
            "answer": (
                "Maaf, layanan AI sedang mengalami gangguan sementara. Silakan hubungi admin langsung via WhatsApp."
                if lang != "en"
                else "Sorry, the AI service is temporarily unavailable. Please contact our admin directly via WhatsApp."
            ),
        }


def translate_fields_to_english(fields_dict, html_keys=None):
    """Terjemahkan dictionary field Indonesia -> Inggris menggunakan Gemini dengan menjaga format HTML."""
    cfg = GeminiConfig.get_solo()
    if not cfg.translation_enabled:
        return False, {}, "Terjemahan otomatis sedang dinonaktifkan."
    api_key = cfg.get_api_key()
    if not api_key:
        return False, {}, "API key Gemini belum diatur."
    if not cfg.consume_translate_quota():
        return False, {}, "Batas pemakaian terjemahan harian tercapai."

    html_keys = set(html_keys or [])
    non_empty = {k: v for k, v in fields_dict.items() if v and str(v).strip()}
    if not non_empty:
        return True, {}, ""

    prompt = (
        "Translate the following Indonesian academic university website JSON values into natural, professional English. "
        "CRITICAL RULES:\n"
        "1. Return ONLY a valid JSON object with the exact same keys.\n"
        "2. For fields marked as HTML or containing HTML tags (from CKEditor), preserve ALL HTML tags, attributes, image src URLs, anchor href URLs, and layout structure verbatim; translate ONLY human-readable text.\n"
        "3. Do NOT translate personal proper names, academic titles after names (e.g. M.Si., S.Sos.), URLs, or codes.\n\n"
        f"HTML_KEYS: {sorted(html_keys)}\n"
        f"INPUT_JSON:\n{json.dumps(non_empty, ensure_ascii=False)}"
    )

    try:
        raw = _call_gemini(
            api_key=api_key,
            model_name=cfg.model_name,
            contents=[{"role": "user", "parts": [{"text": prompt}]}],
            temperature=0.1,
            max_tokens=4096,
            timeout=30,
        )
        # Strip optional markdown code fences
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE | re.MULTILINE).strip()
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            return False, {}, "Format respons terjemahan tidak valid."
        result = {}
        for k in non_empty:
            val = str(parsed.get(k, "") or "").strip()
            if k in html_keys and val:
                val = sanitize_html(val)
            result[k] = val
        return True, result, ""
    except Exception as exc:
        return False, {}, str(exc)


def auto_translate_instance(instance, field_names, html_keys=None, save=True):
    """Terjemahkan field model tertentu ke kolom *_en saat konten diterbitkan atau diperbarui."""
    payload = {}
    for fname in field_names:
        val = getattr(instance, fname, "")
        if val and str(val).strip():
            payload[fname] = str(val)

    if not payload:
        return False, "Tidak ada konten teks untuk diterjemahkan."

    ok, translated, err = translate_fields_to_english(payload, html_keys=html_keys)
    if ok:
        for fname, val_en in translated.items():
            setattr(instance, f"{fname}_en", val_en)
        instance.translation_status = "auto"
        instance.translation_updated_at = timezone.now()
    else:
        if instance.translation_status != "manual":
            cfg = GeminiConfig.get_solo()
            instance.translation_status = "failed" if cfg.has_api_key else "pending"
    if save:
        update_cols = [f"{f}_en" for f in field_names] + ["translation_status", "translation_updated_at"]
        instance.save(update_fields=[c for c in update_cols if hasattr(instance, c)])
    return ok, err
