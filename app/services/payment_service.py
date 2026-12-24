import hashlib
import hmac
from decimal import Decimal
import razorpay
from flask import current_app

from app.extensions import db
from app.models import Order, Payment
from app.utils.timezone import utc_now_naive


def is_razorpay_configured() -> bool:
    key_id = current_app.config.get("RAZORPAY_KEY_ID", "")
    key_secret = current_app.config.get("RAZORPAY_KEY_SECRET", "")
    return bool(key_id and key_secret)


def get_razorpay_client() -> razorpay.Client:
    if not is_razorpay_configured():
        raise RuntimeError("Razorpay credentials are not configured.")
    return razorpay.Client(
        auth=(
            current_app.config["RAZORPAY_KEY_ID"],
            current_app.config["RAZORPAY_KEY_SECRET"],
        )
    )


def create_razorpay_order_for_payment(order: Order) -> dict:
    """Create a Razorpay order on the backend using authoritative order.total_amount."""
    client = get_razorpay_client()
    amount_paise = int((order.total_amount * Decimal("100")).quantize(Decimal("1")))
    payload = {
        "amount": amount_paise,
        "currency": "INR",
        "receipt": order.order_number,
        "notes": {
            "order_id": str(order.id),
            "order_number": order.order_number,
            "customer_id": str(order.customer_id),
        },
    }
    rzp_order = client.order.create(data=payload)
    payment = order.payment
    if not payment:
        payment = Payment(
            order_id=order.id,
            user_id=order.customer_id,
            payment_method="razorpay",
            amount=order.total_amount,
            currency="INR",
            status="created",
        )
        db.session.add(payment)
    payment.razorpay_order_id = rzp_order["id"]
    payment.status = "pending"
    payment.raw_response = rzp_order
    db.session.commit()
    return rzp_order


def verify_and_capture_razorpay_payment(
    order: Order,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
) -> tuple[bool, str]:
    """Verify Razorpay payment signature, amount, currency, and idempotency on backend."""
    if not is_razorpay_configured():
        return False, "Razorpay is not configured."

    payment = order.payment
    if not payment or payment.razorpay_order_id != razorpay_order_id:
        return False, "Payment order mismatch."

    # Idempotency guard against duplicate verification calls
    if payment.status == "captured" and payment.razorpay_payment_id == razorpay_payment_id:
        return True, "Payment already verified."
    if order.payment_status == "paid":
        return False, "Order is already marked as paid."

    existing_pid = Payment.query.filter_by(razorpay_payment_id=razorpay_payment_id).first()
    if existing_pid and existing_pid.id != payment.id:
        return False, "Duplicate payment transaction detected."

    secret = current_app.config["RAZORPAY_KEY_SECRET"].encode("utf-8")
    message = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    expected_sig = hmac.new(secret, message, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(expected_sig, razorpay_signature or ""):
        payment.status = "failed"
        payment.failure_reason = "Invalid Razorpay signature."
        order.payment_status = "failed"
        db.session.commit()
        return False, "Payment signature verification failed."

    # Verify payment amount and currency from Razorpay API when possible
    try:
        client = get_razorpay_client()
        rzp_payment = client.payment.fetch(razorpay_payment_id)
        expected_paise = int((order.total_amount * Decimal("100")).quantize(Decimal("1")))
        if int(rzp_payment.get("amount", 0)) != expected_paise or rzp_payment.get("currency") != "INR":
            payment.status = "failed"
            payment.failure_reason = "Payment amount or currency mismatch."
            order.payment_status = "failed"
            db.session.commit()
            return False, "Payment amount or currency mismatch."
        payment.raw_response = rzp_payment
    except Exception as exc:
        current_app.logger.warning("Razorpay fetch check skipped/failed: %s", exc)

    payment.razorpay_payment_id = razorpay_payment_id
    payment.razorpay_signature = razorpay_signature
    payment.status = "captured"
    payment.paid_at = utc_now_naive()
    order.payment_status = "paid"
    db.session.commit()
    return True, "Payment verified successfully."


def verify_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    """Verify Razorpay webhook HMAC-SHA256 signature."""
    webhook_secret = current_app.config.get("RAZORPAY_WEBHOOK_SECRET", "")
    if not webhook_secret or not signature_header:
        return False
    expected = hmac.new(
        webhook_secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header)
