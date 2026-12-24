import uuid
from datetime import timedelta
from decimal import Decimal

from flask import current_app
from sqlalchemy import update

from app.extensions import db, socketio
from app.models import (
    Cart,
    CartItem,
    Coupon,
    CouponUsage,
    DeliveryPartner,
    MenuItem,
    Order,
    OrderItem,
    OrderItemAddon,
    OrderStatusHistory,
    Payment,
    VALID_STATUS_TRANSITIONS,
)
from app.services.audit_service import create_notification
from app.services.cart_service import calculate_cart_totals, validate_coupon_for_cart
from app.utils.timezone import utc_now_naive


def generate_order_number() -> str:
    stamp = utc_now_naive().strftime("%Y%m%d")
    suffix = uuid.uuid4().hex[:6].upper()
    return f"FST-{stamp}-{suffix}"


def emit_order_update(order: Order, event_name: str = "order_status_updated") -> None:
    """Broadcast order update to authorized order room and restaurant/partner feeds."""
    payload = {
        "order_id": order.id,
        "order_number": order.order_number,
        "status": order.status,
        "payment_status": order.payment_status,
        "delivery_partner_name": order.delivery_partner.full_name if order.delivery_partner else None,
        "delivery_partner_phone": order.delivery_partner.phone if order.delivery_partner else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
    }
    try:
        socketio.emit(event_name, payload, to=f"order_{order.id}")
        socketio.emit("restaurant_order_event", payload, to=f"restaurant_{order.restaurant_id}")
        if order.status == "Ready for Pickup":
            socketio.emit("delivery_pool_update", payload, to="delivery_partners")
    except Exception as exc:
        current_app.logger.debug("Socket emit warning: %s", exc)


def place_order_from_cart(
    user,
    recipient_name: str,
    phone: str,
    address_snapshot: str,
    city: str,
    postal_code: str,
    payment_method: str,
    delivery_instructions: str | None = None,
) -> tuple[Order | None, str]:
    """Create an Order atomically inside a database transaction."""
    cart = Cart.query.filter_by(user_id=user.id).first()
    if not cart or not cart.items:
        return None, "Your cart is empty."

    restaurant = cart.restaurant
    if not restaurant or not restaurant.is_active or not restaurant.is_accepting_orders:
        return None, "This restaurant is not accepting orders right now."

    if not restaurant.is_open_now:
        return None, f"{restaurant.name} is currently closed (Hours: {restaurant.operating_hours_label})."

    # Re-validate all items & compute totals from database prices
    valid_items = [ci for ci in cart.items if ci.menu_item and ci.menu_item.is_available]
    if not valid_items:
        return None, "No available items found in your cart."

    totals = calculate_cart_totals(cart)
    if totals["subtotal"] < restaurant.minimum_order_amount:
        return (
            None,
            f"Minimum order amount for {restaurant.name} is ₹{restaurant.minimum_order_amount:.2f}.",
        )

    if payment_method not in ("cod", "razorpay"):
        return None, "Invalid payment method selected."

    now = utc_now_naive()
    eta = now + timedelta(minutes=restaurant.estimated_delivery_mins)
    partner_earning = max(Decimal("30.00"), (totals["delivery_fee"] * Decimal("0.80")).quantize(Decimal("0.01")))

    try:
        coupon_obj = None
        if cart.coupon_id and totals["discount_amount"] > Decimal("0.00"):
            coupon_obj = db.session.get(Coupon, cart.coupon_id)
            ok, msg = validate_coupon_for_cart(coupon_obj, user, restaurant.id, totals["subtotal"])
            if not ok:
                return None, msg

        order = Order(
            order_number=generate_order_number(),
            customer_id=user.id,
            restaurant_id=restaurant.id,
            coupon_id=coupon_obj.id if coupon_obj else None,
            status="Pending",
            payment_method=payment_method,
            payment_status="pending",
            subtotal=totals["subtotal"],
            discount_amount=totals["discount_amount"],
            delivery_fee=totals["delivery_fee"],
            tax_amount=totals["tax_amount"],
            platform_fee=totals["platform_fee"],
            total_amount=totals["total_amount"],
            delivery_partner_earning=partner_earning,
            coupon_code_snapshot=coupon_obj.code if coupon_obj else None,
            delivery_recipient_name=recipient_name.strip(),
            delivery_phone=phone.strip(),
            delivery_address_snapshot=address_snapshot.strip(),
            delivery_city=city.strip(),
            delivery_postal_code=postal_code.strip(),
            delivery_instructions=(delivery_instructions or cart.special_instructions or "").strip() or None,
            estimated_delivery_at=eta,
        )
        db.session.add(order)
        db.session.flush()

        for ci in valid_items:
            mi = ci.menu_item
            unit_price = ci.line_unit_price()
            oi = OrderItem(
                order_id=order.id,
                menu_item_id=mi.id,
                item_name_snapshot=mi.name,
                unit_price_snapshot=unit_price,
                quantity=ci.quantity,
                total_price=(unit_price * Decimal(ci.quantity)).quantize(Decimal("0.01")),
                selected_customization=ci.selected_customization,
                special_instructions=ci.special_instructions,
                is_veg_snapshot=mi.is_veg,
            )
            db.session.add(oi)
            db.session.flush()

            for ca in ci.addons:
                if ca.addon and ca.addon.is_available:
                    db.session.add(
                        OrderItemAddon(
                            order_item_id=oi.id,
                            addon_id=ca.addon.id,
                            addon_name_snapshot=ca.addon.name,
                            addon_price_snapshot=ca.addon.price,
                        )
                    )

            mi.order_count = (mi.order_count or 0) + ci.quantity

        db.session.add(
            OrderStatusHistory(
                order_id=order.id,
                old_status=None,
                new_status="Pending",
                changed_by_id=user.id,
                notes="Order placed by customer.",
            )
        )

        payment = Payment(
            order_id=order.id,
            user_id=user.id,
            payment_method=payment_method,
            amount=order.total_amount,
            currency="INR",
            status="cod_pending" if payment_method == "cod" else "created",
        )
        db.session.add(payment)

        if coupon_obj:
            coupon_obj.used_count = (coupon_obj.used_count or 0) + 1
            db.session.add(
                CouponUsage(
                    coupon_id=coupon_obj.id,
                    user_id=user.id,
                    order_id=order.id,
                    discount_applied=totals["discount_amount"],
                )
            )

        # Clear cart on COD immediately; for Razorpay keep or clear once order is created
        CartItem.query.filter_by(cart_id=cart.id).delete()
        cart.restaurant_id = None
        cart.coupon_id = None
        cart.special_instructions = None

        create_notification(
            user_id=restaurant.owner_id,
            title=f"New Order {order.order_number}",
            message=f"You received a new order worth ₹{order.total_amount:.2f} for {restaurant.name}.",
            notification_type="order",
            link_url="/restaurant/orders",
        )
        create_notification(
            user_id=user.id,
            title=f"Order {order.order_number} Placed",
            message=f"Your order from {restaurant.name} has been placed.",
            notification_type="order",
            link_url=f"/orders/{order.id}/track",
        )

        db.session.commit()
        emit_order_update(order)
        return order, "Order placed successfully."
    except Exception as exc:
        db.session.rollback()
        current_app.logger.exception("Failed placing order: %s", exc)
        return None, "Could not place order due to a server error."


