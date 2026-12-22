# FORESTGUARD — AI-Based Elephant Detection and Early Warning System

**Project ID:** `FTM_SM_03_03`  
**Main Project ID:** `FTM_MP_03`

FORESTGUARD is a clean, government-department monitoring and early warning dashboard built for forest officers to monitor solar-powered Raspberry Pi 5 elephant-detection units deployed along forest boundaries.

---

## Features Implemented

- **Role-Based Authentication (`/login`, `/logout`)** — Secure password hashing via Werkzeug, form validation, show/hide password toggle, and clearly labelled hackathon demo credentials.
- **Command Dashboard (`/dashboard`)** — Six KPI cards, 7-day elephant detection trend chart (Chart.js), OpenStreetMap boundary preview (Leaflet.js), recent wildlife alerts, monitoring unit status, recent system activities, and Administrator Demo Mode simulator button.
- **Live Monitoring (`/monitoring`)** — Monitoring unit selector, simulated live/offline camera feed with elephant detection bounding box, confidence percentage, timestamps, telemetry sidebar, detection snapshot modal, and Raspberry Pi 5 integration readiness.
- **Forest Boundary Map (`/map`)** — Leaflet.js + OpenStreetMap with colour-coded markers (`Green` Active, `Red` Elephant Detected, `Yellow` Maintenance, `Grey` Offline), status filter, legend, and detailed popups.
- **Wildlife Alert Management (`/alerts`)** — Searchable and filterable alert queue with snapshot thumbnails, severity/status badges, View Details, Acknowledge, Assign Officer, and Mark as Resolved actions.
- **Device Management (`/devices`)** — Table-based telemetry for Raspberry Pi 5 units, LiFePO4 battery, MPPT solar charging, camera, connectivity, and read-only warning actuator status (siren, speaker, lights, beacon).
- **Incident History (`/incidents`)** — Searchable, date/status-filterable, paginated archive with detail modal.
- **Reports & Analytics (`/reports`)** — Daily, weekly, and monthly detection charts, top affected locations, resolved vs unresolved incidents, device availability, CSV download (`/reports/export/csv`), and print stylesheet.
- **Settings (`/settings`)** — Account profile update, persistent notification and alert preferences, WhatsApp placeholder notice, Admin Demo Mode simulator, system information, and device configuration reference.
- **In-App Notifications** — Unread badge count, live notification dropdown, mark single/all as read, and WhatsApp demo placeholder note.

---

## Demo Credentials (Hackathon Demonstration)

| Role | Email | Password |
|------|-------|----------|
| Forest Officer | `officer@forestguard.gov` | `Officer@2026` |
| Administrator | `admin@forestguard.gov` | `Admin@2026` |

> **Demo Mode Notice:** The application ships with realistic simulated data for **6 monitoring units** (4 active, 1 maintenance, 1 offline), detections, alerts, incidents, and notifications. No real WhatsApp messages are sent and no physical sirens are triggered remotely.

---

## Installation & Execution

```bash
# 1. Navigate to the FORESTGUARD folder
cd FORESTGUARD

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the application
python app.py
```

Open `http://127.0.0.1:5000/` in your browser. The SQLite database (`database/forestguard.db`) is automatically initialized and seeded on first startup.

---

## Environment Variables (Optional)

| Variable | Description |
|----------|-------------|
| `FORESTGUARD_SECRET_KEY` | Flask session secret key (override in production) |
| `FORESTGUARD_DEMO_MODE` | `true` or `false` (defaults to `true`) |
| `FORESTGUARD_DEMO_DEVICE_KEY` | Default API key seeded for demo Raspberry Pi units |
| `FORESTGUARD_DB_PATH` | Custom SQLite database file path |

---

## Hardware REST API (Raspberry Pi 5 Integration)

Device endpoints use separate authentication from officer login via headers:
- `X-Device-ID`: e.g., `FG-UNIT-001`
- `X-Device-Key`: provisioned per-unit key (`fg-pi5-demo-token-2026` in demo seed)

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `POST` | `/api/device/heartbeat` | Update unit connectivity heartbeat |
| `POST` | `/api/device/status` | Full hardware & actuator telemetry snapshot |
| `POST` | `/api/device/battery` | Lightweight LiFePO4 & solar charge update |
| `POST` | `/api/device/detection` | Ingest elephant detection event + optional image upload |
| `POST` | `/api/device/camera-feed` | Update camera stream status metadata |

---

## Folder Structure

```text
FORESTGUARD/
├── app.py
├── config.py
├── requirements.txt
├── README.md
├── database/
│   ├── __init__.py
│   ├── db.py
│   └── forestguard.db       # Created automatically on startup
├── routes/
│   ├── __init__.py
│   ├── auth.py
│   ├── views.py
│   └── api.py
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── dashboard.html
│   ├── monitoring.html
│   ├── map.html
│   ├── alerts.html
│   ├── devices.html
│   ├── incidents.html
│   ├── reports.html
│   ├── settings.html
│   └── error.html
├── static/
│   ├── css/style.css
│   ├── js/app.js
│   └── images/
└── uploads/
```
