from decimal import Decimal
from flask import (
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, logout_user
from sqlalchemy import desc, or_

from app.customer import customer_bp
from app.extensions import db
from app.forms import AddressForm, ChangePasswordForm, ProfileForm, ReviewForm
from app.models import (
    Address,
    Cart,
    Category,
    Coupon,
    DeliveryPartner,
    Favorite,
    MenuItem,
    Notification,
    Order,
    ORDER_PROGRESS_SEQUENCE,
    Restaurant,
    Review,
)
from app.services.audit_service import log_audit
from app.services.cart_service import (
    add_item_to_cart,
    calculate_cart_totals,
    clear_user_cart,
    get_or_create_cart,
    serialize_cart,
    update_cart_item_quantity,
    validate_coupon_for_cart,
)
from app.services.order_service import place_order_from_cart, transition_order_status
from app.services.payment_service import is_razorpay_configured
from app.utils.decorators import role_required
from app.utils.timezone import utc_now_naive
from app.utils.uploads import save_uploaded_image


def _recalculate_restaurant_rating(restaurant_id: int) -> None:
    reviews = Review.query.filter_by(restaurant_id=restaurant_id, is_approved=True).all()
    rest = db.session.get(Restaurant, restaurant_id)
    if rest:
        if reviews:
            avg = sum(r.restaurant_rating for r in reviews) / len(reviews)
            rest.average_rating = Decimal(str(round(avg, 2)))
            rest.review_count = len(reviews)
        else:
            rest.average_rating = Decimal("4.20")
            rest.review_count = 0


def _recalculate_partner_rating(partner_user_id: int | None) -> None:
    if not partner_user_id:
        return
    reviews = Review.query.filter(
        Review.delivery_partner_id == partner_user_id,
        Review.delivery_rating.isnot(None),
        Review.is_approved.is_(True),
    ).all()
    dp = DeliveryPartner.query.filter_by(user_id=partner_user_id).first()
    if dp and reviews:
        avg = sum(r.delivery_rating for r in reviews) / len(reviews)
        dp.average_rating = Decimal(str(round(avg, 2)))
        dp.rating_count = len(reviews)


@customer_bp.route("/")
def home():
    global_categories = (
        Category.query.filter_by(is_global=True, is_active=True)
        .order_by(Category.display_order.asc())
        .limit(12)
        .all()
    )

    active_restaurants = Restaurant.query.filter_by(is_active=True).all()
    popular_restaurants = sorted(
        active_restaurants,
        key=lambda r: (r.is_featured, float(r.average_rating), r.review_count),
        reverse=True,
    )[:8]

    top_rated_restaurants = sorted(
        active_restaurants,
        key=lambda r: (float(r.average_rating), r.review_count),
        reverse=True,
    )[:8]

    fast_delivery_restaurants = sorted(
        active_restaurants,
        key=lambda r: (r.estimated_delivery_mins, -float(r.average_rating)),
    )[:8]

    trending_dishes = (
        MenuItem.query.join(Restaurant)
        .filter(MenuItem.is_available.is_(True), Restaurant.is_active.is_(True))
        .order_by(desc(MenuItem.is_bestseller), desc(MenuItem.order_count))
        .limit(8)
        .all()
    )

    recommended_dishes = (
        MenuItem.query.join(Restaurant)
        .filter(MenuItem.is_available.is_(True), Restaurant.is_active.is_(True))
        .order_by(desc(Restaurant.average_rating), desc(MenuItem.discount_price.isnot(None)))
        .limit(8)
        .all()
    )

    now = utc_now_naive()
    exclusive_offers = (
        Coupon.query.filter(
            Coupon.is_active.is_(True),
            Coupon.valid_from <= now,
            Coupon.valid_until >= now,
        )
        .order_by(Coupon.discount_value.desc())
        .limit(6)
        .all()
    )

    recent_ids = session.get("recently_viewed", [])
    recently_viewed = []
    if recent_ids:
        found = {
            r.id: r
            for r in Restaurant.query.filter(
                Restaurant.id.in_(recent_ids), Restaurant.is_active.is_(True)
            ).all()
        }
        recently_viewed = [found[rid] for rid in recent_ids if rid in found][:4]

    customer_reviews = (
        Review.query.filter_by(is_approved=True)
        .order_by(Review.restaurant_rating.desc(), Review.created_at.desc())
        .limit(6)
        .all()
    )

    return render_template(
        "index.html",
        categories=global_categories,
        popular_restaurants=popular_restaurants,
        trending_dishes=trending_dishes,
        recommended_dishes=recommended_dishes,
        top_rated_restaurants=top_rated_restaurants,
        exclusive_offers=exclusive_offers,
        recently_viewed=recently_viewed,
        fast_delivery_restaurants=fast_delivery_restaurants,
        customer_reviews=customer_reviews,
    )


@customer_bp.route("/restaurants")
def restaurants_list():
    q = (request.args.get("q") or "").strip()
    food_q = (request.args.get("food") or "").strip()
    cuisine = (request.args.get("cuisine") or "").strip()
    category_slug = (request.args.get("category") or "").strip()
    price_range = (request.args.get("price_range") or "").strip()
    min_rating = request.args.get("min_rating", type=float)
    veg_only = request.args.get("veg_only") == "1"
    open_now = request.args.get("open_now") == "1"
    fast_delivery = request.args.get("fast_delivery") == "1"
    free_delivery = request.args.get("free_delivery") == "1"
    has_offers = request.args.get("offers") == "1"
    sort_by = request.args.get("sort", "popular")

    query = Restaurant.query.filter(Restaurant.is_active.is_(True))

    if q:
        like_q = f"%{q}%"
        matching_rest_ids = [
            row[0]
            for row in db.session.query(MenuItem.restaurant_id)
            .filter(MenuItem.name.ilike(like_q), MenuItem.is_available.is_(True))
            .distinct()
            .all()
        ]
        query = query.filter(
            or_(
                Restaurant.name.ilike(like_q),
                Restaurant.cuisine_type.ilike(like_q),
                Restaurant.description.ilike(like_q),
                Restaurant.id.in_(matching_rest_ids) if matching_rest_ids else False,
            )
        )

    if food_q:
        like_f = f"%{food_q}%"
        food_rest_ids = [
            row[0]
            for row in db.session.query(MenuItem.restaurant_id)
            .filter(MenuItem.name.ilike(like_f), MenuItem.is_available.is_(True))
            .distinct()
            .all()
        ]
        query = query.filter(Restaurant.id.in_(food_rest_ids) if food_rest_ids else False)

    if category_slug:
        cat = Category.query.filter_by(slug=category_slug, is_global=True).first()
        if cat:
            cat_rest_ids = [
                row[0]
                for row in db.session.query(MenuItem.restaurant_id)
                .filter(MenuItem.global_category_id == cat.id, MenuItem.is_available.is_(True))
                .distinct()
                .all()
            ]
            query = query.filter(
                or_(
                    Restaurant.id.in_(cat_rest_ids) if cat_rest_ids else False,
                    Restaurant.cuisine_type.ilike(f"%{cat.name}%"),
                )
            )

    if cuisine:
        query = query.filter(Restaurant.cuisine_type.ilike(f"%{cuisine}%"))

    if price_range == "budget":
        query = query.filter(Restaurant.average_cost_for_two <= Decimal("350.00"))
    elif price_range == "mid":
        query = query.filter(
            Restaurant.average_cost_for_two > Decimal("350.00"),
            Restaurant.average_cost_for_two <= Decimal("700.00"),
        )
    elif price_range == "premium":
        query = query.filter(Restaurant.average_cost_for_two > Decimal("700.00"))

    if min_rating:
        query = query.filter(Restaurant.average_rating >= Decimal(str(min_rating)))

    if veg_only:
        query = query.filter(Restaurant.veg_classification == "veg")

    if fast_delivery:
        query = query.filter(Restaurant.estimated_delivery_mins <= 30)

    if free_delivery:
        query = query.filter(Restaurant.delivery_fee == Decimal("0.00"))

    if has_offers:
        now = utc_now_naive()
        offer_rest_ids = [
            row[0]
            for row in db.session.query(Coupon.restaurant_id)
            .filter(
                Coupon.is_active.is_(True),
                Coupon.restaurant_id.isnot(None),
                Coupon.valid_until >= now,
            )
            .all()
        ]
        discounted_rest_ids = [
            row[0]
            for row in db.session.query(MenuItem.restaurant_id)
            .filter(MenuItem.discount_price.isnot(None))
            .distinct()
            .all()
        ]
        combined = set(offer_rest_ids) | set(discounted_rest_ids)
        if combined:
            query = query.filter(Restaurant.id.in_(combined))
        else:
            query = query.filter(False)

    restaurants = query.all()
    if open_now:
        restaurants = [r for r in restaurants if r.is_open_now]

    if sort_by == "rating":
        restaurants.sort(key=lambda r: (float(r.average_rating), r.review_count), reverse=True)
    elif sort_by == "delivery_time":
        restaurants.sort(key=lambda r: r.estimated_delivery_mins)
    elif sort_by == "price_asc":
        restaurants.sort(key=lambda r: float(r.average_cost_for_two))
    elif sort_by == "price_desc":
        restaurants.sort(key=lambda r: float(r.average_cost_for_two), reverse=True)
    else:
        restaurants.sort(
            key=lambda r: (r.is_featured, r.review_count, float(r.average_rating)), reverse=True
        )

    global_categories = Category.query.filter_by(is_global=True, is_active=True).order_by(
        Category.display_order.asc()
    ).all()
    all_cuisines = sorted(
        {
            c.strip()
            for r in Restaurant.query.filter_by(is_active=True).all()
            for c in r.cuisine_type.split(",")
            if c.strip()
        }
    )

    fav_rest_ids = set()
    if current_user.is_authenticated:
        fav_rest_ids = {
            f.restaurant_id
            for f in Favorite.query.filter_by(user_id=current_user.id)
            .filter(Favorite.restaurant_id.isnot(None))
            .all()
        }

    return render_template(
        "restaurants.html",
        restaurants=restaurants,
        categories=global_categories,
        cuisines=all_cuisines,
        fav_rest_ids=fav_rest_ids,
        filters={
            "q": q,
            "food": food_q,
            "cuisine": cuisine,
            "category": category_slug,
            "price_range": price_range,
            "min_rating": min_rating,
            "veg_only": veg_only,
            "open_now": open_now,
            "fast_delivery": fast_delivery,
            "free_delivery": free_delivery,
            "offers": has_offers,
            "sort": sort_by,
        },
    )


@customer_bp.route("/restaurant/<slug>")
def restaurant_menu(slug: str):
    restaurant = Restaurant.query.filter_by(slug=slug, is_active=True).first_or_404()

    # Record recently viewed in session
    recent = session.get("recently_viewed", [])
    if restaurant.id in recent:
        recent.remove(restaurant.id)
    recent.insert(0, restaurant.id)
    session["recently_viewed"] = recent[:8]

    menu_search = (request.args.get("q") or "").strip()
    veg_filter = request.args.get("veg") == "1"

    categories = (
        Category.query.filter_by(restaurant_id=restaurant.id, is_active=True)
        .order_by(Category.display_order.asc())
        .all()
    )

    items_query = MenuItem.query.filter_by(restaurant_id=restaurant.id)
    if menu_search:
        items_query = items_query.filter(
            or_(
                MenuItem.name.ilike(f"%{menu_search}%"),
                MenuItem.description.ilike(f"%{menu_search}%"),
            )
        )
    if veg_filter:
        items_query = items_query.filter(MenuItem.is_veg.is_(True))

    all_items = items_query.order_by(MenuItem.is_bestseller.desc(), MenuItem.name.asc()).all()

    items_by_category = {}
    uncategorized = []
    for item in all_items:
        if item.category_id:
            items_by_category.setdefault(item.category_id, []).append(item)
        else:
            uncategorized.append(item)

    now = utc_now_naive()
    coupons = Coupon.query.filter(
        Coupon.is_active.is_(True),
        Coupon.valid_from <= now,
        Coupon.valid_until >= now,
        or_(Coupon.restaurant_id.is_(None), Coupon.restaurant_id == restaurant.id),
    ).all()

    reviews = (
        Review.query.filter_by(restaurant_id=restaurant.id, is_approved=True)
        .order_by(Review.created_at.desc())
        .limit(12)
        .all()
    )

    is_fav_restaurant = False
    fav_item_ids = set()
    if current_user.is_authenticated:
        is_fav_restaurant = (
            Favorite.query.filter_by(user_id=current_user.id, restaurant_id=restaurant.id).first()
            is not None
        )
        fav_item_ids = {
            f.menu_item_id
            for f in Favorite.query.filter_by(user_id=current_user.id)
            .filter(Favorite.menu_item_id.isnot(None))
            .all()
        }

    return render_template(
        "menu.html",
        restaurant=restaurant,
        categories=categories,
        items_by_category=items_by_category,
        uncategorized=uncategorized,
        all_items=all_items,
        coupons=coupons,
        reviews=reviews,
        is_fav_restaurant=is_fav_restaurant,
        fav_item_ids=fav_item_ids,
        menu_search=menu_search,
        veg_filter=veg_filter,
    )


@customer_bp.route("/offers")
def offers():
    now = utc_now_naive()
    coupons = (
        Coupon.query.filter(
            Coupon.is_active.is_(True),
            Coupon.valid_from <= now,
            Coupon.valid_until >= now,
        )
        .order_by(Coupon.discount_value.desc())
        .all()
    )
    discounted_items = (
        MenuItem.query.join(Restaurant)
        .filter(
            MenuItem.is_available.is_(True),
            Restaurant.is_active.is_(True),
            MenuItem.discount_price.isnot(None),
            MenuItem.discount_price < MenuItem.price,
        )
        .order_by(MenuItem.order_count.desc())
        .limit(24)
        .all()
    )
    return render_template("customer/offers.html", coupons=coupons, discounted_items=discounted_items)


@customer_bp.route("/cart")
@login_required
def view_cart():
    cart = get_or_create_cart(current_user)
    totals = calculate_cart_totals(cart)
    db.session.commit()
    now = utc_now_naive()
    available_coupons = (
        Coupon.query.filter(
            Coupon.is_active.is_(True),
            Coupon.valid_from <= now,
            Coupon.valid_until >= now,
            or_(
                Coupon.restaurant_id.is_(None),
                Coupon.restaurant_id == cart.restaurant_id if cart.restaurant_id else False,
            ),
        )
        .limit(8)
        .all()
    )
    return render_template(
        "cart.html", cart=cart, totals=totals, available_coupons=available_coupons
    )


def _serialize_cart(cart: Cart) -> dict:
    return serialize_cart(cart)


@customer_bp.route("/api/cart/summary", methods=["GET"])
def api_cart_summary():
    if not current_user.is_authenticated:
        return jsonify({"success": True, "authenticated": False, "cart_count": 0, "item_count": 0, "items": []})
    cart = get_or_create_cart(current_user)
    payload = serialize_cart(cart)
    db.session.commit()
    payload["success"] = True
    payload["authenticated"] = True
    return jsonify(payload)


@customer_bp.route("/api/cart/add", methods=["POST"])
@login_required
def api_cart_add():
    data = request.get_json(silent=True) or request.form
    menu_item_id = data.get("menu_item_id")
    raw_qty = data.get("quantity", 1)
    customization = data.get("customization")
    addon_ids = data.get("addon_ids") or []
    special_instructions = data.get("special_instructions")
    confirm_clear = bool(data.get("confirm_clear", False))

    try:
        menu_item_id = int(menu_item_id)
        quantity = int(raw_qty)
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid dish or quantity selected."}), 400

    status, info = add_item_to_cart(
        current_user,
        menu_item_id=menu_item_id,
        quantity=quantity,
        selected_customization=customization,
        addon_ids=addon_ids,
        special_instructions=special_instructions,
        confirm_clear=confirm_clear,
    )
    if status == "conflict":
        return jsonify({"success": False, "conflict": True, **info}), 409
    if status == "error":
        return jsonify({"success": False, "error": info["message"]}), 400
    return jsonify({"success": True, "authenticated": True, **info})


@customer_bp.route("/api/cart/update", methods=["POST"])
@login_required
def api_cart_update():
    data = request.get_json(silent=True) or request.form
    try:
        cart_item_id = int(data.get("cart_item_id"))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid cart item identifier."}), 400

    quantity = None
    delta = None
    if data.get("delta") is not None:
        try:
            delta = int(data.get("delta"))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Invalid quantity delta."}), 400
    elif data.get("quantity") is not None:
        try:
            quantity = int(data.get("quantity"))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Invalid quantity value."}), 400
    else:
        return jsonify({"success": False, "error": "Quantity or delta is required."}), 400

    ok, msg, payload = update_cart_item_quantity(current_user, cart_item_id, quantity=quantity, delta=delta)
    if not ok:
        status_code = 404 if msg == "Cart item not found." else 400
        return jsonify({"success": False, "error": msg}), status_code
    return jsonify({"success": True, "authenticated": True, "message": msg, **payload})


@customer_bp.route("/api/cart/clear", methods=["POST"])
@login_required
def api_cart_clear():
    payload = clear_user_cart(current_user)
    return jsonify({"success": True, "authenticated": True, "message": "Cart cleared.", **payload})


@customer_bp.route("/api/cart/apply-coupon", methods=["POST"])
@login_required
def api_apply_coupon():
    data = request.get_json(silent=True) or request.form
    code = (data.get("code") or "").strip().upper()
    if not code:
        return jsonify({"success": False, "error": "Please enter a coupon code."}), 400

    cart = get_or_create_cart(current_user)
    if not cart.items:
        return jsonify({"success": False, "error": "Add items to your cart before applying a coupon."}), 400

    coupon = Coupon.query.filter_by(code=code).first()
    totals = calculate_cart_totals(cart)
    ok, msg = validate_coupon_for_cart(coupon, current_user, cart.restaurant_id, totals["subtotal"])
    if not ok:
        return jsonify({"success": False, "error": msg}), 400

    cart.coupon_id = coupon.id
    payload = serialize_cart(cart)
    db.session.commit()
    return jsonify({"success": True, "authenticated": True, "message": msg, **payload})


@customer_bp.route("/api/cart/remove-coupon", methods=["POST"])
@login_required
def api_remove_coupon():
    cart = get_or_create_cart(current_user)
    cart.coupon_id = None
    payload = serialize_cart(cart)
    db.session.commit()
    return jsonify({"success": True, "authenticated": True, "message": "Coupon removed.", **payload})


@customer_bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    cart = get_or_create_cart(current_user)
    if not cart.items:
        flash("Your cart is empty. Explore restaurants to order.", "info")
        return redirect(url_for("customer.restaurants_list"))

    totals = calculate_cart_totals(cart)
    addresses = Address.query.filter_by(user_id=current_user.id).order_by(
        Address.is_default.desc(), Address.created_at.desc()
    ).all()
    razorpay_enabled = is_razorpay_configured()

    if request.method == "POST":
        address_id = request.form.get("address_id")
        payment_method = request.form.get("payment_method", "cod")
        delivery_instructions = request.form.get("delivery_instructions", "")
        contact_phone = (request.form.get("contact_phone") or current_user.phone or "").strip()

        if payment_method == "razorpay" and not razorpay_enabled:
            flash("Online payment is currently unavailable. Please choose Cash on Delivery.", "warning")
            return redirect(url_for("customer.checkout"))

        if address_id and address_id != "new":
            addr = Address.query.filter_by(id=int(address_id), user_id=current_user.id).first()
            if not addr:
                flash("Selected delivery address was not found.", "danger")
                return redirect(url_for("customer.checkout"))
            recipient_name = addr.recipient_name
            phone = contact_phone or addr.phone
            address_snapshot = addr.formatted()
            city = addr.city
            postal_code = addr.postal_code
        else:
            recipient_name = (request.form.get("recipient_name") or current_user.full_name).strip()
            phone = (request.form.get("phone") or contact_phone).strip()
            line1 = (request.form.get("address_line1") or "").strip()
            line2 = (request.form.get("address_line2") or "").strip()
            landmark = (request.form.get("landmark") or "").strip()
            city = (request.form.get("city") or "").strip()
            state = (request.form.get("state") or "Tamil Nadu").strip()
            postal_code = (request.form.get("postal_code") or "").strip()

            if not line1 or not city or not postal_code or not phone:
                flash("Please fill in all required delivery address and phone fields.", "danger")
                return redirect(url_for("customer.checkout"))

            new_addr = Address(
                user_id=current_user.id,
                label=request.form.get("label") or "Home",
                recipient_name=recipient_name,
                phone=phone,
                address_line1=line1,
                address_line2=line2 or None,
                landmark=landmark or None,
                city=city,
                state=state,
                postal_code=postal_code,
                is_default=len(addresses) == 0,
            )
            db.session.add(new_addr)
            db.session.flush()
            address_snapshot = new_addr.formatted()

        order, msg = place_order_from_cart(
            user=current_user,
            recipient_name=recipient_name,
            phone=phone,
            address_snapshot=address_snapshot,
            city=city,
            postal_code=postal_code,
            payment_method=payment_method,
            delivery_instructions=delivery_instructions,
        )
        if not order:
            flash(msg, "danger")
            return redirect(url_for("customer.checkout"))

        if payment_method == "razorpay":
            return render_template(
                "customer/razorpay_checkout.html",
                order=order,
                razorpay_key_id=current_app.config["RAZORPAY_KEY_ID"],
            )

        flash("Order placed successfully! Track your delivery in real time.", "success")
        return redirect(url_for("customer.order_tracking", order_id=order.id))

    return render_template(
        "checkout.html",
        cart=cart,
        totals=totals,
        addresses=addresses,
        razorpay_enabled=razorpay_enabled,
    )


@customer_bp.route("/orders")
@login_required
def my_orders():
    orders = (
        Order.query.filter_by(customer_id=current_user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return render_template("customer/orders.html", orders=orders)


@customer_bp.route("/orders/<int:order_id>/track")
@login_required
def order_tracking(order_id: int):
    order = db.session.get(Order, order_id)
    if not order:
        abort(404)
    if current_user.role != "admin" and order.customer_id != current_user.id:
        abort(403)
    return render_template(
        "order_tracking.html",
        order=order,
        progress_steps=ORDER_PROGRESS_SEQUENCE,
    )


@customer_bp.route("/api/orders/<int:order_id>/status", methods=["GET"])
@login_required
def api_order_status(order_id: int):
    """Polling fallback endpoint for environments without WebSocket support."""
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"success": False, "error": "Order not found."}), 404
    authorized = (
        current_user.role == "admin"
        or order.customer_id == current_user.id
        or order.delivery_partner_id == current_user.id
        or (order.restaurant and order.restaurant.owner_id == current_user.id)
    )
    if not authorized:
        return jsonify({"success": False, "error": "Forbidden."}), 403

    return jsonify(
        {
            "success": True,
            "order_id": order.id,
            "order_number": order.order_number,
            "status": order.status,
            "payment_status": order.payment_status,
            "delivery_partner_name": order.delivery_partner.full_name if order.delivery_partner else None,
            "delivery_partner_phone": order.delivery_partner.phone if order.delivery_partner else None,
            "history": [
                {
                    "status": h.new_status,
                    "notes": h.notes,
                    "created_at": h.created_at.strftime("%d %b %Y, %I:%M %p"),
                }
                for h in order.status_history
            ],
        }
    )


@customer_bp.route("/orders/<int:order_id>/cancel", methods=["POST"])
@login_required
def cancel_order(order_id: int):
    order = db.session.get(Order, order_id)
    if not order:
        abort(404)
    if order.customer_id != current_user.id:
        abort(403)
    if not order.can_customer_cancel:
        flash("This order can no longer be cancelled as preparation is already underway.", "warning")
        return redirect(url_for("customer.order_tracking", order_id=order.id))

    reason = (request.form.get("reason") or "Cancelled by customer").strip()
    ok, msg = transition_order_status(
        order, "Cancelled", current_user, notes=f"Cancelled by customer: {reason}", cancellation_reason=reason
    )
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("customer.order_tracking", order_id=order.id))


