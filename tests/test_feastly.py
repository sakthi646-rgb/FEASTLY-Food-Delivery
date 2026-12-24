import hashlib
import hmac
from datetime import time
from decimal import Decimal
from unittest.mock import MagicMock, patch

from app.extensions import db, socketio
from app.models import Cart, Order, Review, User
from app.services.cart_service import add_item_to_cart, calculate_cart_totals
from app.services.order_service import (
    accept_delivery_atomically,
    place_order_from_cart,
    transition_order_status,
)
from app.services.payment_service import verify_and_capture_razorpay_payment
from app.utils.timezone import is_within_operating_hours


def _login(client, identifier: str, password: str = "StrongPass123!"):
    return client.post(
        "/auth/login",
        data={"identifier": identifier, "password": password},
        follow_redirects=True,
    )


def test_user_registration_and_duplicate(client):
    resp = client.post(
        "/auth/register",
        data={
            "full_name": "New Diner",
            "username": "new_diner",
            "email": "new@test.local",
            "phone": "9876500001",
            "role": "customer",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert User.query.filter_by(username="new_diner").first() is not None

    # Duplicate email or username
    dup = client.post(
        "/auth/register",
        data={
            "full_name": "Dup Diner",
            "username": "new_diner",
            "email": "new@test.local",
            "phone": "9876500002",
            "role": "customer",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
        follow_redirects=True,
    )
    assert b"already exists" in dup.data or b"already taken" in dup.data


def test_login_logout_and_invalid_credentials(client, seed_sample_entities):
    bad = client.post("/auth/login", data={"identifier": "cust1", "password": "wrong"})
    assert bad.status_code == 401

    ok = _login(client, "cust1")
    assert ok.status_code == 200

    out = client.post("/auth/logout", follow_redirects=True)
    assert out.status_code == 200


def test_role_permissions_and_unauthorized_access(client, seed_sample_entities):
    # Unauthenticated access redirects to login
    r = client.get("/admin/dashboard")
    assert r.status_code == 302

    # Customer cannot access admin, restaurant, or delivery dashboards
    _login(client, "cust1")
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/restaurant/dashboard").status_code == 403
    assert client.get("/delivery/dashboard").status_code == 403

    # Pending owner redirected to pending approval
    client.post("/auth/logout")
    _login(client, "pending_own")
    res = client.get("/restaurant/dashboard")
    assert res.status_code == 302
    assert "/auth/pending-approval" in res.headers["Location"]


def test_restaurant_listing_search_filters_and_midnight_hours(client, seed_sample_entities):
    r_all = client.get("/restaurants")
    assert r_all.status_code == 200
    assert b"Spice Crown" in r_all.data
    assert b"Green Leaf Veg" in r_all.data

    r_veg = client.get("/restaurants?veg_only=1&free_delivery=1")
    assert b"Green Leaf Veg" in r_veg.data
    assert b"Spice Crown" not in r_veg.data

    r_food = client.get("/restaurants?food=Chicken+Biryani")
    assert b"Spice Crown" in r_food.data
    assert b"Green Leaf Veg" not in r_food.data

    # Midnight operating hours check (18:00 to 03:00)
    assert is_within_operating_hours(time(18, 0), time(3, 0), time(23, 30)) is True
    assert is_within_operating_hours(time(18, 0), time(3, 0), time(1, 45)) is True
    assert is_within_operating_hours(time(18, 0), time(3, 0), time(14, 0)) is False


def test_menu_management_by_owner(client, seed_sample_entities):
    _login(client, "owner1")
    resp = client.post(
        "/restaurant/menu",
        data={
            "name": "Mutton Rogan Josh",
            "description": "Kashmiri spiced mutton curry",
            "category_id": 0,
            "global_category_id": 0,
            "price": "340.00",
            "preparation_time_mins": 25,
            "is_available": "y",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Mutton Rogan Josh" in resp.data


def test_cart_operations_coupon_and_checkout_calculations(app, client, seed_sample_entities):
    s = seed_sample_entities
    _login(client, "cust1")

    # Add dish1 (250) + addon (20) = 270
    res = client.post(
        "/api/cart/add",
        json={"menu_item_id": s["dish1"].id, "quantity": 1, "addon_ids": [s["addon"].id]},
    )
    assert res.status_code == 200
    assert res.get_json()["cart_count"] == 1

    # Single-restaurant conflict check
    conflict = client.post("/api/cart/add", json={"menu_item_id": s["dish2"].id, "quantity": 1})
    assert conflict.status_code == 409
    assert conflict.get_json()["conflict"] is True

    # Apply coupon TEST50 (flat ₹50 off above ₹200)
    cpn = client.post("/api/cart/apply-coupon", json={"code": "TEST50"})
    assert cpn.status_code == 200
    totals = cpn.get_json()["totals"]
    assert Decimal(totals["subtotal"]) == Decimal("270.00")
    assert Decimal(totals["discount_amount"]) == Decimal("50.00")
    # Taxable = 220 -> 5% tax = 11.00, delivery = 30.00, platform = 5.00 => 266.00
    assert Decimal(totals["total_amount"]) == Decimal("266.00")

    # Update quantity to 2
    cart = Cart.query.filter_by(user_id=s["customer"].id).first()
    ci_id = cart.items[0].id
    upd = client.post("/api/cart/update", json={"cart_item_id": ci_id, "quantity": 2})
    assert upd.status_code == 200
    assert upd.get_json()["totals"]["item_count"] == 2

    # Remove item
    rem = client.post("/api/cart/update", json={"cart_item_id": ci_id, "quantity": 0})
    assert rem.status_code == 200
    assert rem.get_json()["totals"]["item_count"] == 0


def test_cod_order_and_cancellation(client, seed_sample_entities):
    s = seed_sample_entities
    _login(client, "cust1")
    client.post("/api/cart/add", json={"menu_item_id": s["dish1"].id, "quantity": 1})

    resp = client.post(
        "/checkout",
        data={
            "address_id": s["address"].id,
            "payment_method": "cod",
            "contact_phone": "9876543210",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    order = Order.query.filter_by(customer_id=s["customer"].id).first()
    assert order is not None
    assert order.payment_method == "cod"
    assert order.status == "Pending"

    # Cancel order while Pending
    c_resp = client.post(
        f"/orders/{order.id}/cancel", data={"reason": "Changed mind"}, follow_redirects=True
    )
    assert c_resp.status_code == 200
    db.session.refresh(order)
    assert order.status == "Cancelled"


def test_razorpay_verification_and_invalid_signature(app, seed_sample_entities):
    s = seed_sample_entities
    add_item_to_cart(s["customer"], s["dish1"].id, quantity=1)
    order, _ = place_order_from_cart(
        s["customer"],
        s["customer"].full_name,
        s["customer"].phone,
        s["address"].formatted(),
        "Chennai",
        "600002",
        "razorpay",
    )
    app.config["RAZORPAY_KEY_ID"] = "rzp_test_123"
    app.config["RAZORPAY_KEY_SECRET"] = "secret_xyz"
    order.payment.razorpay_order_id = "order_rzp_001"
    db.session.commit()

    # Invalid signature must fail
    ok_bad, _ = verify_and_capture_razorpay_payment(
        order, "order_rzp_001", "pay_rzp_001", "bad_signature"
    )
    assert ok_bad is False
    assert order.payment_status == "failed"

    # Reset status to pending for valid signature test
    order.payment_status = "pending"
    order.payment.status = "pending"
    db.session.commit()

    valid_sig = hmac.new(
        b"secret_xyz", b"order_rzp_001|pay_rzp_002", hashlib.sha256
    ).hexdigest()
    expected_paise = int(order.total_amount * Decimal("100"))

    with patch("app.services.payment_service.get_razorpay_client") as mock_client:
        mock_inst = MagicMock()
        mock_inst.payment.fetch.return_value = {"amount": expected_paise, "currency": "INR"}
        mock_client.return_value = mock_inst

        ok_good, _ = verify_and_capture_razorpay_payment(
            order, "order_rzp_001", "pay_rzp_002", valid_sig
        )
        assert ok_good is True
        assert order.payment_status == "paid"
        assert order.payment.status == "captured"


def test_order_workflow_concurrent_delivery_and_reviews(client, seed_sample_entities):
    s = seed_sample_entities
    add_item_to_cart(s["customer"], s["dish1"].id, quantity=1)
    order, _ = place_order_from_cart(
        s["customer"],
        s["customer"].full_name,
        s["customer"].phone,
        s["address"].formatted(),
        "Chennai",
        "600002",
        "cod",
    )

    # Invalid jump Pending -> Delivered must fail
    ok_invalid, _ = transition_order_status(order, "Delivered", s["owner"])
    assert ok_invalid is False

    assert transition_order_status(order, "Confirmed", s["owner"])[0] is True
    assert transition_order_status(order, "Preparing", s["owner"])[0] is True
    assert transition_order_status(order, "Ready for Pickup", s["owner"])[0] is True

    # Concurrent delivery acceptance: rider1 wins, rider2 fails atomically
    win, _ = accept_delivery_atomically(order.id, s["rider1"])
    lose, _ = accept_delivery_atomically(order.id, s["rider2"])
    assert win is True
    assert lose is False
    assert order.delivery_partner_id == s["rider1"].id

    # Complete delivery
    assert transition_order_status(order, "Out for Delivery", s["rider1"])[0] is True
    assert transition_order_status(order, "Delivered", s["rider1"])[0] is True
    assert order.payment_status == "paid"

    # Other customer cannot view or review this order
    _login(client, "cust2")
    assert client.get(f"/orders/{order.id}/track").status_code == 403

    # Original customer submits review
    client.post("/auth/logout")
    _login(client, "cust1")
    rev_resp = client.post(
        f"/orders/{order.id}/review",
        data={"restaurant_rating": 5, "delivery_rating": 5, "comment": "Superb biryani!"},
        follow_redirects=True,
    )
    assert rev_resp.status_code == 200
    assert Review.query.filter_by(order_id=order.id).count() == 1


def test_relationships_and_socket_authorization(app, client, seed_sample_entities):
    s = seed_sample_entities
    add_item_to_cart(s["customer"], s["dish1"].id, quantity=1)
    order, _ = place_order_from_cart(
        s["customer"],
        s["customer"].full_name,
        s["customer"].phone,
        s["address"].formatted(),
        "Chennai",
        "600002",
        "cod",
    )

    # Verify explicit FK relationships work cleanly without ambiguity
    assert order.customer.username == "cust1"
    assert order.delivery_partner is None
    assert s["customer"].customer_orders.count() == 1

    # Socket.IO room authorization test
    _login(client, "cust2")
    sio_client = socketio.test_client(app, flask_test_client=client)
    sio_client.emit("join_order_room", {"order_id": order.id})
    received = sio_client.get_received()
    assert any(ev["name"] == "socket_error" for ev in received)
    sio_client.disconnect()

    client.post("/auth/logout")
    _login(client, "cust1")
    sio_owner = socketio.test_client(app, flask_test_client=client)
    sio_owner.emit("join_order_room", {"order_id": order.id})
    received_ok = sio_owner.get_received()
    assert any(ev["name"] == "joined_order_room" for ev in received_ok)
    sio_owner.disconnect()


def test_cart_exact_pricing_quantity_and_delta_updates(client, seed_sample_entities):
    from app.models import MenuItem

    s = seed_sample_entities
    pizza = MenuItem(
        restaurant_id=s["rest1"].id,
        name="Artisan Fire Pizza",
        slug="artisan-fire-pizza",
        price=Decimal("300.00"),
        is_veg=True,
        is_available=True,
    )
    db.session.add(pizza)
    db.session.commit()

    _login(client, "cust1")

    # Add Chicken Biryani (₹250) x 2 => ₹500.00
    r1 = client.post("/api/cart/add", json={"menu_item_id": s["dish1"].id, "quantity": 2})
    assert r1.status_code == 200
    d1 = r1.get_json()
    assert d1["cart_count"] == 2
    assert Decimal(d1["totals"]["subtotal"]) == Decimal("500.00")

    # Add Pizza (₹300) x 3 => ₹900.00 => Total Qty 5, Subtotal ₹1400.00
    r2 = client.post("/api/cart/add", json={"menu_item_id": pizza.id, "quantity": 3})
    assert r2.status_code == 200
    d2 = r2.get_json()
    assert d2["cart_count"] == 5
    assert Decimal(d2["totals"]["subtotal"]) == Decimal("1400.00")
    biryani_item = next(i for i in d2["items"] if i["menu_item_id"] == s["dish1"].id)
    pizza_item = next(i for i in d2["items"] if i["menu_item_id"] == pizza.id)
    assert Decimal(biryani_item["line_total"]) == Decimal("500.00")
    assert Decimal(pizza_item["line_total"]) == Decimal("900.00")

    # Increase Chicken Biryani to 3 via delta=+1 => Qty 6, Subtotal ₹1650.00
    r3 = client.post("/api/cart/update", json={"cart_item_id": biryani_item["id"], "delta": 1})
    assert r3.status_code == 200
    d3 = r3.get_json()
    assert d3["cart_count"] == 6
    assert Decimal(d3["totals"]["subtotal"]) == Decimal("1650.00")
    # Delivery 30 + Tax 5% of 1650 (82.50) + Platform 5.00 = 1767.50
    assert Decimal(d3["totals"]["total_amount"]) == Decimal("1767.50")

    # Reject negative and invalid quantities
    bad_neg = client.post("/api/cart/update", json={"cart_item_id": biryani_item["id"], "quantity": -2})
    assert bad_neg.status_code == 400
    bad_str = client.post("/api/cart/update", json={"cart_item_id": biryani_item["id"], "quantity": "abc"})
    assert bad_str.status_code == 400

    # Remove Pizza => Qty 3, Subtotal ₹750.00
    r4 = client.post("/api/cart/update", json={"cart_item_id": pizza_item["id"], "quantity": 0})
    assert r4.status_code == 200
    d4 = r4.get_json()
    assert d4["cart_count"] == 3
    assert Decimal(d4["totals"]["subtotal"]) == Decimal("750.00")

    # Decrement Biryani down to 0 cleanly => Empty cart
    for expected_qty in (2, 1, 0):
        dec = client.post("/api/cart/update", json={"cart_item_id": biryani_item["id"], "delta": -1})
        assert dec.status_code == 200
        assert dec.get_json()["cart_count"] == expected_qty
    empty = dec.get_json()
    assert empty["items"] == []
    assert Decimal(empty["totals"]["subtotal"]) == Decimal("0.00")
    assert Decimal(empty["totals"]["delivery_fee"]) == Decimal("0.00")
    assert Decimal(empty["totals"]["total_amount"]) == Decimal("0.00")


def test_cart_customizations_addons_coupon_and_checkout_consistency(client, seed_sample_entities):
    s = seed_sample_entities
    _login(client, "cust1")

    # Identical item + customization merges
    client.post("/api/cart/add", json={"menu_item_id": s["dish1"].id, "quantity": 1, "customization": "Spicy"})
    merge_res = client.post("/api/cart/add", json={"menu_item_id": s["dish1"].id, "quantity": 1, "customization": "Spicy"})
    assert merge_res.status_code == 200
    assert len(merge_res.get_json()["items"]) == 1
    assert merge_res.get_json()["items"][0]["quantity"] == 2

    # Different add-ons stay separate cart items (250 + 20 = 270)
    addon_res = client.post(
        "/api/cart/add",
        json={"menu_item_id": s["dish1"].id, "quantity": 1, "customization": "Spicy", "addon_ids": [s["addon"].id]},
    )
    assert addon_res.status_code == 200
    d_addon = addon_res.get_json()
    assert len(d_addon["items"]) == 2
    assert d_addon["cart_count"] == 3
    # Subtotal = (250*2) + 270 = 770.00
    assert Decimal(d_addon["totals"]["subtotal"]) == Decimal("770.00")

    # Apply coupon TEST50 (flat 50 off above 200)
    cpn = client.post("/api/cart/apply-coupon", json={"code": "TEST50"})
    assert cpn.status_code == 200
    totals = cpn.get_json()["totals"]
    assert Decimal(totals["discount_amount"]) == Decimal("50.00")
    # Taxable = 720.00 -> Tax 5% = 36.00, Delivery = 30.00, Platform = 5.00 -> Total = 791.00
    assert Decimal(totals["total_amount"]) == Decimal("791.00")

    # Cart page and checkout page display matching authoritative total
    cart_html = client.get("/cart").data.decode("utf-8")
    checkout_html = client.get("/checkout").data.decode("utf-8")
    assert "791.00" in cart_html
    assert "791.00" in checkout_html

    # Clear cart via customer isolation check (cust2 cannot touch cust1's item)
    first_item_id = d_addon["items"][0]["id"]
    client.post("/auth/logout")
    _login(client, "cust2")
    unauth = client.post("/api/cart/update", json={"cart_item_id": first_item_id, "quantity": 5})
    assert unauth.status_code == 404
