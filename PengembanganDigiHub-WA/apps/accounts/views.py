from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import AdminUserQuotaForm, LoginForm, ProfileUpdateForm, RegisterForm
from .models import User
from .services import (
    get_onboarding_checklist,
    get_quota_summary,
    register_client_account,
    update_user_quota_and_role,
)


def login_view(request):
    """Authenticate user and redirect to dashboard."""
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = form.get_user()
            if not user.is_account_active:
                messages.error(
                    request,
                    "Akun Anda sedang dinonaktifkan oleh Admin. Silakan hubungi tim Diginus.",
                )
            else:
                login(request, user)
                messages.success(request, f"Selamat datang kembali, {user.username}!")
                return redirect("accounts:dashboard")
        else:
            messages.error(request, "Username atau password tidak sesuai.")

    return render(request, "accounts/login.html", {"form": form})


def register_view(request):
    """Register a new Client account with default multi-tenant quota."""
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        register_client_account(user, company_name=form.cleaned_data.get("company_name", ""))
        login(request, user)
        messages.success(
            request,
            "Akun berhasil dibuat! Ikuti checklist onboarding untuk mulai menggunakan DigiHub WA.",
        )
        return redirect("accounts:dashboard")

    return render(request, "accounts/register.html", {"form": form})


@require_POST
@login_required
def logout_view(request):
    """Log out the current user via POST for CSRF safety."""
    logout(request)
    messages.success(request, "Anda telah keluar dari DigiHub WA.")
    return redirect("accounts:login")


@login_required
def dashboard_view(request):
    """Main dashboard showing hero summary, KPI cards, onboarding checklist, and quota bar."""
    quota = get_quota_summary(request.user)
    onboarding = get_onboarding_checklist(request.user)

    device_count = request.user.wa_devices.count() if hasattr(request.user, "wa_devices") else 0
    pending_queue = 0
    outbound_count = 0
    inbound_count = 0

    if hasattr(request.user, "api_logs"):
        outbound_count = request.user.api_logs.filter(direction="outbound", status="success").count()
        inbound_count = request.user.api_logs.filter(direction="inbound").count()

    if hasattr(request.user, "broadcast_campaigns"):
        from apps.messaging.models import BroadcastRecipient

        pending_queue = BroadcastRecipient.objects.filter(
            campaign__user=request.user,
            status=BroadcastRecipient.Status.PENDING,
        ).count()

    return render(
        request,
        "accounts/dashboard.html",
        {
            "page_title": "Dashboard",
            "quota": quota,
            "onboarding": onboarding,
            "device_count": device_count,
            "pending_queue": pending_queue,
            "outbound_count": outbound_count,
            "inbound_count": inbound_count,
        },
    )


@login_required
def profile_view(request):
    """Allow authenticated user to view quota details and update profile info."""
    form = ProfileUpdateForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profil akun berhasil diperbarui.")
        return redirect("accounts:profile")

    return render(
        request,
        "accounts/profile.html",
        {
            "page_title": "Profil & Kuota",
            "form": form,
            "quota": get_quota_summary(request.user),
        },
    )


@login_required
def user_list_view(request):
    """Admin-only view to list all registered accounts and their quotas."""
    if not request.user.is_admin_role:
        messages.error(request, "Anda tidak memiliki izin untuk mengakses halaman manajemen pengguna.")
        return redirect("accounts:dashboard")

    users = User.objects.all().order_by("-date_joined")
    return render(
        request,
        "accounts/user_list.html",
        {
            "page_title": "Kelola Pengguna",
            "users": users,
        },
    )


@login_required
def user_edit_view(request, user_id: int):
    """Admin-only view to update a user's role, device limit, daily quota, and status."""
    if not request.user.is_admin_role:
        messages.error(request, "Anda tidak memiliki izin untuk mengubah kuota pengguna.")
        return redirect("accounts:dashboard")

    target_user = get_object_or_404(User, pk=user_id)
    form = AdminUserQuotaForm(request.POST or None, instance=target_user)
    if request.method == "POST" and form.is_valid():
        update_user_quota_and_role(target_user, form.cleaned_data)
        messages.success(
            request,
            f"Pengaturan kuota & peran untuk {target_user.username} berhasil disimpan.",
        )
        return redirect("accounts:user_list")

    return render(
        request,
        "accounts/user_edit.html",
        {
            "page_title": f"Edit Pengguna — {target_user.username}",
            "target_user": target_user,
            "form": form,
        },
    )
