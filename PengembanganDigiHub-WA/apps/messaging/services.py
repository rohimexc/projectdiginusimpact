"""
Business logic for Auto-Reply, Anti-Ban Broadcast Queue, Inbox Live Chat, and PDF Tools.
"""
import io
import random
import time
from typing import Any
from django.utils import timezone
from PIL import Image, ImageEnhance, ImageOps
from pypdf import PdfWriter

from apps.api.models import MessageLog
from apps.api.services import send_message_via_engine
from apps.contacts.models import Contact
from apps.contacts.services import render_message_variables
from apps.devices.models import WhatsAppDevice
from .models import AutoReplyRule, BroadcastCampaign, BroadcastRecipient


def find_matching_auto_reply(
    user,
    device: WhatsAppDevice,
    incoming_text: str,
) -> AutoReplyRule | None:
    """Find first active AutoReplyRule matching incoming text (exact first, then contains)."""
    cleaned = str(incoming_text or "").strip().lower()
    if not cleaned:
        return None

    rules = AutoReplyRule.objects.filter(user=user, device=device, is_active=True)

    for rule in rules.filter(match_type=AutoReplyRule.MatchType.EXACT):
        if cleaned == rule.keyword.strip().lower():
            return rule

    for rule in rules.filter(match_type=AutoReplyRule.MatchType.CONTAINS):
        if rule.keyword.strip().lower() in cleaned:
            return rule

    return None


def simulate_auto_reply(user, device: WhatsAppDevice, test_text: str) -> dict[str, Any]:
    """Simulate auto-reply matching in the browser without sending a real WhatsApp message."""
    rule = find_matching_auto_reply(user, device, test_text)
    if not rule:
        return {
            "matched": False,
            "keyword": None,
            "match_type": None,
            "reply_text": "",
        }
    return {
        "matched": True,
        "keyword": rule.keyword,
        "match_type": rule.get_match_type_display(),
        "reply_text": rule.reply_text,
    }


def handle_auto_reply_for_inbound(
    user,
    device: WhatsAppDevice,
    sender: str,
    incoming_text: str,
) -> bool:
    """Execute auto-reply when an inbound WhatsApp message matches an active rule."""
    rule = find_matching_auto_reply(user, device, incoming_text)
    if not rule:
        return False

    result = send_message_via_engine(
        user=user,
        device=device,
        to=sender,
        msg_type="text",
        message=rule.reply_text,
    )
    return bool(result.get("ok"))


def populate_campaign_recipients(campaign: BroadcastCampaign) -> int:
    """Snapshot matching contacts and render personalized messages into BroadcastRecipient."""
    contacts = Contact.objects.filter(user=campaign.user)
    if campaign.target_label is not None:
        contacts = contacts.filter(labels=campaign.target_label)
    contacts = contacts.distinct()

    recipients = []
    for contact in contacts:
        rendered = render_message_variables(campaign.message_content, contact=contact)
        recipients.append(
            BroadcastRecipient(
                campaign=campaign,
                contact=contact,
                rendered_message=rendered,
                status=BroadcastRecipient.Status.PENDING,
            )
        )
    BroadcastRecipient.objects.bulk_create(recipients)
    return len(recipients)


def run_campaign_batch(campaign: BroadcastCampaign) -> dict[str, int]:
    """
    Process pending recipients of a campaign sequentially with anti-ban random delay.
    """
    campaign.status = BroadcastCampaign.Status.RUNNING
    campaign.save(update_fields=["status"])

    pending = list(
        campaign.recipients.select_related("contact").filter(
            status=BroadcastRecipient.Status.PENDING
        )
    )
    sent_count = 0
    failed_count = 0

    msg_type = "image" if campaign.media_url else "text"
    min_delay = max(1, campaign.delay_min_sec)
    max_delay = max(min_delay, campaign.delay_max_sec)

    for idx, recipient in enumerate(pending):
        result = send_message_via_engine(
            user=campaign.user,
            device=campaign.device,
            to=recipient.contact.phone_number,
            msg_type=msg_type,
            message=recipient.rendered_message,
            media_url=campaign.media_url,
        )
        if result.get("ok"):
            recipient.status = BroadcastRecipient.Status.SENT
            recipient.sent_at = timezone.now()
            recipient.error_detail = ""
            sent_count += 1
        else:
            recipient.status = BroadcastRecipient.Status.FAILED
            recipient.error_detail = result.get("error", "Gagal mengirim pesan.")
            failed_count += 1
        recipient.save(update_fields=["status", "sent_at", "error_detail"])

        # Sleep random anti-ban delay between messages (skip after the last item)
        if idx < len(pending) - 1:
            time.sleep(random.uniform(min_delay, max_delay))

    has_pending = campaign.recipients.filter(status=BroadcastRecipient.Status.PENDING).exists()
    campaign.status = (
        BroadcastCampaign.Status.PAUSED if has_pending else BroadcastCampaign.Status.COMPLETED
    )
    campaign.save(update_fields=["status"])
    return {"sent": sent_count, "failed": failed_count}


