"""Registration, login, logout, forgot-password (Owner & Customer self-register)."""
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, current_app)
from db import query, execute
from auth_utils import login_user, logout_user, current_user

bp = Blueprint("auth", __name__)

ALLOWED_DOC_EXT = {"pdf", "png", "jpg", "jpeg"}


def _ext_ok(filename, allowed):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed


def _email_or_phone_taken(email, phone):
    return query(
        "SELECT id FROM users WHERE email = %s OR phone = %s",
        (email.lower().strip(), phone.strip()),
        one=True,
    )


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip().lower()
        password = request.form.get("password", "")
        user = query(
            "SELECT * FROM users WHERE (email = %s OR phone = %s) AND is_active = TRUE",
            (identifier, identifier), one=True,
        )
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid credentials.", "danger")
            return render_template("auth/login.html")
        login_user(user["id"])
        flash(f"Welcome back, {user['full_name']}.", "success")
        return redirect(url_for(f"{user['role']}.dashboard"))
    return render_template("auth/login.html")


@bp.route("/logout")
def logout():
    logout_user()
    flash("Logged out.", "info")
    return redirect(url_for("auth.login"))


# ---------- Customer self-registration ----------
@bp.route("/register/customer", methods=["GET", "POST"])
def register_customer():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        mpesa = request.form.get("mpesa_number", "").strip()
        pw = request.form.get("password", "")
        if not all([name, email, phone, mpesa, pw]) or len(pw) < 8:
            flash("All fields required; password ≥ 8 chars.", "danger")
            return render_template("auth/register_customer.html")
        if _email_or_phone_taken(email, phone):
            flash("Email or phone already registered.", "danger")
            return render_template("auth/register_customer.html")
        row = execute(
            """INSERT INTO users (role, full_name, email, phone, mpesa_number, password_hash)
               VALUES ('customer', %s, %s, %s, %s, %s) RETURNING id""",
            (name, email, phone, mpesa, generate_password_hash(pw)),
        )
        login_user(row["id"])
        flash("Welcome! Your account is ready.", "success")
        return redirect(url_for("customer.dashboard"))
    return render_template("auth/register_customer.html")


# ---------- Business owner registration ----------
@bp.route("/register/owner", methods=["GET", "POST"])
def register_owner():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        pw = request.form.get("password", "")
        biz_name = request.form.get("business_name", "").strip()
        biz_loc = request.form.get("business_location", "").strip()
        kra = request.form.get("kra_pin", "").strip()
        owner_id = request.form.get("owner_id_number", "").strip()
        if not all([name, email, phone, pw, biz_name, biz_loc, kra, owner_id]) or len(pw) < 8:
            flash("All fields required; password ≥ 8 chars.", "danger")
            return render_template("auth/register_owner.html")
        if _email_or_phone_taken(email, phone):
            flash("Email or phone already registered.", "danger")
            return render_template("auth/register_owner.html")

        # Optional: handle ID/KRA cert uploads (stored locally)
        for field in ("id_document", "kra_document"):
            f = request.files.get(field)
            if f and f.filename:
                if not _ext_ok(f.filename, ALLOWED_DOC_EXT):
                    flash(f"{field}: only PDF/PNG/JPG allowed.", "danger")
                    return render_template("auth/register_owner.html")
                fname = f"{secrets.token_hex(8)}_{secure_filename(f.filename)}"
                f.save(os.path.join(current_app.config["UPLOAD_FOLDER"], fname))

        row = execute(
            """INSERT INTO users (role, full_name, email, phone, password_hash)
               VALUES ('owner', %s, %s, %s, %s) RETURNING id""",
            (name, email, phone, generate_password_hash(pw)),
        )
        execute(
            """INSERT INTO business_profiles
               (user_id, business_name, business_location, kra_pin, owner_id_number)
               VALUES (%s,%s,%s,%s,%s)""",
            (row["id"], biz_name, biz_loc, kra, owner_id),
        )
        login_user(row["id"])
        flash("Business account created.", "success")
        return redirect(url_for("owner.dashboard"))
    return render_template("auth/register_owner.html")


# ---------- Forgot password ----------
def _send_reset_code(user, code):
    """Send via SMTP if configured; otherwise print to console (dev)."""
    host = os.environ.get("SMTP_HOST")
    if not host:
        print(f"\n[DEV] Password reset code for {user['email']}: {code}\n")
        return
    msg = EmailMessage()
    msg["Subject"] = "PrintShop password reset"
    msg["From"] = os.environ.get("SMTP_FROM", "no-reply@printshop.local")
    msg["To"] = user["email"]
    msg.set_content(f"Your password reset code is: {code}\nIt expires in 30 minutes.")
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", 587))) as s:
            s.starttls()
            if os.environ.get("SMTP_USER"):
                s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
            s.send_message(msg)
    except Exception as e:
        current_app.logger.warning("SMTP failed: %s — code: %s", e, code)


@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip().lower()
        user = query(
            "SELECT id, email, phone FROM users WHERE email = %s OR phone = %s",
            (identifier, identifier), one=True,
        )
        if user:
            code = f"{secrets.randbelow(1_000_000):06d}"
            execute(
                """INSERT INTO password_resets (user_id, code, expires_at)
                   VALUES (%s, %s, %s)""",
                (user["id"], code,
                 datetime.now(timezone.utc) + timedelta(minutes=30)),
            )
            _send_reset_code(user, code)
        # Don't reveal whether the account exists
        flash("If that account exists, a 6-digit code was sent.", "info")
        return redirect(url_for("auth.reset"))
    return render_template("auth/forgot.html")


@bp.route("/reset", methods=["GET", "POST"])
def reset():
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip().lower()
        code = request.form.get("code", "").strip()
        new_pw = request.form.get("password", "")
        if len(new_pw) < 8:
            flash("Password must be ≥ 8 chars.", "danger")
            return render_template("auth/reset.html")
        user = query(
            "SELECT id FROM users WHERE email = %s OR phone = %s",
            (identifier, identifier), one=True,
        )
        if not user:
            flash("Invalid code.", "danger")
            return render_template("auth/reset.html")
        pr = query(
            """SELECT id FROM password_resets
               WHERE user_id = %s AND code = %s AND used = FALSE
                     AND expires_at > NOW()
               ORDER BY id DESC LIMIT 1""",
            (user["id"], code), one=True,
        )
        if not pr:
            flash("Invalid or expired code.", "danger")
            return render_template("auth/reset.html")
        execute("UPDATE users SET password_hash = %s, session_token = NULL WHERE id = %s",
                (generate_password_hash(new_pw), user["id"]))
        execute("UPDATE password_resets SET used = TRUE WHERE id = %s", (pr["id"],))
        flash("Password reset. You can log in now.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset.html")
