import os
import re
from django import forms
from django.forms import inlineformset_factory
from django.contrib.auth import get_user_model
from django_ckeditor_5.widgets import CKEditor5Widget
from .models import Berita, TenagaPendidik, PangkatGolongan, Sambutan, Galeri, Hero, Event
from .models import HalamanTentang, HalamanAkademik, DokumenAkademik
from .models import (
    SiteSetting, SocialMedia, QuickLink,
    SOCIAL_PLATFORM_CHOICES, normalize_social_platform
)
from .validators import (
    validate_image_file,
    validate_video_file,
    validate_document_file,
    validate_favicon_file,
    validate_site_logo_file,
)

User = get_user_model()


# Form Berita (Field 'ringkasan' sudah dihapus)
class BeritaForm(forms.ModelForm):
    class Meta:
        model = Berita
        fields = ['judul', 'konten', 'gambar', 'posted_at']
        widgets = {
            'judul': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Masukkan judul berita'
            }),
            'konten': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'rows': 5,
                'placeholder': 'Tulis isi artikel berita selengkapnya...'
            }),
            'gambar': forms.FileInput(attrs={
                'class': 'w-full p-2 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp',
                'data-upload-type': 'image',
                'data-max-mb': '10'
            }),
            'posted_at': forms.DateTimeInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'type': 'datetime-local'
            }),
        }

    def clean_gambar(self):
        file = self.cleaned_data.get('gambar')
        if file and hasattr(file, 'content_type'):
            validate_image_file(file)
        return file


