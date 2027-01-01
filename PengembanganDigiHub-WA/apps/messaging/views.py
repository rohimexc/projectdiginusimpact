import json
import os
import uuid
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files.storage import default_storage
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from apps.api.models import MessageLog, WebhookLog
from apps.api.services import send_message_via_engine
from apps.contacts.models import Contact, ContactLabel, MessageTemplate
from apps.contacts.models import normalize_wa_number
from apps.devices.models import WhatsAppDevice
from .forms import AutoReplyRuleForm, BroadcastCampaignForm
from .models import AutoReplyRule, BroadcastCampaign, BroadcastRecipient
from .services import (
    convert_images_to_pdf,
    delete_conversation,
    get_conversation_messages,
    get_inbox_conversations,
    mark_conversation_read,
    merge_pdf_files,
    populate_campaign_recipients,
    retry_failed_recipients,
    run_campaign_batch,
    simulate_auto_reply,
)


@login_required
def autoreply_list_view(request):
    """Manage keyword auto-reply rules and run the in-browser Auto-Reply Simulator."""
    form = AutoReplyRuleForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        rule = form.save(commit=False)
        rule.user = request.user
        rule.save()
        messages.success(request, f"Aturan auto-reply '{rule.keyword}' berhasil disimpan.")
        return redirect("messaging:autoreply")

    search_q = request.GET.get("q", "").strip()
    rules = AutoReplyRule.objects.filter(user=request.user).select_related("device")
    if search_q:
        rules = rules.filter(keyword__icontains=search_q) | rules.filter(reply_text__icontains=search_q)
        rules = rules.filter(user=request.user).distinct()

    devices = WhatsAppDevice.objects.filter(user=request.user)

    return render(
        request,
        "messaging/autoreply.html",
        {
            "page_title": "Otomatisasi",
            "form": form,
            "rules": rules,
            "devices": devices,
            "search_q": search_q,
            "active_rules_count": AutoReplyRule.objects.filter(user=request.user, is_active=True).count(),
            "templates_count": MessageTemplate.objects.filter(user=request.user).count(),
            "contacts_count": Contact.objects.filter(user=request.user).count(),
        },
    )


@require_POST
@login_required
def autoreply_simulate_view(request):
    """AJAX endpoint for Auto-Reply Simulator."""
    try:
        body = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"matched": False, "error": "Payload tidak valid."})

    device_id = body.get("device_id")
    test_text = body.get("text", "")
    device = WhatsAppDevice.objects.filter(user=request.user, pk=device_id).first()
    if not device:
        return JsonResponse({"matched": False, "error": "Perangkat tidak ditemukan."})

    return JsonResponse(simulate_auto_reply(request.user, device, test_text))


@require_POST
@login_required
def autoreply_toggle_view(request, pk: int):
    rule = get_object_or_404(AutoReplyRule, pk=pk, user=request.user)
    rule.is_active = not rule.is_active
    rule.save(update_fields=["is_active"])
    messages.success(
        request,
        f"Aturan '{rule.keyword}' {'diaktifkan' if rule.is_active else 'dinonaktifkan'}.",
    )
    return redirect("messaging:autoreply")


@require_POST
@login_required
def autoreply_delete_view(request, pk: int):
    rule = get_object_or_404(AutoReplyRule, pk=pk, user=request.user)
    rule.delete()
    messages.success(request, "Aturan auto-reply berhasil dihapus.")
    return redirect("messaging:autoreply")


