# DigiHub WA — Platform WhatsApp Gateway Multi-Device & Otomasi Layanan Pelanggan

Proyek akhir magang resmi **Diginus**: platform WhatsApp Gateway multi-device, auto-reply keyword, broadcast terjadwal anti-ban, inbox live chat, serta REST API & Webhook yang terintegrasi langsung dengan **DigiPost AI**.

---

## 1. Arsitektur & Tech Stack

- **Backend & Web**: Python, Django 5.1+, Django REST Framework (DRF)
- **Frontend**: Django Templates (HTML/CSS/JS Vanilla) + Token Warna Resmi Diginus (`static/css/diginus-theme.css`, Light & Dark Mode) + Font Awesome 6.7.2
- **WA Engine**: Microservice Node.js (`wa_engine/`) berbasis Express + `@whiskeysockets/baileys` (QR Code, Pairing Code, Auto-Reconnect, Typing Simulation)
- **Database**: SQLite (Development lokal) & PostgreSQL `digihub_wa_db` (VPS Produksi)
- **Queue / Worker**: `python manage.py run_broadcast_worker` + `django-q2`
- **Target Produksi**: Hostinger VPS KVM 2 (Ubuntu LTS, Nginx + Certbot HTTPS, Gunicorn, PM2, UFW port `22/80/443`)

---

## 2. Cara Setup Lokal (2 Terminal)

### Prasyarat
- Python 3.11+
- Node.js 20 LTS+

### Langkah Instalasi
```bash
# 1. Buat virtual environment & install dependensi Django
python -m venv venv
# Windows: .\venv\Scripts\activate  |  Linux/Mac: source venv/bin/activate
pip install -r requirements.txt

# 2. Siapkan environment & database lokal
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser

# 3. Install dependensi WA Engine (Node.js)
cd wa_engine
cp .env.example .env
npm install
cd ..
```

### Menjalankan Aplikasi (2 Terminal)
- **Terminal 1 — Django Web & API**:
  ```bash
  python manage.py runserver 127.0.0.1:8000
  ```
- **Terminal 2 — Microservice WA Engine**:
  ```bash
  cd wa_engine
  npm start
  ```
- *(Opsional)* **Terminal 3 — Worker Broadcast Terjadwal**:
  ```bash
  python manage.py run_broadcast_worker
  ```

---

## 3. Daftar Environment Variables Wajib

| Variabel | Lokasi | Keterangan |
| :--- | :--- | :--- |
| `SECRET_KEY` | `.env` | Kunci rahasia Django (wajib acak & panjang di VPS) |
| `DEBUG` | `.env` | `True` untuk lokal, wajib `False` di VPS |
| `ALLOWED_HOSTS` | `.env` | Domain/IP yang diizinkan (mis. `hub.domain-diginus.com`) |
| `CSRF_TRUSTED_ORIGINS` | `.env` | Origin HTTPS (mis. `https://hub.domain-diginus.com`) |
| `DB_ENGINE` | `.env` | `sqlite` (lokal) atau `postgres` (VPS) |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | `.env` | Kredensial PostgreSQL `digihub_wa_db` |
| `WA_ENGINE_URL` | `.env` | URL internal Node.js (`http://127.0.0.1:3001`) |
| `WA_ENGINE_SECRET` | `.env` & `wa_engine/.env` | Secret internal komunikasi Django &harr; Node.js |

---

## 4. Kontrak REST API & Webhook (Tim DigiPost AI)

### A. Kirim Pesan (DigiPost AI &rarr; DigiHub WA)
- **Endpoint**: `POST /api/v1/messages/send`
- **Header**: `Authorization: Bearer <API_KEY>`
- **Tipe didukung**: `text`, `image`, `file`, `document`

| Field | Tipe | Wajib | Keterangan |
| :--- | :--- | :--- | :--- |
| `device_id` | `string` | Ya | ID perangkat milik akun (mis. `diginus-bot-01`) |
| `to` | `string` | Ya | Nomor tujuan format `628...` |
| `type` | `string` | Ya | `text` / `image` / `file` / `document` |
| `message` | `string` | Ya (untuk `text`) | Isi pesan atau caption media |
| `media_url` | `string` | Ya (non-`text`) | URL publik gambar atau dokumen |

**Contoh Request:**
```json
{
  "device_id": "diginus-bot-01",
  "to": "6281234567890",
  "type": "image",
  "message": "Preview konten #1 siap dicek. Balas REVISI atau APPROVE.",
  "media_url": "https://post.domain-diginus.com/media/draft/post_101.png"
}
```

