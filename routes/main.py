from datetime import date
from functools import wraps
import re

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import func

from database import db
from models import ContactMessage, Notification, Product, User
from services.expiry import expiry_status, remaining_days, status_class
from services.prediction import predict_risks


bp = Blueprint("main", __name__)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.get("user"):
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def get_owned_product(product_id):
    product = Product.query.filter_by(id=product_id, user_id=g.user.id).first()
    if product is None:
        abort(404)
    return product


def refresh_notifications(user, products):
    active_ids = set()
    for product in products:
        status = expiry_status(product, user.warning_days)
        if status == "Safe":
            continue
        kind = "expired" if status == "Expired" else "expiring"
        active_ids.add((product.id, kind))
        notification = Notification.query.filter_by(
            user_id=user.id, product_id=product.id, kind=kind
        ).first()
        if notification is None:
            days = remaining_days(product)
            message = (
                f"{product.name} expired {abs(days)} day(s) ago."
                if days < 0 else
                f"{product.name} expires in {days} day(s)."
            )
            db.session.add(Notification(
                user_id=user.id,
                product_id=product.id,
                kind=kind,
                title="Expired product" if kind == "expired" else "Expiry approaching",
                message=message,
            ))
    current = Notification.query.filter_by(user_id=user.id).all()
    for notification in current:
        if (notification.product_id, notification.kind) not in active_ids:
            db.session.delete(notification)
    db.session.commit()


@bp.route("/")
def home():
    return render_template("landing.html")


@bp.route("/dashboard")
@login_required
def dashboard():
    products = Product.query.filter_by(user_id=g.user.id).order_by(Product.expiry_date.asc()).all()
    refresh_notifications(g.user, products)
    statuses = [expiry_status(product, g.user.warning_days) for product in products]
    counts = {
        "total": len(products),
        "active": sum(status != "Expired" for status in statuses),
        "expiring": statuses.count("Expiring Soon"),
        "expired": statuses.count("Expired"),
        "safe": statuses.count("Safe"),
    }
    month_labels = []
    month_values = []
    for month_number in range(1, 13):
        month_labels.append(date(date.today().year, month_number, 1).strftime("%b"))
        month_values.append(sum(
            product.expiry_date.year == date.today().year and product.expiry_date.month == month_number
            for product in products
        ))
    notifications = Notification.query.filter_by(user_id=g.user.id).order_by(Notification.created_at.desc()).limit(6).all()
    return render_template(
        "dashboard.html",
        products=products[:6],
        counts=counts,
        status_labels=["Safe", "Expiring Soon", "Expired"],
        status_values=[counts["safe"], counts["expiring"], counts["expired"]],
        month_labels=month_labels,
        month_values=month_values,
        notifications=notifications,
        status_for=lambda product: expiry_status(product, g.user.warning_days),
        days_for=remaining_days,
    )


@bp.route("/expiry-tracking")
@login_required
def expiry_tracking():
    return redirect(url_for("products.list_products", status="all"))


@bp.route("/expired-products")
@login_required
def expired_products():
    return redirect(url_for("products.list_products", status="Expired"))


@bp.route("/expiring-soon")
@login_required
def expiring_soon():
    return redirect(url_for("products.list_products", status="Expiring Soon"))


@bp.route("/predictions", methods=["GET", "POST"])
@login_required
def predictions():
    products = Product.query.filter_by(user_id=g.user.id).order_by(Product.expiry_date.asc()).all()
    risks, summary = predict_risks(products, g.user.warning_days)
    if request.method == "POST":
        PredictionResult.query.filter_by(user_id=g.user.id).delete()
        for product in products:
            estimate = risks[product.id]
            db.session.add(PredictionResult(
                user_id=g.user.id,
                product_id=product.id,
                risk_probability=estimate["probability"],
                risk_level=estimate["level"],
                explanation=estimate["explanation"],
                model_used=estimate["model"],
            ))
        db.session.commit()
        flash("Risk analysis completed using your current inventory.", "success")
    return render_template("predictions.html", products=products, risks=risks, summary=summary)


@bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notification_id):
    notification = Notification.query.filter_by(id=notification_id, user_id=g.user.id).first_or_404()
    notification.is_read = True
    db.session.commit()
    return redirect(request.referrer or url_for("main.dashboard"))


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        if not full_name or len(full_name) > 120 or not phone or len(phone) > 30:
            flash("Enter a valid name and phone number.", "error")
        else:
            g.user.full_name = full_name
            g.user.phone = phone
            db.session.commit()
            flash("Profile updated.", "success")
            return redirect(url_for("main.profile"))
    return render_template("profile.html")


@bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        try:
            days = int(request.form.get("warning_days", ""))
        except ValueError:
            days = 0
        if not 1 <= days <= 365:
            flash("Warning period must be between 1 and 365 days.", "error")
        else:
            g.user.warning_days = days
            db.session.commit()
            flash("Expiry warning preference saved.", "success")
            return redirect(url_for("main.settings"))
    return render_template("settings.html")


@bp.route("/about")
def about():
    return render_template("info.html", page_title="About the project", page_kind="about")


@bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()
        if (
            not name or len(name) > 120 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 254
            or not subject or len(subject) > 160 or len(message) < 10 or len(message) > 3000
        ):
            flash("Complete each field with valid information. Message must be 10–3000 characters.", "error")
        else:
            db.session.add(ContactMessage(
                user_id=g.user.id if g.get("user") else None,
                name=name,
                email=email,
                subject=subject,
                message=message,
            ))
            db.session.commit()
            flash("Your message was saved. Thank you for getting in touch.", "success")
            return redirect(url_for("main.contact"))
    return render_template("info.html", page_title="Contact", page_kind="contact")
