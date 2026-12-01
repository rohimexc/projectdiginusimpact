# Panduan Singkat Penggunaan CMS (Dynamic Menu & Page Management) untuk Admin

Fitur **CMS (Content Management System)** memungkinkan Admin mengatur seluruh struktur menu navigasi navbar beserta halaman dan dokumennya secara langsung melalui **Admin Portal** (`/dashboard/cms/menus/` dan `/dashboard/cms/pages/`) maupun **Django Admin** (`/admin/cms/`) tanpa perlu mengubah source code atau melakukan deploy ulang.

---

## 1. Mengelola Halaman Dinamis (`CMS & Pengaturan → Halaman Dinamis`)

Masuk ke **Dashboard Admin → Menu Sidebar: CMS & Pengaturan → Halaman Dinamis → Buat Halaman Baru**.

### Langkah Pengisian:
1. **Judul Halaman (`title`) & Slug URL (`slug`)**:
   - Slug akan terisi otomatis berdasarkan judul (contoh: `panduan-akademik`), dan halaman dapat diakses melalui rute `/page/<slug>/`.
   - Slug sistem tertentu (`admin`, `dashboard`, `login`, `logout`, `register`, `api`, `media`, `static`, `page`, `cms`) dilindungi dan tidak dapat digunakan.
2. **Status Publikasi (`status`)**:
   - **Draft**: Halaman belum dipublikasikan. Pengunjung umum tidak dapat mengaksesnya (mendapat 404) dan menu terkait disembunyikan.
   - **Published**: Halaman aktif dan dapat diakses seluruh pengunjung.
3. **Jenis Konten (`content_type`)** *(Form admin otomatis menyesuaikan field yang tampil)*:
   - **HTML Content (CKEditor 5)**: Mengisi artikel/konten menggunakan editor visual (`html_content`), subjudul (`meta_description`), dan banner opsional (`banner_image`).
   - **PDF Preview**: Mengunggah file `.pdf` (maks. 20 MB) agar langsung tampil pada Document Viewer di website (lengkap dengan zoom & tombol unduh).
   - **External Link**: Mengarahkan pengunjung ke website luar (wajib diawali `http://` atau `https://`).
   - **Internal Link**: Mengarahkan pengunjung ke halaman internal website (wajib diawali `/`, misal `/berita/` atau `/dosen/`).
   - **File Download**: Mengunggah berkas (`.pdf`, `.doc/.docx`, `.xls/.xlsx`, `.ppt/.pptx`, `.zip/.rar`, `.csv`, `.txt`, atau gambar, maks. 25 MB) agar langsung terunduh saat menu diklik.
   - **Dropdown Only**: Digunakan khusus untuk menu induk yang hanya berfungsi membuka submenu dropdown tanpa membuka halaman sendiri.

### Preview Sebelum Publikasi:
- Simpan halaman dengan status **Draft**, lalu klik tombol **`👁️ Preview`** pada daftar tabel atau tombol **`👁️ Buka Pratinjau Sebelum Publish`** di dalam formulir edit halaman.
- URL pratinjau (`/page/<slug>/?preview=1`) hanya dapat diakses oleh Admin/Staf yang sedang login.

---

## 2. Mengelola Menu Navbar (`CMS & Pengaturan → Menu Navigasi`)

Masuk ke **Dashboard Admin → Menu Sidebar: CMS & Pengaturan → Menu Navigasi**.

### Langkah Pengisian:
1. **Nama / Label Menu (`title`)**: Teks yang tampil pada navbar.
2. **Induk Menu (`parent`)**:
   - Kosongkan jika menu berada di baris utama (Level 1).
   - Pilih menu induk untuk membuat submenu dropdown (mendukung **submenu bertingkat** Level 2, Level 3, dan seterusnya).
   - Sistem otomatis mencegah *circular parent* (menu tidak bisa memilih dirinya sendiri atau anak/cucunya sebagai induk).
3. **Target Konten & Tautan**:
   - Hubungkan ke **Halaman Terkait (CMS Page)**, **ATAU** isi **Custom URL** (`url_override`) jika ingin mengarahkan langsung ke rute tertentu (misal `/` atau `https://...`).
   - Pilih **Target Tautan**: `_self` (tab yang sama) atau `_blank` (tab baru).
4. **Status Aktif (`is_active`)**: Hapus centang jika ingin menyembunyikan menu sementara tanpa menghapusnya.
5. **Icon FontAwesome (`icon_class`)**: Opsional untuk submenu/mobile drawer (contoh: `fas fa-book`, `fas fa-university`).

### Mengatur Urutan Menu (Drag & Drop):
- Pada daftar **Daftar Menu Navigasi**, seret ikon **`☰`** (atau baris tabel) ke atas/bawah untuk mengubah posisi menu.
- Perubahan urutan otomatis tersimpan ke database secara realtime tanpa perlu klik Save.
- Perubahan navbar langsung tampil pada desktop, tablet, dan mobile (hamburger drawer).