@login_required
def broadcast_list_view(request):
    """Broadcast & Queue page with 3 tabs: Kirim Broadcast, Riwayat Campaign, Antrian Pesan."""
    active_tab = request.GET.get("tab", "send")
    form = BroadcastCampaignForm(request.POST or None, user=request.user)

    if request.method == "POST" and form.is_valid():
        campaign = form.save(commit=False)
        campaign.user = request.user
        campaign.status = BroadcastCampaign.Status.SCHEDULED
        campaign.save()

        # Support optional pasted list (1 line = nomor,nama,sapaan) or CSV upload
        pasted_raw = request.POST.get("pasted_recipients", "").strip()
        csv_file = request.FILES.get("csv_file")
        count = 0

        if csv_file:
            from apps.contacts.services import import_contacts_from_csv, render_message_variables

            import_contacts_from_csv(request.user, csv_file)

        if pasted_raw:
            from apps.contacts.services import render_message_variables

            recipients_to_create = []
            for line in pasted_raw.splitlines():
                parts = [p.strip() for p in line.split(",")]
                if not parts or not parts[0]:
                    continue
                phone = normalize_wa_number(parts[0])
                if len(phone) < 8:
                    continue
                name = parts[1] if len(parts) > 1 and parts[1] else phone
                greeting = parts[2] if len(parts) > 2 and parts[2] else "Kak"
                contact_obj, _ = Contact.objects.get_or_create(
                    user=request.user,
                    phone_number=phone,
                    defaults={"name": name[:120], "greeting": greeting[:32]},
                )
                recipients_to_create.append(
                    BroadcastRecipient(
                        campaign=campaign,
                        contact=contact_obj,
                        rendered_message=render_message_variables(
                            campaign.message_content, contact=contact_obj
                        ),
                        status=BroadcastRecipient.Status.PENDING,
                    )
                )
            if recipients_to_create:
                BroadcastRecipient.objects.bulk_create(recipients_to_create)
                count = len(recipients_to_create)
        else:
            count = populate_campaign_recipients(campaign)

        if count == 0:
            messages.warning(
                request,
                "Campaign dibuat, tetapi belum ada kontak pada segmen target yang dipilih.",
            )
        else:
            messages.success(
                request,
                f"Campaign '{campaign.title}' dijadwalkan untuk {count} penerima.",
            )
        return redirect("messaging:broadcast_detail", pk=campaign.pk)

    campaigns = BroadcastCampaign.objects.filter(user=request.user).select_related("device", "target_label")
    total_contacts = Contact.objects.filter(user=request.user).count()
    labels = ContactLabel.objects.filter(user=request.user)
    label_counts = {str(lbl.pk): lbl.contacts.count() for lbl in labels}
    queue_items = (
        BroadcastRecipient.objects.filter(campaign__user=request.user)
        .select_related("campaign", "contact")
        .order_by("-id")[:50]
    )
    pending_queue = BroadcastRecipient.objects.filter(
        campaign__user=request.user,
        status=BroadcastRecipient.Status.PENDING,
    ).count()
    active_campaigns = campaigns.filter(
        status__in=[BroadcastCampaign.Status.SCHEDULED, BroadcastCampaign.Status.RUNNING]
    ).count()

    return render(
        request,
        "messaging/broadcast_list.html",
        {
            "page_title": "Broadcast",
            "active_tab": active_tab,
            "form": form,
            "campaigns": campaigns,
            "queue_items": queue_items,
            "pending_queue": pending_queue,
            "active_campaigns": active_campaigns,
            "label_count": labels.count(),
            "total_contacts": total_contacts,
            "label_counts_json": json.dumps(label_counts),
        },
    )


@login_required
def broadcast_detail_view(request, pk: int):
    """Show per-recipient delivery report, run-now button, and 1-click retry for failed items."""
    campaign = get_object_or_404(BroadcastCampaign, pk=pk, user=request.user)
    recipients = campaign.recipients.select_related("contact")
    counts = {
        "total": recipients.count(),
        "pending": recipients.filter(status=BroadcastRecipient.Status.PENDING).count(),
        "sent": recipients.filter(status=BroadcastRecipient.Status.SENT).count(),
        "failed": recipients.filter(status=BroadcastRecipient.Status.FAILED).count(),
    }

    return render(
        request,
        "messaging/broadcast_detail.html",
        {
            "page_title": f"Laporan — {campaign.title}",
            "campaign": campaign,
            "recipients": recipients,
            "counts": counts,
        },
    )


@require_POST
@login_required
def broadcast_run_now_view(request, pk: int):
    """Execute pending recipients of a campaign immediately from the web UI."""
    campaign = get_object_or_404(BroadcastCampaign, pk=pk, user=request.user)
    result = run_campaign_batch(campaign)
    messages.success(
        request,
        f"Eksekusi selesai: {result['sent']} terkirim, {result['failed']} gagal.",
    )
    return redirect("messaging:broadcast_detail", pk=campaign.pk)


