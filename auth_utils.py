"""Auth helpers: login_required, role_required, session-token check."""
import secrets
from functools import wraps
from flask import session, redirect, url_for, flash, abort, g
from db import query


def current_user():
    if "user_id" not in session:
        return None
    if "_cached_user" in g:
        return g._cached_user
    u = query(
        "SELECT id, role, full_name, email, phone, session_token, is_active "
        "FROM users WHERE id = %s",
        (session["user_id"],),
        one=True,
    )
    # Enforce single concurrent session
    if u and (not u["is_active"] or u["session_token"] != session.get("session_token")):
        session.clear()
        return None
    g._cached_user = u
    return u


def login_user(user_id):
    token = secrets.token_urlsafe(32)
    from db import execute
    execute("UPDATE users SET session_token = %s WHERE id = %s", (token, user_id))
    session.clear()
    session["user_id"] = user_id
    session["session_token"] = token


def logout_user():
    if "user_id" in session:
        from db import execute
        execute("UPDATE users SET session_token = NULL WHERE id = %s", (session["user_id"],))
    session.clear()


def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if current_user() is None:
            flash("Please log in.", "warning")
            return redirect(url_for("auth.login"))
        return view(*a, **kw)
    return wrapped


def role_required(*roles):
    def deco(view):
        @wraps(view)
        @login_required
        def wrapped(*a, **kw):
            if current_user()["role"] not in roles:
                abort(403)
            return view(*a, **kw)
        return wrapped
    return deco
