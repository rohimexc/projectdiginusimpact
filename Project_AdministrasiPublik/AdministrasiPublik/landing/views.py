from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.http import JsonResponse, HttpResponseBadRequest
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, permission_required
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import ensure_csrf_cookie
from django.contrib import messages
from django.contrib.auth.models import User, Group
from .models import (
    Sambutan, Galeri, Berita, Akademik, TenagaPendidik, Akreditasi, Kontak, AuditLog, Dosen,
    TentangPage, VisiMisiTujuan, MisiItem, TujuanItem,
    AkademikPage, DokumenAkademik, LikeBerita, KomentarBerita, Hero, EventTerdekat
)
from django.db.models import Q, F
from .forms import (
    BeritaForm, LoginForm, TenagaPendidikForm, AdminUserCreateForm, AdminUserUpdateForm, 
    CustomAuthenticationForm, DosenForm, TentangPageForm,
    VisiMisiTujuanForm, MisiItemForm, TujuanItemForm,
    AkademikPageForm, DokumenAkademikForm, GaleriForm, HeroForm, EventTerdekatForm
)
from django.core.paginator import Paginator
from akun.views import catat_riwayat_login
from akun.models import RiwayatLogin, UserProfile
from akun.security import (
    staff_admin_required, superuser_required, safe_next_url,
    is_login_rate_limited, record_failed_login, clear_login_rate_limit,
    log_security_event, redact_sensitive_text, get_client_ip as safe_client_ip
)
from akun.mfa import is_mfa_enforced
from cms.gemini_service import auto_translate_instance
from django.utils import timezone
from datetime import datetime, timedelta

def index(request):
    berita_list = Berita.objects.all().order_by('-post_date')[:12] # Ambil berita terbaru untuk carousel slider
    galeri_list = Galeri.objects.all().order_by('urutan', '-tanggal', '-id')
    hero = Hero.objects.filter(is_active=True).first()
    if hero and hero.deskripsi:
        hero.deskripsi = hero.deskripsi.replace('\\n', '\n')
    akademik_list = Akademik.objects.all()
    staf_list = TenagaPendidik.objects.all()
    akreditasi = Akreditasi.objects.first()
    kontak = Kontak.objects.first()
    sambutan = Sambutan.objects.first()
    event_list = EventTerdekat.objects.filter(is_active=True).order_by('urutan', 'tanggal_event', 'id')

    context = {
        'berita_list': berita_list,
        'galeri_list': galeri_list,
        'event_list': event_list,
        'hero': hero,
        'akademik_list': akademik_list,
        'staf_list': staf_list,
        'akreditasi': akreditasi,
        'kontak': kontak,
        'sambutan': sambutan,
    }
    return render(request, 'landing/index.html', context)

def tentang(request):
    sambutan = Sambutan.objects.last()
    return render(request, 'landing/tentang.html', {'sambutan': sambutan})

def akademik(request):
    first_page = AkademikPage.objects.filter(is_active=True).first()
    if first_page:
        return redirect('landing:detail_akademik', slug=first_page.slug)
    return redirect('landing:landing_home')

# 1. Halaman Daftar Berita (DENGAN SEARCH, FILTER RENTANG TANGGAL, QUICK RANGE, & SORTING)
def berita_list_view(request):
    berita_list = Berita.objects.all()

    # Parameter filter
    query = request.GET.get('q', '').strip()
    tgl_mulai = request.GET.get('tgl_mulai', '').strip()
    tgl_selesai = request.GET.get('tgl_selesai', '').strip()
    rentang = request.GET.get('rentang', 'semua').strip()
    urutan = request.GET.get('urutan', 'terbaru').strip()

    filter_aktif = False
    filter_label = ""

    # 1. Filter Pencarian Teks
    if query:
        berita_list = berita_list.filter(Q(judul__icontains=query) | Q(konten__icontains=query))
        filter_aktif = True

    # 2. Filter Rentang Tanggal Manual (DARI - SAMPAI)
    if tgl_mulai and tgl_selesai:
        try:
            berita_list = berita_list.filter(post_date__date__range=[tgl_mulai, tgl_selesai])
            filter_aktif = True
            # Format tampilan dd/mm/yyyy - dd/mm/yyyy
            d1 = datetime.strptime(tgl_mulai, "%Y-%m-%d").strftime("%d/%m/%Y")
            d2 = datetime.strptime(tgl_selesai, "%Y-%m-%d").strftime("%d/%m/%Y")
            filter_label = f"{d1} - {d2}"
        except Exception:
            pass
    elif tgl_mulai:
        try:
            berita_list = berita_list.filter(post_date__date__gte=tgl_mulai)
            filter_aktif = True
            d1 = datetime.strptime(tgl_mulai, "%Y-%m-%d").strftime("%d/%m/%Y")
            filter_label = f"Mulai {d1}"
        except Exception:
            pass
    elif tgl_selesai:
        try:
            berita_list = berita_list.filter(post_date__date__lte=tgl_selesai)
            filter_aktif = True
            d2 = datetime.strptime(tgl_selesai, "%Y-%m-%d").strftime("%d/%m/%Y")
            filter_label = f"Sampai {d2}"
        except Exception:
            pass
    # 3. Filter Rentang Cepat (Jika tidak mengisi tanggal manual)
    elif rentang == '7hari':
        batas = timezone.now() - timedelta(days=7)
        berita_list = berita_list.filter(post_date__gte=batas)
        filter_aktif = True
        filter_label = "7 Hari Terakhir"
    elif rentang == 'bulan_ini':
        now = timezone.localdate()
        berita_list = berita_list.filter(post_date__year=now.year, post_date__month=now.month)
        filter_aktif = True
        filter_label = "Bulan Ini"
    elif rentang == 'tahun_ini':
        now = timezone.localdate()
        berita_list = berita_list.filter(post_date__year=now.year)
        filter_aktif = True
        filter_label = "Tahun Ini"

    # 4. Pengurutan
    if urutan == 'terlama':
        berita_list = berita_list.order_by('post_date')
    else:
        berita_list = berita_list.order_by('-post_date')

    context = {
        'berita_list': berita_list,
        'query': query,
        'tgl_mulai': tgl_mulai,
        'tgl_selesai': tgl_selesai,
        'rentang': rentang,
        'urutan': urutan,
        'filter_aktif': filter_aktif,
        'filter_label': filter_label,
    }
    return render(request, 'landing/berita/berita_list.html', context)

# 2. Halaman Detail (Single Berita saat "Baca Selengkapnya" diklik)
@ensure_csrf_cookie
def berita_detail_view(request, slug):
    berita = get_object_or_404(Berita, slug=slug)

    # Pastikan session aktif untuk pengunjung
    if not request.session.session_key:
        request.session.save()
    session_key = request.session.session_key

    # 1. Fitur View Otomatis bertambah saat membuka berita
    view_session_key = f'viewed_berita_{berita.id}'
    if not request.session.get(view_session_key, False):
        Berita.objects.filter(pk=berita.pk).update(views_count=F('views_count') + 1)
        berita.refresh_from_db(fields=['views_count'])
        request.session[view_session_key] = True

    # 2. Cek status like pengunjung saat ini
    user_has_liked = LikeBerita.objects.filter(berita=berita, session_key=session_key).exists()

    # 3. Fallback form kirim komentar (POST standar - wajib login)
    if request.method == 'POST' and 'kirim_komentar' in request.POST:
        if not request.user.is_authenticated:
            messages.error(request, "Silakan masuk atau buat akun terlebih dahulu untuk berkomentar!")
            return redirect(f"{reverse('landing:login')}?next={reverse('landing:berita_detail', args=[berita.slug])}#komentar-section")

        isi = request.POST.get('isi', '').strip()
        if isi:
            nama_user = request.user.get_full_name() or request.user.username
            KomentarBerita.objects.create(
                berita=berita,
                user=request.user,
                nama=nama_user,
                email=request.user.email if request.user.email else None,
                isi=isi
            )
            messages.success(request, "Terima kasih! Komentar Anda berhasil dikirim.")
            return redirect(f"{reverse('landing:berita_detail', args=[berita.slug])}#komentar-section")
        else:
            messages.error(request, "Isi komentar wajib diisi!")

    komentar_list = berita.komentar_list.filter(is_active=True).order_by('-created_at')
    berita_lainnya = Berita.objects.exclude(pk=berita.pk).order_by('-post_date')[:3]

    context = {
        'berita': berita,
        'user_has_liked': user_has_liked,
        'komentar_list': komentar_list,
        'berita_lainnya': berita_lainnya,
    }
    return render(request, 'landing/berita/berita_detail.html', context)


