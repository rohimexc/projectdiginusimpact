from django.contrib import admin
from . import models

for model_cls in (
    models.OptOutNumber,
    models.SchoolBroadcastBatch,
    models.SchoolBroadcastItem,
    models.FollowUpRule,
    models.CatalogProduct,
    models.AutoForm,
    models.AutoFormSubmission,
    models.KnowledgeDocument,
    models.UnansweredQuestion,
    models.Workflow,
    models.WorkflowLog,
    models.ConvertedPDF,
    models.ToolBotSetting,
    models.FlyerBrandKit,
    models.FlyerItem,
    models.PaymentAccount,
    models.InvoiceTemplate,
    models.InvoiceRecord,
    models.SupportTicket,
    models.TicketSetting,
    models.BookingService,
    models.BookingRecord,
    models.CertificateBatch,
    models.CertificateItem,
    models.Event,
    models.EventParticipant,
    models.SystemAlert,
    models.ActivityLog,
):
    admin.site.register(model_cls)
