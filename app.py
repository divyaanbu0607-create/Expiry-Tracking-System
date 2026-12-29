import os
import secrets
from datetime import datetime

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

from config import Config, INSTANCE_DIR
from database import db


def create_app(test_config=None):
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    application = Flask(
        __name__,
        instance_path=str(INSTANCE_DIR),
        instance_relative_config=True,
    )
    application.config.from_object(Config)
    if test_config:
        application.config.update(test_config)
    db.init_app(application)

    from models import User
    from routes.auth import bp as auth_bp
    from routes.main import bp as main_bp
    from routes.products import bp as products_bp
    from routes.reports import bp as reports_bp

    application.register_blueprint(main_bp)
    application.register_blueprint(auth_bp)
    application.register_blueprint(products_bp)
    application.register_blueprint(reports_bp)

    @application.before_request
    def load_user_and_protect_forms():
        g.user = db.session.get(User, session.get("user_id")) if session.get("user_id") else None
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            submitted = request.form.get("csrf_token", "")
            if not submitted or not secrets.compare_digest(submitted, session["csrf_token"]):
                abort(400, description="Form expired or invalid. Reload the page and try again.")

    @application.context_processor
    def inject_template_values():
        return {
            "current_user": g.get("user"),
            "csrf_token": session.get("csrf_token", ""),
            "warning_days": g.user.warning_days if g.get("user") else application.config["EXPIRY_WARNING_DAYS"],
            "now_date": datetime.now(),
        }

    @application.errorhandler(404)
    def not_found(error):
        return render_template("error.html", code=404, message="We couldn't find that page or product."), 404

    @application.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, message=getattr(error, "description", "Invalid request.")), 400

    @application.cli.command("init-db")
    def init_db_command():
        with application.app_context():
            db.create_all()
        print("Database tables are ready.")

    with application.app_context():
        db.create_all()

    return application


app = create_app()


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=debug)
