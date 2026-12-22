/* FORESTGUARD shared client-side utilities */

window.FG = {
  toast(message, type = "success") {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, 3800);
  },

  async apiFetch(url, options = {}) {
    const opts = {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    };
    const resp = await fetch(url, opts);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.error || `Request failed (${resp.status})`);
    }
    return data;
  },

  escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  },

  severityBadgeClass(severity) {
    const s = (severity || "").toLowerCase();
    if (s === "critical") return "badge-critical";
    if (s === "high") return "badge-high";
    if (s === "medium") return "badge-medium";
    return "badge-low";
  },

  statusBadgeClass(status) {
    const s = (status || "").toLowerCase().replace(/\s+/g, "-");
    if (["active", "online", "resolved"].includes(s)) return "badge-active";
    if (["new", "critical"].includes(s)) return "badge-critical";
    if (["maintenance", "degraded", "pending-review", "low-light"].includes(s)) return "badge-warning";
    if (["acknowledged", "under-investigation", "in-progress"].includes(s)) return "badge-medium";
    return "badge-offline";
  },

  openModal(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.add("open");
  },

  closeModal(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.remove("open");
  },

  async refreshNotifications() {
    const listEl = document.getElementById("notifList");
    const badgeEl = document.getElementById("notifBadge");
    if (!listEl || !badgeEl) return;

    try {
      const data = await FG.apiFetch("/api/notifications");
      const count = data.unread_count || 0;
      badgeEl.textContent = count > 9 ? "9+" : String(count);
      badgeEl.classList.toggle("hidden", count === 0);

      if (!data.notifications.length) {
        listEl.innerHTML = `<div style="padding:18px;text-align:center;color:var(--fg-text-subtle);font-size:12.5px;">No notifications available.</div>`;
        return;
      }

      listEl.innerHTML = data.notifications
        .map(
          (n) => `
          <div class="notif-item ${n.is_read ? "" : "unread"}" data-notif-id="${n.id}" data-alert-id="${FG.escapeHtml(n.alert_id || "")}">
            <div class="notif-item-title">
              <span>${FG.escapeHtml(n.title)}</span>
              <span class="badge ${FG.severityBadgeClass(n.severity)}">${FG.escapeHtml(n.severity)}</span>
            </div>
            <div class="notif-item-msg">${FG.escapeHtml(n.message)}</div>
            <div class="notif-item-meta">
              <span>${FG.escapeHtml(n.created_at)}</span>
              <span>${n.is_read ? "Read" : "Unread"}</span>
            </div>
          </div>`
        )
        .join("");

      listEl.querySelectorAll(".notif-item").forEach((item) => {
        item.addEventListener("click", async () => {
          const nid = item.getAttribute("data-notif-id");
          const aid = item.getAttribute("data-alert-id");
          try {
            await FG.apiFetch(`/api/notifications/${nid}/read`, { method: "POST" });
            FG.refreshNotifications();
            if (aid) window.location.href = `/alerts?alert=${encodeURIComponent(aid)}`;
          } catch (err) {
            FG.toast(err.message, "error");
          }
        });
      });
    } catch (_err) {
      // Ignore silent polling errors when unauthenticated
    }
  },
};

document.addEventListener("DOMContentLoaded", () => {
  // Live date and time in top bar
  const clockEl = document.getElementById("liveClock");
  function updateClock() {
    if (!clockEl) return;
    const now = new Date();
    clockEl.textContent = now.toLocaleString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: true,
    });
  }
  updateClock();
  setInterval(updateClock, 1000);

  // Mobile sidebar toggle
  const menuBtn = document.getElementById("mobileMenuBtn");
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  if (menuBtn && sidebar && backdrop) {
    menuBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("open");
    });
    backdrop.addEventListener("click", () => {
      sidebar.classList.remove("open");
      backdrop.classList.remove("open");
    });
  }

  // Notification dropdown toggle
  const notifBtn = document.getElementById("notifBtn");
  const notifDropdown = document.getElementById("notifDropdown");
  if (notifBtn && notifDropdown) {
    notifBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const willOpen = !notifDropdown.classList.contains("open");
      notifDropdown.classList.toggle("open");
      if (willOpen) FG.refreshNotifications();
    });
    document.addEventListener("click", (e) => {
      if (!notifDropdown.contains(e.target) && !notifBtn.contains(e.target)) {
        notifDropdown.classList.remove("open");
      }
    });
  }

  // Mark all notifications read
  const markAllBtn = document.getElementById("markAllReadBtn");
  if (markAllBtn) {
    markAllBtn.addEventListener("click", async () => {
      try {
        await FG.apiFetch("/api/notifications/read-all", { method: "POST" });
        FG.refreshNotifications();
        FG.toast("All notifications marked as read.");
      } catch (err) {
        FG.toast(err.message, "error");
      }
    });
  }

  // Close modals on backdrop click or Escape
  document.querySelectorAll(".modal-backdrop").forEach((m) => {
    m.addEventListener("click", (e) => {
      if (e.target === m) m.classList.remove("open");
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-backdrop.open").forEach((m) => m.classList.remove("open"));
    }
  });

  // Load initial notifications if logged in
  if (document.getElementById("notifBadge")) {
    FG.refreshNotifications();
    setInterval(FG.refreshNotifications, 30000);
  }
});
