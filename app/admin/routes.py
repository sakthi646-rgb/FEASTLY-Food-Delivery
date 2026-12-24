import csv
import io
import re
from datetime import time, timedelta
from decimal import Decimal

from flask import Response, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.admin import admin_bp
from app.extensions import db
from app.forms import CouponForm, RestaurantProfileForm
from app.models import (
    AuditLog,
    Coupon,
    DeliveryPartner,
    MenuItem,
    Order,
    ORDER_STATUSES,
    Payment,
    Restaurant,
    Review,
    User,
)
from app.services.audit_service import create_notification, log_audit
from app.services.order_service import transition_order_status
from app.utils.decorators import role_required
from app.utils.timezone import now_ist, utc_now_naive
from app.utils.uploads import save_uploaded_image


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "restaurant"


@admin_bp.route("/dashboard")
@role_required("admin")
def dashboard():
    orders = Order.query.all()
    total_revenue = sum(
        (o.total_amount for o in orders if o.status not in ("Cancelled", "Rejected")),
        Decimal("0.00"),
    )
    total_customers = User.query.filter_by(role="customer").count()
    active_restaurants = Restaurant.query.filter_by(is_active=True).count()
    active_delivery_partners = (
        User.query.filter_by(role="delivery_partner", is_active=True, is_approved=True).count()
    )
    pending_approvals = User.query.filter(
        User.role.in_(["restaurant_owner", "delivery_partner"]),
        User.is_approved.is_(False),
    ).count()

    # Daily orders (last 7 days)
    daily_labels = []
    daily_counts = []
    for d in range(6, -1, -1):
        day = now_ist().date() - timedelta(days=d)
        daily_labels.append(day.strftime("%d %b"))
        daily_counts.append(sum(1 for o in orders if o.created_at.date() == day))

    # Monthly revenue (last 6 months)
    monthly_labels = []
    monthly_revenue = []
    today_date = now_ist().date()
    for m_offset in range(5, -1, -1):
        year = today_date.year
        month = today_date.month - m_offset
        while month <= 0:
            month += 12
            year -= 1
        label = f"{year}-{month:02d}"
        monthly_labels.append(label)
        rev = sum(
            (
                o.total_amount
                for o in orders
                if o.created_at.year == year
                and o.created_at.month == month
                and o.status not in ("Cancelled", "Rejected")
            ),
            Decimal("0.00"),
        )
        monthly_revenue.append(float(rev))

    # Order status distribution
    status_counts = {s: 0 for s in ORDER_STATUSES}
    for o in orders:
        status_counts[o.status] = status_counts.get(o.status, 0) + 1

    most_ordered_foods = MenuItem.query.order_by(MenuItem.order_count.desc()).limit(6).all()
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(8).all()

    return render_template(
        "admin/dashboard.html",
        total_revenue=total_revenue,
        total_customers=total_customers,
        active_restaurants=active_restaurants,
        active_delivery_partners=active_delivery_partners,
        pending_approvals=pending_approvals,
        daily_labels=daily_labels,
        daily_counts=daily_counts,
        monthly_labels=monthly_labels,
        monthly_revenue=monthly_revenue,
        status_labels=list(status_counts.keys()),
        status_values=list(status_counts.values()),
        most_ordered_foods=most_ordered_foods,
        recent_orders=recent_orders,
    )


@admin_bp.route("/customers")
@role_required("admin")
def customers():
    users = User.query.filter_by(role="customer").order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=users, page_title="Customers", role_filter="customer")


@admin_bp.route("/owners")
@role_required("admin")
def owners():
    users = User.query.filter_by(role="restaurant_owner").order_by(User.is_approved.asc(), User.created_at.desc()).all()
    return render_template("admin/users.html", users=users, page_title="Restaurant Owners", role_filter="restaurant_owner")


@admin_bp.route("/delivery-partners")
@role_required("admin")
def delivery_partners():
    users = User.query.filter_by(role="delivery_partner").order_by(User.is_approved.asc(), User.created_at.desc()).all()
    return render_template("admin/users.html", users=users, page_title="Delivery Partners", role_filter="delivery_partner")


@admin_bp.route("/users/<int:user_id>/approve", methods=["POST"])
@role_required("admin")
def approve_user(user_id: int):
    user = User.query.get_or_404(user_id)
    user.is_approved = True
    user.is_active = True
    create_notification(
        user_id=user.id,
        title="Partner Account Approved",
        message="Your FEASTLY partner account has been approved by an administrator.",
        notification_type="approval",
    )
    log_audit(current_user.id, "approve_partner", "user", user.id, {"role": user.role})
    db.session.commit()
    flash(f"{user.full_name} has been approved.", "success")
    return redirect(request.referrer or url_for("admin.dashboard"))


