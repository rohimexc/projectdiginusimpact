import os
from django import forms
from .models import (
    Sambutan, Galeri, Berita, Dosen, TenagaPendidik, TentangPage,
    VisiMisiTujuan, MisiItem, TujuanItem,
    AkademikPage, DokumenAkademik, Hero, EventTerdekat,
    PANGKAT_GOLONGAN_PNS_CHOICES, GOLONGAN_PPPK_CHOICES,
    STATUS_KEPEGAWAIAN_CHOICES, JABATAN_DOSEN_CHOICES, JENIS_KELAMIN_CHOICES,
)
from django.core.exceptions import ValidationError
from django.utils.text import slugify
import re
from django_ckeditor_5.widgets import CKEditor5Widget
from django.contrib.auth.models import User, Group
from akun.models import UserProfile
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm


class TentangPageForm(forms.ModelForm):
    konten = forms.CharField(widget=CKEditor5Widget(config_name='extends'), required=False, label="Isi Konten")

    class Meta:
        model = TentangPage
        fields = ['judul', 'slug', 'file_dokumen', 'konten']
        widgets = {
            'judul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Masukkan nama sub-menu (misal: Profil Program Studi)'
            }),
            'slug': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none bg-slate-50',
                'placeholder': 'misal: profil, sejarah, visi, dll'
            }),
            'file_dokumen': forms.FileInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none bg-white'
            }),
        }


class AkademikPageForm(forms.ModelForm):
    konten = forms.CharField(widget=CKEditor5Widget(config_name='extends'), required=False, label="Isi Konten")

    class Meta:
        model = AkademikPage
        fields = ['judul', 'slug', 'subjudul', 'urutan', 'link_eksternal', 'file_utama', 'konten', 'is_active']
        widgets = {
            'judul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Contoh: SIGA-8, Kurikulum, Jadwal Perkuliahan, dll.'
            }),
            'slug': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none bg-slate-50',
                'placeholder': 'misal: siga-8, kurikulum, dll.'
            }),
            'subjudul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Keterangan singkat / subjudul'
            }),
            'urutan': forms.NumberInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'min': 1
            }),
            'link_eksternal': forms.URLInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'https://siga.untad.ac.id (opsional)'
            }),
            'file_utama': forms.FileInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none bg-white'
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'w-4 h-4 text-teal-600 rounded border-slate-300 focus:ring-teal-500'
            }),
        }


class DokumenAkademikForm(forms.ModelForm):
    class Meta:
        model = DokumenAkademik
        fields = ['judul', 'file', 'keterangan']
        widgets = {
            'judul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Nama dokumen / lampiran berkas'
            }),
            'file': forms.FileInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none bg-white'
            }),
            'keterangan': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Keterangan berkas (opsional)'
            }),
        }


class VisiMisiTujuanForm(forms.ModelForm):
    class Meta:
        model = VisiMisiTujuan
        fields = ['visi', 'pengantar_misi', 'pengantar_tujuan']
        widgets = {
            'visi': forms.Textarea(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs sm:text-sm focus:ring-2 focus:ring-teal-500 focus:outline-none leading-relaxed',
                'rows': 4,
                'placeholder': 'Masukkan rumusan teks visi program studi...'
            }),
            'pengantar_misi': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Contoh: Program Studi Administrasi Publik memiliki misi sebagai berikut:'
            }),
            'pengantar_tujuan': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Contoh: Program Studi Administrasi Publik memiliki tujuan Pendidikan berupa:'
            }),
        }


class MisiItemForm(forms.ModelForm):
    class Meta:
        model = MisiItem
        fields = ['urutan', 'deskripsi']
        widgets = {
            'urutan': forms.NumberInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'min': 1
            }),
            'deskripsi': forms.Textarea(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs sm:text-sm focus:ring-2 focus:ring-teal-500 focus:outline-none leading-relaxed',
                'rows': 3,
                'placeholder': 'Tuliskan poin misi program studi...'
            }),
        }


