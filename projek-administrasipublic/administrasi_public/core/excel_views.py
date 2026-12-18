import io
import json
from datetime import datetime
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import redirect, render
import openpyxl

from core.models import Berita, Event, Galeri, TenagaPendidik
from core.security_views import _is_admin_role
from users.models import AuditLog, User


ENTITY_CONFIG = {
    'berita': {
        'label': 'Berita',
        'columns': ['id', 'judul', 'isi'],
        'example': ['', 'Contoh Judul Berita Prodi', 'Isi ringkas berita kegiatan program studi.'],
        'unique_key': 'id',
    },
    'dosen': {
        'label': 'Dosen',
        'columns': ['id', 'nama', 'nip', 'jabatan_fungsional', 'email'],
        'example': ['', 'Dr. Contoh Dosen, M.AP', '198001012005011001', 'Lektor Kepala', 'dosen@untad.ac.id'],
        'unique_key': 'nip',
    },
    'tendik': {
        'label': 'Tenaga Kependidikan',
        'columns': ['id', 'nama', 'nip', 'jabatan_fungsional', 'email'],
        'example': ['', 'Contoh Tendik, S.AP', '199001012015011002', 'Staf Akademik', 'tendik@untad.ac.id'],
        'unique_key': 'nip',
    },
    'user': {
        'label': 'Pengguna',
        'columns': ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'is_active'],
        'example': ['', 'contoh_user', 'user@untad.ac.id', 'Nama', 'Depan', 'USER', 'True'],
        'unique_key': 'username',
    },
    'galeri': {
        'label': 'Galeri',
        'columns': ['id', 'judul', 'urutan'],
        'example': ['', 'Kegiatan Kuliah Umum', '1'],
        'unique_key': 'id',
    },
    'event': {
        'label': 'Event',
        'columns': ['id', 'judul', 'slug', 'tanggal_mulai', 'lokasi', 'is_active'],
        'example': ['', 'Seminar Nasional Kebijakan Publik', 'seminar-nasional-2026', '2026-12-20', 'Aula FISIP UNTAD', 'True'],
        'unique_key': 'slug',
    },
}


def _get_queryset(entity, q=''):
    if entity == 'berita':
        qs = Berita.objects.all().order_by('-pk')
        if q:
            qs = qs.filter(Q(judul__icontains=q) | Q(isi__icontains=q))
        return qs
    if entity == 'dosen':
        qs = TenagaPendidik.objects.filter(jenis='dosen').order_by('nama')
        if q:
            qs = qs.filter(Q(nama__icontains=q) | Q(nip__icontains=q))
        return qs
    if entity == 'tendik':
        qs = TenagaPendidik.objects.filter(jenis='tendik').order_by('nama')
        if q:
            qs = qs.filter(Q(nama__icontains=q) | Q(nip__icontains=q))
        return qs
    if entity == 'user':
        qs = User.objects.all().order_by('-date_joined')
        if q:
            qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q))
        return qs
    if entity == 'galeri':
        qs = Galeri.objects.all().order_by('urutan', '-pk')
        if q:
            qs = qs.filter(judul__icontains=q)
        return qs
    if entity == 'event':
        qs = Event.objects.all().order_by('-tanggal_mulai')
        if q:
            qs = qs.filter(Q(judul__icontains=q) | Q(lokasi__icontains=q))
        return qs
    return None


