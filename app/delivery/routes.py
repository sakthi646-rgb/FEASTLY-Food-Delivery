from datetime import timedelta, timezone
from decimal import Decimal

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.delivery import delivery_bp
from app.extensions import db
from app.models import DeliveryPartner, Order, Review
from app.services.order_service import accept_delivery_atomically, transition_order_status
from app.utils.decorators import role_required
from app.utils.timezone import now_ist


def _ensure_partner_profile() -> DeliveryPartner:
    dp = DeliveryPartner.query.filter_by(user_id=current_user.id).first()
    if not dp:
        dp = DeliveryPartner(
            user_id=current_user.id,
            vehicle_type="Motorcycle",
            vehicle_number="TN-01-FEAST",
            license_number="DL-PENDING",
        )
        db.session.add(dp)
        db.session.commit()
    return dp


@delivery_bp.route("/dashboard")
@role_required("delivery_partner")
def dashboard():
    dp = _ensure_partner_profile()

    available_orders = []
    if dp.is_online:
        available_orders = (
            Order.query.filter(
                Order.status == "Ready for Pickup",
                Order.delivery_partner_id.is_(None),
            )
            .order_by(Order.created_at.asc())
            .all()
        )

    active_deliveries = (
        Order.query.filter(
            Order.delivery_partner_id == current_user.id,
            Order.status.in_(["Ready for Pickup", "Out for Delivery"]),
        )
        .order_by(Order.created_at.desc())
        .all()
    )

    completed_orders = (
        Order.query.filter(
            Order.delivery_partner_id == current_user.id,
            Order.status == "Delivered",
        )
        .order_by(Order.delivered_at.desc())
        .all()
    )

    today_ist = now_ist().replace(hour=0, minute=0, second=0, microsecond=0)
    today_utc = today_ist.astimezone(timezone.utc).replace(tzinfo=None)
    week_utc = (today_ist - timedelta(days=7)).astimezone(timezone.utc).replace(tzinfo=None)

    today_earnings = sum(
        (
            o.delivery_partner_earning or Decimal("0.00")
            for o in completed_orders
            if o.delivered_at and o.delivered_at >= today_utc
        ),
        Decimal("0.00"),
    )
    weekly_earnings = sum(
        (
            o.delivery_partner_earning or Decimal("0.00")
            for o in completed_orders
            if o.delivered_at and o.delivered_at >= week_utc
        ),
        Decimal("0.00"),
    )

    recent_ratings = (
        Review.query.filter(
            Review.delivery_partner_id == current_user.id,
            Review.delivery_rating.isnot(None),
        )
        .order_by(Review.created_at.desc())
        .limit(8)
        .all()
    )

    return render_template(
        "delivery/dashboard.html",
        partner=dp,
        available_orders=available_orders,
        active_deliveries=active_deliveries,
        completed_orders=completed_orders[:15],
        today_earnings=today_earnings,
        weekly_earnings=weekly_earnings,
        recent_ratings=recent_ratings,
    )


@delivery_bp.route("/toggle-online", methods=["POST"])
@role_required("delivery_partner")
def toggle_online():
    dp = _ensure_partner_profile()
    dp.is_online = not dp.is_online
    db.session.commit()
    flash(f"You are now {'Online' if dp.is_online else 'Offline'}.", "info")
    return redirect(url_for("delivery.dashboard"))


@delivery_bp.route("/orders/<int:order_id>/accept", methods=["POST"])
@role_required("delivery_partner")
def accept_order(order_id: int):
    dp = _ensure_partner_profile()
    if not dp.is_online:
        flash("Go Online first to accept delivery orders.", "warning")
        return redirect(url_for("delivery.dashboard"))

    ok, msg = accept_delivery_atomically(order_id, current_user)
    flash(msg, "success" if ok else "warning")
    return redirect(url_for("delivery.dashboard"))


@delivery_bp.route("/orders/<int:order_id>/pickup", methods=["POST"])
@role_required("delivery_partner")
def mark_picked_up(order_id: int):
    order = Order.query.filter_by(id=order_id, delivery_partner_id=current_user.id).first_or_404()
    ok, msg = transition_order_status(
        order,
        "Out for Delivery",
        current_user,
        notes=f"Order picked up by {current_user.full_name} and is out for delivery.",
    )
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("delivery.dashboard"))


@delivery_bp.route("/orders/<int:order_id>/deliver", methods=["POST"])
@role_required("delivery_partner")
def mark_delivered(order_id: int):
    order = Order.query.filter_by(id=order_id, delivery_partner_id=current_user.id).first_or_404()
    ok, msg = transition_order_status(
        order,
        "Delivered",
        current_user,
        notes=f"Order delivered by {current_user.full_name}.",
    )
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("delivery.dashboard"))


@delivery_bp.route("/profile", methods=["GET", "POST"])
@role_required("delivery_partner")
def profile():
    dp = _ensure_partner_profile()
    if request.method == "POST":
        current_user.full_name = (request.form.get("full_name") or current_user.full_name).strip()
        current_user.phone = (request.form.get("phone") or current_user.phone or "").strip()
        dp.vehicle_type = (request.form.get("vehicle_type") or dp.vehicle_type).strip()
        dp.vehicle_number = (request.form.get("vehicle_number") or dp.vehicle_number).strip().upper()
        dp.license_number = (request.form.get("license_number") or dp.license_number).strip().upper()
        dp.city = (request.form.get("city") or dp.city).strip()
        db.session.commit()
        flash("Delivery partner profile updated.", "success")
        return redirect(url_for("delivery.profile"))
    return render_template("delivery/profile.html", partner=dp)
