import json
import os
from collections import defaultdict
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, FileResponse, Http404
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from .models import Page, Menu, is_cms_admin
from .forms import PortalPageForm, PortalMenuForm


def page_detail(request, slug):
    """
    Menampilkan halaman CMS dinamis berdasarkan slug URL.
    Mendukung mode Preview (hanya untuk admin/staf jika status halaman Draft).
    """
    is_preview = (request.GET.get('preview') == '1' and is_cms_admin(request.user))

    if is_preview:
        page = get_object_or_404(Page, slug=slug)
    else:
        # Pengunjung umum hanya dapat mengakses halaman Published
        page = get_object_or_404(Page, slug=slug, status='published')

    # Tangani jenis konten
    if page.content_type == 'external_link':
        if page.external_url:
            return redirect(page.external_url)
        raise Http404("Tautan eksternal tidak ditemukan.")

    elif page.content_type == 'internal_link':
        if page.internal_url:
            return redirect(page.internal_url)
        raise Http404("Tautan internal tidak ditemukan.")

    elif page.content_type == 'file_download':
        if page.file_download:
            return FileResponse(
                page.file_download.open('rb'),
                as_attachment=True,
                filename=os.path.basename(page.file_download.name)
            )
        raise Http404("Berkas unduhan tidak ditemukan.")

    elif page.content_type == 'dropdown_only':
        if is_preview:
            return render(request, 'cms/page_detail.html', {'page': page, 'is_preview': is_preview})
        return redirect('home')

    elif page.content_type == 'pdf':
        return render(request, 'cms/page_pdf.html', {'page': page, 'is_preview': is_preview})

    else:
        # Default: HTML Content
        return render(request, 'cms/page_detail.html', {'page': page, 'is_preview': is_preview})


