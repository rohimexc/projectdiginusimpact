import re
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError
from .models import User


class LoginForm(AuthenticationForm):
    """Styled authentication form with Indonesian placeholders."""

    username = forms.CharField(
        label="Username",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Masukkan username Anda",
                "autocomplete": "username",
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Masukkan password",
                "autocomplete": "current-password",
            }
        ),
    )


class RegisterForm(UserCreationForm):
    """Client registration form with full name, WhatsApp number, and strong password."""

    first_name = forms.CharField(
        label="Nama Lengkap",
        max_length=120,
        required=True,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Nama Anda",
            }
        ),
    )
    email = forms.EmailField(
        label="Email",
        required=True,
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "placeholder": "nama@perusahaan.com",
            }
        ),
    )
    company_name = forms.CharField(
        label="Nomor WhatsApp",
        max_length=120,
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control mono",
                "placeholder": "081234567890",
            }
        ),
    )

    class Meta:
        model = User
        fields = ("first_name", "username", "email", "company_name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Username"
        self.fields["username"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Pilih username unik"}
        )
        self.fields["password1"].label = "Password"
        self.fields["password1"].help_text = None
        self.fields["password1"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Minimal 8 karakter"}
        )
        self.fields["password2"].label = "Konfirmasi Password"
        self.fields["password2"].help_text = "Masukkan password yang sama untuk verifikasi."
        self.fields["password2"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Ulangi password"}
        )

    def clean_password1(self):
        password = self.cleaned_data.get("password1", "")
        errors = []
        if len(password) < 8:
            errors.append("Password minimal harus 8 karakter.")
        if not re.search(r"[A-Z]", password):
            errors.append("Password harus mengandung minimal 1 huruf besar.")
        if not re.search(r"[0-9]", password):
            errors.append("Password harus mengandung minimal 1 angka.")
        if not re.search(r"[^A-Za-z0-9]", password):
            errors.append("Password harus mengandung minimal 1 simbol (contoh: ! , . +).")
        if errors:
            raise ValidationError(errors)
        return password


class ProfileUpdateForm(forms.ModelForm):
    """Allow users to update their own basic profile details."""

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "company_name")
        labels = {
            "first_name": "Nama Depan",
            "last_name": "Nama Belakang",
            "email": "Email",
            "company_name": "Nama Bisnis / Divisi",
        }
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "company_name": forms.TextInput(attrs={"class": "form-control"}),
        }


class AdminUserQuotaForm(forms.ModelForm):
    """Admin form to manage user role, device limit, daily quota, and status."""

    class Meta:
        model = User
        fields = (
            "role",
            "company_name",
            "max_devices",
            "daily_message_quota",
            "is_account_active",
        )
        labels = {
            "role": "Peran Akun",
            "company_name": "Nama Bisnis / Divisi",
            "max_devices": "Maksimal Perangkat WA",
            "daily_message_quota": "Kuota Pesan Harian",
            "is_account_active": "Akun Gateway Aktif",
        }
        widgets = {
            "role": forms.Select(attrs={"class": "form-select"}),
            "company_name": forms.TextInput(attrs={"class": "form-control"}),
            "max_devices": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "daily_message_quota": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "is_account_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
