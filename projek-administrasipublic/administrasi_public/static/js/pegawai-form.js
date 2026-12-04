/**
 * Kontrol dinamis formulir Data Dosen & Data Tendik:
 * - Memfilter pilihan Pangkat / Golongan berdasarkan Status Kepegawaian (PNS vs PPPK)
 * - Menyembunyikan & menonaktifkan NIP serta Pangkat / Golongan saat status Non-ASN
 * - Menjaga input angka identitas (NIP, NUPTK, NIDN, NIDK) tetap berupa digit string
 *   agar angka nol di awal selalu terjaga.
 */
(function () {
  "use strict";

  function syncKepegawaianFields() {
    var statusSelect = document.getElementById("id_status_kepegawaian");
    var nipWrapper = document.getElementById("field-wrapper-nip");
    var pangkatWrapper = document.getElementById("field-wrapper-pangkat");
    var nonAsnBanner = document.getElementById("non-asn-info-banner");
    var nipInput = document.getElementById("id_nip");
    var pangkatSelect = document.getElementById("id_pangkat_golongan");

    if (!statusSelect) return;

    var status = (statusSelect.value || "PNS").trim();
    var isNonAsn = status === "Non-ASN";

    if (nipWrapper) nipWrapper.classList.toggle("hidden", isNonAsn);
    if (pangkatWrapper) pangkatWrapper.classList.toggle("hidden", isNonAsn);
    if (nonAsnBanner) nonAsnBanner.classList.toggle("hidden", !isNonAsn);

    if (nipInput) {
      nipInput.disabled = isNonAsn;
    }

    if (pangkatSelect) {
      pangkatSelect.disabled = isNonAsn;

      if (isNonAsn) {
        pangkatSelect.value = "";
      } else {
        var placeholderOpt = pangkatSelect.querySelector('option[value=""]');
        if (placeholderOpt) {
          placeholderOpt.textContent =
            status === "PPPK"
              ? "-- Pilih Golongan PPPK (I–XVII) --"
              : "-- Pilih Pangkat / Golongan PNS --";
        }

        var selectedOpt = pangkatSelect.options[pangkatSelect.selectedIndex];
        var selectedKategori = selectedOpt ? selectedOpt.getAttribute("data-kategori") : null;
        if (selectedKategori && selectedKategori !== status) {
          pangkatSelect.value = "";
        }

        Array.prototype.forEach.call(pangkatSelect.options, function (opt) {
          if (!opt.value) {
            opt.hidden = false;
            opt.disabled = false;
            return;
          }
          var kategori = opt.getAttribute("data-kategori");
          var match = kategori === status;
          opt.hidden = !match;
          opt.disabled = !match;
        });
      }
    }
  }

  function enforceDigitsOnly(inputId) {
    var el = document.getElementById(inputId);
    if (!el) return;
    el.addEventListener("input", function () {
      var cleaned = this.value.replace(/\D/g, "");
      if (this.value !== cleaned) {
        this.value = cleaned;
      }
    });
  }

  function enforcePhoneCharacters(inputId) {
    var el = document.getElementById(inputId);
    if (!el) return;
    el.addEventListener("input", function () {
      var val = this.value;
      var hasLeadingPlus = val.charAt(0) === "+";
      var digits = val.replace(/\D/g, "");
      var formatted = (hasLeadingPlus ? "+" : "") + digits;
      if (val !== formatted) {
        this.value = formatted;
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    var statusSelect = document.getElementById("id_status_kepegawaian");
    if (statusSelect) {
      statusSelect.addEventListener("change", syncKepegawaianFields);
      syncKepegawaianFields();
    }

    enforceDigitsOnly("id_nip");
    enforceDigitsOnly("id_nuptk");
    enforceDigitsOnly("id_nidn");
    enforceDigitsOnly("id_nidk");
    enforcePhoneCharacters("id_no_hp");
  });
})();