class TujuanItemForm(forms.ModelForm):
    class Meta:
        model = TujuanItem
        fields = ['urutan', 'judul', 'subjudul', 'deskripsi']
        widgets = {
            'urutan': forms.NumberInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'min': 1
            }),
            'judul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Contoh: Employabilitas, Reputasi Akademik, dll.'
            }),
            'subjudul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none italic',
                'placeholder': 'Contoh: Employability (opsional)'
            }),
            'deskripsi': forms.Textarea(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs sm:text-sm focus:ring-2 focus:ring-teal-500 focus:outline-none leading-relaxed',
                'rows': 3,
                'placeholder': 'Tuliskan deskripsi lengkap dari tujuan program studi...'
            }),
        }




class SambutanForm(forms.ModelForm):
    class Meta:
        model = Sambutan
        fields = ['judul', 'nama_koor', 'isi_sambutan']
        widgets = {
            'judul': forms.TextInput(attrs={'class': 'w-full p-2 border rounded-lg'}),
            'nama_koor': forms.TextInput(attrs={'class': 'w-full p-2 border rounded-lg'}),
            'isi_sambutan': forms.Textarea(attrs={'class': 'w-full p-2 border rounded-lg', 'rows': 5}),
        }


# (GaleriForm didefinisikan lengkap di bagian bawah)


# Form Berita (Lengkap dengan CKEditor 5 dan Peringatan Slug Bahasa Indonesia)
class BeritaForm(forms.ModelForm):
    slug = forms.SlugField(
        required=False,
        label="Slug URL (Opsional)",
        widget=forms.TextInput(attrs={
            'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none bg-slate-50',
            'placeholder': 'Kosongkan agar dibuat otomatis dari judul berita'
        })
    )
    konten = forms.CharField(widget=CKEditor5Widget(config_name='extends'))

    class Meta:
        model = Berita
        fields = ['judul', 'slug', 'gambar', 'konten']
        widgets = {
            'judul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Masukkan judul berita...'
            }),
            'gambar': forms.ClearableFileInput(attrs={
                'class': 'w-full text-xs text-slate-500 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-teal-700 hover:file:bg-teal-100'
            }),
        }

    # Validasi custom agar pesan error slug menjadi Bahasa Indonesia dan boleh kosong (auto-slug)
    def clean_slug(self):
        slug = (self.cleaned_data.get('slug') or '').strip()
        if not slug:
            return ''
        if not re.match(r'^[-a-z0-9_]+$', slug):
            raise ValidationError("Slug hanya boleh berisi huruf kecil, angka, garis bawah (_), atau tanda hubung (-), serta TIDAK BOLEH menggunakan spasi atau huruf besar.")
        return slug

    def clean(self):
        cleaned_data = super().clean()
        slug = (cleaned_data.get('slug') or '').strip()
        judul = (cleaned_data.get('judul') or '').strip()
        if not slug and judul:
            base_slug = slugify(judul) or 'berita'
            slug_candidate = base_slug
            counter = 2
            qs = Berita.objects.all()
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            while qs.filter(slug=slug_candidate).exists():
                slug_candidate = f"{base_slug}-{counter}"
                counter += 1
            cleaned_data['slug'] = slug_candidate
        return cleaned_data


FORM_INPUT_CLASS = 'w-full px-3.5 py-2.5 border border-slate-300 rounded-xl text-xs bg-slate-50/50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500 transition'
FORM_SELECT_CLASS = 'w-full px-3.5 py-2.5 border border-slate-300 rounded-xl text-xs bg-slate-50/50 text-slate-800 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500 transition'
FORM_FILE_CLASS = 'w-full text-xs text-slate-500 file:mr-4 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-teal-700 hover:file:bg-teal-100'


def validate_exact_digits(value, expected_len, label):
    """Validasi nomor identitas (harus berupa angka tepat N digit dan mempertahankan nol di awal)."""
    val = (value or '').strip()
    if not val:
        return ''
    if not val.isdigit() or len(val) != expected_len:
        raise ValidationError(f"{label} harus terdiri dari tepat {expected_len} digit angka.")
    return val


