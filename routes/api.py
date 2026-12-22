"""REST API endpoints for dashboard actions, analytics, demo mode, and Raspberry Pi hardware."""

import os
import random
from datetime import datetime, timedelta
from functools import wraps
from flask import Blueprint, jsonify, request, session, current_app
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename
from database.db import get_db
from routes.auth import login_required, role_required

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _allowed_file(filename):
    allowed = current_app.config["ALLOWED_IMAGE_EXTENSIONS"]
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed


def device_auth_required(view):
    """Authenticate Raspberry Pi monitoring units separately from officer login.

    Requires headers:
      X-Device-ID: unique unit_id (e.g., FG-UNIT-001)
      X-Device-Key: provisioned per-unit secret key
    """
    @wraps(view)
    def wrapped(*args, **kwargs):
        device_id = request.headers.get("X-Device-ID", "").strip()
        device_key = request.headers.get("X-Device-Key", "").strip()
        if not device_id or not device_key:
            return jsonify({"error": "Missing X-Device-ID or X-Device-Key header"}), 401

        db = get_db()
        unit = db.execute("SELECT * FROM monitoring_units WHERE unit_id = ?", (device_id,)).fetchone()
        if not unit or not check_password_hash(unit["api_key_hash"], device_key):
            return jsonify({"error": "Invalid device credentials"}), 403

        request.device_unit = unit
        return view(*args, **kwargs)
    return wrapped


# ---------------------------------------------------------------------------
# Officer Dashboard & Management APIs
# ---------------------------------------------------------------------------

@api_bp.route("/dashboard/summary")
@login_required
def dashboard_summary():
    """Return live KPI summary counts and 7-day detection trend."""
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
    avg_battery = int(
        (db.execute("SELECT ROUND(AVG(battery_pct)) AS b FROM monitoring_units").fetchone()["b"]) or 0
    )
    unread_notifications = db.execute(
        "SELECT COUNT(*) AS c FROM notifications WHERE is_read = 0"
    ).fetchone()["c"]

    labels = []
    values = []
    for i in range(6, -1, -1):
        d = datetime.now() - timedelta(days=i)
        d_str = d.strftime("%Y-%m-%d")
        labels.append(d.strftime("%b %d"))
        c = db.execute(
            "SELECT COUNT(*) AS c FROM detection_events WHERE detected_at LIKE ?",
            (f"{d_str}%",),
        ).fetchone()["c"]
        values.append(c)

    return jsonify({
        "kpis": {
            "total_units": total_units,
            "active_units": active_units,
            "detections_today": detections_today,
            "active_alerts": active_alerts,
            "avg_battery": avg_battery,
            "offline_units": offline_units,
        },
        "unread_notifications": unread_notifications,
        "trend": {"labels": labels, "values": values},
    })


@api_bp.route("/units")
@login_required
def list_units():
    """Return all monitoring units with latest hardware status and active alert flag."""
    db = get_db()
    rows = db.execute(
        """
        SELECT u.id, u.unit_id, u.name, u.location, u.zone, u.latitude, u.longitude,
               u.status, u.camera_status, u.connectivity_status, u.battery_pct,
               u.solar_status, u.last_communication, u.last_detection,
               u.hardware_model, u.camera_model, u.ai_model, u.is_demo,
               d.battery_voltage, d.solar_watts, d.signal_strength,
               d.siren_status, d.speaker_status, d.warning_light_status,
               d.beacon_status, d.cpu_temp_c, d.storage_used_pct, d.uptime_hours,
               (SELECT COUNT(*) FROM wildlife_alerts a WHERE a.unit_id = u.unit_id AND a.status != 'Resolved') AS open_alerts
        FROM monitoring_units u
        LEFT JOIN device_status d ON d.id = (
            SELECT id FROM device_status ds WHERE ds.unit_id = u.unit_id ORDER BY ds.id DESC LIMIT 1
        )
        ORDER BY u.unit_id
        """
    ).fetchall()

    units = []
    for r in rows:
        item = dict(r)
        if item["status"] == "offline":
            item["marker_status"] = "offline"
        elif item["open_alerts"] > 0:
            item["marker_status"] = "detected"
        elif item["status"] == "maintenance":
            item["marker_status"] = "maintenance"
        else:
            item["marker_status"] = "active"
        units.append(item)

    return jsonify({"units": units})


@api_bp.route("/units/<unit_id>")
@login_required
def get_unit(unit_id):
    """Return details for a single monitoring unit plus recent alerts."""
    db = get_db()
    unit = db.execute(
        """
        SELECT u.id, u.unit_id, u.name, u.location, u.zone, u.latitude, u.longitude,
               u.status, u.camera_status, u.connectivity_status, u.battery_pct,
               u.solar_status, u.last_communication, u.last_detection,
               u.hardware_model, u.camera_model, u.ai_model, u.is_demo,
               d.battery_voltage, d.solar_watts, d.signal_strength,
               d.siren_status, d.speaker_status, d.warning_light_status,
               d.beacon_status, d.cpu_temp_c, d.storage_used_pct, d.uptime_hours
        FROM monitoring_units u
        LEFT JOIN device_status d ON d.id = (
            SELECT id FROM device_status ds WHERE ds.unit_id = u.unit_id ORDER BY ds.id DESC LIMIT 1
        )
        WHERE u.unit_id = ?
        """,
        (unit_id,),
    ).fetchone()
    if not unit:
        return jsonify({"error": "Unit not found"}), 404

    recent_alerts = db.execute(
        "SELECT alert_id, detected_at, confidence, severity, status FROM wildlife_alerts WHERE unit_id = ? ORDER BY detected_at DESC LIMIT 5",
        (unit_id,),
    ).fetchall()

    return jsonify({
        "unit": dict(unit),
        "recent_alerts": [dict(a) for a in recent_alerts],
    })


