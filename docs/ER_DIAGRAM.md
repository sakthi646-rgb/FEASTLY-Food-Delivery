# FEASTLY Database Architecture & ER Diagram

Database Engine: **MySQL 8.0** (`utf8mb4` / `utf8mb4_unicode_ci`)  
Total Tables: **21**

```mermaid
erDiagram
    users ||--o{ addresses : "has"
    users ||--o{ restaurants : "owns"
    users ||--o| carts : "has"
    users ||--o| delivery_partners : "profile"
    users ||--o{ orders : "places (customer_id)"
    users ||--o{ orders : "delivers (delivery_partner_id)"
    users ||--o{ reviews : "writes (customer_id)"
    users ||--o{ reviews : "rated_in (delivery_partner_id)"
    users ||--o{ favorites : "saves"
    users ||--o{ notifications : "receives"
    users ||--o{ audit_logs : "triggers"
    users ||--o{ payments : "initiates"
    users ||--o{ coupon_usage : "redeems"

    restaurants ||--o{ categories : "defines"
    restaurants ||--o{ menu_items : "serves"
    restaurants ||--o{ orders : "fulfills"
    restaurants ||--o{ reviews : "receives"
    restaurants ||--o{ coupons : "offers"

    categories ||--o{ menu_items : "groups"
    menu_items ||--o{ menu_addons : "supports"
    menu_items ||--o{ cart_items : "added_to"
    menu_items ||--o{ order_items : "ordered_as"

    carts ||--o{ cart_items : "contains"
    cart_items ||--o{ cart_item_addons : "includes"
    menu_addons ||--o{ cart_item_addons : "linked"

    orders ||--o{ order_items : "contains"
    orders ||--o{ order_status_history : "logs"
    orders ||--o| payments : "settled_by"
    orders ||--o| reviews : "reviewed_by"
    orders ||--o{ coupon_usage : "applies"
    order_items ||--o{ order_item_addons : "includes"
    coupons ||--o{ coupon_usage : "tracked_in"
```

## Key Design Highlights

1. **Dual Foreign Key Disambiguation**: `orders.customer_id` and `orders.delivery_partner_id` (as well as `reviews.customer_id` and `reviews.delivery_partner_id`) both reference `users.id` and use explicit SQLAlchemy `foreign_keys=[...]` declarations.
2. **Price & Address Snapshots**: `order_items` stores `item_name_snapshot`, `unit_price_snapshot`, and `is_veg_snapshot`; `orders` stores `delivery_address_snapshot`, `delivery_recipient_name`, and `delivery_phone` so historical invoices never mutate if menus or addresses are edited later.
3. **Monetary Precision**: All prices, taxes, delivery fees, discounts, and earnings use `DECIMAL(10, 2)` / `DECIMAL(12, 2)` paired with Python `Decimal`.
4. **Atomic Delivery Claiming**: Delivery partner acceptance uses a conditional `UPDATE orders SET delivery_partner_id = :partner WHERE id = :id AND status = 'Ready for Pickup' AND delivery_partner_id IS NULL`.
