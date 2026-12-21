"""Views terpadu Unduh Template, Import (.xlsx) dengan pratinjau atomik, dan Export (.xlsx) seluruh tabel Manajemen."""
from django.http import HttpResponseForbidden, JsonResponse
from django.views.decorators.http import require_POST

from akun.security import staff_admin_required

from .excel_service import (
    EXCEL_REGISTRY,
    build_export_response,
    build_template_response,
    process_excel_import,
)


def _authorize_entity(request, entity_key):
    cfg = EXCEL_REGISTRY.get(entity_key)
    if not cfg:
        return None, JsonResponse({"ok": False, "message": "Entitas Excel tidak dikenal."}, status=404)
    if cfg.get("superuser_only") and not request.user.is_superuser:
        return None, JsonResponse(
            {"ok": False, "message": "Akses ditolak! Hanya Super Admin yang diizinkan mengelola Excel entitas ini."},
            status=403,
        )
    return cfg, None


@staff_admin_required
def excel_template_view(request, entity_key):
    cfg, err_resp = _authorize_entity(request, entity_key)
    if err_resp:
        return HttpResponseForbidden(err_resp.content)
    return build_template_response(entity_key)


@staff_admin_required
def excel_export_view(request, entity_key):
    cfg, err_resp = _authorize_entity(request, entity_key)
    if err_resp:
        return HttpResponseForbidden(err_resp.content)
    return build_export_response(request, entity_key)


@staff_admin_required
@require_POST
def excel_import_view(request, entity_key):
    cfg, err_resp = _authorize_entity(request, entity_key)
    if err_resp:
        return err_resp

    if cfg.get("readonly"):
        return JsonResponse(
            {"ok": False, "message": "Tabel log bersifat baca-saja dan tidak mendukung import data."},
            status=400,
        )

    uploaded = request.FILES.get("file")
    if not uploaded:
        return JsonResponse(
            {"ok": False, "errors": [{"row": 0, "message": "Silakan pilih berkas .xlsx terlebih dahulu."}]},
            status=400,
        )

    if not uploaded.name.lower().endswith(".xlsx"):
        return JsonResponse(
            {"ok": False, "errors": [{"row": 0, "message": "Format file harus .xlsx."}]},
            status=400,
        )

    if uploaded.size > 10 * 1024 * 1024:
        return JsonResponse(
            {"ok": False, "errors": [{"row": 0, "message": "Ukuran file Excel maksimal 10 MB."}]},
            status=400,
        )

    commit = request.POST.get("confirm") == "1"
    result = process_excel_import(request, entity_key, uploaded, commit=commit)
    return JsonResponse(result, status=200)
