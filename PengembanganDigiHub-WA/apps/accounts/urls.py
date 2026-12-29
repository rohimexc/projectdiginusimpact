from django.urls import path
from django.views.generic import RedirectView
from . import views

app_name = "accounts"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="devices:list", permanent=False), name="home"),
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("login/", views.login_view, name="login"),
    path("login/wa/", views.wa_otp_login_view, name="wa_login"),
    path("login/google/", views.google_login_view, name="google_login"),
    path("login/google/callback/", views.google_callback_view, name="google_callback"),
    path("captcha/", views.login_captcha_view, name="captcha"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),
    path("profile/", views.profile_view, name="profile"),
    path("users/", views.user_list_view, name="user_list"),
    path("users/<int:user_id>/edit/", views.user_edit_view, name="user_edit"),
]
