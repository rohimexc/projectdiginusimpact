import hashlib
import secrets
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from apps.devices.models import WhatsAppDevice


def generate_short_code(prefix: str = "", length: int = 8) -> str:
    token = secrets.token_hex(length // 2 + 1).upper()[:length]
    return f"{prefix}{token}"


# ============================================================
# 4. BROADCAST EXTENSIONS (Opt-Out & Sekolah/Ortu)
# ============================================================

class OptOutNumber(models.Model):
    """Blocked phone numbers that opted out of broadcast (BERHENTI / MULAI)."""

    class Source(models.TextChoices):
        MANUAL = "manual", "Manual Admin"
        KEYWORD = "keyword", "Kata Kunci BERHENTI"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="optout_numbers",
    )
    phone_number = models.CharField(max_length=32)
    reason = models.CharField(max_length=180, blank=True)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.MANUAL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "phone_number")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.phone_number


class SchoolBroadcastBatch(models.Model):
    """Batch broadcast to parents separated per child."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="school_batches",
    )
    device = models.ForeignKey(
        WhatsAppDevice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    title = models.CharField(max_length=150)
    message_template = models.TextField(
        default="Halo Bapak/Ibu, berikut informasi ananda {{nama_siswa}} ({{kelas}}): {{info}}. Balas kode *{{kode}}* untuk konfirmasi."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class SchoolBroadcastItem(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Menunggu"
        SENT = "sent", "Terkirim"
        CONFIRMED = "confirmed", "Sudah Konfirmasi"

    batch = models.ForeignKey(SchoolBroadcastBatch, on_delete=models.CASCADE, related_name="items")
    student_name = models.CharField(max_length=120)
    class_name = models.CharField(max_length=64, blank=True)
    parent_phone = models.CharField(max_length=32)
    info_text = models.TextField(blank=True)
    confirm_code = models.CharField(max_length=16, default=generate_short_code)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    sent_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]


# ============================================================
# 5. OTOMATISASI EXTENSIONS (Follow-Up, Katalog, Auto-Form, KB AI, Workflow)
# ============================================================

class FollowUpRule(models.Model):
    """Scheduled follow-up message rules with cancel-on-reply option."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="followup_rules",
    )
    device = models.ForeignKey(WhatsAppDevice, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=140)
    trigger_keyword = models.CharField(max_length=100, blank=True)
    delay_hours = models.PositiveIntegerField(default=24)
    message = models.TextField()
    cancel_on_reply = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class CatalogProduct(models.Model):
    """Product/service catalog items synced with Invoice & WhatsApp bot."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="catalog_products",
    )
    sku = models.CharField(max_length=48, blank=True)
    name = models.CharField(max_length=150)
    category = models.CharField(max_length=80, blank=True, default="Umum")
    price = models.PositiveIntegerField(default=0)
    stock = models.PositiveIntegerField(default=0)
    description = models.TextField(blank=True)
    image_url = models.URLField(max_length=500, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name


class AutoForm(models.Model):
    """Interactive Q&A form over WhatsApp."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="auto_forms",
    )
    title = models.CharField(max_length=150)
    trigger_keyword = models.CharField(max_length=64)
    description = models.TextField(blank=True)
    questions_text = models.TextField(
        help_text="Satu pertanyaan per baris",
        default="Siapa nama lengkap Anda?\nApa kendala atau kebutuhan Anda?",
    )
    auto_create_ticket = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class AutoFormSubmission(models.Model):
    form = models.ForeignKey(AutoForm, on_delete=models.CASCADE, related_name="submissions")
    sender_phone = models.CharField(max_length=32)
    answers_json = models.JSONField(default=dict)
    ticket_code = models.CharField(max_length=32, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-submitted_at"]


class KnowledgeDocument(models.Model):
    """RAG Knowledge Base document/snippet for AI answers."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="kb_documents",
    )
    title = models.CharField(max_length=160)
    folder = models.CharField(max_length=80, default="Umum")
    content = models.TextField()
    source_filename = models.CharField(max_length=180, blank=True)
    content_hash = models.CharField(max_length=64, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.content_hash = hashlib.sha256((self.content or "").strip().lower().encode("utf-8")).hexdigest()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.title


class UnansweredQuestion(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="unanswered_questions",
    )
    sender_phone = models.CharField(max_length=32, blank=True)
    question = models.TextField()
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Workflow(models.Model):
    """Visual/node-based automation workflow with dry-run & execution logs."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="workflows",
    )
    name = models.CharField(max_length=150)
    trigger_keyword = models.CharField(max_length=80)
    steps_json = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    run_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name


