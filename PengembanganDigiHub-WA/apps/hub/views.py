import calendar
import csv
import datetime
import json
import os
import platform
import secrets
import shutil
import time
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.contacts.models import normalize_wa_number
from apps.devices.models import WhatsAppDevice
from apps.messaging.models import BroadcastCampaign, BroadcastRecipient
from .models import (
    ActivityLog,
    AutoForm,
    AutoFormSubmission,
    BookingRecord,
    BookingService,
    CatalogProduct,
    CertificateBatch,
    CertificateItem,
    ConvertedPDF,
    Event,
    EventParticipant,
    FlyerBrandKit,
    FlyerItem,
    FollowUpRule,
    InvoiceRecord,
    InvoiceTemplate,
    KnowledgeDocument,
    OptOutNumber,
    PaymentAccount,
    SchoolBroadcastBatch,
    SchoolBroadcastItem,
    SupportTicket,
    SystemAlert,
    TicketSetting,
    ToolBotSetting,
    UnansweredQuestion,
    Workflow,
    WorkflowLog,
    generate_short_code,
)


def log_activity(user, module: str, action: str, severity: str = "info", detail: str = "") -> None:
    try:
        ActivityLog.objects.create(
            user=user if (user and user.is_authenticated) else None,
            module=module,
            action=action,
            severity=severity,
            detail=detail,
        )
    except Exception:
        pass


# ============================================================
# 4. BROADCAST: Kalender, Sekolah (Ortu), Daftar Opt-Out
# ============================================================

@login_required
def broadcast_calendar_view(request):
    today = timezone.localdate()
    try:
        year = int(request.GET.get("year", today.year))
        month = int(request.GET.get("month", today.month))
        if not (1 <= month <= 12):
            month = today.month
    except ValueError:
        year, month = today.year, today.month

    campaigns = BroadcastCampaign.objects.filter(
        user=request.user,
        scheduled_at__year=year,
        scheduled_at__month=month,
    ).order_by("scheduled_at")

    by_day: dict[int, list] = {}
    for c in campaigns:
        d = timezone.localtime(c.scheduled_at).day
        by_day.setdefault(d, []).append(c)

    cal = calendar.Calendar(firstweekday=0)
    weeks = []
    for week in cal.monthdayscalendar(year, month):
        weeks.append([{"day": d, "campaigns": by_day.get(d, [])} for d in week])

    prev_month = month - 1 if month > 1 else 12
    prev_year = year if month > 1 else year - 1
    next_month = month + 1 if month < 12 else 1
    next_year = year if month < 12 else year + 1

    return render(
        request,
        "hub/broadcast_calendar.html",
        {
            "page_title": "Kalender Broadcast",
            "year": year,
            "month": month,
            "month_name": calendar.month_name[month],
            "weeks": weeks,
            "campaigns": campaigns,
            "prev_year": prev_year,
            "prev_month": prev_month,
            "next_year": next_year,
            "next_month": next_month,
        },
    )


@login_required
def broadcast_school_view(request):
    devices = WhatsAppDevice.objects.filter(user=request.user)
    if request.method == "POST":
        action = request.POST.get("action", "create_batch")
        if action == "create_batch":
            title = request.POST.get("title", "").strip() or "Pengumuman Sekolah"
            tpl = request.POST.get("message_template", "").strip()
            raw_rows = request.POST.get("rows_text", "").strip()
            device = devices.filter(pk=request.POST.get("device_id")).first()

            batch = SchoolBroadcastBatch.objects.create(
                user=request.user,
                device=device,
                title=title,
                message_template=tpl or "Halo Bapak/Ibu, info ananda {{nama_siswa}} ({{kelas}}): {{info}}. Balas *{{kode}}* untuk konfirmasi.",
            )
            created = 0
            for line in raw_rows.splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) < 3:
                    continue
                student_name, class_name, parent_phone = parts[0], parts[1], normalize_wa_number(parts[2])
                info_text = parts[3] if len(parts) > 3 else ""
                if not student_name or len(parent_phone) < 8:
                    continue
                SchoolBroadcastItem.objects.create(
                    batch=batch,
                    student_name=student_name,
                    class_name=class_name,
                    parent_phone=parent_phone,
                    info_text=info_text,
                    confirm_code=generate_short_code("OK-", 6),
                )
                created += 1
            log_activity(request.user, "Broadcast", f"Buat batch Sekolah '{title}' ({created} siswa)")
            messages.success(request, f"Batch '{title}' dibuat dengan {created} data siswa/orang tua.")
            return redirect("hub:broadcast_school")

        elif action == "confirm_item":
            item = get_object_or_404(SchoolBroadcastItem, pk=request.POST.get("item_id"), batch__user=request.user)
            item.status = SchoolBroadcastItem.Status.CONFIRMED
            item.confirmed_at = timezone.now()
            item.save(update_fields=["status", "confirmed_at"])
            messages.success(request, f"Konfirmasi orang tua {item.student_name} dicatat.")
            return redirect("hub:broadcast_school")

    batches = SchoolBroadcastBatch.objects.filter(user=request.user).prefetch_related("items")
    return render(
        request,
        "hub/broadcast_school.html",
        {"page_title": "Sekolah (Ortu)", "batches": batches, "devices": devices},
    )


