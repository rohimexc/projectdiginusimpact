"""Views untuk Gemini AI Assistant, Pengaturan Bahasa ID/EN, Pengaturan Tema, dan Manajemen Terjemahan."""
import json

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from akun.models import UserPreference
from akun.security import log_security_event, safe_next_url, sanitize_html, staff_admin_required, superuser_required
from landing.models import (
    AkademikPage,
    Berita,
    EventTerdekat,
    Galeri,
    Hero,
    MisiItem,
    TentangPage,
    TujuanItem,
    VisiMisiTujuan,
)

from .gemini_service import ask_gemini_assistant, auto_translate_instance, test_gemini_connection
from .models import GEMINI_MODEL_CHOICES, GeminiConfig, Menu, Page, QuickLink, SiteSetting


def set_language_view(request):
    """Ubah bahasa publik ID/EN sambil tetap berada di halaman yang sama."""
    lang = (request.POST.get("lang") or request.GET.get("lang") or "id").strip().lower()
    if lang not in ("id", "en"):
        lang = "id"

    request.session["site_lang"] = lang
    if request.user.is_authenticated:
        pref, _ = UserPreference.objects.get_or_create(user=request.user)
        pref.language = lang
        pref.save(update_fields=["language", "updated_at"])

    raw_next = request.POST.get("next") or request.GET.get("next") or request.META.get("HTTP_REFERER") or "/"
    target = safe_next_url(request, raw_next, "/")
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "lang": lang, "redirect": target})
    return redirect(target)


@require_POST
def set_theme_view(request):
    """Simpan preferensi Mode Terang, Gelap, atau Ikuti Perangkat."""
    theme = ""
    if request.content_type and "application/json" in request.content_type:
        try:
            body = json.loads(request.body.decode("utf-8") or "{}")
            theme = str(body.get("theme") or "").strip().lower()
        except Exception:
            theme = ""
    if not theme:
        theme = (request.POST.get("theme") or "").strip().lower()

    if theme not in ("light", "dark", "system"):
        return JsonResponse({"ok": False, "message": "Pilihan tema tidak valid."}, status=400)

    request.session["site_theme"] = theme
    if request.user.is_authenticated:
        pref, _ = UserPreference.objects.get_or_create(user=request.user)
        pref.theme = theme
        pref.save(update_fields=["theme", "updated_at"])
    return JsonResponse({"ok": True, "theme": theme})


@require_POST
def ai_chat_api_view(request):
    """Endpoint publik AI Assistant Gemini berbasis informasi publik prodi + fallback WhatsApp."""
    try:
        if request.content_type and "application/json" in request.content_type:
            data = json.loads(request.body.decode("utf-8") or "{}")
        else:
            data = request.POST
    except Exception:
        return JsonResponse({"ok": False, "show_whatsapp": True, "answer": "Permintaan tidak valid."}, status=400)

    message = str(data.get("message") or "").strip()
    history = data.get("history") if isinstance(data.get("history"), list) else []
    lang = request.session.get("site_lang", "id")

    if not message:
        cfg = GeminiConfig.get_solo()
        return JsonResponse(
            {
                "ok": False,
                "show_whatsapp": True,
                "whatsapp_url": cfg.get_whatsapp_url(),
                "answer": "Silakan tuliskan pertanyaan terlebih dahulu." if lang != "en" else "Please enter your question first.",
            },
            status=400,
        )

    result = ask_gemini_assistant(message, lang=lang, history=history)
    return JsonResponse(result)


