from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import AppConfigForm
from .models import AppConfig


@login_required
def config_view(request):
    """Halaman konfigurasi awal DigiPost AI."""
    config = AppConfig.get_solo()
    if request.method == 'POST':
        form = AppConfigForm(request.POST, request.FILES, instance=config)
        if form.is_valid():
            form.save()
            messages.success(request, 'Konfigurasi DigiPost AI berhasil disimpan.')
            return redirect('settings_app:config')
        messages.error(request, 'Periksa kembali kolom yang masih salah.')
    else:
        form = AppConfigForm(instance=config)

    return render(request, 'settings_app/config.html', {
        'form': form,
        'config': config,
    })
