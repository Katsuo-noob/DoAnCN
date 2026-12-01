/**
 * Events / Blocked IPs / Settings — AJAX handlers.
 * Dùng chung cho 3 template: blocked_ips.html, settings.html, events.html
 * Helper apiFetch/getCsrfToken giống dashboard.js — định nghĩa lại tại đây
 * để tránh phụ thuộc load order giữa 2 file JS.
 */
(function () {
  "use strict";

  // ============================================================
  // Helpers
  // ============================================================
  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  async function apiFetch(url, options) {
    options = options || {};
    const headers = Object.assign(
      { "Accept": "application/json" },
      options.headers || {}
    );
    const method = (options.method || "GET").toUpperCase();
    if (method !== "GET" && method !== "HEAD") {
      headers["X-CSRFToken"] = getCsrfToken();
      if (options.body && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
    }
    const resp = await fetch(url, Object.assign({}, options, { headers }));
    let data = null;
    try { data = await resp.json(); } catch (_) {}
    if (!resp.ok) {
      const err = new Error(
        (data && (data.error || data.message)) || `HTTP ${resp.status}`
      );
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function showAlert(containerId, type, message) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.className = `alert alert-${type} alert-dismissible fade show`;
    el.innerHTML =
      escapeHtml(message) +
      '<button type="button" class="btn-close" data-bs-dismiss="alert"></button>';
    el.classList.remove("d-none");
    // Tự ẩn sau 5s nếu success
    if (type === "success") {
      setTimeout(function () {
        el.classList.add("d-none");
      }, 5000);
    }
  }

  function escapeHtml(s) {
    if (s === null || s === undefined) return "";
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // ============================================================
  // 1. UNBLOCK IP — nút .btn-unblock trong blocked_ips.html
  // ============================================================
  function initUnblockButtons() {
    document.querySelectorAll(".btn-unblock").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        const ip = btn.dataset.ip;
        if (!ip) return;
        if (!confirm(`Bỏ block IP ${ip}?`)) return;

        const orig = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML =
          '<span class="spinner-border spinner-border-sm"></span>';

        try {
          const data = await apiFetch(
            "/api/unblock/" + encodeURIComponent(ip),
            { method: "POST" }
          );
          if (data.ok) {
            // Reload để tab/status hiển thị lại đúng
            window.location.reload();
          } else {
            alert("Unblock thất bại: " + (data.message || "unknown"));
            btn.disabled = false;
            btn.innerHTML = orig;
          }
        } catch (e) {
          alert("Lỗi unblock: " + e.message);
          btn.disabled = false;
          btn.innerHTML = orig;
        }
      });
    });
  }

  // ============================================================
  // 2. BLOCK IP MODAL — form trong #modalBlockIp
  // ============================================================
  function initBlockModal() {
    const btnSubmit = document.getElementById("btn-block-submit");
    if (!btnSubmit) return;

    btnSubmit.addEventListener("click", async function () {
      const ipEl = document.getElementById("block-ip-input");
      const minEl = document.getElementById("block-minutes-input");
      const reasonEl = document.getElementById("block-reason-input");
      const alertEl = document.getElementById("block-modal-alert");

      alertEl.classList.add("d-none");
      alertEl.textContent = "";

      const ip = (ipEl.value || "").trim();
      const minutes = parseInt(minEl.value, 10);
      const reason = (reasonEl.value || "").trim();

      // Validate client-side
      if (!ip) {
        alertEl.textContent = "Vui lòng nhập IP";
        alertEl.classList.remove("d-none");
        return;
      }
      if (!/^[0-9a-fA-F.:]+$/.test(ip)) {
        alertEl.textContent = "IP không hợp lệ";
        alertEl.classList.remove("d-none");
        return;
      }
      if (isNaN(minutes) || minutes < 1 || minutes > 10080) {
        alertEl.textContent = "Số phút phải trong 1..10080";
        alertEl.classList.remove("d-none");
        return;
      }

      const orig = btnSubmit.innerHTML;
      btnSubmit.disabled = true;
      btnSubmit.innerHTML =
        '<span class="spinner-border spinner-border-sm me-1"></span>Đang block...';

      try {
        await apiFetch("/api/block/" + encodeURIComponent(ip), {
          method: "POST",
          body: JSON.stringify({ minutes: minutes, reason: reason }),
        });
        // Đóng modal
        const modalEl = document.getElementById("modalBlockIp");
        const modal = bootstrap.Modal.getInstance(modalEl);
        if (modal) modal.hide();
        window.location.reload();
      } catch (e) {
        alertEl.textContent = "Lỗi: " + e.message;
        alertEl.classList.remove("d-none");
        btnSubmit.disabled = false;
        btnSubmit.innerHTML = orig;
      }
    });
  }

  // ============================================================
  // 3. SETTINGS FORM — lưu tất cả setting (loop AJAX)
  // ============================================================
  function initSettingsForm() {
    const form = document.getElementById("settings-form");
    const btnSave = document.getElementById("btn-save-settings");
    if (!form || !btnSave) return;

    btnSave.addEventListener("click", async function () {
      // Thu thập tất cả giá trị cần lưu
      const updates = [];

      // Radio monitor_mode
      const radio = form.querySelector('input[name="monitor_mode"]:checked');
      if (radio) updates.push({ key: "monitor_mode", value: radio.value });

      // Các input .setting-input (data-key)
      form.querySelectorAll(".setting-input").forEach(function (inp) {
        const k = inp.dataset.key;
        const v = (inp.value || "").trim();
        if (k && v !== "") updates.push({ key: k, value: v });
      });

      if (updates.length === 0) {
        showAlert("settings-alert", "warning", "Không có gì để lưu");
        return;
      }

      const orig = btnSave.innerHTML;
      btnSave.disabled = true;
      btnSave.innerHTML =
        '<span class="spinner-border spinner-border-sm me-1"></span>Đang lưu...';

      const errors = [];
      let success = 0;
      for (const u of updates) {
        try {
          await apiFetch("/api/update-setting", {
            method: "POST",
            body: JSON.stringify(u),
          });
          success++;
        } catch (e) {
          errors.push(`${u.key}: ${e.message}`);
        }
      }

      btnSave.disabled = false;
      btnSave.innerHTML = orig;

      if (errors.length === 0) {
        showAlert(
          "settings-alert",
          "success",
          `Đã lưu ${success}/${updates.length} cấu hình thành công`
        );
      } else {
        showAlert(
          "settings-alert",
          "danger",
          `Lưu ${success}/${updates.length} OK. Lỗi: ` + errors.join("; ")
        );
      }
    });
  }

  // ============================================================
  // 4. SWITCH MODEL — nút #btn-switch-model
  // ============================================================
  function initSwitchModel() {
    const btn = document.getElementById("btn-switch-model");
    const select = document.getElementById("active-model-select");
    if (!btn || !select) return;

    btn.addEventListener("click", async function () {
      const model = select.value;
      if (!confirm(`Đổi model sang "${model}"?`)) return;

      const orig = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML =
        '<span class="spinner-border spinner-border-sm me-1"></span>Đang đổi...';

      try {
        const data = await apiFetch("/api/switch-model", {
          method: "POST",
          body: JSON.stringify({ model: model }),
        });
        if (data.ok) {
          showAlert("settings-alert", "success", data.message || "Đổi model thành công");
          // Reload để label "Model hiện tại" cập nhật
          setTimeout(function () { window.location.reload(); }, 800);
        } else {
          showAlert("settings-alert", "danger", data.message || "Đổi model thất bại");
          btn.disabled = false;
          btn.innerHTML = orig;
        }
      } catch (e) {
        showAlert("settings-alert", "danger", "Lỗi đổi model: " + e.message);
        btn.disabled = false;
        btn.innerHTML = orig;
      }
    });
  }

  // ============================================================
  // Init tất cả handler
  // ============================================================
  document.addEventListener("DOMContentLoaded", function () {
    initUnblockButtons();
    initBlockModal();
    initSettingsForm();
    initSwitchModel();
  });

  window.__events = { apiFetch, getCsrfToken };
})();