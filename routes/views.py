"""Page rendering routes and CSV export for FORESTGUARD."""

import csv
import io
import os
from datetime import datetime
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    session,
    Response,
    request,
    send_from_directory,
    current_app,
)
from database.db import get_db
from routes.auth import login_required

views_bp = Blueprint("views", __name__)


def _get_officers(db):
    return db.execute(
        "SELECT id, full_name, role, badge_id, division FROM users WHERE is_active = 1 ORDER BY full_name"
    ).fetchall()


@views_bp.route("/")
def index():
    """Redirect authenticated users to dashboard, otherwise to login."""
    if "user_id" in session:
        return redirect(url_for("views.dashboard"))
    return redirect(url_for("auth.login"))


@views_bp.route("/dashboard")
@login_required
def dashboard():
    """Main command dashboard with KPIs, alerts, chart, map preview, and activity."""
    db = get_db()
    today_prefix = datetime.now().strftime("%Y-%m-%d")

    total_units = db.execute("SELECT COUNT(*) AS c FROM monitoring_units").fetchone()["c"]
    active_units = db.execute("SELECT COUNT(*) AS c FROM monitoring_units WHERE status = 'active'").fetchone()["c"]
    offline_units = db.execute("SELECT COUNT(*) AS c FROM monitoring_units WHERE status = 'offline'").fetchone()["c"]
    detections_today = db.execute(
        "SELECT COUNT(*) AS c FROM detection_events WHERE detected_at LIKE ?",
        (f"{today_prefix}%",),
    ).fetchone()["c"]
    active_alerts = db.execute(
        "SELECT COUNT(*) AS c FROM wildlife_alerts WHERE status != 'Resolved'"
    ).fetchone()["c"]
    avg_battery_row = db.execute("SELECT ROUND(AVG(battery_pct)) AS avg_b FROM monitoring_units").fetchone()
    avg_battery = int(avg_battery_row["avg_b"] or 0)

    recent_alerts = db.execute(
        """
        SELECT a.*, u.name AS unit_name
        FROM wildlife_alerts a
        LEFT JOIN monitoring_units u ON u.unit_id = a.unit_id
        ORDER BY a.detected_at DESC
        LIMIT 5
        """
    ).fetchall()

    units = db.execute(
        """
        SELECT u.*,
               (SELECT COUNT(*) FROM wildlife_alerts a WHERE a.unit_id = u.unit_id AND a.status != 'Resolved') AS open_alerts
        FROM monitoring_units u
        ORDER BY u.unit_id
        """
    ).fetchall()

    activities = db.execute(
        "SELECT * FROM activity_logs ORDER BY id DESC LIMIT 6"
    ).fetchall()

    return render_template(
        "dashboard.html",
        page_title="Dashboard",
        active_nav="dashboard",
        kpis={
            "total_units": total_units,
            "active_units": active_units,
            "detections_today": detections_today,
            "active_alerts": active_alerts,
            "avg_battery": avg_battery,
            "offline_units": offline_units,
        },
        recent_alerts=recent_alerts,
        units=units,
        activities=activities,
    )


@views_bp.route("/monitoring")
@login_required
def monitoring():
    """Live camera monitoring page prepared for Raspberry Pi 5 integration."""
    db = get_db()
    units = db.execute("SELECT * FROM monitoring_units ORDER BY unit_id").fetchall()
    selected_unit_id = request.args.get("unit", units[0]["unit_id"] if units else "")
    return render_template(
        "monitoring.html",
        page_title="Live Monitoring",
        active_nav="monitoring",
        units=units,
        selected_unit_id=selected_unit_id,
    )


@views_bp.route("/map")
@login_required
def boundary_map():
    """Interactive Leaflet.js OpenStreetMap forest boundary monitoring view."""
    db = get_db()
    units = db.execute("SELECT * FROM monitoring_units ORDER BY unit_id").fetchall()
    focus_unit = request.args.get("unit", "")
    return render_template(
        "map.html",
        page_title="Forest Boundary Map",
        active_nav="map",
        units=units,
        focus_unit=focus_unit,
    )


