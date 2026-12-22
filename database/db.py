"""SQLite database initialization, helpers, and realistic demo seeding.

All tables use foreign keys and parameterized queries for safety and clarity.
"""

import os
import sqlite3
from datetime import datetime, timedelta
from flask import g, current_app
from werkzeug.security import generate_password_hash


def get_db():
    """Return a request-scoped SQLite connection with row dict access."""
    if "db" not in g:
        db_path = current_app.config["DATABASE_PATH"]
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(exception=None):
    """Close the request-scoped database connection if open."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_schema(db):
    """Create all required FORESTGUARD relational tables."""
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('Forest Officer', 'Administrator')),
            badge_id TEXT,
            division TEXT,
            phone TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS monitoring_units (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            unit_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            location TEXT NOT NULL,
            zone TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('active', 'offline', 'maintenance')),
            camera_status TEXT NOT NULL,
            connectivity_status TEXT NOT NULL,
            battery_pct INTEGER NOT NULL DEFAULT 0,
            solar_status TEXT NOT NULL,
            last_communication TEXT,
            last_detection TEXT,
            hardware_model TEXT NOT NULL DEFAULT 'Raspberry Pi 5',
            camera_model TEXT NOT NULL DEFAULT 'Low-Light IR Camera Module',
            ai_model TEXT NOT NULL DEFAULT 'YOLOv8-Elephant-v2.1',
            api_key_hash TEXT NOT NULL,
            is_demo INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS device_status (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            unit_id TEXT NOT NULL,
            battery_pct INTEGER NOT NULL,
            battery_voltage REAL NOT NULL,
            solar_charging_status TEXT NOT NULL,
            solar_watts REAL NOT NULL,
            camera_status TEXT NOT NULL,
            network_connectivity TEXT NOT NULL,
            signal_strength INTEGER NOT NULL DEFAULT 0,
            siren_status TEXT NOT NULL,
            speaker_status TEXT NOT NULL,
            warning_light_status TEXT NOT NULL,
            beacon_status TEXT NOT NULL,
            cpu_temp_c REAL NOT NULL DEFAULT 42.0,
            storage_used_pct INTEGER NOT NULL DEFAULT 28,
            uptime_hours INTEGER NOT NULL DEFAULT 0,
            recorded_at TEXT NOT NULL,
            FOREIGN KEY (unit_id) REFERENCES monitoring_units(unit_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS detection_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_code TEXT UNIQUE NOT NULL,
            unit_id TEXT NOT NULL,
            species TEXT NOT NULL DEFAULT 'Asian Elephant',
            confidence REAL NOT NULL,
            detected_at TEXT NOT NULL,
            image_path TEXT NOT NULL,
            bbox_x REAL NOT NULL DEFAULT 31,
            bbox_y REAL NOT NULL DEFAULT 23,
            bbox_w REAL NOT NULL DEFAULT 29,
            bbox_h REAL NOT NULL DEFAULT 54,
            camera_mode TEXT NOT NULL DEFAULT 'Low-Light IR',
            deterrent_triggered TEXT NOT NULL DEFAULT 'Local Warning Cycle',
            is_simulated INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (unit_id) REFERENCES monitoring_units(unit_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS wildlife_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_id TEXT UNIQUE NOT NULL,
            event_id INTEGER,
            unit_id TEXT NOT NULL,
            location TEXT NOT NULL,
            detected_at TEXT NOT NULL,
            confidence REAL NOT NULL,
            severity TEXT NOT NULL CHECK(severity IN ('Critical', 'High', 'Medium', 'Low')),
            status TEXT NOT NULL CHECK(status IN ('New', 'Acknowledged', 'Under Investigation', 'Resolved')),
            notification_status TEXT NOT NULL,
            assigned_officer_id INTEGER,
            acknowledged_by INTEGER,
            acknowledged_at TEXT,
            resolved_at TEXT,
            image_path TEXT NOT NULL,
            notes TEXT,
            is_simulated INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (event_id) REFERENCES detection_events(id) ON DELETE SET NULL,
            FOREIGN KEY (unit_id) REFERENCES monitoring_units(unit_id) ON DELETE CASCADE,
            FOREIGN KEY (assigned_officer_id) REFERENCES users(id) ON DELETE SET NULL,
            FOREIGN KEY (acknowledged_by) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS incident_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            incident_id TEXT UNIQUE NOT NULL,
            alert_id TEXT,
            unit_id TEXT NOT NULL,
            detection_date TEXT NOT NULL,
            detection_time TEXT NOT NULL,
            location TEXT NOT NULL,
            confidence REAL NOT NULL,
            assigned_officer_name TEXT,
            response_time_mins INTEGER,
            resolution_status TEXT NOT NULL CHECK(resolution_status IN ('Resolved', 'In Progress', 'Pending Review')),
            outcome_notes TEXT,
            is_simulated INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (alert_id) REFERENCES wildlife_alerts(alert_id) ON DELETE SET NULL,
            FOREIGN KEY (unit_id) REFERENCES monitoring_units(unit_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            severity TEXT NOT NULL CHECK(severity IN ('Critical', 'High', 'Medium', 'Low', 'Info')),
            alert_id TEXT,
            unit_id TEXT,
            is_read INTEGER NOT NULL DEFAULT 0,
            read_by INTEGER,
            whatsapp_status TEXT NOT NULL DEFAULT 'Demo Placeholder (Not Sent)',
            created_at TEXT NOT NULL,
            FOREIGN KEY (alert_id) REFERENCES wildlife_alerts(alert_id) ON DELETE SET NULL,
            FOREIGN KEY (unit_id) REFERENCES monitoring_units(unit_id) ON DELETE SET NULL,
            FOREIGN KEY (read_by) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS system_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            setting_key TEXT UNIQUE NOT NULL,
            setting_value TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT,
            updated_by TEXT,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_name TEXT NOT NULL,
            action_type TEXT NOT NULL,
            summary TEXT NOT NULL,
            unit_id TEXT,
            created_at TEXT NOT NULL
        );
        """
    )
    db.commit()


