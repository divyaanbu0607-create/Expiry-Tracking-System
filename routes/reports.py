from flask import Blueprint, g, render_template

from models import Product
from routes.main import login_required
from services.analytics import report_summaries
from services.expiry import expiry_status


bp = Blueprint("reports", __name__)


@bp.route("/reports")
@login_required
def reports():
    products = Product.query.filter_by(user_id=g.user.id).order_by(Product.expiry_date).all()
    summary = report_summaries(products, g.user.warning_days)
    category_rows = {}
    for product in products:
        category_rows.setdefault(product.category, {"total": 0, "expired": 0, "expiring": 0})
        row = category_rows[product.category]
        row["total"] += 1
        state = expiry_status(product, g.user.warning_days)
        row["expired"] += state == "Expired"
        row["expiring"] += state == "Expiring Soon"
    return render_template("reports.html", products=products, summary=summary, category_rows=category_rows)
