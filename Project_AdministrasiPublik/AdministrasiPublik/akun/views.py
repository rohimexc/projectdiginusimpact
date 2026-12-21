from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from .models import AuditLog, RiwayatLogin
from .security import get_client_ip, redact_sensitive_text, superuser_required

# Fungsi helper untuk mencatat audit log aktivitas
def catat_log(user, pesan):
    AuditLog.objects.create(user=user, aktivitas=redact_sensitive_text(pesan))

# Fungsi helper untuk mencatat riwayat login otomatis
def catat_riwayat_login(user, request):
    ip = get_client_ip(request)
    RiwayatLogin.objects.create(user=user, ip_address=ip)

# Halaman Manajemen User (sekaligus nampilin 20 riwayat login terakhir)
@superuser_required
def manajemen_user_view(request):
    users = User.objects.all().order_by('-date_joined')
    riwayat_login = RiwayatLogin.objects.all().order_by('-waktu_login')[:20]
    
    return render(request, 'landing/admin/manajemen_user.html', {
        'users': users,
        'riwayat_login': riwayat_login
    })

# Halaman Audit Log Aktivitas Admin
@superuser_required
def audit_log_view(request):
    from landing.models import AuditLog as LandingAuditLog
    logs = LandingAuditLog.objects.select_related('user').all().order_by('-waktu')
    riwayat_login = RiwayatLogin.objects.select_related('user').all().order_by('-waktu_login')[:30]
    return render(request, 'landing/admin/audit_log.html', {
        'logs': logs,
        'riwayat_login': riwayat_login,
    })