# Fitur Like Berita (User Friendly via AJAX atau Form POST)
def berita_like_view(request, slug):
    if request.method != 'POST':
        return HttpResponseBadRequest("Metode request tidak diizinkan")

    berita = get_object_or_404(Berita, slug=slug)

    if not request.session.session_key:
        request.session.save()
    session_key = request.session.session_key

    like_obj = LikeBerita.objects.filter(berita=berita, session_key=session_key).first()
    if like_obj:
        like_obj.delete()
        liked = False
        msg = "Batal menyukai berita."
    else:
        ip = get_client_ip(request)
        LikeBerita.objects.create(berita=berita, session_key=session_key, ip_address=ip)
        liked = True
        msg = "Terima kasih telah menyukai berita ini!"

    total_likes = berita.likes.count()

    is_ajax = (
        request.headers.get('x-requested-with') == 'XMLHttpRequest' or
        request.POST.get('ajax') == '1' or
        request.content_type == 'application/json' or
        'application/json' in request.headers.get('Accept', '')
    )

    if is_ajax:
        return JsonResponse({
            'status': 'success',
            'liked': liked,
            'total_likes': total_likes,
            'message': msg
        })

    messages.success(request, msg)
    return redirect(f"{reverse('landing:berita_detail', args=[berita.slug])}#like-section")


# Fitur Kirim Komentar Berita (Harus Login terlebih dahulu)
def berita_komentar_view(request, slug):
    if request.method != 'POST':
        return HttpResponseBadRequest("Metode request tidak diizinkan")

    berita = get_object_or_404(Berita, slug=slug)
    is_ajax = (
        request.headers.get('x-requested-with') == 'XMLHttpRequest' or
        request.POST.get('ajax') == '1' or
        'application/json' in request.headers.get('Accept', '')
    )

    if not request.user.is_authenticated:
        if is_ajax:
            return JsonResponse({
                'status': 'error',
                'require_login': True,
                'message': 'Silakan masuk atau buat akun terlebih dahulu untuk berkomentar!'
            }, status=401)
        messages.error(request, "Silakan masuk atau buat akun terlebih dahulu untuk berkomentar!")
        return redirect(f"{reverse('landing:login')}?next={reverse('landing:berita_detail', args=[berita.slug])}#komentar-section")

    isi = request.POST.get('isi', '').strip()
    if not isi:
        if is_ajax:
            return JsonResponse({'status': 'error', 'message': 'Komentar tidak boleh kosong!'}, status=400)
        messages.error(request, "Komentar tidak boleh kosong!")
        return redirect(f"{reverse('landing:berita_detail', args=[berita.slug])}#komentar-section")

    nama_user = request.user.get_full_name() or request.user.username
    komentar = KomentarBerita.objects.create(
        berita=berita,
        user=request.user,
        nama=nama_user,
        email=request.user.email if request.user.email else None,
        isi=isi
    )

    if is_ajax:
        return JsonResponse({
            'status': 'success',
            'message': 'Komentar Anda berhasil dipublikasikan!',
            'komentar': {
                'id': komentar.id,
                'nama': komentar.nama,
                'username': request.user.username,
                'isi': komentar.isi,
                'created_at': komentar.created_at.strftime('%d %b %Y, %H:%M'),
                'initial': komentar.nama[0].upper() if komentar.nama else 'U',
            },
            'total_komentar': berita.komentar_list.filter(is_active=True).count()
        })

    messages.success(request, "Terima kasih! Komentar Anda berhasil dikirim.")
    return redirect(f"{reverse('landing:berita_detail', args=[berita.slug])}#komentar-section")


# Fitur Share Berita (Menambah jumlah share di database via AJAX/POST)
def berita_share_view(request, slug):
    if request.method != 'POST':
        return HttpResponseBadRequest("Metode request tidak diizinkan")

    berita = get_object_or_404(Berita, slug=slug)
    Berita.objects.filter(pk=berita.pk).update(shares_count=F('shares_count') + 1)
    berita.refresh_from_db(fields=['shares_count'])

    is_ajax = (
        request.headers.get('x-requested-with') == 'XMLHttpRequest' or
        request.POST.get('ajax') == '1' or
        'application/json' in request.headers.get('Accept', '')
    )

    if is_ajax:
        return JsonResponse({
            'status': 'success',
            'shares_count': berita.shares_count,
            'message': 'Tautan berita berhasil disalin dan dibagikan!'
        })

    return redirect(f"{reverse('landing:berita_detail', args=[berita.slug])}")


# Hapus Komentar (Khusus Administrator / Staff)
@staff_admin_required
@require_POST
def komentar_delete_view(request, pk):
    komentar = get_object_or_404(KomentarBerita, pk=pk)
    berita_slug = komentar.berita.slug
    nama_pengirim = komentar.nama
    komentar.delete()
    messages.success(request, f"Komentar dari '{nama_pengirim}' berhasil dihapus.")
    catat_log(request, request.user, f"Menghapus komentar dari '{nama_pengirim}' pada berita '{komentar.berita.judul}'", "Komentar dihapus oleh admin")
    return redirect(f"{reverse('landing:berita_detail', args=[berita_slug])}#komentar-section")



@staff_admin_required
def berita_create_view(request):
    if request.method == 'POST':
        form = BeritaForm(request.POST, request.FILES)
        if form.is_valid():
            berita = form.save(commit=False)
            berita.post_date = timezone.now()  # <--- Isi tanggal otomatis di sini
            berita.save()
            auto_translate_instance(berita, ['judul', 'konten'], html_keys={'konten'})
            
            # Catat ke audit log
            catat_log(request, request.user, f"Menambahkan berita baru berjudul: '{berita.judul}'", "Berita berhasil dipublikasikan")
            
            messages.success(request, "Berita berhasil dipublikasikan!")
            return redirect('landing:dashboard_berita')
    else:
        form = BeritaForm()
    
    return render(request, 'landing/berita/berita_form.html', {'form': form})

# 4. Update Berita (Edit)
@staff_admin_required
def berita_update_view(request, slug):
    berita = get_object_or_404(Berita, slug=slug)

    if request.method == 'POST':
        form = BeritaForm(request.POST, request.FILES, instance=berita)
        if form.is_valid():
            berita = form.save()
            auto_translate_instance(berita, ['judul', 'konten'], html_keys={'konten'})
            catat_log(request, request.user, f"Mengubah berita berjudul: '{berita.judul}'", "Berita berhasil diperbarui")
            messages.success(request, "Berita berhasil diperbarui!")
            return redirect('landing:dashboard_berita') # Mengarah ke dashboard admin berita
    else:
        form = BeritaForm(instance=berita)
    return render(request, 'landing/berita/berita_form.html', {'form': form, 'berita': berita})

# 5. Delete Berita (Hapus)
@staff_admin_required
def dashboard_berita_view(request):
    berita_list = Berita.objects.all().order_by('-post_date')
    
    # Ambil slug dari parameter URL ?hapus=...
    slug_hapus = request.GET.get('hapus')
    delete_berita = None
    if slug_hapus:
        delete_berita = get_object_or_404(Berita, slug=slug_hapus)

    return render(request, 'landing/admin/dashboard_berita.html', {
        'berita_list': berita_list,
        'delete_berita': delete_berita
    })

@staff_admin_required
@require_POST
def berita_delete_view(request, slug):
    berita = get_object_or_404(Berita, slug=slug)
    judul_berita = berita.judul
    berita.delete()
    messages.success(request, "Data berita berhasil dihapus!")
    catat_log(request, request.user, f"Menghapus berita: '{judul_berita}'", "Berita dihapus dari sistem")
    return redirect('landing:dashboard_berita')

