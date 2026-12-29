from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import or_
import re
import secrets

from database import db
from models import User


bp = Blueprint("auth", __name__)


def _reset_serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="expiry-password-reset")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        errors = []
        if not full_name or len(full_name) > 120:
            errors.append("Enter your full name (up to 120 characters).")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 254:
            errors.append("Enter a valid email address.")
        if not phone or len(phone) > 30:
            errors.append("Enter a phone number (up to 30 characters).")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,40}", username):
            errors.append("Username must be 3–40 characters using letters, numbers, dots, dashes, or underscores.")
        if len(password) < 8 or len(password) > 128:
            errors.append("Password must contain between 8 and 128 characters.")
        if password != confirm:
            errors.append("Passwords do not match.")
        if email and User.query.filter_by(email=email).first():
            errors.append("An account already uses that email address.")
        if username and User.query.filter_by(username=username).first():
            errors.append("That username is already taken.")

        if errors:
            for error in errors:
                flash(error, "error")
        else:
            user = User(full_name=full_name, email=email, phone=phone, username=username)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash("Your account is ready. Sign in to manage your inventory.", "success")
            return redirect(url_for("auth.login"))

    return render_template("auth.html", page_title="Create your account", mode="register")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identity = request.form.get("identity", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter(
            or_(User.email == identity.lower(), User.username == identity)
        ).first()
        if user and user.check_password(password):
            session.clear()
            session["user_id"] = user.id
            session["csrf_token"] = secrets.token_urlsafe(32)
            flash(f"Welcome back, {user.full_name.split()[0]}.", "success")
            return redirect(url_for("main.dashboard"))
        flash("The email/username or password was not recognized.", "error")
    return render_template("auth.html", page_title="Sign in", mode="login")


@bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    reset_link = None
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user:
            token = _reset_serializer().dumps(user.email)
            reset_link = url_for("auth.reset_password", token=token, _external=True)
        flash(
            "If that email belongs to an account, a password reset link is ready. "
            "For this local demonstration, the link is shown below.",
            "info",
        )
    return render_template("auth.html", page_title="Reset your password", mode="forgot", reset_link=reset_link)


@bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    try:
        email = _reset_serializer().loads(token, max_age=3600)
    except SignatureExpired:
        flash("That reset link has expired. Request a fresh one.", "error")
        return redirect(url_for("auth.forgot_password"))
    except BadSignature:
        flash("That reset link is invalid. Request a fresh one.", "error")
        return redirect(url_for("auth.forgot_password"))

    user = User.query.filter_by(email=email).first()
    if not user:
        flash("That account is no longer available.", "error")
        return redirect(url_for("auth.forgot_password"))
    if request.method == "POST":
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if len(password) < 8 or len(password) > 128:
            flash("Password must contain between 8 and 128 characters.", "error")
        elif password != confirm:
            flash("Passwords do not match.", "error")
        else:
            user.set_password(password)
            db.session.commit()
            session.clear()
            flash("Password updated. You can now sign in.", "success")
            return redirect(url_for("auth.login"))
    return render_template("auth.html", page_title="Choose a new password", mode="reset")


@bp.post("/logout")
def logout():
    session.clear()
    flash("You have been securely signed out.", "info")
    return redirect(url_for("main.home"))
