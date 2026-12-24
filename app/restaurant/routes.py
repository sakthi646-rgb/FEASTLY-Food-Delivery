import re
from datetime import datetime, time, timedelta
from decimal import Decimal

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func

from app.extensions import db
from app.forms import CategoryForm, CouponForm, MenuItemForm, RestaurantProfileForm
from app.models import (
    Category,
    Coupon,
    MenuAddon,
    MenuItem,
    Order,
    OrderItem,
    Restaurant,
    Review,
)
from app.restaurant import restaurant_bp
from app.services.audit_service import log_audit
from app.services.order_service import transition_order_status
from app.utils.decorators import role_required
from app.utils.timezone import now_ist, utc_now_naive
from app.utils.uploads import save_uploaded_image


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "item"


def _get_owner_restaurant() -> Restaurant | None:
    return Restaurant.query.filter_by(owner_id=current_user.id).first()


@restaurant_bp.route("/dashboard")
@role_required("restaurant_owner")
def dashboard():
    restaurant = _get_owner_restaurant()
    if not restaurant:
        flash("Set up your restaurant profile to start receiving orders.", "info")
        return redirect(url_for("restaurant.restaurant_profile"))

    from datetime import timezone
    today_start_ist = now_ist().replace(hour=0, minute=0, second=0, microsecond=0)
    today_start_utc = today_start_ist.astimezone(timezone.utc).replace(tzinfo=None)

    all_orders = Order.query.filter_by(restaurant_id=restaurant.id).all()
    today_revenue = sum(
        (
            o.subtotal - o.discount_amount
            for o in all_orders
            if o.created_at >= today_start_utc and o.status not in ("Cancelled", "Rejected")
        ),
        Decimal("0.00"),
    )
    total_orders = len(all_orders)
    pending_orders = sum(1 for o in all_orders if o.status == "Pending")
    completed_orders = sum(1 for o in all_orders if o.status == "Delivered")
    cancelled_orders = sum(1 for o in all_orders if o.status in ("Cancelled", "Rejected"))

    popular_dishes = (
        MenuItem.query.filter_by(restaurant_id=restaurant.id)
        .order_by(MenuItem.order_count.desc())
        .limit(5)
        .all()
    )

    # 7-day sales chart
    chart_labels = []
    chart_values = []
    for days_ago in range(6, -1, -1):
        day_dt = now_ist().date() - timedelta(days=days_ago)
        chart_labels.append(day_dt.strftime("%d %b"))
        day_total = Decimal("0.00")
        for o in all_orders:
            if o.status not in ("Cancelled", "Rejected") and o.created_at.date() == day_dt:
                day_total += o.subtotal - o.discount_amount
        chart_values.append(float(day_total))

    recent_orders = (
        Order.query.filter_by(restaurant_id=restaurant.id)
        .order_by(Order.created_at.desc())
        .limit(8)
        .all()
    )

    return render_template(
        "restaurant/dashboard.html",
        restaurant=restaurant,
        today_revenue=today_revenue,
        total_orders=total_orders,
        pending_orders=pending_orders,
        completed_orders=completed_orders,
        cancelled_orders=cancelled_orders,
        popular_dishes=popular_dishes,
        recent_orders=recent_orders,
        chart_labels=chart_labels,
        chart_values=chart_values,
    )


@restaurant_bp.route("/profile", methods=["GET", "POST"])
@role_required("restaurant_owner")
def restaurant_profile():
    restaurant = _get_owner_restaurant()
    form = RestaurantProfileForm(obj=restaurant)
    if request.method == "GET" and not restaurant:
        form.opening_time.data = time(10, 0)
        form.closing_time.data = time(23, 0)
        form.delivery_fee.data = Decimal("30.00")
        form.estimated_delivery_mins.data = 30
        form.minimum_order_amount.data = Decimal("99.00")
        form.average_cost_for_two.data = Decimal("450.00")
        form.email.data = current_user.email
        form.phone.data = current_user.phone or ""

    if form.validate_on_submit():
        if not restaurant:
            base_slug = _slugify(form.name.data)
            slug = base_slug
            counter = 1
            while Restaurant.query.filter_by(slug=slug).first():
                slug = f"{base_slug}-{counter}"
                counter += 1
            restaurant = Restaurant(owner_id=current_user.id, slug=slug)
            db.session.add(restaurant)

        restaurant.name = form.name.data.strip()
        restaurant.description = (form.description.data or "").strip()
        restaurant.cuisine_type = form.cuisine_type.data.strip()
        restaurant.address = form.address.data.strip()
        restaurant.city = form.city.data.strip()
        restaurant.state = form.state.data.strip()
        restaurant.postal_code = form.postal_code.data.strip()
        restaurant.phone = form.phone.data.strip()
        restaurant.email = form.email.data.strip()
        restaurant.opening_time = form.opening_time.data
        restaurant.closing_time = form.closing_time.data
        restaurant.delivery_fee = form.delivery_fee.data
        restaurant.estimated_delivery_mins = form.estimated_delivery_mins.data
        restaurant.minimum_order_amount = form.minimum_order_amount.data
        restaurant.average_cost_for_two = form.average_cost_for_two.data
        restaurant.veg_classification = form.veg_classification.data
        restaurant.is_accepting_orders = form.is_accepting_orders.data

        try:
            if form.logo_image.data and form.logo_image.data.filename:
                restaurant.logo_url = save_uploaded_image(
                    form.logo_image.data, subfolder="restaurants", max_size=(512, 512)
                )
            if form.cover_image.data and form.cover_image.data.filename:
                restaurant.cover_image_url = save_uploaded_image(
                    form.cover_image.data, subfolder="restaurants", max_size=(1400, 900)
                )
        except ValueError as exc:
            flash(str(exc), "danger")
            return render_template("restaurant/profile.html", form=form, restaurant=restaurant)

        db.session.commit()
        flash("Restaurant profile saved successfully.", "success")
        return redirect(url_for("restaurant.restaurant_profile"))

    return render_template("restaurant/profile.html", form=form, restaurant=restaurant)


