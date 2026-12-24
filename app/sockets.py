from flask_login import current_user
from flask_socketio import emit, join_room, leave_room

from app.extensions import db, socketio
from app.models import Order, Restaurant


def can_access_order_room(user, order: Order) -> bool:
    """Server-side authorization check for joining an order's Socket.IO room."""
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.role == "admin":
        return True
    if user.role == "customer" and order.customer_id == user.id:
        return True
    if user.role == "delivery_partner" and order.delivery_partner_id == user.id:
        return True
    if user.role == "restaurant_owner":
        rest = db.session.get(Restaurant, order.restaurant_id)
        if rest and rest.owner_id == user.id:
            return True
    return False


@socketio.on("join_order_room")
def handle_join_order_room(data):
    order_id = (data or {}).get("order_id")
    if not order_id:
        emit("socket_error", {"error": "Missing order_id"})
        return
    try:
        order = db.session.get(Order, int(order_id))
    except (TypeError, ValueError):
        order = None

    if not order or not can_access_order_room(current_user, order):
        emit("socket_error", {"error": "Unauthorized to track this order."})
        return

    room = f"order_{order.id}"
    join_room(room)
    emit("joined_order_room", {"order_id": order.id, "status": order.status})


@socketio.on("leave_order_room")
def handle_leave_order_room(data):
    order_id = (data or {}).get("order_id")
    if order_id:
        leave_room(f"order_{order_id}")


@socketio.on("join_restaurant_room")
def handle_join_restaurant_room(data):
    rest_id = (data or {}).get("restaurant_id")
    if not current_user.is_authenticated or not rest_id:
        return
    try:
        rest = db.session.get(Restaurant, int(rest_id))
    except (TypeError, ValueError):
        return
    if rest and (current_user.role == "admin" or rest.owner_id == current_user.id):
        join_room(f"restaurant_{rest.id}")
        emit("joined_restaurant_room", {"restaurant_id": rest.id})


@socketio.on("join_delivery_pool")
def handle_join_delivery_pool():
    if (
        current_user.is_authenticated
        and current_user.role == "delivery_partner"
        and current_user.is_approved
    ):
        join_room("delivery_partners")
        emit("joined_delivery_pool", {"ok": True})