@admin_bp.route("/users/<int:user_id>/toggle-active", methods=["POST"])
@role_required("admin")
def toggle_user_active(user_id: int):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot deactivate your own admin account.", "warning")
        return redirect(request.referrer or url_for("admin.dashboard"))
    user.is_active = not user.is_active
    log_audit(
        current_user.id,
        "toggle_user_active",
        "user",
        user.id,
        {"is_active": user.is_active},
    )
    db.session.commit()
    flash(f"User {user.username} is now {'active' if user.is_active else 'inactive'}.", "info")
    return redirect(request.referrer or url_for("admin.dashboard"))


@admin_bp.route("/restaurants", methods=["GET", "POST"])
@role_required("admin")
def restaurants():
    form = RestaurantProfileForm()
    owners_list = User.query.filter_by(role="restaurant_owner", is_active=True).all()
    if request.method == "GET":
        form.opening_time.data = time(10, 0)
        form.closing_time.data = time(23, 0)
        form.delivery_fee.data = Decimal("30.00")
        form.estimated_delivery_mins.data = 30
        form.minimum_order_amount.data = Decimal("99.00")
        form.average_cost_for_two.data = Decimal("450.00")

    if form.validate_on_submit():
        owner_id = request.form.get("owner_id", type=int) or current_user.id
        base_slug = _slugify(form.name.data)
        slug = base_slug
        idx = 1
        while Restaurant.query.filter_by(slug=slug).first():
            slug = f"{base_slug}-{idx}"
            idx += 1

        rest = Restaurant(
            owner_id=owner_id,
            name=form.name.data.strip(),
            slug=slug,
            description=(form.description.data or "").strip(),
            cuisine_type=form.cuisine_type.data.strip(),
            address=form.address.data.strip(),
            city=form.city.data.strip(),
            state=form.state.data.strip(),
            postal_code=form.postal_code.data.strip(),
            phone=form.phone.data.strip(),
            email=form.email.data.strip(),
            opening_time=form.opening_time.data,
            closing_time=form.closing_time.data,
            delivery_fee=form.delivery_fee.data,
            estimated_delivery_mins=form.estimated_delivery_mins.data,
            minimum_order_amount=form.minimum_order_amount.data,
            average_cost_for_two=form.average_cost_for_two.data,
            veg_classification=form.veg_classification.data,
            is_accepting_orders=form.is_accepting_orders.data,
            is_active=True,
        )
        try:
            if form.cover_image.data and form.cover_image.data.filename:
                rest.cover_image_url = save_uploaded_image(
                    form.cover_image.data, subfolder="restaurants", max_size=(1400, 900)
                )
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("admin.restaurants"))

        db.session.add(rest)
        db.session.flush()
        log_audit(current_user.id, "admin_create_restaurant", "restaurant", rest.id, {"name": rest.name})
        db.session.commit()
        flash(f"Restaurant '{rest.name}' added.", "success")
        return redirect(url_for("admin.restaurants"))

    all_rests = Restaurant.query.order_by(Restaurant.created_at.desc()).all()
    return render_template("admin/restaurants.html", restaurants=all_rests, form=form, owners=owners_list)