@require_POST
@login_required
def broadcast_retry_failed_view(request, pk: int):
    """1-click retry for all failed recipients in a campaign."""
    campaign = get_object_or_404(BroadcastCampaign, pk=pk, user=request.user)
    count = retry_failed_recipients(campaign)
    if count > 0:
        messages.success(
            request,
            f"{count} pesan gagal dijadwalkan ulang. Jalankan worker atau klik 'Jalankan Sekarang'.",
        )
    else:
        messages.info(request, "Tidak ada pesan gagal yang perlu dikirim ulang.")
    return redirect("messaging:broadcast_detail", pk=campaign.pk)


@login_required
def inbox_view(request):
    """Two-pane Inbox / Live Chat with instant search, label filter, and Quick Reply templates."""
    search_q = request.GET.get("q", "").strip()
    label_id = request.GET.get("label", "").strip()
    device_filter = request.GET.get("device", "").strip()
    active_phone = request.GET.get("phone", "").strip()

    if request.method == "POST":
        to_phone = request.POST.get("to_phone", "").strip()
        device_id = request.POST.get("device_id", "").strip()
        reply_text = request.POST.get("reply_text", "").strip()

        device = WhatsAppDevice.objects.filter(user=request.user, pk=device_id).first()
        if not device or not to_phone or not reply_text:
            messages.error(request, "Pilih perangkat, kontak, dan isi balasan terlebih dahulu.")
        else:
            result = send_message_via_engine(
                user=request.user,
                device=device,
                to=to_phone,
                msg_type="text",
                message=reply_text,
            )
            if result.get("ok"):
                messages.success(request, "Balasan terkirim.")
            else:
                messages.error(request, result.get("error", "Gagal mengirim balasan."))
        return redirect(f"/messaging/inbox/?phone={to_phone}")

    conversations = get_inbox_conversations(
        request.user,
        search=search_q,
        label_id=int(label_id) if label_id.isdigit() else None,
    )
    if device_filter.isdigit():
        conversations = [
            c for c in conversations if c.get("device") and c["device"].pk == int(device_filter)
        ]
    if not active_phone and conversations:
        active_phone = conversations[0]["phone_number"]

    if active_phone:
        mark_conversation_read(request.user, active_phone)
        for c in conversations:
            if c["phone_number"] == active_phone:
                c["unread_count"] = 0

    thread = get_conversation_messages(request.user, active_phone) if active_phone else []
    active_contact = (
        Contact.objects.filter(user=request.user, phone_number=active_phone).first()
        if active_phone
        else None
    )

    labels = ContactLabel.objects.filter(user=request.user)
    devices = WhatsAppDevice.objects.filter(user=request.user)
    quick_templates = MessageTemplate.objects.filter(user=request.user, msg_type="text")
    active_tab = request.GET.get("tab", "chat")

    all_msg_logs = MessageLog.objects.filter(user=request.user).select_related("device")
    all_webhook_logs = WebhookLog.objects.filter(user=request.user).select_related("device")

    return render(
        request,
        "messaging/inbox.html",
        {
            "page_title": "Log & Chat",
            "active_tab": active_tab,
            "conversations": conversations,
            "active_phone": active_phone,
            "active_contact": active_contact,
            "thread": thread,
            "search_q": search_q,
            "label_id": label_id,
            "device_filter": device_filter,
            "labels": labels,
            "devices": devices,
            "quick_templates": quick_templates,
            "outbound_count": all_msg_logs.filter(direction="outbound", status="success").count(),
            "inbound_count": all_msg_logs.filter(direction="inbound").count(),
            "webhook_count": all_webhook_logs.count(),
            "message_logs": all_msg_logs[:50],
            "webhook_logs": all_webhook_logs[:50],
        },
    )


