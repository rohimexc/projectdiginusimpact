# Panduan Pengguna DigiHub WA

Panduan singkat penggunaan **DigiHub WA** untuk tim operasional, mentor, dan pelaku UMKM.

---

## 1. Daftar & Masuk ke Dashboard
1. Buka halaman utama aplikasi &rarr; klik **Daftar Akun Client** (atau masuk menggunakan akun yang diberikan Admin).
2. Saat membuat password, pastikan memenuhi 4 indikator hijau: **minimal 8 karakter**, **huruf besar**, **angka**, dan **simbol** (contoh: `! , . +`).
3. Di **Dashboard**, ikuti **Checklist Mulai Cepat** dan pantau penggunaan kuota pesan harian Anda (direset otomatis pukul **00:00 WITA**).
4. Gunakan tombol **Dark / Light** di pojok kanan atas untuk menyesuaikan tampilan tema.

---

## 2. Menghubungkan Nomor WhatsApp
1. Buka menu **Perangkat WA** &rarr; isi *Nama Perangkat* dan *Device ID* (contoh: `diginus-bot-01`).
2. Klik **Tambah & Hubungkan**.
3. Pilih salah satu metode:
   - **Scan QR Code**: Klik *Buat / Muat Ulang QR Code*, lalu scan dari WhatsApp di HP (**Perangkat Tertaut &rarr; Tautkan Perangkat**) sebelum hitungan mundur 60 detik habis.
   - **Pairing Code**: Buka tab *Pairing Code*, masukkan nomor `628...`, lalu masukkan kode 8 digit di WhatsApp HP Anda.
4. Status akan otomatis berubah menjadi **Terhubung** dalam beberapa detik.

---

## 3. Mengelola Kontak, Label & Template Pesan
1. Buka menu **Kontak & Template**.
2. **Import CSV**: Klik **Download Template CSV**, isi daftar kontak (format `08...` otomatis diubah menjadi `628...`), lalu unggah di form *Import Kontak CSV*.
3. **Label / Segmen**: Buat label (mis. `VIP`, `Reseller`) untuk mengelompokkan target broadcast.
4. **Template Pesan**: Buat template dengan variabel `{{nama}}`, `{{nomor}}`, `{{sapaan}}` sambil melihat **Live Preview Bubble WhatsApp** di sebelah kanan.

---

## 4. Membuat Auto-Reply Keyword & Simulasi
1. Buka menu **Auto-Reply**.
2. Pilih perangkat WA, isi kata kunci (mis. `harga`), pilih tipe pencocokan (*Contains* atau *Exact Match*), lalu tulis pesan balasannya.
3. Gunakan **Simulator Auto-Reply** di sebelah kanan untuk menguji pesan pelanggan sebelum aturan dipakai langsung.

---

## 5. Menjadwalkan Broadcast Anti-Ban
1. Buka menu **Broadcast**.
2. Pilih perangkat pengirim, segmen label target, jadwal kirim, dan atur jeda acak (disarankan **5–15 detik**).
3. Perhatikan **Kalkulator Estimasi & Skor Aman Anti-Ban** dan **Live Preview Bubble WA** sebelum klik **Jadwalkan Broadcast**.
4. Di halaman laporan campaign, Anda bisa memantau status (`Menunggu`, `Terkirim`, `Gagal`) dan menekan **Kirim Ulang Pesan Gagal** bila ada nomor yang gagal terkirim.

---

## 6. Membalas Chat di Inbox Live Chat
1. Buka menu **Inbox Live Chat**.
2. Gunakan kolom pencarian nama/nomor atau filter label di panel kiri.
3. Klik salah satu percakapan, pilih tombol **Quick Reply** untuk mengisi balasan cepat dari template, lalu klik **Kirim Balasan**.

---

## 7. Uji API Playground & Webhook DigiPost AI
1. Buka menu **API & Webhook**.
2. Salin **API Key** dan **Webhook Secret** dengan tombol **Salin** (1 klik).
3. Gunakan tab **API Playground** untuk menguji pengiriman pesan langsung dari browser, atau tab **Webhook Tester & Dokumentasi** untuk menguji pengiriman payload dummy ke URL DigiPost AI Anda.
