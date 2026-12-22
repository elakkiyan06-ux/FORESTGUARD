/* Static GitHub Pages demo shim for FORESTGUARD (keeps main branch pure Python Flask) */
(function () {
  const STORAGE_KEY = "fg_gh_pages_state_v3";
  const AUTH_KEY = "fg_gh_pages_auth_v1";

  function fixStaticPaths(obj) {
    if (typeof obj === "string") {
      return obj.replace(/^\/static\//, "static/");
    }
    if (Array.isArray(obj)) return obj.map(fixStaticPaths);
    if (obj && typeof obj === "object") {
      const out = {};
      for (const [k, v] of Object.entries(obj)) out[k] = fixStaticPaths(v);
      return out;
    }
    return obj;
  }

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) return JSON.parse(raw);
    } catch (_e) {}
    return fixStaticPaths(window.__FG_DEMO_DATA__);
  }

  function saveState(state) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch (_e) {}
  }

  const state = loadState();

  function getAuthUser() {
    try {
      const raw = sessionStorage.getItem(AUTH_KEY);
      if (raw) return JSON.parse(raw);
    } catch (_e) {}
    return {
      full_name: "Administrator",
      email: "admin@forestguard.gov",
      role: "Administrator",
    };
  }

  function nowStr() {
    const d = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  }

  // Patch login page form when on index.html / login.html
  document.addEventListener("DOMContentLoaded", () => {
    const loginForm = document.getElementById("loginForm");
    if (loginForm) {
      loginForm.addEventListener(
        "submit",
        (e) => {
          e.preventDefault();
          e.stopImmediatePropagation();
          const idVal = (document.getElementById("identifier")?.value || "").trim().toLowerCase();
          const passVal = document.getElementById("password")?.value || "";
          const roleVal = document.getElementById("role")?.value || "Forest Officer";
          const errBox = document.getElementById("clientError");

          const validAdmin =
            (idVal === "admin@forestguard.gov" || idVal === "admin") && passVal === "Admin@2026";
          const validOfficer =
            (idVal === "officer@forestguard.gov" || idVal === "officer") && passVal === "Officer@2026";

          if (!validAdmin && !validOfficer) {
            if (errBox) {
              errBox.style.display = "block";
              errBox.textContent =
                "Invalid demo credentials. Click Fill next to Forest Officer or Administrator below.";
            }
            return;
          }

          sessionStorage.setItem(
            AUTH_KEY,
            JSON.stringify({
              full_name: validAdmin ? "System Administrator" : "Range Forest Officer",
              email: validAdmin ? "admin@forestguard.gov" : "officer@forestguard.gov",
              role: validAdmin ? "Administrator" : roleVal,
            })
          );
          window.location.href = "dashboard.html";
        },
        true
      );
      return;
    }

    // Update topbar user info if logged in as Officer
    const user = getAuthUser();
    const userNameEl = document.querySelector(".user-name");
    const userRoleEl = document.querySelector(".user-role");
    const avatarEl = document.querySelector(".user-avatar");
    if (userNameEl && user.full_name) userNameEl.textContent = user.full_name;
    if (userRoleEl && user.role) userRoleEl.textContent = user.role;
    if (avatarEl && user.full_name) avatarEl.textContent = user.full_name.slice(0, 2).toUpperCase();

    // Handle CSV export button in static demo mode
    document.querySelectorAll('a[href="#export-csv"]').forEach((link) => {
      link.addEventListener("click", (e) => {
        e.preventDefault();
        const blob = new Blob([state.csvExport || ""], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "forestguard_incidents_report.csv";
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
      });
    });

    // Rewrite notification clicks that may navigate to /alerts
    document.addEventListener("click", (e) => {
      const target = e.target.closest("a[href]");
      if (!target) return;
      const href = target.getAttribute("href");
      if (href && href.startsWith("/")) {
        const clean = href.replace(/^\//, "");
        if (clean.startsWith("alerts?")) {
          e.preventDefault();
          window.location.href = "alerts.html?" + clean.split("?")[1];
        } else if (clean.startsWith("monitoring?")) {
          e.preventDefault();
          window.location.href = "monitoring.html?" + clean.split("?")[1];
        }
      }
    });
  });

  const FG_REF = typeof window.FG === "object" && window.FG ? window.FG : (typeof FG === "object" ? FG : null);
  if (FG_REF) {
    FG_REF.apiFetch = async function (rawUrl, options = {}) {
      const method = (options.method || "GET").toUpperCase();
      const body = options.body ? JSON.parse(options.body) : {};
      const urlObj = new URL(rawUrl, window.location.origin);
      const path = urlObj.pathname;

      if (path === "/api/dashboard/summary") {
        const alerts = state.alerts || [];
        const units = state.units || [];
        const summary = JSON.parse(JSON.stringify(state.dashboardSummary));
        summary.kpis.active_alerts = alerts.filter((a) => a.status !== "Resolved").length;
        summary.kpis.total_units = units.length;
        summary.kpis.active_units = units.filter((u) => u.status === "active").length;
        summary.kpis.offline_units = units.filter((u) => u.status === "offline").length;
        summary.unread_notifications = (state.notifications || []).filter((n) => !n.is_read).length;
        return summary;
      }

      if (path === "/api/units") {
        return { units: state.units };
      }

      if (path.startsWith("/api/units/")) {
        const uid = decodeURIComponent(path.split("/").pop());
        const unit = (state.units || []).find((u) => u.unit_id === uid) || state.units[0];
        const recent_alerts = (state.alerts || []).filter((a) => a.unit_id === uid).slice(0, 5);
        return { unit, recent_alerts };
      }

      if (path.startsWith("/api/monitoring/")) {
        const uid = decodeURIComponent(path.split("/").pop());
        return state.monitoringByUnit[uid] || Object.values(state.monitoringByUnit)[0];
      }

      if (path === "/api/alerts") {
        const q = (urlObj.searchParams.get("q") || "").toLowerCase();
        const st = urlObj.searchParams.get("status") || "all";
        const sev = urlObj.searchParams.get("severity") || "all";
        const alerts = (state.alerts || []).filter((a) => {
          if (st !== "all" && a.status !== st) return false;
          if (sev !== "all" && a.severity !== sev) return false;
          if (q) {
            const hay = `${a.alert_id} ${a.unit_id} ${a.location} ${a.assigned_officer_name || ""}`.toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        });
        return { alerts };
      }

      if (path.startsWith("/api/alerts/") && method === "GET") {
        const aid = decodeURIComponent(path.split("/").pop());
        const alert = (state.alerts || []).find((a) => a.alert_id === aid);
        if (!alert) throw new Error("Alert not found");
        return { alert };
      }

      if (path.endsWith("/acknowledge") && method === "POST") {
        const aid = decodeURIComponent(path.split("/")[3]);
        const alert = (state.alerts || []).find((a) => a.alert_id === aid);
        if (alert) {
          alert.status = "Acknowledged";
          saveState(state);
        }
        return { message: `Alert ${aid} acknowledged.` };
      }

      if (path.endsWith("/assign") && method === "POST") {
        const aid = decodeURIComponent(path.split("/")[3]);
        const alert = (state.alerts || []).find((a) => a.alert_id === aid);
        if (alert) {
          alert.assigned_officer_name = body.officer_name || "Range Forest Officer";
          if (alert.status === "New") alert.status = "Under Investigation";
          saveState(state);
        }
        return { message: `Officer assigned to ${aid}.` };
      }

      if (path.endsWith("/resolve") && method === "POST") {
        const aid = decodeURIComponent(path.split("/")[3]);
        const alert = (state.alerts || []).find((a) => a.alert_id === aid);
        if (alert) {
          alert.status = "Resolved";
          saveState(state);
        }
        return { message: `Alert ${aid} marked as resolved.` };
      }

      if (path === "/api/incidents") {
        const q = (urlObj.searchParams.get("q") || "").toLowerCase();
        const st = urlObj.searchParams.get("status") || "all";
        const page = Math.max(1, parseInt(urlObj.searchParams.get("page") || "1", 10));
        const perPage = Math.max(1, parseInt(urlObj.searchParams.get("per_page") || "8", 10));
        const filtered = (state.incidents || []).filter((i) => {
          if (st !== "all" && i.resolution_status !== st) return false;
          if (q) {
            const hay = `${i.incident_id} ${i.unit_id} ${i.location} ${i.assigned_officer_name || ""}`.toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        });
        const total = filtered.length;
        const totalPages = Math.max(1, Math.ceil(total / perPage));
        const slice = filtered.slice((page - 1) * perPage, page * perPage);
        return {
          incidents: slice,
          pagination: { page, per_page: perPage, total, total_pages: totalPages },
        };
      }

      if (path.startsWith("/api/incidents/") && method === "GET") {
        const iid = decodeURIComponent(path.split("/").pop());
        const incident = (state.incidents || []).find((i) => i.incident_id === iid);
        if (!incident) throw new Error("Incident not found");
        return { incident };
      }

      if (path === "/api/reports/analytics") {
        return state.analytics;
      }

      if (path === "/api/notifications" && method === "GET") {
        const unread_count = (state.notifications || []).filter((n) => !n.is_read).length;
        return { notifications: state.notifications || [], unread_count };
      }

      if (path.startsWith("/api/notifications/") && path.endsWith("/read") && method === "POST") {
        const nid = parseInt(path.split("/")[3], 10);
        const item = (state.notifications || []).find((n) => n.id === nid);
        if (item) {
          item.is_read = 1;
          saveState(state);
        }
        return { ok: true };
      }

      if (path === "/api/notifications/read-all" && method === "POST") {
        (state.notifications || []).forEach((n) => {
          n.is_read = 1;
        });
        saveState(state);
        return { ok: true };
      }

      if (path === "/api/demo/simulate-detection" && method === "POST") {
        const unit = (state.units || []).find((u) => u.status === "active") || state.units[0];
        const ts = nowStr();
        const aid = `ALT-${Math.floor(1000 + Math.random() * 8999)}`;
        const newAlert = {
          alert_id: aid,
          unit_id: unit.unit_id,
          unit_name: unit.name,
          location: unit.location,
          detected_at: ts,
          confidence: 94.6,
          severity: "Critical",
          status: "New",
          assigned_officer_name: null,
          notification_status: "In-app alert sent (GitHub Pages Demo)",
          image_path: "static/images/camera-elephant-day.png",
          notes: "Simulated detection event generated in GitHub Pages Demo Mode.",
        };
        state.alerts.unshift(newAlert);
        state.dashboardSummary.kpis.detections_today += 1;
        const vals = state.dashboardSummary.trend.values;
        if (vals.length) vals[vals.length - 1] += 1;
        state.notifications.unshift({
          id: Date.now(),
          title: `Elephant Detected — ${unit.unit_id}`,
          message: `94.6% confidence detection at ${unit.location}`,
          severity: "Critical",
          alert_id: aid,
          is_read: 0,
          created_at: ts,
        });
        saveState(state);
        return { message: `Simulated detection ${aid} on ${unit.unit_id}.`, alert: newAlert };
      }

      if (path === "/api/settings" || path === "/api/settings/profile") {
        return { message: "Preferences saved in browser demo storage." };
      }

      return {};
    };
  }
})();