@login_required
def inbox_poll_api_view(request):
    """JSON endpoint polled every 3 seconds to update Inbox conversations & active thread live."""
    search_q = request.GET.get("q", "").strip()
    label_id = request.GET.get("label", "").strip()
    active_phone = request.GET.get("phone", "").strip()

    if active_phone:
        mark_conversation_read(request.user, active_phone)

    conversations = get_inbox_conversations(
        request.user,
        search=search_q,
        label_id=int(label_id) if label_id.isdigit() else None,
    )

    conv_data = [
        {
            "phone_number": c["phone_number"],
            "display_name": c["display_name"],
            "last_message": c["last_message"],
            "last_time": timezone.localtime(c["last_time"]).strftime("%H:%M"),
            "unread_count": c["unread_count"],
        }
        for c in conversations
    ]

    thread_data = []
    if active_phone:
        for msg in get_conversation_messages(request.user, active_phone):
            thread_data.append(
                {
                    "id": msg.pk,
                    "direction": msg.direction,
                    "message": msg.message or "[Media]",
                    "time": timezone.localtime(msg.created_at).strftime("%H:%M"),
                }
            )

    return JsonResponse({"conversations": conv_data, "thread": thread_data})


@require_POST
@login_required
def inbox_delete_view(request):
    """Delete all chat history for a selected phone number."""
    phone_number = request.POST.get("phone_number", "").strip()
    deleted = delete_conversation(request.user, phone_number)
    if deleted > 0:
        messages.success(request, f"Riwayat chat dengan {phone_number} berhasil dihapus.")
    else:
        messages.info(request, "Tidak ada riwayat chat yang dihapus.")
    return redirect("messaging:inbox")


@login_required
def send_message_page_view(request):
    """Dedicated Kirim Pesan / Media page with template picker, file upload, and optional scheduling."""
    devices = WhatsAppDevice.objects.filter(user=request.user)
    contacts = Contact.objects.filter(user=request.user)
    templates_qs = MessageTemplate.objects.filter(user=request.user)
    pending_queue = BroadcastRecipient.objects.filter(
        campaign__user=request.user,
        status=BroadcastRecipient.Status.PENDING,
    ).count()

    if request.method == "POST":
        device_pk = request.POST.get("device_id", "").strip()
        target_mode = request.POST.get("target_mode", "manual")
        raw_target = (
            request.POST.get("contact_phone", "")
            if target_mode == "contact"
            else request.POST.get("to_number", "")
        ).strip()
        media_url = request.POST.get("media_url", "").strip()
        media_type = request.POST.get("media_type", "text").strip().lower()
        message_text = request.POST.get("message", "").strip()
        scheduled_raw = request.POST.get("scheduled_at", "").strip()

        device = devices.filter(pk=device_pk).first() if device_pk.isdigit() else None
        if not device:
            messages.error(request, "Pilih perangkat WhatsApp terlebih dahulu.")
            return redirect("messaging:send")

        target_to = raw_target if "@g.us" in raw_target else normalize_wa_number(raw_target)
        if not target_to:
            messages.error(request, "Nomor tujuan atau Group ID wajib diisi.")
            return redirect("messaging:send")

        # Handle optional file upload (max 20 MB)
        uploaded_file = request.FILES.get("media_file")
        if uploaded_file:
            if uploaded_file.size > 20 * 1024 * 1024:
                messages.error(request, "Ukuran file maksimal 20 MB.")
                return redirect("messaging:send")
            ext = os.path.splitext(uploaded_file.name)[1]
            saved_path = default_storage.save(
                f"uploads/{request.user.pk}/{uuid.uuid4().hex}{ext}",
                uploaded_file,
            )
            media_url = request.build_absolute_uri(default_storage.url(saved_path))

        msg_type = media_type if media_url and media_type in {"image", "file", "document"} else "text"
        if msg_type == "text" and not message_text:
            messages.error(request, "Isi pesan wajib diisi jika tidak mengirim media.")
            return redirect("messaging:send")

        # Optional scheduled send via BroadcastCampaign
        if scheduled_raw:
            parsed_dt = parse_datetime(scheduled_raw)
            if parsed_dt is not None:
                if timezone.is_naive(parsed_dt):
                    parsed_dt = timezone.make_aware(parsed_dt, timezone.get_current_timezone())
                contact_obj, _ = Contact.objects.get_or_create(
                    user=request.user,
                    phone_number=target_to,
                    defaults={"name": target_to},
                )
                campaign = BroadcastCampaign.objects.create(
                    user=request.user,
                    device=device,
                    title=f"Pesan Terjadwal -> {target_to}",
                    message_content=message_text,
                    media_url=media_url if msg_type == "image" else "",
                    scheduled_at=parsed_dt,
                    status=BroadcastCampaign.Status.SCHEDULED,
                )
                BroadcastRecipient.objects.create(
                    campaign=campaign,
                    contact=contact_obj,
                    rendered_message=message_text,
                    status=BroadcastRecipient.Status.PENDING,
                )
                messages.success(
                    request,
                    f"Pesan berhasil dijadwalkan untuk {timezone.localtime(parsed_dt).strftime('%d/%m/%Y %H:%M')}.",
                )
                return redirect("messaging:broadcast_detail", pk=campaign.pk)

        result = send_message_via_engine(
            user=request.user,
            device=device,
            to=target_to,
            msg_type=msg_type,
            message=message_text,
            media_url=media_url,
        )
        if result.get("ok"):
            messages.success(request, f"Pesan berhasil dikirim ke {target_to}.")
        else:
            messages.error(request, result.get("error", "Gagal mengirim pesan."))
        return redirect("messaging:send")

    templates_data = [
        {
            "id": tpl.pk,
            "title": tpl.title,
            "msg_type": tpl.msg_type,
            "content": tpl.content,
            "media_url": tpl.media_url,
        }
        for tpl in templates_qs
    ]

    return render(
        request,
        "messaging/send.html",
        {
            "page_title": "Kirim Pesan",
            "devices": devices,
            "connected_count": devices.filter(status="connected").count(),
            "contacts": contacts,
            "templates_list": templates_qs,
            "templates_json": json.dumps(templates_data),
            "pending_queue": pending_queue,
        },
    )


