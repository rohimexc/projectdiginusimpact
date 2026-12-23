# DigiPost AI

Asisten Manajemen Konten Instagram Otomatis Berbasis Kecerdasan Buatan dan Bot WhatsApp untuk **Diginus**.

## Fitur Utama
- **Riset Ide Konten Harian Otomatis**: Mengambil tren/berita terbaru (RSS / Google Trends / AI) dan mengirim 3–5 ide konten ke WhatsApp admin setiap pagi.
- **Multi-Provider AI**: Mendukung **OpenAI (ChatGPT)** dan **Google Gemini** yang bisa diganti lewat halaman web config atau perintah bot WA.
- **Desain Visual & Caption Otomatis**: Menggabungkan gambar/background AI dengan template brand Diginus (Pillow) serta menghasilkan caption + hashtag.
- **Revisi via Chat (Human-in-the-Loop)**: Admin dapat membalas preview untuk meminta revisi sebelum melakukan **Approve**.
- **Penjadwalan & Auto-Upload Instagram**: Menjadwalkan jam tayang dan mengunggah otomatis ke akun Instagram Business/Creator via Instagram Graph API.
- **Integrasi Satu Pintu DigiHub WA**: Semua pesan masuk dan keluar melalui REST API & Webhook DigiHub WA.

## Instalasi Lokal
1. Buat virtual environment & install dependencies:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Salin `.env.example` menjadi `.env` dan sesuaikan isinya:
   ```bash
   copy .env.example .env
   ```
3. Jalankan migrasi database & buat superuser (untuk login halaman config):
   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   ```
4. Jalankan server lokal:
   ```bash
   python manage.py runserver
   ```
   Buka `http://127.0.0.1:8000/` untuk mengakses halaman konfigurasi minimal.

## Setup Integrasi
- **Meta Developer App (Instagram Graph API)**: Buat App tipe Business, hubungkan ke Facebook Page yang tertaut dengan akun Instagram Business/Creator, lalu masukkan `IG_ACCESS_TOKEN` dan `IG_BUSINESS_ACCOUNT_ID` di `.env` atau halaman config.
- **DigiHub WA**: Pastikan `DIGIHUB_API_BASE_URL`, `DIGIHUB_API_KEY`, `DIGIHUB_DEVICE_ID`, dan `DIGIHUB_WEBHOOK_SECRET` sesuai dengan konfigurasi DigiHub WA. Endpoint webhook DigiPost AI: `POST /api/v1/webhook/digihub/`.
- **Scheduler Harian**: Jalankan `python manage.py run_scheduler` (atau gunakan cron di VPS untuk memanggil `python manage.py run_daily_research` dan `python manage.py publish_scheduled`).