# Halaman Publik Tendik & Dosen (Bisa diakses siapa saja tanpa login admin)
def tenaga_pendidik_beranda_view(request):
    pendidik_list = TenagaPendidik.objects.all().order_by('nama')
    query = request.GET.get('q', '').strip()
    filter_aktif = False

    if query:
        pendidik_list = pendidik_list.filter(
            Q(nama__icontains=query)
            | Q(nip__icontains=query)
            | Q(jabatan__icontains=query)
            | Q(unit_kerja__icontains=query)
            | Q(kategori__icontains=query)
            | Q(pangkat__icontains=query)
            | Q(status__icontains=query)
        )
        filter_aktif = True

    return render(request, 'landing/TenagaPendidik/Tenaga_Pendidik.html', {
        'pendidik_list': pendidik_list,
        'staf_list': pendidik_list,
        'tendik_list': pendidik_list,
        'query': query,
        'filter_aktif': filter_aktif,
    })

def dosen_beranda_view(request):
    dosen_list = Dosen.objects.all().order_by('nama')
    query = request.GET.get('q', '').strip()
    jabatan = request.GET.get('jabatan', '').strip()
    filter_aktif = False

    # Hitung data statistik jabatan fungsional untuk filter chips
    total_dosen = Dosen.objects.count()
    asisten_ahli_count = Dosen.objects.filter(jabatan__icontains='Asisten Ahli').count()
    lektor_count = Dosen.objects.filter(jabatan__icontains='Lektor').exclude(jabatan__icontains='Kepala').count()
    lektor_kepala_count = Dosen.objects.filter(jabatan__icontains='Lektor Kepala').count()
    profesor_count = Dosen.objects.filter(jabatan__icontains='Profesor').count()
    tenaga_pengajar_count = Dosen.objects.filter(jabatan__icontains='Tenaga Pengajar').count()

    # Filter Pencarian Teks
    if query:
        dosen_list = dosen_list.filter(
            Q(nama__icontains=query)
            | Q(nip__icontains=query)
            | Q(nidn__icontains=query)
            | Q(nidk__icontains=query)
            | Q(nuptk__icontains=query)
            | Q(bidang_ilmu__icontains=query)
        )
        filter_aktif = True

    # Filter Jabatan Fungsional
    if jabatan:
        filter_aktif = True
        if jabatan == 'Asisten Ahli':
            dosen_list = dosen_list.filter(jabatan__icontains='Asisten Ahli')
        elif jabatan == 'Lektor Kepala':
            dosen_list = dosen_list.filter(jabatan__icontains='Lektor Kepala')
        elif jabatan == 'Lektor':
            dosen_list = dosen_list.filter(jabatan__icontains='Lektor').exclude(jabatan__icontains='Kepala')
        elif jabatan == 'Profesor':
            dosen_list = dosen_list.filter(jabatan__icontains='Profesor')
        elif jabatan == 'Tenaga Pengajar':
            dosen_list = dosen_list.filter(jabatan__icontains='Tenaga Pengajar')
        else:
            dosen_list = dosen_list.filter(jabatan__icontains=jabatan)

    return render(request, 'landing/Dosen/dosen_public_list.html', {
        'dosen_list': dosen_list,
        'query': query,
        'jabatan': jabatan,
        'filter_aktif': filter_aktif,
        'total_dosen': total_dosen,
        'asisten_ahli_count': asisten_ahli_count,
        'lektor_count': lektor_count,
        'lektor_kepala_count': lektor_kepala_count,
        'profesor_count': profesor_count,
        'tenaga_pengajar_count': tenaga_pengajar_count,
    })

def galeri_kegiatan_view(request):
    galeri_list = Galeri.objects.all().order_by('urutan', '-tanggal', '-id')
    return render(request, 'landing/galeri_list.html', {
        'galeri_list': galeri_list
    })

# 1. READ / HALAMAN KELOLA TENDIK & DOSEN (Dilengkapi Modal Hapus)
@staff_admin_required
def tenaga_pendidik_view(request):
    tendik_list = TenagaPendidik.objects.all().order_by('nama')
    
    # Ambil ID dari parameter URL ?hapus=...
    id_hapus = request.GET.get('hapus')
    delete_tendik = None
    if id_hapus:
        delete_tendik = get_object_or_404(TenagaPendidik, pk=id_hapus)

    return render(request, 'landing/admin/dashboard_tendik.html', {
        'tendik_list': tendik_list,
        'delete_tendik': delete_tendik
    })

# 2. CREATE / TAMBAH TENDIK
@staff_admin_required
def tendik_create_view(request):
    if request.method == 'POST':
        form = TenagaPendidikForm(request.POST, request.FILES)
        if form.is_valid():
            tendik_baru = form.save()
            catat_log(request, request.user, f"Menambahkan data tendik baru: '{tendik_baru.nama}'", "Data tendik ditambahkan")
            messages.success(request, "Data tenaga pendidik berhasil ditambahkan!")
            return redirect('landing:tenaga_pendidik')
    else:
        form = TenagaPendidikForm()
    return render(request, 'landing/TenagaPendidik/tendik_form.html', {'form': form})


# 3. UPDATE / EDIT TENDIK
@staff_admin_required
def tendik_update_view(request, pk):
    tendik = get_object_or_404(TenagaPendidik, pk=pk)
    if request.method == 'POST':
        form = TenagaPendidikForm(request.POST, request.FILES, instance=tendik)
        if form.is_valid():
            form.save()
            catat_log(request, request.user, f"Memperbarui data tendik: '{tendik.nama}'", "Data tendik diperbarui")
            messages.success(request, "Data tenaga pendidik berhasil diperbarui!")
            return redirect('landing:tenaga_pendidik')
    else:
        form = TenagaPendidikForm(instance=tendik)
    return render(request, 'landing/TenagaPendidik/tendik_form.html', {'form': form, 'tendik': tendik})


# 4. DELETE / HAPUS TENDIK
@staff_admin_required
@require_POST
def tendik_delete_view(request, pk):
    tendik = get_object_or_404(TenagaPendidik, pk=pk)
    nama_tendik = tendik.nama
    tendik.delete()
    catat_log(request, request.user, f"Menghapus data tendik: '{nama_tendik}'", "Data tendik dihapus")
    messages.success(request, "Data tenaga pendidik berhasil dihapus!")
    return redirect('landing:tenaga_pendidik')

def galeri_page(request):
    galeri_list = Galeri.objects.all()
    return render(request, 'landing/galeri.html', {'galeri_list': galeri_list})

def akreditasi_page(request):
    akreditasi = Akreditasi.objects.last()
    return render(request, 'landing/akreditasi.html', {'akreditasi': akreditasi})

def login_view(request):
    raw_next = request.POST.get('next') or request.GET.get('next', '')
    if request.user.is_authenticated:
        if request.user.is_superuser or request.user.is_staff:
            target = safe_next_url(request, raw_next, reverse('landing:dashboard_admin'))
            if raw_next and raw_next not in ('/', ''):
                return redirect(target)
            return redirect('landing:dashboard_admin')
        return redirect(safe_next_url(request, raw_next, reverse('landing:landing_home')))

    if request.method == 'POST':
        email_input = (request.POST.get('username') or '').strip()
        password_input = request.POST.get('password') or ''

        if is_login_rate_limited(request, email_input):
            log_security_event(
                request, 'rate_limited',
                f"Percobaan login dibatasi untuk akun '{email_input[:60]}'",
                severity='warning', target_username=email_input[:60]
            )
            messages.error(request, "Terlalu banyak percobaan login gagal. Silakan coba lagi dalam beberapa menit.")
            form = CustomAuthenticationForm()
            return render(request, 'landing/Login/login.html', {'form': form, 'next': raw_next}, status=429)

        try:
            user_obj = User.objects.get(email=email_input)
            username_asli = user_obj.username
        except User.DoesNotExist:
            username_asli = email_input

        user = authenticate(request, username=username_asli, password=password_input)

        if user is not None:
            clear_login_rate_limit(request, email_input)
            login(request, user)
            if not request.POST.get('remember'):
                request.session.set_expiry(0)
            catat_riwayat_login(user, request)

            # Bersihkan legacy plaintext password bila masih tersisa
            profile, _ = UserProfile.objects.get_or_create(user=user)
            if profile.raw_password:
                profile.raw_password = ""
                profile.save(update_fields=['raw_password'])

            if (user.is_superuser or user.is_staff) and is_mfa_enforced():
                next_safe = safe_next_url(request, raw_next, reverse('landing:dashboard_admin'))
                if raw_next in ('/', ''):
                    next_safe = reverse('landing:dashboard_admin')
                request.session['mfa_verified'] = False
                request.session['mfa_next_url'] = next_safe
                if hasattr(user, 'mfa_device') and user.mfa_device.is_verified:
                    return redirect('landing:mfa_verify')
                return redirect('landing:mfa_setup')

            request.session['mfa_verified'] = True
            messages.success(request, f"Selamat datang, {user.get_full_name() or user.username}!")

            if user.is_superuser or user.is_staff:
                if raw_next and raw_next not in ('/', ''):
                    return redirect(safe_next_url(request, raw_next, reverse('landing:dashboard_admin')))
                return redirect('landing:dashboard_admin')
            return redirect(safe_next_url(request, raw_next, reverse('landing:landing_home')))
        else:
            record_failed_login(request, email_input)
            log_security_event(
                request, 'failed_login',
                f"Login gagal untuk akun '{email_input[:60]}'",
                severity='warning', target_username=email_input[:60]
            )
            messages.error(request, "Email/Username atau password salah.")

    form = CustomAuthenticationForm()
    return render(request, 'landing/Login/login.html', {'form': form, 'next': raw_next})