@admin_bp.route("/restaurants/<int:rest_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle_restaurant(rest_id: int):
    rest = Restaurant.query.get_or_404(rest_id)
    rest.is_active = not rest.is_active
    log_audit(current_user.id, "toggle_restaurant", "restaurant", rest.id, {"is_active": rest.is_active})
    db.session.commit()
    flash(f"{rest.name} is now {'active' if rest.is_active else 'inactive'}.", "info")
    return redirect(url_for("admin.restaurants"))


@admin_bp.route("/menu-items")
@role_required("admin")
def menu_items():
    items = MenuItem.query.order_by(MenuItem.order_count.desc()).limit(250).all()
    return render_template("admin/menu_items.html", items=items)


@admin_bp.route("/menu-items/<int:item_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle_menu_item(item_id: int):
    item = MenuItem.query.get_or_404(item_id)
    item.is_available = not item.is_available
    log_audit(current_user.id, "admin_toggle_menu_item", "menu_item", item.id)
    db.session.commit()
    flash(f"{item.name} availability updated.", "info")
    return redirect(url_for("admin.menu_items"))


@admin_bp.route("/orders")
@role_required("admin")
def orders():
    status_filter = request.args.get("status", "")
    query = Order.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    orders_list = query.order_by(Order.created_at.desc()).limit(150).all()
    return render_template(
        "admin/orders.html", orders=orders_list, status_filter=status_filter, statuses=ORDER_STATUSES
    )


@admin_bp.route("/orders/<int:order_id>/status", methods=["POST"])
@role_required("admin")
def admin_update_order_status(order_id: int):
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get("status", "")
    ok, msg = transition_order_status(order, new_status, current_user, notes=f"Admin override: {new_status}")
    log_audit(current_user.id, "admin_order_status", "order", order.id, {"new_status": new_status, "ok": ok})
    db.session.commit()
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("admin.orders"))


@admin_bp.route("/payments")
@role_required("admin")
def payments():
    all_payments = Payment.query.order_by(Payment.created_at.desc()).limit(150).all()
    return render_template("admin/payments.html", payments=all_payments)


@admin_bp.route("/coupons", methods=["GET", "POST"])
@role_required("admin")
def coupons():
    form = CouponForm()
    if form.validate_on_submit():
        code = form.code.data.strip().upper()
        if Coupon.query.filter_by(code=code).first():
            flash("Coupon code already exists.", "danger")
        else:
            now = utc_now_naive()
            c = Coupon(
                code=code,
                title=form.title.data.strip(),
                description=(form.description.data or "").strip() or None,
                discount_type=form.discount_type.data,
                discount_value=form.discount_value.data,
                max_discount_amount=form.max_discount_amount.data,
                min_order_amount=form.min_order_amount.data,
                usage_limit=form.usage_limit.data,
                per_user_limit=form.per_user_limit.data,
                valid_from=now,
                valid_until=now + timedelta(days=form.valid_days.data),
                is_active=form.is_active.data,
            )
            db.session.add(c)
            db.session.flush()
            log_audit(current_user.id, "create_coupon", "coupon", c.id, {"code": code})
            db.session.commit()
            flash(f"Coupon {code} created.", "success")
            return redirect(url_for("admin.coupons"))

    all_coupons = Coupon.query.order_by(Coupon.created_at.desc()).all()
    return render_template("admin/coupons.html", coupons=all_coupons, form=form)


@admin_bp.route("/coupons/<int:coupon_id>/toggle", methods=["POST"])
@role_required("admin")
def toggle_coupon(coupon_id: int):
    coupon = Coupon.query.get_or_404(coupon_id)
    coupon.is_active = not coupon.is_active
    log_audit(current_user.id, "toggle_coupon", "coupon", coupon.id, {"is_active": coupon.is_active})
    db.session.commit()
    flash(f"Coupon {coupon.code} updated.", "info")
    return redirect(url_for("admin.coupons"))


@admin_bp.route("/reviews")
@role_required("admin")
def reviews():
    all_reviews = Review.query.order_by(Review.created_at.desc()).all()
    return render_template("admin/reviews.html", reviews=all_reviews)


@admin_bp.route("/reviews/<int:review_id>/moderate", methods=["POST"])
@role_required("admin")
def moderate_review(review_id: int):
    rev = Review.query.get_or_404(review_id)
    action = request.form.get("action", "approve")
    if action == "approve":
        rev.is_approved = True
        rev.is_flagged = False
    elif action == "flag":
        rev.is_approved = False
        rev.is_flagged = True
    elif action == "delete":
        db.session.delete(rev)
    log_audit(current_user.id, f"review_{action}", "review", review_id)
    db.session.commit()
    flash("Review moderation updated.", "info")
    return redirect(url_for("admin.reviews"))


@admin_bp.route("/reports")
@role_required("admin")
def reports():
    audit_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
    orders = Order.query.all()
    total_orders = len(orders)
    delivered_count = sum(1 for o in orders if o.status == "Delivered")
    total_gmv = sum(
        (o.total_amount for o in orders if o.status not in ("Cancelled", "Rejected")),
        Decimal("0.00"),
    )
    return render_template(
        "admin/reports.html",
        audit_logs=audit_logs,
        total_orders=total_orders,
        delivered_count=delivered_count,
        total_gmv=total_gmv,
    )


@admin_bp.route("/reports/export")
@role_required("admin")
def export_orders_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Order Number",
            "Customer",
            "Restaurant",
            "Status",
            "Payment Method",
            "Payment Status",
            "Subtotal (INR)",
            "Discount (INR)",
            "Delivery Fee (INR)",
            "Tax (INR)",
            "Platform Fee (INR)",
            "Total (INR)",
            "Created At (UTC)",
        ]
    )
    for o in Order.query.order_by(Order.created_at.desc()).all():
        writer.writerow(
            [
                o.order_number,
                o.customer.full_name if o.customer else "",
                o.restaurant.name if o.restaurant else "",
                o.status,
                o.payment_method,
                o.payment_status,
                f"{o.subtotal:.2f}",
                f"{o.discount_amount:.2f}",
                f"{o.delivery_fee:.2f}",
                f"{o.tax_amount:.2f}",
                f"{o.platform_fee:.2f}",
                f"{o.total_amount:.2f}",
                o.created_at.isoformat(),
            ]
        )

    log_audit(current_user.id, "export_orders_csv", "report")
    db.session.commit()

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=feastly_orders_report.csv"},
    )


@admin_bp.route("/settings")
@role_required("admin")
def settings():
    return render_template("admin/settings.html")
