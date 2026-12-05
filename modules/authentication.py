from functools import wraps
from flask import session, redirect, url_for, flash
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection
from modules.file_handler import log_activity


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("Administrator privileges are required for this action.", "danger")
            return redirect(url_for("dashboard"))
        return f(*args, **kwargs)
    return decorated


def authenticate_user(username, password):
    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()
    if user and user["is_active"] == 1 and check_password_hash(user["password_hash"], password):
        conn.execute("UPDATE users SET last_login = datetime('now', 'localtime') WHERE id = ?", (user["id"],))
        conn.commit()
        conn.close()
        log_activity("INFO", "User logged in.", user["username"])
        return dict(user)
    conn.close()
    log_activity("WARNING", f"Failed login attempt for username '{username}'.", username or "Unknown")
    return None


def change_user_password(user_id, current_password, new_password, username="User"):
    if len(new_password) < 6:
        return False, "New password must be at least 6 characters long."
    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user or not check_password_hash(user["password_hash"], current_password):
        conn.close()
        return False, "Current password is incorrect."
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_password), user_id),
    )
    conn.commit()
    conn.close()
    log_activity("INFO", "User changed password.", username)
    return True, "Password updated successfully."


def get_all_users():
    conn = get_db_connection()
    users = conn.execute(
        "SELECT id, username, full_name, email, role, is_active, created_at, last_login FROM users ORDER BY id ASC"
    ).fetchall()
    conn.close()
    return [dict(u) for u in users]


def create_user(username, full_name, email, password, role="staff", actor="Admin"):
    if not username or not full_name or not password:
        return False, "Username, full name, and password are required."
    if len(password) < 6:
        return False, "Password must be at least 6 characters."
    if role not in ("admin", "staff"):
        role = "staff"
    conn = get_db_connection()
    try:
        conn.execute(
            "INSERT INTO users (username, full_name, email, password_hash, role, is_active) VALUES (?, ?, ?, ?, ?, 1)",
            (username.strip(), full_name.strip(), email.strip(), generate_password_hash(password), role),
        )
        conn.commit()
        log_activity("INFO", f"Created user '{username}' with role '{role}'.", actor)
        return True, f"User '{username}' created successfully."
    except Exception as e:
        return False, f"Could not create user: {e}"
    finally:
        conn.close()


def register_user(username, full_name, email, password, confirm_password):
    """Self-service user registration for new staff accounts."""
    username = (username or "").strip()
    full_name = (full_name or "").strip()
    email = (email or "").strip()

    if not username or not full_name or not email or not password:
        return False, "All fields are required."
    if len(username) < 3:
        return False, "Username must be at least 3 characters long."
    if len(password) < 6:
        return False, "Password must be at least 6 characters long."
    if password != confirm_password:
        return False, "Passwords do not match."

    conn = get_db_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM users WHERE LOWER(username) = LOWER(?)", (username,)
        ).fetchone()
        if existing:
            return False, f"Username '{username}' is already taken. Please choose another."

        conn.execute(
            "INSERT INTO users (username, full_name, email, password_hash, role, is_active) VALUES (?, ?, ?, ?, 'staff', 1)",
            (username, full_name, email, generate_password_hash(password)),
        )
        conn.commit()
        log_activity("INFO", f"New user '{username}' registered.", username)
        return True, "Account created successfully! You can now sign in."
    except Exception as e:
        conn.rollback()
        log_activity("ERROR", f"Registration failed for '{username}': {e}", "System")
        return False, f"Registration failed: {e}"
    finally:
        conn.close()


def toggle_user_status(user_id, current_user_id, actor="Admin"):
    if int(user_id) == int(current_user_id):
        return False, "You cannot deactivate your own account."
    conn = get_db_connection()
    user = conn.execute("SELECT id, username, is_active FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        conn.close()
        return False, "User not found."
    new_status = 0 if user["is_active"] == 1 else 1
    conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_status, user_id))
    conn.commit()
    conn.close()
    state = "activated" if new_status == 1 else "deactivated"
    log_activity("INFO", f"User '{user['username']}' {state}.", actor)
    return True, f"User '{user['username']}' {state}."


def delete_user(user_id, current_user_id, actor="Admin"):
    if int(user_id) == int(current_user_id):
        return False, "You cannot delete your own account."
    conn = get_db_connection()
    user = conn.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        conn.close()
        return False, "User not found."
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    log_activity("WARNING", f"Deleted user '{user['username']}'.", actor)
    return True, f"User '{user['username']}' deleted."
