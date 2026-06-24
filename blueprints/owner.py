"""Business Owner: dashboard, services, staff, customers, ledger (M-Pesa approval)."""
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from db import query, execute
from auth_utils import role_required, current_user

bp = Blueprint("owner", __name__)


@bp.route("/")
@role_required("owner")
def dashboard():
    today_orders = query(
        """SELECT o.*, u.full_name AS customer_name, s.name AS service_name
           FROM orders o JOIN users u ON u.id = o.customer_id
           JOIN services s ON s.id = o.service_id
           WHERE o.created_at::date = CURRENT_DATE
           ORDER BY o.created_at DESC"""
    )
    stats = query(
        """SELECT
              COUNT(*) FILTER (WHERE status='payment_submitted')           AS pending_approval,
              COUNT(*) FILTER (WHERE status IN ('in_queue','in_progress')) AS active,
              COUNT(*) FILTER (WHERE status='completed'
                              AND completed_at::date = CURRENT_DATE)       AS completed_today,
              COALESCE(SUM(total_price) FILTER (
                  WHERE status='completed' AND completed_at::date = CURRENT_DATE
              ), 0) AS revenue_today
           FROM orders""",
        one=True,
    )
    return render_template("owner/dashboard.html",
                           today_orders=today_orders, stats=stats)


# ---------- Services / prices ----------
@bp.route("/services", methods=["GET", "POST"])
@role_required("owner")
def services():
    if request.method == "POST":
        execute(
            """INSERT INTO services
               (name, category, print_method, price_full_service,
                price_printing_only, base_minutes_per_item)
               VALUES (%s,%s,%s,%s,%s,%s)""",
            (request.form["name"], request.form["category"],
             request.form["print_method"],
             request.form["price_full_service"],
             request.form["price_printing_only"],
             int(request.form["base_minutes_per_item"])),
        )
        flash("Service added.", "success")
        return redirect(url_for("owner.services"))
    rows = query("SELECT * FROM services ORDER BY is_active DESC, name")
    return render_template("owner/services.html", services=rows)


@bp.route("/services/<int:sid>/edit", methods=["POST"])
@role_required("owner")
def edit_service(sid):
    execute(
        """UPDATE services SET name=%s, category=%s, print_method=%s,
              price_full_service=%s, price_printing_only=%s,
              base_minutes_per_item=%s, is_active=%s WHERE id=%s""",
        (request.form["name"], request.form["category"],
         request.form["print_method"],
         request.form["price_full_service"],
         request.form["price_printing_only"],
         int(request.form["base_minutes_per_item"]),
         bool(request.form.get("is_active")), sid),
    )
    flash("Service updated.", "success")
    return redirect(url_for("owner.services"))


# ---------- Staff ----------
@bp.route("/staff", methods=["GET", "POST"])
@role_required("owner")
def staff():
    me = current_user()
    if request.method == "POST":
        name = request.form["full_name"].strip()
        email = request.form["email"].strip().lower()
        phone = request.form["phone"].strip()
        pw = request.form["password"]
        if query("SELECT id FROM users WHERE email=%s OR phone=%s",
                 (email, phone), one=True):
            flash("Email or phone already used.", "danger")
        elif len(pw) < 8:
            flash("Password ≥ 8 chars.", "danger")
        else:
            execute(
                """INSERT INTO users
                   (role, full_name, email, phone, password_hash, created_by)
                   VALUES ('worker', %s,%s,%s,%s,%s)""",
                (name, email, phone, generate_password_hash(pw), me["id"]),
            )
            flash(f"Worker '{name}' created.", "success")
        return redirect(url_for("owner.staff"))
    workers = query(
        "SELECT id, full_name, email, phone, is_active, created_at "
        "FROM users WHERE role='worker' ORDER BY created_at DESC"
    )
    return render_template("owner/staff.html", workers=workers)


@bp.route("/staff/<int:wid>/toggle", methods=["POST"])
@role_required("owner")
def toggle_staff(wid):
    execute(
        "UPDATE users SET is_active = NOT is_active, session_token = NULL "
        "WHERE id = %s AND role='worker'",
        (wid,),
    )
    flash("Worker status updated.", "info")
    return redirect(url_for("owner.staff"))


# ---------- Customers ----------
@bp.route("/customers")
@role_required("owner")
def customers():
    rows = query(
        """SELECT u.id, u.full_name, u.email, u.phone, u.mpesa_number,
                  COUNT(o.id) AS orders_count,
                  COALESCE(SUM(o.total_price) FILTER (WHERE o.status='completed'), 0) AS spent
           FROM users u LEFT JOIN orders o ON o.customer_id = u.id
           WHERE u.role='customer'
           GROUP BY u.id ORDER BY u.created_at DESC"""
    )
    return render_template("owner/customers.html", customers=rows)


# ---------- Ledger / M-Pesa approvals ----------
@bp.route("/ledger")
@role_required("owner")
def ledger():
    pending = query(
        """SELECT o.*, u.full_name AS customer_name, u.mpesa_number AS customer_mpesa,
                  s.name AS service_name
           FROM orders o
           JOIN users u ON u.id = o.customer_id
           JOIN services s ON s.id = o.service_id
           WHERE o.status = 'payment_submitted'
           ORDER BY o.mpesa_submitted_at ASC"""
    )
    transactions = query(
        """SELECT o.id, o.total_price, o.status, o.mpesa_code, o.mpesa_number,
                  o.approved_at, o.completed_at, o.created_at,
                  u.full_name AS customer_name, s.name AS service_name
           FROM orders o
           JOIN users u ON u.id = o.customer_id
           JOIN services s ON s.id = o.service_id
           WHERE o.status IN ('in_queue','in_progress','completed','rejected')
           ORDER BY COALESCE(o.approved_at, o.created_at) DESC
           LIMIT 200"""
    )
    return render_template("owner/ledger.html",
                           pending=pending, transactions=transactions)


@bp.route("/ledger/<int:oid>/approve", methods=["POST"])
@role_required("owner")
def approve_payment(oid):
    me = current_user()
    o = query("SELECT status FROM orders WHERE id=%s", (oid,), one=True)
    if not o or o["status"] != "payment_submitted":
        flash("Order is not awaiting approval.", "warning")
        return redirect(url_for("owner.ledger"))
    execute(
        """UPDATE orders
           SET status='in_queue', approved_at=NOW(), approved_by=%s WHERE id=%s""",
        (me["id"], oid),
    )
    execute(
        """INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, note)
           VALUES (%s, 'payment_submitted', 'in_queue', %s, 'M-Pesa code approved')""",
        (oid, me["id"]),
    )
    flash(f"Order #{oid} approved and queued.", "success")
    return redirect(url_for("owner.ledger"))


@bp.route("/ledger/<int:oid>/reject", methods=["POST"])
@role_required("owner")
def reject_payment(oid):
    me = current_user()
    reason = request.form.get("reason", "Invalid M-Pesa code").strip()
    execute("UPDATE orders SET status='rejected' WHERE id=%s AND status='payment_submitted'",
            (oid,))
    execute(
        """INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, note)
           VALUES (%s, 'payment_submitted', 'rejected', %s, %s)""",
        (oid, me["id"], reason),
    )
    flash(f"Order #{oid} rejected.", "info")
    return redirect(url_for("owner.ledger"))