def seed_demo_data(db, default_device_key):
    """Populate realistic hackathon demonstration data if database is empty."""
    existing = db.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
    if existing > 0:
        return

    now = datetime.now()

    def ts(minutes_ago=0, days_ago=0):
        return (now - timedelta(days=days_ago, minutes=minutes_ago)).strftime("%Y-%m-%d %H:%M:%S")

    def date_str(days_ago=0):
        return (now - timedelta(days=days_ago)).strftime("%Y-%m-%d")

    def time_str(minutes_ago=0):
        return (now - timedelta(minutes=minutes_ago)).strftime("%H:%M:%S")

    # 1. Users (password hashes generated via Werkzeug PBKDF2/scrypt)
    users = [
        (
            "admin",
            "admin@forestguard.gov",
            "Dr. Kavitha Raman",
            generate_password_hash("Admin@2026"),
            "Administrator",
            "FG-ADM-01",
            "Sathyamangalam Tiger Reserve Division",
            "+91 94430 10001",
            ts(days_ago=120),
        ),
        (
            "officer",
            "officer@forestguard.gov",
            "Arjun Nair",
            generate_password_hash("Officer@2026"),
            "Forest Officer",
            "FG-RNG-14",
            "Sathyamangalam North Range",
            "+91 94430 20412",
            ts(days_ago=95),
        ),
        (
            "meera.r",
            "meera.r@forestguard.gov",
            "Meera Rajendran",
            generate_password_hash("Officer@2026"),
            "Forest Officer",
            "FG-RNG-19",
            "Bannari East Range",
            "+91 94430 20518",
            ts(days_ago=80),
        ),
        (
            "suresh.k",
            "suresh.k@forestguard.gov",
            "Suresh Kumar",
            generate_password_hash("Officer@2026"),
            "Forest Officer",
            "FG-RNG-23",
            "Thalavady Border Range",
            "+91 94430 20640",
            ts(days_ago=60),
        ),
    ]
    db.executemany(
        """
        INSERT INTO users (username, email, full_name, password_hash, role, badge_id, division, phone, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    device_hash = generate_password_hash(default_device_key)

    # 2. Monitoring Units: 6 total (4 active, 1 maintenance, 1 offline)
    units = [
        (
            "FG-UNIT-001",
            "Dhimbam Ghat Corridor",
            "Sector A — Dhimbam Forest Border, Sathyamangalam",
            "North Corridor",
            11.5882,
            77.1156,
            "active",
            "Online",
            "4G LTE",
            88,
            "Charging",
            ts(minutes_ago=2),
            ts(minutes_ago=14),
            "Raspberry Pi 5 (8GB)",
            "Sony IMX290 Low-Light IR",
            "YOLOv8-Elephant-v2.1",
            device_hash,
            1,
            ts(days_ago=110),
        ),
        (
            "FG-UNIT-002",
            "Bannari Highway Edge",
            "Sector B — Bannari Elephant Crossing, Sathyamangalam",
            "East Corridor",
            11.5524,
            77.1520,
            "active",
            "Online",
            "4G LTE",
            92,
            "Charging",
            ts(minutes_ago=1),
            ts(minutes_ago=185),
            "Raspberry Pi 5 (8GB)",
            "Sony IMX290 Low-Light IR",
            "YOLOv8-Elephant-v2.1",
            device_hash,
            1,
            ts(days_ago=104),
        ),
        (
            "FG-UNIT-003",
            "Thalavady Agricultural Edge",
            "Sector C — Thalavady Farm Perimeter, Sathyamangalam",
            "West Corridor",
            11.7476,
            76.9621,
            "active",
            "Online",
            "LoRa Backup",
            76,
            "Charging",
            ts(minutes_ago=4),
            ts(minutes_ago=62),
            "Raspberry Pi 5 (8GB)",
            "Sony IMX290 Low-Light IR",
            "YOLOv8-Elephant-v2.1",
            device_hash,
            1,
            ts(days_ago=92),
        ),
        (
            "FG-UNIT-004",
            "Hasanur Waterhole Trail",
            "Sector D — Hasanur Reserve Trail, Sathyamangalam",
            "Central Corridor",
            11.6745,
            77.1432,
            "active",
            "Online",
            "4G LTE",
            81,
            "Idle",
            ts(minutes_ago=3),
            ts(days_ago=1, minutes_ago=40),
            "Raspberry Pi 5 (8GB)",
            "Sony IMX290 Low-Light IR",
            "YOLOv8-Elephant-v2.1",
            device_hash,
            1,
            ts(days_ago=88),
        ),
        (
            "FG-UNIT-005",
            "Bhavanisagar South Post",
            "Sector E — Bhavanisagar Buffer Track, Sathyamangalam",
            "South Corridor",
            11.4915,
            77.0840,
            "maintenance",
            "Degraded",
            "4G LTE",
            34,
            "Low Light",
            ts(minutes_ago=19),
            ts(days_ago=3, minutes_ago=120),
            "Raspberry Pi 5 (8GB)",
            "Sony IMX290 Low-Light IR",
            "YOLOv8-Elephant-v2.1",
            device_hash,
            1,
            ts(days_ago=75),
        ),
        (
            "FG-UNIT-006",
            "Germalam Plateau Gate",
            "Sector F — Germalam Foothill Crossing, Sathyamangalam",
            "South-East Corridor",
            11.6350,
            77.2480,
            "offline",
            "Offline",
            "Disconnected",
            12,
            "Fault",
            ts(days_ago=1, minutes_ago=290),
            ts(days_ago=6, minutes_ago=45),
            "Raspberry Pi 5 (8GB)",
            "Sony IMX290 Low-Light IR",
            "YOLOv8-Elephant-v2.1",
            device_hash,
            1,
            ts(days_ago=64),
        ),
    ]
    db.executemany(
        """
        INSERT INTO monitoring_units (
            unit_id, name, location, zone, latitude, longitude, status,
            camera_status, connectivity_status, battery_pct, solar_status,
            last_communication, last_detection, hardware_model, camera_model,
            ai_model, api_key_hash, is_demo, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        units,
    )

    # 3. Device Status snapshots
    statuses = [
        ("FG-UNIT-001", 88, 13.3, "Charging", 46.5, "Online", "4G LTE", 86, "Standby", "Standby", "Active (Local Warning)", "Active", 43.2, 34, 412, ts(minutes_ago=2)),
        ("FG-UNIT-002", 92, 13.4, "Charging", 51.2, "Online", "4G LTE", 91, "Standby", "Standby", "Standby", "Standby", 41.0, 29, 388, ts(minutes_ago=1)),
        ("FG-UNIT-003", 76, 13.0, "Charging", 38.4, "Online", "LoRa Backup", 64, "Standby", "Standby", "Standby", "Standby", 44.5, 41, 295, ts(minutes_ago=4)),
        ("FG-UNIT-004", 81, 13.1, "Idle", 12.0, "Online", "4G LTE", 78, "Standby", "Standby", "Standby", "Standby", 40.8, 25, 360, ts(minutes_ago=3)),
        ("FG-UNIT-005", 34, 12.3, "Low Light", 8.5, "Degraded", "4G LTE", 52, "Standby", "Standby", "Maintenance Check", "Standby", 46.1, 68, 120, ts(minutes_ago=19)),
        ("FG-UNIT-006", 12, 11.8, "Fault", 0.0, "Offline", "Disconnected", 0, "Offline", "Offline", "Offline", "Offline", 0.0, 74, 0, ts(days_ago=1, minutes_ago=290)),
    ]
    db.executemany(
        """
        INSERT INTO device_status (
            unit_id, battery_pct, battery_voltage, solar_charging_status, solar_watts,
            camera_status, network_connectivity, signal_strength, siren_status,
            speaker_status, warning_light_status, beacon_status, cpu_temp_c,
            storage_used_pct, uptime_hours, recorded_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        statuses,
    )

    # 4. Detection Events across past 28 days for rich charts
    day_img = "/static/images/camera-elephant-day.png"
    night_img = "/static/images/camera-elephant-night.png"
    farm_edge_img = "/static/images/camera-elephant-farm-edge.png"

    events = [
        ("EVT-2026-1018", "FG-UNIT-001", "Asian Elephant", 96.4, ts(minutes_ago=14), day_img, 31, 23, 29, 54, "Day", "Local Warning Cycle", 1, ts(minutes_ago=14)),
        ("EVT-2026-1017", "FG-UNIT-003", "Asian Elephant", 92.8, ts(minutes_ago=62), farm_edge_img, 27, 32, 26, 48, "Day", "Local Warning Cycle", 1, ts(minutes_ago=62)),
        ("EVT-2026-1016", "FG-UNIT-002", "Asian Elephant", 89.5, ts(minutes_ago=185), night_img, 31, 23, 29, 54, "Low-Light IR", "Local Warning Cycle", 1, ts(minutes_ago=185)),
        ("EVT-2026-1015", "FG-UNIT-004", "Asian Elephant", 94.1, ts(days_ago=1, minutes_ago=40), night_img, 31, 23, 29, 54, "Low-Light IR", "Local Warning Cycle", 1, ts(days_ago=1, minutes_ago=40)),
        ("EVT-2026-1014", "FG-UNIT-001", "Asian Elephant", 88.2, ts(days_ago=1, minutes_ago=210), day_img, 31, 23, 29, 54, "Day", "Local Warning Cycle", 1, ts(days_ago=1, minutes_ago=210)),
        ("EVT-2026-1013", "FG-UNIT-002", "Asian Elephant", 91.0, ts(days_ago=2, minutes_ago=95), night_img, 31, 23, 29, 54, "Low-Light IR", "Local Warning Cycle", 1, ts(days_ago=2, minutes_ago=95)),
        ("EVT-2026-1012", "FG-UNIT-005", "Asian Elephant", 83.7, ts(days_ago=3, minutes_ago=120), day_img, 31, 23, 29, 54, "Day", "Local Warning Cycle", 1, ts(days_ago=3, minutes_ago=120)),
        ("EVT-2026-1011", "FG-UNIT-003", "Asian Elephant", 95.3, ts(days_ago=4, minutes_ago=50), night_img, 31, 23, 29, 54, "Low-Light IR", "Local Warning Cycle", 1, ts(days_ago=4, minutes_ago=50)),
        ("EVT-2026-1010", "FG-UNIT-001", "Asian Elephant", 90.6, ts(days_ago=5, minutes_ago=170), night_img, 31, 23, 29, 54, "Low-Light IR", "Local Warning Cycle", 1, ts(days_ago=5, minutes_ago=170)),
        ("EVT-2026-1009", "FG-UNIT-006", "Asian Elephant", 86.9, ts(days_ago=6, minutes_ago=45), day_img, 31, 23, 29, 54, "Day", "Local Warning Cycle", 1, ts(days_ago=6, minutes_ago=45)),
        ("EVT-2026-1008", "FG-UNIT-002", "Asian Elephant", 93.4, ts(days_ago=8, minutes_ago=140), night_img, 31, 23, 29, 54, "Low-Light IR", "Local Warning Cycle", 1, ts(days_ago=8, minutes_ago=140)),
        ("EVT-2026-1007", "FG-UNIT-001", "Asian Elephant", 91.2, ts(days_ago=11, minutes_ago=80), day_img, 31, 23, 29, 54, "Day", "Local Warning Cycle", 1, ts(days_ago=11, minutes_ago=80)),
        ("EVT-2026-1006", "FG-UNIT-004", "Asian Elephant", 87.5, ts(days_ago=15, minutes_ago=220), night_img, 31, 23, 29, 54, "Low-Light IR", "Local Warning Cycle", 1, ts(days_ago=15, minutes_ago=220)),
        ("EVT-2026-1005", "FG-UNIT-003", "Asian Elephant", 94.8, ts(days_ago=19, minutes_ago=60), night_img, 31, 23, 29, 54, "Low-Light IR", "Local Warning Cycle", 1, ts(days_ago=19, minutes_ago=60)),
        ("EVT-2026-1004", "FG-UNIT-001", "Asian Elephant", 89.9, ts(days_ago=24, minutes_ago=130), day_img, 31, 23, 29, 54, "Day", "Local Warning Cycle", 1, ts(days_ago=24, minutes_ago=130)),
    ]
    db.executemany(
        """
        INSERT INTO detection_events (
            event_code, unit_id, species, confidence, detected_at, image_path,
            bbox_x, bbox_y, bbox_w, bbox_h, camera_mode, deterrent_triggered,
            is_simulated, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        events,
    )

    event_map = {
        row["event_code"]: row["id"]
        for row in db.execute("SELECT id, event_code FROM detection_events").fetchall()
    }
    user_map = {
        row["username"]: row["id"]
        for row in db.execute("SELECT id, username FROM users").fetchall()
    }

    # 5. Wildlife Alerts
    alerts = [
        ("ALT-2026-1042", event_map["EVT-2026-1018"], "FG-UNIT-001", "Sector A — Dhimbam Forest Border, Sathyamangalam", ts(minutes_ago=14), 96.4, "Critical", "New", "In-App Sent • WhatsApp Demo Placeholder", None, None, None, None, day_img, "Single bull elephant detected approaching boundary fencing. Local warning light cycle active.", 1),
        ("ALT-2026-1041", event_map["EVT-2026-1017"], "FG-UNIT-003", "Sector C — Thalavady Farm Perimeter, Sathyamangalam", ts(minutes_ago=62), 92.8, "High", "Acknowledged", "In-App Sent • WhatsApp Demo Placeholder", user_map["suresh.k"], user_map["suresh.k"], ts(minutes_ago=50), None, farm_edge_img, "Elephant movement near eastern crop boundary. Patrol team en route.", 1),
        ("ALT-2026-1040", event_map["EVT-2026-1016"], "FG-UNIT-002", "Sector B — Bannari Elephant Crossing, Sathyamangalam", ts(minutes_ago=185), 89.5, "High", "Under Investigation", "In-App Sent • WhatsApp Demo Placeholder", user_map["meera.r"], user_map["meera.r"], ts(minutes_ago=170), None, night_img, "Visual confirmation requested; highway speed advisory issued locally.", 1),
        ("ALT-2026-1039", event_map["EVT-2026-1015"], "FG-UNIT-004", "Sector D — Hasanur Reserve Trail, Sathyamangalam", ts(days_ago=1, minutes_ago=40), 94.1, "Critical", "Resolved", "In-App Sent • WhatsApp Demo Placeholder", user_map["officer"], user_map["officer"], ts(days_ago=1, minutes_ago=32), ts(days_ago=1, minutes_ago=5), night_img, "Herd retreated safely back into core forest reserve after patrol verification.", 1),
        ("ALT-2026-1038", event_map["EVT-2026-1014"], "FG-UNIT-001", "Sector A — Dhimbam Forest Border, Sathyamangalam", ts(days_ago=1, minutes_ago=210), 88.2, "Medium", "Resolved", "In-App Sent • WhatsApp Demo Placeholder", user_map["officer"], user_map["admin"], ts(days_ago=1, minutes_ago=195), ts(days_ago=1, minutes_ago=160), day_img, "Elephant lingered near grass buffer; returned toward river bank.", 1),
        ("ALT-2026-1037", event_map["EVT-2026-1013"], "FG-UNIT-002", "Sector B — Bannari Elephant Crossing, Sathyamangalam", ts(days_ago=2, minutes_ago=95), 91.0, "High", "Resolved", "In-App Sent • WhatsApp Demo Placeholder", user_map["meera.r"], user_map["meera.r"], ts(days_ago=2, minutes_ago=84), ts(days_ago=2, minutes_ago=48), night_img, "Confirmed safe crossing away from residential structures.", 1),
        ("ALT-2026-1036", event_map["EVT-2026-1012"], "FG-UNIT-005", "Sector E — Bhavanisagar Buffer Track, Sathyamangalam", ts(days_ago=3, minutes_ago=120), 83.7, "Low", "Resolved", "In-App Sent • WhatsApp Demo Placeholder", user_map["suresh.k"], user_map["suresh.k"], ts(days_ago=3, minutes_ago=98), ts(days_ago=3, minutes_ago=55), day_img, "Low-confidence daylight edge detection; verified as solitary elephant passing parallel to fence.", 1),
        ("ALT-2026-1035", event_map["EVT-2026-1011"], "FG-UNIT-003", "Sector C — Thalavady Farm Perimeter, Sathyamangalam", ts(days_ago=4, minutes_ago=50), 95.3, "Critical", "Resolved", "In-App Sent • WhatsApp Demo Placeholder", user_map["suresh.k"], user_map["admin"], ts(days_ago=4, minutes_ago=41), ts(days_ago=4, minutes_ago=12), night_img, "Field unit guided elephant away from paddy perimeter. No crop damage reported.", 1),
        ("ALT-2026-1034", event_map["EVT-2026-1010"], "FG-UNIT-001", "Sector A — Dhimbam Forest Border, Sathyamangalam", ts(days_ago=5, minutes_ago=170), 90.6, "Medium", "Resolved", "In-App Sent • WhatsApp Demo Placeholder", user_map["officer"], user_map["officer"], ts(days_ago=5, minutes_ago=158), ts(days_ago=5, minutes_ago=130), night_img, "Normal seasonal corridor movement verified via snapshot review.", 1),
        ("ALT-2026-1033", event_map["EVT-2026-1009"], "FG-UNIT-006", "Sector F — Germalam Foothill Crossing, Sathyamangalam", ts(days_ago=6, minutes_ago=45), 86.9, "Medium", "Resolved", "In-App Sent • WhatsApp Demo Placeholder", user_map["meera.r"], user_map["meera.r"], ts(days_ago=6, minutes_ago=25), ts(days_ago=6, minutes_ago=2), day_img, "Routine evening pass documented prior to battery maintenance notice.", 1),
    ]
    db.executemany(
        """
        INSERT INTO wildlife_alerts (
            alert_id, event_id, unit_id, location, detected_at, confidence,
            severity, status, notification_status, assigned_officer_id,
            acknowledged_by, acknowledged_at, resolved_at, image_path, notes, is_simulated
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        alerts,
    )

    # 6. Incident Records
    incidents = [
        ("INC-2026-0089", "ALT-2026-1042", "FG-UNIT-001", date_str(0), time_str(14), "Sector A — Dhimbam Forest Border, Sathyamangalam", 96.4, "Unassigned", None, "Pending Review", "Awaiting officer acknowledgement and field patrol dispatch.", 1, ts(minutes_ago=14)),
        ("INC-2026-0088", "ALT-2026-1041", "FG-UNIT-003", date_str(0), time_str(62), "Sector C — Thalavady Farm Perimeter, Sathyamangalam", 92.8, "Suresh Kumar", 12, "In Progress", "Patrol team monitoring boundary edge; animal moving parallel to treeline.", 1, ts(minutes_ago=62)),
        ("INC-2026-0087", "ALT-2026-1040", "FG-UNIT-002", date_str(0), time_str(185), "Sector B — Bannari Elephant Crossing, Sathyamangalam", 89.5, "Meera Rajendran", 15, "In Progress", "Checking IR clip and confirming road corridor clearance.", 1, ts(minutes_ago=185)),
        ("INC-2026-0086", "ALT-2026-1039", "FG-UNIT-004", date_str(1), "21:42:10", "Sector D — Hasanur Reserve Trail, Sathyamangalam", 94.1, "Arjun Nair", 8, "Resolved", "Herd calmly turned back toward reserve forest; zero property damage.", 1, ts(days_ago=1, minutes_ago=40)),
        ("INC-2026-0085", "ALT-2026-1038", "FG-UNIT-001", date_str(1), "16:18:22", "Sector A — Dhimbam Forest Border, Sathyamangalam", 88.2, "Arjun Nair", 15, "Resolved", "Border checked and cleared; local villagers notified via beat guard.", 1, ts(days_ago=1, minutes_ago=210)),
        ("INC-2026-0084", "ALT-2026-1037", "FG-UNIT-002", date_str(2), "22:05:40", "Sector B — Bannari Elephant Crossing, Sathyamangalam", 91.0, "Meera Rajendran", 11, "Resolved", "Elephant moved east into protected corridor; highway clear.", 1, ts(days_ago=2, minutes_ago=95)),
        ("INC-2026-0083", "ALT-2026-1036", "FG-UNIT-005", date_str(3), "17:44:05", "Sector E — Bhavanisagar Buffer Track, Sathyamangalam", 83.7, "Suresh Kumar", 22, "Resolved", "Lens moisture noted for maintenance follow-up; elephant moved south.", 1, ts(days_ago=3, minutes_ago=120)),
        ("INC-2026-0082", "ALT-2026-1035", "FG-UNIT-003", date_str(4), "23:19:12", "Sector C — Thalavady Farm Perimeter, Sathyamangalam", 95.3, "Suresh Kumar", 9, "Resolved", "Early warning light cycle + patrol prevented crop raiding.", 1, ts(days_ago=4, minutes_ago=50)),
        ("INC-2026-0081", "ALT-2026-1034", "FG-UNIT-001", date_str(5), "20:11:30", "Sector A — Dhimbam Forest Border, Sathyamangalam", 90.6, "Arjun Nair", 12, "Resolved", "Verified seasonal corridor transit; closed without incident.", 1, ts(days_ago=5, minutes_ago=170)),
        ("INC-2026-0080", "ALT-2026-1033", "FG-UNIT-006", date_str(6), "18:52:47", "Sector F — Germalam Foothill Crossing, Sathyamangalam", 86.9, "Meera Rajendran", 20, "Resolved", "Recorded safely. Battery replacement scheduled for unit.", 1, ts(days_ago=6, minutes_ago=45)),
        ("INC-2026-0079", None, "FG-UNIT-002", date_str(8), "21:14:00", "Sector B — Bannari Elephant Crossing, Sathyamangalam", 93.4, "Meera Rajendran", 10, "Resolved", "Patrol confirmed corridor quiet after 25 minutes.", 1, ts(days_ago=8, minutes_ago=140)),
        ("INC-2026-0078", None, "FG-UNIT-001", date_str(11), "19:03:20", "Sector A — Dhimbam Forest Border, Sathyamangalam", 91.2, "Arjun Nair", 14, "Resolved", "Deterrent beacon activated locally; elephant returned to forest.", 1, ts(days_ago=11, minutes_ago=80)),
        ("INC-2026-0077", None, "FG-UNIT-004", date_str(15), "22:45:10", "Sector D — Hasanur Reserve Trail, Sathyamangalam", 87.5, "Arjun Nair", 16, "Resolved", "Night patrol documented passage near waterhole.", 1, ts(days_ago=15, minutes_ago=220)),
        ("INC-2026-0076", None, "FG-UNIT-003", date_str(19), "01:12:44", "Sector C — Thalavady Farm Perimeter, Sathyamangalam", 94.8, "Suresh Kumar", 13, "Resolved", "Rapid intervention kept boundary fence intact.", 1, ts(days_ago=19, minutes_ago=60)),
    ]
    db.executemany(
        """
        INSERT INTO incident_records (
            incident_id, alert_id, unit_id, detection_date, detection_time,
            location, confidence, assigned_officer_name, response_time_mins,
            resolution_status, outcome_notes, is_simulated, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        incidents,
    )

    # 7. Notifications
    notifs = [
        ("Critical Elephant Detection — FG-UNIT-001", "Elephant detected at Sector A (Dhimbam Forest Border, Sathyamangalam) with 96.4% confidence. Awaiting acknowledgement.", "Critical", "ALT-2026-1042", "FG-UNIT-001", 0, None, "Demo Placeholder (Not Sent)", ts(minutes_ago=14)),
        ("High Priority Alert — FG-UNIT-003", "Detection at Thalavady Farm Perimeter, Sathyamangalam (92.8% confidence). Assigned to Suresh Kumar.", "High", "ALT-2026-1041", "FG-UNIT-003", 0, None, "Demo Placeholder (Not Sent)", ts(minutes_ago=62)),
        ("Unit Offline — FG-UNIT-006", "Germalam Plateau Gate missed heartbeat. Battery reported at 12% prior to disconnect.", "High", None, "FG-UNIT-006", 0, None, "Demo Placeholder (Not Sent)", ts(minutes_ago=180)),
        ("Maintenance Required — FG-UNIT-005", "Low-light camera visibility degraded at Bhavanisagar South Post. Battery at 34%.", "Medium", None, "FG-UNIT-005", 1, user_map["admin"], "Demo Placeholder (Not Sent)", ts(days_ago=1, minutes_ago=10)),
        ("Incident Resolved — INC-2026-0086", "Arjun Nair resolved Hasanur Reserve Trail alert in 8 minutes.", "Info", "ALT-2026-1039", "FG-UNIT-004", 1, user_map["officer"], "Demo Placeholder (Not Sent)", ts(days_ago=1, minutes_ago=5)),
    ]
    db.executemany(
        """
        INSERT INTO notifications (title, message, severity, alert_id, unit_id, is_read, read_by, whatsapp_status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        notifs,
    )

    # 8. System Settings
    settings = [
        ("in_app_notifications", "true", "notifications", "Enable real-time in-app alert banners", "system", ts(days_ago=30)),
        ("sound_alert_enabled", "false", "notifications", "Play subtle audio chime for new critical alerts", "system", ts(days_ago=30)),
        ("whatsapp_integration_enabled", "false", "notifications", "Placeholder for future approved WhatsApp Business API", "system", ts(days_ago=30)),
        ("email_digest_enabled", "true", "notifications", "Daily shift summary email digest preference", "system", ts(days_ago=30)),
        ("min_alert_severity", "Low", "alerts", "Minimum alert severity shown in active queue", "system", ts(days_ago=30)),
        ("confidence_threshold", "75", "alerts", "Edge AI minimum detection confidence percentage", "system", ts(days_ago=30)),
        ("auto_escalate_minutes", "15", "alerts", "Minutes before unacknowledged critical alert escalates", "system", ts(days_ago=30)),
        ("refresh_interval_seconds", "30", "dashboard", "Automatic telemetry polling interval in seconds", "system", ts(days_ago=30)),
        ("heartbeat_timeout_minutes", "15", "device", "Minutes before a silent unit is marked offline", "system", ts(days_ago=30)),
        ("local_safety_deterrent_policy", "Autonomous local cycle only (no remote siren override)", "device", "Approved physical safety policy for deployed units", "system", ts(days_ago=30)),
        ("division_name", "Sathyamangalam Tiger Reserve — Boundary Early Warning Cell", "system", "Primary operating department unit", "system", ts(days_ago=30)),
        ("project_id", "FTM_SM_03_03", "system", "FORESTGUARD sub-project identifier", "system", ts(days_ago=30)),
    ]
    db.executemany(
        """
        INSERT INTO system_settings (setting_key, setting_value, category, description, updated_by, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        settings,
    )

    # 9. Recent System Activities
    activities = [
        ("Edge AI Engine", "Detection", "New elephant detection recorded (96.4% confidence) at Dhimbam Ghat Corridor, Sathyamangalam.", "FG-UNIT-001", ts(minutes_ago=14)),
        ("Suresh Kumar", "Alert Action", "Acknowledged alert ALT-2026-1041 and dispatched boundary patrol.", "FG-UNIT-003", ts(minutes_ago=50)),
        ("Meera Rajendran", "Investigation", "Moved alert ALT-2026-1040 to Under Investigation.", "FG-UNIT-002", ts(minutes_ago=170)),
        ("System Monitor", "Connectivity", "No heartbeat received from Germalam Plateau Gate. Status set to Offline.", "FG-UNIT-006", ts(days_ago=1, minutes_ago=290)),
        ("System Monitor", "Maintenance", "Low solar charge and degraded lens score reported at Bhavanisagar South Post.", "FG-UNIT-005", ts(days_ago=1, minutes_ago=60)),
        ("Arjun Nair", "Incident Closed", "Marked incident INC-2026-0086 as Resolved (response time: 8 mins).", "FG-UNIT-004", ts(days_ago=1, minutes_ago=5)),
    ]
    db.executemany(
        """
        INSERT INTO activity_logs (actor_name, action_type, summary, unit_id, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        activities,
    )

    db.commit()


def init_app_db(app):
    """Ensure schema exists and seed demo data when initializing the Flask app."""
    with app.app_context():
        db = get_db()
        init_schema(db)
        seed_demo_data(db, app.config["DEFAULT_DEMO_DEVICE_KEY"])
    app.teardown_appcontext(close_db)
