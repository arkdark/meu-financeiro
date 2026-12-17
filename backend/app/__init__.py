from __future__ import annotations

import os
from flask import Flask, jsonify
from dotenv import load_dotenv

from .config import Config
from .extensions import db, migrate, login_manager


def create_app(config_class: type[Config] = Config) -> Flask:
    load_dotenv()
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)

    from . import models  # noqa: F401

    from .api.auth import bp as auth_bp
    from .api.users import bp as users_bp
    from .api.caixa_accounts import bp as caixa_accounts_bp
    from .api.movements import bp as movements_bp
    from .api.dashboard import bp as dashboard_bp
    from .api.preferences import bp as preferences_bp
    from .api.reports import bp as reports_bp
    from .api.ai import bp as ai_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(users_bp, url_prefix="/api/users")
    app.register_blueprint(caixa_accounts_bp, url_prefix="/api/caixa-accounts")
    app.register_blueprint(movements_bp, url_prefix="/api/movements")
    app.register_blueprint(dashboard_bp, url_prefix="/api/dashboard")
    app.register_blueprint(preferences_bp, url_prefix="/api")
    app.register_blueprint(reports_bp, url_prefix="/api/reports")
    app.register_blueprint(ai_bp, url_prefix="/api/ai")

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @login_manager.unauthorized_handler
    def unauthorized():
        return jsonify({"error": "Não autenticado."}), 401

    register_cli(app)
    return app


def register_cli(app: Flask) -> None:
    @app.cli.command("seed-admin")
    def seed_admin():
        """Cria o usuário admin inicial a partir do .env (ADMIN_*)."""
        from .models import User

        username = os.getenv("ADMIN_USERNAME", "admin").strip()
        password = os.getenv("ADMIN_PASSWORD", "").strip()
        name = os.getenv("ADMIN_NAME", "Administrador").strip() or "Administrador"
        if not password:
            raise SystemExit("Defina ADMIN_PASSWORD no ambiente/.env para criar o admin.")

        existing = User.query.filter_by(username=username).first()
        if existing:
            print(f"Admin '{username}' já existe (id={existing.id}). Nada a fazer.")
            return
        user = User(name=name, username=username, is_admin=True, active=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        print(f"Admin '{username}' criado (id={user.id}).")