@restaurant_bp.route("/toggle-availability", methods=["POST"])
@role_required("restaurant_owner")
def toggle_availability():
    restaurant = _get_owner_restaurant()
    if not restaurant:
        abort(404)
    restaurant.is_accepting_orders = not restaurant.is_accepting_orders
    db.session.commit()
    state = "accepting orders" if restaurant.is_accepting_orders else "paused"
    flash(f"{restaurant.name} is now {state}.", "info")
    return redirect(request.referrer or url_for("restaurant.dashboard"))


@restaurant_bp.route("/categories", methods=["GET", "POST"])
@role_required("restaurant_owner")
def manage_categories():
    restaurant = _get_owner_restaurant()
    if not restaurant:
        return redirect(url_for("restaurant.restaurant_profile"))

    form = CategoryForm()
    if form.validate_on_submit():
        cat = Category(
            restaurant_id=restaurant.id,
            name=form.name.data.strip(),
            slug=_slugify(form.name.data),
            description=(form.description.data or "").strip() or None,
            display_order=form.display_order.data,
            is_global=False,
            is_active=True,
        )
        db.session.add(cat)
        db.session.commit()
        flash("Menu category created.", "success")
        return redirect(url_for("restaurant.manage_categories"))

    categories = (
        Category.query.filter_by(restaurant_id=restaurant.id)
        .order_by(Category.display_order.asc())
        .all()
    )
    return render_template(
        "restaurant/categories.html", restaurant=restaurant, categories=categories, form=form
    )


@restaurant_bp.route("/categories/<int:cat_id>/delete", methods=["POST"])
@role_required("restaurant_owner")
def delete_category(cat_id: int):
    restaurant = _get_owner_restaurant()
    cat = Category.query.filter_by(id=cat_id, restaurant_id=restaurant.id).first_or_404()
    db.session.delete(cat)
    db.session.commit()
    flash("Category deleted.", "info")
    return redirect(url_for("restaurant.manage_categories"))


@restaurant_bp.route("/menu", methods=["GET", "POST"])
@role_required("restaurant_owner")
def manage_menu():
    restaurant = _get_owner_restaurant()
    if not restaurant:
        return redirect(url_for("restaurant.restaurant_profile"))

    form = MenuItemForm()
    rest_cats = Category.query.filter_by(restaurant_id=restaurant.id).order_by(Category.display_order.asc()).all()
    global_cats = Category.query.filter_by(is_global=True).order_by(Category.display_order.asc()).all()

    form.category_id.choices = [(0, "General")] + [(c.id, c.name) for c in rest_cats]
    form.global_category_id.choices = [(0, "None")] + [(c.id, c.name) for c in global_cats]

    if form.validate_on_submit():
        options = [o.strip() for o in (form.customization_text.data or "").split(",") if o.strip()]
        item = MenuItem(
            restaurant_id=restaurant.id,
            category_id=form.category_id.data if form.category_id.data else None,
            global_category_id=form.global_category_id.data if form.global_category_id.data else None,
            name=form.name.data.strip(),
            slug=f"{_slugify(form.name.data)}-{restaurant.id}",
            description=(form.description.data or "").strip(),
            price=form.price.data,
            discount_price=form.discount_price.data,
            preparation_time_mins=form.preparation_time_mins.data,
            is_veg=form.is_veg.data,
            is_available=form.is_available.data,
            is_bestseller=form.is_bestseller.data,
            customization_options={"Options": options} if options else None,
        )
        if form.food_image.data and form.food_image.data.filename:
            try:
                item.image_url = save_uploaded_image(form.food_image.data, subfolder="foods", max_size=(1000, 800))
            except ValueError as exc:
                flash(str(exc), "danger")
                return redirect(url_for("restaurant.manage_menu"))

        db.session.add(item)
        db.session.flush()

        # Optional inline addon
        addon_name = (request.form.get("addon_name") or "").strip()
        addon_price = request.form.get("addon_price")
        if addon_name and addon_price:
            try:
                db.session.add(
                    MenuAddon(
                        menu_item_id=item.id,
                        name=addon_name,
                        price=Decimal(addon_price),
                        is_veg=item.is_veg,
                    )
                )
            except Exception:
                pass

        db.session.commit()
        flash(f"Dish '{item.name}' added to menu.", "success")
        return redirect(url_for("restaurant.manage_menu"))

    items = (
        MenuItem.query.filter_by(restaurant_id=restaurant.id)
        .order_by(MenuItem.created_at.desc())
        .all()
    )
    return render_template("restaurant/menu.html", restaurant=restaurant, items=items, form=form)