@api_bp.route("/monitoring/<unit_id>")
@login_required
def monitoring_feed(unit_id):
    """Return latest simulated camera feed state and recent detection snapshots for a unit."""
    db = get_db()
    unit = db.execute("SELECT * FROM monitoring_units WHERE unit_id = ?", (unit_id,)).fetchone()
    if not unit:
        return jsonify({"error": "Monitoring unit not found"}), 404

    latest_event = db.execute(
        "SELECT * FROM detection_events WHERE unit_id = ? ORDER BY detected_at DESC LIMIT 1",
        (unit_id,),
    ).fetchone()
    open_alert = db.execute(
        "SELECT alert_id, status, severity FROM wildlife_alerts WHERE unit_id = ? AND status != 'Resolved' ORDER BY detected_at DESC LIMIT 1",
        (unit_id,),
    ).fetchone()
    snapshots = db.execute(
        "SELECT event_code, species, confidence, detected_at, image_path, camera_mode FROM detection_events WHERE unit_id = ? ORDER BY detected_at DESC LIMIT 6",
        (unit_id,),
    ).fetchall()

    is_online = unit["status"] != "offline"
    has_active_detection = bool(open_alert and latest_event and is_online)

    if not is_online:
        feed_image = "/static/images/camera-clear-boundary.png"
    elif has_active_detection:
        feed_image = latest_event["image_path"]
    elif unit_id in ("FG-UNIT-004", "FG-UNIT-005"):
        feed_image = "/static/images/camera-clear-boundary.png"
    else:
        feed_image = latest_event["image_path"] if latest_event else "/static/images/camera-clear-boundary.png"

    return jsonify({
        "unit": {
            "unit_id": unit["unit_id"],
            "name": unit["name"],
            "location": unit["location"],
            "zone": unit["zone"],
            "status": unit["status"],
            "camera_status": unit["camera_status"],
            "connectivity_status": unit["connectivity_status"],
            "battery_pct": unit["battery_pct"],
            "solar_status": unit["solar_status"],
            "hardware_model": unit["hardware_model"],
            "ai_model": unit["ai_model"],
            "last_communication": unit["last_communication"],
        },
        "feed": {
            "is_online": is_online,
            "image_path": feed_image,
            "has_detection": has_active_detection,
            "camera_mode": latest_event["camera_mode"] if (latest_event and has_active_detection) else "Day",
            "species": latest_event["species"] if (latest_event and has_active_detection) else None,
            "confidence": latest_event["confidence"] if (latest_event and has_active_detection) else None,
            "detected_at": latest_event["detected_at"] if (latest_event and has_active_detection) else unit["last_detection"],
            "bbox": {
                "x": latest_event["bbox_x"] if latest_event else 31,
                "y": latest_event["bbox_y"] if latest_event else 23,
                "w": latest_event["bbox_w"] if latest_event else 29,
                "h": latest_event["bbox_h"] if latest_event else 54,
            },
            "snapshot_url": latest_event["image_path"] if latest_event else "/static/images/camera-clear-boundary.png",
            "active_alert": dict(open_alert) if open_alert else None,
            "label": "SIMULATED FEED • DEMO MODE",
        },
        "snapshots": [dict(s) for s in snapshots],
    })


@api_bp.route("/alerts")
@login_required
def list_alerts():
    """Filterable, searchable list of wildlife alerts."""
    db = get_db()
    status_filter = request.args.get("status", "").strip()
    severity_filter = request.args.get("severity", "").strip()
    query = request.args.get("q", "").strip()

    sql = """
        SELECT a.*, u.name AS unit_name,
               ao.full_name AS assigned_officer_name,
               ack.full_name AS acknowledged_by_name
        FROM wildlife_alerts a
        LEFT JOIN monitoring_units u ON u.unit_id = a.unit_id
        LEFT JOIN users ao ON ao.id = a.assigned_officer_id
        LEFT JOIN users ack ON ack.id = a.acknowledged_by
        WHERE 1=1
    """
    params = []

    if status_filter and status_filter != "All":
        sql += " AND a.status = ?"
        params.append(status_filter)
    if severity_filter and severity_filter != "All":
        sql += " AND a.severity = ?"
        params.append(severity_filter)
    if query:
        like = f"%{query}%"
        sql += " AND (a.alert_id LIKE ? OR a.unit_id LIKE ? OR a.location LIKE ? OR COALESCE(a.notes, '') LIKE ?)"
        params.extend([like, like, like, like])

    sql += " ORDER BY a.detected_at DESC"
    rows = db.execute(sql, params).fetchall()
    return jsonify({"alerts": [dict(r) for r in rows]})