@login_required
def tool_converter_view(request):
    """Tool Konverter PDF: ubah gambar ke PDF, gabungkan PDF, riwayat hasil, & pengaturan Bot WA."""
    from django.core.files.base import ContentFile
    from apps.hub.models import ConvertedPDF, ToolBotSetting

    active_tab = request.GET.get("tab", "browser")
    devices = WhatsAppDevice.objects.filter(user=request.user)
    bot_setting, _ = ToolBotSetting.objects.get_or_create(user=request.user)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "images_to_pdf":
            files = request.FILES.getlist("images")
            if not files:
                messages.error(request, "Pilih minimal 1 file gambar terlebih dahulu.")
                return redirect("messaging:tool_converter")
            paper_size = request.POST.get("paper_size", "A4")
            orientation = request.POST.get("orientation", "auto")
            margin_pt = int(request.POST.get("margin_pt", "20") or 20)
            enhance_contrast = bool(request.POST.get("enhance_contrast"))
            try:
                pdf_bytes = convert_images_to_pdf(
                    files,
                    paper_size=paper_size,
                    orientation=orientation,
                    margin_pt=margin_pt,
                    enhance_contrast=enhance_contrast,
                )
                rec = ConvertedPDF(
                    user=request.user,
                    title=f"Gambar ke PDF ({len(files)} file)",
                    conversion_type="images",
                    file_size=len(pdf_bytes),
                )
                rec.file.save(f"digihub_img_{uuid.uuid4().hex[:8]}.pdf", ContentFile(pdf_bytes), save=True)
                resp = HttpResponse(pdf_bytes, content_type="application/pdf")
                resp["Content-Disposition"] = 'attachment; filename="digihub_gambar_ke_pdf.pdf"'
                return resp
            except Exception as exc:
                messages.error(request, f"Gagal mengonversi gambar ke PDF: {exc}")
                return redirect("messaging:tool_converter")

        elif action == "merge_pdfs":
            files = request.FILES.getlist("pdfs")
            if len(files) < 2:
                messages.error(request, "Pilih minimal 2 file PDF untuk digabungkan.")
                return redirect("messaging:tool_converter")
            out_name = (request.POST.get("output_name", "").strip() or "Dokumen_Gabungan").replace(".pdf", "")
            try:
                pdf_bytes = merge_pdf_files(files)
                rec = ConvertedPDF(
                    user=request.user,
                    title=f"{out_name}.pdf",
                    conversion_type="merge",
                    file_size=len(pdf_bytes),
                )
                rec.file.save(f"{out_name}_{uuid.uuid4().hex[:6]}.pdf", ContentFile(pdf_bytes), save=True)
                resp = HttpResponse(pdf_bytes, content_type="application/pdf")
                resp["Content-Disposition"] = f'attachment; filename="{out_name}.pdf"'
                return resp
            except Exception as exc:
                messages.error(request, f"Gagal menggabungkan PDF: {exc}")
                return redirect("messaging:tool_converter")

    converted_pdfs = ConvertedPDF.objects.filter(user=request.user)[:50]
    return render(
        request,
        "messaging/tool_converter.html",
        {
            "page_title": "Konverter PDF",
            "active_tab": active_tab,
            "converted_pdfs": converted_pdfs,
            "bot_setting": bot_setting,
            "devices": devices,
        },
    )


