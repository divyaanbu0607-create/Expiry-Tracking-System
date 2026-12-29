from datetime import date


def remaining_days(product, today=None):
    return (product.expiry_date - (today or date.today())).days


def expiry_status(product, warning_days=30, today=None):
    days = remaining_days(product, today)
    if days < 0:
        return "Expired"
    if days <= warning_days:
        return "Expiring Soon"
    return "Safe"


def status_class(status):
    return {
        "Safe": "success",
        "Expiring Soon": "warning",
        "Expired": "danger",
    }.get(status, "neutral")
