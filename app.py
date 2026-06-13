from __future__ import annotations

from pathlib import Path

from flask import Flask

from database import db
from routes.availability_api import availability_bp
from routes.injury_api import injury_bp
from routes.page_routes import register_page_routes
from routes.performance_api import performance_bp
from routes.preview_api import preview_bp
from routes.recovery_api import recovery_bp
from routes.training_api import training_bp


FRONTEND_DIST_DIR = Path(__file__).resolve().parent / "frontend" / "dist"


def create_app() -> Flask:
    """Create and configure the Flask application."""

    db.init_db()
    db.run_migrations()

    app = Flask(__name__)
    app.secret_key = "dev-secret"

    register_page_routes(app, FRONTEND_DIST_DIR)
    app.register_blueprint(preview_bp)
    app.register_blueprint(recovery_bp)
    app.register_blueprint(availability_bp)
    app.register_blueprint(injury_bp)
    app.register_blueprint(training_bp)
    app.register_blueprint(performance_bp)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