@views_bp.route("/alerts")
@login_required
def alerts():
    """Wildlife alert management console."""
    db = get_db()
    officers = _get_officers(db)
    focus_alert = request.args.get("alert", "")
    return render_template(
        "alerts.html",
        page_title="Wildlife Alerts",
        active_nav="alerts",
        officers=officers,
        focus_alert=focus_alert,
    )


@views_bp.route("/devices")
@login_required
def devices():
    """Device management and hardware telemetry table."""
    db = get_db()
    rows = db.execute(
        """
        SELECT u.*,
               d.battery_voltage, d.solar_watts, d.signal_strength,
               d.siren_status, d.speaker_status, d.warning_light_status,
               d.beacon_status, d.cpu_temp_c, d.storage_used_pct, d.uptime_hours
        FROM monitoring_units u
        LEFT JOIN device_status d ON d.id = (
            SELECT id FROM device_status ds WHERE ds.unit_id = u.unit_id ORDER BY ds.id DESC LIMIT 1
        )
        ORDER BY u.unit_id
        """
    ).fetchall()
    focus_unit = request.args.get("unit", "")
    return render_template(
        "devices.html",
        page_title="Device Management",
        active_nav="devices",
        devices=rows,
        focus_unit=focus_unit,
    )


@views_bp.route("/incidents")
@login_required
def incidents():
    """Searchable incident history page."""
    return render_template(
        "incidents.html",
        page_title="Incident History",
        active_nav="incidents",
    )


@views_bp.route("/reports")
@login_required
def reports():
    """Reports and analytics dashboard with CSV export and print."""
    return render_template(
        "reports.html",
        page_title="Reports & Analytics",
        active_nav="reports",
    )


@views_bp.route("/reports/export/csv")
@login_required
def export_reports_csv():
    """Download incident and alert summary report as CSV."""
    db = get_db()
    rows = db.execute(
        """
        SELECT incident_id, alert_id, unit_id, detection_date, detection_time,
               location, confidence, assigned_officer_name, response_time_mins,
               resolution_status, outcome_notes
        FROM incident_records
        ORDER BY detection_date DESC, detection_time DESC
        """
    ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Incident ID",
        "Alert ID",
        "Unit ID",
        "Detection Date",
        "Detection Time",
        "Location",
        "Confidence (%)",
        "Assigned Officer",
        "Response Time (mins)",
        "Resolution Status",
        "Outcome Notes",
    ])
    for r in rows:
        writer.writerow([
            r["incident_id"],
            r["alert_id"] or "N/A",
            r["unit_id"],
            r["detection_date"],
            r["detection_time"],
            r["location"],
            f"{r['confidence']:.1f}",
            r["assigned_officer_name"] or "Unassigned",
            r["response_time_mins"] if r["response_time_mins"] is not None else "Pending",
            r["resolution_status"],
            r["outcome_notes"] or "",
        ])

    filename = f"forestguard_report_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@views_bp.route("/settings")
@login_required
def settings():
    """Officer account, notification preferences, system info and device config."""
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    setting_rows = db.execute("SELECT * FROM system_settings ORDER BY category, setting_key").fetchall()
    settings_map = {r["setting_key"]: r["setting_value"] for r in setting_rows}
    units = db.execute("SELECT unit_id, name, zone, hardware_model, camera_model, ai_model, status FROM monitoring_units ORDER BY unit_id").fetchall()
    return render_template(
        "settings.html",
        page_title="Settings",
        active_nav="settings",
        user=user,
        settings=settings_map,
        units=units,
    )


@views_bp.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    """Serve uploaded detection images safely to authenticated officers only."""
    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    return send_from_directory(upload_dir, filename)