@api_bp.route("/alerts/<alert_id>")
@login_required
def get_alert(alert_id):
    """Fetch complete details for a specific wildlife alert."""
    db = get_db()
    row = db.execute(
        """
        SELECT a.*, u.name AS unit_name, u.latitude, u.longitude,
               ao.full_name AS assigned_officer_name,
               ack.full_name AS acknowledged_by_name
        FROM wildlife_alerts a
        LEFT JOIN monitoring_units u ON u.unit_id = a.unit_id
        LEFT JOIN users ao ON ao.id = a.assigned_officer_id
        LEFT JOIN users ack ON ack.id = a.acknowledged_by
        WHERE a.alert_id = ?
        """,
        (alert_id,),
    ).fetchone()
    if not row:
        return jsonify({"error": "Alert not found"}), 404
    return jsonify({"alert": dict(row)})


@api_bp.route("/alerts/<alert_id>/acknowledge", methods=["POST"])
@login_required
def acknowledge_alert(alert_id):
    """Acknowledge a wildlife alert and update linked incident & notifications."""
    db = get_db()
    alert = db.execute("SELECT * FROM wildlife_alerts WHERE alert_id = ?", (alert_id,)).fetchone()
    if not alert:
        return jsonify({"error": "Alert not found"}), 404

    now = _now_str()
    user_id = session["user_id"]
    user_name = session["user_name"]

    new_status = alert["status"]
    if alert["status"] == "New":
        new_status = "Acknowledged"

    db.execute(
        """
        UPDATE wildlife_alerts
        SET status = ?,
            acknowledged_by = ?,
            acknowledged_at = COALESCE(acknowledged_at, ?),
            assigned_officer_id = COALESCE(assigned_officer_id, ?)
        WHERE alert_id = ?
        """,
        (new_status, user_id, now, user_id, alert_id),
    )

    try:
        det_dt = datetime.strptime(alert["detected_at"], "%Y-%m-%d %H:%M:%S")
        resp_mins = max(1, int((datetime.now() - det_dt).total_seconds() // 60))
    except Exception:
        resp_mins = 5

    db.execute(
        """
        UPDATE incident_records
        SET assigned_officer_name = CASE
                WHEN assigned_officer_name IS NULL OR assigned_officer_name = 'Unassigned' THEN ?
                ELSE assigned_officer_name
            END,
            response_time_mins = COALESCE(response_time_mins, ?),
            resolution_status = CASE WHEN resolution_status = 'Pending Review' THEN 'In Progress' ELSE resolution_status END
        WHERE alert_id = ?
        """,
        (user_name, resp_mins, alert_id),
    )

    db.execute(
        "UPDATE notifications SET is_read = 1, read_by = ? WHERE alert_id = ?",
        (user_id, alert_id),
    )
    db.execute(
        """
        INSERT INTO activity_logs (actor_name, action_type, summary, unit_id, created_at)
        VALUES (?, 'Alert Acknowledged', ?, ?, ?)
        """,
        (user_name, f"Acknowledged alert {alert_id} ({alert['location']}).", alert["unit_id"], now),
    )
    db.commit()

    return jsonify({"message": f"Alert {alert_id} acknowledged.", "status": new_status})


@api_bp.route("/alerts/<alert_id>/assign", methods=["POST"])
@login_required
def assign_alert(alert_id):
    """Assign an officer to investigate a wildlife alert."""
    payload = request.get_json(silent=True) or {}
    officer_id = payload.get("officer_id")
    if not officer_id:
        return jsonify({"error": "Please select an officer to assign."}), 400

    db = get_db()
    alert = db.execute("SELECT * FROM wildlife_alerts WHERE alert_id = ?", (alert_id,)).fetchone()
    if not alert:
        return jsonify({"error": "Alert not found"}), 404

    officer = db.execute("SELECT id, full_name FROM users WHERE id = ? AND is_active = 1", (officer_id,)).fetchone()
    if not officer:
        return jsonify({"error": "Selected officer not found."}), 404

    now = _now_str()
    next_status = "Under Investigation" if alert["status"] != "Resolved" else "Resolved"
    db.execute(
        """
        UPDATE wildlife_alerts
        SET assigned_officer_id = ?,
            status = ?,
            acknowledged_by = COALESCE(acknowledged_by, ?),
            acknowledged_at = COALESCE(acknowledged_at, ?)
        WHERE alert_id = ?
        """,
        (officer["id"], next_status, session["user_id"], now, alert_id),
    )
    db.execute(
        """
        UPDATE incident_records
        SET assigned_officer_name = ?,
            resolution_status = CASE WHEN resolution_status = 'Pending Review' THEN 'In Progress' ELSE resolution_status END
        WHERE alert_id = ?
        """,
        (officer["full_name"], alert_id),
    )
    db.execute(
        """
        INSERT INTO activity_logs (actor_name, action_type, summary, unit_id, created_at)
        VALUES (?, 'Officer Assigned', ?, ?, ?)
        """,
        (
            session["user_name"],
            f"Assigned {officer['full_name']} to investigate alert {alert_id}.",
            alert["unit_id"],
            now,
        ),
    )
    db.commit()

    return jsonify({
        "message": f"Alert {alert_id} assigned to {officer['full_name']}.",
        "assigned_officer_name": officer["full_name"],
        "status": next_status,
    })


@api_bp.route("/alerts/<alert_id>/resolve", methods=["POST"])
@login_required
def resolve_alert(alert_id):
    """Mark a wildlife alert and its linked incident as resolved."""
    payload = request.get_json(silent=True) or {}
    notes = (payload.get("notes") or "").strip()

    db = get_db()
    alert = db.execute("SELECT * FROM wildlife_alerts WHERE alert_id = ?", (alert_id,)).fetchone()
    if not alert:
        return jsonify({"error": "Alert not found"}), 404

    now = _now_str()
    updated_notes = notes if notes else (alert["notes"] or "Resolved by forest department officer.")

    db.execute(
        """
        UPDATE wildlife_alerts
        SET status = 'Resolved',
            resolved_at = ?,
            acknowledged_by = COALESCE(acknowledged_by, ?),
            acknowledged_at = COALESCE(acknowledged_at, ?),
            notes = ?
        WHERE alert_id = ?
        """,
        (now, session["user_id"], now, updated_notes, alert_id),
    )
    db.execute(
        """
        UPDATE incident_records
        SET resolution_status = 'Resolved',
            assigned_officer_name = CASE
                WHEN assigned_officer_name IS NULL OR assigned_officer_name = 'Unassigned' THEN ?
                ELSE assigned_officer_name
            END,
            response_time_mins = COALESCE(response_time_mins, 10),
            outcome_notes = ?
        WHERE alert_id = ?
        """,
        (session["user_name"], updated_notes, alert_id),
    )
    db.execute(
        "UPDATE notifications SET is_read = 1, read_by = ? WHERE alert_id = ?",
        (session["user_id"], alert_id),
    )
    db.execute(
        """
        INSERT INTO activity_logs (actor_name, action_type, summary, unit_id, created_at)
        VALUES (?, 'Alert Resolved', ?, ?, ?)
        """,
        (session["user_name"], f"Marked alert {alert_id} as Resolved.", alert["unit_id"], now),
    )
    db.commit()

    return jsonify({"message": f"Alert {alert_id} marked as Resolved.", "status": "Resolved"})


@api_bp.route("/incidents")
@login_required
def list_incidents():
    """Paginated, searchable, filterable incident history endpoint."""
    db = get_db()
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(50, max(5, request.args.get("per_page", 8, type=int)))

    where = "WHERE 1=1"
    params = []

    if q:
        like = f"%{q}%"
        where += " AND (incident_id LIKE ? OR unit_id LIKE ? OR location LIKE ? OR COALESCE(assigned_officer_name, '') LIKE ?)"
        params.extend([like, like, like, like])
    if status and status != "All":
        where += " AND resolution_status = ?"
        params.append(status)
    if date_from:
        where += " AND detection_date >= ?"
        params.append(date_from)
    if date_to:
        where += " AND detection_date <= ?"
        params.append(date_to)

    total = db.execute(f"SELECT COUNT(*) AS c FROM incident_records {where}", params).fetchone()["c"]
    offset = (page - 1) * per_page

    rows = db.execute(
        f"""
        SELECT i.*, a.image_path, a.severity, a.status AS alert_status
        FROM incident_records i
        LEFT JOIN wildlife_alerts a ON a.alert_id = i.alert_id
        {where}
        ORDER BY i.detection_date DESC, i.detection_time DESC
        LIMIT ? OFFSET ?
        """,
        params + [per_page, offset],
    ).fetchall()

    return jsonify({
        "incidents": [dict(r) for r in rows],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": max(1, (total + per_page - 1) // per_page),
        },
    })


@api_bp.route("/incidents/<incident_id>")
@login_required
def get_incident(incident_id):
    """Fetch details for a single incident record."""
    db = get_db()
    row = db.execute(
        """
        SELECT i.*, a.image_path, a.severity, a.status AS alert_status, a.notification_status
        FROM incident_records i
        LEFT JOIN wildlife_alerts a ON a.alert_id = i.alert_id
        WHERE i.incident_id = ?
        """,
        (incident_id,),
    ).fetchone()
    if not row:
        return jsonify({"error": "Incident not found"}), 404
    return jsonify({"incident": dict(row)})


@api_bp.route("/reports/analytics")
@login_required
def reports_analytics():
    """Return aggregated metrics for Reports & Analytics charts."""
    db = get_db()
    now = datetime.now()

    # Daily detections (past 7 days)
    daily_labels, daily_counts = [], []
    for i in range(6, -1, -1):
        d = now - timedelta(days=i)
        d_str = d.strftime("%Y-%m-%d")
        daily_labels.append(d.strftime("%b %d"))
        c = db.execute(
            "SELECT COUNT(*) AS c FROM detection_events WHERE detected_at LIKE ?",
            (f"{d_str}%",),
        ).fetchone()["c"]
        daily_counts.append(c)

    # Weekly trend (past 4 weeks)
    weekly_labels, weekly_counts = [], []
    for w in range(3, -1, -1):
        start = (now - timedelta(days=(w + 1) * 7 - 1)).strftime("%Y-%m-%d 00:00:00")
        end = (now - timedelta(days=w * 7)).strftime("%Y-%m-%d 23:59:59")
        weekly_labels.append(f"Week {4 - w}")
        c = db.execute(
            "SELECT COUNT(*) AS c FROM detection_events WHERE detected_at BETWEEN ? AND ?",
            (start, end),
        ).fetchone()["c"]
        weekly_counts.append(c)

    # Monthly trend (current + prior 5 months with graceful zero fill)
    monthly_labels, monthly_counts = [], []
    for m in range(5, -1, -1):
        ref = (now.replace(day=15) - timedelta(days=m * 30))
        prefix = ref.strftime("%Y-%m")
        monthly_labels.append(ref.strftime("%b %Y"))
        c = db.execute(
            "SELECT COUNT(*) AS c FROM detection_events WHERE detected_at LIKE ?",
            (f"{prefix}%",),
        ).fetchone()["c"]
        monthly_counts.append(c)

    # Most frequently affected locations
    top_locs = db.execute(
        """
        SELECT u.name AS label, COUNT(e.id) AS cnt
        FROM detection_events e
        JOIN monitoring_units u ON u.unit_id = e.unit_id
        GROUP BY u.unit_id
        ORDER BY cnt DESC
        LIMIT 6
        """
    ).fetchall()

    # Resolution status breakdown
    resolved_cnt = db.execute(
        "SELECT COUNT(*) AS c FROM incident_records WHERE resolution_status = 'Resolved'"
    ).fetchone()["c"]
    unresolved_cnt = db.execute(
        "SELECT COUNT(*) AS c FROM incident_records WHERE resolution_status != 'Resolved'"
    ).fetchone()["c"]

    # Average response time
    avg_resp_row = db.execute(
        "SELECT ROUND(AVG(response_time_mins), 1) AS avg_r FROM incident_records WHERE response_time_mins IS NOT NULL"
    ).fetchone()
    avg_response_time = float(avg_resp_row["avg_r"] or 0.0)

    # Device availability
    status_counts = {
        "Active": db.execute("SELECT COUNT(*) AS c FROM monitoring_units WHERE status = 'active'").fetchone()["c"],
        "Maintenance": db.execute("SELECT COUNT(*) AS c FROM monitoring_units WHERE status = 'maintenance'").fetchone()["c"],
        "Offline": db.execute("SELECT COUNT(*) AS c FROM monitoring_units WHERE status = 'offline'").fetchone()["c"],
    }
    total_units = sum(status_counts.values()) or 1
    availability_pct = round((status_counts["Active"] / total_units) * 100, 1)

    return jsonify({
        "summary": {
            "total_detections": sum(monthly_counts),
            "avg_response_time_mins": avg_response_time,
            "resolved_incidents": resolved_cnt,
            "unresolved_incidents": unresolved_cnt,
            "availability_pct": availability_pct,
        },
        "daily": {"labels": daily_labels, "values": daily_counts},
        "weekly": {"labels": weekly_labels, "values": weekly_counts},
        "monthly": {"labels": monthly_labels, "values": monthly_counts},
        "locations": {
            "labels": [r["label"] for r in top_locs],
            "values": [r["cnt"] for r in top_locs],
        },
        "resolution": {
            "labels": ["Resolved", "Unresolved"],
            "values": [resolved_cnt, unresolved_cnt],
        },
        "device_availability": {
            "labels": list(status_counts.keys()),
            "values": list(status_counts.values()),
        },
    })


@api_bp.route("/notifications")
@login_required
def list_notifications():
    """Return recent in-app notifications and unread count."""
    db = get_db()
    rows = db.execute(
        "SELECT * FROM notifications ORDER BY id DESC LIMIT 15"
    ).fetchall()
    unread = db.execute("SELECT COUNT(*) AS c FROM notifications WHERE is_read = 0").fetchone()["c"]
    return jsonify({
        "notifications": [dict(r) for r in rows],
        "unread_count": unread,
    })


@api_bp.route("/notifications/<int:notif_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notif_id):
    """Mark a single notification as read."""
    db = get_db()
    db.execute(
        "UPDATE notifications SET is_read = 1, read_by = ? WHERE id = ?",
        (session["user_id"], notif_id),
    )
    db.commit()
    return jsonify({"message": "Notification marked as read."})


@api_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    """Mark all unread notifications as read."""
    db = get_db()
    db.execute("UPDATE notifications SET is_read = 1, read_by = ? WHERE is_read = 0", (session["user_id"],))
    db.commit()
    return jsonify({"message": "All notifications marked as read."})


@api_bp.route("/settings", methods=["POST"])
@login_required
def update_settings():
    """Persist notification, alert, and dashboard settings to SQLite."""
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"error": "Invalid settings payload."}), 400

    # Keys editable by both Forest Officers and Administrators
    allowed_keys = {
        "in_app_notifications",
        "sound_alert_enabled",
        "email_digest_enabled",
        "min_alert_severity",
        "refresh_interval_seconds",
    }
    admin_only_keys = {
        "whatsapp_integration_enabled",
        "confidence_threshold",
        "auto_escalate_minutes",
        "heartbeat_timeout_minutes",
        "division_name",
    }

    is_admin = session.get("user_role") == "Administrator"
    db = get_db()
    now = _now_str()
    updated = 0

    for key, value in payload.items():
        if key in allowed_keys or (is_admin and key in admin_only_keys):
            val_str = str(value).strip()
            if key == "refresh_interval_seconds":
                try:
                    n = int(val_str)
                    if n < 10 or n > 300:
                        return jsonify({"error": "Refresh interval must be between 10 and 300 seconds."}), 400
                except ValueError:
                    return jsonify({"error": "Refresh interval must be a number."}), 400
            if key == "confidence_threshold":
                try:
                    n = int(val_str)
                    if n < 50 or n > 99:
                        return jsonify({"error": "Confidence threshold must be between 50% and 99%."}), 400
                except ValueError:
                    return jsonify({"error": "Confidence threshold must be a number."}), 400

            db.execute(
                """
                UPDATE system_settings
                SET setting_value = ?, updated_by = ?, updated_at = ?
                WHERE setting_key = ?
                """,
                (val_str, session["user_name"], now, key),
            )
            updated += 1

    db.execute(
        """
        INSERT INTO activity_logs (actor_name, action_type, summary, unit_id, created_at)
        VALUES (?, 'Settings Updated', ?, NULL, ?)
        """,
        (session["user_name"], f"Updated {updated} dashboard configuration setting(s).", now),
    )
    db.commit()
    return jsonify({"message": "Settings saved successfully.", "updated": updated})


