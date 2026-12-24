# FEASTLY — Cravings Delivered.

A production-ready, full-stack Food Delivery E-Commerce Web Application built with **Python 3.13, Flask 2.3, MySQL 8.0, Flask-SocketIO, Bootstrap 5, GSAP, and Chart.js**.

- **Developer**: Sakthi  
- **Student Code**: DAS017192  
- **Domain**: E-Commerce – Food Delivery  
- **Duration**: 7 Days  

---

## Features

1. **Midnight Black + Flame Orange + Golden Yellow UI/UX**
   - Glassmorphism sticky navigation bar, rounded restaurant cards, interactive modals, skeleton loading, toast notifications, and responsive mobile bottom navigation.
   - **Cinematic 3-Second Logo Intro**: Glowing orange particle canvas, custom SVG flame emblem, `FEASTLY` reveal, `"Cravings Delivered."` tagline, smooth zoom transition, Skip Intro button, sessionStorage once-per-session playback, and `prefers-reduced-motion` support.
2. **Four Role-Based Dashboards**
   - **Customer**: Browse 20+ restaurants, 12 food categories, 220+ dishes, search & multi-filter sorting, persistent cart with add-ons & customizations, coupons, Razorpay Test Mode & Cash on Delivery checkout, real-time order tracking, invoices, reorder, favorites, multiple delivery addresses, and ratings/reviews.
   - **Restaurant Owner**: Independent dashboard with Chart.js 7-day sales analytics, live availability toggle, profile & operating hours (including across-midnight kitchens in `Asia/Kolkata` timezone), menu & category CRUD with WebP image uploads, add-ons, order workflow (`Pending -> Confirmed -> Preparing -> Ready for Pickup`), earnings ledger, offers, and reviews.
   - **Delivery Partner**: Mobile-first portal with online/offline toggle, atomic race-condition-safe order claiming, pickup & customer details, delivery completion (`Out for Delivery -> Delivered`), COD settlement, daily/weekly earnings, and delivery ratings.
   - **Administrator**: Overview analytics (daily orders, monthly revenue, order status distribution, top dishes via Chart.js), partner approvals, restaurant & user activation/deactivation, order & payment monitoring, coupon management, review moderation, CSV report export, and system audit logs.
3. **Security & Architecture**
   - Flask application factory (`app/__init__.py`) and 6 modular Blueprints (`auth`, `customer`, `restaurant`, `delivery`, `admin`, `payments`).
   - Flask-Bcrypt password hashing, Flask-Login session protection, Flask-WTF CSRF protection, Flask-Limiter login rate limiting, parameterized SQLAlchemy queries, secure WebP upload sanitization, backend `Decimal` price validation, Razorpay HMAC signature & webhook verification, and custom error pages (`400`, `403`, `404`, `405`, `429`, `500`).

---

## Technology Stack

- **Backend**: Python 3.13, Flask 2.3.3, Flask-SQLAlchemy, Flask-Login, Flask-Bcrypt, Flask-WTF, Flask-Migrate, Flask-SocketIO, Flask-Limiter, python-dotenv, PyMySQL, cryptography, Razorpay SDK, Pillow
- **Database**: MySQL 8.0 (`utf8mb4` / `utf8mb4_unicode_ci`, 21 normalized tables)
- **Frontend**: HTML5, CSS3, Bootstrap 5.3, Bootstrap Icons, JavaScript ES6+, Jinja2, GSAP 3.12, Chart.js 4.4, Socket.IO Client 4.7
- **Testing**: pytest, pytest-flask

---

## Project Structure

```text
food_delivery_app/
├── app/
│   ├── __init__.py
│   ├── extensions.py
│   ├── models.py
│   ├── routes.py
│   ├── forms.py
│   ├── sockets.py
│   ├── auth/
│   ├── customer/
│   ├── restaurant/
│   ├── delivery/
│   ├── admin/
│   ├── payments/
│   ├── services/
│   ├── utils/
│   ├── templates/
│   └── static/
├── database/
│   ├── setup.sql
│   ├── schema.sql
│   └── seed.py
├── migrations/
├── tests/
├── scripts/
│   ├── fetch_food_images.py
│   └── setup_feastly.ps1
├── docs/
│   ├── ER_DIAGRAM.md
│   ├── DEPLOYMENT.md
│   └── image_inventory_report.md
├── config.py
├── run.py
├── wsgi.py
├── requirements.txt
├── .env.example
├── .gitignore
└── Procfile
```

