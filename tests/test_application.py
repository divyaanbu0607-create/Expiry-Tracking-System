import re
import unittest
from datetime import date, timedelta
from decimal import Decimal

from app import create_app
from database import db
from models import Product, User
from services.prediction import predict_risks


class ExpiryTrackingTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-key-not-for-deployment",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
        })
        self.client = self.app.test_client()
        with self.app.app_context():
            db.drop_all()
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    @staticmethod
    def csrf(response):
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        if not match:
            raise AssertionError("Page did not contain a CSRF token.")
        return match.group(1).decode()

    def create_account_and_login(self):
        register_page = self.client.get("/register")
        self.client.post("/register", data={
            "csrf_token": self.csrf(register_page),
            "full_name": "Test User",
            "email": "test@example.com",
            "phone": "555-0100",
            "username": "tester",
            "password": "correct-horse-42",
            "confirm_password": "correct-horse-42",
        }, follow_redirects=True)
        login_page = self.client.get("/login")
        return self.client.post("/login", data={
            "csrf_token": self.csrf(login_page),
            "identity": "tester",
            "password": "correct-horse-42",
        }, follow_redirects=True)

    def product_form_data(self, csrf_token, name="Oat drink", expiry=None):
        today = date.today()
        return {
            "csrf_token": csrf_token,
            "name": name,
            "category": "Beverages",
            "brand": "Sample",
            "batch_number": "B-100",
            "manufacturing_date": (today - timedelta(days=20)).isoformat(),
            "expiry_date": (expiry or today + timedelta(days=10)).isoformat(),
            "quantity": "12",
            "price": "4.50",
            "supplier_name": "North Supply",
        }

    def test_registration_hashes_password_and_login_works(self):
        response = self.create_account_and_login()
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Dashboard", response.data)
        with self.app.app_context():
            user = User.query.filter_by(email="test@example.com").one()
            self.assertNotEqual(user.password_hash, "correct-horse-42")
            self.assertTrue(user.check_password("correct-horse-42"))

    def test_product_crud_status_filter_and_ownership(self):
        self.create_account_and_login()
        form_page = self.client.get("/products/new")
        created = self.client.post(
            "/products/new",
            data=self.product_form_data(self.csrf(form_page)),
            follow_redirects=True,
        )
        self.assertEqual(created.status_code, 200)
        self.assertIn(b"Oat drink", created.data)

        with self.app.app_context():
            product_id = Product.query.one().id
            owner_id = Product.query.one().user_id
            product = Product.query.one()
            self.assertEqual(product.price, Decimal("4.50"))
            product_id = int(product_id)

        self.assertEqual(self.client.get(f"/products/{product_id}").status_code, 200)
        self.assertEqual(self.client.get("/products?status=Expiring+Soon").status_code, 200)
        self.assertEqual(self.client.get("/expired-products").status_code, 302)

        edit_page = self.client.get(f"/products/{product_id}/edit")
        edit_data = self.product_form_data(self.csrf(edit_page), name="Oat drink edited")
        updated = self.client.post(f"/products/{product_id}/edit", data=edit_data, follow_redirects=True)
        self.assertIn(b"Oat drink edited", updated.data)

        # Another account cannot access or mutate the first user's product.
        with self.client.session_transaction() as browser_session:
            browser_session.clear()
        register_page = self.client.get("/register")
        self.client.post("/register", data={
            "csrf_token": self.csrf(register_page),
            "full_name": "Second User",
            "email": "second@example.com",
            "phone": "555-0101",
            "username": "second",
            "password": "another-password-7",
            "confirm_password": "another-password-7",
        })
        login_page = self.client.get("/login")
        self.client.post("/login", data={
            "csrf_token": self.csrf(login_page),
            "identity": "second",
            "password": "another-password-7",
        })
        self.assertEqual(self.client.get(f"/products/{product_id}").status_code, 404)
        dashboard = self.client.get("/dashboard")
        forbidden_delete = self.client.post(
            f"/products/{product_id}/delete",
            data={"csrf_token": self.csrf(dashboard)},
        )
        self.assertEqual(forbidden_delete.status_code, 404)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Product, product_id))
            self.assertEqual(db.session.get(Product, product_id).user_id, owner_id)

    def test_settings_prediction_fallback_and_exports(self):
        self.create_account_and_login()
        product_page = self.client.get("/products/new")
        self.client.post("/products/new", data=self.product_form_data(self.csrf(product_page)))

        settings_page = self.client.get("/settings")
        saved = self.client.post("/settings", data={
            "csrf_token": self.csrf(settings_page),
            "warning_days": "45",
        })
        self.assertEqual(saved.status_code, 302)
        prediction = self.client.get("/predictions")
        self.assertEqual(prediction.status_code, 200)
        self.assertIn(b"insufficient training data", prediction.data)
        self.assertIn(b"45-day warning window", prediction.data)
        self.assertEqual(self.client.get("/reports").status_code, 200)
        self.assertIn(b"Oat drink", self.client.get("/reports/export/csv").data)
        excel = self.client.get("/reports/export/xlsx")
        self.assertEqual(excel.status_code, 200)
        self.assertIn(b"spreadsheetml", excel.content_type.encode())

    def test_invalid_product_dates_are_rejected(self):
        self.create_account_and_login()
        page = self.client.get("/products/new")
        data = self.product_form_data(self.csrf(page), expiry=date.today() - timedelta(days=30))
        data["manufacturing_date"] = date.today().isoformat()
        response = self.client.post("/products/new", data=data)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Expiry date cannot be before manufacturing date.", response.data)
        with self.app.app_context():
            self.assertEqual(Product.query.count(), 0)

    def test_password_reset_and_contact_form(self):
        self.create_account_and_login()
        page = self.client.get("/forgot-password")
        response = self.client.post("/forgot-password", data={
            "csrf_token": self.csrf(page),
            "email": "test@example.com",
        })
        link = re.search(rb'href="(http[^"]+/reset-password/[^"]+)"', response.data).group(1).decode()
        reset_page = self.client.get(link)
        reset = self.client.post(link, data={
            "csrf_token": self.csrf(reset_page),
            "password": "new-password-55",
            "confirm_password": "new-password-55",
        }, follow_redirects=True)
        self.assertIn(b"Password updated.", reset.data)

        contact_page = self.client.get("/contact")
        contact = self.client.post("/contact", data={
            "csrf_token": self.csrf(contact_page),
            "name": "Test User",
            "email": "test@example.com",
            "subject": "Project question",
            "message": "Please share more about the analytics.",
        }, follow_redirects=True)
        self.assertIn(b"Your message was saved.", contact.data)

    def test_classifier_uses_ml_only_with_sufficient_balanced_data(self):
        today = date.today()
        products = []
        for index in range(12):
            expiry = today + timedelta(days=5 if index < 6 else 120)
            products.append(Product(
                id=index + 1,
                name=f"Product {index}",
                category="Food" if index % 2 else "Care",
                manufacturing_date=expiry - timedelta(days=90),
                expiry_date=expiry,
                quantity=index + 1,
            ))
        risks, summary = predict_risks(products, warning_days=30, today=today)
        self.assertTrue(summary["trained"])
        self.assertIn("Random Forest", summary["model"])
        self.assertEqual(len(risks), 12)


if __name__ == "__main__":
    unittest.main()
