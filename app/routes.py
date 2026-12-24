from flask import jsonify
from app.extensions import db
from sqlalchemy import text


def register_core_routes(app):
    @app.route("/health")
    def health_check():
        db_ok = True
        try:
            db.session.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        return jsonify({"status": "ok" if db_ok else "degraded", "app": "FEASTLY"}), (200 if db_ok else 503)
