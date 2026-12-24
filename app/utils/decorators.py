from functools import wraps

from flask import abort, flash, jsonify, redirect, request, url_for
from flask_login import current_user


def _deny(message: str, status_code: int = 403, redirect_endpoint: str | None = None):
    if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.path.startswith("/api/"):
        return jsonify({"success": False, "error": message}), status_code
    flash(message, "danger")
    if redirect_endpoint:
        return redirect(url_for(redirect_endpoint))
    abort(status_code)


def role_required(*roles: str, require_approved: bool = True):
    """Enforce server-side role-based access control and account approval."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                if request.is_json or request.path.startswith("/api/"):
                    return jsonify({"success": False, "error": "Authentication required."}), 401
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("auth.login", next=request.url))

            if not current_user.is_active:
                return _deny("Your account has been deactivated. Contact support.", 403)

            if current_user.role not in roles:
                return _deny("You do not have permission to access this resource.", 403)

            if require_approved and not current_user.is_approved:
                if request.is_json or request.path.startswith("/api/"):
                    return jsonify({"success": False, "error": "Account pending administrator approval."}), 403
                flash("Your account is pending administrator approval.", "warning")
                return redirect(url_for("auth.pending_approval"))

            return fn(*args, **kwargs)

        return wrapper

    return decorator
