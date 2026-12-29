# AI-Powered Product Expiry Date Tracking and Prediction System

ExpiryTrack is a Flask inventory application for recording product batches, calculating expiry status, reviewing risk explanations, and exporting inventory reports. Every product’s entered expiry date is the source of truth; the application does not invent replacement expiry dates.

## Features

- Private accounts with password hashing, CSRF-protected forms, and user-scoped product access.
- Product create, read, update, delete, search, category filter, and expiry/name sorting.
- Safe / Expiring Soon / Expired calculations with a per-user warning period (30 days by default).
- Dashboard counts, expiry notifications, status charts, and monthly expiry trend charts.
- A Random Forest risk classifier when there are at least 10 products and training records on both sides of the warning threshold. Otherwise the screen clearly labels its date-based assessment as non-ML.
- Category and monthly reports with CSV and Excel downloads.
- Profile, settings, contact form, about page, and a time-limited password-reset flow.

The local password reset flow shows its signed reset link on screen because an email provider is not configured. Do not expose that development behavior on a public deployment; connect a verified email provider before public use.

## Project structure

```text
expiry_tracking_system/
  app.py
  config.py
  database.py
  requirements.txt
  README.md
  models/
  routes/
  services/
  templates/
  static/css/
  static/js/
  static/images/
  exports/
  tests/
  instance/                 created automatically; local SQLite database
```

## Requirements

- Python 3.10 or later (a Python release supported by the pinned dependency ranges)
- pip
- MySQL 8+ only if choosing MySQL; SQLite works without a separate database server

## Install and run on Windows

Open the `expiry_tracking_system` folder in Visual Studio Code, then open a PowerShell terminal in that folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
```

If PowerShell blocks environment activation, either permit the script for the current terminal (`Set-ExecutionPolicy -Scope Process Bypass`) or call the environment’s executables directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

The server creates the database tables on startup. Open **http://127.0.0.1:5000** in a browser. Create an account and add products to populate the dashboard and reports.

## Database configuration

### SQLite (default)

No extra setup is needed. The database is created at `instance/expiry_tracking.db` inside the project folder. Keep `instance/` private and backed up; it is excluded from source control.

### MySQL

1. Create a database and a dedicated application user in MySQL.
2. Set `DATABASE_URL` before starting Flask. Example PowerShell value:

```powershell
$env:DATABASE_URL = "mysql+pymysql://expiry_user:your_password@localhost:3306/expiry_tracking?charset=utf8mb4"
$env:SECRET_KEY = "replace-with-a-long-random-secret"
python app.py
```

The configured database must already exist; SQLAlchemy creates the application tables. URL-encode special characters in the username or password. To customize the warning period used for new accounts, set `EXPIRY_WARNING_DAYS` (default `30`). Existing users can change their own value in Settings.

For any deployment beyond a local demonstration, set a private random `SECRET_KEY`, enable HTTPS, set `SESSION_COOKIE_SECURE=1`, configure email delivery for password resets, and use a production WSGI server rather than Flask’s development server.

## Test

Install the requirements, then run:

```powershell
python -m unittest discover -s tests -v
```

The tests use an isolated in-memory SQLite database and cover registration/login, product ownership and CRUD, expiry views, settings, prediction fallback, and report exports.

## Project notes

- Status boundaries: a product is expired when remaining days are below zero, expiring soon from day 0 through the configured warning period (inclusive), and safe beyond it.
- The risk model classifies near-term inventory risk from recorded dates and product fields. It is an inventory support signal, not a medical, regulatory, or manufacturer judgement.
- Chart.js is loaded from jsDelivr and Google Fonts from Google Fonts; those visual enhancements require internet access. Core forms, database operations, calculations, and CSV export are local.
- Contact form submissions are stored in the `contact_messages` table. This project does not send email notifications.
