from django import forms
from .models import Page, Menu, RESERVED_SLUGS


class PageAdminForm(forms.ModelForm):
    class Meta:
        model = Page
        fields = '__all__'
        widgets = {
            'meta_description': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Deskripsi singkat atau subjudul halaman...'}),
            'external_url': forms.URLInput(attrs={'placeholder': 'https://siga-8.untad.ac.id'}),
            'internal_url': forms.TextInput(attrs={'placeholder': '/berita/ atau /event/'}),
            'slug': forms.TextInput(attrs={'placeholder': 'contoh: profil-prodi'}),
        }

    def clean_slug(self):
        slug = self.cleaned_data.get('slug', '').strip().lower()
        if slug in RESERVED_SLUGS:
            raise forms.ValidationError(f"Slug '{slug}' adalah rute sistem reserved dan tidak dapat digunakan.")
        return slug


class MenuAdminForm(forms.ModelForm):
    class Meta:
        model = Menu
        fields = '__all__'
        widgets = {
            'icon_class': forms.TextInput(attrs={'placeholder': 'fas fa-book, fas fa-university'}),
            'url_override': forms.TextInput(attrs={'placeholder': 'https://... atau /custom-url/ atau #'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'page' in self.fields:
            self.fields['page'].queryset = Page.objects.all().order_by('title')
        if self.instance and self.instance.pk:
            # Cegah memilih diri sendiri atau seluruh keturunannya sebagai parent di dropdown form
            descendants = self._get_descendants(self.instance)
            exclude_ids = [self.instance.pk] + [d.pk for d in descendants]
            self.fields['parent'].queryset = Menu.objects.exclude(pk__in=exclude_ids).order_by('order', 'id')
        else:
            self.fields['parent'].queryset = Menu.objects.all().order_by('order', 'id')

    def _get_descendants(self, menu, visited=None):
        if visited is None:
            visited = {menu.pk}
        descendants = []
        for child in menu.children.all():
            if child.pk in visited:
                continue
            visited.add(child.pk)
            descendants.append(child)
            descendants.extend(self._get_descendants(child, visited))
        return descendants


PORTAL_INPUT_CLASS = (
    'w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-xs sm:text-sm '
    'text-slate-800 placeholder:text-slate-400 focus:border-[#0b7285] focus:ring-2 '
    'focus:ring-[#0b7285]/20 outline-none transition'
)
PORTAL_FILE_CLASS = (
    'w-full rounded-xl border border-dashed border-slate-300 bg-slate-50 px-3.5 py-2.5 text-xs '
    'text-slate-700 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 '
    'file:text-xs file:font-semibold file:bg-[#0b7285] file:text-white hover:file:bg-[#084c5a] cursor-pointer'
)


def _apply_portal_widget_classes(form):
    """Memberi styling Tailwind yang seragam ke seluruh field form CMS di Admin Portal."""
    for name, field in form.fields.items():
        widget = field.widget
        if isinstance(widget, forms.CheckboxInput):
            widget.attrs.setdefault(
                'class',
                'w-4 h-4 rounded text-[#0b7285] border-slate-300 focus:ring-[#0b7285] cursor-pointer'
            )
        elif isinstance(widget, forms.ClearableFileInput):
            widget.attrs.setdefault('class', PORTAL_FILE_CLASS)
        elif name != 'html_content':
            existing = widget.attrs.get('class', '')
            widget.attrs['class'] = f"{existing} {PORTAL_INPUT_CLASS}".strip()


class PortalPageForm(PageAdminForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_portal_widget_classes(self)


class PortalMenuForm(MenuAdminForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_portal_widget_classes(self)
