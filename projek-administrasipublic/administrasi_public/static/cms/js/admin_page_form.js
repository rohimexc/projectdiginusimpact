/* Dynamic Form Fields based on Content Type in Django Admin */
document.addEventListener('DOMContentLoaded', function() {
    const contentTypeSelect = document.getElementById('id_content_type');
    if (!contentTypeSelect) return;

    const sectionHtml = document.querySelector('fieldset.cms-section-html');
    const sectionPdf = document.querySelector('fieldset.cms-section-pdf');
    const sectionDownload = document.querySelector('fieldset.cms-section-download');
    const sectionRedirect = document.querySelector('fieldset.cms-section-redirect');

    const rowHtml = document.querySelector('.form-row.field-html_content') || document.querySelector('.field-html_content');
    const rowPdf = document.querySelector('.form-row.field-pdf_file') || document.querySelector('.field-pdf_file');
    const rowExternal = document.querySelector('.form-row.field-external_url') || document.querySelector('.field-external_url');
    const rowInternal = document.querySelector('.form-row.field-internal_url') || document.querySelector('.field-internal_url');
    const rowDownload = document.querySelector('.form-row.field-file_download') || document.querySelector('.field-file_download');
    const rowMetaDesc = document.querySelector('.form-row.field-meta_description') || document.querySelector('.field-meta_description');
    const rowBanner = document.querySelector('.form-row.field-banner_image') || document.querySelector('.field-banner_image');

    // Contextual helper badge below Content Type
    let helperBox = document.getElementById('cms-content-type-hint');
    if (!helperBox) {
        helperBox = document.createElement('div');
        helperBox.id = 'cms-content-type-hint';
        helperBox.className = 'cms-type-hint';
        const rowContentType = contentTypeSelect.closest('.form-row, .field-content_type') || contentTypeSelect.parentElement;
        if (rowContentType) {
            rowContentType.appendChild(helperBox);
        }
    }

    const hints = {
        html: 'HTML Content: Halaman web lengkap dengan editor visual CKEditor 5, subjudul, dan gambar banner opsional.',
        pdf: 'PDF Preview: Mengunggah file PDF (.pdf) untuk ditampilkan langsung di dalam penampil dokumen website.',
        external_link: 'External Link: Mengarahkan pengunjung secara otomatis ke situs eksternal (wajib diawali http:// atau https://).',
        internal_link: 'Internal Link: Mengarahkan pengunjung ke rute halaman internal website (wajib diawali /, contoh: /berita/).',
        file_download: 'File Download: Pengunjung langsung mengunduh berkas ketika tautan menu atau slug diklik.',
        dropdown_only: 'Dropdown Only: Hanya bertindak sebagai menu induk penampung submenu tanpa halaman tujuan.'
    };

    function setDisplay(el, visible) {
        if (el) el.style.display = visible ? '' : 'none';
    }

    function updateFieldVisibility() {
        const val = contentTypeSelect.value;

        setDisplay(sectionHtml, val === 'html');
        setDisplay(rowHtml, val === 'html');

        setDisplay(sectionPdf, val === 'pdf');
        setDisplay(rowPdf, val === 'pdf');

        setDisplay(sectionDownload, val === 'file_download');
        setDisplay(rowDownload, val === 'file_download');

        const isRedirect = (val === 'external_link' || val === 'internal_link');
        setDisplay(sectionRedirect, isRedirect);
        setDisplay(rowExternal, val === 'external_link');
        setDisplay(rowInternal, val === 'internal_link');

        // Subjudul & banner relevan untuk halaman konten (HTML / PDF)
        const isRenderablePage = (val === 'html' || val === 'pdf');
        setDisplay(rowMetaDesc, isRenderablePage);
        setDisplay(rowBanner, val === 'html');

        if (helperBox) {
            helperBox.textContent = hints[val] || '';
            helperBox.style.display = hints[val] ? 'block' : 'none';
        }
    }

    contentTypeSelect.addEventListener('change', updateFieldVisibility);
    updateFieldVisibility();
});