@login_required
def broadcast_optout_view(request):
    if request.method == "POST":
        phone = normalize_wa_number(request.POST.get("phone_number", ""))
        reason = request.POST.get("reason", "").strip()
        if len(phone) < 8:
            messages.error(request, "Nomor WhatsApp tidak valid.")
        else:
            obj, created = OptOutNumber.objects.get_or_create(
                user=request.user,
                phone_number=phone,
                defaults={"reason": reason, "source": OptOutNumber.Source.MANUAL},
            )
            if created:
                messages.success(request, f"Nomor {phone} ditambahkan ke Daftar Opt-Out.")
            else:
                messages.info(request, f"Nomor {phone} sudah ada di Daftar Opt-Out.")
        return redirect("hub:broadcast_optout")

    q = request.GET.get("q", "").strip()
    items = OptOutNumber.objects.filter(user=request.user)
    if q:
        items = items.filter(phone_number__icontains=q) | items.filter(reason__icontains=q)
        items = items.filter(user=request.user).distinct()

    return render(
        request,
        "hub/broadcast_optout.html",
        {"page_title": "Daftar Opt-Out", "items": items, "search_q": q},
    )


@require_POST
@login_required
def optout_delete_view(request, pk: int):
    item = get_object_or_404(OptOutNumber, pk=pk, user=request.user)
    phone = item.phone_number
    item.delete()
    messages.success(request, f"Nomor {phone} dihapus dari Daftar Opt-Out.")
    return redirect("hub:broadcast_optout")


# ============================================================
# 5. OTOMATISASI: Follow-Up, Katalog, Auto-Form, KB AI, Workflow
# ============================================================

@login_required
def followup_view(request):
    devices = WhatsAppDevice.objects.filter(user=request.user)
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        msg = request.POST.get("message", "").strip()
        if not title or not msg:
            messages.error(request, "Judul dan pesan follow-up wajib diisi.")
        else:
            FollowUpRule.objects.create(
                user=request.user,
                device=devices.filter(pk=request.POST.get("device_id")).first(),
                title=title,
                trigger_keyword=request.POST.get("trigger_keyword", "").strip(),
                delay_hours=max(1, int(request.POST.get("delay_hours", 24) or 24)),
                message=msg,
                cancel_on_reply=bool(request.POST.get("cancel_on_reply")),
                is_active=True,
            )
            messages.success(request, f"Aturan follow-up '{title}' berhasil ditambahkan.")
        return redirect("hub:followup")

    rules = FollowUpRule.objects.filter(user=request.user).select_related("device")
    return render(
        request,
        "hub/automation_followup.html",
        {"page_title": "Follow-Up Otomatis", "rules": rules, "devices": devices},
    )


@require_POST
@login_required
def followup_toggle_view(request, pk: int):
    rule = get_object_or_404(FollowUpRule, pk=pk, user=request.user)
    rule.is_active = not rule.is_active
    rule.save(update_fields=["is_active"])
    return redirect("hub:followup")


@require_POST
@login_required
def followup_delete_view(request, pk: int):
    get_object_or_404(FollowUpRule, pk=pk, user=request.user).delete()
    messages.success(request, "Aturan follow-up dihapus.")
    return redirect("hub:followup")


