"""FORESTGUARD — AI-Based Elephant Detection and Early Warning System.

Project ID: FTM_SM_03_03
Main Project ID: FTM_MP_03
"""

import os
from flask import Flask, render_template, session
from config import Config
from database.db import init_app_db, get_db
from routes.auth import auth_bp
from routes.views import views_bp
from routes.api import api_bp


def create_app():
    """Application factory creating and configuring the Flask instance."""
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(app.config["DATABASE_DIR"], exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    init_app_db(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)

    @app.context_processor
    def inject_globals():
        """Inject shared branding, user session, and unread alert counts into templates."""
        unread_count = 0
        if "user_id" in session:
            try:
                db = get_db()
                unread_count = db.execute(
                    "SELECT COUNT(*) AS c FROM notifications WHERE is_read = 0"
                ).fetchone()["c"]
            except Exception:
                unread_count = 0
        return {
            "app_name": app.config["PROJECT_NAME"],
            "app_subtitle": app.config["PROJECT_SUBTITLE"],
            "project_id": app.config["PROJECT_ID"],
            "main_project_id": app.config["MAIN_PROJECT_ID"],
            "demo_mode": app.config["DEMO_MODE"],
            "unread_notifications_count": unread_count,
        }

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", code=404, message="The requested page could not be found."), 404

    @app.errorhandler(500)
    def server_error(error):
        return render_template("error.html", code=500, message="An unexpected server error occurred. Please try again."), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
