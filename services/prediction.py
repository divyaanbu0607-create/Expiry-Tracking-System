from datetime import date

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier

from services.expiry import remaining_days


MIN_TRAINING_RECORDS = 10


def _features(products, today):
    records = []
    for product in products:
        shelf_life = max((product.expiry_date - product.manufacturing_date).days, 1)
        age_days = max((today - product.manufacturing_date).days, 0)
        records.append({
            "days_remaining": remaining_days(product, today),
            "shelf_life_days": shelf_life,
            "age_fraction": min(age_days / shelf_life, 2.0),
            "quantity": product.quantity,
            "category_code": sum(ord(char) for char in product.category.lower()) % 97,
        })
    return pd.DataFrame.from_records(records)


def predict_risks(products, warning_days=30, today=None):
    """Estimate near-term expiry risk; entered expiry dates remain authoritative."""
    today = today or date.today()
    if not products:
        return {}, {
            "model": "Not available",
            "message": "Add products with manufacturing and expiry dates to analyze expiry risk.",
            "trained": False,
        }

    features = _features(products, today)
    labels = (features["days_remaining"] <= warning_days).astype(int)
    enough_data = len(products) >= MIN_TRAINING_RECORDS and labels.nunique() == 2
    model = None
    if enough_data:
        model = RandomForestClassifier(
            n_estimators=120,
            max_depth=4,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=42,
        )
        model.fit(features, labels)
        probabilities = model.predict_proba(features)
        positive_column = list(model.classes_).index(1)
        risks = probabilities[:, positive_column]
        model_name = "Random Forest (trained on this inventory)"
        message = (
            f"Model trained on {len(products)} of your products. "
            "Risk estimates classify current inventory using recorded shelf life, remaining days, "
            "quantity, and category; they do not forecast a different expiry date."
        )
    else:
        # With too little labeled data, show transparent date-based risk rather than claiming ML.
        days = features["days_remaining"].to_numpy(dtype=float)
        risks = np.where(
            days < 0,
            1.0,
            np.clip(1.0 - (days / max(warning_days * 2, 1)), 0.05, 0.95),
        )
        model_name = "Date-based assessment (insufficient training data)"
        message = (
            f"Machine-learning estimates need at least {MIN_TRAINING_RECORDS} products and "
            "examples on both sides of the warning threshold. Current results use a transparent "
            "calculation from the actual expiry dates and are not an ML forecast."
        )

    result = {}
    for product, risk in zip(products, risks):
        days = remaining_days(product, today)
        level = "High" if risk >= 0.70 or days < 0 else "Medium" if risk >= 0.35 else "Low"
        if days < 0:
            explanation = f"Expired {abs(days)} day(s) ago; the entered expiry date is the source of truth."
        elif days <= warning_days:
            explanation = f"Expires in {days} day(s), within your {warning_days}-day warning window."
        else:
            explanation = f"Expires in {days} day(s), outside your {warning_days}-day warning window."
        result[product.id] = {
            "probability": float(round(float(risk), 4)),
            "level": level,
            "explanation": explanation,
            "model": model_name,
        }
    return result, {"model": model_name, "message": message, "trained": model is not None}
