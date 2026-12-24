import json
from flask import current_app, jsonify, request
from flask_login import current_user, login_required

from app.extensions import csrf, db
from app.models import Order, Payment
from app.payments import payments_bp
from app.services.audit_service import create_notification
from app.services.order_service import emit_order_update
from app.services.payment_service import (
    create_razorpay_order_for_payment,
    is_razorpay_configured,
    verify_and_capture_razorpay_payment,
    verify_webhook_signature,
)
from app.utils.timezone import utc_now_naive


@payments_bp.route("/razorpay/create-order/<int:order_id>", methods=["POST"])
@login_required
def create_razorpay_order(order_id: int):
    order = db.session.get(Order, order_id)
    if not order or order.customer_id != current_user.id:
        return jsonify({"success": False, "error": "Order not found."}), 404
    if order.payment_method != "razorpay":
        return jsonify({"success": False, "error": "Order does not use Razorpay."}), 400
    if order.payment_status == "paid":
        return jsonify({"success": False, "error": "Order is already paid."}), 400
    if not is_razorpay_configured():
        return jsonify({"success": False, "error": "Online payment is currently unavailable."}), 503

    try:
        rzp_order = create_razorpay_order_for_payment(order)
    except Exception as exc:
        current_app.logger.exception("Razorpay order creation failed: %s", exc)
        return jsonify({"success": False, "error": "Failed to initialize payment gateway."}), 502

    return jsonify(
        {
            "success": True,
            "key_id": current_app.config["RAZORPAY_KEY_ID"],
            "razorpay_order_id": rzp_order["id"],
            "amount": rzp_order["amount"],
            "currency": rzp_order["currency"],
            "order_number": order.order_number,
            "customer_name": current_user.full_name,
            "customer_email": current_user.email,
            "customer_phone": order.delivery_phone,
        }
    )


@payments_bp.route("/razorpay/verify", methods=["POST"])
@login_required
def verify_razorpay_payment():
    data = request.get_json(silent=True) or {}
    order_id = data.get("order_id")
    rzp_order_id = data.get("razorpay_order_id")
    rzp_payment_id = data.get("razorpay_payment_id")
    rzp_signature = data.get("razorpay_signature")

    order = db.session.get(Order, order_id) if order_id else None
    if not order or order.customer_id != current_user.id:
        return jsonify({"success": False, "error": "Order not found."}), 404

    ok, msg = verify_and_capture_razorpay_payment(
        order, rzp_order_id, rzp_payment_id, rzp_signature
    )
    if not ok:
        return jsonify({"success": False, "error": msg}), 400

    create_notification(
        user_id=order.customer_id,
        title=f"Payment Confirmed for {order.order_number}",
        message=f"Online payment of ₹{order.total_amount:.2f} received.",
        notification_type="payment",
        link_url=f"/orders/{order.id}/track",
    )
    db.session.commit()
    emit_order_update(order)
    return jsonify({"success": True, "message": msg, "redirect_url": f"/orders/{order.id}/track"})


@payments_bp.route("/razorpay/failed", methods=["POST"])
@login_required
def record_payment_failure():
    data = request.get_json(silent=True) or {}
    order_id = data.get("order_id")
    reason = (data.get("reason") or "Payment cancelled or failed by user.")[:255]
    order = db.session.get(Order, order_id) if order_id else None
    if not order or order.customer_id != current_user.id:
        return jsonify({"success": False, "error": "Order not found."}), 404

    if order.payment_status != "paid":
        order.payment_status = "failed"
        if order.payment:
            order.payment.status = "failed"
            order.payment.failure_reason = reason
        db.session.commit()
    return jsonify({"success": True, "message": "Failure recorded."})


@payments_bp.route("/razorpay/webhook", methods=["POST"])
@csrf.exempt
def razorpay_webhook():
    """Verified Razorpay webhook endpoint for asynchronous payment confirmation."""
    raw_body = request.get_data()
    sig_header = request.headers.get("X-Razorpay-Signature", "")
    if not verify_webhook_signature(raw_body, sig_header):
        return jsonify({"success": False, "error": "Invalid webhook signature."}), 400

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except ValueError:
        return jsonify({"success": False, "error": "Invalid JSON payload."}), 400

    event = payload.get("event")
    entity = (payload.get("payload") or {}).get("payment", {}).get("entity", {})
    rzp_order_id = entity.get("order_id")
    rzp_payment_id = entity.get("id")

    if not rzp_order_id:
        return jsonify({"success": True, "ignored": True}), 200

    payment = Payment.query.filter_by(razorpay_order_id=rzp_order_id).first()
    if not payment:
        return jsonify({"success": True, "ignored": True}), 200

    order = payment.order
    if event == "payment.captured" and payment.status != "captured":
        payment.razorpay_payment_id = rzp_payment_id
        payment.status = "captured"
        payment.paid_at = utc_now_naive()
        payment.raw_response = entity
        order.payment_status = "paid"
        db.session.commit()
        emit_order_update(order)
    elif event == "payment.failed" and payment.status not in ("captured", "refunded"):
        payment.status = "failed"
        payment.failure_reason = entity.get("error_description") or "Webhook: payment failed"
        payment.raw_response = entity
        order.payment_status = "failed"
        db.session.commit()
        emit_order_update(order)

    return jsonify({"success": True}), 200