@restaurant_bp.route("/menu/<int:item_id>/edit", methods=["GET", "POST"])
@role_required("restaurant_owner")
def edit_menu_item(item_id: int):
    restaurant = _get_owner_restaurant()
    item = MenuItem.query.filter_by(id=item_id, restaurant_id=restaurant.id).first_or_404()

    form = MenuItemForm(obj=item)
    rest_cats = Category.query.filter_by(restaurant_id=restaurant.id).order_by(Category.display_order.asc()).all()
    global_cats = Category.query.filter_by(is_global=True).order_by(Category.display_order.asc()).all()
    form.category_id.choices = [(0, "General")] + [(c.id, c.name) for c in rest_cats]
    form.global_category_id.choices = [(0, "None")] + [(c.id, c.name) for c in global_cats]

    if request.method == "GET":
        form.category_id.data = item.category_id or 0
        form.global_category_id.data = item.global_category_id or 0
        if item.customization_options and isinstance(item.customization_options, dict):
            opts = next(iter(item.customization_options.values()), [])
            form.customization_text.data = ", ".join(opts) if isinstance(opts, list) else ""

    if form.validate_on_submit():
        options = [o.strip() for o in (form.customization_text.data or "").split(",") if o.strip()]
        item.name = form.name.data.strip()
        item.description = (form.description.data or "").strip()
        item.category_id = form.category_id.data if form.category_id.data else None
        item.global_category_id = form.global_category_id.data if form.global_category_id.data else None
        item.price = form.price.data
        item.discount_price = form.discount_price.data
        item.preparation_time_mins = form.preparation_time_mins.data
        item.is_veg = form.is_veg.data
        item.is_available = form.is_available.data
        item.is_bestseller = form.is_bestseller.data
        item.customization_options = {"Options": options} if options else None

        if form.food_image.data and form.food_image.data.filename:
            try:
                item.image_url = save_uploaded_image(form.food_image.data, subfolder="foods", max_size=(1000, 800))
            except ValueError as exc:
                flash(str(exc), "danger")
                return render_template("restaurant/edit_menu_item.html", restaurant=restaurant, item=item, form=form)

        db.session.commit()
        flash("Menu item updated.", "success")
        return redirect(url_for("restaurant.manage_menu"))

    return render_template("restaurant/edit_menu_item.html", restaurant=restaurant, item=item, form=form)


@restaurant_bp.route("/menu/<int:item_id>/toggle", methods=["POST"])
@role_required("restaurant_owner")
def toggle_menu_item(item_id: int):
    restaurant = _get_owner_restaurant()
    item = MenuItem.query.filter_by(id=item_id, restaurant_id=restaurant.id).first_or_404()
    item.is_available = not item.is_available
    db.session.commit()
    flash(f"{item.name} marked as {'Available' if item.is_available else 'Unavailable'}.", "info")
    return redirect(url_for("restaurant.manage_menu"))


@restaurant_bp.route("/menu/<int:item_id>/addons", methods=["POST"])
@role_required("restaurant_owner")
def add_menu_addon(item_id: int):
    restaurant = _get_owner_restaurant()
    item = MenuItem.query.filter_by(id=item_id, restaurant_id=restaurant.id).first_or_404()
    name = (request.form.get("name") or "").strip()
    price_str = request.form.get("price", "0")
    if name:
        try:
            addon = MenuAddon(
                menu_item_id=item.id,
                name=name,
                price=Decimal(price_str),
                is_veg=bool(request.form.get("is_veg")),
            )
            db.session.add(addon)
            db.session.commit()
            flash("Add-on saved.", "success")
        except Exception:
            flash("Invalid add-on price.", "danger")
    return redirect(url_for("restaurant.edit_menu_item", item_id=item.id))