@customer_bp.route("/orders/<int:order_id>/invoice")
@login_required
def download_invoice(order_id: int):
    order = db.session.get(Order, order_id)
    if not order:
        abort(404)
    if current_user.role != "admin" and order.customer_id != current_user.id and order.restaurant.owner_id != current_user.id:
        abort(403)
    return render_template("customer/invoice.html", order=order)


@customer_bp.route("/orders/<int:order_id>/reorder", methods=["POST"])
@login_required
def reorder(order_id: int):
    order = db.session.get(Order, order_id)
    if not order:
        abort(404)
    if order.customer_id != current_user.id:
        abort(403)

    clear_user_cart(current_user)
    added_any = False
    for oi in order.items:
        if oi.menu_item_id and oi.menu_item and oi.menu_item.is_available:
            addon_ids = [oa.addon_id for oa in oi.addons if oa.addon_id]
            status, _ = add_item_to_cart(
                current_user,
                menu_item_id=oi.menu_item_id,
                quantity=oi.quantity,
                selected_customization=oi.selected_customization,
                addon_ids=addon_ids,
                special_instructions=oi.special_instructions,
                confirm_clear=True,
            )
            if status == "ok":
                added_any = True

    if added_any:
        flash("Previous order items added to your cart.", "success")
        return redirect(url_for("customer.view_cart"))
    flash("Items from that order are currently unavailable.", "warning")
    return redirect(url_for("customer.restaurants_list"))


