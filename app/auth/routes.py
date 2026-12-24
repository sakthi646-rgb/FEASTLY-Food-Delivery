from urllib.parse import urlparse
from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import or_

from app.auth import auth_bp
from app.extensions import db, limiter
from app.forms import ForgotPasswordForm, LoginForm, RegisterForm, ResetPasswordForm
from app.models import DeliveryPartner, User
from app.services.audit_service import log_audit
from app.services.email_service import (
    generate_reset_token,
    is_mail_configured,
    send_password_reset_email,
    verify_reset_token,
)
from app.utils.timezone import utc_now_naive


def _is_safe_redirect(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.netloc and not parsed.scheme


def _role_home_url(user: User) -> str:
    if not user.is_approved and user.role in ("restaurant_owner", "delivery_partner"):
        return url_for("auth.pending_approval")
    if user.role == "admin":
        return url_for("admin.dashboard")
    if user.role == "restaurant_owner":
        return url_for("restaurant.dashboard")
    if user.role == "delivery_partner":
        return url_for("delivery.dashboard")
    return url_for("customer.home")


@auth_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def register():
    if current_user.is_authenticated:
        return redirect(_role_home_url(current_user))

    form = RegisterForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        username = form.username.data.strip().lower()
        role = form.role.data
        if role not in ("customer", "restaurant_owner", "delivery_partner"):
            role = "customer"

        if User.query.filter_by(email=email).first():
            flash("An account with this email already exists.", "danger")
            return render_template("auth/register.html", form=form)

        if User.query.filter_by(username=username).first():
            flash("This username is already taken.", "danger")
            return render_template("auth/register.html", form=form)

        is_approved = role == "customer"
        user = User(
            full_name=form.full_name.data.strip(),
            username=username,
            email=email,
            phone=form.phone.data.strip(),
            role=role,
            is_active=True,
            is_approved=is_approved,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()

        if role == "delivery_partner":
            dp = DeliveryPartner(
                user_id=user.id,
                vehicle_type=form.vehicle_type.data or "Motorcycle",
                vehicle_number=(form.vehicle_number.data or "PENDING").strip().upper(),
                license_number=(form.license_number.data or "PENDING").strip().upper(),
            )
            db.session.add(dp)

        log_audit(user.id, "user_registered", "user", user.id, {"role": role})
        db.session.commit()

        if is_approved:
            login_user(user)
            flash("Welcome to FEASTLY! Your account has been created.", "success")
            return redirect(url_for("customer.home"))
        else:
            flash(
                "Registration received! An administrator will review and approve your partner account.",
                "info",
            )
            return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("12 per minute")
def login():
    if current_user.is_authenticated:
        return redirect(_role_home_url(current_user))

    form = LoginForm()
    if form.validate_on_submit():
        ident = form.identifier.data.strip().lower()
        user = User.query.filter(or_(User.email == ident, User.username == ident)).first()

        if not user or not user.check_password(form.password.data):
            flash("Invalid email/username or password.", "danger")
            return render_template("auth/login.html", form=form), 401

        if not user.is_active:
            flash("Your account has been deactivated. Please contact an administrator.", "danger")
            return render_template("auth/login.html", form=form), 403

        login_user(user, remember=form.remember_me.data)
        user.last_login_at = utc_now_naive()
        log_audit(user.id, "user_login", "user", user.id, {"role": user.role})
        db.session.commit()

        next_url = request.args.get("next")
        if _is_safe_redirect(next_url):
            return redirect(next_url)
        return redirect(_role_home_url(user))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST", "GET"])
@login_required
def logout():
    uid = current_user.id
    log_audit(uid, "user_logout", "user", uid)
    db.session.commit()
    logout_user()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("customer.home"))


@auth_bp.route("/pending-approval")
@login_required
def pending_approval():
    if current_user.is_approved:
        return redirect(_role_home_url(current_user))
    return render_template("auth/pending_approval.html")


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("6 per minute")
def forgot_password():
    form = ForgotPasswordForm()
    smtp_ready = is_mail_configured()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email, is_active=True).first()
        if user:
            token = generate_reset_token(user)
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            sent, info = send_password_reset_email(user, reset_url)
            if not sent:
                flash(
                    "If an account exists for that email, a password reset would be sent — note: SMTP is not currently configured in .env.",
                    "warning",
                )
                return render_template("auth/forgot_password.html", form=form, smtp_ready=smtp_ready)
        flash(
            "If an account with that email exists, password reset instructions have been sent.",
            "info",
        )
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot_password.html", form=form, smtp_ready=smtp_ready)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    user = verify_reset_token(token)
    if not user:
        flash("This password reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        log_audit(user.id, "password_reset", "user", user.id)
        db.session.commit()
        flash("Your password has been updated. Please sign in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset_password.html", form=form, token=token)
