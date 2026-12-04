/**
 * Helper Inisialisasi Modular DataTables & Live Search Kartu Mobile di Admin Portal.
 * Memastikan seluruh tabel admin memakai konfigurasi pagination, bahasa, dan perilaku seragam.
 */
(function (window) {
  "use strict";

  if (window.jQuery && window.jQuery.fn && window.jQuery.fn.dataTable) {
    window.jQuery.fn.dataTable.ext.errMode = "none";
  }

  window.initAdminDataTable = function (selector, options) {
    if (!window.jQuery || !window.jQuery.fn || !window.jQuery.fn.DataTable) {
      return null;
    }

    var opts = options || {};
    var entity = opts.entityName || "data";
    var config = {
      lengthMenu: opts.lengthMenu || [
        [5, 10, 25, -1],
        [5, 10, 25, "Semua"],
      ],
      pageLength: opts.pageLength || 5,
      language: {
        search: opts.searchLabel || "Cari:",
        lengthMenu: opts.lengthMenuLabel || "Tampilkan _MENU_ data",
        info: "Menampilkan _START_ sampai _END_ dari _TOTAL_ " + entity,
        infoEmpty: "Menampilkan 0 " + entity,
        infoFiltered: "(disaring dari _MAX_ total " + entity + ")",
        zeroRecords: "Tidak ditemukan " + entity + " yang sesuai",
        paginate: {
          first: "Awal",
          last: "Akhir",
          next: "Berikutnya",
          previous: "Sebelumnya",
        },
        emptyTable: opts.emptyTable || "Belum ada " + entity + " tersimpan",
      },
    };

    if (opts.order) {
      config.order = opts.order;
    }
    if (opts.columnDefs) {
      config.columnDefs = opts.columnDefs;
    }

    return window.jQuery(selector).DataTable(config);
  };

  window.bindMobileCardSearch = function (inputSelector, cardSelector, emptySelector) {
    var input = document.querySelector(inputSelector);
    if (!input) return;

    var cards = document.querySelectorAll(cardSelector);
    var emptyEl = emptySelector ? document.querySelector(emptySelector) : null;

    input.addEventListener("input", function () {
      var keyword = (this.value || "").trim().toLowerCase();
      var visibleCount = 0;

      cards.forEach(function (card) {
        var haystack = (card.getAttribute("data-search") || "").toLowerCase();
        var match = !keyword || haystack.indexOf(keyword) !== -1;
        card.classList.toggle("hidden", !match);
        if (match) visibleCount++;
      });

      if (emptyEl) {
        emptyEl.classList.toggle("hidden", !(keyword.length > 0 && visibleCount === 0));
      }
    });
  };
})(window);