@customer_bp.route("/orders/<int:order_id>/review", methods=["GET", "POST"])
@login_required
def submit_or_edit_review(order_id: int):
    order = db.session.get(Order, order_id)
    if not order:
        abort(404)
    if order.customer_id != current_user.id:
        abort(403)
    if order.status != "Delivered":
        flash("You can review an order only after it has been delivered.", "warning")
        return redirect(url_for("customer.order_tracking", order_id=order.id))

    existing = Review.query.filter_by(order_id=order.id).first()
    form = ReviewForm(obj=existing)
    if form.validate_on_submit():
        deliv_rating = form.delivery_rating.data if form.delivery_rating.data and form.delivery_rating.data > 0 else None
        if existing:
            existing.restaurant_rating = form.restaurant_rating.data
            existing.delivery_rating = deliv_rating
            existing.comment = (form.comment.data or "").strip()
            flash("Your review has been updated.", "success")
        else:
            rev = Review(
                order_id=order.id,
                customer_id=current_user.id,
                restaurant_id=order.restaurant_id,
                delivery_partner_id=order.delivery_partner_id,
                restaurant_rating=form.restaurant_rating.data,
                delivery_rating=deliv_rating,
                comment=(form.comment.data or "").strip(),
            )
            db.session.add(rev)
            flash("Thank you for rating your order!", "success")

        db.session.flush()
        _recalculate_restaurant_rating(order.restaurant_id)
        _recalculate_partner_rating(order.delivery_partner_id)
        db.session.commit()
        return redirect(url_for("customer.order_tracking", order_id=order.id))

    return render_template("customer/review_form.html", form=form, order=order, existing=existing)


