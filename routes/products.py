from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, Response, flash, g, redirect, render_template, request, url_for
from sqlalchemy import or_

from database import db
from models import Product
from routes.main import get_owned_product, login_required
from services.analytics import product_frame
from services.expiry import expiry_status, remaining_days


bp = Blueprint("products", __name__)
PRODUCT_FIELDS = (
    "name", "category", "brand", "batch_number",
    "manufacturing_date", "expiry_date", "quantity", "price", "supplier_name",
)


def parse_product_form():
    values = {field: request.form.get(field, "").strip() for field in PRODUCT_FIELDS}
    errors = []
    for key, label, limit in (
        ("name", "Product name", 120),
        ("category", "Category", 80),
        ("brand", "Brand", 100),
        ("batch_number", "Batch number", 80),
        ("supplier_name", "Supplier name", 120),
    ):
        if key in ("name", "category") and not values[key]:
            errors.append(f"{label} is required.")
        if len(values[key]) > limit:
            errors.append(f"{label} must be {limit} characters or fewer.")
    try:
        manufacturing_date = date.fromisoformat(values["manufacturing_date"])
        expiry_date = date.fromisoformat(values["expiry_date"])
        if expiry_date < manufacturing_date:
            errors.append("Expiry date cannot be before manufacturing date.")
    except ValueError:
        manufacturing_date = expiry_date = None
        errors.append("Enter valid manufacturing and expiry dates.")
    try:
        quantity = int(values["quantity"])
        if quantity < 1:
            errors.append("Quantity must be at least 1.")
    except ValueError:
        quantity = 0
        errors.append("Enter a whole-number quantity.")
    try:
        price = Decimal(values["price"])
        if not price.is_finite() or price < 0 or price > Decimal("99999999.99"):
            errors.append("Price must be a non-negative amount up to 99,999,999.99.")
    except (InvalidOperation, ValueError):
        price = Decimal("0")
        errors.append("Enter a valid price.")
    return values, errors, manufacturing_date, expiry_date, quantity, price


def apply_form(product):
    values, errors, manufacturing_date, expiry_date, quantity, price = parse_product_form()
    if errors:
        for error in errors:
            flash(error, "error")
        return False
    product.name = values["name"]
    product.category = values["category"]
    product.brand = values["brand"]
    product.batch_number = values["batch_number"]
    product.manufacturing_date = manufacturing_date
    product.expiry_date = expiry_date
    product.quantity = quantity
    product.price = price
    product.supplier_name = values["supplier_name"]
    return True


@bp.route("/products")
@login_required
def list_products():
    query = Product.query.filter_by(user_id=g.user.id)
    search = request.args.get("q", "").strip()[:100]
    category = request.args.get("category", "").strip()[:80]
    status_filter = request.args.get("status", "all")
    sort = request.args.get("sort", "expiry")
    if search:
        like = f"%{search}%"
        query = query.filter(or_(Product.name.ilike(like), Product.brand.ilike(like), Product.batch_number.ilike(like)))
    if category:
        query = query.filter(Product.category == category)
    order_column = Product.name if sort == "name" else Product.expiry_date
    query = query.order_by(order_column.asc() if request.args.get("direction") != "desc" else order_column.desc())
    all_products = query.all()
    products = [
        product for product in all_products
        if status_filter == "all" or expiry_status(product, g.user.warning_days) == status_filter
    ]
    categories = [
        item[0] for item in db.session.query(Product.category)
        .filter_by(user_id=g.user.id).distinct().order_by(Product.category).all()
    ]
    return render_template(
        "products.html",
        products=products,
        categories=categories,
        search=search,
        selected_category=category,
        selected_status=status_filter,
        selected_sort=sort,
        status_for=lambda product: expiry_status(product, g.user.warning_days),
        days_for=remaining_days,
    )


@bp.route("/products/new", methods=["GET", "POST"])
@login_required
def add_product():
    product = Product(
        name="", category="", brand="", batch_number="",
        manufacturing_date=date.today(), expiry_date=date.today(),
        quantity=1, price=Decimal("0"), supplier_name="",
    )
    if request.method == "POST" and apply_form(product):
        product.user_id = g.user.id
        db.session.add(product)
        db.session.commit()
        flash("Product added to your inventory.", "success")
        return redirect(url_for("products.product_detail", product_id=product.id))
    return render_template("product_form.html", product=product, page_title="Add a product")


@bp.route("/products/<int:product_id>")
@login_required
def product_detail(product_id):
    product = get_owned_product(product_id)
    return render_template(
        "product_detail.html",
        product=product,
        status=expiry_status(product, g.user.warning_days),
        days=remaining_days(product),
    )


@bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit_product(product_id):
    product = get_owned_product(product_id)
    if request.method == "POST" and apply_form(product):
        db.session.commit()
        flash("Product changes saved.", "success")
        return redirect(url_for("products.product_detail", product_id=product.id))
    return render_template("product_form.html", product=product, page_title="Edit product")


@bp.post("/products/<int:product_id>/delete")
@login_required
def delete_product(product_id):
    product = get_owned_product(product_id)
    db.session.delete(product)
    db.session.commit()
    flash("Product removed from your inventory.", "info")
    return redirect(url_for("products.list_products"))


@bp.route("/reports/export/<file_format>")
@login_required
def export_report(file_format):
    products = Product.query.filter_by(user_id=g.user.id).order_by(Product.expiry_date).all()
    frame = product_frame(products, g.user.warning_days)
    if file_format == "csv":
        content = frame.to_csv(index=False)
        mimetype = "text/csv; charset=utf-8"
        filename = "expiry-report.csv"
    elif file_format == "xlsx":
        import io
        output = io.BytesIO()
        with __import__("pandas").ExcelWriter(output, engine="openpyxl") as writer:
            frame.to_excel(writer, index=False, sheet_name="Expiry report")
        content = output.getvalue()
        mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = "expiry-report.xlsx"
    else:
        return "Supported formats are csv and xlsx.", 404
    return Response(
        content,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