@login_required
def catalog_view(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        if not name:
            messages.error(request, "Nama produk wajib diisi.")
        else:
            CatalogProduct.objects.create(
                user=request.user,
                sku=request.POST.get("sku", "").strip() or generate_short_code("SKU-", 5),
                name=name,
                category=request.POST.get("category", "Umum").strip() or "Umum",
                price=max(0, int(request.POST.get("price", 0) or 0)),
                stock=max(0, int(request.POST.get("stock", 0) or 0)),
                description=request.POST.get("description", "").strip(),
                image_url=request.POST.get("image_url", "").strip(),
            )
            messages.success(request, f"Produk '{name}' berhasil ditambahkan ke katalog.")
        return redirect("hub:catalog")

    q = request.GET.get("q", "").strip()
    products = CatalogProduct.objects.filter(user=request.user)
    if q:
        products = products.filter(name__icontains=q) | products.filter(category__icontains=q) | products.filter(sku__icontains=q)
        products = products.filter(user=request.user).distinct()
    return render(
        request,
        "hub/automation_catalog.html",
        {"page_title": "Katalog Produk", "products": products, "search_q": q},
    )


@require_POST
@login_required
def catalog_delete_view(request, pk: int):
    get_object_or_404(CatalogProduct, pk=pk, user=request.user).delete()
    messages.success(request, "Produk dihapus.")
    return redirect("hub:catalog")


@login_required
def autoform_view(request):
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        kw = request.POST.get("trigger_keyword", "").strip()
        questions = request.POST.get("questions_text", "").strip()
        if not title or not kw:
            messages.error(request, "Judul formulir dan kata kunci pemicu wajib diisi.")
        else:
            AutoForm.objects.create(
                user=request.user,
                title=title,
                trigger_keyword=kw,
                description=request.POST.get("description", "").strip(),
                questions_text=questions or "Siapa nama Anda?\nApa kebutuhan Anda?",
                auto_create_ticket=bool(request.POST.get("auto_create_ticket")),
            )
            messages.success(request, f"Auto-Form '{title}' berhasil disimpan.")
        return redirect("hub:autoform")

    forms_qs = AutoForm.objects.filter(user=request.user).prefetch_related("submissions")
    return render(
        request,
        "hub/automation_autoform.html",
        {"page_title": "Auto-Form WhatsApp", "forms_list": forms_qs},
    )


@require_POST
@login_required
def autoform_delete_view(request, pk: int):
    get_object_or_404(AutoForm, pk=pk, user=request.user).delete()
    messages.success(request, "Auto-Form dihapus.")
    return redirect("hub:autoform")


@login_required
def autoform_export_csv_view(request, pk: int):
    form_obj = get_object_or_404(AutoForm, pk=pk, user=request.user)
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="autoform_{form_obj.pk}.csv"'
    writer = csv.writer(resp)
    writer.writerow(["Waktu", "Nomor Pengirim", "Kode Tiket", "Jawaban"])
    for sub in form_obj.submissions.all():
        writer.writerow([sub.submitted_at.strftime("%Y-%m-%d %H:%M"), sub.sender_phone, sub.ticket_code, json.dumps(sub.answers_json, ensure_ascii=False)])
    return resp


@login_required
def knowledge_base_view(request):
    query_result = None
    if request.method == "POST":
        action = request.POST.get("action", "add_doc")
        if action == "add_doc":
            title = request.POST.get("title", "").strip()
            folder = request.POST.get("folder", "Umum").strip() or "Umum"
            content = request.POST.get("content", "").strip()
            upload = request.FILES.get("doc_file")
            source_name = ""

            if upload:
                source_name = upload.name
                ext = os.path.splitext(upload.name)[1].lower()
                try:
                    if ext == ".pdf":
                        from pypdf import PdfReader
                        reader = PdfReader(upload)
                        content = "\n".join((p.extract_text() or "") for p in reader.pages).strip()
                    else:
                        content = upload.read().decode("utf-8", errors="ignore").strip()
                except Exception as exc:
                    messages.error(request, f"Gagal membaca file: {exc}")
                    return redirect("hub:kb")

            if not title or not content:
                messages.error(request, "Judul dan isi dokumen (atau file teks/PDF) wajib diisi.")
            else:
                doc = KnowledgeDocument.objects.create(
                    user=request.user,
                    title=title,
                    folder=folder,
                    content=content,
                    source_filename=source_name,
                )
                messages.success(request, f"Dokumen '{doc.title}' berhasil ditambahkan ke Basis Pengetahuan AI.")
            return redirect("hub:kb")

        elif action == "resolve_unanswered":
            u = get_object_or_404(UnansweredQuestion, pk=request.POST.get("q_id"), user=request.user)
            u.is_resolved = True
            u.save(update_fields=["is_resolved"])
            return redirect("hub:kb")

        elif action == "test_rag":
            q = request.POST.get("test_query", "").strip().lower()
            words = [w for w in q.split() if len(w) > 2]
            matches = []
            for doc in KnowledgeDocument.objects.filter(user=request.user, is_active=True):
                hay = (doc.title + " " + doc.content).lower()
                score = sum(1 for w in words if w in hay)
                if score > 0:
                    matches.append((score, doc))
            matches.sort(key=lambda x: x[0], reverse=True)
            query_result = {"query": q, "matches": [m[1] for m in matches[:3]]}

    docs = KnowledgeDocument.objects.filter(user=request.user)
    unanswered = UnansweredQuestion.objects.filter(user=request.user, is_resolved=False)[:20]
    return render(
        request,
        "hub/automation_kb.html",
        {
            "page_title": "Basis Pengetahuan AI",
            "docs": docs,
            "unanswered": unanswered,
            "query_result": query_result,
        },
    )


@require_POST
@login_required
def kb_delete_view(request, pk: int):
    get_object_or_404(KnowledgeDocument, pk=pk, user=request.user).delete()
    messages.success(request, "Dokumen pengetahuan dihapus.")
    return redirect("hub:kb")


@login_required
def workflow_view(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        kw = request.POST.get("trigger_keyword", "").strip()
        steps_raw = request.POST.get("steps_text", "").strip()
        if not name or not kw:
            messages.error(request, "Nama workflow dan kata kunci pemicu wajib diisi.")
        else:
            steps = [line.strip() for line in steps_raw.splitlines() if line.strip()]
            Workflow.objects.create(
                user=request.user,
                name=name,
                trigger_keyword=kw,
                steps_json=steps or ["Kirim Pesan Sambutan", "Tambah Label Prospek"],
            )
            messages.success(request, f"Workflow '{name}' berhasil disimpan.")
        return redirect("hub:workflows")

    workflows = Workflow.objects.filter(user=request.user).prefetch_related("logs")
    return render(
        request,
        "hub/automation_workflow.html",
        {"page_title": "Workflow Builder", "workflows": workflows},
    )


@require_POST
@login_required
def workflow_toggle_view(request, pk: int):
    wf = get_object_or_404(Workflow, pk=pk, user=request.user)
    wf.is_active = not wf.is_active
    wf.save(update_fields=["is_active"])
    return redirect("hub:workflows")


@require_POST
@login_required
def workflow_delete_view(request, pk: int):
    get_object_or_404(Workflow, pk=pk, user=request.user).delete()
    messages.success(request, "Workflow dihapus.")
    return redirect("hub:workflows")


@require_POST
@login_required
def workflow_dryrun_view(request, pk: int):
    wf = get_object_or_404(Workflow, pk=pk, user=request.user)
    sample = request.POST.get("sample_text", "").strip() or wf.trigger_keyword
    matched = wf.trigger_keyword.lower() in sample.lower()
    summary = (
        f"Dry-run cocok! {len(wf.steps_json)} langkah disimulasikan: " + " → ".join(wf.steps_json)
        if matched
        else f"Dry-run tidak cocok dengan kata kunci '{wf.trigger_keyword}'."
    )
    WorkflowLog.objects.create(
        workflow=wf,
        input_text=sample,
        result_summary=summary,
        status="success" if matched else "skipped",
    )
    wf.run_count += 1
    wf.save(update_fields=["run_count"])
    messages.info(request, summary)
    return redirect("hub:workflows")


# ============================================================
# 6.1, 6.2, 6.3 TOOLS HELPERS (PDF History, Bot Settings, Flyer DB, Invoice DB)
# ============================================================

@require_POST
@login_required
def converted_pdf_delete_view(request, pk: int):
    pdf = get_object_or_404(ConvertedPDF, pk=pk, user=request.user)
    if pdf.file and os.path.exists(pdf.file.path):
        try:
            os.remove(pdf.file.path)
        except OSError:
            pass
    pdf.delete()
    messages.success(request, "Riwayat PDF dihapus.")
    return redirect("/messaging/tools/converter/?tab=results")


@require_POST
@login_required
def tool_bot_setting_save_view(request):
    setting, _ = ToolBotSetting.objects.get_or_create(user=request.user)
    tool = request.POST.get("tool", "converter")
    devices = WhatsAppDevice.objects.filter(user=request.user)
    if tool == "converter":
        setting.converter_bot_enabled = bool(request.POST.get("enabled"))
        setting.converter_device = devices.filter(pk=request.POST.get("device_id")).first()
        setting.save()
        messages.success(request, "Pengaturan Bot WA Konverter disimpan.")
        return redirect("/messaging/tools/converter/?tab=bot")
    setting.invoice_bot_enabled = bool(request.POST.get("enabled"))
    setting.invoice_device = devices.filter(pk=request.POST.get("device_id")).first()
    setting.save()
    messages.success(request, "Pengaturan Bot WA Invoice disimpan.")
    return redirect("/messaging/tools/invoice/?tab=bot")


@require_POST
@login_required
def flyer_brand_kit_save_view(request):
    kit, _ = FlyerBrandKit.objects.get_or_create(user=request.user)
    kit.header = request.POST.get("header", kit.header)[:120]
    kit.footer = request.POST.get("footer", kit.footer)[:120]
    kit.ratio = request.POST.get("ratio", kit.ratio)[:16]
    kit.color1 = request.POST.get("color1", kit.color1)[:16]
    kit.color2 = request.POST.get("color2", kit.color2)[:16]
    kit.bg_mode = request.POST.get("bg_mode", kit.bg_mode)[:16]
    kit.cta_color = request.POST.get("cta_color", kit.cta_color)[:16]
    kit.save()
    return JsonResponse({"ok": True})


@require_POST
@login_required
def flyer_item_save_view(request):
    item = FlyerItem.objects.create(
        user=request.user,
        title=request.POST.get("title", "Flyer Baru")[:180],
        subtitle=request.POST.get("subtitle", ""),
        point1=request.POST.get("point1", "")[:180],
        point2=request.POST.get("point2", "")[:180],
        cta=request.POST.get("cta", "Hubungi Kami Sekarang")[:100],
        ratio=request.POST.get("ratio", "4:5")[:16],
        caption=request.POST.get("caption", ""),
        scheduled_date=parse_date(request.POST.get("scheduled_date", "")) if request.POST.get("scheduled_date") else None,
        status=request.POST.get("status", "draft"),
    )
    return JsonResponse({"ok": True, "id": item.pk})


@require_POST
@login_required
def invoice_status_update_view(request, pk: int):
    inv = get_object_or_404(InvoiceRecord, pk=pk, user=request.user)
    new_status = request.POST.get("status", inv.status)
    if new_status in dict(InvoiceRecord.Status.choices):
        inv.status = new_status
        if new_status == InvoiceRecord.Status.PAID:
            inv.paid_amount = inv.total_due
        inv.proof_note = request.POST.get("proof_note", inv.proof_note)[:255]
        inv.save()
        messages.success(request, f"Status Invoice {inv.invoice_no} diperbarui ke {inv.get_status_display()}.")
    return redirect("/messaging/tools/invoice/?tab=history")


@require_POST
@login_required
def invoice_delete_view(request, pk: int):
    get_object_or_404(InvoiceRecord, pk=pk, user=request.user).delete()
    messages.success(request, "Riwayat invoice dihapus.")
    return redirect("/messaging/tools/invoice/?tab=history")


@require_POST
@login_required
def payment_account_add_view(request):
    bank = request.POST.get("bank_name", "").strip()
    num = request.POST.get("account_number", "").strip()
    holder = request.POST.get("account_holder", "").strip()
    if bank and num and holder:
        PaymentAccount.objects.create(
            user=request.user,
            bank_name=bank,
            account_number=num,
            account_holder=holder,
            account_type=request.POST.get("account_type", "bank"),
        )
        messages.success(request, f"Rekening {bank} berhasil ditambahkan.")
    else:
        messages.error(request, "Lengkapi nama bank/e-wallet, nomor, dan atas nama.")
    return redirect("/messaging/tools/invoice/?tab=payment")


@require_POST
@login_required
def payment_account_delete_view(request, pk: int):
    get_object_or_404(PaymentAccount, pk=pk, user=request.user).delete()
    messages.success(request, "Rekening dihapus.")
    return redirect("/messaging/tools/invoice/?tab=payment")


@require_POST
@login_required
def invoice_template_add_view(request):
    name = request.POST.get("name", "").strip()
    f = request.FILES.get("file")
    if name and f:
        InvoiceTemplate.objects.create(
            user=request.user,
            name=name,
            file=f,
            notes=request.POST.get("notes", "").strip()[:255],
        )
        messages.success(request, f"Template Word '{name}' berhasil diunggah.")
    else:
        messages.error(request, "Nama template dan file .docx wajib diisi.")
    return redirect("/messaging/tools/invoice/?tab=template")


@require_POST
@login_required
def invoice_template_delete_view(request, pk: int):
    tpl = get_object_or_404(InvoiceTemplate, pk=pk, user=request.user)
    if tpl.file and os.path.exists(tpl.file.path):
        try:
            os.remove(tpl.file.path)
        except OSError:
            pass
    tpl.delete()
    messages.success(request, "Template dihapus.")
    return redirect("/messaging/tools/invoice/?tab=template")


# ============================================================
# 6.4 TIKET & 6.5 SIMULATOR BOT
# ============================================================

@login_required
def ticket_list_view(request):
    setting, _ = TicketSetting.objects.get_or_create(user=request.user)
    if request.method == "POST":
        reporter = request.POST.get("reporter_name", "").strip()
        phone = normalize_wa_number(request.POST.get("reporter_phone", ""))
        subject = request.POST.get("subject", "").strip()
        if not reporter or not subject:
            messages.error(request, "Nama pelapor dan judul pengaduan wajib diisi.")
        else:
            code = f"{setting.prefix}-{timezone.now().strftime('%Y%m')}-{secrets.token_hex(2).upper()}"
            SupportTicket.objects.create(
                user=request.user,
                ticket_code=code,
                reporter_name=reporter,
                reporter_phone=phone,
                subject=subject,
                description=request.POST.get("description", "").strip(),
                department=request.POST.get("department", "Layanan Umum").strip() or "Layanan Umum",
            )
            messages.success(request, f"Tiket {code} berhasil dibuat.")
        return redirect("hub:tickets")

    status_filter = request.GET.get("status", "")
    tickets = SupportTicket.objects.filter(user=request.user)
    if status_filter in dict(SupportTicket.Status.choices):
        tickets = tickets.filter(status=status_filter)
    return render(
        request,
        "hub/tickets.html",
        {
            "page_title": "Tiket Pengaduan",
            "tickets": tickets,
            "setting": setting,
            "status_filter": status_filter,
        },
    )


@require_POST
@login_required
def ticket_update_view(request, pk: int):
    ticket = get_object_or_404(SupportTicket, pk=pk, user=request.user)
    ticket.status = request.POST.get("status", ticket.status)
    ticket.department = request.POST.get("department", ticket.department)[:80]
    ticket.disposition_note = request.POST.get("disposition_note", ticket.disposition_note)
    score = request.POST.get("satisfaction_score", "").strip()
    if score.isdigit() and 1 <= int(score) <= 5:
        ticket.satisfaction_score = int(score)
    ticket.save()
    messages.success(request, f"Tiket {ticket.ticket_code} diperbarui.")
    return redirect("hub:tickets")


@require_POST
@login_required
def ticket_settings_view(request):
    setting, _ = TicketSetting.objects.get_or_create(user=request.user)
    setting.prefix = (request.POST.get("prefix", "TKT").strip() or "TKT")[:16].upper()
    setting.digits = min(8, max(3, int(request.POST.get("digits", 4) or 4)))
    setting.reset_cycle = request.POST.get("reset_cycle", "monthly")
    setting.save()
    messages.success(request, "Pengaturan format nomor tiket disimpan.")
    return redirect("hub:tickets")


@login_required
def simulator_view(request):
    devices = WhatsAppDevice.objects.filter(user=request.user)
    return render(
        request,
        "hub/simulator.html",
        {"page_title": "Simulator Bot", "devices": devices},
    )


# ============================================================
# 6.6 BOOKING & ANTREAN
# ============================================================

@login_required
def booking_view(request):
    if request.method == "POST":
        action = request.POST.get("action", "add_service")
        if action == "add_service":
            name = request.POST.get("name", "").strip()
            if not name:
                messages.error(request, "Nama layanan wajib diisi.")
            else:
                BookingService.objects.create(
                    user=request.user,
                    name=name,
                    staff_name=request.POST.get("staff_name", "").strip(),
                    duration_min=max(10, int(request.POST.get("duration_min", 30) or 30)),
                    quota_per_slot=max(1, int(request.POST.get("quota_per_slot", 3) or 3)),
                    open_days=request.POST.get("open_days", "Sen,Sel,Rab,Kam,Jum").strip(),
                )
                messages.success(request, f"Layanan '{name}' berhasil ditambahkan.")
            return redirect("hub:booking")

        elif action == "add_booking":
            svc = get_object_or_404(BookingService, pk=request.POST.get("service_id"), user=request.user)
            bdate = parse_date(request.POST.get("booking_date", "")) or timezone.localdate()
            slot = request.POST.get("slot_time", "09:00").strip() or "09:00"
            existing = BookingRecord.objects.filter(
                service=svc, booking_date=bdate, slot_time=slot
            ).exclude(status="cancelled").count()
            if existing >= svc.quota_per_slot:
                messages.error(request, f"Slot {slot} pada {bdate} sudah penuh.")
            else:
                qnum = BookingRecord.objects.filter(service=svc, booking_date=bdate).count() + 1
                BookingRecord.objects.create(
                    service=svc,
                    booking_code=generate_short_code("BK-", 6),
                    queue_number=qnum,
                    customer_name=request.POST.get("customer_name", "").strip() or "Tamu",
                    customer_phone=normalize_wa_number(request.POST.get("customer_phone", "")),
                    booking_date=bdate,
                    slot_time=slot,
                )
                messages.success(request, f"Booking berhasil dibuat (Antrean #{qnum}).")
            return redirect("hub:booking")

    services = BookingService.objects.filter(user=request.user)
    records = BookingRecord.objects.filter(service__user=request.user).select_related("service")[:60]
    return render(
        request,
        "hub/booking.html",
        {"page_title": "Booking & Antrean", "services": services, "records": records},
    )


@require_POST
@login_required
def booking_service_delete_view(request, pk: int):
    get_object_or_404(BookingService, pk=pk, user=request.user).delete()
    messages.success(request, "Layanan booking dihapus.")
    return redirect("hub:booking")


@require_POST
@login_required
def booking_status_update_view(request, pk: int):
    rec = get_object_or_404(BookingRecord, pk=pk, service__user=request.user)
    status = request.POST.get("status", rec.status)
    if status in dict(BookingRecord.Status.choices):
        rec.status = status
        rec.save(update_fields=["status"])
        messages.success(request, f"Antrean #{rec.queue_number} diubah ke {rec.get_status_display()}.")
    return redirect("hub:booking")


# ============================================================
# 6.7 SERTIFIKAT MASSAL
# ============================================================

@login_required
def certificate_view(request):
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        names_raw = request.POST.get("participants_text", "").strip()
        if not title:
            messages.error(request, "Judul batch sertifikat wajib diisi.")
        else:
            batch = CertificateBatch.objects.create(
                user=request.user,
                title=title,
                event_name=request.POST.get("event_name", "").strip(),
                prefix=(request.POST.get("prefix", "CERT").strip() or "CERT").upper()[:32],
                orientation=request.POST.get("orientation", "landscape"),
            )
            count = 0
            for idx, line in enumerate(names_raw.splitlines(), start=1):
                parts = [p.strip() for p in line.split(",")]
                if not parts or not parts[0]:
                    continue
                CertificateItem.objects.create(
                    batch=batch,
                    cert_number=f"{batch.prefix}/{timezone.now().year}/{idx:04d}",
                    recipient_name=parts[0][:140],
                    recipient_phone=normalize_wa_number(parts[1]) if len(parts) > 1 else "",
                    verify_code=generate_short_code("VER-", 10),
                )
                count += 1
            messages.success(request, f"Batch '{title}' dibuat dengan {count} sertifikat + kode verifikasi publik.")
        return redirect("hub:certificates")

    batches = CertificateBatch.objects.filter(user=request.user).prefetch_related("items")
    return render(
        request,
        "hub/certificates.html",
        {"page_title": "Sertifikat Massal", "batches": batches},
    )


@require_POST
@login_required
def certificate_revoke_view(request, pk: int):
    item = get_object_or_404(CertificateItem, pk=pk, batch__user=request.user)
    item.status = CertificateItem.Status.REVOKED if item.status == CertificateItem.Status.VALID else CertificateItem.Status.VALID
    item.save(update_fields=["status"])
    messages.success(request, f"Status sertifikat {item.cert_number} diubah menjadi {item.get_status_display()}.")
    return redirect("hub:certificates")


# ============================================================
# 6.8 ACARA
# ============================================================

@login_required
def event_view(request):
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        if not title:
            messages.error(request, "Judul acara wajib diisi.")
        else:
            dt = parse_datetime(request.POST.get("event_date", "")) or timezone.now()
            if timezone.is_naive(dt):
                dt = timezone.make_aware(dt, timezone.get_current_timezone())
            Event.objects.create(
                user=request.user,
                title=title,
                mode=request.POST.get("mode", "offline"),
                location_or_link=request.POST.get("location_or_link", "").strip(),
                event_date=dt,
                quota=max(1, int(request.POST.get("quota", 100) or 100)),
            )
            messages.success(request, f"Acara '{title}' berhasil dibuat.")
        return redirect("hub:events")

    events = Event.objects.filter(user=request.user).prefetch_related("participants")
    return render(
        request,
        "hub/events.html",
        {"page_title": "Acara", "events": events},
    )


@login_required
def event_detail_view(request, pk: int):
    event = get_object_or_404(Event, pk=pk, user=request.user)
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        phone = normalize_wa_number(request.POST.get("phone", ""))
        if name:
            EventParticipant.objects.create(
                event=event, name=name, phone=phone, ticket_code=generate_short_code("EVT-", 6)
            )
            messages.success(request, f"Peserta '{name}' ditambahkan.")
        return redirect("hub:event_detail", pk=event.pk)

    participants = event.participants.all()
    return render(
        request,
        "hub/event_detail.html",
        {"page_title": event.title, "event": event, "participants": participants},
    )


@require_POST
@login_required
def event_rotate_qr_view(request, pk: int):
    event = get_object_or_404(Event, pk=pk, user=request.user)
    event.dynamic_qr_token = generate_short_code("QR-", 10)
    event.qr_updated_at = timezone.now()
    event.save(update_fields=["dynamic_qr_token", "qr_updated_at"])
    return JsonResponse({"ok": True, "token": event.dynamic_qr_token})


@require_POST
@login_required
def event_forward_certs_view(request, pk: int):
    event = get_object_or_404(Event, pk=pk, user=request.user)
    attended = event.participants.filter(checked_in=True)
    if not attended.exists():
        messages.warning(request, "Belum ada peserta yang check-in hadir.")
        return redirect("hub:event_detail", pk=event.pk)
    batch = CertificateBatch.objects.create(
        user=request.user,
        title=f"Sertifikat — {event.title}",
        event_name=event.title,
        prefix="EVT",
    )
    for idx, p in enumerate(attended, start=1):
        CertificateItem.objects.create(
            batch=batch,
            cert_number=f"EVT/{timezone.now().year}/{idx:04d}",
            recipient_name=p.name,
            recipient_phone=p.phone,
            verify_code=generate_short_code("VER-", 10),
        )
    messages.success(request, f"{attended.count()} peserta hadir diteruskan ke Sertifikat Massal.")
    return redirect("hub:certificates")


@login_required
def event_export_csv_view(request, pk: int):
    event = get_object_or_404(Event, pk=pk, user=request.user)
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="peserta_{event.slug}.csv"'
    writer = csv.writer(resp)
    writer.writerow(["Nama", "Nomor WA", "Kode Tiket", "RSVP", "Check-In", "Waktu Check-In"])
    for p in event.participants.all():
        writer.writerow([
            p.name,
            p.phone,
            p.ticket_code,
            p.get_rsvp_status_display(),
            "Ya" if p.checked_in else "Belum",
            p.checked_in_at.strftime("%Y-%m-%d %H:%M") if p.checked_in_at else "-",
        ])
    return resp


# ============================================================
# 8. SISTEM & ALERT (Admin Only)
# ============================================================

@login_required
def system_admin_view(request):
    if not request.user.is_admin_role:
        messages.error(request, "Halaman ini khusus Admin & Super Admin.")
        return redirect("accounts:dashboard")

    active_tab = request.GET.get("tab", "monitor")
    disconnected_devices = WhatsAppDevice.objects.exclude(status="connected")
    alerts = SystemAlert.objects.all()[:50]
    logs = ActivityLog.objects.select_related("user").all()[:80]

    # File upload inventory
    media_root = Path(settings.MEDIA_ROOT)
    uploaded_files = []
    total_media_bytes = 0
    if media_root.exists():
        for p in media_root.rglob("*"):
            if p.is_file():
                stat = p.stat()
                total_media_bytes += stat.st_size
                uploaded_files.append({
                    "rel_path": p.relative_to(media_root).as_posix(),
                    "name": p.name,
                    "size_kb": round(stat.st_size / 1024, 1),
                    "modified": datetime.datetime.fromtimestamp(stat.st_mtime),
                })

    # Health Center metrics (real sampling)
    t0 = time.perf_counter()
    user_count = User.objects.count()
    device_count = WhatsAppDevice.objects.count()
    pending_queue = BroadcastRecipient.objects.filter(status="pending").count()
    db_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    db_path = Path(settings.DATABASES["default"]["NAME"])
    db_size_mb = round(db_path.stat().st_size / (1024 * 1024), 2) if db_path.exists() else 0

    return render(
        request,
        "hub/system_admin.html",
        {
            "page_title": "Sistem & Alert",
            "active_tab": active_tab,
            "disconnected_devices": disconnected_devices,
            "alerts": alerts,
            "logs": logs,
            "uploaded_files": uploaded_files[:100],
            "total_media_mb": round(total_media_bytes / (1024 * 1024), 2),
            "health": {
                "python_version": platform.python_version(),
                "os": platform.platform(),
                "db_engine": connection.vendor,
                "db_size_mb": db_size_mb,
                "db_latency_ms": db_latency_ms,
                "user_count": user_count,
                "device_count": device_count,
                "connected_devices": device_count - disconnected_devices.count(),
                "pending_queue": pending_queue,
            },
        },
    )


@require_POST
@login_required
def system_alert_resolve_view(request, pk: int):
    if not request.user.is_admin_role:
        return redirect("accounts:dashboard")
    alert = get_object_or_404(SystemAlert, pk=pk)
    alert.is_resolved = True
    alert.resolved_at = timezone.now()
    alert.save(update_fields=["is_resolved", "resolved_at"])
    messages.success(request, "Alert ditandai selesai.")
    return redirect("/hub/system/?tab=monitor")


@require_POST
@login_required
def system_backup_create_view(request):
    if not request.user.is_admin_role:
        return redirect("accounts:dashboard")
    db_path = Path(settings.DATABASES["default"]["NAME"])
    if not db_path.exists():
        messages.error(request, "File database SQLite tidak ditemukan.")
        return redirect("/hub/system/?tab=backup")
    backup_dir = Path(settings.BASE_DIR) / "backups"
    backup_dir.mkdir(exist_ok=True)
    ts = timezone.now().strftime("%Y%m%d_%H%M%S")
    dest = backup_dir / f"digihub_backup_{ts}.sqlite3"
    shutil.copy2(db_path, dest)
    log_activity(request.user, "Backup", f"Unduh backup database {dest.name}")
    return FileResponse(open(dest, "rb"), as_attachment=True, filename=dest.name)


@require_POST
@login_required
def system_upload_delete_view(request, rel_path: str):
    if not request.user.is_admin_role:
        return redirect("accounts:dashboard")
    media_root = Path(settings.MEDIA_ROOT).resolve()
    target = (media_root / rel_path).resolve()
    if str(target).startswith(str(media_root)) and target.is_file():
        target.unlink()
        log_activity(request.user, "File Upload", f"Hapus file {rel_path}", severity="warning")
        messages.success(request, f"File {rel_path} dihapus.")
    else:
        messages.error(request, "Path file tidak valid.")
    return redirect("/hub/system/?tab=files")


@login_required
def activity_logs_export_csv_view(request):
    if not request.user.is_admin_role:
        return redirect("accounts:dashboard")
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="digihub_activity_logs.csv"'
    writer = csv.writer(resp)
    writer.writerow(["Waktu", "User", "Modul", "Keparahan", "Aksi", "Detail"])
    for log in ActivityLog.objects.select_related("user").all()[:500]:
        writer.writerow([
            log.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            log.user.username if log.user else "-",
            log.module,
            log.severity,
            log.action,
            log.detail,
        ])
    return resp


# ============================================================
# 11. HALAMAN PUBLIK (No Login Required)
# ============================================================

def public_privacy_view(request):
    return render(request, "hub/public_privacy.html")


def public_ticket_status_view(request):
    code = request.GET.get("code", "").strip().upper()
    ticket = SupportTicket.objects.filter(ticket_code__iexact=code).first() if code else None
    return render(request, "hub/public_ticket_status.html", {"code": code, "ticket": ticket})


def public_booking_view(request, user_id: int):
    owner = get_object_or_404(User, pk=user_id, is_active=True)
    services = BookingService.objects.filter(user=owner, is_active=True)
    created_booking = None
    if request.method == "POST":
        svc = get_object_or_404(BookingService, pk=request.POST.get("service_id"), user=owner, is_active=True)
        bdate = parse_date(request.POST.get("booking_date", "")) or timezone.localdate()
        slot = request.POST.get("slot_time", "09:00").strip() or "09:00"
        existing = BookingRecord.objects.filter(service=svc, booking_date=bdate, slot_time=slot).exclude(status="cancelled").count()
        if existing >= svc.quota_per_slot:
            messages.error(request, "Slot waktu yang dipilih sudah penuh. Pilih jam lain.")
        else:
            qnum = BookingRecord.objects.filter(service=svc, booking_date=bdate).count() + 1
            created_booking = BookingRecord.objects.create(
                service=svc,
                booking_code=generate_short_code("BK-", 6),
                queue_number=qnum,
                customer_name=request.POST.get("customer_name", "").strip() or "Pelanggan",
                customer_phone=normalize_wa_number(request.POST.get("customer_phone", "")),
                booking_date=bdate,
                slot_time=slot,
            )
    return render(
        request,
        "hub/public_booking.html",
        {"owner": owner, "services": services, "created_booking": created_booking},
    )


def public_event_register_view(request, slug: str):
    event = get_object_or_404(Event, slug=slug, is_active=True)
    ticket = None
    if request.method == "POST":
        if event.participants.count() >= event.quota:
            messages.error(request, "Maaf, kuota acara sudah penuh.")
        else:
            name = request.POST.get("name", "").strip()
            phone = normalize_wa_number(request.POST.get("phone", ""))
            if name:
                ticket = EventParticipant.objects.create(
                    event=event,
                    name=name,
                    phone=phone,
                    ticket_code=generate_short_code("EVT-", 6),
                )
    return render(request, "hub/public_event_register.html", {"event": event, "ticket": ticket})


def public_event_qr_view(request, slug: str):
    event = get_object_or_404(Event, slug=slug, is_active=True)
    return render(request, "hub/public_event_qr.html", {"event": event})


def public_event_checkin_view(request, slug: str):
    event = get_object_or_404(Event, slug=slug, is_active=True)
    token = request.GET.get("token", "").strip() or request.POST.get("token", "").strip()
    done = None
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        phone = normalize_wa_number(request.POST.get("phone", ""))
        part = EventParticipant.objects.filter(event=event, name__iexact=name).first()
        if not part:
            part = EventParticipant.objects.create(event=event, name=name or "Peserta", phone=phone)
        part.checked_in = True
        part.checked_in_at = timezone.now()
        part.rsvp_status = "confirmed"
        part.save()
        done = part
    return render(request, "hub/public_event_checkin.html", {"event": event, "token": token, "done": done})


def public_verify_cert_view(request, code: str):
    cert = CertificateItem.objects.select_related("batch").filter(verify_code__iexact=code).first()
    return render(request, "hub/public_verify_cert.html", {"code": code, "cert": cert})