def _workbook_response(wb, filename):
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    resp = HttpResponse(
        buf.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


@login_required
def excel_template(request, entity):
    if not _is_admin_role(request.user) or entity not in ENTITY_CONFIG:
        messages.error(request, 'Akses ditolak atau entitas tidak valid.')
        return redirect('admin_dashboard')

    cfg = ENTITY_CONFIG[entity]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = cfg['label'][:31]
    ws.append(cfg['columns'])
    ws.append(cfg['example'])
    return _workbook_response(wb, f"template_{entity}.xlsx")


@login_required
def excel_export(request, entity):
    if not _is_admin_role(request.user) or entity not in ENTITY_CONFIG:
        messages.error(request, 'Akses ditolak atau entitas tidak valid.')
        return redirect('admin_dashboard')

    cfg = ENTITY_CONFIG[entity]
    scope = request.GET.get('scope', 'all')
    q = request.GET.get('q', '').strip() if scope == 'filtered' else ''
    qs = _get_queryset(entity, q=q)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = cfg['label'][:31]
    ws.append(cfg['columns'])

    count = 0
    for obj in qs:
        row = []
        for col in cfg['columns']:
            val = getattr(obj, col, '')
            if isinstance(val, datetime):
                val = val.strftime('%Y-%m-%d %H:%M:%S')
            elif val is None:
                val = ''
            else:
                val = str(val)
            row.append(val)
        ws.append(row)
        count += 1

    AuditLog.objects.create(
        user=request.user,
        aksi='Export Excel',
        deskripsi=f"User {request.user.username} mengekspor {count} data {cfg['label']} (scope={scope}).",
    )
    return _workbook_response(wb, f"export_{entity}_{scope}.xlsx")


def _parse_bool(val, default=True):
    if val is None or str(val).strip() == '':
        return default
    return str(val).strip().lower() in ('1', 'true', 'ya', 'yes', 'aktif')


@login_required
def excel_import(request, entity):
    if not _is_admin_role(request.user) or entity not in ENTITY_CONFIG:
        messages.error(request, 'Akses ditolak atau entitas tidak valid.')
        return redirect('admin_dashboard')

    cfg = ENTITY_CONFIG[entity]
    preview = None

    if request.method == 'POST':
        if request.POST.get('confirm_import') == '1':
            raw_rows = request.POST.get('rows_json', '[]')
            try:
                rows = json.loads(raw_rows)
                with transaction.atomic():
                    created_cnt = 0
                    updated_cnt = 0
                    for r in rows:
                        action = r.get('_action')
                        if entity == 'berita':
                            if action == 'update':
                                obj = Berita.objects.get(pk=int(r['id']))
                                obj.judul = r['judul']
                                obj.isi = r['isi']
                                obj.save()
                                updated_cnt += 1
                            else:
                                Berita.objects.create(judul=r['judul'], isi=r['isi'], penulis=request.user)
                                created_cnt += 1
                        elif entity in ('dosen', 'tendik'):
                            jenis = 'dosen' if entity == 'dosen' else 'tendik'
                            obj = None
                            if r.get('id'):
                                obj = TenagaPendidik.objects.filter(pk=int(r['id']), jenis=jenis).first()
                            elif r.get('nip'):
                                obj = TenagaPendidik.objects.filter(nip=r['nip'], jenis=jenis).first()
                            if obj:
                                obj.nama = r['nama']
                                obj.nip = r['nip']
                                obj.jabatan_fungsional = r.get('jabatan_fungsional', '')
                                obj.email = r.get('email', '')
                                obj.save()
                                updated_cnt += 1
                            else:
                                TenagaPendidik.objects.create(
                                    jenis=jenis,
                                    nama=r['nama'],
                                    nip=r['nip'],
                                    jabatan_fungsional=r.get('jabatan_fungsional', ''),
                                    email=r.get('email', ''),
                                )
                                created_cnt += 1
                        elif entity == 'user':
                            obj = None
                            if r.get('id'):
                                obj = User.objects.filter(pk=int(r['id'])).first()
                            elif r.get('username'):
                                obj = User.objects.filter(username=r['username']).first()
                            if obj:
                                obj.email = r.get('email', obj.email)
                                obj.first_name = r.get('first_name', obj.first_name)
                                obj.last_name = r.get('last_name', obj.last_name)
                                if r.get('role') in dict(User.Role.choices):
                                    obj.role = r['role']
                                obj.is_active = _parse_bool(r.get('is_active'), obj.is_active)
                                obj.save()
                                updated_cnt += 1
                            else:
                                new_u = User(
                                    username=r['username'],
                                    email=r.get('email', ''),
                                    first_name=r.get('first_name', ''),
                                    last_name=r.get('last_name', ''),
                                    role=r['role'] if r.get('role') in dict(User.Role.choices) else User.Role.USER,
                                    is_active=_parse_bool(r.get('is_active'), True),
                                )
                                new_u.set_unusable_password()
                                new_u.save()
                                created_cnt += 1
                        elif entity == 'galeri':
                            if action == 'update':
                                obj = Galeri.objects.get(pk=int(r['id']))
                                obj.judul = r['judul']
                                obj.urutan = int(r.get('urutan') or 0)
                                obj.save()
                                updated_cnt += 1
                            else:
                                Galeri.objects.create(judul=r['judul'], urutan=int(r.get('urutan') or 0))
                                created_cnt += 1
                        elif entity == 'event':
                            obj = None
                            if r.get('id'):
                                obj = Event.objects.filter(pk=int(r['id'])).first()
                            elif r.get('slug'):
                                obj = Event.objects.filter(slug=r['slug']).first()
                            if obj:
                                obj.judul = r['judul']
                                obj.tanggal_mulai = r['tanggal_mulai']
                                obj.lokasi = r.get('lokasi', '')
                                obj.is_active = _parse_bool(r.get('is_active'), True)
                                obj.save()
                                updated_cnt += 1
                            else:
                                Event.objects.create(
                                    judul=r['judul'],
                                    slug=r['slug'],
                                    tanggal_mulai=r['tanggal_mulai'],
                                    lokasi=r.get('lokasi', ''),
                                    is_active=_parse_bool(r.get('is_active'), True),
                                )
                                created_cnt += 1

                    AuditLog.objects.create(
                        user=request.user,
                        aksi='Import Excel',
                        deskripsi=f"User {request.user.username} mengimpor {cfg['label']}: {created_cnt} baru, {updated_cnt} diperbarui.",
                    )
                messages.success(request, f"Import berhasil: {created_cnt} data baru, {updated_cnt} data diperbarui.")
                return redirect('admin_dashboard')
            except Exception as e:
                messages.error(request, f"Import dibatalkan karena kesalahan validasi: {e}")
                return redirect('excel_import', entity=entity)

        # Pratinjau file Excel
        excel_file = request.FILES.get('file')
        if not excel_file or not excel_file.name.lower().endswith('.xlsx'):
            messages.error(request, 'Harap unggah file berformat .xlsx.')
            return redirect('excel_import', entity=entity)

        try:
            wb = openpyxl.load_workbook(excel_file, data_only=True)
            ws = wb.active
            all_rows = list(ws.iter_rows(values_only=True))
            if len(all_rows) < 2:
                messages.error(request, 'File Excel kosong atau tidak memiliki baris data.')
                return redirect('excel_import', entity=entity)

            headers = [str(h).strip() if h is not None else '' for h in all_rows[0]]
            valid_rows = []
            errors = []
            new_count = 0
            update_count = 0

            for idx, raw in enumerate(all_rows[1:], start=2):
                if all(v is None or str(v).strip() == '' for v in raw):
                    continue
                row_dict = {headers[i]: (str(raw[i]).strip() if i < len(raw) and raw[i] is not None else '') for i in range(len(headers))}

                # Validasi dasar per entitas
                row_err = None
                if entity == 'berita' and not row_dict.get('judul'):
                    row_err = 'Kolom judul wajib diisi.'
                elif entity in ('dosen', 'tendik') and not row_dict.get('nama'):
                    row_err = 'Kolom nama wajib diisi.'
                elif entity == 'user' and not row_dict.get('username'):
                    row_err = 'Kolom username wajib diisi.'
                elif entity == 'galeri' and not row_dict.get('judul'):
                    row_err = 'Kolom judul wajib diisi.'
                elif entity == 'event' and (not row_dict.get('judul') or not row_dict.get('tanggal_mulai')):
                    row_err = 'Kolom judul dan tanggal_mulai wajib diisi.'

                if row_err:
                    errors.append({'row': idx, 'message': row_err})
                    continue

                is_update = False
                if row_dict.get('id') and row_dict['id'].isdigit():
                    is_update = True
                elif entity in ('dosen', 'tendik') and row_dict.get('nip') and TenagaPendidik.objects.filter(nip=row_dict['nip']).exists():
                    is_update = True
                elif entity == 'user' and row_dict.get('username') and User.objects.filter(username=row_dict['username']).exists():
                    is_update = True
                elif entity == 'event' and row_dict.get('slug') and Event.objects.filter(slug=row_dict['slug']).exists():
                    is_update = True

                row_dict['_action'] = 'update' if is_update else 'new'
                if is_update:
                    update_count += 1
                else:
                    new_count += 1
                valid_rows.append(row_dict)

            preview = {
                'new_count': new_count,
                'update_count': update_count,
                'errors': errors,
                'rows_json': json.dumps(valid_rows),
            }
        except Exception as e:
            messages.error(request, f'Gagal membaca file Excel: {e}')

    return render(request, 'core/admin/excel_import.html', {
        'entity': entity,
        'cfg': cfg,
        'preview': preview,
    })