@customer_bp.route("/reviews/<int:review_id>/delete", methods=["POST"])
@login_required
def delete_review(review_id: int):
    rev = db.session.get(Review, review_id)
    if not rev:
        abort(404)
    if rev.customer_id != current_user.id and current_user.role != "admin":
        abort(403)
    rest_id = rev.restaurant_id
    partner_id = rev.delivery_partner_id
    db.session.delete(rev)
    db.session.flush()
    _recalculate_restaurant_rating(rest_id)
    _recalculate_partner_rating(partner_id)
    db.session.commit()
    flash("Review deleted.", "info")
    return redirect(request.referrer or url_for("customer.my_orders"))


@customer_bp.route("/favorites")
@login_required
def favorites():
    fav_restaurants = (
        Favorite.query.filter(Favorite.user_id == current_user.id, Favorite.restaurant_id.isnot(None))
        .order_by(Favorite.created_at.desc())
        .all()
    )
    fav_items = (
        Favorite.query.filter(Favorite.user_id == current_user.id, Favorite.menu_item_id.isnot(None))
        .order_by(Favorite.created_at.desc())
        .all()
    )
    return render_template(
        "customer/favorites.html",
        fav_restaurants=[f.restaurant for f in fav_restaurants if f.restaurant],
        fav_items=[f.menu_item for f in fav_items if f.menu_item],
    )