@superuser_required
def dashboard_ai_settings_view(request):
    """Manajemen Pengaturan Gemini AI Assistant & Terjemahan."""
    cfg = GeminiConfig.get_solo()
    cfg._reset_counters_if_needed()

    if request.method == "POST":
        cfg.ai_enabled = request.POST.get("ai_enabled") == "on"
        cfg.translation_enabled = request.POST.get("translation_enabled") == "on"

        model_name = (request.POST.get("model_name") or "").strip()
        allowed_models = {m[0] for m in GEMINI_MODEL_CHOICES}
        if model_name in allowed_models:
            cfg.model_name = model_name

        new_key = (request.POST.get("api_key") or "").strip()
        if request.POST.get("clear_api_key") == "on":
            cfg.set_api_key("")
        elif new_key:
            cfg.set_api_key(new_key)

        cfg.system_instruction = (request.POST.get("system_instruction") or "").strip() or cfg.system_instruction
        cfg.greeting_id = (request.POST.get("greeting_id") or "").strip() or cfg.greeting_id
        cfg.greeting_en = (request.POST.get("greeting_en") or "").strip() or cfg.greeting_en
        cfg.whatsapp_number = (request.POST.get("whatsapp_number") or "").strip() or "6287756297493"

        cfg.include_kontak = request.POST.get("include_kontak") == "on"
        cfg.include_tentang = request.POST.get("include_tentang") == "on"
        cfg.include_visi_misi = request.POST.get("include_visi_misi") == "on"
        cfg.include_akademik = request.POST.get("include_akademik") == "on"
        cfg.include_dosen = request.POST.get("include_dosen") == "on"
        cfg.include_tendik = request.POST.get("include_tendik") == "on"
        cfg.include_berita = request.POST.get("include_berita") == "on"
        cfg.include_event = request.POST.get("include_event") == "on"
        cfg.include_pages = request.POST.get("include_pages") == "on"

        try:
            cfg.ai_daily_limit = max(0, int(request.POST.get("ai_daily_limit") or 100))
        except (ValueError, TypeError):
            cfg.ai_daily_limit = 100
        try:
            cfg.translate_daily_limit = max(0, int(request.POST.get("translate_daily_limit") or 200))
        except (ValueError, TypeError):
            cfg.translate_daily_limit = 200

        cfg.save()
        log_security_event(
            request,
            event_type="ai_config_changed",
            summary=f"Pengaturan AI Assistant & Gemini diperbarui (AI={'Aktif' if cfg.ai_enabled else 'Nonaktif'}, Model={cfg.model_name})",
            severity="info",
            actor=request.user,
        )
        messages.success(request, "Pengaturan AI Assistant & Gemini berhasil disimpan.")
        return redirect("cms:dashboard_ai_settings")

    return render(
        request,
        "landing/admin/ai_settings.html",
        {
            "cfg": cfg,
            "model_choices": GEMINI_MODEL_CHOICES,
        },
    )


@superuser_required
@require_POST
def dashboard_ai_test_view(request):
    """Uji koneksi API Key & model Gemini langsung dari halaman Pengaturan AI."""
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}") if request.content_type and "application/json" in request.content_type else request.POST
    except Exception:
        payload = {}

    raw_key = str(payload.get("api_key") or "").strip() or None
    model_name = str(payload.get("model_name") or "").strip() or None
    ok, msg = test_gemini_connection(api_key=raw_key, model_name=model_name)

    log_security_event(
        request,
        event_type="ai_connection_test",
        summary=f"Uji koneksi Gemini ({'Berhasil' if ok else 'Gagal'}) oleh '{request.user.username}'",
        severity="info" if ok else "warning",
        actor=request.user,
    )
    return JsonResponse({"ok": ok, "message": msg}, status=200 if ok else 400)


# ==========================================
# MANAJEMEN TERJEMAHAN KONTEN PUBLIK (ID -> EN)
# ==========================================