@login_required(login_url='user_login')
@require_POST
def reorder_menus(request):
    """
    Endpoint AJAX untuk Drag and Drop Menu Ordering dari Django Admin.
    """
    if not is_cms_admin(request.user):
        return JsonResponse({'status': 'error', 'message': 'Akses ditolak.'}, status=403)

    try:
        data = json.loads(request.body)
        items = data.get('items', [])
        for item in items:
            menu_id = item.get('id')
            order = item.get('order')
            if menu_id is not None and order is not None:
                Menu.objects.filter(id=int(menu_id)).update(order=max(0, int(order)))
        return JsonResponse({'status': 'success', 'message': 'Urutan menu berhasil diperbarui!'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)


# =========================================================================
# ADMIN PORTAL CMS VIEWS (/dashboard/cms/...) - SERAGAM DENGAN DASHBOARD ADMIN
# =========================================================================

def _require_cms_admin_or_redirect(request):
    if not is_cms_admin(request.user):
        logout(request)
        return redirect('user_login')
    return None


def _build_menu_hierarchy_rows():
    """Menyusun daftar menu datar berhierarki (1, 2, 2.1, 2.2, dst.) untuk tabel Admin Portal."""
    all_menus = list(Menu.objects.select_related('page', 'parent').order_by('order', 'id'))
    children_map = defaultdict(list)
    for m in all_menus:
        children_map[m.parent_id].append(m)

    rows = []

    def walk(nodes, depth, prefix, visited):
        for idx, node in enumerate(nodes, start=1):
            if node.id in visited:
                continue
            numbering = f"{prefix}.{idx}" if prefix else str(idx)
            node_children = children_map.get(node.id, [])
            rows.append({
                'menu': node,
                'depth': depth,
                'numbering': numbering,
                'child_count': len(node_children),
                'indent_px': depth * 20,
            })
            walk(node_children, depth + 1, numbering, visited | {node.id})

    walk(children_map.get(None, []), 0, '', set())
    return rows, len(all_menus)


@login_required(login_url='user_login')
def cms_admin_menu_list(request):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    menu_rows, total_menus = _build_menu_hierarchy_rows()
    active_count = sum(1 for r in menu_rows if r['menu'].is_active)
    return render(request, 'cms/admin/menu_list.html', {
        'menu_rows': menu_rows,
        'total_menus': total_menus,
        'active_menus_count': active_count,
    })


@login_required(login_url='user_login')
def cms_admin_menu_create(request):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    initial = {}
    parent_id = request.GET.get('parent')
    if parent_id and parent_id.isdigit():
        parent_obj = Menu.objects.filter(pk=int(parent_id)).first()
        if parent_obj:
            initial['parent'] = parent_obj
            initial['order'] = Menu.objects.filter(parent=parent_obj).count() + 1
    else:
        initial['order'] = Menu.objects.filter(parent__isnull=True).count() + 1

    if request.method == 'POST':
        form = PortalMenuForm(request.POST)
        if form.is_valid():
            menu = form.save()
            messages.success(request, f'Menu "{menu.title}" berhasil ditambahkan!')
            return redirect('cms_admin_menu_list')
        messages.error(request, 'Mohon periksa kembali isian formulir menu.')
    else:
        form = PortalMenuForm(initial=initial)

    return render(request, 'cms/admin/menu_form.html', {
        'form': form,
        'title': 'Tambah Menu Navigasi Baru',
        'is_edit': False,
    })


@login_required(login_url='user_login')
def cms_admin_menu_update(request, pk):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    menu = get_object_or_404(Menu, pk=pk)
    if request.method == 'POST':
        form = PortalMenuForm(request.POST, instance=menu)
        if form.is_valid():
            menu = form.save()
            messages.success(request, f'Menu "{menu.title}" berhasil diperbarui!')
            return redirect('cms_admin_menu_list')
        messages.error(request, 'Mohon periksa kembali isian formulir menu.')
    else:
        form = PortalMenuForm(instance=menu)

    return render(request, 'cms/admin/menu_form.html', {
        'form': form,
        'menu': menu,
        'title': f'Edit Menu: {menu.title}',
        'is_edit': True,
    })


@login_required(login_url='user_login')
@require_POST
def cms_admin_menu_delete(request, pk):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    menu = get_object_or_404(Menu, pk=pk)
    title = menu.title
    menu.delete()
    messages.success(request, f'Menu "{title}" berhasil dihapus.')
    return redirect('cms_admin_menu_list')


@login_required(login_url='user_login')
@require_POST
def cms_admin_menu_toggle(request, pk):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    menu = get_object_or_404(Menu, pk=pk)
    menu.is_active = not menu.is_active
    menu.save(update_fields=['is_active'])
    status_label = 'diaktifkan' if menu.is_active else 'dinonaktifkan'
    messages.success(request, f'Menu "{menu.title}" berhasil {status_label}.')
    return redirect('cms_admin_menu_list')


@login_required(login_url='user_login')
def cms_admin_page_list(request):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    query = request.GET.get('q', '').strip()
    selected_type = request.GET.get('content_type', '').strip()
    selected_status = request.GET.get('status', '').strip()

    pages = Page.objects.all().order_by('-updated_at', 'title')
    if query:
        pages = pages.filter(Q(title__icontains=query) | Q(slug__icontains=query) | Q(meta_description__icontains=query))
    if selected_type:
        pages = pages.filter(content_type=selected_type)
    if selected_status:
        pages = pages.filter(status=selected_status)

    return render(request, 'cms/admin/page_list.html', {
        'pages': pages,
        'query': query,
        'selected_type': selected_type,
        'selected_status': selected_status,
        'content_type_choices': Page.CONTENT_TYPE_CHOICES,
        'status_choices': Page.STATUS_CHOICES,
    })


@login_required(login_url='user_login')
def cms_admin_page_create(request):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    if request.method == 'POST':
        form = PortalPageForm(request.POST, request.FILES)
        if form.is_valid():
            page = form.save()
            messages.success(request, f'Halaman "{page.title}" berhasil dibuat!')
            if request.POST.get('action') == 'save_and_edit':
                return redirect('cms_admin_page_update', pk=page.pk)
            return redirect('cms_admin_page_list')
        messages.error(request, 'Gagal menyimpan halaman. Periksa pesan validasi pada formulir.')
    else:
        form = PortalPageForm()

    return render(request, 'cms/admin/page_form.html', {
        'form': form,
        'title': 'Buat Halaman Dinamis Baru',
        'is_edit': False,
    })


@login_required(login_url='user_login')
def cms_admin_page_update(request, pk):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    page = get_object_or_404(Page, pk=pk)
    if request.method == 'POST':
        form = PortalPageForm(request.POST, request.FILES, instance=page)
        if form.is_valid():
            page = form.save()
            messages.success(request, f'Halaman "{page.title}" berhasil diperbarui!')
            if request.POST.get('action') == 'save_and_edit':
                return redirect('cms_admin_page_update', pk=page.pk)
            return redirect('cms_admin_page_list')
        messages.error(request, 'Gagal memperbarui halaman. Periksa pesan validasi pada formulir.')
    else:
        form = PortalPageForm(instance=page)

    return render(request, 'cms/admin/page_form.html', {
        'form': form,
        'page': page,
        'title': f'Edit Halaman: {page.title}',
        'is_edit': True,
    })


@login_required(login_url='user_login')
@require_POST
def cms_admin_page_delete(request, pk):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    page = get_object_or_404(Page, pk=pk)
    title = page.title
    page.delete()
    messages.success(request, f'Halaman "{title}" berhasil dihapus.')
    return redirect('cms_admin_page_list')


@login_required(login_url='user_login')
@require_POST
def cms_admin_page_toggle(request, pk):
    denied = _require_cms_admin_or_redirect(request)
    if denied:
        return denied

    page = get_object_or_404(Page, pk=pk)
    new_status = 'draft' if page.status == 'published' else 'published'
    page.status = new_status
    try:
        page.full_clean()
        page.save(update_fields=['status'])
        messages.success(request, f'Status halaman "{page.title}" diubah menjadi {page.get_status_display()}.')
    except ValidationError as exc:
        err_msg = '; '.join([str(v[0]) for v in exc.message_dict.values()]) if hasattr(exc, 'message_dict') else str(exc)
        messages.error(request, f'Tidak dapat mengubah status: {err_msg}')
    return redirect('cms_admin_page_list')