def register_view(request):
    raw_next = request.POST.get('next') or request.GET.get('next', '')
    next_safe = safe_next_url(request, raw_next, reverse('landing:landing_home'))
    if request.user.is_authenticated:
        return redirect(next_safe)

    if request.method == 'POST':
        nama_lengkap = request.POST.get('nama_lengkap', '').strip()
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        password_confirm = request.POST.get('password_confirm', '')

        if not nama_lengkap or not username or not password:
            messages.error(request, "Nama lengkap, username, dan password wajib diisi!")
        elif password != password_confirm:
            messages.error(request, "Konfirmasi password tidak cocok!")
        elif len(password) < 8:
            messages.error(request, "Password minimal 8 karakter!")
        elif User.objects.filter(username=username).exists():
            messages.error(request, f"Username '{username}' sudah digunakan, silakan pilih yang lain.")
        elif email and User.objects.filter(email=email).exists():
            messages.error(request, f"Email '{email}' sudah terdaftar, silakan gunakan email lain atau login.")
        else:
            user = User.objects.create_user(
                username=username,
                email=email if email else '',
                password=password,
                first_name=nama_lengkap
            )
            user_group, _ = Group.objects.get_or_create(name='USER')
            user.groups.add(user_group)

            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.role = 'USER'
            profile.raw_password = ""
            profile.save()

            login(request, user)
            request.session['mfa_verified'] = True
            catat_riwayat_login(user, request)
            messages.success(request, f"Akun Anda berhasil dibuat! Selamat datang, {nama_lengkap}.")
            return redirect(next_safe)

    return render(request, 'landing/Login/register.html', {'next': raw_next})


def logout_view(request):
    raw_next = request.POST.get('next') or request.GET.get('next', '')
    next_url = safe_next_url(request, raw_next, reverse('landing:login'))
    logout(request)
    messages.info(request, "Anda telah berhasil keluar.")
    return redirect(next_url)

@staff_admin_required
def dashboard_admin_khusus(request):
    total_dosen = Dosen.objects.count()
    total_tendik = TenagaPendidik.objects.count()

    total_berita = Berita.objects.count()

    jml_dosen_l = Dosen.objects.filter(jenis_kelamin='L').count()
    jml_dosen_p = Dosen.objects.filter(jenis_kelamin='P').count()

    jml_tendik_l = TenagaPendidik.objects.filter(jk='L').count()
    jml_tendik_p = TenagaPendidik.objects.filter(jk='P').count()
    
    jml_berita_aktif = Berita.objects.filter(status='A').count() if hasattr(Berita, 'status') else total_berita
    jml_berita_draft = Berita.objects.filter(status='D').count() if hasattr(Berita, 'status') else 0
    total_event = EventTerdekat.objects.count()
    jml_event_aktif = EventTerdekat.objects.filter(is_active=True).count()
    
    log_aktivitas = AuditLog.objects.all().order_by('-waktu')

    context = {
        'total_dosen': total_dosen,
        'jml_dosen_l': jml_dosen_l,
        'jml_dosen_p': jml_dosen_p,
        'total_tendik': total_tendik,
        'jml_tendik_l': jml_tendik_l,
        'jml_tendik_p': jml_tendik_p,
        'total_berita': total_berita,
        'jml_berita_aktif': jml_berita_aktif,
        'jml_berita_draft': jml_berita_draft,
        'total_event': total_event,
        'jml_event_aktif': jml_event_aktif,
        'log_aktivitas': log_aktivitas,
    }
    return render(request, 'landing/admin/dashboard.html', context)

# --- FUNGSI HELPER UNTUK MENGAMBIL IP & CATAT LOG SECARA AMAN ---
def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0]
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip

def catat_log(request_or_user, user_or_aktivitas, aktivitas_or_keterangan="", keterangan_opsional=""):
    if hasattr(request_or_user, 'META'): 
        request = request_or_user
        user = user_or_aktivitas
        aktivitas = aktivitas_or_keterangan
        keterangan = keterangan_opsional
    else: 
        request = None
        user = request_or_user
        aktivitas = user_or_aktivitas
        keterangan = aktivitas_or_keterangan

    ip = safe_client_ip(request) if request else "-"
    
    # Pastikan jika keterangan kosong, diisi teks yang jelas atau argumennya masuk
    final_keterangan = redact_sensitive_text(keterangan if keterangan else "Aktivitas berhasil dilakukan")
    
    AuditLog.objects.create(
        user=user,
        aktivitas=redact_sensitive_text(aktivitas),
        keterangan=final_keterangan,
        ip_address=ip
    )


@superuser_required
def manajemen_user_view(request):
    users = User.objects.all().order_by('-date_joined')
    riwayat_login = RiwayatLogin.objects.all().order_by('-waktu_login')
    
    context = {
        'users': users,
        'riwayat_login': riwayat_login,
    }
    return render(request, 'landing/User/manajemen_user.html', context)

@superuser_required
def user_create_view(request):
    if request.method == 'POST':
        form = AdminUserCreateForm(request.POST)
        if form.is_valid():
            new_user = form.save()
            log_security_event(
                request, 'role_changed',
                f"Akun admin/pengguna baru dibuat: '{new_user.username}' (superuser={new_user.is_superuser}, staff={new_user.is_staff})",
                severity='info', target_username=new_user.username
            )
            catat_log(request, request.user, f"Menambahkan akun administrator baru: '{new_user.username}'", "Akun baru berhasil dibuat")
            messages.success(request, "Akun administrator baru berhasil ditambahkan!")
            return redirect('landing:manajemen_user')
    else:
        form = AdminUserCreateForm()
    
    return render(request, 'landing/User/user_form.html', {'form': form})

@superuser_required
def user_update_view(request, pk):
    target_user = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        form = AdminUserUpdateForm(request.POST, instance=target_user)
        new_password = request.POST.get('password', '').strip()
        if form.is_valid():
            user = form.save()
            profile, _ = UserProfile.objects.get_or_create(user=user)
            if profile.raw_password:
                profile.raw_password = ""
            if user.is_superuser:
                profile.role = 'Admin'
            elif user.groups.exists():
                profile.role = user.groups.first().name
            else:
                profile.role = 'USER'
            profile.save()
            if new_password:
                user.set_password(new_password)
                user.save()
            log_security_event(
                request, 'role_changed',
                f"Hak akses / akun '{target_user.username}' diperbarui (superuser={target_user.is_superuser}, active={target_user.is_active})",
                severity='warning' if target_user.is_superuser else 'info',
                target_username=target_user.username
            )
            catat_log(request, request.user, f"Memperbarui akun administrator: '{target_user.username}'", "Berhasil memperbarui data user")
            messages.success(request, "Akun administrator berhasil diperbarui!")
            return redirect('landing:manajemen_user')
    else:
        form = AdminUserUpdateForm(instance=target_user)
        
    return render(request, 'landing/User/user_form.html', {'form': form, 'target_user': target_user})

