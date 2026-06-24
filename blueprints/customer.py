"""Customer: place orders, upload design, submit M-Pesa code, track ETA."""
import os
import secrets
from werkzeug.utils import secure_filename
from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, current_app, abort)
from db import query, execute
from auth_utils import role_required, current_user
from queue_utils import eta_for_order

bp = Blueprint("customer", __name__)

ALLOWED_DESIGN_EXT = {"png", "jpg", "jpeg", "pdf", "svg", "ai"}


def _ext_ok(name):
    return "." in name and name.rsplit(".", 1)[1].lower() in ALLOWED_DESIGN_EXT


@bp.route("/")
@role_required("customer")
def dashboard():
    me = current_user()
    orders = query(
        """SELECT o.*, s.name AS service_name, s.print_method
           FROM orders o JOIN services s ON s.id = o.service_id
           WHERE o.customer_id = %s ORDER BY o.created_at DESC""",
        (me["id"],),
    )
    return render_template("customer/dashboard.html", orders=orders)


@bp.route("/order/new", methods=["GET", "POST"])
@role_required("customer")
def new_order():
    me = current_user()
    services = query("SELECT * FROM services WHERE is_active=TRUE ORDER BY category, name")
    if request.method == "POST":
        sid = int(request.form["service_id"])
        ptype = request.form["pricing_type"]
        qty = max(1, int(request.form.get("quantity", 1)))
        notes = request.form.get("notes", "").strip()
        svc = query("SELECT * FROM services WHERE id=%s AND is_active=TRUE",
                    (sid,), one=True)
        if not svc or ptype not in ("full_service", "printing_only"):
            flash("Invalid service / pricing.", "danger")
            return redirect(url_for("customer.new_order"))
        unit = svc["price_full_service"] if ptype == "full_service" else svc["price_printing_only"]
        total = unit * qty
        est_min = svc["base_minutes_per_item"] * qty

        design_name = None
        f = request.files.get("design_file")
        if f and f.filename:
            if not _ext_ok(f.filename):
                flash("Design must be PNG/JPG/PDF/SVG/AI.", "danger")
                return redirect(url_for("customer.new_order"))
            design_name = f"{secrets.token_hex(8)}_{secure_filename(f.filename)}"
            f.save(os.path.join(current_app.config["UPLOAD_FOLDER"], design_name))

        row = execute(
            """INSERT INTO orders
               (customer_id, service_id, pricing_type, quantity, notes, design_file,
                unit_price, total_price, estimated_minutes, status)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'awaiting_payment')
               RETURNING id""",
            (me["id"], sid, ptype, qty, notes, design_name,
             unit, total, est_min),
        )
        flash("Order created. Pay via M-Pesa and submit your confirmation code.",
              "success")
        return redirect(url_for("customer.order_detail", oid=row["id"]))
    return render_template("customer/new_order.html", services=services)


@bp.route("/order/<int:oid>")
@role_required("customer")
def order_detail(oid):
    me = current_user()
    o = query(
        """SELECT o.*, s.name AS service_name, s.print_method,
                  w.full_name AS worker_name
           FROM orders o JOIN services s ON s.id = o.service_id
           LEFT JOIN users w ON w.id = o.assigned_worker_id
           WHERE o.id=%s AND o.customer_id=%s""",
        (oid, me["id"]), one=True,
    )
    if not o:
        abort(404)
    eta = eta_for_order(oid)
    return render_template("customer/order_detail.html", order=o, eta=eta)


@bp.route("/order/<int:oid>/pay", methods=["POST"])
@role_required("customer")
def submit_mpesa(oid):
    me = current_user()
    code = request.form.get("mpesa_code", "").strip().upper()
    mpesa_no = request.form.get("mpesa_number", "").strip() or me["phone"]
    if len(code) < 8:
        flash("Enter the full M-Pesa confirmation code.", "danger")
        return redirect(url_for("customer.order_detail", oid=oid))
    res = execute(
        """UPDATE orders
           SET mpesa_code=%s, mpesa_number=%s,
               mpesa_submitted_at=NOW(), status='payment_submitted'
           WHERE id=%s AND customer_id=%s AND status='awaiting_payment'
           RETURNING id""",
        (code, mpesa_no, oid, me["id"]),
    )
    if not res:
        flash("Order is not awaiting payment.", "warning")
    else:
        execute(
            """INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, note)
               VALUES (%s,'awaiting_payment','payment_submitted',%s,'Customer submitted M-Pesa code')""",
            (oid, me["id"]),
        )
        flash("Payment submitted. Awaiting business approval.", "info")
    return redirect(url_for("customer.order_detail", oid=oid))


@bp.route("/order/<int:oid>/cancel", methods=["POST"])
@role_required("customer")
def cancel(oid):
    me = current_user()
    execute(
        """UPDATE orders SET status='cancelled'
           WHERE id=%s AND customer_id=%s
                 AND status IN ('awaiting_payment','payment_submitted')""",
        (oid, me["id"]),
    )
    flash("Order cancelled.", "info")
    return redirect(url_for("customer.dashboard"))
