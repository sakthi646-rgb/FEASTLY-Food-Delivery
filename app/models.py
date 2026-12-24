from decimal import Decimal, ROUND_HALF_UP
from flask_login import UserMixin
from sqlalchemy import CheckConstraint, Index, UniqueConstraint

from app.extensions import bcrypt, db, login_manager
from app.utils.timezone import is_within_operating_hours, utc_now_naive

ORDER_STATUSES = (
    "Pending",
    "Confirmed",
    "Preparing",
    "Ready for Pickup",
    "Out for Delivery",
    "Delivered",
    "Cancelled",
    "Rejected",
)

ORDER_PROGRESS_SEQUENCE = (
    "Pending",
    "Confirmed",
    "Preparing",
    "Ready for Pickup",
    "Out for Delivery",
    "Delivered",
)

VALID_STATUS_TRANSITIONS = {
    "Pending": {"Confirmed", "Rejected", "Cancelled"},
    "Confirmed": {"Preparing", "Cancelled", "Rejected"},
    "Preparing": {"Ready for Pickup", "Cancelled"},
    "Ready for Pickup": {"Out for Delivery", "Cancelled"},
    "Out for Delivery": {"Delivered"},
    "Delivered": set(),
    "Cancelled": set(),
    "Rejected": set(),
}