def validate_whatsapp_number(value):
    """Validasi nomor WhatsApp sebagai string agar angka nol di awal tetap tersimpan."""
    val = (value or '').strip()
    if not val:
        return ''
    normalized = val.replace(' ', '').replace('-', '')
    if not re.match(r'^\+?\d{8,20}$', normalized):
        raise ValidationError("Nomor WhatsApp harus berupa 8–20 digit angka (contoh: 081234567890).")
    return normalized


class KepegawaianValidationMixin:
    """Shared validation logic untuk status kepegawaian PNS / PPPK / Non-ASN (Dosen & Tendik)."""

    nip_field = 'nip'
    pangkat_field = 'pangkat_golongan'

    def clean_kepegawaian(self, cleaned_data):
        status = (cleaned_data.get('status') or '').strip()
        pangkat_val = (cleaned_data.get(self.pangkat_field) or '').strip()

        if status == 'Non-ASN':
            cleaned_data[self.nip_field] = ''
            cleaned_data[self.pangkat_field] = ''
            return cleaned_data

        nip_val = cleaned_data.get(self.nip_field, '')
        if nip_val:
            try:
                cleaned_data[self.nip_field] = validate_exact_digits(nip_val, 18, 'NIP')
            except ValidationError as exc:
                self.add_error(self.nip_field, exc)

        if pangkat_val:
            if status == 'PNS':
                valid_pns = {code for code, _ in PANGKAT_GOLONGAN_PNS_CHOICES if code}
                if pangkat_val not in valid_pns:
                    self.add_error(self.pangkat_field, "Pilih Pangkat / Golongan PNS yang valid.")
            elif status == 'PPPK':
                valid_pppk = {code for code, _ in GOLONGAN_PPPK_CHOICES if code}
                if pangkat_val not in valid_pppk:
                    self.add_error(self.pangkat_field, "Pilih Golongan PPPK I–XVII yang valid.")
        return cleaned_data


class TenagaPendidikForm(KepegawaianValidationMixin, forms.ModelForm):
    nip_field = 'nip'
    pangkat_field = 'pangkat'

    nama = forms.CharField(
        required=True,
        max_length=255,
        label="Nama Lengkap",
        widget=forms.TextInput(attrs={'class': FORM_INPUT_CLASS, 'placeholder': 'Contoh: Budi Santoso, S.Sos.'}),
    )
    jk = forms.ChoiceField(
        required=True,
        choices=JENIS_KELAMIN_CHOICES,
        label="Jenis Kelamin",
        widget=forms.Select(attrs={'class': FORM_SELECT_CLASS}),
    )
    jabatan = forms.CharField(
        required=True,
        max_length=150,
        label="Jabatan / Posisi",
        widget=forms.TextInput(attrs={'class': FORM_INPUT_CLASS, 'placeholder': 'Contoh: Pengadministrasi Akademik / Staf TU'}),
    )
    unit_kerja = forms.CharField(
        required=True,
        max_length=150,
        label="Unit Kerja",
        widget=forms.TextInput(attrs={'class': FORM_INPUT_CLASS, 'placeholder': 'Contoh: Sekretariat Prodi Administrasi Publik'}),
    )
    status = forms.ChoiceField(
        required=True,
        choices=STATUS_KEPEGAWAIAN_CHOICES,
        label="Status Kepegawaian",
        widget=forms.Select(attrs={'class': FORM_SELECT_CLASS, 'id': 'id_tendik_status'}),
    )
    nip = forms.CharField(
        required=False,
        max_length=18,
        label="NIP (Opsional)",
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT_CLASS,
            'id': 'id_tendik_nip',
            'maxlength': '18',
            'inputmode': 'numeric',
            'placeholder': '18 digit angka (opsional)',
        }),
    )
    telepon = forms.CharField(
        required=False,
        max_length=20,
        label="Nomor WhatsApp (Opsional)",
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT_CLASS,
            'maxlength': '20',
            'inputmode': 'tel',
            'placeholder': 'Contoh: 081234567890',
        }),
    )

    class Meta:
        model = TenagaPendidik
        fields = ['nama', 'jk', 'jabatan', 'unit_kerja', 'status', 'nip', 'pangkat', 'email', 'telepon', 'foto']
        widgets = {
            'pangkat': forms.Select(attrs={'class': FORM_SELECT_CLASS, 'id': 'id_tendik_pangkat'}),
            'email': forms.EmailInput(attrs={'class': FORM_INPUT_CLASS, 'placeholder': 'email@untad.ac.id (opsional)'}),
            'foto': forms.FileInput(attrs={'class': FORM_FILE_CLASS, 'accept': '.jpg,.jpeg,.png'}),
        }

    def clean_telepon(self):
        return validate_whatsapp_number(self.cleaned_data.get('telepon'))

    def clean(self):
        cleaned_data = super().clean()
        cleaned_data = self.clean_kepegawaian(cleaned_data)
        return cleaned_data

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.kategori = obj.jabatan
        if commit:
            obj.save()
        return obj