def transition_order_status(
    order: Order,
    new_status: str,
    actor,
    notes: str | None = None,
    cancellation_reason: str | None = None,
) -> tuple[bool, str]:
    """Validate and apply an order status transition."""
    old_status = order.status
    allowed = VALID_STATUS_TRANSITIONS.get(old_status, set())
    if new_status not in allowed:
        return False, f"Cannot transition order from '{old_status}' to '{new_status}'."

    now = utc_now_naive()
    order.status = new_status

    if new_status == "Confirmed":
        order.accepted_at = now
    elif new_status == "Out for Delivery":
        order.picked_up_at = now
    elif new_status == "Delivered":
        order.delivered_at = now
        if order.payment_method == "cod":
            order.payment_status = "paid"
            if order.payment:
                order.payment.status = "cod_collected"
                order.payment.paid_at = now
        if order.delivery_partner and order.delivery_partner.delivery_profile:
            dp = order.delivery_partner.delivery_profile
            dp.total_deliveries = (dp.total_deliveries or 0) + 1
            dp.total_earnings = (dp.total_earnings or Decimal("0.00")) + (
                order.delivery_partner_earning or Decimal("0.00")
            )
            dp.is_available = True
    elif new_status in ("Cancelled", "Rejected"):
        order.cancelled_at = now
        if cancellation_reason:
            order.cancellation_reason = cancellation_reason.strip()
        if order.payment_status == "paid" and order.payment:
            order.payment_status = "refunded"
            order.payment.status = "refunded"

    db.session.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=old_status,
            new_status=new_status,
            changed_by_id=actor.id if actor else None,
            notes=notes or f"Status updated from {old_status} to {new_status}.",
        )
    )

    create_notification(
        user_id=order.customer_id,
        title=f"Order {order.order_number}: {new_status}",
        message=notes or f"Your order from {order.restaurant.name} is now {new_status}.",
        notification_type="order",
        link_url=f"/orders/{order.id}/track",
    )

    db.session.commit()
    emit_order_update(order)
    return True, f"Order status updated to {new_status}."


def accept_delivery_atomically(order_id: int, partner_user) -> tuple[bool, str]:
    """Atomically claim a 'Ready for Pickup' order to prevent race conditions."""
    stmt = (
        update(Order)
        .where(
            Order.id == order_id,
            Order.status == "Ready for Pickup",
            Order.delivery_partner_id.is_(None),
        )
        .values(delivery_partner_id=partner_user.id, updated_at=utc_now_naive())
    )
    result = db.session.execute(stmt)
    if result.rowcount != 1:
        db.session.rollback()
        return False, "This delivery has already been claimed or is no longer available."

    order = db.session.get(Order, order_id)
    if partner_user.delivery_profile:
        partner_user.delivery_profile.is_available = False

    db.session.add(
        OrderStatusHistory(
            order_id=order_id,
            old_status="Ready for Pickup",
            new_status="Ready for Pickup",
            changed_by_id=partner_user.id,
            notes=f"Delivery partner {partner_user.full_name} accepted the delivery.",
        )
    )
    create_notification(
        user_id=order.customer_id,
        title=f"Partner Assigned for {order.order_number}",
        message=f"{partner_user.full_name} will pick up and deliver your order.",
        notification_type="delivery",
        link_url=f"/orders/{order.id}/track",
    )
    db.session.commit()
    emit_order_update(order)
    return True, "Delivery assigned to you."
