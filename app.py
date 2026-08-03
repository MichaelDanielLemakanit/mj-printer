"""PrintShop — Flask entry point."""
import os
from dotenv import load_dotenv
from flask import Flask, redirect, url_for, jsonify, render_template
from flask_wtf.csrf import CSRFProtect

from db import close_db
from auth_utils import current_user, login_required
from queue_utils import eta_for_order

load_dotenv()


def create_app():
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-secret-change-me"),
        DATABASE_URL=os.environ.get("DATABASE_URL",
                                    "postgresql://postgres:postgres@localhost:5432/printshop"),
        UPLOAD_FOLDER=os.environ.get("UPLOAD_FOLDER", "static/uploads"),
        MAX_CONTENT_LENGTH=int(os.environ.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024)),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    CSRFProtect(app)
    app.teardown_appcontext(close_db)

    # Blueprints
    from blueprints.auth import bp as auth_bp
    from blueprints.owner import bp as owner_bp
    from blueprints.worker import bp as worker_bp
    from blueprints.customer import bp as customer_bp
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(owner_bp, url_prefix="/owner")
    app.register_blueprint(worker_bp, url_prefix="/worker")
    app.register_blueprint(customer_bp, url_prefix="/customer")

    @app.context_processor
    def inject_user():
        return {"user": current_user()}

    @app.route("/")
    def index():
        u = current_user()
        if not u:
            return render_template("landing.html")
        return redirect(url_for(f"{u['role']}.dashboard"))

    # Live ETA polling endpoint (used by customer order page)
    @app.route("/api/queue/eta/<int:order_id>")
    @login_required
    def api_eta(order_id):
        u = current_user()
        from db import query
        order = query("SELECT customer_id FROM orders WHERE id = %s",
                      (order_id,), one=True)
        if not order:
            return jsonify({"error": "not found"}), 404
        if u["role"] == "customer" and order["customer_id"] != u["id"]:
            return jsonify({"error": "forbidden"}), 403
        eta = eta_for_order(order_id)
        return jsonify(eta or {"error": "not found"})

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("shared/403.html"), 403

    @app.errorhandler(404)
    def notfound(e):
        return render_template("shared/404.html"), 404

    return app


app = create_app()

# if __name__ == "__main__":
#     app.run(debug=True)
app = app

