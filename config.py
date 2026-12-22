"""Configuration settings for FORESTGUARD monitoring web application.

Project ID: FTM_SM_03_03
Main Project ID: FTM_MP_03
"""

import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Base application configuration loaded from environment where available."""

    PROJECT_NAME = "FORESTGUARD"
    PROJECT_SUBTITLE = "AI-Based Elephant Detection and Early Warning System"
    PROJECT_ID = "FTM_SM_03_03"
    MAIN_PROJECT_ID = "FTM_MP_03"

    # Override via environment variables in any non-demo deployment.
    SECRET_KEY = os.environ.get("FORESTGUARD_SECRET_KEY", "forestguard-demo-dev-key-change-in-prod")
    DEMO_MODE = os.environ.get("FORESTGUARD_DEMO_MODE", "true").lower() == "true"

    DATABASE_DIR = os.path.join(BASE_DIR, "database")
    DATABASE_PATH = os.environ.get(
        "FORESTGUARD_DB_PATH",
        os.path.join(DATABASE_DIR, "forestguard.db"),
    )

    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB upload limit for detection snapshots
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Default demo device API key used only when seeding demo units.
    # Physical Raspberry Pi units authenticate via X-Device-ID + X-Device-Key.
    DEFAULT_DEMO_DEVICE_KEY = os.environ.get("FORESTGUARD_DEMO_DEVICE_KEY", "fg-pi5-demo-token-2026")

    # Session cookie hardening
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
