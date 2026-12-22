# FORESTGUARD - AI-Based Elephant Detection and Early Warning System

## Problem Statement
In forest-border villages and agricultural belts, residents and forest officers often lack real-time visibility when wild elephants cross boundary corridors in search of food and water. Existing monitoring depends heavily on manual patrolling, delayed phone calls, and fragmented incident logs, which leaves little time to issue early warnings and creates serious risks of crop loss, property damage, and human-wildlife encounters.

## Description
FORESTGUARD is a web-based monitoring and early warning dashboard built for forest officers and administrators to track solar-powered Raspberry Pi 5 camera detection units along forest boundaries. When an edge unit detects elephant movement via low-light computer vision and triggers local audio-visual deterrents (siren, speaker, and red LED warning lights), it reports telemetry, detection snapshots, and device health over a REST API to the Flask backend. Officers can monitor live unit status, inspect boundary hotspots on an interactive map, manage alerts and incidents, and export reports from one centralized portal.

## Key Features
- Role-based officer and administrator authentication (`/login`, `/logout`) using Werkzeug password hashing
- Command dashboard with live KPI cards, 7-day elephant detection trend charts, and recent activity feed
- Interactive forest boundary map displaying colour-coded unit markers (`Active`, `Elephant Detected`, `Maintenance`, `Offline`)
- Live unit monitoring view with camera status, detection confidence overlays, bounding box snapshots, and an Admin Demo Simulator
- Wildlife alert queue with severity badges, acknowledgment, officer assignment, and resolution tracking
- Device telemetry table tracking Raspberry Pi 5 health, LiFePO4 battery voltage, MPPT solar charging, and warning actuator state
- Searchable incident history and analytics reports with CSV export (`/reports/export/csv`) and print support

## Technologies Used
- Frontend: HTML5, CSS3, JavaScript, Jinja2 Templates, Chart.js, Leaflet.js (OpenStreetMap)
- Backend: Python 3.12, Flask 3.1.0, Werkzeug 3.1.3, Gunicorn
- Database: SQLite (`database/forestguard.db`, auto-initialized and seeded on startup)
- Authentication: Flask session-based role auth (`Forest Officer` and `Administrator`) + Device API key headers (`X-Device-ID`, `X-Device-Key`)
- Hardware / Edge Integration: REST API endpoints (`/api/device/heartbeat`, `/api/device/status`, `/api/device/battery`, `/api/device/detection`, `/api/device/camera-feed`) for Raspberry Pi 5 + YOLOv8-Elephant units

## Tools Used
- Visual Studio Code / Antigravity IDE
- Git and GitHub
- Python `venv` and `pip`
- Browser DevTools & REST API testing (`curl` / PowerShell)
- Render / Gunicorn deployment configuration (`render.yaml`, `Procfile`)

## Team Members
| Name | Roll Number | Role |
|---------------------|--------------|---------------------------------------------------|
| ELAKKIYAN VELUSAMY | 7376252IT155 | Team lead, backend & system architecture |
| RAKHAVI C | 7376252IT294 | Frontend, dashboard & UI design |
| MADHUVARUN PS | 7376252IT235 | AI elephant detection & Raspberry Pi integration |
| SIDDHARTHAN N A | 7376252IT345 | Database design, REST APIs & security |
| SHRUTI D K | 7376252IT343 | Boundary map, analytics & testing |
| KAVIN R A | 7376252IT214 | Hardware setup, solar/power telemetry & docs |

## How to Run
1. Clone the repository:
   git clone https://github.com/elakkiyan06-ux/FORESTGUARD.git
2. Navigate to the project folder and create a virtual environment:
   cd FORESTGUARD
   python -m venv .venv
3. Activate the virtual environment:
   Windows PowerShell: .venv\Scripts\Activate.ps1
   macOS / Linux: source .venv/bin/activate
4. Install dependencies:
   pip install -r requirements.txt
5. Start the application:
   python app.py
6. Open http://127.0.0.1:5000 in the browser and sign in with demo credentials:
   - Forest Officer: `officer@forestguard.gov` / `Officer@2026`
   - Administrator: `admin@forestguard.gov` / `Admin@2026`