@restaurant_bp.route("/orders")
@role_required("restaurant_owner")
def orders():
    restaurant = _get_owner_restaurant()
    if not restaurant:
        return redirect(url_for("restaurant.restaurant_profile"))

    tab = request.args.get("tab", "incoming")
    query = Order.query.filter_by(restaurant_id=restaurant.id)
    if tab == "incoming":
        orders_list = query.filter(Order.status == "Pending").order_by(Order.created_at.desc()).all()
    elif tab == "active":
        orders_list = (
            query.filter(Order.status.in_(["Confirmed", "Preparing", "Ready for Pickup", "Out for Delivery"]))
            .order_by(Order.created_at.desc())
            .all()
        )
    elif tab == "completed":
        orders_list = (
            query.filter(Order.status.in_(["Delivered", "Cancelled", "Rejected"]))
            .order_by(Order.created_at.desc())
            .all()
        )
    else:
        orders_list = query.order_by(Order.created_at.desc()).all()

    return render_template("restaurant/orders.html", restaurant=restaurant, orders=orders_list, tab=tab)


@restaurant_bp.route("/orders/<int:order_id>/status", methods=["POST"])
@role_required("restaurant_owner")
def update_order_status(order_id: int):
    restaurant = _get_owner_restaurant()
    order = Order.query.filter_by(id=order_id, restaurant_id=restaurant.id).first_or_404()
    new_status = request.form.get("status", "")
    reason = request.form.get("reason", "")

    if new_status not in ("Confirmed", "Preparing", "Ready for Pickup", "Rejected"):
        flash("Invalid restaurant status transition.", "danger")
        return redirect(request.referrer or url_for("restaurant.orders"))

    ok, msg = transition_order_status(
        order,
        new_status,
        current_user,
        notes=f"Updated by {restaurant.name}: {new_status}",
        cancellation_reason=reason if new_status == "Rejected" else None,
    )
    flash(msg, "success" if ok else "danger")
    return redirect(request.referrer or url_for("restaurant.orders"))


@restaurant_bp.route("/earnings")
@role_required("restaurant_owner")
def earnings():
    restaurant = _get_owner_restaurant()
    if not restaurant:
        return redirect(url_for("restaurant.restaurant_profile"))
    delivered_orders = (
        Order.query.filter_by(restaurant_id=restaurant.id, status="Delivered")
        .order_by(Order.delivered_at.desc())
        .all()
    )
    gross_sales = sum((o.subtotal - o.discount_amount for o in delivered_orders), Decimal("0.00"))
    return render_template(
        "restaurant/earnings.html",
        restaurant=restaurant,
        delivered_orders=delivered_orders,
        gross_sales=gross_sales,
    )


@restaurant_bp.route("/offers", methods=["GET", "POST"])
@role_required("restaurant_owner")
def offers():
    restaurant = _get_owner_restaurant()
    if not restaurant:
        return redirect(url_for("restaurant.restaurant_profile"))

    form = CouponForm()
    if form.validate_on_submit():
        code = form.code.data.strip().upper()
        if Coupon.query.filter_by(code=code).first():
            flash("A coupon with this code already exists.", "danger")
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
                restaurant_id=restaurant.id,
                usage_limit=form.usage_limit.data,
                per_user_limit=form.per_user_limit.data,
                valid_from=now,
                valid_until=now + timedelta(days=form.valid_days.data),
                is_active=form.is_active.data,
            )
            db.session.add(c)
            db.session.commit()
            flash(f"Offer {code} created!", "success")
            return redirect(url_for("restaurant.offers"))

    coupons = Coupon.query.filter_by(restaurant_id=restaurant.id).order_by(Coupon.created_at.desc()).all()
    return render_template("restaurant/offers.html", restaurant=restaurant, coupons=coupons, form=form)


@restaurant_bp.route("/reviews")
@role_required("restaurant_owner")
def reviews():
    restaurant = _get_owner_restaurant()
    if not restaurant:
        return redirect(url_for("restaurant.restaurant_profile"))
    reviews_list = (
        Review.query.filter_by(restaurant_id=restaurant.id)
        .order_by(Review.created_at.desc())
        .all()
    )
    return render_template("restaurant/reviews.html", restaurant=restaurant, reviews=reviews_list)


@restaurant_bp.route("/settings")
@role_required("restaurant_owner")
def settings():
    restaurant = _get_owner_restaurant()
    return render_template("restaurant/settings.html", restaurant=restaurant)