class WorkflowLog(models.Model):
    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE, related_name="logs")
    input_text = models.TextField(blank=True)
    result_summary = models.TextField()
    status = models.CharField(max_length=24, default="success")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


# ============================================================
# 6.1 KONVERTER & 6.2 FLYER AI & 6.3 INVOICE
# ============================================================

class ConvertedPDF(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="converted_pdfs",
    )
    title = models.CharField(max_length=180)
    conversion_type = models.CharField(max_length=32, default="images")
    file = models.FileField(upload_to="converted_pdfs/")
    file_size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ToolBotSetting(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tool_bot_setting",
    )
    converter_bot_enabled = models.BooleanField(default=False)
    converter_device = models.ForeignKey(
        WhatsAppDevice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    invoice_bot_enabled = models.BooleanField(default=False)
    invoice_device = models.ForeignKey(
        WhatsAppDevice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    updated_at = models.DateTimeField(auto_now=True)


class FlyerBrandKit(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="flyer_brand_kit",
    )
    header = models.CharField(max_length=120, default="DigiHub WA")
    footer = models.CharField(max_length=120, default="diginus.web.id")
    ratio = models.CharField(max_length=16, default="4:5")
    color1 = models.CharField(max_length=16, default="#142b50")
    color2 = models.CharField(max_length=16, default="#0a829e")
    bg_mode = models.CharField(max_length=16, default="gradient")
    cta_color = models.CharField(max_length=16, default="#ffba49")
    updated_at = models.DateTimeField(auto_now=True)


class FlyerItem(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="flyer_items",
    )
    title = models.CharField(max_length=180)
    subtitle = models.TextField(blank=True)
    point1 = models.CharField(max_length=180, blank=True)
    point2 = models.CharField(max_length=180, blank=True)
    cta = models.CharField(max_length=100, default="Hubungi Kami Sekarang")
    ratio = models.CharField(max_length=16, default="4:5")
    caption = models.TextField(blank=True)
    scheduled_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=24, default="draft")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class PaymentAccount(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="payment_accounts",
    )
    bank_name = models.CharField(max_length=80)
    account_number = models.CharField(max_length=64)
    account_holder = models.CharField(max_length=120)
    account_type = models.CharField(
        max_length=16,
        choices=[("bank", "Bank Transfer"), ("ewallet", "E-Wallet")],
        default="bank",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class InvoiceTemplate(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="invoice_templates",
    )
    name = models.CharField(max_length=120)
    file = models.FileField(upload_to="invoice_templates/")
    notes = models.CharField(max_length=255, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]


class InvoiceRecord(models.Model):
    class Status(models.TextChoices):
        UNPAID = "unpaid", "Belum Lunas"
        DP = "dp", "Panjar / DP"
        PAID = "paid", "Lunas"
        OVERDUE = "overdue", "Jatuh Tempo"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="invoice_records",
    )
    invoice_no = models.CharField(max_length=64)
    customer_name = models.CharField(max_length=140)
    customer_phone = models.CharField(max_length=32)
    item_desc = models.TextField(blank=True)
    amount = models.PositiveIntegerField(default=0)
    discount = models.PositiveIntegerField(default=0)
    tax = models.PositiveIntegerField(default=0)
    paid_amount = models.PositiveIntegerField(default=0)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.UNPAID)
    proof_note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def total_due(self) -> int:
        return max(0, self.amount - self.discount + self.tax)

    @property
    def remaining_due(self) -> int:
        return max(0, self.total_due - self.paid_amount)


# ============================================================
# 6.4 TIKET, 6.6 BOOKING, 6.7 SERTIFIKAT, 6.8 ACARA
# ============================================================

class SupportTicket(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        PROGRESS = "progress", "Proses"
        CLOSED = "closed", "Selesai"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_tickets",
    )
    ticket_code = models.CharField(max_length=40, unique=True)
    reporter_name = models.CharField(max_length=120)
    reporter_phone = models.CharField(max_length=32)
    subject = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    department = models.CharField(max_length=80, default="Layanan Umum")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    disposition_note = models.TextField(blank=True)
    satisfaction_score = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class TicketSetting(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ticket_setting",
    )
    prefix = models.CharField(max_length=16, default="TKT")
    digits = models.PositiveSmallIntegerField(default=4)
    reset_cycle = models.CharField(max_length=16, default="monthly")