@superuser_required
def user_delete_view(request, pk):
    target_user = get_object_or_404(User, pk=pk)
    
    if request.method == 'POST':
        target_user.is_active = False
        target_user.save()
        log_security_event(
            request, 'role_changed',
            f"Akun '{target_user.username}' dinonaktifkan oleh '{request.user.username}'",
            severity='warning', target_username=target_user.username
        )
        catat_log(request, request.user, f"Melakukan soft delete / menonaktifkan akun: '{target_user.username}'", "Akun dinonaktifkan")
        messages.success(request, "Akun berhasil dinonaktifkan (Soft Delete).")
        return redirect('landing:manajemen_user')
        
    return render(request, 'landing/User/user_confirm_delete.html', {'target_user': target_user})



@staff_admin_required
def dashboard_dosen(request):
    # Mengambil seluruh data dari model Dosen yang baru
    dosen_list = Dosen.objects.all().order_by('-id')
    
    # Logika modal konfirmasi hapus via query parameter ?hapus=ID
    delete_dosen = None
    dosen_id = request.GET.get('hapus')
    if dosen_id:
        delete_dosen = get_object_or_404(Dosen, id=dosen_id)

    context = {
        'dosen_list': dosen_list,
        'delete_dosen': delete_dosen,
    }
    return render(request, 'landing/admin/dashboard_dosen.html', context)

@staff_admin_required
def dosen_create(request):
    if request.method == 'POST':
        form = DosenForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Data dosen berhasil ditambahkan!")
            return redirect('landing:dashboard_dosen')
    else:
        form = DosenForm()
    
    return render(request, 'landing/Dosen/dosen_form.html', {'form': form, 'action': 'Tambah'})

@staff_admin_required
def dosen_update(request, pk):
    dosen = get_object_or_404(Dosen, pk=pk)
    if request.method == 'POST':
        form = DosenForm(request.POST, request.FILES, instance=dosen)
        if form.is_valid():
            form.save()
            messages.success(request, "Data dosen berhasil diperbarui!")
            return redirect('landing:dashboard_dosen')
    else:
        form = DosenForm(instance=dosen)
        
    return render(request, 'landing/Dosen/dosen_form.html', {'form': form, 'action': 'Ubah'})

@staff_admin_required
@require_POST
def dosen_delete(request, pk):
    dosen = get_object_or_404(Dosen, pk=pk)
    nama_dosen = dosen.nama
    dosen.delete()
    messages.success(request, f"Data dosen '{nama_dosen}' berhasil dihapus!")
    return redirect('landing:dashboard_dosen')

@staff_admin_required
def dashboard_tentang(request):
    tentang_list = TentangPage.objects.exclude(slug__in=['visi', 'tujuan', 'visimisi', 'visi-misi']).order_by('id')
    
    # Ambil sub-menu yang sedang dipilih untuk diedit (dari param ?edit=<id> atau item pertama)
    edit_id = request.GET.get('edit')
    selected_item = None
    if edit_id:
        selected_item = TentangPage.objects.filter(pk=edit_id).exclude(slug__in=['visi', 'tujuan', 'visimisi', 'visi-misi']).first()
    if not selected_item and tentang_list.exists():
        selected_item = tentang_list.first()

    akreditasi_obj = Akreditasi.objects.first()

    # Jika ada POST untuk update konten sub-menu
    if request.method == 'POST' and 'update_tentang' in request.POST:
        target_id = request.POST.get('target_id')
        target_item = get_object_or_404(TentangPage, pk=target_id)

        # Opsi hapus berkas jika diminta
        if request.POST.get('hapus_berkas'):
            if target_item.file_dokumen:
                target_item.file_dokumen.delete(save=False)
                target_item.file_dokumen = None
            if target_item.slug in ['sertifikat', 'akreditasi'] and akreditasi_obj and akreditasi_obj.sertifikat:
                akreditasi_obj.sertifikat.delete(save=False)
                akreditasi_obj.sertifikat = None
                akreditasi_obj.save()

        edit_form = TentangPageForm(request.POST, request.FILES, instance=target_item)
        if edit_form.is_valid():
            saved_item = edit_form.save()
            auto_translate_instance(saved_item, ['judul', 'konten'], html_keys={'konten'})

            # Jika sub-menu adalah Sertifikat Akreditasi, sinkronkan ke model Akreditasi
            if target_item.slug in ['sertifikat', 'akreditasi']:
                status_akred = request.POST.get('status_akreditasi', '').strip() or 'Unggul (A)'
                nomor_sk = request.POST.get('nomor_sk', '').strip()
                tgl_kadaluarsa = request.POST.get('tanggal_kadaluarsa', '').strip() or None

                if not akreditasi_obj:
                    akreditasi_obj = Akreditasi()

                akreditasi_obj.status_akreditasi = status_akred
                if nomor_sk:
                    akreditasi_obj.nomor_sk = nomor_sk
                if tgl_kadaluarsa:
                    akreditasi_obj.tanggal_kadaluarsa = tgl_kadaluarsa

                # Jika ada file baru diunggah
                if 'file_dokumen' in request.FILES:
                    akreditasi_obj.sertifikat = request.FILES['file_dokumen']
                elif saved_item.file_dokumen and not akreditasi_obj.sertifikat:
                    akreditasi_obj.sertifikat = saved_item.file_dokumen

                akreditasi_obj.save()

            catat_log(request, request.user, f"Memperbarui Konten Sub-Menu: '{target_item.judul}'", "Konten berhasil disimpan")
            messages.success(request, f"Konten sub-menu '{target_item.judul}' berhasil diperbarui!")
            return redirect(f"/admin-portal/tentang/?edit={target_item.pk}#editPanel")
        else:
            messages.error(request, "Terjadi kesalahan saat menyimpan formulir. Silakan periksa kembali.")
            selected_item = target_item
    else:
        edit_form = TentangPageForm(instance=selected_item) if selected_item else None

    context = {
        'tentang_list': tentang_list,
        'selected_item': selected_item,
        'edit_form': edit_form,
        'akreditasi_obj': akreditasi_obj,
    }
    return render(request, 'landing/admin/dashboard_tentang.html', context)


@staff_admin_required
def dashboard_tentang_edit(request, pk):
    item = get_object_or_404(TentangPage, pk=pk)
    if item.slug in ['visi', 'tujuan', 'visimisi', 'visi-misi']:
        return redirect('landing:dashboard_visi_misi_tujuan')
    return redirect(f"/admin-portal/tentang/?edit={pk}#editPanel")


# --- MANAJEMEN VISI, MISI, DAN TUJUAN ---
@staff_admin_required
def dashboard_visi_misi_tujuan(request):
    visi_misi_obj, _ = VisiMisiTujuan.objects.get_or_create(
        id=1,
        defaults={
            'visi': 'Menjadi Program Studi Administrasi Publik yang unggul secara global dan bereputasi nasional dalam pengembangan ilmu administrasi publik dan tata kelola pemerintahan yang adaptif, berintegritas, dan berwawasan lingkungan.',
            'pengantar_misi': 'Program Studi Administrasi Publik FISIP Universitas Tadulako memiliki misi sebagai berikut:',
            'pengantar_tujuan': 'Program Studi Administrasi Publik FISIP Universitas Tadulako memiliki tujuan Pendidikan berupa:'
        }
    )

    if request.method == 'POST':
        form_visi = VisiMisiTujuanForm(request.POST, instance=visi_misi_obj)
        if form_visi.is_valid():
            saved_vm = form_visi.save()
            auto_translate_instance(saved_vm, ['visi', 'pengantar_misi', 'pengantar_tujuan'])
            catat_log(request, request.user, "Memperbarui Rumusan Visi & Kalimat Pengantar", "Data Visi & Pengantar berhasil diperbarui")
            messages.success(request, "Visi dan kalimat pengantar berhasil diperbarui!")
            return redirect('landing:dashboard_visi_misi_tujuan')
        else:
            messages.error(request, "Terjadi kesalahan saat menyimpan Visi. Periksa kembali form.")
    else:
        form_visi = VisiMisiTujuanForm(instance=visi_misi_obj)

    misi_list = MisiItem.objects.all().order_by('urutan', 'id')
    tujuan_list = TujuanItem.objects.all().order_by('urutan', 'id')

    context = {
        'visi_misi_obj': visi_misi_obj,
        'form_visi': form_visi,
        'form_misi': MisiItemForm(),
        'form_tujuan': TujuanItemForm(),
        'misi_list': misi_list,
        'tujuan_list': tujuan_list,
    }
    return render(request, 'landing/admin/dashboard_visi_misi_tujuan.html', context)