---

## Prerequisites

- **Python 3.13+**
- **MySQL 8.0 Server** running on `localhost:3306`
- **MySQL Workbench 8.0** (optional GUI for running SQL scripts)
- **Windows PowerShell 5.1+**

---

## MySQL Workbench Setup

1. Open **MySQL Workbench 8.0** and connect to your local MySQL 8.0 server as `root`.
2. Open [database/setup.sql](database/setup.sql).
3. Replace `'CHANGE_ME_STRONG_PASSWORD'` with a strong password for `food_user`.
4. Execute the script to create:
   - `food_delivery_db` (`utf8mb4_unicode_ci`)
   - `food_delivery_test_db` (`utf8mb4_unicode_ci`)
   - `'food_user'@'localhost'` with privileges on both databases.

---

## Windows PowerShell Installation & Run Instructions

### Option A: Automated Setup Script
```powershell
cd D:\intern\food_delivery_app
.\scripts\setup_feastly.ps1
```

### Option B: Manual Step-by-Step Setup
```powershell
cd D:\intern\food_delivery_app
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set SECRET_KEY and DB_PASSWORD
```

Generate a secure `SECRET_KEY`:
```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Initialize & apply migrations:
```powershell
$env:FLASK_APP = "run.py"
.\venv\Scripts\flask.exe db upgrade
```

Seed sample data (20 restaurants, 12 categories, 220 menu items, 10 coupons, sample accounts & orders):
```powershell
.\venv\Scripts\python.exe database\seed.py
```

Create an Administrator account via protected CLI:
```powershell
.\venv\Scripts\flask.exe create-admin
```

Start the development server:
```powershell
.\venv\Scripts\python.exe run.py
```
Open `http://127.0.0.1:5000` in your browser.

---

## Demo Accounts

After running `database/seed.py` and `flask create-admin`:

| Role | Username | Email | Password |
|---|---|---|---|
| **Customer** | `arjun_customer` | `arjun@feastly.demo` | `Customer@123` |
| **Restaurant Owner** | `owner_spice` | `owner.spice@feastly.demo` | `Owner@123` |
| **Delivery Partner** | `ravi_rider` | `ravi.rider@feastly.demo` | `Rider@123` |
| **Administrator** | *(Created via `flask create-admin`)* | *(Your CLI input)* | *(Your CLI input)* |

---

## Payment & Email Configuration

- **Razorpay Test Mode**: Add `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` in `.env`. When absent, Cash on Delivery remains active and online payments are safely disabled.
- **Password Reset Email (SMTP)**: Configure `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, and `MAIL_USE_TLS=True` in `.env`.

---

## Running Automated Tests

Tests run against the isolated `food_delivery_test_db` database (never `food_delivery_db`):
```powershell
cd D:\intern\food_delivery_app
.\venv\Scripts\pytest.exe -v
```

---

## Screenshots

- Homepage & Cinematic Intro (`/` — Midnight Black + Flame Orange hero, 12 categories, trending dishes)
- Restaurant Discovery & Menu (`/restaurants`, `/restaurant/<slug>` — filters, customization modal)
- Live Order Tracking (`/orders/<id>/track` — 6-stage animated timeline with Socket.IO + polling fallback)
- Role Dashboards (`/restaurant/dashboard`, `/delivery/dashboard`, `/admin/dashboard`)

---

## Deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for PythonAnywhere, Railway, AWS, Production MySQL, and Gunicorn + HTTP polling fallback configuration.

---

## Troubleshooting

- **`Access denied for user 'food_user'@'localhost'`**: Verify `DB_PASSWORD` in `.env` matches the password set in `database/setup.sql`.
- **MySQL service stopped**: Run `Start-Service MySQL80` in an elevated PowerShell prompt.
- **WebSocket blocked by shared host**: Order tracking automatically falls back to `/api/orders/<id>/status` polling every 10 seconds.

---

## Future Enhancements

- Saved payment methods & wallet refunds
- Scheduled future meal pre-orders
- Multi-branch restaurant franchise management
- Progressive Web App (PWA) push notifications
