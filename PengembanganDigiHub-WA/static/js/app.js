/**
 * DigiHub WA — Core Client-Side Interactions
 * Handles Dark/Light Mode persistence, Mobile Drawer, Toasts, Confirm Modal,
 * Copy-to-Clipboard, and Form Submit Loading States.
 */
(function () {
  const THEME_STORAGE_KEY = "digihub_theme";

  // 1. Dark / Light Mode Toggle (persisted in localStorage)
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_STORAGE_KEY, theme);
    const icon = document.getElementById("themeToggleIcon");
    const label = document.getElementById("themeToggleLabel");
    if (icon) {
      icon.className = theme === "dark" ? "fa-solid fa-sun" : "fa-solid fa-moon";
    }
    if (label) {
      label.textContent = theme === "dark" ? "Light" : "Dark";
    }
  }

  const savedTheme = localStorage.getItem(THEME_STORAGE_KEY) || "light";
  applyTheme(savedTheme);

  document.addEventListener("DOMContentLoaded", function () {
    const themeBtn = document.getElementById("themeToggleBtn");
    if (themeBtn) {
      themeBtn.addEventListener("click", function () {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        applyTheme(current === "dark" ? "light" : "dark");
      });
    }

    // 2. Mobile Sidebar Drawer
    const sidebar = document.getElementById("appSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const openDrawerBtn = document.getElementById("openDrawerBtn");
    const closeDrawerBtn = document.getElementById("closeDrawerBtn");

    function toggleDrawer(open) {
      if (!sidebar || !backdrop) return;
      sidebar.classList.toggle("open", open);
      backdrop.classList.toggle("open", open);
    }

    if (openDrawerBtn) openDrawerBtn.addEventListener("click", () => toggleDrawer(true));
    if (closeDrawerBtn) closeDrawerBtn.addEventListener("click", () => toggleDrawer(false));
    if (backdrop) backdrop.addEventListener("click", () => toggleDrawer(false));

    // 3. Auto-dismiss Toast Notifications
    document.querySelectorAll(".toast[data-autohide='true']").forEach(function (toastEl) {
      setTimeout(function () {
        toastEl.remove();
      }, 5000);
    });

    // 4. Form Submit Loading Spinner + Disable Button
    document.querySelectorAll("form[data-loading='true']").forEach(function (form) {
      form.addEventListener("submit", function () {
        const submitBtn = form.querySelector("button[type='submit']");
        if (submitBtn && !submitBtn.disabled) {
          submitBtn.disabled = true;
          const loadingText = submitBtn.getAttribute("data-loading-text") || "Memproses...";
          submitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> ' + loadingText;
        }
      });
    });

    // 5. Confirmation Modal
    const modal = document.getElementById("confirmModal");
    const modalTitle = document.getElementById("confirmModalTitle");
    const modalMessage = document.getElementById("confirmModalMessage");
    const modalConfirmBtn = document.getElementById("confirmModalSubmit");
    const modalCancelBtn = document.getElementById("confirmModalCancel");
    let pendingForm = null;

    document.querySelectorAll("[data-confirm]").forEach(function (trigger) {
      trigger.addEventListener("click", function (event) {
        event.preventDefault();
        pendingForm = trigger.closest("form");
        if (modalTitle) {
          modalTitle.textContent = trigger.getAttribute("data-confirm-title") || "Konfirmasi Tindakan";
        }
        if (modalMessage) {
          modalMessage.textContent = trigger.getAttribute("data-confirm") || "Apakah Anda yakin ingin melanjutkan?";
        }
        if (modal) modal.classList.add("open");
      });
    });

    if (modalCancelBtn && modal) {
      modalCancelBtn.addEventListener("click", function () {
        modal.classList.remove("open");
        pendingForm = null;
      });
    }

    if (modalConfirmBtn && modal) {
      modalConfirmBtn.addEventListener("click", function () {
        modal.classList.remove("open");
        if (pendingForm) pendingForm.submit();
      });
    }

    // 6. Quick Menu Modal (Ctrl + K)
    const quickModal = document.getElementById("quickMenuModal");
    const quickBtn = document.getElementById("openQuickMenuBtn");
    const quickClose = document.getElementById("closeQuickMenuBtn");

    function toggleQuickMenu(open) {
      if (!quickModal) return;
      quickModal.classList.toggle("open", open);
    }

    if (quickBtn) quickBtn.addEventListener("click", () => toggleQuickMenu(true));
    if (quickClose) quickClose.addEventListener("click", () => toggleQuickMenu(false));
    if (quickModal) {
      quickModal.addEventListener("click", function (e) {
        if (e.target === quickModal) toggleQuickMenu(false);
      });
    }

    document.addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        toggleQuickMenu(true);
      } else if (e.key === "Escape") {
        toggleQuickMenu(false);
      }
    });
  });

  // 6. Global Toast & Copy Helper
  window.showToast = function (message, type) {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = "toast toast-" + (type || "success");
    toast.innerHTML =
      '<span>' + message + '</span>' +
      '<button type="button" class="toast-close" aria-label="Tutup"><i class="fa-solid fa-xmark"></i></button>';
    toast.querySelector(".toast-close").addEventListener("click", () => toast.remove());
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 4000);
  };

  window.copyText = function (text, label) {
    if (!navigator.clipboard) return;
    navigator.clipboard.writeText(text).then(function () {
      window.showToast((label || "Teks") + " berhasil disalin ke clipboard.", "success");
    });
  };
})();