**Contoh Response (`200 OK`):**
```json
{
  "ok": true,
  "message_id": "3EB0A1B2C3D4",
  "device_id": "diginus-bot-01",
  "to": "6281234567890",
  "type": "image",
  "status": "sent"
}
```

### B. Webhook Pesan Masuk (DigiHub WA &rarr; DigiPost AI)
- **Method**: `POST <WEBHOOK_URL_DIGIPOST>`
- **Header**: `X-Digihub-Signature: <HMAC_SHA256_HEX>`

**Contoh Payload:**
```json
{
  "event": "message.received",
  "device_id": "diginus-bot-01",
  "from": "6281234567890",
  "message_id": "WA_MSG_9921",
  "type": "text",
  "text": "Revisi caption dibuat lebih santai dan singkat",
  "timestamp": "2026-12-22T09:15:00+08:00"
}
```

**Verifikasi HMAC-SHA256 di sisi DigiPost AI (Python):**
```python
import hmac, hashlib

expected = hmac.new(
    WEBHOOK_SECRET.encode("utf-8"),
    request.body,
    hashlib.sha256,
).hexdigest()
is_valid = hmac.compare_digest(expected, request.headers.get("X-Digihub-Signature", ""))
```

---

## 5. Deployment VPS Produksi

Seluruh file konfigurasi Nginx, Gunicorn, PM2, Backup DB, dan panduan step-by-step tersedia di folder `deploy/`:
- [`deploy/setup_vps.md`](deploy/setup_vps.md)
- [`deploy/nginx-digihub.conf`](deploy/nginx-digihub.conf)
- [`deploy/gunicorn.service`](deploy/gunicorn.service)
- [`deploy/ecosystem.config.js`](deploy/ecosystem.config.js)
- [`deploy/backup_db.sh`](deploy/backup_db.sh)

---

## 6. Nilai Tambah: 12 Fitur Ramah Pengguna (+Poin Sertifikat Magang)

| No | Fitur Ramah Pengguna | Lokasi / Modul | Manfaat Utama |
| :-: | :--- | :--- | :--- |
| 1 | **Checklist Onboarding User Baru** | Dashboard (`accounts`) | Memandu pengguna baru 4 langkah hingga siap pakai secara otomatis |
| 2 | **Copy-to-Clipboard 1 Klik (Mask/Reveal)** | `devices` & `api` | Salin Device ID, API Key, Webhook Secret, & contoh kode tanpa salah ketik |
| 3 | **API Playground & Webhook Tester di Browser** | `api` (`/api-webhook/`) | Uji kirim pesan & payload dummy webhook langsung tanpa Postman |
| 4 | **Live Preview Bubble WhatsApp** | `contacts` & `messaging` | Pratinjau tampilan pesan, gambar, dan variabel secara real-time |
| 5 | **Personalisasi Variabel Dinamis** | `contacts` & `messaging` | Substitusi otomatis `{{nama}}`, `{{nomor}}`, dan `{{sapaan}}` |
| 6 | **Import & Export CSV + Auto-Format Nomor** | `contacts` (`/contacts/`) | Download template CSV, ubah `08...` &rarr; `628...`, dan deteksi duplikat |
| 7 | **Kalkulator Estimasi & Skor Aman Anti-Ban** | `messaging` (`/messaging/broadcast/`) | Hitung estimasi durasi & beri peringatan jika jeda terlalu cepat |
| 8 | **Auto-Reply Simulator** | `messaging` (`/messaging/autoreply/`) | Uji kecocokan kata kunci di browser sebelum diaktifkan ke pelanggan |
| 9 | **Retry Pesan Gagal 1 Klik** | `api` & `messaging` | Kirim ulang log webhook atau penerima broadcast yang gagal dengan 1 klik |
| 10 | **Countdown QR Code 60s & Auto-Refresh Status** | `devices` (`/devices/<id>/connect/`) | Timer kedaluwarsa QR & polling status otomatis setiap 3 detik |
| 11 | **Search Instan, Filter Label & Quick Reply** | `messaging` (`/messaging/inbox/`) | Cari percakapan cepat & balas 1 klik memakai template tersimpan |
| 12 | **Progress Bar Kuota Harian & Dark/Light Mode** | `accounts` & `base.html` | Pantau kuota WITA dengan notifikasi ramah + tema persisten `localStorage` |