class DosenForm(KepegawaianValidationMixin, forms.ModelForm):
    nip_field = 'nip'
    pangkat_field = 'pangkat_golongan'

    nama = forms.CharField(
        required=True,
        max_length=200,
        label="Nama Lengkap dan Gelar",
        widget=forms.TextInput(attrs={'class': FORM_INPUT_CLASS, 'placeholder': 'Contoh: Dr. Andi Wijaya, S.Sos., M.AP.'}),
    )
    jenis_kelamin = forms.ChoiceField(
        required=True,
        choices=JENIS_KELAMIN_CHOICES,
        label="Jenis Kelamin",
        widget=forms.Select(attrs={'class': FORM_SELECT_CLASS}),
    )
    bidang_ilmu = forms.CharField(
        required=True,
        max_length=150,
        label="Bidang Keilmuan",
        widget=forms.TextInput(attrs={'class': FORM_INPUT_CLASS, 'placeholder': 'Contoh: Kebijakan Publik / Manajemen Pemerintahan'}),
    )
    status = forms.ChoiceField(
        required=True,
        choices=STATUS_KEPEGAWAIAN_CHOICES,
        label="Status Kepegawaian",
        widget=forms.Select(attrs={'class': FORM_SELECT_CLASS, 'id': 'id_dosen_status'}),
    )
    nip = forms.CharField(
        required=False,
        max_length=18,
        label="NIP (Opsional)",
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT_CLASS,
            'id': 'id_dosen_nip',
            'maxlength': '18',
            'inputmode': 'numeric',
            'placeholder': '18 digit angka (opsional)',
        }),
    )
    nuptk = forms.CharField(
        required=False,
        max_length=16,
        label="NUPTK (Opsional)",
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT_CLASS,
            'maxlength': '16',
            'inputmode': 'numeric',
            'placeholder': '16 digit angka (opsional)',
        }),
    )
    nidn = forms.CharField(
        required=False,
        max_length=10,
        label="NIDN (Opsional)",
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT_CLASS,
            'maxlength': '10',
            'inputmode': 'numeric',
            'placeholder': '10 digit angka (opsional)',
        }),
    )
    nidk = forms.CharField(
        required=False,
        max_length=10,
        label="NIDK (Opsional)",
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT_CLASS,
            'maxlength': '10',
            'inputmode': 'numeric',
            'placeholder': '10 digit angka (opsional)',
        }),
    )
    jabatan = forms.ChoiceField(
        required=False,
        choices=JABATAN_DOSEN_CHOICES,
        label="Jabatan Fungsional",
        widget=forms.Select(attrs={'class': FORM_SELECT_CLASS}),
    )
    no_hp = forms.CharField(
        required=False,
        max_length=20,
        label="Nomor WhatsApp (Opsional)",
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT_CLASS,
            'maxlength': '20',
            'inputmode': 'tel',
            'placeholder': 'Contoh: 081234567890',
        }),
    )

    class Meta:
        model = Dosen
        fields = [
            'nama', 'jenis_kelamin', 'bidang_ilmu',
            'status', 'nip', 'pangkat_golongan', 'nuptk', 'nidn', 'nidk', 'jabatan',
            'email', 'no_hp', 'foto',
        ]
        widgets = {
            'pangkat_golongan': forms.Select(attrs={'class': FORM_SELECT_CLASS, 'id': 'id_dosen_pangkat'}),
            'email': forms.EmailInput(attrs={'class': FORM_INPUT_CLASS, 'placeholder': 'email@untad.ac.id (opsional)'}),
            'foto': forms.FileInput(attrs={'class': FORM_FILE_CLASS, 'accept': '.jpg,.jpeg,.png'}),
        }

    def clean_nuptk(self):
        return validate_exact_digits(self.cleaned_data.get('nuptk'), 16, 'NUPTK')

    def clean_nidn(self):
        return validate_exact_digits(self.cleaned_data.get('nidn'), 10, 'NIDN')

    def clean_nidk(self):
        return validate_exact_digits(self.cleaned_data.get('nidk'), 10, 'NIDK')

    def clean_no_hp(self):
        return validate_whatsapp_number(self.cleaned_data.get('no_hp'))

    def clean(self):
        cleaned_data = super().clean()
        cleaned_data = self.clean_kepegawaian(cleaned_data)
        return cleaned_data


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Email",
        widget=forms.EmailInput(attrs={
            'class': 'w-full px-4 py-3 bg-white border border-slate-300 rounded-lg text-xs shadow-sm focus:outline-none focus:border-teal-600',
            'placeholder': 'Masukkan email Anda...'
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'w-full px-4 py-3 bg-white border border-slate-300 rounded-lg text-xs shadow-sm focus:outline-none focus:border-teal-600',
            'placeholder': '••••••••'
        })
    )


class CustomPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        for field_name, field in self.fields.items():
            field.widget.attrs.update({
                'class': 'w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-800'
            })
            
        self.fields['old_password'].label = 'Password Lama'
        self.fields['new_password1'].label = 'Password Baru'
        self.fields['new_password2'].label = 'Konfirmasi Password Baru'


class CustomAuthenticationForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={
        'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
        'placeholder': 'email atau username'
    }))
    password = forms.CharField(widget=forms.PasswordInput(attrs={
        'class': 'w-full px-4 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
        'placeholder': '••••••••'
    }))


class AdminUserForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Isi hanya jika ingin mengganti password baru'
        }), 
        required=False, 
        label="Password Baru"
    )
    
    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'is_active', 'is_superuser', 'password']
        
    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get('password')
        
        if password and password.strip():
            user.set_password(password)
            
        if commit:
            user.save()
        return user


# Pilihan Role
ROLE_CHOICES = [
    ('Super Admin', 'Super Admin'),
    ('Admin Prodi', 'Admin Prodi'),
    ('Editor', 'Editor'),
    ('Contributor', 'Contributor'),
]


class AdminUserCreateForm(forms.ModelForm):
    is_superuser = forms.BooleanField(
        required=False,
        label="Super Admin (Akses Penuh Sistem)",
        widget=forms.CheckboxInput(attrs={
            'class': 'w-4 h-4 text-teal-600 bg-white border-slate-300 rounded focus:ring-teal-500 cursor-pointer'
        })
    )
    groups = forms.ModelMultipleChoiceField(
        queryset=Group.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label="Role Tambahan (Grup)"
    )
    password = forms.CharField(widget=forms.PasswordInput(attrs={
        'class': 'w-full mt-1 px-3 py-2 text-xs bg-slate-50 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-600 focus:bg-white transition',
        'placeholder': '••••••••'
    }))
    is_active = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'w-4 h-4 text-teal-600 bg-white border-slate-300 rounded focus:ring-teal-500 cursor-pointer'
        })
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'is_superuser', 'groups', 'password', 'is_active']

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        
        if self.cleaned_data.get('is_superuser'):
            user.is_superuser = True
            user.is_staff = True
        else:
            user.is_superuser = False
            user.is_staff = True
            
        if commit:
            user.save()
            user.groups.set(self.cleaned_data['groups'])
            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.raw_password = self.cleaned_data['password']
            if user.is_superuser:
                profile.role = 'Admin'
            elif self.cleaned_data.get('groups') and self.cleaned_data['groups'].exists():
                profile.role = self.cleaned_data['groups'].first().name
            else:
                profile.role = 'USER'
            profile.save()
        return user