def process_due_campaigns() -> int:
    """Find scheduled campaigns whose scheduled_at <= now() and execute them."""
    due_campaigns = BroadcastCampaign.objects.filter(
        status=BroadcastCampaign.Status.SCHEDULED,
        scheduled_at__lte=timezone.now(),
    ).select_related("user", "device")

    processed = 0
    for campaign in due_campaigns:
        run_campaign_batch(campaign)
        processed += 1
    return processed


def retry_failed_recipients(campaign: BroadcastCampaign) -> int:
    """Reset failed recipients back to pending and re-schedule campaign."""
    updated = campaign.recipients.filter(status=BroadcastRecipient.Status.FAILED).update(
        status=BroadcastRecipient.Status.PENDING,
        error_detail="",
    )
    if updated > 0:
        campaign.status = BroadcastCampaign.Status.SCHEDULED
        campaign.scheduled_at = timezone.now()
        campaign.save(update_fields=["status", "scheduled_at"])
    return updated


def get_inbox_conversations(
    user,
    search: str = "",
    label_id: int | None = None,
) -> list[dict[str, Any]]:
    """
    Build conversation list grouped by phone number from MessageLog,
    enriched with Contact name/labels and filtered by search/label.
    """
    logs = MessageLog.objects.filter(user=user).order_by("-created_at")
    contacts_by_phone = {
        c.phone_number: c
        for c in Contact.objects.filter(user=user).prefetch_related("labels")
    }

    allowed_phones = None
    if label_id:
        allowed_phones = set(
            Contact.objects.filter(user=user, labels__id=label_id).values_list(
                "phone_number", flat=True
            )
        )

    unread_counts = {}
    for row in (
        MessageLog.objects.filter(
            user=user,
            direction=MessageLog.Direction.INBOUND,
            is_read=False,
        )
        .values("to_or_from")
    ):
        num = row["to_or_from"]
        unread_counts[num] = unread_counts.get(num, 0) + 1

    seen = set()
    conversations = []
    search_lower = search.strip().lower()

    for log in logs:
        phone = log.to_or_from
        if not phone or phone in seen:
            continue
        if allowed_phones is not None and phone not in allowed_phones:
            continue

        contact = contacts_by_phone.get(phone)
        display_name = contact.name if contact else phone

        if search_lower and (
            search_lower not in display_name.lower() and search_lower not in phone.lower()
        ):
            continue

        seen.add(phone)
        conversations.append(
            {
                "phone_number": phone,
                "display_name": display_name,
                "contact": contact,
                "last_message": log.message or f"[{log.msg_type}]",
                "last_direction": log.direction,
                "last_time": log.created_at,
                "device": log.device,
                "unread_count": unread_counts.get(phone, 0),
            }
        )

    return conversations


def mark_conversation_read(user, phone_number: str) -> None:
    """Mark all unread inbound messages for a phone number as read."""
    if not phone_number:
        return
    MessageLog.objects.filter(
        user=user,
        to_or_from=phone_number,
        direction=MessageLog.Direction.INBOUND,
        is_read=False,
    ).update(is_read=True)


def delete_conversation(user, phone_number: str) -> int:
    """Delete all MessageLog entries for a specific phone number owned by user."""
    if not phone_number:
        return 0
    deleted, _ = MessageLog.objects.filter(user=user, to_or_from=phone_number).delete()
    return deleted


def convert_images_to_pdf(
    files: list,
    paper_size: str = "A4",
    orientation: str = "auto",
    margin_pt: int = 20,
    enhance_contrast: bool = False,
) -> bytes:
    """Convert uploaded images into a single PDF file in memory."""
    paper_dims = {
        "A4": (595, 842),
        "Letter": (612, 792),
        "F4": (612, 936),
    }
    base_w, base_h = paper_dims.get(paper_size, (595, 842))
    pages: list[Image.Image] = []

    for f in files[:30]:
        img = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
        if enhance_contrast:
            img = ImageEnhance.Contrast(img).enhance(1.25)

        if orientation == "landscape" or (orientation == "auto" and img.width > img.height):
            page_w, page_h = max(base_w, base_h), min(base_w, base_h)
        else:
            page_w, page_h = min(base_w, base_h), max(base_w, base_h)

        usable_w = max(page_w - 2 * margin_pt, 50)
        usable_h = max(page_h - 2 * margin_pt, 50)
        img.thumbnail((usable_w, usable_h), Image.Resampling.LANCZOS)

        canvas = Image.new("RGB", (page_w, page_h), (255, 255, 255))
        offset_x = (page_w - img.width) // 2
        offset_y = (page_h - img.height) // 2
        canvas.paste(img, (offset_x, offset_y))
        pages.append(canvas)

    output = io.BytesIO()
    if pages:
        pages[0].save(output, format="PDF", save_all=True, append_images=pages[1:])
    return output.getvalue()


def merge_pdf_files(files: list) -> bytes:
    """Merge multiple uploaded PDF files into a single PDF."""
    writer = PdfWriter()
    for f in files:
        writer.append(f)
    output = io.BytesIO()
    writer.write(output)
    writer.close()
    return output.getvalue()


def get_conversation_messages(user, phone_number: str):
    """Return chronological MessageLog entries for a specific phone number."""
    return (
        MessageLog.objects.filter(user=user, to_or_from=phone_number)
        .select_related("device")
        .order_by("created_at")
    )
