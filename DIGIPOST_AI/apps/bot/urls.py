from django.urls import path
from . import views

app_name = 'bot'

urlpatterns = [
    path('webhook/digihub/', views.digihub_webhook, name='digihub_webhook'),
]
