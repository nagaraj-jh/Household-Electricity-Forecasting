from pathlib import Path
import click
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from config import Config
from database import check_db_connection, db, init_db
from routes.analytics import analytics_bp
from routes.dashboard import dashboard_bp
from routes.forecasting import forecasting_bp
from services.db_sync import sync_all_to_postgres

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app(config_class=Config):
    """Create and configure the Flask application."""
    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR),
        static_url_path="",
    )
    app.config.from_object(config_class)

    CORS(
        app,
        resources={r"/api/*": {"origins": "*"}},
        methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    init_db(app)

    app.register_blueprint(dashboard_bp, url_prefix="/api")
    app.register_blueprint(analytics_bp, url_prefix="/api")
    app.register_blueprint(forecasting_bp, url_prefix="/api")

    @app.route("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.cli.command("db-check")
    def db_check_command():
        """Safely test PostgreSQL connectivity and verify ORM tables."""
        db.create_all()
        status = check_db_connection()
        print("Database status:", status)
        if not status.get("connected"):
            raise SystemExit(1)

    @app.cli.command("sync-db")
    @click.option("--horizon", default=24, type=int, help="Forecast horizon in hours to persist.")
    @click.option("--replace", is_flag=True, default=False, help="Replace existing PostgreSQL rows.")
    def sync_db_command(horizon: int, replace: bool):
        """Synchronize processed UCI dataset, model metrics, and predictions to PostgreSQL."""
        result = sync_all_to_postgres(app, horizon=horizon, replace=replace)
        print("Sync result:", result.get("status"))
        if result["status"] == "skipped":
            print("Reason:", result["reason"])
            print("Existing counts:", result["existing_counts"])
        else:
            print("Hourly rows inserted:", result["hourly_inserted"])
            print("Predictions inserted:", result["predictions_inserted"])

    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException):
        return jsonify({"status": "error", "error": exc.description, "code": exc.code}), exc.code

    @app.errorhandler(SQLAlchemyError)
    def handle_database_error(exc: SQLAlchemyError):
        db.session.rollback()
        return (
            jsonify(
                {
                    "status": "error",
                    "error": f"Database operation failed ({type(exc).__name__}).",
                }
            ),
            503,
        )

    @app.errorhandler(FileNotFoundError)
    def handle_file_not_found(exc: FileNotFoundError):
        return jsonify({"status": "error", "error": str(exc)}), 503

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception):
        db.session.rollback()
        return jsonify({"status": "error", "error": str(exc)}), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=app.config.get("DEBUG", False))