@staff_admin_required
@require_POST
def misi_create(request):
    form = MisiItemForm(request.POST)
    if form.is_valid():
        misi = form.save(commit=False)
        misi.visi_misi = VisiMisiTujuan.objects.first()
        misi.save()
        auto_translate_instance(misi, ['deskripsi'])
        catat_log(request, request.user, f"Menambahkan Poin Misi Baru (Urutan {misi.urutan})", "Item misi berhasil ditambahkan")
        messages.success(request, f"Item Misi urutan ke-{misi.urutan} berhasil ditambahkan!")
    else:
        messages.error(request, "Gagal menambahkan item misi. Pastikan data terisi dengan benar.")
    return redirect('landing:dashboard_visi_misi_tujuan')


@staff_admin_required
@require_POST
def misi_update(request, pk):
    misi = get_object_or_404(MisiItem, pk=pk)
    form = MisiItemForm(request.POST, instance=misi)
    if form.is_valid():
        saved_misi = form.save()
        auto_translate_instance(saved_misi, ['deskripsi'])
        catat_log(request, request.user, f"Memperbarui Poin Misi (Urutan {misi.urutan})", "Item misi berhasil diperbarui")
        messages.success(request, f"Item Misi urutan ke-{misi.urutan} berhasil diperbarui!")
    else:
        messages.error(request, "Gagal memperbarui item misi.")
    return redirect('landing:dashboard_visi_misi_tujuan')


@staff_admin_required
@require_POST
def misi_delete(request, pk):
    misi = get_object_or_404(MisiItem, pk=pk)
    urutan = misi.urutan
    misi.delete()
    catat_log(request, request.user, f"Menghapus Poin Misi (Urutan {urutan})", "Item misi telah dihapus")
    messages.success(request, f"Item Misi urutan ke-{urutan} berhasil dihapus!")
    return redirect('landing:dashboard_visi_misi_tujuan')


@staff_admin_required
@require_POST
def tujuan_create(request):
    form = TujuanItemForm(request.POST)
    if form.is_valid():
        tujuan = form.save(commit=False)
        tujuan.visi_misi = VisiMisiTujuan.objects.first()
        tujuan.save()
        auto_translate_instance(tujuan, ['judul', 'deskripsi'])
        catat_log(request, request.user, f"Menambahkan Poin Tujuan Baru: '{tujuan.judul}'", "Item tujuan berhasil ditambahkan")
        messages.success(request, f"Item Tujuan '{tujuan.judul}' berhasil ditambahkan!")
    else:
        messages.error(request, "Gagal menambahkan item tujuan. Pastikan data terisi dengan benar.")
    return redirect('landing:dashboard_visi_misi_tujuan')


@staff_admin_required
@require_POST
def tujuan_update(request, pk):
    tujuan = get_object_or_404(TujuanItem, pk=pk)
    form = TujuanItemForm(request.POST, instance=tujuan)
    if form.is_valid():
        saved_tujuan = form.save()
        auto_translate_instance(saved_tujuan, ['judul', 'deskripsi'])
        catat_log(request, request.user, f"Memperbarui Poin Tujuan: '{tujuan.judul}'", "Item tujuan berhasil diperbarui")
        messages.success(request, f"Item Tujuan '{tujuan.judul}' berhasil diperbarui!")
    else:
        messages.error(request, "Gagal memperbarui item tujuan.")
    return redirect('landing:dashboard_visi_misi_tujuan')


@staff_admin_required
@require_POST
def tujuan_delete(request, pk):
    tujuan = get_object_or_404(TujuanItem, pk=pk)
    judul = tujuan.judul
    tujuan.delete()
    catat_log(request, request.user, f"Menghapus Poin Tujuan: '{judul}'", "Item tujuan telah dihapus")
    messages.success(request, f"Item Tujuan '{judul}' berhasil dihapus!")
    return redirect('landing:dashboard_visi_misi_tujuan')


