#!/bin/bash
set -e

echo "=========================================================="
echo "      DEPLOYMENT OTOMATIS DJANGO - PYTHONANYWHERE        "
echo "=========================================================="

# 0. TARIK UPDATE TERBARU ATAU CLONE REPOSITORY
echo "=== 0. MENGECEK REPOSITORY GITHUB ==="
if [ -d "$HOME/projectdiginusimpact/.git" ]; then
  echo "Repository ditemukan. Menarik update terbaru..."
  cd "$HOME/projectdiginusimpact"
  git stash 2>/dev/null || true
  git checkout dev-anggitamaharani 2>/dev/null || true
  git pull origin dev-anggitamaharani
  cd "$HOME/projectdiginusimpact/projek-administrasipublic/administrasi_public"
elif [ ! -d "$HOME/projectdiginusimpact" ]; then
  echo "Repository belum ada. Melakukan git clone..."
  git clone -b dev-anggitamaharani https://github.com/rohimexc/projectdiginusimpact.git "$HOME/projectdiginusimpact"
  cd "$HOME/projectdiginusimpact/projek-administrasipublic/administrasi_public"
else
  cd "$HOME/projectdiginusimpact/projek-administrasipublic/administrasi_public"
fi

# PEMBERSIHAN UNTUK MENGHEMAT KUOTA DISK 512MB
echo "=== 1. BERSIHKAN FILE TIDAK PERLU UNTUK MENGHEMAT DISK ==="
rm -rf ~/.cache
rm -rf ~/projectdiginusimpact/belajarDJANGO
rm -rf ~/projectdiginusimpact/day-1companyprofile
rm -rf ~/projectdiginusimpact/projek-administrasipublic/env
rm -rf ~/projectdiginusimpact/projek-administrasipublic/venv
rm -rf ~/projectdiginusimpact/day-1companyprofile.zip

# DETEKSI / PEMBUATAN VIRTUAL ENVIRONMENT
if [ -d "$HOME/.virtualenvs/kas-env/bin" ]; then
  VENV_DIR="$HOME/.virtualenvs/kas-env"
elif [ -d "$HOME/.virtualenvs/myenv/bin" ]; then
  VENV_DIR="$HOME/.virtualenvs/myenv"
elif [ -n "$VIRTUAL_ENV" ]; then
  VENV_DIR="$VIRTUAL_ENV"
else
  echo "=== 2. MEMBUAT VIRTUAL ENVIRONMENT ==="
  python3 -m venv ~/.virtualenvs/myenv
  VENV_DIR="$HOME/.virtualenvs/myenv"
fi

echo "=== 3. MENGAKTIFKAN VIRTUAL ENVIRONMENT: $VENV_DIR ==="
source "$VENV_DIR/bin/activate"

echo "=== 4. INSTALL REQUIREMENTS (HEMAT DISK) ==="
pip install --no-cache-dir -r requirements.txt

echo "=== 5. COLLECTSTATIC & MIGRATE & SEED CMS ==="
python manage.py collectstatic --noinput
python manage.py migrate
python manage.py seed_cms_navbar 2>/dev/null || true
python manage.py seed_site_settings 2>/dev/null || true

# OTOMATIS KONFIGURASI WSGI & RELOAD WEB APP
WSGI_FILE="/var/www/${USER}_pythonanywhere_com_wsgi.py"
if [ -f "$WSGI_FILE" ]; then
  cat << 'EOF' > "$WSGI_FILE"
import os
import sys

# Path ke direktori yang berisi manage.py
path = os.path.expanduser('~/projectdiginusimpact/projek-administrasipublic/administrasi_public')
if path not in sys.path:
    sys.path.append(path)

os.environ['DJANGO_SETTINGS_MODULE'] = 'admin_public.settings'

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
EOF
  touch "$WSGI_FILE"
  echo "=== 6. WSGI CONFIG TERPASANG & WEB APP BERHASIL DIRELOAD ==="
fi

echo ""
echo "=========================================================="
echo "    SUKSES! APLIKASI WEB BERHASIL DI-DEPLOY!             "
echo "=========================================================="
echo "Detail Konfigurasi Tab 'Web' di PythonAnywhere:"
echo "1. Source code        : /home/$USER/projectdiginusimpact/projek-administrasipublic/administrasi_public"
echo "2. Working directory  : /home/$USER/projectdiginusimpact/projek-administrasipublic/administrasi_public"
echo "3. Virtualenv         : $VENV_DIR"
echo "4. Static files:"
echo "   - URL              : /static/"
echo "   - Directory        : /home/$USER/projectdiginusimpact/projek-administrasipublic/administrasi_public/staticfiles"
echo "5. Media files:"
echo "   - URL              : /media/"
echo "   - Directory        : /home/$USER/projectdiginusimpact/projek-administrasipublic/administrasi_public/media"
echo "=========================================================="