@api_bp.route("/settings/profile", methods=["POST"])
@login_required
def update_profile():
    """Update the logged-in officer's contact information."""
    payload = request.get_json(silent=True) or {}
    full_name = (payload.get("full_name") or "").strip()
    phone = (payload.get("phone") or "").strip()

    if len(full_name) < 2:
        return jsonify({"error": "Full name must be at least 2 characters."}), 400

    db = get_db()
    db.execute(
        "UPDATE users SET full_name = ?, phone = ? WHERE id = ?",
        (full_name, phone, session["user_id"]),
    )
    db.commit()
    session["user_name"] = full_name
    return jsonify({"message": "Profile updated successfully.", "full_name": full_name})


# ---------------------------------------------------------------------------
# Administrator Demo Mode Simulation API
# ---------------------------------------------------------------------------

@api_bp.route("/demo/simulate-detection", methods=["POST"])
@role_required("Administrator")
def simulate_detection():
    """Simulate an elephant detection event across every table (Demo Mode)."""
    payload = request.get_json(silent=True) or {}
    requested_unit = (payload.get("unit_id") or "").strip()

    db = get_db()
    if requested_unit:
        unit = db.execute("SELECT * FROM monitoring_units WHERE unit_id = ?", (requested_unit,)).fetchone()
    else:
        unit = db.execute(
            "SELECT * FROM monitoring_units WHERE status = 'active' ORDER BY RANDOM() LIMIT 1"
        ).fetchone()

    if not unit:
        return jsonify({"error": "No eligible monitoring unit available for simulation."}), 400

    now_dt = datetime.now()
    now = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    date_part = now_dt.strftime("%Y-%m-%d")
    time_part = now_dt.strftime("%H:%M:%S")
    suffix = now_dt.strftime("%H%M%S") + str(random.randint(10, 99))

    event_code = f"EVT-DEMO-{suffix}"
    alert_id = f"ALT-DEMO-{suffix}"
    incident_id = f"INC-DEMO-{suffix}"
    confidence = round(random.uniform(88.5, 98.4), 1)
    severity = "Critical" if confidence >= 93.0 else "High"
    camera_mode = random.choice(["Low-Light IR", "Day"])
    image_path = (
        "/static/images/camera-elephant-night.png"
        if camera_mode == "Low-Light IR"
        else "/static/images/camera-elephant-day.png"
    )

    cur = db.execute(
        """
        INSERT INTO detection_events (
            event_code, unit_id, species, confidence, detected_at, image_path,
            bbox_x, bbox_y, bbox_w, bbox_h, camera_mode, deterrent_triggered,
            is_simulated, created_at
        ) VALUES (?, ?, 'Asian Elephant', ?, ?, ?, 31, 23, 29, 54, ?, 'Local Warning Cycle (Simulated)', 1, ?)
        """,
        (event_code, unit["unit_id"], confidence, now, image_path, camera_mode, now),
    )
    event_id = cur.lastrowid

    db.execute(
        """
        INSERT INTO wildlife_alerts (
            alert_id, event_id, unit_id, location, detected_at, confidence,
            severity, status, notification_status, image_path, notes, is_simulated
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'New', 'In-App Sent • WhatsApp Demo Placeholder', ?, ?, 1)
        """,
        (
            alert_id,
            event_id,
            unit["unit_id"],
            unit["location"],
            now,
            confidence,
            severity,
            image_path,
            f"Simulated Demo Mode detection triggered by {session['user_name']}. Awaiting officer acknowledgement.",
        ),
    )

    db.execute(
        """
        INSERT INTO incident_records (
            incident_id, alert_id, unit_id, detection_date, detection_time,
            location, confidence, assigned_officer_name, response_time_mins,
            resolution_status, outcome_notes, is_simulated, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Unassigned', NULL, 'Pending Review', ?, 1, ?)
        """,
        (
            incident_id,
            alert_id,
            unit["unit_id"],
            date_part,
            time_part,
            unit["location"],
            confidence,
            "Auto-created from Demo Mode elephant detection simulation.",
            now,
        ),
    )

    db.execute(
        """
        UPDATE monitoring_units
        SET last_detection = ?, last_communication = ?
        WHERE unit_id = ?
        """,
        (now, now, unit["unit_id"]),
    )

    db.execute(
        """
        INSERT INTO device_status (
            unit_id, battery_pct, battery_voltage, solar_charging_status, solar_watts,
            camera_status, network_connectivity, signal_strength, siren_status,
            speaker_status, warning_light_status, beacon_status, cpu_temp_c,
            storage_used_pct, uptime_hours, recorded_at
        ) VALUES (?, ?, 13.2, ?, 42.0, 'Online', ?, 84, 'Active (Local Safety)', 'Standby', 'Active (Local Warning)', 'Active', 44.0, 36, 420, ?)
        """,
        (unit["unit_id"], unit["battery_pct"], unit["solar_status"], unit["connectivity_status"], now),
    )

    db.execute(
        """
        INSERT INTO notifications (title, message, severity, alert_id, unit_id, is_read, whatsapp_status, created_at)
        VALUES (?, ?, ?, ?, ?, 0, 'Demo Placeholder (Not Sent)', ?)
        """,
        (
            f"[DEMO] {severity} Elephant Detection — {unit['unit_id']}",
            f"Simulated Asian Elephant detection at {unit['location']} ({confidence}% confidence). Alert {alert_id} created.",
            severity,
            alert_id,
            unit["unit_id"],
            now,
        ),
    )

    db.execute(
        """
        INSERT INTO activity_logs (actor_name, action_type, summary, unit_id, created_at)
        VALUES (?, 'Demo Simulation', ?, ?, ?)
        """,
        (
            session["user_name"],
            f"Simulated elephant detection ({confidence}%) at {unit['name']} → {alert_id}.",
            unit["unit_id"],
            now,
        ),
    )
    db.commit()

    return jsonify({
        "message": f"Simulated elephant detection created at {unit['name']} ({confidence}% confidence).",
        "event_code": event_code,
        "alert_id": alert_id,
        "incident_id": incident_id,
        "unit_id": unit["unit_id"],
        "severity": severity,
        "confidence": confidence,
    }), 201