class BookingService(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="booking_services",
    )
    name = models.CharField(max_length=140)
    staff_name = models.CharField(max_length=120, blank=True)
    duration_min = models.PositiveIntegerField(default=30)
    quota_per_slot = models.PositiveIntegerField(default=3)
    open_days = models.CharField(max_length=64, default="Sen,Sel,Rab,Kam,Jum")
    start_hour = models.TimeField(default="08:00")
    end_hour = models.TimeField(default="16:00")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name


class BookingRecord(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Menunggu"
        CALLED = "called", "Dipanggil"
        DONE = "done", "Selesai"
        NOSHOW = "noshow", "Tidak Hadir"
        CANCELLED = "cancelled", "Dibatalkan"

    service = models.ForeignKey(BookingService, on_delete=models.CASCADE, related_name="bookings")
    booking_code = models.CharField(max_length=32, unique=True)
    queue_number = models.PositiveIntegerField(default=1)
    customer_name = models.CharField(max_length=120)
    customer_phone = models.CharField(max_length=32)
    booking_date = models.DateField(default=timezone.localdate)
    slot_time = models.CharField(max_length=16, default="09:00")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["booking_date", "queue_number"]


class CertificateBatch(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="certificate_batches",
    )
    title = models.CharField(max_length=160)
    event_name = models.CharField(max_length=160, blank=True)
    prefix = models.CharField(max_length=32, default="CERT")
    issued_date = models.DateField(default=timezone.localdate)
    orientation = models.CharField(
        max_length=16,
        choices=[("landscape", "Landscape"), ("portrait", "Portrait")],
        default="landscape",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class CertificateItem(models.Model):
    class Status(models.TextChoices):
        VALID = "valid", "Sah"
        REVOKED = "revoked", "Dicabut"

    batch = models.ForeignKey(CertificateBatch, on_delete=models.CASCADE, related_name="items")
    cert_number = models.CharField(max_length=64)
    recipient_name = models.CharField(max_length=140)
    recipient_phone = models.CharField(max_length=32, blank=True)
    verify_code = models.CharField(max_length=32, unique=True, default=generate_short_code)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.VALID)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Event(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hub_events",
    )
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    mode = models.CharField(
        max_length=16,
        choices=[("offline", "Offline"), ("online", "Online")],
        default="offline",
    )
    location_or_link = models.CharField(max_length=255, blank=True)
    event_date = models.DateTimeField(default=timezone.now)
    quota = models.PositiveIntegerField(default=100)
    dynamic_qr_token = models.CharField(max_length=32, default=generate_short_code)
    qr_updated_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-event_date"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:140] or "acara"
            self.slug = f"{base}-{uuid.uuid4().hex[:6]}"
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.title


class EventParticipant(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="participants")
    name = models.CharField(max_length=140)
    phone = models.CharField(max_length=32)
    rsvp_status = models.CharField(
        max_length=16,
        choices=[("registered", "Terdaftar"), ("confirmed", "Hadir"), ("cancelled", "Batal")],
        default="registered",
    )
    ticket_code = models.CharField(max_length=24, default=generate_short_code)
    checked_in = models.BooleanField(default=False)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


# ============================================================
# 8. SISTEM & ALERT (Admin / Super Admin)
# ============================================================

class SystemAlert(models.Model):
    title = models.CharField(max_length=160)
    severity = models.CharField(
        max_length=16,
        choices=[("info", "Info"), ("warning", "Warning"), ("critical", "Critical")],
        default="warning",
    )
    module = models.CharField(max_length=64, default="System")
    message = models.TextField(blank=True)
    is_resolved = models.BooleanField(default=False)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["is_resolved", "-created_at"]


class ActivityLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hub_activity_logs",
    )
    module = models.CharField(max_length=64, default="System")
    action = models.CharField(max_length=180)
    severity = models.CharField(
        max_length=16,
        choices=[("info", "Info"), ("warning", "Warning"), ("error", "Error")],
        default="info",
    )
    detail = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
