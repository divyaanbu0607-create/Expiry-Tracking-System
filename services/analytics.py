import pandas as pd

from services.expiry import expiry_status


def product_frame(products, warning_days):
    rows = []
    for product in products:
        rows.append({
            "Product ID": product.id,
            "Product Name": product.name,
            "Category": product.category,
            "Brand": product.brand,
            "Batch Number": product.batch_number,
            "Manufacturing Date": product.manufacturing_date,
            "Expiry Date": product.expiry_date,
            "Quantity": product.quantity,
            "Price": float(product.price),
            "Supplier": product.supplier_name,
            "Status": expiry_status(product, warning_days),
        })
    columns = [
        "Product ID", "Product Name", "Category", "Brand", "Batch Number",
        "Manufacturing Date", "Expiry Date", "Quantity", "Price", "Supplier", "Status",
    ]
    return pd.DataFrame(rows, columns=columns)


def report_summaries(products, warning_days):
    frame = product_frame(products, warning_days)
    if frame.empty:
        return {
            "category_labels": [],
            "category_values": [],
            "month_labels": [],
            "month_values": [],
            "expired": 0,
            "expiring": 0,
            "safe": 0,
        }
    categories = frame.groupby("Category", dropna=False).size().sort_index()
    expiry_month = pd.to_datetime(frame["Expiry Date"]).dt.to_period("M").astype(str)
    months = expiry_month.value_counts().sort_index()
    counts = frame["Status"].value_counts()
    return {
        "category_labels": categories.index.tolist(),
        "category_values": categories.astype(int).tolist(),
        "month_labels": months.index.tolist(),
        "month_values": months.astype(int).tolist(),
        "expired": int(counts.get("Expired", 0)),
        "expiring": int(counts.get("Expiring Soon", 0)),
        "safe": int(counts.get("Safe", 0)),
    }
