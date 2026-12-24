import logging
import os
from logging.handlers import RotatingFileHandler

import click
from flask import Flask, jsonify, render_template, request, session
from flask_login import current_user

from config import config_by_name
from app.extensions import bcrypt, csrf, db, limiter, login_manager, migrate, socketio


def create_app(config_name: str | None = None) -> Flask:
    """Application factory for FEASTLY Food Delivery Platform."""
    if config_name is None:
        config_name = os.getenv("FLASK_CONFIG") or (
            "development" if os.getenv("FLASK_DEBUG", "False").lower() in ("true", "1") else "production"
        )

    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_by_name.get(config_name, config_by_name["default"]))

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    for sub in ("profiles", "restaurants", "foods"):
        os.makedirs(os.path.join(app.config["UPLOAD_FOLDER"], sub), exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)
    socketio.init_app(
        app,
        async_mode=app.config.get("SOCKETIO_ASYNC_MODE", "threading"),
        cors_allowed_origins=app.config.get("SOCKETIO_CORS_ALLOWED_ORIGINS", "*"),
    )

    # Import models and socket handlers so Flask-Migrate & SocketIO see them
    from app import models, sockets  # noqa: F401
    from app.routes import register_core_routes

    register_core_routes(app)

    # Register blueprints
    from app.admin import admin_bp
    from app.auth import auth_bp
    from app.customer import customer_bp
    from app.delivery import delivery_bp
    from app.payments import payments_bp
    from app.restaurant import restaurant_bp

    app.register_blueprint(customer_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(restaurant_bp)
    app.register_blueprint(delivery_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(payments_bp)

    _register_context_processors(app)
    _register_error_handlers(app)
    _register_cli_commands(app)
    _configure_logging(app)

    return app


def _register_context_processors(app: Flask) -> None:
    from app.models import Cart, Notification
    from app.utils.timezone import now_ist

    @app.context_processor
    def inject_globals():
        cart_count = 0
        unread_notifications = 0
        if current_user.is_authenticated:
            cart = Cart.query.filter_by(user_id=current_user.id).first()
            if cart:
                cart_count = cart.total_quantity
            unread_notifications = Notification.query.filter_by(
                user_id=current_user.id, is_read=False
            ).count()
        return {
            "cart_count": cart_count,
            "unread_notifications": unread_notifications,
            "delivery_location": session.get("delivery_location", "Chennai, T. Nagar"),
            "now_ist": now_ist,
            "APP_NAME": "FEASTLY",
            "APP_TAGLINE": "Cravings Delivered.",
            "APP_DEVELOPER": "Sakthi",
            "APP_STUDENT_CODE": "DAS017192",
        }


def _register_error_handlers(app: Flask) -> None:
    error_messages = {
        400: ("Bad Request", "The request could not be understood. Please verify your inputs."),
        403: ("Access Denied", "You do not have permission to view this page."),
        404: ("Page Not Found", "The page or dish you are looking for doesn't exist."),
        405: ("Method Not Allowed", "This action is not allowed on the requested endpoint."),
        429: ("Too Many Requests", "You have made too many requests. Please wait a moment and try again."),
        500: ("Server Error", "Something went wrong on our kitchen servers. Please try again shortly."),
    }

    for code, (title, msg) in error_messages.items():
        def make_handler(err_code, err_title, err_msg):
            def handler(error):
                if err_code == 500:
                    db.session.rollback()
                if request.is_json or request.path.startswith("/api/"):
                    return jsonify({"success": False, "error": err_msg, "code": err_code}), err_code
                return (
                    render_template(
                        f"errors/{err_code}.html",
                        error_code=err_code,
                        error_title=err_title,
                        error_message=err_msg,
                    ),
                    err_code,
                )
            return handler

        app.register_error_handler(code, make_handler(code, title, msg))


def _register_cli_commands(app: Flask) -> None:
    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--full-name", prompt="Full name", default="FEASTLY Administrator")
    @click.option("--phone", prompt=True, default="9876543210")
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin(username: str, email: str, full_name: str, phone: str, password: str):
        """Protected CLI command to create an Administrator account."""
        from app.models import User

        email = email.strip().lower()
        username = username.strip().lower()
        if User.query.filter((User.email == email) | (User.username == username)).first():
            click.echo("Error: User with that email or username already exists.")
            raise SystemExit(1)
        admin = User(
            username=username,
            email=email,
            full_name=full_name.strip(),
            phone=phone.strip(),
            role="admin",
            is_active=True,
            is_approved=True,
            email_verified=True,
        )
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Administrator '{username}' created successfully.")

    @app.cli.command("seed-db")
    def seed_db_command():
        """Seed sample data into the database idempotently."""
        from database.seed import run_seed

        run_seed()
        click.echo("Sample data seeded successfully.")


def _configure_logging(app: Flask) -> None:
    if app.testing:
        return
    log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
    os.makedirs(log_dir, exist_ok=True)
    handler = RotatingFileHandler(
        os.path.join(log_dir, "feastly.log"), maxBytes=2_000_000, backupCount=5, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("[%(asctime)s] %(levelname)s in %(module)s: %(message)s")
    )
    handler.setLevel(logging.INFO)
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
