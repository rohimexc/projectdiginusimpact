from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import ContactForm, ContactLabelForm, MessageTemplateForm
from .models import Contact, ContactLabel, MessageTemplate
from .services import (
    export_contacts_to_csv,
    generate_sample_csv,
    import_contacts_from_csv,
    mark_user_has_added_contact,
)


@login_required
def contacts_index_view(request):
    """Main Contacts, Labels & Message Templates page with 3 tabs."""
    active_tab = request.GET.get("tab", "contacts")
    search_q = request.GET.get("q", "").strip()
    label_filter = request.GET.get("label", "").strip()

    contact_form = ContactForm(user=request.user)
    label_form = ContactLabelForm()
    template_form = MessageTemplateForm()

    if request.method == "POST":
        action = request.POST.get("action", "")

        if action == "create_contact":
            contact_form = ContactForm(request.POST, user=request.user)
            if contact_form.is_valid():
                try:
                    contact = contact_form.save(commit=False)
                    contact.user = request.user
                    contact.save()
                    contact_form.save_m2m()
                    mark_user_has_added_contact(request.user)
                    messages.success(request, f"Kontak '{contact.name}' berhasil disimpan.")
                    return redirect("/contacts/?tab=contacts")
                except IntegrityError:
                    messages.error(request, "Nomor WhatsApp tersebut sudah terdaftar di daftar kontak Anda.")
            active_tab = "contacts"

        elif action == "import_csv":
            csv_file = request.FILES.get("csv_file")
            label_id = request.POST.get("import_label")
            target_label = None
            if label_id:
                target_label = ContactLabel.objects.filter(pk=label_id, user=request.user).first()
            if not csv_file:
                messages.error(request, "Pilih file CSV terlebih dahulu.")
            else:
                result = import_contacts_from_csv(request.user, csv_file, label=target_label)
                messages.success(
                    request,
                    f"Import selesai: {result['imported']} kontak diimpor, {result['skipped']} dilewati (duplikat/tidak valid).",
                )
            return redirect("/contacts/?tab=contacts")

        elif action == "create_label":
            label_form = ContactLabelForm(request.POST)
            if label_form.is_valid():
                try:
                    lbl = label_form.save(commit=False)
                    lbl.user = request.user
                    lbl.save()
                    messages.success(request, f"Label '{lbl.name}' berhasil dibuat.")
                    return redirect("/contacts/?tab=labels")
                except IntegrityError:
                    messages.error(request, "Nama label tersebut sudah ada.")
            active_tab = "labels"

        elif action == "create_template":
            template_form = MessageTemplateForm(request.POST)
            if template_form.is_valid():
                tpl = template_form.save(commit=False)
                tpl.user = request.user
                tpl.save()
                messages.success(request, f"Template '{tpl.title}' berhasil disimpan.")
                return redirect("/contacts/?tab=templates")
            active_tab = "templates"

    contacts = Contact.objects.filter(user=request.user).prefetch_related("labels")
    if search_q:
        contacts = contacts.filter(name__icontains=search_q) | contacts.filter(phone_number__icontains=search_q)
        contacts = contacts.filter(user=request.user).distinct()
    if label_filter:
        contacts = contacts.filter(labels__id=label_filter)

    labels = ContactLabel.objects.filter(user=request.user)
    templates_qs = MessageTemplate.objects.filter(user=request.user)
    total_contacts = Contact.objects.filter(user=request.user).count()

    return render(
        request,
        "contacts/index.html",
        {
            "page_title": "Kontak & Template",
            "active_tab": active_tab,
            "search_q": search_q,
            "label_filter": label_filter,
            "contacts": contacts,
            "total_contacts": total_contacts,
            "labels": labels,
            "templates_list": templates_qs,
            "contact_form": contact_form,
            "label_form": label_form,
            "template_form": template_form,
        },
    )


@login_required
def contacts_export_csv_view(request):
    """Download all user contacts as CSV."""
    csv_data = export_contacts_to_csv(request.user)
    response = HttpResponse(csv_data, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="digihub_kontak.csv"'
    return response


@login_required
def contacts_sample_csv_view(request):
    """Download sample CSV template for contact import."""
    csv_data = generate_sample_csv()
    response = HttpResponse(csv_data, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="template_kontak_digihub.csv"'
    return response


@login_required
def contact_edit_view(request, pk: int):
    """Edit an existing contact owned by the current user."""
    contact = get_object_or_404(Contact, pk=pk, user=request.user)
    form = ContactForm(request.POST or None, instance=contact, user=request.user)

    if request.method == "POST" and form.is_valid():
        try:
            form.save()
            messages.success(request, f"Kontak '{contact.name}' berhasil diperbarui.")
            return redirect("/contacts/?tab=contacts")
        except IntegrityError:
            messages.error(request, "Nomor WhatsApp tersebut sudah digunakan oleh kontak lain.")

    return render(
        request,
        "contacts/contact_edit.html",
        {
            "page_title": f"Edit Kontak — {contact.name}",
            "contact": contact,
            "form": form,
        },
    )


@require_POST
@login_required
def contact_delete_view(request, pk: int):
    contact = get_object_or_404(Contact, pk=pk, user=request.user)
    contact.delete()
    messages.success(request, "Kontak berhasil dihapus.")
    return redirect("/contacts/?tab=contacts")


@require_POST
@login_required
def label_delete_view(request, pk: int):
    lbl = get_object_or_404(ContactLabel, pk=pk, user=request.user)
    lbl.delete()
    messages.success(request, "Label berhasil dihapus.")
    return redirect("/contacts/?tab=labels")


@require_POST
@login_required
def template_delete_view(request, pk: int):
    tpl = get_object_or_404(MessageTemplate, pk=pk, user=request.user)
    tpl.delete()
    messages.success(request, "Template pesan berhasil dihapus.")
    return redirect("/contacts/?tab=templates")
