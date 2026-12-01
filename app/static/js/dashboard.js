/**
 * Dashboard JavaScript — load stats + 2 biểu đồ + top IP.
 * Phụ thuộc: Chart.js (load trong base.html), apiFetch (định nghĩa bên dưới).
 */
(function () {
  "use strict";

  // ============================================================
  // Helper: gọi API kèm CSRF token cho method không phải GET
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
    try {
      data = await resp.json();
    } catch (_) {
      // body không phải JSON
    }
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

  // ============================================================
  // Format số có dấu phẩy
  // ============================================================
  function fmt(n) {
    if (n === null || n === undefined) return "—";
    return Number(n).toLocaleString("en-US");
  }

  // ============================================================
  // Biến toàn cục cho chart (destroy trước khi vẽ lại)
  // ============================================================
  let chartTimeline = null;
  let chartRisk = null;

  // ============================================================
  // 1. Load stats (4 card + badge)
  // ============================================================
  async function loadStats() {
    try {
      const data = await apiFetch("/api/stats");
      document.getElementById("stat-total-events").textContent = fmt(data.total_events);
      document.getElementById("stat-total-sqli").textContent   = fmt(data.total_sqli);
      document.getElementById("stat-total-normal").textContent = fmt(data.total_normal);
      document.getElementById("stat-total-blocked").textContent = fmt(data.total_blocked);

      const el24h = document.getElementById("stat-events-24h");
      if (el24h) el24h.textContent = fmt(data.events_24h);
      const elAlert = document.getElementById("stat-total-alert");
      if (elAlert) elAlert.textContent = fmt(data.total_alert);
      const elCrit = document.getElementById("stat-critical-24h");
      if (elCrit) elCrit.textContent = fmt(data.critical_24h);
    } catch (e) {
      console.error("[stats] Lỗi:", e.message);
    }
  }

  // ============================================================
  // 2. Line chart: Events 7 ngày
  // ============================================================
  async function loadTimeline() {
    const ctx = document.getElementById("chart-timeline");
    if (!ctx) return;
    try {
      const data = await apiFetch("/api/stats/timeline?days=7");
      if (chartTimeline) chartTimeline.destroy();
      chartTimeline = new Chart(ctx, {
        type: "line",
        data: {
          labels: data.labels,
          datasets: [
            {
              label: "Normal",
              data: data.normal,
              borderColor: "#0d6efd",
              backgroundColor: "rgba(13,110,253,0.1)",
              tension: 0.3,
              fill: true,
            },
            {
              label: "SQL Injection",
              data: data.sqli,
              borderColor: "#dc3545",
              backgroundColor: "rgba(220,53,69,0.1)",
              tension: 0.3,
              fill: true,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: {
            legend: { display: false },
            tooltip: { mode: "index", intersect: false },
          },
          scales: {
            y: { beginAtZero: true, ticks: { precision: 0 } },
          },
        },
      });
    } catch (e) {
      console.error("[timeline] Lỗi:", e.message);
    }
  }

  // ============================================================
  // 3. Pie chart: Risk Distribution
  // ============================================================
  async function loadRisk() {
    const ctx = document.getElementById("chart-risk");
    if (!ctx) return;
    try {
      const data = await apiFetch("/api/stats/risk-distribution");
      const total = data.low + data.medium + data.high + data.critical;
      if (chartRisk) chartRisk.destroy();

      if (total === 0) {
        // Không có data -> vẽ doughnut xám
        chartRisk = new Chart(ctx, {
          type: "doughnut",
          data: {
            labels: ["Chưa có dữ liệu"],
            datasets: [{ data: [1], backgroundColor: ["#e9ecef"] }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { position: "bottom" } },
          },
        });
        return;
      }

      chartRisk = new Chart(ctx, {
        type: "doughnut",
        data: {
          labels: ["Low", "Medium", "High", "Critical"],
          datasets: [{
            data: [data.low, data.medium, data.high, data.critical],
            backgroundColor: ["#198754", "#0dcaf0", "#ffc107", "#dc3545"],
            borderWidth: 1,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: "bottom" },
            tooltip: {
              callbacks: {
                label: function (ctx) {
                  const val = ctx.parsed;
                  const pct = total ? ((val / total) * 100).toFixed(1) : 0;
                  return `${ctx.label}: ${val} (${pct}%)`;
                },
              },
            },
          },
        },
      });
    } catch (e) {
      console.error("[risk] Lỗi:", e.message);
    }
  }

  // ============================================================
  // 4. Top IP tấn công
  // ============================================================
  async function loadTopIps() {
    const tbody = document.getElementById("tbody-top-ips");
    if (!tbody) return;
    try {
      const data = await apiFetch("/api/stats/top-ips?limit=5");
      if (!Array.isArray(data) || data.length === 0) {
        tbody.innerHTML =
          '<tr><td colspan="5" class="text-center text-muted py-3">Chưa có dữ liệu</td></tr>';
        return;
      }
      tbody.innerHTML = data.map(function (row, i) {
        const ratio = row.total > 0 ? (row.sqli / row.total) * 100 : 0;
        const badgeClass = ratio >= 50 ? "bg-danger" : "bg-warning text-dark";
        return (
          "<tr>" +
          "<td>" + (i + 1) + "</td>" +
          '<td><code class="small">' + escapeHtml(row.ip) + "</code></td>" +
          '<td class="text-end">' + fmt(row.total) + "</td>" +
          '<td class="text-end text-danger fw-semibold">' + fmt(row.sqli) + "</td>" +
          '<td class="text-end"><span class="badge ' + badgeClass + '">' +
          ratio.toFixed(1) + "%</span></td>" +
          "</tr>"
        );
      }).join("");
    } catch (e) {
      console.error("[top-ips] Lỗi:", e.message);
      tbody.innerHTML =
        '<tr><td colspan="5" class="text-center text-danger py-3">' +
        "Lỗi tải dữ liệu: " + escapeHtml(e.message) + "</td></tr>";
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
  // 5. Refresh tất cả
  // ============================================================
  async function refreshAll() {
    await Promise.all([loadStats(), loadTimeline(), loadRisk(), loadTopIps()]);
  }

  // ============================================================
  // Init
  // ============================================================
  document.addEventListener("DOMContentLoaded", function () {
    refreshAll();

    const btnRefresh = document.getElementById("btn-refresh");
    if (btnRefresh) {
      btnRefresh.addEventListener("click", async function () {
        const orig = btnRefresh.innerHTML;
        btnRefresh.disabled = true;
        btnRefresh.innerHTML =
          '<span class="spinner-border spinner-border-sm me-1"></span> Đang tải...';
        try {
          await refreshAll();
        } finally {
          btnRefresh.disabled = false;
          btnRefresh.innerHTML = orig;
        }
      });
    }
  });

  // Expose cho debug (tùy chọn)
  window.__dashboard = { apiFetch, refreshAll, getCsrfToken };
})();