TRANSLATION_REGISTRY = {
    "berita": {
        "label": "Berita",
        "model": Berita,
        "queryset": lambda: Berita.objects.all().order_by("-post_date"),
        "title_fn": lambda o: o.judul,
        "fields": [
            ("judul", "Judul Berita", "text"),
            ("konten", "Isi Konten (HTML)", "html"),
        ],
    },
    "page": {
        "label": "Halaman Dinamis CMS",
        "model": Page,
        "queryset": lambda: Page.objects.filter(status="published").order_by("title"),
        "title_fn": lambda o: o.title,
        "fields": [
            ("title", "Judul Halaman", "text"),
            ("meta_description", "Deskripsi Ringkas", "textarea"),
            ("html_content", "Isi Halaman (HTML)", "html"),
        ],
    },
    "menu": {
        "label": "Menu Navigasi",
        "model": Menu,
        "queryset": lambda: Menu.objects.filter(is_active=True).order_by("order", "id"),
        "title_fn": lambda o: o.title,
        "fields": [("title", "Judul Menu", "text")],
    },
    "tentang": {
        "label": "Menu Tentang",
        "model": TentangPage,
        "queryset": lambda: TentangPage.objects.all().order_by("id"),
        "title_fn": lambda o: o.judul,
        "fields": [
            ("judul", "Judul Sub-Menu", "text"),
            ("konten", "Isi Konten (HTML)", "html"),
        ],
    },
    "visi_misi": {
        "label": "Visi & Pengantar",
        "model": VisiMisiTujuan,
        "queryset": lambda: VisiMisiTujuan.objects.all().order_by("id"),
        "title_fn": lambda o: "Rumusan Visi, Pengantar Misi & Tujuan",
        "fields": [
            ("visi", "Rumusan Visi", "textarea"),
            ("pengantar_misi", "Pengantar Misi", "textarea"),
            ("pengantar_tujuan", "Pengantar Tujuan", "textarea"),
        ],
    },
    "misi": {
        "label": "Poin Misi",
        "model": MisiItem,
        "queryset": lambda: MisiItem.objects.all().order_by("urutan", "id"),
        "title_fn": lambda o: f"Misi #{o.urutan}: {o.deskripsi[:60]}",
        "fields": [("deskripsi", "Teks Poin Misi", "textarea")],
    },
    "tujuan": {
        "label": "Poin Tujuan",
        "model": TujuanItem,
        "queryset": lambda: TujuanItem.objects.all().order_by("urutan", "id"),
        "title_fn": lambda o: f"Tujuan #{o.urutan}: {o.judul}",
        "fields": [
            ("judul", "Judul Tujuan", "text"),
            ("deskripsi", "Deskripsi Tujuan", "textarea"),
        ],
    },
    "akademik": {
        "label": "Halaman Akademik",
        "model": AkademikPage,
        "queryset": lambda: AkademikPage.objects.all().order_by("urutan", "id"),
        "title_fn": lambda o: o.judul,
        "fields": [
            ("judul", "Judul Sub-Menu", "text"),
            ("subjudul", "Subjudul / Keterangan Singkat", "textarea"),
            ("konten", "Isi Konten (HTML)", "html"),
        ],
    },
    "event": {
        "label": "Event Terdekat",
        "model": EventTerdekat,
        "queryset": lambda: EventTerdekat.objects.all().order_by("urutan", "tanggal_event"),
        "title_fn": lambda o: f"{o.kategori} - {o.nama_mahasiswa}",
        "fields": [
            ("kategori", "Kategori Event", "text"),
            ("lokasi", "Lokasi / Ruangan", "text"),
        ],
    },
    "galeri": {
        "label": "Galeri Kegiatan",
        "model": Galeri,
        "queryset": lambda: Galeri.objects.all().order_by("urutan", "-id"),
        "title_fn": lambda o: o.judul or f"Foto Galeri #{o.id}",
        "fields": [("judul", "Judul / Caption Foto", "text")],
    },
    "hero": {
        "label": "Hero Banner",
        "model": Hero,
        "queryset": lambda: Hero.objects.all().order_by("id"),
        "title_fn": lambda o: o.judul,
        "fields": [
            ("subjudul", "Subjudul Hero", "text"),
            ("judul", "Judul Utama Hero", "text"),
            ("deskripsi", "Deskripsi Hero", "textarea"),
        ],
    },
    "site": {
        "label": "Pengaturan Situs & Footer",
        "model": SiteSetting,
        "queryset": lambda: SiteSetting.objects.all(),
        "title_fn": lambda o: o.header_title,
        "fields": [
            ("header_subtitle", "Subjudul Header", "text"),
            ("footer_description", "Deskripsi Footer", "textarea"),
            ("contact_title", "Judul Kontak", "text"),
            ("contact_subtitle", "Subjudul Kontak", "text"),
        ],
    },
    "quicklink": {
        "label": "Tautan Cepat Footer",
        "model": QuickLink,
        "queryset": lambda: QuickLink.objects.filter(is_active=True).order_by("order", "id"),
        "title_fn": lambda o: o.title,
        "fields": [("title", "Judul Tautan", "text")],
    },
}