@customer_bp.route("/api/favorites/toggle", methods=["POST"])
@login_required
def api_toggle_favorite():
    data = request.get_json(silent=True) or {}
    restaurant_id = data.get("restaurant_id")
    menu_item_id = data.get("menu_item_id")

    if restaurant_id:
        fav = Favorite.query.filter_by(user_id=current_user.id, restaurant_id=int(restaurant_id)).first()
        if fav:
            db.session.delete(fav)
            db.session.commit()
            return jsonify({"success": True, "favorited": False})
        db.session.add(Favorite(user_id=current_user.id, restaurant_id=int(restaurant_id)))
        db.session.commit()
        return jsonify({"success": True, "favorited": True})

    if menu_item_id:
        fav = Favorite.query.filter_by(user_id=current_user.id, menu_item_id=int(menu_item_id)).first()
        if fav:
            db.session.delete(fav)
            db.session.commit()
            return jsonify({"success": True, "favorited": False})
        db.session.add(Favorite(user_id=current_user.id, menu_item_id=int(menu_item_id)))
        db.session.commit()
        return jsonify({"success": True, "favorited": True})

    return jsonify({"success": False, "error": "Target missing."}), 400


@customer_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    profile_form = ProfileForm(obj=current_user)
    password_form = ChangePasswordForm()
    address_form = AddressForm()
    addresses = Address.query.filter_by(user_id=current_user.id).order_by(
        Address.is_default.desc(), Address.created_at.desc()
    ).all()
    my_reviews = (
        Review.query.filter_by(customer_id=current_user.id)
        .order_by(Review.created_at.desc())
        .all()
    )

    if profile_form.validate_on_submit():
        current_user.full_name = profile_form.full_name.data.strip()
        current_user.phone = profile_form.phone.data.strip()
        if profile_form.profile_image.data and profile_form.profile_image.data.filename:
            try:
                img_path = save_uploaded_image(profile_form.profile_image.data, subfolder="profiles", max_size=(512, 512))
                if img_path:
                    current_user.profile_image = img_path
            except ValueError as exc:
                flash(str(exc), "danger")
                return redirect(url_for("customer.profile"))
        db.session.commit()
        flash("Profile updated successfully.", "success")
        return redirect(url_for("customer.profile"))

    return render_template(
        "customer/profile.html",
        profile_form=profile_form,
        password_form=password_form,
        address_form=address_form,
        addresses=addresses,
        my_reviews=my_reviews,
    )


