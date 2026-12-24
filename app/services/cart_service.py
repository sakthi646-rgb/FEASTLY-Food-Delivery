from decimal import Decimal, ROUND_HALF_UP
from flask import current_app
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import (
    Cart,
    CartItem,
    CartItemAddon,
    Coupon,
    CouponUsage,
    MenuAddon,
    MenuItem,
)
from app.utils.timezone import utc_now_naive

TWO_PLACES = Decimal("0.01")
MAX_ITEM_QTY = 20


def _money(val: Decimal | int | float | str) -> Decimal:
    return Decimal(str(val)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def get_or_create_cart(user, for_update: bool = False) -> Cart:
    query = Cart.query.filter_by(user_id=user.id)
    if for_update:
        query = query.with_for_update()
    cart = query.first()
    if not cart:
        cart = Cart(user_id=user.id)
        db.session.add(cart)
        db.session.flush()
    return cart


def validate_coupon_for_cart(coupon: Coupon, user, restaurant_id: int | None, subtotal: Decimal) -> tuple[bool, str]:
    now = utc_now_naive()
    if not coupon or not coupon.is_active:
        return False, "This coupon code is inactive or invalid."
    if coupon.valid_from and now < coupon.valid_from:
        return False, "This coupon is not active yet."
    if coupon.valid_until and now > coupon.valid_until:
        return False, "This coupon has expired."
    if coupon.restaurant_id and restaurant_id and coupon.restaurant_id != restaurant_id:
        return False, "This coupon is valid only for a specific restaurant."
    if coupon.usage_limit is not None and coupon.used_count >= coupon.usage_limit:
        return False, "This coupon has reached its maximum redemption limit."
    user_used = CouponUsage.query.filter_by(coupon_id=coupon.id, user_id=user.id).count()
    if coupon.per_user_limit is not None and user_used >= coupon.per_user_limit:
        return False, "You have already used this coupon the maximum allowed times."
    if subtotal < coupon.min_order_amount:
        return False, f"Minimum order amount of ₹{coupon.min_order_amount:.2f} required for this coupon."
    return True, "Coupon applied successfully."


def calculate_cart_totals(cart: Cart) -> dict:
    """Compute authoritative monetary totals on the backend using Decimal."""
    tax_rate = Decimal(str(current_app.config.get("TAX_RATE", Decimal("0.05"))))
    platform_fee_cfg = _money(current_app.config.get("PLATFORM_FEE", Decimal("5.00")))

    subtotal = Decimal("0.00")
    valid_items = []
    for item in cart.items:
        if not item.menu_item or not item.menu_item.is_available or (item.quantity or 0) <= 0:
            continue
        subtotal += item.line_total()
        valid_items.append(item)

    subtotal = _money(subtotal)

    if not valid_items:
        if cart.coupon_id is not None or cart.restaurant_id is not None:
            cart.coupon_id = None
            cart.restaurant_id = None
            cart.special_instructions = None
        return {
            "item_count": 0,
            "subtotal": Decimal("0.00"),
            "discount_amount": Decimal("0.00"),
            "delivery_fee": Decimal("0.00"),
            "tax_amount": Decimal("0.00"),
            "platform_fee": Decimal("0.00"),
            "total_amount": Decimal("0.00"),
            "coupon_code": None,
            "coupon_message": None,
        }

    restaurant = cart.restaurant
    delivery_fee = _money(restaurant.delivery_fee if restaurant and restaurant.delivery_fee else Decimal("0.00"))
    discount_amount = Decimal("0.00")
    coupon_code = None
    coupon_message = None

    if cart.coupon_id and cart.coupon:
        ok, msg = validate_coupon_for_cart(cart.coupon, cart.user, cart.restaurant_id, subtotal)
        if ok:
            discount_amount = _money(min(subtotal, cart.coupon.calculate_discount(subtotal)))
            coupon_code = cart.coupon.code
            coupon_message = msg
        else:
            # Clear invalid coupon so stale invalid discount cannot linger
            cart.coupon_id = None
            coupon_message = msg

    taxable_amount = max(Decimal("0.00"), subtotal - discount_amount)
    tax_amount = _money(taxable_amount * tax_rate)
    platform_fee = platform_fee_cfg
    total_amount = max(Decimal("0.00"), _money(taxable_amount + delivery_fee + tax_amount + platform_fee))

    return {
        "item_count": sum(int(i.quantity) for i in valid_items),
        "subtotal": subtotal,
        "discount_amount": discount_amount,
        "delivery_fee": delivery_fee,
        "tax_amount": tax_amount,
        "platform_fee": platform_fee,
        "total_amount": total_amount,
        "coupon_code": coupon_code,
        "coupon_message": coupon_message,
    }


def serialize_cart(cart: Cart) -> dict:
    """Single authoritative JSON serializer for cart page, sidebar, and checkout."""
    totals = calculate_cart_totals(cart)
    items_payload = []
    for ci in sorted(cart.items, key=lambda x: x.id or 0):
        mi = ci.menu_item
        if not mi or not mi.is_available or (ci.quantity or 0) <= 0:
            continue
        base_price = _money(mi.effective_price)
        addons_list = [
            {"id": a.addon.id, "name": a.addon.name, "price": f"{_money(a.addon.price):.2f}"}
            for a in ci.addons
            if a.addon and a.addon.is_available
        ]
        items_payload.append(
            {
                "id": ci.id,
                "menu_item_id": mi.id,
                "name": mi.name,
                "image_url": mi.image_url,
                "is_veg": mi.is_veg,
                "is_available": mi.is_available,
                "quantity": int(ci.quantity),
                "base_price": f"{base_price:.2f}",
                "unit_price": f"{ci.line_unit_price():.2f}",
                "line_total": f"{ci.line_total():.2f}",
                "customization": ci.selected_customization,
                "special_instructions": ci.special_instructions,
                "addons": addons_list,
            }
        )

    totals_serialized = {k: f"{v:.2f}" if isinstance(v, Decimal) else v for k, v in totals.items()}
    return {
        "restaurant": (
            {
                "id": cart.restaurant.id,
                "name": cart.restaurant.name,
                "slug": cart.restaurant.slug,
                "minimum_order_amount": f"{_money(cart.restaurant.minimum_order_amount):.2f}",
            }
            if cart.restaurant and items_payload
            else None
        ),
        "items": items_payload,
        "totals": totals_serialized,
        "cart_count": totals["item_count"],
    }


def add_item_to_cart(
    user,
    menu_item_id: int,
    quantity: int = 1,
    selected_customization: str | None = None,
    addon_ids: list[int] | None = None,
    special_instructions: str | None = None,
    confirm_clear: bool = False,
) -> tuple[str, dict]:
    """Add an item to the user's cart with row locking and single-restaurant enforcement."""
    if not isinstance(quantity, int) or quantity < 1 or quantity > MAX_ITEM_QTY:
        return "error", {"message": f"Quantity must be between 1 and {MAX_ITEM_QTY}."}

    menu_item = db.session.get(MenuItem, menu_item_id)
    if not menu_item or not menu_item.is_available:
        return "error", {"message": "This dish is currently unavailable."}
    if not menu_item.restaurant or not menu_item.restaurant.is_active:
        return "error", {"message": "This restaurant is currently unavailable."}

    try:
        cart = get_or_create_cart(user, for_update=True)
        db.session.expire(cart, ["items"])

        active_items = [ci for ci in cart.items if ci.menu_item and ci.menu_item.is_available]
        if cart.restaurant_id and cart.restaurant_id != menu_item.restaurant_id and len(active_items) > 0:
            if not confirm_clear:
                return "conflict", {
                    "message": (
                        f"Your cart contains items from {cart.restaurant.name}. "
                        f"Clear cart and add {menu_item.name} from {menu_item.restaurant.name}?"
                    ),
                    "current_restaurant": cart.restaurant.name,
                    "new_restaurant": menu_item.restaurant.name,
                }
            CartItem.query.filter_by(cart_id=cart.id).delete()
            cart.coupon_id = None
            cart.special_instructions = None
            db.session.flush()
            db.session.expire(cart, ["items"])

        cart.restaurant_id = menu_item.restaurant_id
        try:
            addon_id_set = sorted({int(aid) for aid in (addon_ids or [])})
        except (TypeError, ValueError):
            db.session.rollback()
            return "error", {"message": "Invalid add-on selection."}

        valid_addons = []
        if addon_id_set:
            valid_addons = MenuAddon.query.filter(
                MenuAddon.id.in_(addon_id_set),
                MenuAddon.menu_item_id == menu_item.id,
                MenuAddon.is_available.is_(True),
            ).all()

        normalized_cust = (selected_customization or "").strip()[:255] or None
        normalized_inst = (special_instructions or "").strip()[:500] or None

        # Merge identical item + customization + instructions + exact add-on set
        existing_match = None
        target_addon_ids = {a.id for a in valid_addons}
        for ci in CartItem.query.filter_by(cart_id=cart.id, menu_item_id=menu_item.id).all():
            ci_addons = {ca.addon_id for ca in ci.addons}
            if (
                ci.selected_customization == normalized_cust
                and ci.special_instructions == normalized_inst
                and ci_addons == target_addon_ids
            ):
                existing_match = ci
                break

        if existing_match:
            new_qty = existing_match.quantity + quantity
            if new_qty > MAX_ITEM_QTY:
                existing_match.quantity = MAX_ITEM_QTY
            else:
                existing_match.quantity = new_qty
        else:
            cart_item = CartItem(
                cart_id=cart.id,
                menu_item_id=menu_item.id,
                quantity=quantity,
                selected_customization=normalized_cust,
                special_instructions=normalized_inst,
            )
            db.session.add(cart_item)
            db.session.flush()
            for addon in valid_addons:
                db.session.add(CartItemAddon(cart_item_id=cart_item.id, addon_id=addon.id))

        db.session.flush()
        db.session.expire(cart, ["items"])
        serialized = serialize_cart(cart)
        db.session.commit()
        return "ok", {
            "message": f"{menu_item.name} added to cart.",
            **serialized,
        }
    except SQLAlchemyError:
        db.session.rollback()
        return "error", {"message": "Could not update your cart. Please try again."}


def update_cart_item_quantity(
    user,
    cart_item_id: int,
    quantity: int | None = None,
    delta: int | None = None,
) -> tuple[bool, str, dict]:
    """Atomically update or remove a cart item via absolute quantity or relative delta."""
    try:
        cart = get_or_create_cart(user, for_update=True)
        item = CartItem.query.filter_by(id=cart_item_id, cart_id=cart.id).first()
        if not item:
            return False, "Cart item not found.", {}

        if delta is not None:
            if not isinstance(delta, int) or delta == 0 or abs(delta) > MAX_ITEM_QTY:
                return False, "Invalid quantity delta.", {}
            target_qty = int(item.quantity) + delta
        elif quantity is not None:
            if not isinstance(quantity, int) or quantity < 0:
                return False, "Quantity cannot be negative.", {}
            target_qty = quantity
        else:
            return False, "Quantity or delta is required.", {}

        if target_qty <= 0:
            db.session.delete(item)
            msg = "Item removed from cart."
        else:
            item.quantity = min(MAX_ITEM_QTY, target_qty)
            msg = "Cart updated."

        db.session.flush()
        db.session.expire(cart, ["items"])

        remaining = CartItem.query.filter_by(cart_id=cart.id).count()
        if remaining == 0:
            cart.restaurant_id = None
            cart.coupon_id = None
            cart.special_instructions = None

        serialized = serialize_cart(cart)
        db.session.commit()
        return True, msg, serialized
    except SQLAlchemyError:
        db.session.rollback()
        return False, "Could not update cart item.", {}


def clear_user_cart(user) -> dict:
    try:
        cart = get_or_create_cart(user, for_update=True)
        CartItem.query.filter_by(cart_id=cart.id).delete()
        cart.restaurant_id = None
        cart.coupon_id = None
        cart.special_instructions = None
        db.session.flush()
        db.session.expire(cart, ["items"])
        serialized = serialize_cart(cart)
        db.session.commit()
        return serialized
    except SQLAlchemyError:
        db.session.rollback()
        return {
            "restaurant": None,
            "items": [],
            "cart_count": 0,
            "totals": {
                "item_count": 0,
                "subtotal": "0.00",
                "discount_amount": "0.00",
                "delivery_fee": "0.00",
                "tax_amount": "0.00",
                "platform_fee": "0.00",
                "total_amount": "0.00",
                "coupon_code": None,
                "coupon_message": None,
            },
        }