@staff_admin_required
def dashboard_terjemahan_list(request):
    """Daftar status terjemahan konten publik (ID -> EN) beserta edit manual & terjemahkan ulang."""
    cfg = GeminiConfig.get_solo()
    cfg._reset_counters_if_needed()

    if request.method == "POST" and request.POST.get("action") == "batch_translate":
        processed = 0
        succeeded = 0
        for key, meta in TRANSLATION_REGISTRY.items():
            for obj in meta["queryset"]():
                if obj.translation_status in ("pending", "failed"):
                    field_names = [f[0] for f in meta["fields"]]
                    html_keys = {f[0] for f in meta["fields"] if f[2] == "html"}
                    ok, _ = auto_translate_instance(obj, field_names, html_keys=html_keys)
                    processed += 1
                    if ok:
                        succeeded += 1
                    if processed >= 10:
                        break
            if processed >= 10:
                break
        log_security_event(
            request,
            event_type="translation_run",
            summary=f"Terjemahan batch Gemini: {succeeded}/{processed} item berhasil",
            severity="info",
            actor=request.user,
        )
        if processed == 0:
            messages.info(request, "Seluruh konten publik sudah memiliki terjemahan.")
        else:
            messages.success(request, f"Proses terjemahan batch selesai: {succeeded} dari {processed} item berhasil diterjemahkan.")
        return redirect("cms:dashboard_terjemahan_list")

    selected_type = request.GET.get("type", "").strip()
    selected_status = request.GET.get("status", "").strip()
    q = request.GET.get("q", "").strip().lower()

    rows = []
    counts = {"total": 0, "auto": 0, "manual": 0, "pending": 0, "failed": 0}

    for key, meta in TRANSLATION_REGISTRY.items():
        if selected_type and key != selected_type:
            continue
        for obj in meta["queryset"]():
            counts["total"] += 1
            st = getattr(obj, "translation_status", "pending")
            if st in counts:
                counts[st] += 1
            if selected_status and st != selected_status:
                continue
            title_txt = meta["title_fn"](obj)
            if q and q not in title_txt.lower() and q not in meta["label"].lower():
                continue
            field_names = [f[0] for f in meta["fields"]]
            has_en = any(bool((getattr(obj, f"{fn}_en", "") or "").strip()) for fn in field_names)
            rows.append(
                {
                    "model_key": key,
                    "type_label": meta["label"],
                    "pk": obj.pk,
                    "title": title_txt,
                    "status": st,
                    "status_label": obj.get_translation_status_display() if hasattr(obj, "get_translation_status_display") else st,
                    "has_en": has_en,
                    "updated_at": getattr(obj, "translation_updated_at", None),
                }
            )

    return render(
        request,
        "landing/admin/terjemahan_list.html",
        {
            "rows": rows,
            "counts": counts,
            "cfg": cfg,
            "type_choices": [(k, v["label"]) for k, v in TRANSLATION_REGISTRY.items()],
            "selected_type": selected_type,
            "selected_status": selected_status,
            "search_query": request.GET.get("q", "").strip(),
        },
    )


@staff_admin_required
def dashboard_terjemahan_edit(request, model_key, pk):
    """Edit terjemahan bahasa Inggris secara manual sambil menjaga format HTML/link/gambar."""
    meta = TRANSLATION_REGISTRY.get(model_key)
    if not meta:
        messages.error(request, "Jenis konten tidak dikenali.")
        return redirect("cms:dashboard_terjemahan_list")

    obj = get_object_or_404(meta["model"], pk=pk)

    if request.method == "POST":
        update_cols = ["translation_status", "translation_updated_at"]
        for fname, _, ftype in meta["fields"]:
            val_en = request.POST.get(f"{fname}_en", "").strip()
            if ftype == "html" and val_en:
                val_en = sanitize_html(val_en)
            setattr(obj, f"{fname}_en", val_en)
            update_cols.append(f"{fname}_en")

        obj.translation_status = "manual"
        obj.translation_updated_at = timezone.now()
        obj.save(update_fields=update_cols)
        log_security_event(
            request,
            event_type="translation_run",
            summary=f"Terjemahan EN manual diperbarui untuk {meta['label']} #{obj.pk}",
            severity="info",
            actor=request.user,
        )
        messages.success(request, f"Terjemahan bahasa Inggris untuk {meta['label']} berhasil disimpan.")
        return redirect("cms:dashboard_terjemahan_list")

    field_items = []
    for fname, label, ftype in meta["fields"]:
        field_items.append(
            {
                "name": fname,
                "label": label,
                "type": ftype,
                "value_id": getattr(obj, fname, "") or "",
                "value_en": getattr(obj, f"{fname}_en", "") or "",
            }
        )

    return render(
        request,
        "landing/admin/terjemahan_edit.html",
        {
            "meta": meta,
            "model_key": model_key,
            "obj": obj,
            "title_display": meta["title_fn"](obj),
            "field_items": field_items,
        },
    )


@staff_admin_required
@require_POST
def dashboard_terjemahan_auto(request, model_key, pk):
    """Tombol Terjemahkan Ulang via Gemini untuk item tertentu."""
    meta = TRANSLATION_REGISTRY.get(model_key)
    if not meta:
        messages.error(request, "Jenis konten tidak dikenali.")
        return redirect("cms:dashboard_terjemahan_list")

    obj = get_object_or_404(meta["model"], pk=pk)
    field_names = [f[0] for f in meta["fields"]]
    html_keys = {f[0] for f in meta["fields"] if f[2] == "html"}
    ok, err = auto_translate_instance(obj, field_names, html_keys=html_keys)

    log_security_event(
        request,
        event_type="translation_run",
        summary=f"Terjemahkan ulang {meta['label']} #{obj.pk}: {'Berhasil' if ok else 'Gagal'}",
        severity="info" if ok else "warning",
        actor=request.user,
    )
    if ok:
        messages.success(request, f"Terjemahan ulang untuk '{meta['title_fn'](obj)}' berhasil diperbarui.")
    else:
        messages.error(request, f"Gagal menerjemahkan: {err}")
    return redirect("cms:dashboard_terjemahan_list")