@customer_bp.route("/profile/change-password", methods=["POST"])
@login_required
def change_password():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash("Current password is incorrect.", "danger")
            return redirect(url_for("customer.profile"))
        current_user.set_password(form.new_password.data)
        log_audit(current_user.id, "password_changed", "user", current_user.id)
        db.session.commit()
        flash("Password updated successfully.", "success")
    else:
        for errs in form.errors.values():
            for e in errs:
                flash(e, "danger")
    return redirect(url_for("customer.profile"))


@customer_bp.route("/profile/addresses", methods=["POST"])
@login_required
def add_address():
    form = AddressForm()
    if form.validate_on_submit():
        if form.is_default.data:
            Address.query.filter_by(user_id=current_user.id).update({"is_default": False})
        addr = Address(
            user_id=current_user.id,
            label=form.label.data,
            recipient_name=form.recipient_name.data.strip(),
            phone=form.phone.data.strip(),
            address_line1=form.address_line1.data.strip(),
            address_line2=(form.address_line2.data or "").strip() or None,
            landmark=(form.landmark.data or "").strip() or None,
            city=form.city.data.strip(),
            state=form.state.data.strip(),
            postal_code=form.postal_code.data.strip(),
            is_default=form.is_default.data or (Address.query.filter_by(user_id=current_user.id).count() == 0),
        )
        db.session.add(addr)
        db.session.commit()
        flash("Delivery address saved.", "success")
    else:
        for errs in form.errors.values():
            for e in errs:
                flash(e, "danger")
    return redirect(url_for("customer.profile"))