class PangkatGolonganSelect(forms.Select):
    """Select widget yang menyisipkan atribut data-kategori (PNS/PPPK) pada setiap opsi."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex=subindex, attrs=attrs)
        instance = getattr(value, 'instance', None)
        if instance is not None:
            option['attrs']['data-kategori'] = instance.kategori
        return option


def _common_input_attrs(placeholder='', **extra):
    attrs = {
        'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs bg-slate-50 focus:bg-white transition outline-none',
    }
    if placeholder:
        attrs['placeholder'] = placeholder
    attrs.update(extra)
    return attrs


class _BasePegawaiForm(forms.ModelForm):
    """Basis formulir bersama untuk Dosen dan Tendik (validasi identitas, status ASN, dan foto)."""

    pangkat_golongan = forms.ModelChoiceField(
        queryset=PangkatGolongan.objects.all().order_by('kategori', 'id'),
        required=False,
        empty_label="-- Pilih Pangkat / Golongan --",
        label="Pangkat / Golongan",
        widget=PangkatGolonganSelect(attrs=_common_input_attrs()),
    )

    def _clean_exact_digits(self, field_name, expected_len, label):
        raw = (self.cleaned_data.get(field_name) or '').strip()
        if not raw:
            return None
        if not raw.isdigit():
            raise forms.ValidationError(f"{label} hanya boleh berisi angka (0-9).")
        if len(raw) != expected_len:
            raise forms.ValidationError(f"{label} harus terdiri dari tepat {expected_len} digit angka.")
        return raw

    def clean_nip(self):
        status_pegawai = self.data.get('status_kepegawaian') or self.initial.get('status_kepegawaian') or 'PNS'
        if status_pegawai == 'Non-ASN':
            return None
        return self._clean_exact_digits('nip', 18, 'NIP')

    def clean_no_hp(self):
        raw = (self.cleaned_data.get('no_hp') or '').strip()
        if not raw:
            return None
        normalized = re.sub(r'[\s\-().]+', '', raw)
        if not re.fullmatch(r'\+?\d{8,20}', normalized) or len(normalized) > 20:
            raise forms.ValidationError("Nomor WhatsApp harus berupa 8–20 digit angka (boleh diawali 0 atau +62).")
        return normalized

    def clean_foto(self):
        file = self.cleaned_data.get('foto')
        if file and hasattr(file, 'content_type'):
            ext = os.path.splitext(getattr(file, 'name', ''))[1].lower()
            if ext not in {'.jpg', '.jpeg', '.png'}:
                raise forms.ValidationError("Format foto profil hanya mendukung JPG, JPEG, atau PNG.")
            validate_image_file(file)
        return file

    def clean(self):
        cleaned_data = super().clean()
        status_pegawai = cleaned_data.get('status_kepegawaian')
        pangkat = cleaned_data.get('pangkat_golongan')

        if status_pegawai == 'Non-ASN':
            cleaned_data['nip'] = None
            cleaned_data['pangkat_golongan'] = None
        elif pangkat and status_pegawai and pangkat.kategori != status_pegawai:
            self.add_error(
                'pangkat_golongan',
                f"Pangkat / Golongan yang dipilih harus sesuai kategori {status_pegawai}."
            )
        return cleaned_data


class DosenForm(_BasePegawaiForm):
    """Formulir Tambah & Edit Data Dosen sesuai spesifikasi kepegawaian & akademik."""

    class Meta:
        model = TenagaPendidik
        fields = [
            'nama', 'jenis_kelamin', 'bidang_ilmu',
            'status_kepegawaian', 'nip', 'pangkat_golongan',
            'nuptk', 'nidn', 'nidk', 'jabatan_fungsional',
            'email', 'no_hp', 'foto',
        ]
        labels = {
            'nama': 'Nama Lengkap dan Gelar',
            'jenis_kelamin': 'Jenis Kelamin',
            'bidang_ilmu': 'Bidang Keilmuan',
            'status_kepegawaian': 'Status Kepegawaian',
            'nip': 'NIP',
            'pangkat_golongan': 'Pangkat / Golongan',
            'nuptk': 'NUPTK',
            'nidn': 'NIDN',
            'nidk': 'NIDK',
            'jabatan_fungsional': 'Jabatan Fungsional',
            'email': 'Email',
            'no_hp': 'Nomor WhatsApp',
            'foto': 'Foto Profil',
        }
        widgets = {
            'nama': forms.TextInput(attrs=_common_input_attrs('Contoh: Dr. Budi Santoso, S.Sos., M.Si.')),
            'jenis_kelamin': forms.Select(attrs=_common_input_attrs()),
            'bidang_ilmu': forms.TextInput(attrs=_common_input_attrs('Contoh: Kebijakan Publik & Tata Kelola')),
            'status_kepegawaian': forms.Select(attrs=_common_input_attrs()),
            'nip': forms.TextInput(attrs=_common_input_attrs('18 digit angka (opsional)', maxlength='18', inputmode='numeric')),
            'nuptk': forms.TextInput(attrs=_common_input_attrs('16 digit angka (opsional)', maxlength='16', inputmode='numeric')),
            'nidn': forms.TextInput(attrs=_common_input_attrs('10 digit angka (opsional)', maxlength='10', inputmode='numeric')),
            'nidk': forms.TextInput(attrs=_common_input_attrs('10 digit angka (opsional)', maxlength='10', inputmode='numeric')),
            'jabatan_fungsional': forms.Select(attrs=_common_input_attrs()),
            'email': forms.EmailInput(attrs=_common_input_attrs('nama@untad.ac.id (opsional)')),
            'no_hp': forms.TextInput(attrs=_common_input_attrs('Contoh: 081234567890 (opsional)', maxlength='20', inputmode='tel')),
            'foto': forms.FileInput(attrs={
                'class': 'w-full p-2 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.jpg,.jpeg,.png,image/jpeg,image/png',
                'data-upload-type': 'image',
                'data-max-mb': '10',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for opt_field in ['nip', 'pangkat_golongan', 'nuptk', 'nidn', 'nidk', 'jabatan_fungsional', 'email', 'no_hp', 'foto']:
            self.fields[opt_field].required = False

    def clean_nuptk(self):
        return self._clean_exact_digits('nuptk', 16, 'NUPTK')

    def clean_nidn(self):
        return self._clean_exact_digits('nidn', 10, 'NIDN')

    def clean_nidk(self):
        return self._clean_exact_digits('nidk', 10, 'NIDK')

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.jenis = 'DOSEN'
        obj.status = obj.status_kepegawaian or 'PNS'
        if commit:
            obj.save()
        return obj


class TendikForm(_BasePegawaiForm):
    """Formulir Tambah & Edit Data Tendik tanpa field akademik/NIDN/NIDK/NUPTK."""

    class Meta:
        model = TenagaPendidik
        fields = [
            'nama', 'jenis_kelamin', 'bidang_ilmu', 'unit_kerja',
            'status_kepegawaian', 'nip', 'pangkat_golongan',
            'email', 'no_hp', 'foto',
        ]
        labels = {
            'nama': 'Nama Lengkap',
            'jenis_kelamin': 'Jenis Kelamin',
            'bidang_ilmu': 'Jabatan / Posisi',
            'unit_kerja': 'Unit Kerja',
            'status_kepegawaian': 'Status Kepegawaian',
            'nip': 'NIP',
            'pangkat_golongan': 'Pangkat / Golongan',
            'email': 'Email',
            'no_hp': 'Nomor WhatsApp',
            'foto': 'Foto Profil',
        }
        widgets = {
            'nama': forms.TextInput(attrs=_common_input_attrs('Contoh: Nurul Hidayah, S.AP.')),
            'jenis_kelamin': forms.Select(attrs=_common_input_attrs()),
            'bidang_ilmu': forms.TextInput(attrs=_common_input_attrs('Contoh: Pengadministrasi Akademik')),
            'unit_kerja': forms.TextInput(attrs=_common_input_attrs('Contoh: Subbagian Akademik & Tata Usaha FISIP')),
            'status_kepegawaian': forms.Select(attrs=_common_input_attrs()),
            'nip': forms.TextInput(attrs=_common_input_attrs('18 digit angka (opsional)', maxlength='18', inputmode='numeric')),
            'email': forms.EmailInput(attrs=_common_input_attrs('nama@untad.ac.id (opsional)')),
            'no_hp': forms.TextInput(attrs=_common_input_attrs('Contoh: 081234567890 (opsional)', maxlength='20', inputmode='tel')),
            'foto': forms.FileInput(attrs={
                'class': 'w-full p-2 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.jpg,.jpeg,.png,image/jpeg,image/png',
                'data-upload-type': 'image',
                'data-max-mb': '10',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['unit_kerja'].required = True
        for opt_field in ['nip', 'pangkat_golongan', 'email', 'no_hp', 'foto']:
            self.fields[opt_field].required = False

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.jenis = 'TENDIK'
        obj.status = obj.status_kepegawaian or 'PNS'
        obj.nidn = None
        obj.nidk = None
        obj.nuptk = None
        obj.jabatan_fungsional = None
        if commit:
            obj.save()
        return obj


# Alias kompatibilitas bila ada modul lama yang mengimpor TenagaPendidikForm
TenagaPendidikForm = DosenForm


# Pilihan Role
ROLE_CHOICES = (
    ('Admin Prodi', 'Admin Prodi'),
    ('Editor', 'Editor'),
    ('Contributor', 'Contributor'),
)

# Form Tambah & Edit Pengguna (Manajemen User dengan Kotak Centang / Checkbox)
class UserForm(forms.ModelForm):
    role = forms.MultipleChoiceField(
        choices=ROLE_CHOICES,
        widget=forms.CheckboxSelectMultiple(attrs={
            'class': 'w-4 h-4 rounded border-slate-300 text-teal-600 focus:ring-teal-500'
        }),
        required=True,
        label="Role / Hak Akses"
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
            'placeholder': 'Masukkan kata sandi'
        }),
        required=False,
        help_text="Wajib diisi saat membuat user baru. Kosongkan jika tidak ingin mengubah sandi saat edit."
    )

    class Meta:
        model = User
        fields = ['username', 'email', 'is_active', 'password']
        widgets = {
            'username': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Username akun'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'user@gmail.com'
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'w-4 h-4 rounded border-slate-300 text-teal-600 focus:ring-teal-500'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and hasattr(self.instance, 'role') and self.instance.role:
            roles_aktif = [r.strip() for r in str(self.instance.role).split(',') if r.strip()]
            self.initial['role'] = roles_aktif

    def clean_password(self):
        password = self.cleaned_data.get('password')
        if not self.instance.pk and not password:
            raise forms.ValidationError("Kata sandi wajib diisi untuk pengguna baru.")
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get('password')
        if password:
            user.set_password(password)

        selected_roles = self.cleaned_data.get('role', [])
        user.role = ", ".join(selected_roles)

        role_str = user.role.lower()
        if 'admin' in role_str:
            user.is_staff = True
            user.is_superuser = True
        else:
            user.is_staff = False
            user.is_superuser = False

        if commit:
            user.save()
        return user


# Form Khusus Sambutan (CKEditor 5)
class SambutanForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['isi'].required = False

    class Meta:
        model = Sambutan
        fields = ['judul', 'nama_author', 'foto', 'isi']
        widgets = {
            'judul': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Judul Sambutan'
            }),
            'nama_author': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Nama Koordinator Prodi'
            }),
            'foto': forms.FileInput(attrs={
                'class': 'w-full p-2 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp',
                'data-upload-type': 'image',
                'data-max-mb': '10'
            }),
            'isi': CKEditor5Widget(
                attrs={'class': 'django_ckeditor_5'}, 
                config_name='extends'
            )
        }

    def clean_foto(self):
        file = self.cleaned_data.get('foto')
        if file and hasattr(file, 'content_type'):
            validate_image_file(file)
        return file


class HalamanTentangForm(forms.ModelForm):
    class Meta:
        model = HalamanTentang
        fields = ['judul', 'gambar', 'isi']
        widgets = {
            'judul': forms.TextInput(attrs={
                'class': 'w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-xs bg-slate-50 focus:bg-white focus:border-teal-700 outline-none transition',
                'placeholder': 'Masukkan judul halaman...'
            }),
            'gambar': forms.FileInput(attrs={
                'class': 'w-full p-2 border rounded-xl border-slate-200 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp',
                'data-upload-type': 'image',
                'data-max-mb': '10'
            }),
            'isi': CKEditor5Widget(
                attrs={'class': 'django_ckeditor_5'}, 
                config_name='extends'
            )
        }

    def clean_gambar(self):
        file = self.cleaned_data.get('gambar')
        if file and hasattr(file, 'content_type'):
            validate_image_file(file)
        return file


class HalamanAkademikForm(forms.ModelForm):
    class Meta:
        model = HalamanAkademik
        fields = ['judul', 'subjudul', 'link_eksternal', 'nama_file_utama', 'file_utama', 'isi']
        widgets = {
            'judul': forms.TextInput(attrs={
                'class': 'w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-xs bg-slate-50 focus:bg-white focus:border-teal-700 outline-none transition',
                'placeholder': 'Masukkan judul halaman akademik...'
            }),
            'subjudul': forms.TextInput(attrs={
                'class': 'w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-xs bg-slate-50 focus:bg-white focus:border-teal-700 outline-none transition',
                'placeholder': 'Masukkan subjudul / deskripsi singkat...'
            }),
            'link_eksternal': forms.URLInput(attrs={
                'class': 'w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-xs bg-slate-50 focus:bg-white focus:border-teal-700 outline-none transition',
                'placeholder': 'https://siga-8.untad.ac.id/ (opsional)'
            }),
            'nama_file_utama': forms.TextInput(attrs={
                'class': 'w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-xs bg-slate-50 focus:bg-white focus:border-teal-700 outline-none transition',
                'placeholder': 'Contoh: Unduh Kurikulum Lengkap (PDF)'
            }),
            'file_utama': forms.FileInput(attrs={
                'class': 'w-full p-2 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx',
                'data-upload-type': 'document',
                'data-max-mb': '25'
            }),
            'isi': CKEditor5Widget(
                attrs={'class': 'django_ckeditor_5'}, 
                config_name='extends'
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'isi' in self.fields:
            self.fields['isi'].required = False
        if 'link_eksternal' in self.fields:
            self.fields['link_eksternal'].required = False
        if 'file_utama' in self.fields:
            self.fields['file_utama'].required = False
        if 'nama_file_utama' in self.fields:
            self.fields['nama_file_utama'].required = False
        if 'subjudul' in self.fields:
            self.fields['subjudul'].required = False

    def clean_file_utama(self):
        file = self.cleaned_data.get('file_utama')
        if file and hasattr(file, 'content_type'):
            validate_document_file(file)
        return file


# Form Manajemen Galeri Foto
class GaleriForm(forms.ModelForm):
    class Meta:
        model = Galeri
        fields = ['gambar', 'urutan', 'judul']
        labels = {
            'gambar': 'Foto Galeri Kegiatan',
            'urutan': 'Urutan Tampilan',
            'judul': 'Judul / Keterangan Foto',
        }
        widgets = {
            'gambar': forms.FileInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp',
                'data-upload-type': 'image',
                'data-max-mb': '10'
            }),
            'urutan': forms.NumberInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: 1, 2, 3...',
                'min': '1',
            }),
            'judul': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Masukkan judul atau keterangan kegiatan (opsional)'
            }),
        }

    def clean_gambar(self):
        file = self.cleaned_data.get('gambar')
        if file and hasattr(file, 'content_type'):
            validate_image_file(file)
        return file


# Form Manajemen Hero (1 Banner Tunggal: Link Video / Upload Video Maks 100MB & Gambar Hero)
class HeroForm(forms.ModelForm):
    class Meta:
        model = Hero
        fields = ['link_video', 'video_file', 'foto', 'judul', 'subjudul', 'deskripsi', 'is_active']
        labels = {
            'link_video': 'Link Video (YouTube atau URL MP4)',
            'video_file': 'Atau Upload Video (MP4/WEBM/OGG, Maksimal 100 MB)',
            'foto': 'Upload Gambar Hero (JPG/PNG/WEBP, Maks 10 MB)',
            'judul': 'Judul Utama Hero',
            'subjudul': 'Subjudul Hero',
            'deskripsi': 'Deskripsi Hero',
            'is_active': 'Aktifkan Tampilan Hero Kustom di Beranda',
        }
        widgets = {
            'link_video': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: https://www.youtube.com/watch?v=... atau https://domain.com/video.mp4'
            }),
            'video_file': forms.FileInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.mp4,.webm,.ogg,video/mp4,video/webm,video/ogg',
                'data-upload-type': 'video',
                'data-max-mb': '100'
            }),
            'foto': forms.FileInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp',
                'data-upload-type': 'image',
                'data-max-mb': '10'
            }),
            'judul': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: Program Studi Administrasi Publik'
            }),
            'subjudul': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: Welcome to'
            }),
            'deskripsi': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'rows': 3,
                'placeholder': 'Contoh: Fakultas Ilmu Sosial dan Ilmu Politik\nUniversitas Tadulako'
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'w-4 h-4 text-brand-teal rounded border-slate-300 focus:ring-teal-500 cursor-pointer'
            }),
        }

    def clean_link_video(self):
        link = (self.cleaned_data.get('link_video') or '').strip()
        if link and not (link.startswith('http://') or link.startswith('https://')):
            raise forms.ValidationError('Link video harus diawali dengan http:// atau https://')
        return link

    def clean_video_file(self):
        file = self.cleaned_data.get('video_file')
        if file and hasattr(file, 'content_type'):
            validate_video_file(file)
        return file

    def clean_foto(self):
        file = self.cleaned_data.get('foto')
        if file and hasattr(file, 'content_type'):
            validate_image_file(file)
        return file


# ==========================================
# Form Manajemen Event / Agenda Terdekat (Rasio Poster 4:5)
# ==========================================
class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = [
            'judul', 'kategori', 'poster', 'tanggal_mulai', 'tanggal_selesai',
            'waktu', 'lokasi', 'deskripsi', 'link_pendaftaran', 'is_active'
        ]
        labels = {
            'judul': 'Judul Event / Kegiatan',
            'kategori': 'Kategori Event',
            'poster': 'Poster Acara (Rasio 4:5)',
            'tanggal_mulai': 'Tanggal Mulai',
            'tanggal_selesai': 'Tanggal Selesai (Opsional)',
            'waktu': 'Waktu Pelaksanaan',
            'lokasi': 'Tempat / Lokasi Acara',
            'deskripsi': 'Deskripsi Lengkap Acara',
            'link_pendaftaran': 'Tautan Pendaftaran (Google Form / Link Eksternal)',
            'is_active': 'Tampilkan di Beranda (Status Aktif)',
        }
        widgets = {
            'judul': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs font-medium',
                'placeholder': 'Contoh: Seminar Nasional Tata Kelola Publik Digital'
            }),
            'kategori': forms.Select(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs font-semibold text-teal-800 bg-slate-50'
            }),
            'poster': forms.FileInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp',
                'data-upload-type': 'image',
                'data-max-mb': '10'
            }),
            'tanggal_mulai': forms.DateInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'type': 'date'
            }),
            'tanggal_selesai': forms.DateInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'type': 'date'
            }),
            'waktu': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: 08.00 WITA - Selesai'
            }),
            'lokasi': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: Gedung Teater FISIP UNTAD / Zoom Cloud Meetings'
            }),
            'deskripsi': CKEditor5Widget(config_name='extends', attrs={'class': 'django_ckeditor_5'}),
            'link_pendaftaran': forms.URLInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: https://bit.ly/daftar-seminar-ap'
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'w-4 h-4 text-brand-teal rounded border-slate-300 focus:ring-teal-500 cursor-pointer'
            }),
        }

    def clean_poster(self):
        file = self.cleaned_data.get('poster')
        if file and hasattr(file, 'content_type'):
            validate_image_file(file)
        return file


# =========================================================================
# FORM PENGATURAN SITUS (SITE SETTINGS)
# =========================================================================

class SiteSettingForm(forms.ModelForm):
    class Meta:
        model = SiteSetting
        fields = [
            'favicon',
            'header_logo',
            'header_title',
            'header_subtitle',
            'footer_logo',
            'footer_title',
            'footer_subtitle',
            'footer_description',
            'footer_short_address',
            'contact_title',
            'contact_subtitle',
            'contact_address',
            'contact_phone',
            'contact_whatsapp',
            'contact_email',
        ]
        widgets = {
            'favicon': forms.FileInput(attrs={
                'class': 'site-image-input w-full p-2 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.png,.ico,.svg,.jpg,.jpeg,.webp',
                'data-target-preview': 'preview-favicon',
                'data-max-bytes': '512000',
            }),
            'header_logo': forms.FileInput(attrs={
                'class': 'site-image-input w-full p-2 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.png,.webp,.svg,.jpg,.jpeg',
                'data-target-preview': 'preview-header-logo',
                'data-max-bytes': '2097152',
            }),
            'header_title': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: Administrasi Publik'
            }),
            'header_subtitle': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: FISIP Universitas Tadulako'
            }),
            'footer_logo': forms.FileInput(attrs={
                'class': 'site-image-input w-full p-2 border rounded-xl border-slate-300 bg-white text-xs file:mr-4 file:py-1.5 file:px-3.5 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-brand-teal hover:file:bg-teal-100 cursor-pointer',
                'accept': '.png,.webp,.svg,.jpg,.jpeg',
                'data-target-preview': 'preview-footer-logo',
                'data-max-bytes': '2097152',
            }),
            'footer_title': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: Administrasi Publik'
            }),
            'footer_subtitle': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: FISIP Universitas Tadulako'
            }),
            'footer_description': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs leading-relaxed',
                'rows': 3,
                'placeholder': 'Teks ringkas profil program studi di footer...'
            }),
            'footer_short_address': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: Kampus Bumi Tadulako, Palu'
            }),
            'contact_title': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: Informasi Kontak'
            }),
            'contact_subtitle': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: Program Studi Administrasi Publik'
            }),
            'contact_address': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs leading-relaxed',
                'rows': 2,
                'placeholder': 'Alamat lengkap gedung, kampus, dan kode pos...'
            }),
            'contact_phone': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: (0451) 422611 / +62 811-450-000'
            }),
            'contact_whatsapp': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: 6285330144401 (Format 628xxx)'
            }),
            'contact_email': forms.EmailInput(attrs={
                'class': 'w-full p-2.5 border rounded-xl border-slate-300 focus:ring-2 focus:ring-teal-500 text-xs',
                'placeholder': 'Contoh: admpublik@untad.ac.id'
            }),
        }

    def clean_favicon(self):
        file = self.cleaned_data.get('favicon')
        if file and hasattr(file, 'content_type'):
            validate_favicon_file(file)
        return file

    def clean_header_logo(self):
        file = self.cleaned_data.get('header_logo')
        if file and hasattr(file, 'content_type'):
            validate_site_logo_file(file)
        return file

    def clean_footer_logo(self):
        file = self.cleaned_data.get('footer_logo')
        if file and hasattr(file, 'content_type'):
            validate_site_logo_file(file)
        return file


class NormalizedSocialPlatformField(forms.ChoiceField):
    """Menormalisasi input platform media sosial (trim, lowercase, alias) sebelum validasi choice."""

    def prepare_value(self, value):
        return normalize_social_platform(value)

    def to_python(self, value):
        return normalize_social_platform(super().to_python(value))


class SocialMediaForm(forms.ModelForm):
    platform = NormalizedSocialPlatformField(
        choices=SOCIAL_PLATFORM_CHOICES,
        widget=forms.Select(attrs={
            'class': 'platform-select w-full p-2 border rounded-lg border-slate-300 text-xs bg-slate-50 font-medium'
        })
    )

    class Meta:
        model = SocialMedia
        fields = ['platform', 'url', 'order', 'is_active']
        widgets = {
            'url': forms.URLInput(attrs={
                'class': 'w-full p-2 border rounded-lg border-slate-300 text-xs',
                'placeholder': 'https://...'
            }),
            'order': forms.NumberInput(attrs={
                'class': 'w-16 p-2 border rounded-lg border-slate-300 text-xs text-center font-semibold',
                'min': 0
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'w-4 h-4 text-brand-teal rounded border-slate-300 focus:ring-teal-500 cursor-pointer'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.platform:
            self.initial['platform'] = normalize_social_platform(self.instance.platform)


class QuickLinkForm(forms.ModelForm):
    class Meta:
        model = QuickLink
        fields = ['title', 'url', 'file', 'open_in_new_tab', 'order', 'is_active']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'w-full p-2 border rounded-lg border-slate-300 text-xs',
                'placeholder': 'Nama Tautan (misal: Portal SIGA-8)'
            }),
            'url': forms.TextInput(attrs={
                'class': 'w-full p-2 border rounded-lg border-slate-300 text-xs',
                'placeholder': 'https://... atau /akademik/...'
            }),
            'file': forms.FileInput(attrs={
                'class': 'quick-file-input w-full p-1.5 border rounded-lg border-slate-300 text-xs bg-white file:py-1 file:px-2.5 file:rounded file:border-0 file:text-[11px] file:bg-teal-50 file:text-brand-teal cursor-pointer',
                'accept': '.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx',
                'data-max-bytes': '26214400',
            }),
            'open_in_new_tab': forms.CheckboxInput(attrs={
                'class': 'w-4 h-4 text-brand-teal rounded border-slate-300 focus:ring-teal-500 cursor-pointer'
            }),
            'order': forms.NumberInput(attrs={
                'class': 'w-16 p-2 border rounded-lg border-slate-300 text-xs text-center font-semibold',
                'min': 0
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'w-4 h-4 text-brand-teal rounded border-slate-300 focus:ring-teal-500 cursor-pointer'
            }),
        }

    def clean_file(self):
        file = self.cleaned_data.get('file')
        if file and hasattr(file, 'content_type'):
            validate_document_file(file)
        return file


SocialMediaFormSet = inlineformset_factory(
    SiteSetting,
    SocialMedia,
    form=SocialMediaForm,
    extra=1,
    can_delete=True
)

QuickLinkFormSet = inlineformset_factory(
    SiteSetting,
    QuickLink,
    form=QuickLinkForm,
    extra=1,
    can_delete=True
)


