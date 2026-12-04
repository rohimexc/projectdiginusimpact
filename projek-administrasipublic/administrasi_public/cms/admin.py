from django.contrib import admin
from django.utils.html import format_html, mark_safe
from django.urls import reverse
from .models import Page, Menu
from .forms import PageAdminForm, MenuAdminForm


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    form = PageAdminForm
    list_display = ('title', 'slug', 'content_type_badge', 'status_badge', 'preview_action', 'updated_at')
    list_filter = ('status', 'content_type', 'created_at')
    search_fields = ('title', 'slug', 'meta_description', 'html_content')
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('preview_panel', 'created_at', 'updated_at')
    actions = ['make_published', 'make_draft']
    save_on_top = True

    base_fieldsets = (
        ("Informasi Umum & Identitas Halaman", {
            'fields': ('title', 'slug', 'status', 'content_type', 'meta_description', 'banner_image'),
            'classes': ('cms-section-general',),
        }),
        ("Konten HTML (CKEditor 5)", {
            'fields': ('html_content',),
            'classes': ('cms-section-html',),
        }),
        ("Dokumen PDF (PDF Preview)", {
            'fields': ('pdf_file',),
            'classes': ('cms-section-pdf',),
        }),
        ("Berkas Unduhan (File Download)", {
            'fields': ('file_download',),
            'classes': ('cms-section-download',),
        }),
        ("Tautan Redirect (External / Internal Link)", {
            'fields': ('external_url', 'internal_url'),
            'classes': ('cms-section-redirect',),
        }),
    )

    def get_fieldsets(self, request, obj=None):
        if obj and obj.pk:
            return (
                ("Pratinjau & Status Halaman", {
                    'fields': ('preview_panel', 'created_at', 'updated_at'),
                    'classes': ('cms-section-preview',),
                }),
            ) + self.base_fieldsets
        return self.base_fieldsets

    class Media:
        js = ('cms/js/admin_page_form.js',)
        css = {
            'all': ('cms/css/admin_cms.css',)
        }

    @admin.display(description="Pratinjau & URL Halaman")
    def preview_panel(self, obj):
        if not obj or not obj.pk:
            return "Simpan halaman terlebih dahulu untuk melihat tombol pratinjau."
        public_url = reverse('cms_page_detail', kwargs={'slug': obj.slug})
        preview_url = f"{public_url}?preview=1"
        status_note = (
            '<span class="cms-badge cms-badge-published">Published (Publik Dapat Mengakses)</span>'
            if obj.status == 'published'
            else '<span class="cms-badge cms-badge-draft">Draft (Hanya Admin/Staf via Preview)</span>'
        )
        return format_html(
            '<div class="cms-preview-box">'
            '  <div>{status_note} &nbsp; Rute URL: <code>{public_url}</code></div>'
            '  <div style="margin-top:8px;">'
            '    <a href="{preview_url}" target="_blank" class="cms-preview-btn">👁️ Buka Pratinjau Sebelum Publish</a>'
            '  </div>'
            '</div>',
            status_note=mark_safe(status_note),
            public_url=public_url,
            preview_url=preview_url,
        )

    @admin.display(description="Jenis Konten")
    def content_type_badge(self, obj):
        return format_html('<span class="cms-badge cms-badge-type">{}</span>', obj.get_content_type_display())

    @admin.display(description="Status Publikasi")
    def status_badge(self, obj):
        if obj.status == 'published':
            return mark_safe('<span class="cms-badge cms-badge-published">● Published</span>')
        return mark_safe('<span class="cms-badge cms-badge-draft">○ Draft</span>')

    @admin.display(description="Pratinjau")
    def preview_action(self, obj):
        preview_url = reverse('cms_page_detail', kwargs={'slug': obj.slug}) + '?preview=1'
        return format_html('<a href="{}" target="_blank" class="cms-preview-btn">👁️ Preview</a>', preview_url)

    @admin.action(description="Ubah status menjadi Published (Terbitkan)")
    def make_published(self, request, queryset):
        count = queryset.update(status='published')
        self.message_user(request, f"{count} halaman berhasil diterbitkan (Published).")

    @admin.action(description="Ubah status menjadi Draft (Simpan Konsep)")
    def make_draft(self, request, queryset):
        count = queryset.update(status='draft')
        self.message_user(request, f"{count} halaman diubah menjadi Draft.")


@admin.register(Menu)
class MenuAdmin(admin.ModelAdmin):
    form = MenuAdminForm
    list_display = ('order', 'drag_handle', 'title_hierarchy', 'parent', 'page_target_display', 'target', 'is_active')
    list_display_links = ('title_hierarchy',)
    list_editable = ('order', 'is_active', 'target')
    list_filter = ('is_active', 'target', 'parent')
    search_fields = ('title', 'url_override', 'page__title', 'page__slug')
    list_per_page = 100
    actions = ['activate_menus', 'deactivate_menus']

    fieldsets = (
        ("Pengaturan Menu", {
            'fields': ('title', 'parent', 'order', 'is_active', 'icon_class')
        }),
        ("Target Konten & Tautan", {
            'fields': ('page', 'url_override', 'target'),
            'description': 'Pilih halaman CMS terkait ATAU masukkan Custom URL jika ingin mengarahkan menu ke tautan khusus.'
        }),
    )

    class Media:
        js = ('cms/js/admin_menu_sortable.js',)
        css = {
            'all': ('cms/css/admin_cms.css',)
        }

    @admin.display(description="")
    def drag_handle(self, obj):
        return mark_safe('<span class="cms-drag-handle" title="Drag & drop baris ini untuk mengubah urutan">☰</span>')

    @admin.display(description="Nama Menu Navigasi")
    def title_hierarchy(self, obj):
        depth = 0
        curr = obj.parent
        visited = {obj.pk}
        while curr and curr.pk not in visited and depth < 6:
            visited.add(curr.pk)
            depth += 1
            curr = curr.parent
        icon_html = format_html('<i class="{}" style="margin-right:6px; color:#0d9488;"></i>', obj.icon_class) if obj.icon_class else ''
        if depth > 0:
            padding = depth * 18
            branch = '└' + ('──' * depth) + ' '
            return format_html(
                '<span style="padding-left:{}px; color:#475569;">{}{}{}</span>',
                padding,
                branch,
                icon_html,
                format_html('<strong>{}</strong>', obj.title),
            )
        return format_html('<span>{}<strong>{}</strong></span>', icon_html, obj.title)

    @admin.display(description="Tujuan Halaman / Link")
    def page_target_display(self, obj):
        if obj.url_override:
            return format_html('<code style="font-size:11px;">{}</code> (Custom)', obj.url_override)
        if obj.page:
            type_badge = format_html('<span class="cms-badge cms-badge-type">{}</span>', obj.page.get_content_type_display())
            draft_badge = (
                mark_safe(' <span class="cms-badge cms-badge-draft">Draft</span>')
                if obj.page.status == 'draft'
                else ''
            )
            return format_html('<span>{}</span> {}{}', obj.page.title, type_badge, draft_badge)
        return mark_safe('<em style="color:#94a3b8;"># (Dropdown Parent)</em>')

    @admin.action(description="Aktifkan menu terpilih")
    def activate_menus(self, request, queryset):
        count = queryset.update(is_active=True)
        self.message_user(request, f"{count} menu berhasil diaktifkan.")

    @admin.action(description="Nonaktifkan menu terpilih")
    def deactivate_menus(self, request, queryset):
        count = queryset.update(is_active=False)
        self.message_user(request, f"{count} menu dinonaktifkan.")
