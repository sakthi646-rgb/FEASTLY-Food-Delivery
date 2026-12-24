import smtplib
from email.message import EmailMessage

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.models import User


def generate_reset_token(user: User) -> str:
    """Generate a timed password reset token bound to user's current password hash prefix."""
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    payload = {"uid": user.id, "pwh": user.password_hash[:12]}
    return serializer.dumps(payload, salt="feastly-password-reset")


def verify_reset_token(token: str, max_age: int = 1800) -> User | None:
    """Verify timed password reset token and ensure password has not already changed."""
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    try:
        data = serializer.loads(token, salt="feastly-password-reset", max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None
    user = User.query.get(data.get("uid"))
    if not user or not user.is_active:
        return None
    if user.password_hash[:12] != data.get("pwh"):
        return None
    return user


def is_mail_configured() -> bool:
    cfg = current_app.config
    return bool(cfg.get("MAIL_SERVER") and cfg.get("MAIL_USERNAME") and cfg.get("MAIL_PASSWORD"))


def send_password_reset_email(user: User, reset_url: str) -> tuple[bool, str]:
    """Send password reset email via configured SMTP environment variables."""
    if not is_mail_configured():
        current_app.logger.info(
            "SMTP not configured. Password reset link generated for user=%s: %s",
            user.email,
            reset_url,
        )
        return False, "SMTP email service is not configured in environment variables."

    cfg = current_app.config
    msg = EmailMessage()
    msg["Subject"] = "FEASTLY - Reset Your Password"
    msg["From"] = cfg["MAIL_DEFAULT_SENDER"]
    msg["To"] = user.email
    msg.set_content(
        f"Hello {user.full_name},\n\n"
        f"We received a request to reset your FEASTLY account password.\n"
        f"Click the link below to set a new password (valid for 30 minutes):\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this change, you can safely ignore this email.\n\n"
        f"— FEASTLY Team | Cravings Delivered."
    )

    try:
        with smtplib.SMTP(cfg["MAIL_SERVER"], cfg["MAIL_PORT"], timeout=15) as server:
            if cfg.get("MAIL_USE_TLS", True):
                server.starttls()
            server.login(cfg["MAIL_USERNAME"], cfg["MAIL_PASSWORD"])
            server.send_message(msg)
        return True, "Password reset instructions have been sent to your email."
    except Exception as exc:
        current_app.logger.exception("Failed to send password reset email: %s", exc)
        return False, "Unable to send email right now. Please try again later."
