# Outline Slide Presentasi Akhir — DigiHub WA

Kerangka **11 Slide** padat dan siap dipindahkan ke Canva, PowerPoint, atau Google Slides.

---

### Slide 1 — Judul & Identitas
- **Judul**: **Pengembangan DigiHub WA**
- **Subjudul**: Platform WhatsApp Gateway Multi-Device & Otomasi Layanan Pelanggan Terintegrasi untuk Diginus
- **Penyaji**: Anggita — Proyek 01 (Terintegrasi dengan **DigiPost AI**)

### Slide 2 — Latar Belakang & Masalah
- **Masalah**: Pengelolaan CS & notifikasi WA masih manual, bergantung pada 1 perangkat, rawan *banned* saat broadcast, dan belum terhubung ke sistem konten internal (**DigiPost AI**).
- **Solusi**: Gateway WA multi-device terpusat dengan REST API standar, Webhook real-time, Auto-Reply, dan Broadcast terjadwal anti-ban.

### Slide 3 — Arsitektur Sistem
- **Diagram Alur**: User / DigiPost AI &harr; Nginx HTTPS &harr; Django 5.x + DRF + PostgreSQL (`digihub_wa_db`) &harr; Node.js `wa_engine` (`@whiskeysockets/baileys`) &harr; WhatsApp.
- **Server Target**: Hostinger VPS KVM 2 (Ubuntu LTS, Gunicorn, PM2, UFW port `22/80/443`).

### Slide 4 — Alur Fitur Inti (MVP)
1. **Multi-Device**: Koneksi QR Code & Pairing Code + Auto-Reconnect.
2. **Kontak & Template**: Segmentasi label, import/export CSV, variabel dinamis.
3. **Otomasi**: Auto-Reply keyword + Broadcast antrean anti-ban (typing simulation + random delay).
4. **Inbox Live Chat**: Pantau & balas pesan pelanggan dari satu dashboard.

### Slide 5 — Kontrak Integrasi dengan DigiPost AI
- **Outbound (`DigiPost AI -> DigiHub WA`)**: `POST /api/v1/messages/send` (`Authorization: Bearer <API_KEY>`), mendukung `text`, `image`, `file`/`document`.
- **Inbound (`DigiHub WA -> DigiPost AI`)**: Webhook `event: "message.received"` dengan tanda tangan **HMAC-SHA256** (`X-Digihub-Signature`).

### Slide 6 — Nilai Tambah: 12 Fitur Ramah Pengguna (+Poin Sertifikat)
| No | Fitur Nilai Tambah | Dampak bagi Pengguna |
| :-: | :--- | :--- |
| 1 | Checklist Onboarding User Baru | Memandu user baru 4 langkah hingga siap pakai |
| 2 | Copy-to-Clipboard 1 Klik (Mask/Reveal) | Salin API Key, Secret, Device ID, & kode tanpa typo |
| 3 | API Playground & Webhook Tester | Uji API & webhook langsung di browser tanpa Postman |
| 4 | Live Preview Bubble WhatsApp | Pratinjau pesan & gambar real-time sebelum kirim |
| 5 | Personalisasi Variabel Dinamis | Substitusi otomatis `{{nama}}`, `{{nomor}}`, `{{sapaan}}` |
| 6 | Import/Export CSV + Auto-Format Nomor | Ubah `08...` &rarr; `628...` & cegah duplikat otomatis |
| 7 | Kalkulator Estimasi & Skor Anti-Ban | Peringatan dini jika jeda broadcast terlalu cepat |
| 8 | Auto-Reply Simulator | Uji kata kunci di browser sebelum aktif ke pelanggan |
| 9 | Retry Pesan Gagal 1 Klik | Kirim ulang webhook/broadcast gagal tanpa input ulang |
| 10 | Countdown QR 60s & Auto-Refresh | Status koneksi update otomatis tiap 3 detik |
| 11 | Search Instan, Filter Label & Quick Reply | Balas chat pelanggan lebih cepat di Inbox |
| 12 | Progress Bar Kuota & Dark/Light Mode | Pantau kuota WITA + tema persisten `localStorage` |

### Slide 7 — Standar UI/UX Resmi Diginus
- **Tipografi**: `Plus Jakarta Sans` (UI) & `JetBrains Mono` (Token, ID, Nomor WA, JSON).
- **Tema**: Token warna resmi Diginus Light & Dark Mode (`diginus-theme.css`, tanpa hardcode warna).
- **Responsif**: Nyaman di HP (`375px`), Tablet (`768px`), dan Desktop (`1280px+`).

### Slide 8 — Keamanan & Isolasi Multi-Tenant
- Isolasi data ketat per akun (`User A` tidak bisa mengakses resource `User B`).
- Validasi password kuat (8 karakter, huruf besar, angka, simbol) + CSRF & `@login_required`.
- Seluruh secret lewat `.env`, signature **HMAC-SHA256** untuk webhook, dan `X-Internal-Secret` untuk komunikasi internal Node.js.

### Slide 9 — Kesiapan Produksi & Deployment VPS
- Konfigurasi siap pakai di `deploy/`: Nginx HTTPS (Certbot), systemd Gunicorn, PM2 (`wa_engine` + `run_broadcast_worker`), dan cron backup PostgreSQL harian (`backup_db.sh`).

### Slide 10 — Kendala & Solusi Selama Pengembangan
- *Contoh poin*: Menjaga stabilitas sesi WhatsApp multi-device &rarr; dipisahkan ke microservice Node.js (`wa_engine`) dengan auto-reconnect; mencegah blokir broadcast &rarr; antrean dengan jeda acak aman + simulasi *typing*.

### Slide 11 — Kesimpulan & Saran Pengembangan
- **Kesimpulan**: DigiHub WA siap digunakan sebagai gateway WhatsApp internal Diginus & terintegrasi penuh dengan DigiPost AI.
- **Pengembangan Berikutnya**: Integrasi balasan AI (LLM) pada toggle Auto-Reply AI dan analitik metrik pengiriman mingguan.