def detail_tentang(request, jenis):
    akreditasi = Akreditasi.objects.first()

    lang = request.session.get('site_lang', 'id')
    tentang_nav_list = [
        {
            'slug': 'profil',
            'title': 'Study Program Profile' if lang == 'en' else 'Profil Program Studi',
            'subjudul': 'Complete profile of the Bachelor of Public Administration Study Program, FISIP Universitas Tadulako' if lang == 'en' else 'Profil lengkap Program Studi Sarjana (S1) Administrasi Publik FISIP Universitas Tadulako',
            'icon': 'fa-solid fa-university'
        },
        {
            'slug': 'sejarah',
            'title': 'History & Legal Basis' if lang == 'en' else 'Sejarah & Dasar Hukum',
            'subjudul': 'Historical milestones and operational legal basis of the study program' if lang == 'en' else 'Tonggak sejarah pendirian dan landasan hukum operasional program studi',
            'icon': 'fa-solid fa-landmark'
        },
        {
            'slug': 'visi',
            'title': 'Vision, Mission & Objectives' if lang == 'en' else 'Visi, Misi & Tujuan',
            'subjudul': 'Strategic direction, quality commitment, and educational objectives' if lang == 'en' else 'Arah strategis, komitmen mutu, dan capaian tujuan pendidikan',
            'icon': 'fa-solid fa-bullseye'
        },
        {
            'slug': 'profil-lulusan',
            'title': 'Graduate Profile' if lang == 'en' else 'Profil Lulusan',
            'subjudul': 'Competency achievements and graduate career prospects' if lang == 'en' else 'Capaian kompetensi dan prospek karir profesional lulusan',
            'icon': 'fa-solid fa-user-graduate'
        },
        {
            'slug': 'sertifikat',
            'title': 'Accreditation Certificate' if lang == 'en' else 'Sertifikat Akreditasi',
            'subjudul': 'Official accreditation rating status of the study program by BAN-PT' if lang == 'en' else 'Status peringkat akreditasi resmi program studi oleh BAN-PT',
            'icon': 'fa-solid fa-award'
        },
    ]

    # Normalisasi jenis slug
    jenis_clean = jenis.strip().lower().replace('_', '-')
    is_visi_misi_tujuan = jenis_clean in ['visimisi', 'visi-misi', 'misi', 'visi', 'tujuan']

    if is_visi_misi_tujuan:
        active_slug = 'visi'
        visi_misi_obj, _ = VisiMisiTujuan.objects.get_or_create(
            id=1,
            defaults={
                'visi': 'Menjadi Program Studi Administrasi Publik yang unggul secara global dan bereputasi nasional dalam pengembangan ilmu administrasi publik dan tata kelola pemerintahan yang adaptif, berintegritas, dan berwawasan lingkungan.',
                'pengantar_misi': 'Program Studi Administrasi Publik FISIP Universitas Tadulako memiliki misi sebagai berikut:',
                'pengantar_tujuan': 'Program Studi Administrasi Publik FISIP Universitas Tadulako memiliki tujuan Pendidikan berupa:'
            }
        )
        misi_list = MisiItem.objects.all().order_by('urutan', 'id')
        tujuan_list = TujuanItem.objects.all().order_by('urutan', 'id')
        konten_obj = TentangPage.objects.filter(slug='visi').first()
        target_section = 'tujuan' if jenis_clean == 'tujuan' else ('misi' if jenis_clean == 'misi' else 'visi')
        current_nav = next((item for item in tentang_nav_list if item['slug'] == 'visi'), None)
    else:
        if jenis_clean in ['profil-lulusan', 'profillulusan']:
            active_slug = 'profil-lulusan'
        elif jenis_clean in ['sejarah', 'sejarah-hukum']:
            active_slug = 'sejarah'
        elif jenis_clean in ['sertifikat', 'akreditasi']:
            active_slug = 'sertifikat'
            # Deteksi otomatis berkas yang diletakkan langsung di media/documents/akreditasi/
            import os
            from django.conf import settings
            akred_dir = os.path.join(settings.MEDIA_ROOT, 'documents', 'akreditasi')
            if os.path.exists(akred_dir):
                pdf_files = [f for f in os.listdir(akred_dir) if f.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg')) and os.path.isfile(os.path.join(akred_dir, f))]
                if pdf_files:
                    latest_file = f"documents/akreditasi/{pdf_files[0]}"
                    if akreditasi and (not akreditasi.sertifikat or not os.path.exists(os.path.join(settings.MEDIA_ROOT, str(akreditasi.sertifikat)))):
                        akreditasi.sertifikat = latest_file
                        akreditasi.save()
        else:
            active_slug = 'profil'

        konten_obj = TentangPage.objects.filter(slug=active_slug).first()
        if not konten_obj:
            konten_obj = TentangPage.objects.filter(slug=jenis).first()
        if active_slug == 'sertifikat' and konten_obj:
            import os
            from django.conf import settings
            akred_dir = os.path.join(settings.MEDIA_ROOT, 'documents', 'akreditasi')
            if os.path.exists(akred_dir):
                pdf_files = [f for f in os.listdir(akred_dir) if f.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg')) and os.path.isfile(os.path.join(akred_dir, f))]
                if pdf_files and (not konten_obj.file_dokumen or not os.path.exists(os.path.join(settings.MEDIA_ROOT, str(konten_obj.file_dokumen)))):
                    konten_obj.file_dokumen = f"documents/akreditasi/{pdf_files[0]}"
                    konten_obj.save()
        visi_misi_obj = None
        misi_list = []
        tujuan_list = []
        target_section = None
        current_nav = next((item for item in tentang_nav_list if item['slug'] == active_slug), None)

    if konten_obj:
        current_title = (konten_obj.judul_en or konten_obj.judul) if lang == 'en' else konten_obj.judul
    else:
        current_title = current_nav['title'] if current_nav else jenis.title()
    current_subjudul = current_nav['subjudul'] if current_nav else ''

    context = {
        'konten_obj': konten_obj,
        'active_slug': active_slug,
        'jenis': jenis,
        'akreditasi': akreditasi,
        'is_visi_misi_tujuan': is_visi_misi_tujuan,
        'visi_misi_obj': visi_misi_obj,
        'misi_list': misi_list,
        'tujuan_list': tujuan_list,
        'target_section': target_section,
        'tentang_nav_list': tentang_nav_list,
        'current_title': current_title,
        'current_subjudul': current_subjudul,
    }
    return render(request, 'landing/tentang_detail.html', context)


# ==============================================================================
# MENU AKADEMIK (PUBLIK & ADMIN PORTAL)
# ==============================================================================

def detail_akademik(request, slug):
    # Siga ketika diklik langsung redirect ke portal SIGA-8 Untad
    if slug == 'siga-8':
        return redirect('https://siga-8.untad.ac.id')

    akademik_list = AkademikPage.objects.filter(is_active=True).order_by('urutan', 'id')
    current_page = get_object_or_404(AkademikPage, slug=slug, is_active=True)

    has_file = bool(current_page.file_utama)
    has_konten = bool(current_page.konten and current_page.konten.strip())
    has_link = bool(current_page.link_eksternal and current_page.link_eksternal.strip())

    # Logika Revisi:
    # 1. Jika admin isi link doang (tanpa file dan tanpa konten), langsung redirect ke link tersebut
    if has_link and not has_file and not has_konten:
        return redirect(current_page.link_eksternal.strip())

    # Deteksi otomatis berkas panduan jika diletakkan langsung di media/documents/akademik/
    if current_page.slug == 'panduan-akademik' and not has_file:
        import os
        from django.conf import settings
        akademik_dir = os.path.join(settings.MEDIA_ROOT, 'documents', 'akademik')
        if os.path.exists(akademik_dir):
            if not current_page.file_utama or not os.path.exists(os.path.join(settings.MEDIA_ROOT, str(current_page.file_utama))):
                pdf_files = [f for f in os.listdir(akademik_dir) if f.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg')) and os.path.isfile(os.path.join(akademik_dir, f))]
                if pdf_files:
                    current_page.file_utama = f"documents/akademik/{pdf_files[0]}"
                    current_page.save()
                    has_file = True

    dokumen_list = current_page.dokumen_list.all().order_by('-uploaded_at')

    context = {
        'current_page': current_page,
        'akademik_list': akademik_list,
        'dokumen_list': dokumen_list,
        'has_file': has_file,
        'has_konten': has_konten,
        'has_link': has_link,
    }
    return render(request, 'landing/akademik_detail.html', context)


@staff_admin_required
def dashboard_akademik(request):
    akademik_list = AkademikPage.objects.all().order_by('urutan', 'id')
    
    # Tentukan sub-menu yang sedang dipilih untuk diedit (dari ?edit=<id> atau item pertama)
    edit_id = request.GET.get('edit')
    selected_item = None
    if edit_id:
        selected_item = AkademikPage.objects.filter(pk=edit_id).first()
    if not selected_item and akademik_list.exists():
        selected_item = akademik_list.first()

    # Form untuk modal tambah sub-menu baru
    create_form = AkademikPageForm()

    # Proses update sub-menu yang sedang dipilih
    if request.method == 'POST' and 'update_akademik' in request.POST:
        target_id = request.POST.get('target_id')
        target_item = get_object_or_404(AkademikPage, pk=target_id)
        edit_form = AkademikPageForm(request.POST, request.FILES, instance=target_item)
        if edit_form.is_valid():
            saved_ak = edit_form.save()
            auto_translate_instance(saved_ak, ['judul', 'subjudul', 'konten'], html_keys={'konten'})
            catat_log(request, request.user, f"Memperbarui Konten Sub-Menu Akademik: '{target_item.judul}'", "Konten akademik berhasil disimpan")
            messages.success(request, f"Konten sub-menu '{target_item.judul}' berhasil diperbarui!")
            return redirect(f"/admin-portal/akademik/?edit={target_item.pk}#editPanel")
        else:
            messages.error(request, "Terjadi kesalahan saat menyimpan formulir. Silakan periksa kembali.")
            selected_item = target_item
    else:
        edit_form = AkademikPageForm(instance=selected_item) if selected_item else None

    dokumen_list = selected_item.dokumen_list.all().order_by('-uploaded_at') if selected_item else []
    dokumen_form = DokumenAkademikForm()

    context = {
        'akademik_list': akademik_list,
        'selected_item': selected_item,
        'edit_form': edit_form,
        'create_form': create_form,
        'dokumen_list': dokumen_list,
        'dokumen_form': dokumen_form,
    }
    return render(request, 'landing/admin/dashboard_akademik.html', context)


@staff_admin_required
def dashboard_akademik_edit(request, pk):
    # Pengalihan langsung ke halaman terpadu dashboard_akademik
    return redirect(f"/admin-portal/akademik/?edit={pk}#editPanel")


@staff_admin_required
def akademik_create(request):
    if request.method == 'POST':
        form = AkademikPageForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save()
            auto_translate_instance(item, ['judul', 'subjudul', 'konten'], html_keys={'konten'})
            catat_log(request, request.user, f"Menambahkan Sub-Menu Akademik: '{item.judul}'", "Sub-menu akademik baru ditambahkan")
            messages.success(request, f"Sub-menu '{item.judul}' berhasil ditambahkan!")
            return redirect(f"/admin-portal/akademik/?edit={item.pk}#editPanel")
        else:
            messages.error(request, "Terjadi kesalahan saat menambahkan sub-menu. Pastikan data terisi dengan benar.")
    return redirect('landing:dashboard_akademik')


@staff_admin_required
@require_POST
def akademik_delete(request, pk):
    item = get_object_or_404(AkademikPage, pk=pk)
    judul = item.judul
    item.delete()
    catat_log(request, request.user, f"Menghapus Sub-Menu Akademik: '{judul}'", "Sub-menu akademik dihapus")
    messages.success(request, f"Sub-menu '{judul}' berhasil dihapus!")
    return redirect('landing:dashboard_akademik')


@staff_admin_required
@require_POST
def akademik_dokumen_add(request, pk):
    item = get_object_or_404(AkademikPage, pk=pk)
    form = DokumenAkademikForm(request.POST, request.FILES)
    if form.is_valid():
        dokumen = form.save(commit=False)
        dokumen.akademik = item
        dokumen.save()
        catat_log(request, request.user, f"Mengunggah Dokumen '{dokumen.judul}' pada sub-menu '{item.judul}'", "Dokumen lampiran berhasil diunggah")
        messages.success(request, f"Dokumen '{dokumen.judul}' berhasil ditambahkan!")
    else:
        messages.error(request, "Gagal mengunggah dokumen. Pastikan file terpilih dengan benar.")
    return redirect(f"/admin-portal/akademik/?edit={item.pk}#editPanel")


@staff_admin_required
@require_POST
def akademik_dokumen_delete(request, pk):
    dokumen = get_object_or_404(DokumenAkademik, pk=pk)
    akademik_id = dokumen.akademik.pk
    judul = dokumen.judul
    dokumen.delete()
    catat_log(request, request.user, f"Menghapus Dokumen Lampiran: '{judul}'", "Dokumen lampiran dihapus")
    messages.success(request, f"Dokumen '{judul}' berhasil dihapus!")
    return redirect(f"/admin-portal/akademik/?edit={akademik_id}#editPanel")





# ==========================================
# MANAJEMEN GALERI FOTO
# ==========================================
@staff_admin_required
def dashboard_galeri(request):
    galeri_list = Galeri.objects.all().order_by('urutan', '-tanggal', '-id')
    form = GaleriForm()

    # Modal hapus via ?hapus=ID
    delete_galeri = None
    hapus_id = request.GET.get('hapus')
    if hapus_id:
        delete_galeri = get_object_or_404(Galeri, id=hapus_id)

    # Modal edit via ?edit=ID
    edit_galeri = None
    edit_form = None
    edit_id = request.GET.get('edit')
    if edit_id:
        edit_galeri = get_object_or_404(Galeri, id=edit_id)
        edit_form = GaleriForm(instance=edit_galeri)

    context = {
        'galeri_list': galeri_list,
        'form': form,
        'delete_galeri': delete_galeri,
        'edit_galeri': edit_galeri,
        'edit_form': edit_form,
    }
    return render(request, 'landing/admin/dashboard_galeri.html', context)


@staff_admin_required
@require_POST
def galeri_create(request):
    form = GaleriForm(request.POST, request.FILES)
    if form.is_valid():
        galeri = form.save()
        auto_translate_instance(galeri, ['judul'])
        catat_log(request, request.user, f"Menambahkan Foto Galeri: '{galeri.judul or galeri.id}'", "Foto galeri baru ditambahkan")
        messages.success(request, "Foto galeri berhasil ditambahkan!")
    else:
        messages.error(request, "Gagal menambahkan foto galeri. Periksa isian form.")
    return redirect('landing:dashboard_galeri')


@staff_admin_required
@require_POST
def galeri_update(request, pk):
    galeri = get_object_or_404(Galeri, pk=pk)
    form = GaleriForm(request.POST, request.FILES, instance=galeri)
    if form.is_valid():
        galeri = form.save()
        auto_translate_instance(galeri, ['judul'])
        catat_log(request, request.user, f"Memperbarui Foto Galeri: '{galeri.judul or galeri.id}'", "Foto galeri diperbarui")
        messages.success(request, "Foto galeri berhasil diperbarui!")
    else:
        messages.error(request, "Gagal memperbarui foto galeri. Periksa isian form.")
    return redirect('landing:dashboard_galeri')


@staff_admin_required
@require_POST
def galeri_delete(request, pk):
    galeri = get_object_or_404(Galeri, pk=pk)
    judul = galeri.judul or f"Foto #{galeri.id}"
    galeri.delete()
    catat_log(request, request.user, f"Menghapus Foto Galeri: '{judul}'", "Foto galeri dihapus")
    messages.success(request, f"Foto galeri '{judul}' berhasil dihapus!")
    return redirect('landing:dashboard_galeri')


# ==========================================
# MANAJEMEN HERO BANNER (SINGLETON / EDIT LANGSUNG)
# ==========================================
@staff_admin_required
def dashboard_hero(request):
    hero = Hero.objects.first()
    if not hero:
        hero = Hero.objects.create(
            video_url='/static/video/banner.mp4',
            judul='Administrasi Publik',
            subjudul='Welcome to',
            deskripsi='Fakultas Ilmu Sosial dan Ilmu Politik\nUniversitas Tadulako',
            is_active=True
        )

    if request.method == 'POST':
        form = HeroForm(request.POST, request.FILES, instance=hero)
        if form.is_valid():
            saved_hero = form.save()
            auto_translate_instance(saved_hero, ['subjudul', 'judul', 'deskripsi'])
            catat_log(request, request.user, f"Memperbarui Pengaturan Hero Banner: '{hero.judul}'", "Pengaturan Hero Banner berhasil disimpan")
            messages.success(request, "Pengaturan Hero Banner berhasil disimpan!")
            return redirect('landing:dashboard_hero')
        else:
            messages.error(request, "Gagal menyimpan Hero Banner. Periksa kembali jenis file (Maks 100MB untuk video, 5MB untuk gambar) dan isian form.")
    else:
        form = HeroForm(instance=hero)

    context = {
        'hero': hero,
        'form': form,
    }
    return render(request, 'landing/admin/dashboard_hero.html', context)


@staff_admin_required
def hero_create(request):
    return redirect('landing:dashboard_hero')


@staff_admin_required
def hero_update(request, pk):
    return redirect('landing:dashboard_hero')


@staff_admin_required
def hero_delete(request, pk):
    messages.warning(request, "Hero Banner utama tidak dapat dihapus karena hanya ada 1.")
    return redirect('landing:dashboard_hero')


# ==========================================
# MANAJEMEN EVENT TERDEKAT (ADMIN PORTAL)
# ==========================================
@staff_admin_required
def dashboard_event(request):
    event_list = EventTerdekat.objects.all().order_by('urutan', 'tanggal_event', 'id')
    form = EventTerdekatForm()

    # Modal hapus via ?hapus=ID
    delete_event = None
    hapus_id = request.GET.get('hapus')
    if hapus_id:
        delete_event = get_object_or_404(EventTerdekat, id=hapus_id)

    # Modal edit via ?edit=ID
    edit_event = None
    edit_form = None
    edit_id = request.GET.get('edit')
    if edit_id:
        edit_event = get_object_or_404(EventTerdekat, id=edit_id)
        edit_form = EventTerdekatForm(instance=edit_event)

    context = {
        'event_list': event_list,
        'form': form,
        'delete_event': delete_event,
        'edit_event': edit_event,
        'edit_form': edit_form,
        'total_event': event_list.count(),
        'total_aktif': event_list.filter(is_active=True).count(),
    }
    return render(request, 'landing/admin/dashboard_event.html', context)


@staff_admin_required
@require_POST
def event_create(request):
    form = EventTerdekatForm(request.POST, request.FILES)
    if form.is_valid():
        event = form.save()
        auto_translate_instance(event, ['kategori', 'lokasi'])
        catat_log(request, request.user, f"Menambahkan Event Terdekat: '{event.nama_mahasiswa} ({event.kategori})'", "Data event berhasil ditambahkan")
        messages.success(request, f"Event '{event.nama_mahasiswa}' berhasil ditambahkan!")
    else:
        messages.error(request, "Gagal menambahkan event. Periksa isian form dan ukuran poster flyer (maksimal 5 MB).")
    return redirect('landing:dashboard_event')


@staff_admin_required
@require_POST
def event_update(request, pk):
    event = get_object_or_404(EventTerdekat, pk=pk)
    form = EventTerdekatForm(request.POST, request.FILES, instance=event)
    if form.is_valid():
        event = form.save()
        auto_translate_instance(event, ['kategori', 'lokasi'])
        catat_log(request, request.user, f"Memperbarui Event Terdekat: '{event.nama_mahasiswa}'", "Data event diperbarui")
        messages.success(request, f"Event '{event.nama_mahasiswa}' berhasil diperbarui!")
    else:
        messages.error(request, "Gagal memperbarui event. Periksa isian form dan ukuran poster flyer.")
    return redirect('landing:dashboard_event')


@staff_admin_required
@require_POST
def event_delete(request, pk):
    event = get_object_or_404(EventTerdekat, pk=pk)
    nama = event.nama_mahasiswa
    event.delete()
    catat_log(request, request.user, f"Menghapus Event Terdekat: '{nama}'", "Data event dihapus")
    messages.success(request, f"Event '{nama}' berhasil dihapus!")
    return redirect('landing:dashboard_event')