class AdminUserUpdateForm(forms.ModelForm):
    is_superuser = forms.BooleanField(
        required=False,
        label="Super Admin (Akses Penuh Sistem)",
        widget=forms.CheckboxInput(attrs={
            'class': 'w-4 h-4 text-teal-600 bg-white border-slate-300 rounded focus:ring-teal-500 cursor-pointer'
        })
    )
    groups = forms.ModelMultipleChoiceField(
        queryset=Group.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label="Role Tambahan (Grup)"
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'is_superuser', 'groups', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['is_superuser'].initial = self.instance.is_superuser

    def save(self, commit=True):
        user = super().save(commit=False)
        
        if self.cleaned_data.get('is_superuser'):
            user.is_superuser = True
            user.is_staff = True
        else:
            user.is_superuser = False
            user.is_staff = True
            
        if commit:
            user.save()
            user.groups.set(self.cleaned_data['groups'])
        return user

class GaleriForm(forms.ModelForm):
    class Meta:
        model = Galeri
        fields = ['foto', 'urutan', 'judul']
        widgets = {
            'foto': forms.FileInput(attrs={
                'class': 'w-full px-3 py-2 text-xs border border-slate-300 rounded-xl focus:ring-2 focus:ring-teal-500 focus:outline-none bg-slate-50 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-teal-700 hover:file:bg-teal-100',
                'accept': '.jpg,.jpeg,.png,.webp',
            }),
            'urutan': forms.NumberInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Nomor urutan tampil (misal: 1, 2, 3...)',
                'min': 1
            }),
            'judul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Keterangan atau caption foto (opsional)'
            }),
        }

    def clean_foto(self):
        foto = self.cleaned_data.get('foto')
        if foto and hasattr(foto, 'size'):
            ext = os.path.splitext(foto.name)[1].lower()
            if ext not in ['.jpg', '.jpeg', '.png', '.webp']:
                raise forms.ValidationError("Format foto tidak didukung! Hanya file .jpg, .jpeg, .png, dan .webp yang diperbolehkan.")
            if foto.size > 5 * 1024 * 1024:
                raise forms.ValidationError("Ukuran foto melebihi batas maksimal 5 MB.")
        return foto


