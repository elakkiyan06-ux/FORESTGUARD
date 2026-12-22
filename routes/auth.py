"""Authentication blueprint and role-based access control decorators."""

from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import check_password_hash
from database.db import get_db

auth_bp = Blueprint("auth", __name__)


def login_required(view):
    """Protect routes so only authenticated officers can access them."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def role_required(*allowed_roles):
    """Restrict access to specific officer roles."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Authentication required"}), 401
                return redirect(url_for("auth.login"))
            if session.get("user_role") not in allowed_roles:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Insufficient permissions for this action"}), 403
                flash("You do not have permission to access that section.", "error")
                return redirect(url_for("views.dashboard"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Render login page and authenticate forest officers or administrators."""
    if "user_id" in session and request.method == "GET":
        return redirect(url_for("views.dashboard"))

    error = None
    identifier_val = ""
    selected_role = "Forest Officer"

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        selected_role = request.form.get("role", "").strip()

        identifier_val = identifier

        if not identifier or not password:
            error = "Please enter both your email/username and password."
        elif selected_role not in ("Forest Officer", "Administrator"):
            error = "Please select a valid officer role."
        else:
            db = get_db()
            user = db.execute(
                """
                SELECT * FROM users
                WHERE (LOWER(email) = LOWER(?) OR LOWER(username) = LOWER(?))
                  AND is_active = 1
                """,
                (identifier, identifier),
            ).fetchone()

            if not user or not check_password_hash(user["password_hash"], password):
                error = "Invalid email/username or password. Please verify your credentials."
            elif user["role"] != selected_role:
                error = f"Account role mismatch. This account is registered as '{user['role']}'."
            else:
                session.clear()
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                session["user_name"] = user["full_name"]
                session["user_email"] = user["email"]
                session["user_role"] = user["role"]
                session["user_badge"] = user["badge_id"]
                session["user_division"] = user["division"]

                db.execute(
                    """
                    INSERT INTO activity_logs (actor_name, action_type, summary, unit_id, created_at)
                    VALUES (?, 'Login', ?, NULL, datetime('now', 'localtime'))
                    """,
                    (user["full_name"], f"{user['role']} signed into monitoring console."),
                )
                db.commit()

                next_url = request.args.get("next", "")
                if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                    return redirect(next_url)
                return redirect(url_for("views.dashboard"))

    return render_template(
        "login.html",
        error=error,
        identifier_val=identifier_val,
        selected_role=selected_role,
    )


@auth_bp.route("/logout")
def logout():
    """Clear officer session and redirect to login page."""
    user_name = session.get("user_name")
    if user_name:
        try:
            db = get_db()
            db.execute(
                """
                INSERT INTO activity_logs (actor_name, action_type, summary, unit_id, created_at)
                VALUES (?, 'Logout', ?, NULL, datetime('now', 'localtime'))
                """,
                (user_name, "Signed out of FORESTGUARD monitoring console."),
            )
            db.commit()
        except Exception:
            pass
    session.clear()
    flash("You have been safely signed out.", "info")
    return redirect(url_for("auth.login"))
