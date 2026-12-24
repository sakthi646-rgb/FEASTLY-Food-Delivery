import os
import sys
from datetime import time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.extensions import db as _db
from app.models import (
    Address,
    Category,
    Coupon,
    DeliveryPartner,
    MenuAddon,
    MenuItem,
    Restaurant,
    User,
)
from app.utils.timezone import utc_now_naive


@pytest.fixture(scope="session")
def app():
    """Create application configured for an isolated test database."""
    test_app = create_app("testing")
    with test_app.app_context():
        _db.drop_all()
        _db.create_all()
        yield test_app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture(autouse=True)
def reset_db(app):
    """Reset tables cleanly between tests on the isolated test database."""
    with app.app_context():
        _db.session.remove()
        _db.drop_all()
        _db.create_all()
        yield
        _db.session.remove()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def seed_sample_entities(app):
    """Create clean baseline entities for functional tests."""
    now = utc_now_naive()

    customer = User(
        username="cust1",
        email="cust1@test.local",
        full_name="Test Customer",
        phone="9876543210",
        role="customer",
        is_active=True,
        is_approved=True,
    )
    customer.set_password("StrongPass123!")

    other_customer = User(
        username="cust2",
        email="cust2@test.local",
        full_name="Other Customer",
        phone="9876543219",
        role="customer",
        is_active=True,
        is_approved=True,
    )
    other_customer.set_password("StrongPass123!")

    owner = User(
        username="owner1",
        email="owner1@test.local",
        full_name="Owner One",
        phone="9876543211",
        role="restaurant_owner",
        is_active=True,
        is_approved=True,
    )
    owner.set_password("StrongPass123!")

    pending_owner = User(
        username="pending_own",
        email="pending_own@test.local",
        full_name="Pending Owner",
        phone="9876543212",
        role="restaurant_owner",
        is_active=True,
        is_approved=False,
    )
    pending_owner.set_password("StrongPass123!")

    rider1 = User(
        username="rider1",
        email="rider1@test.local",
        full_name="Rider One",
        phone="9876543213",
        role="delivery_partner",
        is_active=True,
        is_approved=True,
    )
    rider1.set_password("StrongPass123!")

    rider2 = User(
        username="rider2",
        email="rider2@test.local",
        full_name="Rider Two",
        phone="9876543214",
        role="delivery_partner",
        is_active=True,
        is_approved=True,
    )
    rider2.set_password("StrongPass123!")

    admin = User(
        username="admin_test",
        email="admin@test.local",
        full_name="Test Admin",
        phone="9876543215",
        role="admin",
        is_active=True,
        is_approved=True,
    )
    admin.set_password("StrongPass123!")

    _db.session.add_all([customer, other_customer, owner, pending_owner, rider1, rider2, admin])
    _db.session.flush()

    _db.session.add_all([
        DeliveryPartner(user_id=rider1.id, vehicle_number="TN01A1111", license_number="DL111", is_online=True),
        DeliveryPartner(user_id=rider2.id, vehicle_number="TN01B2222", license_number="DL222", is_online=True),
    ])

    addr = Address(
        user_id=customer.id,
        label="Home",
        recipient_name=customer.full_name,
        phone=customer.phone,
        address_line1="10 Anna Salai",
        city="Chennai",
        state="Tamil Nadu",
        postal_code="600002",
        is_default=True,
    )
    _db.session.add(addr)

    cat_global = Category(name="Biryani", slug="biryani", is_global=True, display_order=1)
    _db.session.add(cat_global)
    _db.session.flush()

    rest1 = Restaurant(
        owner_id=owner.id,
        name="Spice Crown",
        slug="spice-crown",
        cuisine_type="Biryani, North Indian",
        address="22 Greams Road",
        city="Chennai",
        state="Tamil Nadu",
        postal_code="600006",
        phone="04422223333",
        email="spice@test.local",
        opening_time=time(0, 0),
        closing_time=time(23, 59),
        delivery_fee=Decimal("30.00"),
        estimated_delivery_mins=25,
        minimum_order_amount=Decimal("100.00"),
        average_cost_for_two=Decimal("450.00"),
        veg_classification="both",
        average_rating=Decimal("4.60"),
        review_count=12,
        is_active=True,
        is_accepting_orders=True,
    )
    rest2 = Restaurant(
        owner_id=owner.id,
        name="Green Leaf Veg",
        slug="green-leaf-veg",
        cuisine_type="South Indian",
        address="5 Mylapore",
        city="Chennai",
        state="Tamil Nadu",
        postal_code="600004",
        phone="04422224444",
        email="green@test.local",
        opening_time=time(0, 0),
        closing_time=time(23, 59),
        delivery_fee=Decimal("0.00"),
        estimated_delivery_mins=20,
        minimum_order_amount=Decimal("80.00"),
        average_cost_for_two=Decimal("250.00"),
        veg_classification="veg",
        average_rating=Decimal("4.80"),
        review_count=30,
        is_active=True,
        is_accepting_orders=True,
    )
    _db.session.add_all([rest1, rest2])
    _db.session.flush()

    dish1 = MenuItem(
        restaurant_id=rest1.id,
        global_category_id=cat_global.id,
        name="Chicken Biryani",
        slug="chicken-biryani",
        description="Royal dum biryani",
        price=Decimal("250.00"),
        is_veg=False,
        is_available=True,
        is_bestseller=True,
    )
    dish2 = MenuItem(
        restaurant_id=rest2.id,
        name="Masala Dosa",
        slug="masala-dosa",
        description="Crispy dosa",
        price=Decimal("100.00"),
        is_veg=True,
        is_available=True,
    )
    _db.session.add_all([dish1, dish2])
    _db.session.flush()

    addon = MenuAddon(menu_item_id=dish1.id, name="Extra Raita", price=Decimal("20.00"), is_veg=True)
    coupon = Coupon(
        code="TEST50",
        title="Flat ₹50 Off",
        discount_type="flat",
        discount_value=Decimal("50.00"),
        min_order_amount=Decimal("200.00"),
        per_user_limit=2,
        valid_from=now - timedelta(days=1),
        valid_until=now + timedelta(days=30),
        is_active=True,
    )
    _db.session.add_all([addon, coupon])
    _db.session.commit()

    return {
        "customer": customer,
        "other_customer": other_customer,
        "owner": owner,
        "pending_owner": pending_owner,
        "rider1": rider1,
        "rider2": rider2,
        "admin": admin,
        "address": addr,
        "rest1": rest1,
        "rest2": rest2,
        "dish1": dish1,
        "dish2": dish2,
        "addon": addon,
        "coupon": coupon,
    }