# ---------------------------------------------------------------------------
# Hardware REST API (Raspberry Pi 5 Unit Integration)
# Authenticated via X-Device-ID & X-Device-Key (separate from officer login)
# ---------------------------------------------------------------------------

@api_bp.route("/device/heartbeat", methods=["POST"])
@device_auth_required
def device_heartbeat():
    """Receive periodic heartbeat from a Raspberry Pi 5 monitoring unit."""
    unit = request.device_unit
    now = _now_str()
    db = get_db()
    db.execute(
        """
        UPDATE monitoring_units
        SET last_communication = ?,
            status = CASE WHEN status = 'offline' THEN 'active' ELSE status END
        WHERE unit_id = ?
        """,
        (now, unit["unit_id"]),
    )
    db.commit()
    return jsonify({"status": "ok", "unit_id": unit["unit_id"], "server_time": now})


@api_bp.route("/device/status", methods=["POST"])
@device_auth_required
def device_status_update():
    """Receive full hardware telemetry report from a deployed unit."""
    unit = request.device_unit
    payload = request.get_json(silent=True) or {}
    now = _now_str()
    db = get_db()

    battery_pct = int(payload.get("battery_pct", unit["battery_pct"]))
    solar_status = str(payload.get("solar_charging_status", unit["solar_status"]))
    camera_status = str(payload.get("camera_status", unit["camera_status"]))
    connectivity = str(payload.get("network_connectivity", unit["connectivity_status"]))

    db.execute(
        """
        INSERT INTO device_status (
            unit_id, battery_pct, battery_voltage, solar_charging_status, solar_watts,
            camera_status, network_connectivity, signal_strength, siren_status,
            speaker_status, warning_light_status, beacon_status, cpu_temp_c,
            storage_used_pct, uptime_hours, recorded_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            unit["unit_id"],
            battery_pct,
            float(payload.get("battery_voltage", 13.0)),
            solar_status,
            float(payload.get("solar_watts", 0.0)),
            camera_status,
            connectivity,
            int(payload.get("signal_strength", 70)),
            str(payload.get("siren_status", "Standby")),
            str(payload.get("speaker_status", "Standby")),
            str(payload.get("warning_light_status", "Standby")),
            str(payload.get("beacon_status", "Standby")),
            float(payload.get("cpu_temp_c", 45.0)),
            int(payload.get("storage_used_pct", 30)),
            int(payload.get("uptime_hours", 0)),
            now,
        ),
    )
    db.execute(
        """
        UPDATE monitoring_units
        SET battery_pct = ?, solar_status = ?, camera_status = ?,
            connectivity_status = ?, last_communication = ?,
            status = CASE WHEN ? = 'Disconnected' THEN 'offline' ELSE 'active' END
        WHERE unit_id = ?
        """,
        (battery_pct, solar_status, camera_status, connectivity, now, connectivity, unit["unit_id"]),
    )
    db.commit()
    return jsonify({"status": "recorded", "unit_id": unit["unit_id"], "recorded_at": now})


@api_bp.route("/device/battery", methods=["POST"])
@device_auth_required
def device_battery_update():
    """Receive lightweight LiFePO4 battery and MPPT solar charge telemetry."""
    unit = request.device_unit
    payload = request.get_json(silent=True) or {}
    battery_pct = int(payload.get("battery_pct", unit["battery_pct"]))
    solar_status = str(payload.get("solar_charging_status", unit["solar_status"]))
    now = _now_str()

    db = get_db()
    db.execute(
        """
        UPDATE monitoring_units
        SET battery_pct = ?, solar_status = ?, last_communication = ?
        WHERE unit_id = ?
        """,
        (max(0, min(100, battery_pct)), solar_status, now, unit["unit_id"]),
    )
    db.commit()
    return jsonify({"status": "ok", "unit_id": unit["unit_id"], "battery_pct": battery_pct})


@api_bp.route("/device/detection", methods=["POST"])
@device_auth_required
def device_detection_event():
    """Ingest AI elephant detection event (with optional snapshot image) from Raspberry Pi 5."""
    unit = request.device_unit
    db = get_db()
    now_dt = datetime.now()
    now = now_dt.strftime("%Y-%m-%d %H:%M:%S")

    if request.content_type and "multipart/form-data" in request.content_type:
        confidence = float(request.form.get("confidence", 0.0))
        camera_mode = request.form.get("camera_mode", "Low-Light IR")
        file_obj = request.files.get("image")
        image_path = "/static/images/camera-elephant-night.png"
        if file_obj and file_obj.filename and _allowed_file(file_obj.filename):
            os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
            safe_name = f"{unit['unit_id']}_{now_dt.strftime('%Y%m%d_%H%M%S')}_{secure_filename(file_obj.filename)}"
            file_obj.save(os.path.join(current_app.config["UPLOAD_FOLDER"], safe_name))
            image_path = f"/uploads/{safe_name}"
    else:
        payload = request.get_json(silent=True) or {}
        confidence = float(payload.get("confidence", 0.0))
        camera_mode = str(payload.get("camera_mode", "Low-Light IR"))
        image_path = "/static/images/camera-elephant-night.png"

    if confidence <= 0 or confidence > 100:
        return jsonify({"error": "Confidence must be between 0 and 100."}), 400

    suffix = now_dt.strftime("%Y%m%d%H%M%S")
    event_code = f"EVT-HW-{suffix}"
    alert_id = f"ALT-HW-{suffix}"
    incident_id = f"INC-HW-{suffix}"
    severity = "Critical" if confidence >= 90 else ("High" if confidence >= 80 else "Medium")

    cur = db.execute(
        """
        INSERT INTO detection_events (
            event_code, unit_id, species, confidence, detected_at, image_path,
            camera_mode, deterrent_triggered, is_simulated, created_at
        ) VALUES (?, ?, 'Asian Elephant', ?, ?, ?, ?, 'Local Safety Cycle', 0, ?)
        """,
        (event_code, unit["unit_id"], confidence, now, image_path, camera_mode, now),
    )
    event_id = cur.lastrowid

    db.execute(
        """
        INSERT INTO wildlife_alerts (
            alert_id, event_id, unit_id, location, detected_at, confidence,
            severity, status, notification_status, image_path, notes, is_simulated
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'New', 'In-App Sent • WhatsApp API Pending Integration', ?, ?, 0)
        """,
        (alert_id, event_id, unit["unit_id"], unit["location"], now, confidence, severity, image_path, "Live hardware unit detection."),
    )
    db.execute(
        """
        INSERT INTO incident_records (
            incident_id, alert_id, unit_id, detection_date, detection_time,
            location, confidence, assigned_officer_name, resolution_status,
            outcome_notes, is_simulated, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Unassigned', 'Pending Review', 'Created automatically from hardware detection.', 0, ?)
        """,
        (incident_id, alert_id, unit["unit_id"], now_dt.strftime("%Y-%m-%d"), now_dt.strftime("%H:%M:%S"), unit["location"], confidence, now),
    )
    db.execute(
        "UPDATE monitoring_units SET last_detection = ?, last_communication = ? WHERE unit_id = ?",
        (now, now, unit["unit_id"]),
    )
    db.execute(
        """
        INSERT INTO notifications (title, message, severity, alert_id, unit_id, is_read, whatsapp_status, created_at)
        VALUES (?, ?, ?, ?, ?, 0, 'Demo Placeholder (Not Sent)', ?)
        """,
        (f"{severity} Elephant Detection — {unit['unit_id']}", f"Hardware alert at {unit['location']} ({confidence:.1f}%).", severity, alert_id, unit["unit_id"], now),
    )
    db.commit()

    return jsonify({"status": "ingested", "event_code": event_code, "alert_id": alert_id, "incident_id": incident_id}), 201


@api_bp.route("/device/camera-feed", methods=["POST"])
@device_auth_required
def device_camera_feed_meta():
    """Register camera stream metadata (future RTSP/MJPEG integration hook)."""
    unit = request.device_unit
    payload = request.get_json(silent=True) or {}
    camera_status = str(payload.get("camera_status", "Online"))
    now = _now_str()
    db = get_db()
    db.execute(
        "UPDATE monitoring_units SET camera_status = ?, last_communication = ? WHERE unit_id = ?",
        (camera_status, now, unit["unit_id"]),
    )
    db.commit()
    return jsonify({
        "status": "updated",
        "unit_id": unit["unit_id"],
        "camera_status": camera_status,
        "stream_note": "Stream endpoint registered for future Raspberry Pi 5 MJPEG/WebRTC relay.",
    })
