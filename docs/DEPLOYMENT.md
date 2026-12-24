# FEASTLY Production Deployment Guide

## 1. Production Settings Checklist
Set the following environment variables in production (`.env` or hosting dashboard):
- `FLASK_CONFIG=production`
- `FLASK_DEBUG=False`
- `SECRET_KEY=<64-char random URL-safe secret>`
- `SESSION_COOKIE_SECURE=True` (when served over HTTPS)
- `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` (MySQL 8.0 with `utf8mb4`)
- `APP_TIMEZONE=Asia/Kolkata`
- `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` (optional for online payments)
- `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_USE_TLS=True` (optional for password reset emails)

---

## 2. Flask-SocketIO Compatibility & Polling Fallback
- **WebSocket-enabled Hosts (Railway, AWS EC2/ECS, Render)**:
  Use Gunicorn with `gthread` (compatible with Python 3.13 + `simple-websocket`):
  ```bash
  gunicorn --worker-class gthread --threads 4 --workers 1 --bind 0.0.0.0:$PORT wsgi:app
  ```
- **WSGI-only Hosts without WebSockets (e.g., PythonAnywhere Free/Shared WSGI)**:
  FEASTLY's order tracking page automatically falls back to HTTP polling against `/api/orders/<id>/status` every 10 seconds when Socket.IO WebSockets are blocked or unavailable, ensuring status updates continue seamlessly.

---

## 3. Deploying to PythonAnywhere
1. Upload the project directory (excluding `venv/`, `.env`, `__pycache__/`).
2. Create a Python 3.13 virtualenv (`mkvirtualenv feastly --python=/usr/bin/python3.13`) and install `requirements.txt`.
3. Provision a MySQL database on the PythonAnywhere **Databases** tab (`<username>$food_delivery_db`).
4. Create `.env` in your project root with PythonAnywhere's MySQL host/credentials.
5. Run migrations and seed data:
   ```bash
   flask db upgrade
   python database/seed.py
   flask create-admin
   ```
6. Configure the **Web** tab WSGI file to import `app` from `wsgi.py` and set Static Files URL `/static/` -> `<path>/app/static/`.

---

## 4. Deploying to Railway or AWS (EC2 / App Runner)
1. Provision a managed MySQL 8.0 database (AWS RDS MySQL or Railway MySQL plugin).
2. Set environment variables from `.env.example` in the service settings.
3. Ensure `Procfile` start command is active:
   `web: gunicorn --worker-class gthread --threads 4 --workers 1 --bind 0.0.0.0:$PORT wsgi:app`
4. Run one-off release tasks:
   `flask db upgrade && python database/seed.py && flask create-admin`
5. Configure the Razorpay webhook URL to `https://<your-domain>/payments/razorpay/webhook`.