@customer_bp.route("/profile/addresses/<int:addr_id>/default", methods=["POST"])
@login_required
def set_default_address(addr_id: int):
    addr = Address.query.filter_by(id=addr_id, user_id=current_user.id).first_or_404()
    Address.query.filter_by(user_id=current_user.id).update({"is_default": False})
    addr.is_default = True
    db.session.commit()
    flash("Default delivery address updated.", "success")
    return redirect(url_for("customer.profile"))


@customer_bp.route("/profile/addresses/<int:addr_id>/delete", methods=["POST"])
@login_required
def delete_address(addr_id: int):
    addr = Address.query.filter_by(id=addr_id, user_id=current_user.id).first_or_404()
    db.session.delete(addr)
    db.session.commit()
    flash("Address removed.", "info")
    return redirect(url_for("customer.profile"))


@customer_bp.route("/profile/deactivate", methods=["POST"])
@login_required
def deactivate_account():
    if current_user.role == "admin":
        flash("Administrator accounts cannot self-deactivate.", "warning")
        return redirect(url_for("customer.profile"))
    current_user.is_active = False
    log_audit(current_user.id, "account_deactivated", "user", current_user.id)
    db.session.commit()
    logout_user()
    flash("Your account has been deactivated.", "info")
    return redirect(url_for("customer.home"))


@customer_bp.route("/notifications")
@login_required
def notifications():
    notifs = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    return render_template("customer/notifications.html", notifications=notifs)


@customer_bp.route("/api/notifications/mark-read", methods=["POST"])
@login_required
def mark_notifications_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return jsonify({"success": True})


@customer_bp.route("/api/location", methods=["POST"])
def set_location():
    data = request.get_json(silent=True) or {}
    city = (data.get("city") or "Chennai, T. Nagar").strip()[:80]
    session["delivery_location"] = city
    return jsonify({"success": True, "location": city})
