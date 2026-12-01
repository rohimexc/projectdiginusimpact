from collections import defaultdict
from .models import Menu, is_cms_admin


def cms_navigation(request):
    """
    Context processor untuk menyediakan struktur menu navbar dinamis dari CMS ke seluruh template.
    Mendukung menu hirarki bertingkat (rekursif tanpa N+1 query).
    Menu nonaktif atau halaman berstatus Draft otomatis disembunyikan untuk pengunjung umum.
    Menghitung status `is_active_link` untuk menandai halaman yang sedang aktif di navbar.
    """
    user = getattr(request, 'user', None)
    is_admin = is_cms_admin(user)

    try:
        all_active_menus = list(
            Menu.objects.filter(is_active=True)
            .select_related('page', 'parent')
            .order_by('order', 'id')
        )

        def is_visible(item):
            # Menu terhubung ke Halaman CMS berstatus Draft hanya terlihat oleh admin/staf
            if item.page and item.page.status == 'draft' and not is_admin:
                return False
            return True

        current_path = getattr(request, 'path', '')

        def is_url_active(url):
            if not url or url == '#':
                return False
            u = url.strip().rstrip('/')
            c = current_path.strip().rstrip('/')
            if not u or u == '/':
                return c == '' or c == '/'
            if u.startswith('http://') or u.startswith('https://'):
                return False
            u_lower = u.lower()
            c_lower = c.lower()
            if c_lower == u_lower or c_lower.startswith(u_lower + '/'):
                return True
            return False

        # Kelompokkan berdasarkan parent_id agar hanya 1 query DB (bebas N+1)
        children_by_parent = defaultdict(list)
        visible_ids = set()
        for item in all_active_menus:
            if is_visible(item):
                children_by_parent[item.parent_id].append(item)
                visible_ids.add(item.id)

        def build_subtree(node, ancestors):
            node_active = is_url_active(node.get_url())
            child_nodes = []
            for child in children_by_parent.get(node.id, []):
                if child.id in ancestors:
                    continue
                built_child = build_subtree(child, ancestors | {child.id})
                if built_child.is_active_link:
                    node_active = True
                child_nodes.append(built_child)

            node.is_active_link = node_active
            node.children_list = child_nodes
            node.nested_children_list = child_nodes
            return node

        visible_menus = [
            build_subtree(root, {root.id})
            for root in children_by_parent.get(None, [])
        ]

        return {
            'cms_menus': visible_menus
        }
    except Exception:
        # Menghindari error saat migrasi database awal jika tabel belum terbuat
        return {
            'cms_menus': []
        }
