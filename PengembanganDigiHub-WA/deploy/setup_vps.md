# Panduan Deploy Hostinger VPS KVM 2 (Ubuntu LTS)

Spesifikasi target: **Ubuntu 22.04/24.04 LTS**, 2 vCPU, 8 GB RAM, 100 GB NVMe.

## 1. Update Sistem & Firewall UFW
```bash
sudo apt update && sudo apt upgrade -y
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw --force enable
sudo ufw status
```
> Port `3001` (`wa_engine`) tidak dibuka ke publik karena hanya berkomunikasi lokal di `127.0.0.1`.

## 2. Install Paket Dasar (Python, PostgreSQL, Nginx, Node.js, PM2)
```bash
sudo apt install -y python3-pip python3-venv postgresql postgresql-contrib nginx certbot python3-certbot-nginx git curl
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
sudo npm install -g pm2
```

## 3. Buat Database PostgreSQL (`digihub_wa_db`)
*(Dipisahkan dari database `digipost_ai_db` agar isolasi tetap terjaga.)*
```bash
sudo -u postgres psql
```
Di dalam prompt `psql`:
```sql
CREATE DATABASE digihub_wa_db;
CREATE USER digihub_user WITH PASSWORD 'GANTI_PASSWORD_KUAT';
ALTER ROLE digihub_user SET client_encoding TO 'utf8';
ALTER ROLE digihub_user SET default_transaction_isolation TO 'read committed';
ALTER ROLE digihub_user SET timezone TO 'Asia/Makassar';
GRANT ALL PRIVILEGES ON DATABASE digihub_wa_db TO digihub_user;
\q
```

## 4. Clone Repository & Setup Environment
```bash
sudo mkdir -p /var/www/digihub-wa
sudo chown -R $USER:$USER /var/www/digihub-wa
cd /var/www/digihub-wa
git clone <URL_REPO_ANDA> .

python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

cp .env.example .env
nano .env
```
Pastikan isi `.env` produksi:
- `DEBUG=False`
- `SECRET_KEY=<string-acak-panjang>`
- `ALLOWED_HOSTS=hub.domain-diginus.com`
- `CSRF_TRUSTED_ORIGINS=https://hub.domain-diginus.com`
- `SESSION_COOKIE_SECURE=True`
- `CSRF_COOKIE_SECURE=True`
- `DB_ENGINE=postgres`, `DB_NAME=digihub_wa_db`, `DB_USER=digihub_user`, `DB_PASSWORD=...`
- `WA_ENGINE_SECRET=<secret-internal-sama-dengan-wa_engine>`

Jalankan migrasi & collectstatic:
```bash
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
```

Setup `wa_engine`:
```bash
cd /var/www/digihub-wa/wa_engine
cp .env.example .env
nano .env
npm install --production
```

## 5. Aktifkan Systemd (Gunicorn) & PM2 (WA Engine + Worker)
```bash
sudo cp /var/www/digihub-wa/deploy/gunicorn.service /etc/systemd/system/gunicorn-digihub.service
sudo systemctl daemon-reload
sudo systemctl enable --now gunicorn-digihub
sudo systemctl status gunicorn-digihub

cd /var/www/digihub-wa
pm2 start deploy/ecosystem.config.js
pm2 save
pm2 startup
```

## 6. Aktifkan Nginx & HTTPS Certbot
```bash
sudo cp /var/www/digihub-wa/deploy/nginx-digihub.conf /etc/nginx/sites-available/digihub-wa
sudo ln -s /etc/nginx/sites-available/digihub-wa /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx

sudo certbot --nginx -d hub.domain-diginus.com
```

## 7. Uji Akses & Cron Backup DB
```bash
chmod +x /var/www/digihub-wa/deploy/backup_db.sh
# Tambahkan ke crontab (sudo crontab -e):
# 0 2 * * * /var/www/digihub-wa/deploy/backup_db.sh
```
Akses `https://hub.domain-diginus.com` di browser dan pastikan ikon gembok HTTPS aktif.