class TimestampMixin:
    """Reusable created_at and updated_at UTC timestamp columns."""

    created_at = db.Column(db.DateTime, default=utc_now_naive, nullable=False, index=True)
    updated_at = db.Column(
        db.DateTime, default=utc_now_naive, onupdate=utc_now_naive, nullable=False
    )


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_role_approved", "role", "is_approved"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=True, index=True)
    profile_image = db.Column(db.String(255), nullable=True)
    role = db.Column(
        db.Enum("customer", "restaurant_owner", "delivery_partner", "admin", name="user_roles"),
        default="customer",
        nullable=False,
        index=True,
    )
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    is_approved = db.Column(db.Boolean, default=True, nullable=False)
    email_verified = db.Column(db.Boolean, default=False, nullable=False)
    last_login_at = db.Column(db.DateTime, nullable=True)

    # Relationships
    addresses = db.relationship(
        "Address", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    restaurants = db.relationship(
        "Restaurant", back_populates="owner", cascade="all, delete-orphan", lazy="dynamic"
    )
    cart = db.relationship(
        "Cart", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    delivery_profile = db.relationship(
        "DeliveryPartner", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    customer_orders = db.relationship(
        "Order",
        foreign_keys="Order.customer_id",
        back_populates="customer",
        lazy="dynamic",
    )
    delivery_orders = db.relationship(
        "Order",
        foreign_keys="Order.delivery_partner_id",
        back_populates="delivery_partner",
        lazy="dynamic",
    )
    reviews_written = db.relationship(
        "Review",
        foreign_keys="Review.customer_id",
        back_populates="customer",
        lazy="dynamic",
    )
    delivery_reviews = db.relationship(
        "Review",
        foreign_keys="Review.delivery_partner_id",
        back_populates="delivery_partner",
        lazy="dynamic",
    )
    favorites = db.relationship(
        "Favorite", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    notifications = db.relationship(
        "Notification", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    payments = db.relationship("Payment", back_populates="user", lazy="dynamic")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = bcrypt.generate_password_hash(raw_password).decode("utf-8")

    def check_password(self, raw_password: str) -> bool:
        return bcrypt.check_password_hash(self.password_hash, raw_password)

    def get_id(self) -> str:
        return str(self.id)

    def __repr__(self) -> str:
        return f"<User {self.username} ({self.role})>"


@login_manager.user_loader
def load_user(user_id: str):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


class Address(TimestampMixin, db.Model):
    __tablename__ = "addresses"
    __table_args__ = (
        Index("ix_addresses_user_default", "user_id", "is_default"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label = db.Column(db.String(40), default="Home", nullable=False)
    recipient_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    address_line1 = db.Column(db.String(255), nullable=False)
    address_line2 = db.Column(db.String(255), nullable=True)
    landmark = db.Column(db.String(150), nullable=True)
    city = db.Column(db.String(80), nullable=False, index=True)
    state = db.Column(db.String(80), nullable=False)
    postal_code = db.Column(db.String(20), nullable=False)
    is_default = db.Column(db.Boolean, default=False, nullable=False)

    user = db.relationship("User", back_populates="addresses")

    def formatted(self) -> str:
        parts = [self.address_line1]
        if self.address_line2:
            parts.append(self.address_line2)
        if self.landmark:
            parts.append(f"Near {self.landmark}")
        parts.append(f"{self.city}, {self.state} - {self.postal_code}")
        return ", ".join(parts)

    def __repr__(self) -> str:
        return f"<Address {self.label} ({self.city})>"


class Restaurant(TimestampMixin, db.Model):
    __tablename__ = "restaurants"
    __table_args__ = (
        Index("ix_restaurants_active_rating", "is_active", "average_rating"),
        Index("ix_restaurants_cuisine_city", "cuisine_type", "city"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False, index=True)
    slug = db.Column(db.String(180), unique=True, nullable=False, index=True)
    logo_url = db.Column(db.String(255), nullable=True)
    cover_image_url = db.Column(db.String(255), nullable=True)
    description = db.Column(db.Text, nullable=True)
    cuisine_type = db.Column(db.String(150), nullable=False, index=True)
    address = db.Column(db.String(255), nullable=False)
    city = db.Column(db.String(80), nullable=False, default="Chennai", index=True)
    state = db.Column(db.String(80), nullable=False, default="Tamil Nadu")
    postal_code = db.Column(db.String(20), nullable=False, default="600001")
    phone = db.Column(db.String(20), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    opening_time = db.Column(db.Time, nullable=False)
    closing_time = db.Column(db.Time, nullable=False)
    average_rating = db.Column(db.Numeric(3, 2), default=Decimal("4.20"), nullable=False)
    review_count = db.Column(db.Integer, default=0, nullable=False)
    delivery_fee = db.Column(db.Numeric(10, 2), default=Decimal("30.00"), nullable=False)
    estimated_delivery_mins = db.Column(db.Integer, default=30, nullable=False)
    minimum_order_amount = db.Column(db.Numeric(10, 2), default=Decimal("99.00"), nullable=False)
    average_cost_for_two = db.Column(db.Numeric(10, 2), default=Decimal("400.00"), nullable=False)
    veg_classification = db.Column(
        db.Enum("veg", "non_veg", "both", name="veg_classifications"),
        default="both",
        nullable=False,
        index=True,
    )
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)
    is_featured = db.Column(db.Boolean, default=False, nullable=False)
    is_accepting_orders = db.Column(db.Boolean, default=True, nullable=False)

    owner = db.relationship("User", back_populates="restaurants")
    categories = db.relationship(
        "Category", back_populates="restaurant", cascade="all, delete-orphan", lazy="dynamic"
    )
    menu_items = db.relationship(
        "MenuItem", back_populates="restaurant", cascade="all, delete-orphan", lazy="dynamic"
    )
    orders = db.relationship("Order", back_populates="restaurant", lazy="dynamic")
    reviews = db.relationship(
        "Review", back_populates="restaurant", cascade="all, delete-orphan", lazy="dynamic"
    )
    coupons = db.relationship("Coupon", back_populates="restaurant", lazy="dynamic")

    @property
    def is_open_now(self) -> bool:
        if not self.is_active or not self.is_accepting_orders:
            return False
        if self.owner and (not self.owner.is_active or not self.owner.is_approved):
            return False
        return is_within_operating_hours(self.opening_time, self.closing_time)

    @property
    def operating_hours_label(self) -> str:
        return f"{self.opening_time.strftime('%I:%M %p')} - {self.closing_time.strftime('%I:%M %p')}"

    def __repr__(self) -> str:
        return f"<Restaurant {self.name}>"


class Category(TimestampMixin, db.Model):
    __tablename__ = "categories"
    __table_args__ = (
        Index("ix_categories_restaurant_order", "restaurant_id", "display_order"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name = db.Column(db.String(100), nullable=False, index=True)
    slug = db.Column(db.String(120), nullable=False, index=True)
    image_url = db.Column(db.String(255), nullable=True)
    description = db.Column(db.String(255), nullable=True)
    display_order = db.Column(db.Integer, default=0, nullable=False)
    is_global = db.Column(db.Boolean, default=False, nullable=False, index=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    restaurant = db.relationship("Restaurant", back_populates="categories")
    menu_items = db.relationship(
        "MenuItem",
        foreign_keys="MenuItem.category_id",
        back_populates="category",
        lazy="dynamic",
    )
    global_menu_items = db.relationship(
        "MenuItem",
        foreign_keys="MenuItem.global_category_id",
        back_populates="global_category",
        lazy="dynamic",
    )

    def __repr__(self) -> str:
        return f"<Category {self.name}>"


class MenuItem(TimestampMixin, db.Model):
    __tablename__ = "menu_items"
    __table_args__ = (
        Index("ix_menu_items_rest_avail", "restaurant_id", "is_available"),
        Index("ix_menu_items_bestseller", "is_bestseller", "order_count"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    global_category_id = db.Column(
        db.Integer, db.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name = db.Column(db.String(150), nullable=False, index=True)
    slug = db.Column(db.String(180), nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    discount_price = db.Column(db.Numeric(10, 2), nullable=True)
    image_url = db.Column(db.String(255), nullable=True)
    preparation_time_mins = db.Column(db.Integer, default=20, nullable=False)
    is_veg = db.Column(db.Boolean, default=True, nullable=False, index=True)
    is_available = db.Column(db.Boolean, default=True, nullable=False, index=True)
    is_bestseller = db.Column(db.Boolean, default=False, nullable=False)
    customization_options = db.Column(db.JSON, nullable=True)
    order_count = db.Column(db.Integer, default=0, nullable=False)

    restaurant = db.relationship("Restaurant", back_populates="menu_items")
    category = db.relationship(
        "Category", foreign_keys=[category_id], back_populates="menu_items"
    )
    global_category = db.relationship(
        "Category", foreign_keys=[global_category_id], back_populates="global_menu_items"
    )
    addons = db.relationship(
        "MenuAddon", back_populates="menu_item", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def effective_price(self) -> Decimal:
        if self.discount_price is not None and self.discount_price > Decimal("0.00") and self.discount_price < self.price:
            return self.discount_price
        return self.price

    @property
    def has_discount(self) -> bool:
        return (
            self.discount_price is not None
            and Decimal("0.00") < self.discount_price < self.price
        )

    @property
    def discount_percent(self) -> int:
        if not self.has_discount or self.price <= Decimal("0.00"):
            return 0
        pct = ((self.price - self.discount_price) / self.price) * Decimal("100")
        return int(pct.quantize(Decimal("1")))

    def __repr__(self) -> str:
        return f"<MenuItem {self.name} (₹{self.effective_price})>"


class MenuAddon(TimestampMixin, db.Model):
    __tablename__ = "menu_addons"
    __table_args__ = ({"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},)

    id = db.Column(db.Integer, primary_key=True)
    menu_item_id = db.Column(
        db.Integer, db.ForeignKey("menu_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    is_veg = db.Column(db.Boolean, default=True, nullable=False)
    is_available = db.Column(db.Boolean, default=True, nullable=False)

    menu_item = db.relationship("MenuItem", back_populates="addons")

    def __repr__(self) -> str:
        return f"<MenuAddon {self.name} (+₹{self.price})>"


class Cart(TimestampMixin, db.Model):
    __tablename__ = "carts"
    __table_args__ = ({"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="SET NULL"), nullable=True
    )
    coupon_id = db.Column(
        db.Integer, db.ForeignKey("coupons.id", ondelete="SET NULL"), nullable=True
    )
    special_instructions = db.Column(db.Text, nullable=True)

    user = db.relationship("User", back_populates="cart")
    restaurant = db.relationship("Restaurant")
    coupon = db.relationship("Coupon")
    items = db.relationship(
        "CartItem", back_populates="cart", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def total_quantity(self) -> int:
        return sum(
            max(0, int(item.quantity or 0))
            for item in self.items
            if item.menu_item and item.menu_item.is_available
        )

    def __repr__(self) -> str:
        return f"<Cart user={self.user_id} items={len(self.items)}>"


class CartItem(TimestampMixin, db.Model):
    __tablename__ = "cart_items"
    __table_args__ = ({"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},)

    id = db.Column(db.Integer, primary_key=True)
    cart_id = db.Column(
        db.Integer, db.ForeignKey("carts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    menu_item_id = db.Column(
        db.Integer, db.ForeignKey("menu_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity = db.Column(db.Integer, default=1, nullable=False)
    selected_customization = db.Column(db.String(255), nullable=True)
    special_instructions = db.Column(db.Text, nullable=True)

    cart = db.relationship("Cart", back_populates="items")
    menu_item = db.relationship("MenuItem")
    addons = db.relationship(
        "CartItemAddon", back_populates="cart_item", cascade="all, delete-orphan", lazy="selectin"
    )

    def line_unit_price(self) -> Decimal:
        base = self.menu_item.effective_price if self.menu_item else Decimal("0.00")
        addon_total = sum(
            (a.addon.price for a in self.addons if a.addon and a.addon.is_available),
            Decimal("0.00"),
        )
        return (base + addon_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def line_total(self) -> Decimal:
        qty = max(0, int(self.quantity or 0))
        return (self.line_unit_price() * Decimal(qty)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class CartItemAddon(TimestampMixin, db.Model):
    __tablename__ = "cart_item_addons"
    __table_args__ = (
        UniqueConstraint("cart_item_id", "addon_id", name="uq_cart_item_addon"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    cart_item_id = db.Column(
        db.Integer, db.ForeignKey("cart_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    addon_id = db.Column(
        db.Integer, db.ForeignKey("menu_addons.id", ondelete="CASCADE"), nullable=False, index=True
    )

    cart_item = db.relationship("CartItem", back_populates="addons")
    addon = db.relationship("MenuAddon")


class DeliveryPartner(TimestampMixin, db.Model):
    __tablename__ = "delivery_partners"
    __table_args__ = (
        Index("ix_delivery_online_avail", "is_online", "is_available"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    vehicle_type = db.Column(db.String(50), default="Motorcycle", nullable=False)
    vehicle_number = db.Column(db.String(40), nullable=False)
    license_number = db.Column(db.String(60), nullable=False)
    city = db.Column(db.String(80), default="Chennai", nullable=False, index=True)
    is_online = db.Column(db.Boolean, default=False, nullable=False)
    is_available = db.Column(db.Boolean, default=True, nullable=False)
    average_rating = db.Column(db.Numeric(3, 2), default=Decimal("4.80"), nullable=False)
    rating_count = db.Column(db.Integer, default=0, nullable=False)
    total_deliveries = db.Column(db.Integer, default=0, nullable=False)
    total_earnings = db.Column(db.Numeric(12, 2), default=Decimal("0.00"), nullable=False)

    user = db.relationship("User", back_populates="delivery_profile")

    def __repr__(self) -> str:
        return f"<DeliveryPartner user={self.user_id} online={self.is_online}>"


class Order(TimestampMixin, db.Model):
    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_customer_status", "customer_id", "status"),
        Index("ix_orders_restaurant_status", "restaurant_id", "status"),
        Index("ix_orders_partner_status", "delivery_partner_id", "status"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    customer_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    delivery_partner_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    coupon_id = db.Column(
        db.Integer, db.ForeignKey("coupons.id", ondelete="SET NULL"), nullable=True
    )

    status = db.Column(
        db.Enum(*ORDER_STATUSES, name="order_statuses"),
        default="Pending",
        nullable=False,
        index=True,
    )
    payment_method = db.Column(
        db.Enum("cod", "razorpay", name="payment_methods"),
        nullable=False,
    )
    payment_status = db.Column(
        db.Enum("pending", "paid", "failed", "refunded", name="order_payment_statuses"),
        default="pending",
        nullable=False,
        index=True,
    )

    # Monetary snapshots (Numeric / Decimal)
    subtotal = db.Column(db.Numeric(10, 2), nullable=False)
    discount_amount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    delivery_fee = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    tax_amount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    platform_fee = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)
    delivery_partner_earning = db.Column(db.Numeric(10, 2), default=Decimal("35.00"), nullable=False)
    coupon_code_snapshot = db.Column(db.String(40), nullable=True)

    # Delivery address snapshot
    delivery_recipient_name = db.Column(db.String(120), nullable=False)
    delivery_phone = db.Column(db.String(20), nullable=False)
    delivery_address_snapshot = db.Column(db.Text, nullable=False)
    delivery_city = db.Column(db.String(80), nullable=False)
    delivery_postal_code = db.Column(db.String(20), nullable=False)
    delivery_instructions = db.Column(db.Text, nullable=True)
    cancellation_reason = db.Column(db.Text, nullable=True)

    estimated_delivery_at = db.Column(db.DateTime, nullable=True)
    accepted_at = db.Column(db.DateTime, nullable=True)
    picked_up_at = db.Column(db.DateTime, nullable=True)
    delivered_at = db.Column(db.DateTime, nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)

    # Explicit foreign_keys to resolve dual FK to users.id
    customer = db.relationship(
        "User", foreign_keys=[customer_id], back_populates="customer_orders"
    )
    delivery_partner = db.relationship(
        "User", foreign_keys=[delivery_partner_id], back_populates="delivery_orders"
    )
    restaurant = db.relationship("Restaurant", back_populates="orders")
    coupon = db.relationship("Coupon")

    items = db.relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )
    status_history = db.relationship(
        "OrderStatusHistory",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusHistory.created_at.asc()",
        lazy="selectin",
    )
    payment = db.relationship(
        "Payment", back_populates="order", uselist=False, cascade="all, delete-orphan"
    )
    review = db.relationship(
        "Review", back_populates="order", uselist=False, cascade="all, delete-orphan"
    )

    @property
    def can_customer_cancel(self) -> bool:
        return self.status in {"Pending", "Confirmed"}

    def __repr__(self) -> str:
        return f"<Order {self.order_number} [{self.status}]>"


class OrderItem(TimestampMixin, db.Model):
    __tablename__ = "order_items"
    __table_args__ = ({"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},)

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    menu_item_id = db.Column(
        db.Integer, db.ForeignKey("menu_items.id", ondelete="SET NULL"), nullable=True
    )
    item_name_snapshot = db.Column(db.String(150), nullable=False)
    unit_price_snapshot = db.Column(db.Numeric(10, 2), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    total_price = db.Column(db.Numeric(10, 2), nullable=False)
    selected_customization = db.Column(db.String(255), nullable=True)
    special_instructions = db.Column(db.Text, nullable=True)
    is_veg_snapshot = db.Column(db.Boolean, default=True, nullable=False)

    order = db.relationship("Order", back_populates="items")
    menu_item = db.relationship("MenuItem")
    addons = db.relationship(
        "OrderItemAddon", back_populates="order_item", cascade="all, delete-orphan", lazy="selectin"
    )


class OrderItemAddon(TimestampMixin, db.Model):
    __tablename__ = "order_item_addons"
    __table_args__ = ({"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},)

    id = db.Column(db.Integer, primary_key=True)
    order_item_id = db.Column(
        db.Integer, db.ForeignKey("order_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    addon_id = db.Column(
        db.Integer, db.ForeignKey("menu_addons.id", ondelete="SET NULL"), nullable=True
    )
    addon_name_snapshot = db.Column(db.String(100), nullable=False)
    addon_price_snapshot = db.Column(db.Numeric(10, 2), nullable=False)

    order_item = db.relationship("OrderItem", back_populates="addons")


class OrderStatusHistory(TimestampMixin, db.Model):
    __tablename__ = "order_status_history"
    __table_args__ = ({"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},)

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    old_status = db.Column(db.String(40), nullable=True)
    new_status = db.Column(db.String(40), nullable=False)
    changed_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes = db.Column(db.String(255), nullable=True)

    order = db.relationship("Order", back_populates="status_history")
    changed_by = db.relationship("User")


class Payment(TimestampMixin, db.Model):
    __tablename__ = "payments"
    __table_args__ = ({"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},)

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payment_method = db.Column(db.Enum("cod", "razorpay", name="pay_methods"), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    currency = db.Column(db.String(10), default="INR", nullable=False)
    status = db.Column(
        db.Enum(
            "created",
            "pending",
            "captured",
            "failed",
            "refunded",
            "cod_pending",
            "cod_collected",
            name="payment_statuses",
        ),
        default="created",
        nullable=False,
        index=True,
    )
    razorpay_order_id = db.Column(db.String(100), unique=True, nullable=True, index=True)
    razorpay_payment_id = db.Column(db.String(100), unique=True, nullable=True, index=True)
    razorpay_signature = db.Column(db.String(255), nullable=True)
    failure_reason = db.Column(db.String(255), nullable=True)
    raw_response = db.Column(db.JSON, nullable=True)
    paid_at = db.Column(db.DateTime, nullable=True)

    order = db.relationship("Order", back_populates="payment")
    user = db.relationship("User", back_populates="payments")


class Review(TimestampMixin, db.Model):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("restaurant_rating >= 1 AND restaurant_rating <= 5", name="ck_rest_rating_range"),
        CheckConstraint(
            "delivery_rating IS NULL OR (delivery_rating >= 1 AND delivery_rating <= 5)",
            name="ck_deliv_rating_range",
        ),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    customer_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    delivery_partner_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    restaurant_rating = db.Column(db.Integer, nullable=False)
    delivery_rating = db.Column(db.Integer, nullable=True)
    comment = db.Column(db.Text, nullable=True)
    is_approved = db.Column(db.Boolean, default=True, nullable=False)
    is_flagged = db.Column(db.Boolean, default=False, nullable=False)
    moderation_notes = db.Column(db.String(255), nullable=True)

    order = db.relationship("Order", back_populates="review")
    customer = db.relationship(
        "User", foreign_keys=[customer_id], back_populates="reviews_written"
    )
    delivery_partner = db.relationship(
        "User", foreign_keys=[delivery_partner_id], back_populates="delivery_reviews"
    )
    restaurant = db.relationship("Restaurant", back_populates="reviews")


class Favorite(TimestampMixin, db.Model):
    __tablename__ = "favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "restaurant_id", name="uq_fav_user_restaurant"),
        UniqueConstraint("user_id", "menu_item_id", name="uq_fav_user_menuitem"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=True, index=True
    )
    menu_item_id = db.Column(
        db.Integer, db.ForeignKey("menu_items.id", ondelete="CASCADE"), nullable=True, index=True
    )

    user = db.relationship("User", back_populates="favorites")
    restaurant = db.relationship("Restaurant")
    menu_item = db.relationship("MenuItem")


class Coupon(TimestampMixin, db.Model):
    __tablename__ = "coupons"
    __table_args__ = ({"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},)

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    discount_type = db.Column(
        db.Enum("percentage", "flat", name="coupon_discount_types"),
        default="percentage",
        nullable=False,
    )
    discount_value = db.Column(db.Numeric(10, 2), nullable=False)
    max_discount_amount = db.Column(db.Numeric(10, 2), nullable=True)
    min_order_amount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=True, index=True
    )
    usage_limit = db.Column(db.Integer, nullable=True)
    per_user_limit = db.Column(db.Integer, default=3, nullable=False)
    used_count = db.Column(db.Integer, default=0, nullable=False)
    valid_from = db.Column(db.DateTime, default=utc_now_naive, nullable=False)
    valid_until = db.Column(db.DateTime, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False, index=True)

    restaurant = db.relationship("Restaurant", back_populates="coupons")
    usages = db.relationship("CouponUsage", back_populates="coupon", cascade="all, delete-orphan")

    def calculate_discount(self, subtotal: Decimal) -> Decimal:
        if subtotal < self.min_order_amount:
            return Decimal("0.00")
        if self.discount_type == "flat":
            discount = self.discount_value
        else:
            discount = (subtotal * self.discount_value / Decimal("100")).quantize(Decimal("0.01"))
            if self.max_discount_amount is not None and discount > self.max_discount_amount:
                discount = self.max_discount_amount
        return min(discount, subtotal)


class CouponUsage(TimestampMixin, db.Model):
    __tablename__ = "coupon_usage"
    __table_args__ = (
        Index("ix_coupon_usage_coupon_user", "coupon_id", "user_id"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    coupon_id = db.Column(
        db.Integer, db.ForeignKey("coupons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id = db.Column(
        db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    discount_applied = db.Column(db.Numeric(10, 2), nullable=False)

    coupon = db.relationship("Coupon", back_populates="usages")
    user = db.relationship("User")
    order = db.relationship("Order")


class Notification(TimestampMixin, db.Model):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_read", "user_id", "is_read"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(40), default="info", nullable=False)
    link_url = db.Column(db.String(255), nullable=True)
    is_read = db.Column(db.Boolean, default=False, nullable=False)

    user = db.relationship("User", back_populates="notifications")


class AuditLog(TimestampMixin, db.Model):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_entity", "entity_type", "entity_id"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action = db.Column(db.String(100), nullable=False, index=True)
    entity_type = db.Column(db.String(60), nullable=False)
    entity_id = db.Column(db.Integer, nullable=True)
    details = db.Column(db.JSON, nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)

    actor = db.relationship("User")
