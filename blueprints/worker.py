"""Worker: production queue, status updates."""
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from db import query, execute
from auth_utils import role_required, current_user
from queue_utils import queue_snapshot

bp = Blueprint("worker", __name__)


@bp.route("/")
@role_required("worker")
def dashboard():
    return render_template("worker/dashboard.html", queue=queue_snapshot())


@bp.route("/order/<int:oid>")
@role_required("worker")
def order_detail(oid):
    o = query(
        """SELECT o.*, u.full_name AS customer_name, u.phone AS customer_phone,
                  s.name AS service_name, s.print_method
           FROM orders o
           JOIN users u ON u.id = o.customer_id
           JOIN services s ON s.id = o.service_id
           WHERE o.id = %s""",
        (oid,), one=True,
    )
    if not o:
        abort(404)
    # Workers see only queue/in-progress/completed orders
    if o["status"] not in ("in_queue", "in_progress", "completed"):
        abort(403)
    history = query(
        "SELECT * FROM order_status_history WHERE order_id=%s ORDER BY changed_at",
        (oid,),
    )
    return render_template("worker/order_detail.html", order=o, history=history)


@bp.route("/order/<int:oid>/start", methods=["POST"])
@role_required("worker")
def start(oid):
    me = current_user()
    res = execute(
        """UPDATE orders SET status='in_progress', assigned_worker_id=%s
           WHERE id=%s AND status='in_queue' RETURNING id""",
        (me["id"], oid),
    )
    if not res:
        flash("Order is not in queue.", "warning")
    else:
        execute(
            """INSERT INTO order_status_history (order_id, from_status, to_status, changed_by)
               VALUES (%s,'in_queue','in_progress',%s)""",
            (oid, me["id"]),
        )
        flash(f"Started order #{oid}.", "success")
    return redirect(url_for("worker.dashboard"))


@bp.route("/order/<int:oid>/complete", methods=["POST"])
@role_required("worker")
def complete(oid):
    me = current_user()
    res = execute(
        """UPDATE orders SET status='completed', completed_at=NOW()
           WHERE id=%s AND status='in_progress' AND assigned_worker_id=%s
           RETURNING id""",
        (oid, me["id"]),
    )
    if not res:
        flash("Only the assigned worker can complete an in-progress order.", "warning")
    else:
        execute(
            """INSERT INTO order_status_history (order_id, from_status, to_status, changed_by)
               VALUES (%s,'in_progress','completed',%s)""",
            (oid, me["id"]),
        )
        flash(f"Order #{oid} completed.", "success")
    return redirect(url_for("worker.dashboard"))
