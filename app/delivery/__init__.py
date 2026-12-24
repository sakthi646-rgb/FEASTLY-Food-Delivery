from flask import Blueprint

delivery_bp = Blueprint("delivery", __name__, url_prefix="/delivery")

from app.delivery import routes  # noqa: E402, F401
