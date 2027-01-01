from django.urls import path
from . import views

app_name = "hub"

urlpatterns = [
    # 4. Broadcast Extensions
    path("broadcast/calendar/", views.broadcast_calendar_view, name="broadcast_calendar"),
    path("broadcast/school/", views.broadcast_school_view, name="broadcast_school"),
    path("broadcast/optout/", views.broadcast_optout_view, name="broadcast_optout"),
    path("broadcast/optout/<int:pk>/delete/", views.optout_delete_view, name="optout_delete"),

    # 5. Otomatisasi Extensions
    path("automation/followup/", views.followup_view, name="followup"),
    path("automation/followup/<int:pk>/toggle/", views.followup_toggle_view, name="followup_toggle"),
    path("automation/followup/<int:pk>/delete/", views.followup_delete_view, name="followup_delete"),
    path("automation/catalog/", views.catalog_view, name="catalog"),
    path("automation/catalog/<int:pk>/delete/", views.catalog_delete_view, name="catalog_delete"),
    path("automation/forms/", views.autoform_view, name="autoform"),
    path("automation/forms/<int:pk>/delete/", views.autoform_delete_view, name="autoform_delete"),
    path("automation/forms/<int:pk>/export/", views.autoform_export_csv_view, name="autoform_export"),
    path("automation/kb/", views.knowledge_base_view, name="kb"),
    path("automation/kb/<int:pk>/delete/", views.kb_delete_view, name="kb_delete"),
    path("automation/workflows/", views.workflow_view, name="workflows"),
    path("automation/workflows/<int:pk>/toggle/", views.workflow_toggle_view, name="workflow_toggle"),
    path("automation/workflows/<int:pk>/delete/", views.workflow_delete_view, name="workflow_delete"),
    path("automation/workflows/<int:pk>/dryrun/", views.workflow_dryrun_view, name="workflow_dryrun"),

    # 6.1, 6.2, 6.3 Tool Extensions (AJAX & CRUD)
    path("tools/converter/pdfs/<int:pk>/delete/", views.converted_pdf_delete_view, name="pdf_delete"),
    path("tools/bot-settings/save/", views.tool_bot_setting_save_view, name="tool_bot_save"),
    path("tools/flyer/save-kit/", views.flyer_brand_kit_save_view, name="flyer_save_kit"),
    path("tools/flyer/save-item/", views.flyer_item_save_view, name="flyer_save_item"),
    path("tools/invoice/<int:pk>/status/", views.invoice_status_update_view, name="invoice_status"),
    path("tools/invoice/<int:pk>/delete/", views.invoice_delete_view, name="invoice_delete"),
    path("tools/payment-account/add/", views.payment_account_add_view, name="payment_add"),
    path("tools/payment-account/<int:pk>/delete/", views.payment_account_delete_view, name="payment_delete"),
    path("tools/invoice-template/add/", views.invoice_template_add_view, name="invoice_tpl_add"),
    path("tools/invoice-template/<int:pk>/delete/", views.invoice_template_delete_view, name="invoice_tpl_delete"),

    # 6.4 Tiket
    path("tickets/", views.ticket_list_view, name="tickets"),
    path("tickets/<int:pk>/update/", views.ticket_update_view, name="ticket_update"),
    path("tickets/settings/", views.ticket_settings_view, name="ticket_settings"),

    # 6.5 Simulator Bot (dedicated page)
    path("simulator/", views.simulator_view, name="simulator"),

    # 6.6 Booking & Antrean
    path("booking/", views.booking_view, name="booking"),
    path("booking/service/<int:pk>/delete/", views.booking_service_delete_view, name="booking_service_delete"),
    path("booking/record/<int:pk>/status/", views.booking_status_update_view, name="booking_status"),

    # 6.7 Sertifikat Massal
    path("certificates/", views.certificate_view, name="certificates"),
    path("certificates/item/<int:pk>/revoke/", views.certificate_revoke_view, name="cert_revoke"),

    # 6.8 Acara
    path("events/", views.event_view, name="events"),
    path("events/<int:pk>/detail/", views.event_detail_view, name="event_detail"),
    path("events/<int:pk>/rotate-qr/", views.event_rotate_qr_view, name="event_rotate_qr"),
    path("events/<int:pk>/forward-certs/", views.event_forward_certs_view, name="event_forward_certs"),
    path("events/<int:pk>/export/", views.event_export_csv_view, name="event_export"),

    # 8. Sistem & Alert (Admin Only)
    path("system/", views.system_admin_view, name="system"),
    path("system/alert/<int:pk>/resolve/", views.system_alert_resolve_view, name="alert_resolve"),
    path("system/backup/", views.system_backup_create_view, name="system_backup"),
    path("system/upload/<path:rel_path>/delete/", views.system_upload_delete_view, name="system_upload_delete"),
    path("system/logs/export/", views.activity_logs_export_csv_view, name="logs_export"),

    # 11. Halaman Publik (No Login Required)
    path("public/privacy/", views.public_privacy_view, name="public_privacy"),
    path("public/ticket-status/", views.public_ticket_status_view, name="public_ticket_status"),
    path("public/booking/<int:user_id>/", views.public_booking_view, name="public_booking"),
    path("public/event/<slug:slug>/", views.public_event_register_view, name="public_event_register"),
    path("public/event/<slug:slug>/qr/", views.public_event_qr_view, name="public_event_qr"),
    path("public/event/<slug:slug>/checkin/", views.public_event_checkin_view, name="public_event_checkin"),
    path("public/verify-cert/<str:code>/", views.public_verify_cert_view, name="public_verify_cert"),
]
