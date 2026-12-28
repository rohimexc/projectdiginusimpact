"""
Business logic for Contacts, Labels, Message Templates, and CSV Import/Export.
"""
import csv
import io
from typing import Any
from .models import Contact, ContactLabel, normalize_wa_number


def render_message_variables(
    text: str,
    contact: Contact | None = None,
    name: str = "Budi",
    phone: str = "6281234567890",
    greeting: str = "Kak",
) -> str:
    """Replace {{nama}}, {{nomor}}, and {{sapaan}} placeholders."""
    if contact is not None:
        name = contact.name or name
        phone = contact.phone_number or phone
        greeting = contact.greeting or greeting

    rendered = str(text or "")
    rendered = rendered.replace("{{nama}}", name)
    rendered = rendered.replace("{{nomor}}", phone)
    rendered = rendered.replace("{{sapaan}}", greeting)
    return rendered


def mark_user_has_added_contact(user) -> None:
    """Update onboarding flag once user has at least one contact."""
    if not user.has_added_contact:
        user.has_added_contact = True
        user.save(update_fields=["has_added_contact"])


def import_contacts_from_csv(user, uploaded_file, label: ContactLabel | None = None) -> dict[str, Any]:
    """
    Parse uploaded CSV file, normalize 08... -> 628..., skip duplicates/invalid rows,
    and return summary counts.
    """
    raw_bytes = uploaded_file.read()
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1", errors="ignore")

    reader = csv.DictReader(io.StringIO(decoded))
    existing_numbers = set(
        Contact.objects.filter(user=user).values_list("phone_number", flat=True)
    )

    imported = 0
    skipped = 0

    for row in reader:
        normalized_row = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        name = normalized_row.get("nama") or normalized_row.get("name") or ""
        raw_phone = normalized_row.get("nomor") or normalized_row.get("phone") or normalized_row.get("phone_number") or ""
        greeting = normalized_row.get("sapaan") or normalized_row.get("greeting") or "Kak"
        notes = normalized_row.get("catatan") or normalized_row.get("notes") or ""

        phone = normalize_wa_number(raw_phone)
        if not name or len(phone) < 8:
            skipped += 1
            continue

        if phone in existing_numbers:
            skipped += 1
            continue

        contact = Contact.objects.create(
            user=user,
            name=name[:120],
            phone_number=phone,
            greeting=greeting[:32] or "Kak",
            notes=notes,
        )
        if label is not None:
            contact.labels.add(label)
        existing_numbers.add(phone)
        imported += 1

    if imported > 0:
        mark_user_has_added_contact(user)

    return {"imported": imported, "skipped": skipped}


def export_contacts_to_csv(user) -> str:
    """Export all user's contacts to CSV string."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["nama", "nomor", "sapaan", "label", "catatan"])

    contacts = Contact.objects.filter(user=user).prefetch_related("labels")
    for c in contacts:
        label_names = ", ".join(lbl.name for lbl in c.labels.all())
        writer.writerow([c.name, c.phone_number, c.greeting, label_names, c.notes])

    return output.getvalue()


def generate_sample_csv() -> str:
    """Return downloadable CSV template for contact import."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["nama", "nomor", "sapaan", "catatan"])
    writer.writerow(["Budi Santoso", "0812-3456-7890", "Pak", "Pelanggan prioritas"])
    writer.writerow(["Siti Aminah", "6289876543210", "Bu", "Lead Instagram"])
    return output.getvalue()
