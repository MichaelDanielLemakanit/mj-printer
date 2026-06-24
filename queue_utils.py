"""FIFO queue + ETA calculation."""
from db import query


def queue_snapshot():
    """All active queue orders ordered FIFO by approval time."""
    return query(
        """
        SELECT o.*, u.full_name AS customer_name, s.name AS service_name,
               s.print_method, w.full_name AS worker_name
        FROM orders o
        JOIN users u ON u.id = o.customer_id
        JOIN services s ON s.id = o.service_id
        LEFT JOIN users w ON w.id = o.assigned_worker_id
        WHERE o.status IN ('in_queue','in_progress')
        ORDER BY
          CASE o.status WHEN 'in_progress' THEN 0 ELSE 1 END,
          o.approved_at ASC NULLS LAST, o.id ASC
        """
    )


def eta_for_order(order_id):
    """
    Returns dict {position, minutes_ahead, total_minutes, status}.
    minutes_ahead = sum of estimated_minutes of all orders ahead (incl. in-progress).
    total_minutes = minutes_ahead + this order's own estimated_minutes.
    """
    order = query("SELECT * FROM orders WHERE id = %s", (order_id,), one=True)
    if not order:
        return None
    if order["status"] in ("completed", "cancelled", "rejected"):
        return {"position": 0, "minutes_ahead": 0, "total_minutes": 0,
                "status": order["status"]}
    if order["status"] in ("awaiting_payment", "payment_submitted"):
        return {"position": None, "minutes_ahead": None, "total_minutes": None,
                "status": order["status"]}

    snap = queue_snapshot()
    minutes_ahead = 0
    position = 0
    for i, o in enumerate(snap, start=1):
        if o["id"] == order_id:
            position = i
            break
        minutes_ahead += o["estimated_minutes"] or 0

    return {
        "position": position,
        "minutes_ahead": minutes_ahead,
        "total_minutes": minutes_ahead + (order["estimated_minutes"] or 0),
        "status": order["status"],
    }