class HeroForm(forms.ModelForm):
    class Meta:
        model = Hero
        fields = ['video_file', 'video_url', 'foto', 'subjudul', 'judul', 'deskripsi']
        widgets = {
            'video_file': forms.FileInput(attrs={
                'class': 'w-full px-3 py-2 text-xs border border-slate-300 rounded-xl focus:ring-2 focus:ring-teal-500 focus:outline-none bg-slate-50 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-teal-700 hover:file:bg-teal-100',
                'accept': '.mp4,.webm',
            }),
            'video_url': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Atau link video (misal: /static/video/banner.mp4 atau https://...)'
            }),
            'foto': forms.FileInput(attrs={
                'class': 'w-full px-3 py-2 text-xs border border-slate-300 rounded-xl focus:ring-2 focus:ring-teal-500 focus:outline-none bg-slate-50 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-teal-700 hover:file:bg-teal-100',
                'accept': '.jpg,.jpeg,.png,.webp',
            }),
            'subjudul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Welcome to'
            }),
            'judul': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Administrasi Publik'
            }),
            'deskripsi': forms.Textarea(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none resize-none',
                'rows': 3,
                'placeholder': 'Fakultas Ilmu Sosial dan Ilmu Politik\nUniversitas Tadulako'
            }),
        }

    def clean_video_file(self):
        video = self.cleaned_data.get('video_file')
        if video and hasattr(video, 'size'):
            ext = os.path.splitext(video.name)[1].lower()
            if ext not in ['.mp4', '.webm']:
                raise forms.ValidationError("Format file video tidak didukung! Hanya file .mp4 dan .webm yang diperbolehkan.")
            if video.size > 100 * 1024 * 1024:
                raise forms.ValidationError(f"Ukuran video ({video.size / (1024*1024):.1f} MB) melebihi batas maksimal 100 MB.")
        return video

    def clean_foto(self):
        foto = self.cleaned_data.get('foto')
        if foto and hasattr(foto, 'size'):
            ext = os.path.splitext(foto.name)[1].lower()
            if ext not in ['.jpg', '.jpeg', '.png', '.webp']:
                raise forms.ValidationError("Format gambar tidak didukung! Hanya file .jpg, .jpeg, .png, dan .webp yang diperbolehkan.")
            if foto.size > 5 * 1024 * 1024:
                raise forms.ValidationError(f"Ukuran gambar ({foto.size / (1024*1024):.1f} MB) melebihi batas maksimal 5 MB.")
        return foto


class EventTerdekatForm(forms.ModelForm):
    class Meta:
        model = EventTerdekat
        fields = [
            'nama_mahasiswa', 'nim', 'kategori', 'tanggal_event',
            'hari_tanggal_manual', 'waktu', 'lokasi', 'poster',
            'urutan', 'is_active'
        ]
        widgets = {
            'nama_mahasiswa': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Nama mahasiswa / peserta (misal: Ririn Puspita)',
                'required': True
            }),
            'nim': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'NIM (misal: G81122014) - opsional'
            }),
            'kategori': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Komprehensif, Seminar Proposal, Seminar Hasil, dll.',
                'required': True
            }),
            'tanggal_event': forms.DateInput(attrs={
                'type': 'date',
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'required': True
            }),
            'hari_tanggal_manual': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Opsional (misal: Rabu 24 Juni 2026)'
            }),
            'waktu': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Opsional (misal: 09:00 WITA - Selesai)'
            }),
            'lokasi': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'placeholder': 'Opsional (misal: Ruang Ujian Jurusan / Daring)'
            }),
            'poster': forms.FileInput(attrs={
                'class': 'w-full px-3 py-2 text-xs border border-slate-300 rounded-xl focus:ring-2 focus:ring-teal-500 focus:outline-none bg-slate-50 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-teal-700 hover:file:bg-teal-100',
                'accept': '.jpg,.jpeg,.png,.webp'
            }),
            'urutan': forms.NumberInput(attrs={
                'class': 'w-full px-4 py-2.5 border border-slate-300 rounded-xl text-xs focus:ring-2 focus:ring-teal-500 focus:outline-none',
                'min': 1
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'w-4 h-4 text-teal-600 rounded border-slate-300 focus:ring-teal-500'
            }),
        }

    def clean_poster(self):
        poster = self.cleaned_data.get('poster')
        if poster and hasattr(poster, 'size'):
            ext = os.path.splitext(poster.name)[1].lower()
            if ext not in ['.jpg', '.jpeg', '.png', '.webp']:
                raise forms.ValidationError("Format flyer tidak didukung! Hanya file .jpg, .jpeg, .png, dan .webp yang diperbolehkan.")
            if poster.size > 5 * 1024 * 1024:
                raise forms.ValidationError(f"Ukuran file flyer ({poster.size / (1024*1024):.1f} MB) melebihi batas maksimal 5 MB.")
        return poster