@login_required
def tool_flyer_view(request):
    """Tool Flyer AI: Brand Kit, konten, dan render PNG rasio 4:5 / 1:1 / 9:16."""
    active_tab = request.GET.get("tab", "brand")
    return render(
        request,
        "messaging/tool_flyer.html",
        {
            "page_title": "Flyer AI",
            "active_tab": active_tab,
        },
    )


@login_required
def tool_invoice_view(request):
    """Tool Invoice: buat, riwayat, template Word, rekening pembayaran, & pengaturan Bot WA."""
    from apps.hub.models import InvoiceRecord, InvoiceTemplate, PaymentAccount, ToolBotSetting

    active_tab = request.GET.get("tab", "create")
    devices = WhatsAppDevice.objects.filter(user=request.user)
    bot_setting, _ = ToolBotSetting.objects.get_or_create(user=request.user)

    if request.method == "POST":
        device_pk = request.POST.get("device_id", "")
        customer_name = request.POST.get("customer_name", "").strip()
        to_raw = request.POST.get("to_number", "").strip()
        invoice_no = request.POST.get("invoice_no", "").strip() or f"INV-{timezone.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
        item_desc = request.POST.get("item_desc", "").strip()
        amount_raw = request.POST.get("amount", "").strip()
        amount_num = int("".join(ch for ch in amount_raw if ch.isdigit()) or 0)

        device = devices.filter(pk=device_pk).first()
        to_num = normalize_wa_number(to_raw)
        if not customer_name or not amount_raw:
            messages.error(request, "Lengkapi nama pelanggan dan nominal.")
            return redirect("messaging:tool_invoice")

        InvoiceRecord.objects.create(
            user=request.user,
            invoice_no=invoice_no,
            customer_name=customer_name,
            customer_phone=to_num,
            item_desc=item_desc,
            amount=amount_num,
            status=InvoiceRecord.Status.UNPAID,
        )

        if device and to_num:
            invoice_msg = (
                f"*INVOICE {invoice_no}*\n"
                f"Kepada: {customer_name}\n"
                f"Rincian: {item_desc or 'Layanan / Produk'}\n"
                f"Total Tagihan: *Rp {amount_raw}*\n\n"
                f"Terima kasih telah bertransaksi bersama kami."
            )
            result = send_message_via_engine(
                user=request.user,
                device=device,
                to=to_num,
                msg_type="text",
                message=invoice_msg,
            )
            if result.get("ok"):
                messages.success(request, f"Invoice {invoice_no} disimpan & berhasil dikirim ke {to_num}.")
            else:
                messages.warning(request, f"Invoice {invoice_no} disimpan ke riwayat, namun pengiriman WA gagal: {result.get('error', '')}")
        else:
            messages.success(request, f"Invoice {invoice_no} berhasil disimpan ke riwayat.")
        return redirect("/messaging/tools/invoice/?tab=history")

    invoices = InvoiceRecord.objects.filter(user=request.user)[:50]
    invoice_templates = InvoiceTemplate.objects.filter(user=request.user)
    payment_accounts = PaymentAccount.objects.filter(user=request.user)

    return render(
        request,
        "messaging/tool_invoice.html",
        {
            "page_title": "Invoice WhatsApp",
            "active_tab": active_tab,
            "devices": devices,
            "invoices": invoices,
            "invoice_templates": invoice_templates,
            "payment_accounts": payment_accounts,
            "bot_setting": bot_setting,
        },
    )
