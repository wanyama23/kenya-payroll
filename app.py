# app.py
# import os
# import logging
# from io import BytesIO
# from datetime import datetime, timedelta

# from dotenv import load_dotenv
# from flask import Flask, render_template, request, send_file, abort, jsonify, url_for, redirect, flash
# import mysql.connector
# from mysql.connector import pooling, Error
# from weasyprint import HTML

# # Load environment variables
# load_dotenv()

# # Logging
# logging.basicConfig(level=logging.INFO)
# logger = logging.getLogger(__name__)

# # DB pool config (same as your original)
# DB_POOL_NAME = os.getenv("DB_POOL_NAME", "kepay_pool")
# DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", 5))

# DB_CONFIG = {
#     "host": os.getenv("DB_HOST", "localhost"),
#     "user": os.getenv("DB_USER", "root"),
#     "password": os.getenv("DB_PASS", ""),
#     "database": os.getenv("DB_NAME", "kepay"),
#     "port": int(os.getenv("DB_PORT", 3306)),
#     "charset": "utf8mb4",
#     "use_unicode": True,
# }

# # Create connection pool
# try:
#     pool = pooling.MySQLConnectionPool(
#         pool_name=DB_POOL_NAME,
#         pool_size=DB_POOL_SIZE,
#         **DB_CONFIG
#     )
#     logger.info("Database connection pool created.")
# except Error as e:
#     logger.exception("Error creating DB pool: %s", e)
#     pool = None

# app = Flask(__name__, static_folder="static", template_folder="templates")
# app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev")


# def get_conn():
#     """Get a connection from the pool; raise RuntimeError if unavailable."""
#     if pool is None:
#         logger.error("DB pool is not initialized.")
#         raise RuntimeError("Database not available")
#     try:
#         return pool.get_connection()
#     except Error as e:
#         logger.exception("Failed to get DB connection: %s", e)
#         raise


# app.py
import os
import sqlite3
import logging
from io import BytesIO
from datetime import datetime, timedelta
import threading

from dotenv import load_dotenv
from flask import Flask, render_template, request, send_file, abort, jsonify, url_for, redirect, flash, g
import mysql.connector
from mysql.connector import pooling, Error
from weasyprint import HTML

# Load environment variables
load_dotenv()

# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Flask app
app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev")


# DB selection: "sqlite" or "mysql"
DB_TYPE = os.getenv("DB_TYPE", "sqlite").lower()
SQLITE_DB_PATH = os.getenv("SQLITE_DB_PATH", "payslip.db")

# --- MySQL pool configuration (kept for production) ---
DB_POOL_NAME = os.getenv("DB_POOL_NAME", "kepay_pool")
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", 5))

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASS", ""),
    "database": os.getenv("DB_NAME", "kepay"),
    "port": int(os.getenv("DB_PORT", 3306)),
    "charset": "utf8mb4",
    "use_unicode": True,
}

pool = None
if DB_TYPE != "sqlite":
    try:
        pool = pooling.MySQLConnectionPool(
            pool_name=DB_POOL_NAME,
            pool_size=DB_POOL_SIZE,
            **DB_CONFIG
        )
        logger.info("MySQL connection pool created.")
    except Error as e:
        logger.exception("Error creating MySQL pool: %s", e)
        pool = None
else:
    logger.info("DB_TYPE=sqlite, using local SQLite DB at %s", SQLITE_DB_PATH)

# --- SQLite helpers ---
def get_sqlite_conn():
    """Return a sqlite3 connection stored in flask.g for the request."""
    db_path = SQLITE_DB_PATH
    # ensure directory exists
    db_dir = os.path.dirname(db_path) or "."
    os.makedirs(db_dir, exist_ok=True)

    if 'sqlite_db' not in g:
        conn = sqlite3.connect(
            db_path,
            detect_types=sqlite3.PARSE_DECLTYPES,
            timeout=30,
            check_same_thread=False
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.sqlite_db = conn
    return g.sqlite_db

@app.teardown_appcontext
def close_sqlite_conn(exc):
    db = g.pop('sqlite_db', None)
    if db is not None:
        try:
            db.close()
        except Exception:
            pass


@app.teardown_appcontext
def close_sqlite_conn(exc):
    db = g.pop('sqlite_db', None)
    if db is not None:
        try:
            db.close()
        except Exception:
            pass


# app.py (near top, after app = Flask(__name__))
app.config["COMPANY_NAME"] = "My Company Ltd"
app.config["COMPANY_ADDRESS"] = "123 Nairobi Rd, Nairobi"
app.config["COMPANY_CONTACT"] = "+254 700 000000"
app.config["COMPANY_TAX_PIN"] = "P123456789A"
app.config["COMPANY_HR_CONTACT"] = "HR Dept"


# --- Unified get_conn dispatcher ---
def get_conn():
    """
    Return a DB connection object.
    - If DB_TYPE == "sqlite": returns a sqlite3.Connection (managed by teardown).
    - Otherwise: returns a mysql.connector connection from the pool (caller should close it).
    """
    if DB_TYPE == "sqlite":
        return get_sqlite_conn()
    # MySQL path
    if pool is None:
        logger.error("DB pool is not initialized.")
        raise RuntimeError("Database not available")
    try:
        return pool.get_connection()
    except Error as e:
        logger.exception("Failed to get DB connection: %s", e)
        raise

# --- Utility to normalize cursor results to list[dict] for both backends ---
def fetchall_dict(cur):
    """
    Convert cursor.fetchall() to list of dicts for both sqlite3.Row and mysql dict rows.
    Expects that for MySQL, cursor was created with dictionary=True.
    """
    rows = cur.fetchall()
    if not rows:
        return []
    # sqlite3.Row objects are not dicts but support mapping protocol
    first = rows[0]
    # sqlite3.Row type check
    if isinstance(first, sqlite3.Row):
        return [dict(r) for r in rows]
    # mysql connector with dictionary=True returns dict-like rows already
    return rows

# --- Example route: test DB connectivity ---
@app.route("/test-db")
def test_db():
    try:
        conn = get_conn()
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute("SELECT datetime('now') AS now")
            row = cur.fetchone()
            now = row["now"] if isinstance(row, sqlite3.Row) else row[0]
            # sqlite connection is closed at teardown
            return f"SQLite OK, server time: {now}"
        else:
            cur = conn.cursor()
            cur.execute("SELECT NOW()")
            now = cur.fetchone()[0]
            cur.close()
            conn.close()
            return f"MySQL OK, server time: {now}"
    except Exception as e:
        logger.exception("DB test failed: %s", e)
        return f"DB error: {e}", 500



# --- Updated add_employee route: integrates email + card generation ---
# --- Imports (add these near the top of app.py) ---
import os
import json
import sqlite3
import threading
import smtplib
from io import BytesIO
from email.message import EmailMessage
from datetime import datetime
from flask import Flask, render_template_string, url_for
app = Flask(__name__)

# If you use WeasyPrint for PDF generation, ensure it's imported
from weasyprint import HTML

# --- SMTP / email configuration (set via env vars) ---
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
EMAIL_FROM = os.getenv("EMAIL_FROM", SMTP_USER or "no-reply@example.com")
SEND_EMAILS = os.getenv("SEND_EMAILS", "true").lower() in ("1", "true", "yes")

# --- Helper: send welcome email (safe, logs errors) ---
def send_welcome_email(employee):
    """
    Send a welcome email to the new employee.
    `employee` is a dict with keys: first_name, last_name, email, employee_code, position.
    """
    to_addr = employee.get("email")
    if not to_addr:
        app.logger.warning("No email for %s; skipping welcome email", employee.get("employee_code"))
        return False

    subject = f"Welcome to the Company, {employee.get('first_name')}"
    body = f"""Hello {employee.get('first_name')} {employee.get('last_name')},

Congratulations — you have been hired for the position of {employee.get('position') or 'your role'}.
Your employee code is {employee.get('employee_code')}. Please keep this for your records.

Regards
HR Team
"""
    html_body = (
        f"<p>Hello <strong>{employee.get('first_name')} {employee.get('last_name')}</strong>,</p>"
        f"<p>Congratulations — you have been hired for the position of <strong>{employee.get('position') or 'your role'}</strong>.</p>"
        f"<p>Your employee code is <strong>{employee.get('employee_code')}</strong>.</p>"
        f"<p>Regards<br>HR Team</p>"
    )

    try:
        msg = EmailMessage()
        msg["From"] = EMAIL_FROM
        msg["To"] = to_addr
        msg["Subject"] = subject
        msg.set_content(body)
        msg.add_alternative(html_body, subtype="html")

        if not SEND_EMAILS:
            app.logger.info("SEND_EMAILS disabled; skipping sending email to %s", to_addr)
            return True

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as s:
            s.starttls()
            if SMTP_USER and SMTP_PASS:
                s.login(SMTP_USER, SMTP_PASS)
            s.send_message(msg)

        app.logger.info("Welcome email sent to %s", to_addr)
        return True
    except Exception as e:
        app.logger.exception("Failed to send welcome email to %s: %s", to_addr, e)
        return False

# --- Helper: render employee card HTML and generate PDF bytes ---
def render_employee_card_html(employee):
    tpl = """
    <!doctype html>
    <html>
    <head>
      <meta charset="utf-8"/>
      <style>
        body { font-family: Arial, sans-serif; margin: 0; padding: 0; }
        .card { width: 350px; border: 1px solid #ddd; padding: 16px; margin: 12px auto; }
        .logo { text-align: center; margin-bottom: 8px; font-weight:700; color:#333; }
        .emp-photo { width: 100px; height: 100px; background:#eee; border-radius:50%; margin: 0 auto 8px; }
        .name { text-align:center; font-size:18px; font-weight:700; margin-bottom:4px; }
        .meta { text-align:center; color:#555; margin-bottom:8px; }
        .details { font-size:14px; }
        .details dt { font-weight:700; }
        .details dd { margin:0 0 8px 0; }
      </style>
    </head>
    <body>
      <div class="card">
        <div class="logo">Company Name</div>
        <div class="emp-photo"></div>
        <div class="name">{{ first_name }} {{ last_name }}</div>
        <div class="meta">Employee Code: {{ employee_code }}</div>
        <dl class="details">
          <dt>Department</dt><dd>{{ department or '-' }}</dd>
          <dt>Position</dt><dd>{{ position or '-' }}</dd>
          <dt>Email</dt><dd>{{ email or '-' }}</dd>
        </dl>
      </div>
    </body>
    </html>
    """
    return render_template_string(tpl, **employee)

def generate_employee_card_pdf_bytes(employee):
    html = render_employee_card_html(employee)
    pdf_io = BytesIO()
    HTML(string=html).write_pdf(pdf_io)
    pdf_io.seek(0)
    return pdf_io.read()


@app.route("/")
def index():
    """Dashboard: list recent payslips and render dashboard template."""
    try:
        conn = get_conn()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT p.id AS payslip_id, e.first_name, e.last_name, e.employee_code,
                   pp.period_label, p.gross, p.net_pay, p.created_at
            FROM payslips p
            JOIN employees e ON p.employee_id = e.id
            JOIN payroll_periods pp ON p.payroll_period_id = pp.id
            ORDER BY p.created_at DESC
            LIMIT 100
            """
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
    except Exception as e:
        logger.exception("Error fetching payslips: %s", e)
        rows = []
    return render_template("dashboard.html", payslips=rows)

import json
import sqlite3
from datetime import datetime
from flask import request, jsonify, flash, redirect, url_for, render_template

# Helper: get param placeholder and lastrowid retrieval
def _param_style():
    return "sqlite" if DB_TYPE == "sqlite" else "mysql"

@app.route("/employees/next-code", methods=["GET"])
def next_employee_code():
    """Return a server-generated unique employee_code."""
    try:
        conn = get_conn()
    except RuntimeError:
        return jsonify({"ok": False, "error": "Database unavailable"}), 503

    try:
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            cur.execute("SELECT MAX(id) FROM employees")
            row = cur.fetchone()
            max_id = row[0] or 0
            next_seq = max_id + 1
            code = f"EMP-{datetime.utcnow().year}-{next_seq:05d}"
            conn.commit()
            cur.close()
            return jsonify({"ok": True, "code": code})
        else:
            cur = conn.cursor()
            cur.execute("SELECT MAX(id) FROM employees")
            row = cur.fetchone()
            max_id = row[0] or 0
            next_seq = max_id + 1
            code = f"EMP-{datetime.utcnow().year}-{next_seq:05d}"
            cur.close()
            conn.close()
            return jsonify({"ok": True, "code": code})
    except Exception as e:
        logger.exception("Failed to generate next employee code: %s", e)
        try:
            if DB_TYPE == "sqlite":
                conn.rollback()
        except Exception:
            pass
        try:
            if DB_TYPE != "sqlite":
                conn.close()
        except Exception:
            pass
        return jsonify({"ok": False, "error": "Failed to generate code"}), 500


# Add these imports near the top of your app.py (if not already present)



# --- Complete add_employee route (replace your existing route with this) ---
@app.route("/employees/add", methods=["POST"])
def add_employee():
    """
    Accepts JSON or form POST to create a new employee.
    Returns JSON {ok: true, id: <new_id>, employee_code: <code>, card_url: <url>} on success.
    """
    data = request.get_json(silent=True) or {k: v for k, v in request.form.items()}

    # Map and sanitize inputs
    employee_code = (data.get("employee_code") or "").strip() or None
    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    email = (data.get("email") or "").strip() or None
    position = (data.get("position") or "").strip() or None
    department = (data.get("department") or "").strip() or None

    # salary validation
    basic_salary = data.get("basic_salary")
    if basic_salary in (None, "", "null"):
        basic_salary = None
    else:
        try:
            basic_salary = float(basic_salary)
            if basic_salary < 0:
                return jsonify({"ok": False, "error": "basic_salary must be non-negative"}), 400
        except Exception:
            return jsonify({"ok": False, "error": "Invalid basic_salary"}), 400

    employment_date = data.get("employment_date") or None
    national_id = (data.get("national_id") or "").strip() or None
    kra_pin = (data.get("kra_pin") or "").strip() or None
    nssf_no = (data.get("nssf_no") or "").strip() or None
    nhif_no = (data.get("nhif_no") or "").strip() or None
    bank_name = (data.get("bank_name") or "").strip() or None
    bank_account = (data.get("bank_account") or "").strip() or None
    deductions_csv = (data.get("deductions_csv") or "").strip() or None
    metadata = json.dumps(data.get("metadata")) if data.get("metadata") is not None else None

    # Basic validation
    if not first_name or not last_name or not email:
        return jsonify({"ok": False, "error": "First name, last name and email are required."}), 400

    try:
        conn = get_conn()
    except RuntimeError as e:
        app.logger.error("DB not available when adding employee: %s", e)
        return jsonify({"ok": False, "error": "Database not available. Contact admin."}), 503

    # If no employee_code provided, generate one server-side (transactional)
    if not employee_code:
        try:
            if DB_TYPE == "sqlite":
                cur = conn.cursor()
                cur.execute("BEGIN IMMEDIATE")
                cur.execute("SELECT MAX(id) FROM employees")
                row = cur.fetchone()
                max_id = (row[0] or 0) if row else 0
                next_seq = max_id + 1
                employee_code = f"EMP-{datetime.utcnow().year}-{next_seq:05d}"
            else:
                cur = conn.cursor()
                cur.execute("SELECT MAX(id) FROM employees")
                row = cur.fetchone()
                max_id = (row[0] or 0) if row else 0
                next_seq = max_id + 1
                employee_code = f"EMP-{datetime.utcnow().year}-{next_seq:05d}"
        except Exception as e:
            app.logger.exception("Failed to generate employee_code: %s", e)
            try:
                if DB_TYPE == "sqlite":
                    conn.rollback()
            except Exception:
                pass
            try:
                if DB_TYPE != "sqlite":
                    conn.close()
            except Exception:
                pass
            return jsonify({"ok": False, "error": "Failed to generate employee code"}), 500

    try:
        # Insert employee
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO employees
                (employee_code, first_name, last_name, email, position, department, basic_salary,
                 employment_date, national_id, kra_pin, nssf_no, nhif_no, bank_name, bank_account,
                 deductions_csv, metadata, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
                """,
                (
                    employee_code, first_name, last_name, email, position, department, basic_salary,
                    employment_date, national_id, kra_pin, nssf_no, nhif_no, bank_name, bank_account,
                    deductions_csv, metadata
                )
            )
            new_id = cur.lastrowid
            conn.commit()
            cur.close()
        else:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO employees
                (employee_code, first_name, last_name, email, position, department, basic_salary,
                 employment_date, national_id, kra_pin, nssf_no, nhif_no, bank_name, bank_account,
                 deductions_csv, metadata, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
                """,
                (
                    employee_code, first_name, last_name, email, position, department, basic_salary,
                    employment_date, national_id, kra_pin, nssf_no, nhif_no, bank_name, bank_account,
                    deductions_csv, metadata
                )
            )
            try:
                new_id = cur.lastrowid
            except Exception:
                new_id = None
            conn.commit()
            cur.close()
            conn.close()

        # --- after successful insert and commit ---
        employee = {
            "id": new_id,
            "employee_code": employee_code,
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "position": position,
            "department": department,
            "basic_salary": basic_salary,
        }

        # Send welcome email in background so request returns quickly
        try:
            threading.Thread(target=send_welcome_email, args=(employee,), daemon=True).start()
        except Exception:
            app.logger.exception("Failed to start background email thread for %s", employee_code)

        # Optional: generate employee card PDF synchronously (or spawn background task)
        try:
            pdf_bytes = generate_employee_card_pdf_bytes(employee)
            card_path = os.path.join(app.static_folder or "static", "cards")
            os.makedirs(card_path, exist_ok=True)
            filename = f"employee_card_{employee_code}.pdf"
            with open(os.path.join(card_path, filename), "wb") as f:
                f.write(pdf_bytes)
            card_url = url_for("static", filename=f"cards/{filename}")
        except Exception:
            app.logger.exception("Failed to generate employee card for %s", employee_code)
            card_url = None

        # Return response including optional card URL
        app.logger.info("Added employee id=%s code=%s", new_id, employee_code)
        return jsonify({"ok": True, "id": new_id, "employee_code": employee_code, "card_url": card_url}), 201

    except Exception as exc:
        app.logger.exception("Failed to add employee: %s", exc)
        # handle unique constraint on employee_code
        is_integrity = False
        if isinstance(exc, sqlite3.IntegrityError):
            is_integrity = True
        else:
            try:
                if hasattr(exc, "errno") and exc.errno == 1062:
                    is_integrity = True
            except Exception:
                pass

        try:
            if DB_TYPE == "sqlite" and "conn" in locals():
                conn.rollback()
        except Exception:
            pass
        try:
            if DB_TYPE != "sqlite" and "conn" in locals():
                conn.close()
        except Exception:
            pass

        if is_integrity:
            return jsonify({"ok": False, "error": "Employee code already exists"}), 409

        return jsonify({"ok": False, "error": "Server error"}), 500


@app.route("/employees/new", methods=["POST"])
def add_employee_form():
    resp = add_employee()
    status = getattr(resp, "status_code", 500)
    if status in (200, 201):
        flash("Employee added successfully.", "success")
    else:
        flash("Failed to add employee.", "danger")
    return redirect(url_for("employees"))


@app.route("/employees", methods=["GET"])
def employees():
    rows = []
    try:
        conn = get_conn()
    except RuntimeError as e:
        logger.error("DB not available when listing employees: %s", e)
        flash("Database unavailable. Please try again later.", "danger")
        return render_template("employees.html", employees=[])

    try:
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute("SELECT id, employee_code, first_name, last_name, department, position, basic_salary, created_at FROM employees ORDER BY last_name LIMIT 500")
            fetched = cur.fetchall()
            # convert sqlite rows to dicts if row_factory not set
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r)) for r in fetched]
            cur.close()
        else:
            dict_cur = conn.cursor(dictionary=True)
            dict_cur.execute("SELECT id, employee_code, first_name, last_name, department, position, basic_salary, created_at FROM employees ORDER BY last_name LIMIT 500")
            rows = dict_cur.fetchall()
            dict_cur.close()
            conn.close()
    except Exception as e:
        logger.exception("Error fetching employees: %s", e)
        flash("Failed to load employees.", "danger")
        rows = []

        # inside employees() before render_template(...)
    next_code_url = url_for('next_employee_code') if 'next_employee_code' in app.view_functions else None
    return render_template("employees.html", employees=rows, next_code_url=next_code_url)


    # return render_template("employees.html", employees=rows)


@app.route("/employee/<int:employee_id>", endpoint="employee_profile")
def employee_profile(employee_id):
    try:
        conn = get_conn()
    except Exception as e:
        logger.error("DB not available when fetching employee %s: %s", employee_id, e)
        abort(503, "Database unavailable")

    try:
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute(
                "SELECT id, employee_code, first_name, last_name, email, position, department, basic_salary, created_at "
                "FROM employees WHERE id = ?",
                (employee_id,)
            )
            row = cur.fetchone()
            cur.close()
            if not row:
                abort(404, "Employee not found")
            emp = dict(row) if isinstance(row, sqlite3.Row) else dict(zip([d[0] for d in cur.description], row))
        else:
            cur = conn.cursor(dictionary=True)
            cur.execute(
                "SELECT id, employee_code, first_name, last_name, email, position, department, basic_salary, created_at "
                "FROM employees WHERE id = %s",
                (employee_id,)
            )
            emp = cur.fetchone()
            cur.close()
            conn.close()
            if not emp:
                abort(404, "Employee not found")

        # normalize created_at
        if emp.get("created_at") and isinstance(emp["created_at"], datetime):
            emp["created_at"] = emp["created_at"].strftime("%Y-%m-%d %H:%M:%S")

        # card URL if exists
        card_filename = f"cards/employee_card_{emp.get('employee_code')}.pdf" if emp.get("employee_code") else None
        card_path = os.path.join(app.static_folder or "static", card_filename) if card_filename else None
        card_url = url_for("static", filename=card_filename) if card_path and os.path.exists(card_path) else None

        return render_template("employee_profile.html", employee=emp, card_url=card_url)

    except Exception:
        logger.exception("Error loading employee %s", employee_id)
        try:
            if DB_TYPE != "sqlite":
                conn.close()
        except Exception:
            pass
        abort(500, "Server error")



@app.route("/leave/requests")
def leave_requests():
    """Leave requests page."""
    try:
        conn = get_conn()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT id, employee_id, start_date, end_date, status, reason FROM leave_requests ORDER BY created_at DESC LIMIT 200")
        rows = cur.fetchall()
        cur.close()
        conn.close()
    except Exception as e:
        logger.exception("Error fetching leave requests: %s", e)
        rows = []
    return render_template("leave_requests.html", requests=rows)


# from flask import render_template, request
# # make sure get_conn(), logger are defined in app.py already

# @app.route("/payslips")
# def payslips():
#     """
#     Render payslips page and pass `payslips` and `periods_list` to the template.
#     Works with both sqlite and mysql.
#     """
#     payslips = []
#     periods_list = []
#     try:
#         conn = get_conn()

#         # create cursor appropriate for backend
#         if DB_TYPE == "sqlite":
#             cur = conn.cursor()
#         else:
#             cur = conn.cursor(dictionary=True)

#         # 1) Load recent payslips (adjust LIMIT as needed)
#         cur.execute(
#             """
#             SELECT p.id AS payslip_id,
#                    p.employee_id,
#                    e.employee_code,
#                    e.first_name,
#                    e.last_name,
#                    e.email,
#                    e.department,
#                    p.gross,
#                    p.net_pay,
#                    pp.period_label,
#                    p.created_at
#             FROM payslips p
#             JOIN employees e ON p.employee_id = e.id
#             LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
#             ORDER BY p.created_at DESC
#             LIMIT 500
#             """
#         )
#         rows = cur.fetchall() or []
#         if DB_TYPE == "sqlite":
#             payslips = [dict(r) for r in rows]
#         else:
#             payslips = rows

#         # 2) Load payroll periods for the dropdown
#         cur.execute(
#             """
#             SELECT id, period_label, period_start
#             FROM payroll_periods
#             ORDER BY period_start DESC
#             LIMIT 200
#             """
#         )
#         rows = cur.fetchall() or []
#         if DB_TYPE == "sqlite":
#             periods_list = [dict(r) for r in rows]
#         else:
#             periods_list = rows

#         # close cursor and connection for MySQL; sqlite connection is request-scoped
#         cur.close()
#         if DB_TYPE != "sqlite":
#             conn.close()

#     except Exception as e:
#         logger.exception("Error fetching payslips or periods: %s", e)
#         # keep payslips and periods_list as empty lists on error

#     return render_template("payslips.html", payslips=payslips, periods_list=periods_list)



from flask import render_template, request, abort
# ensure get_conn(), DB_TYPE, and logger are defined elsewhere in app.py

@app.route("/payslips")
def payslips():
    """
    Render payslips page and pass `payslips`, `periods_list`, and `recent_employees` to the template.
    Works with both sqlite and mysql.
    """
    payslips = []
    periods_list = []
    recent_employees = []

    try:
        conn = get_conn()

        # create cursor appropriate for backend
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
        else:
            cur = conn.cursor(dictionary=True)

        # 1) Load recent payslips (adjust LIMIT as needed)
        cur.execute(
            """
            SELECT p.id AS payslip_id,
                   p.employee_id,
                   e.employee_code,
                   e.first_name,
                   e.last_name,
                   e.email,
                   e.department,
                   p.gross,
                   p.net_pay,
                   pp.period_label,
                   p.created_at
            FROM payslips p
            JOIN employees e ON p.employee_id = e.id
            LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
            ORDER BY p.created_at DESC
            LIMIT 500
            """
        )
        rows = cur.fetchall() or []
        payslips = [dict(r) for r in rows] if DB_TYPE == "sqlite" else rows

        # 2) Load payroll periods for the dropdown
        cur.execute(
            """
            SELECT id, period_label, period_start
            FROM payroll_periods
            ORDER BY period_start DESC
            LIMIT 200
            """
        )
        rows = cur.fetchall() or []
        periods_list = [dict(r) for r in rows] if DB_TYPE == "sqlite" else rows

        # 3) Load recent employees (so newly added employees are visible even before payslips exist)
        cur.execute(
            """
            SELECT id, employee_code, first_name, last_name, email, department, position, created_at
            FROM employees
            ORDER BY id DESC
            LIMIT 20
            """
        )
        rows = cur.fetchall() or []
        recent_employees = [dict(r) for r in rows] if DB_TYPE == "sqlite" else rows

        # cleanup
        cur.close()
        if DB_TYPE != "sqlite":
            conn.close()

    except Exception as e:
        logger.exception("Error fetching payslips, periods or recent employees: %s", e)
        # keep lists empty on error

    return render_template(
        "payslips.html",
        payslips=payslips,
        periods_list=periods_list,
        recent_employees=recent_employees,
    )


@app.route("/payslip/<int:payslip_id>")
def view_payslip(payslip_id):
    """Render payslip HTML for viewing in browser."""
    payslip = _fetch_payslip(payslip_id)
    if not payslip:
        abort(404, "Payslip not found")
    if payslip.get("created_at") and isinstance(payslip["created_at"], datetime):
        payslip["created_at"] = payslip["created_at"].strftime("%Y-%m-%d %H:%M:%S")
    return render_template("payslip.html", payslip=payslip)


from io import BytesIO
from flask import render_template, request, send_file, abort, current_app
from weasyprint import HTML

@app.route("/payslip/<int:payslip_id>/pdf")
def payslip_pdf(payslip_id):
    payslip = _fetch_payslip(payslip_id)
    if not payslip:
        abort(404, "Payslip not found")

    # Build a company dict from config with sensible defaults
    cfg = current_app.config
    company = {
        "name": cfg.get("COMPANY_NAME", "KePay Payroll Manager"),
        "address": cfg.get("COMPANY_ADDRESS", ""),
        "contact": cfg.get("COMPANY_CONTACT", ""),
        "tax_pin": cfg.get("COMPANY_TAX_PIN", ""),
        "hr_contact": cfg.get("COMPANY_HR_CONTACT", ""),
    }

    # Safe filename
    safe_code = "".join(c for c in str(payslip.get("employee_code", "")) if c.isalnum() or c in ("-", "_")).strip() or "employee"
    filename = f"payslip_{safe_code}_{payslip_id}.pdf"

    html = render_template("payslip.html", payslip=payslip, company=company)
    pdf_io = BytesIO()
    HTML(string=html, base_url=request.url_root).write_pdf(pdf_io)
    pdf_io.seek(0)
    return send_file(pdf_io, mimetype="application/pdf", as_attachment=True, download_name=filename)


import sqlite3
from datetime import datetime

def _fetch_payslip(payslip_id):
    """
    Return a dict with payslip columns plus employee_code, first_name, last_name, email, period_label.
    Normalizes datetime fields to strings.
    """
    try:
        conn = get_conn()
    except Exception as e:
        logger.exception("DB connection failed: %s", e)
        return None

    try:
        if DB_TYPE == "sqlite":
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(
                """
                SELECT p.*,
                       COALESCE(e.employee_code, '') AS employee_code,
                       COALESCE(e.first_name, '') AS first_name,
                       COALESCE(e.last_name, '') AS last_name,
                       COALESCE(e.email, '') AS email,
                       COALESCE(pp.period_label, '') AS period_label
                FROM payslips p
                LEFT JOIN employees e ON p.employee_id = e.id
                LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
                WHERE p.id = ?
                """,
                (payslip_id,)
            )
            row = cur.fetchone()
            cur.close()
            if not row:
                return None
            result = dict(row)

        else:
            cur = conn.cursor(dictionary=True)
            cur.execute(
                """
                SELECT p.*,
                       COALESCE(e.employee_code, '') AS employee_code,
                       COALESCE(e.first_name, '') AS first_name,
                       COALESCE(e.last_name, '') AS last_name,
                       COALESCE(e.email, '') AS email,
                       COALESCE(pp.period_label, '') AS period_label
                FROM payslips p
                LEFT JOIN employees e ON p.employee_id = e.id
                LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
                WHERE p.id = %s
                """,
                (payslip_id,)
            )
            row = cur.fetchone()
            cur.close()
            if DB_TYPE != "sqlite":
                conn.close()
            if not row:
                return None
            result = row

        # Normalize datetimes to strings for template safety
        for k in ("created_at", "updated_at"):
            v = result.get(k)
            if isinstance(v, datetime):
                result[k] = v.strftime("%Y-%m-%d %H:%M:%S")

        # Ensure deduction fields exist (defaults to 0.0)
        for fld in ("gross", "paye", "shif", "nssf", "housing_levy", "net_pay"):
            if fld not in result or result.get(fld) is None:
                result[fld] = 0.0

        # Ensure employee fields exist
        result.setdefault("employee_code", "")
        result.setdefault("first_name", "")
        result.setdefault("last_name", "")
        result.setdefault("email", "")
        result.setdefault("period_label", "")

        return result

    except Exception as e:
        logger.exception("Error fetching payslip %s: %s", payslip_id, e)
        try:
            if DB_TYPE != "sqlite":
                conn.close()
        except Exception:
            pass
        return None




@app.route("/api/dashboard/data")
def api_dashboard_data():
    """
    Return JSON used by the dashboard charts.
    If DB is available, compute real aggregates; otherwise return sample data.
    """
    try:
        conn = get_conn()
        cur = conn.cursor(dictionary=True)

        # Stats
        cur.execute("SELECT COUNT(*) AS employees FROM employees")
        employees = cur.fetchone().get("employees", 0)

        cur.execute("SELECT SUM(gross) AS payroll_total, SUM(gross - net_pay) AS deductions_total FROM payslips")
        sums = cur.fetchone() or {}
        payroll_total = sums.get("payroll_total") or 0
        deductions_total = sums.get("deductions_total") or 0

        # Deduction breakdown (example: group by deduction type table)
        # If you have a deductions table, adapt this query. Here we return sample breakdown.
        deduction_labels = ["PAYE", "NSSF", "NHIF", "Housing Levy"]
        deduction_values = [int(deductions_total * 0.35), int(deductions_total * 0.25), int(deductions_total * 0.25), int(deductions_total * 0.15)]

        # Trend: last 6 months gross/net (sample from payslips)
        cur.execute(
            """
            SELECT DATE_FORMAT(pp.period_start, '%%b %%Y') AS month_label,
                   SUM(p.gross) AS gross_sum, SUM(p.net_pay) AS net_sum
            FROM payslips p
            JOIN payroll_periods pp ON p.payroll_period_id = pp.id
            GROUP BY pp.period_start
            ORDER BY pp.period_start DESC
            LIMIT 6
            """
        )
        rows = cur.fetchall() or []
        rows = list(reversed(rows))
        months = [r["month_label"] for r in rows] or ["Jan","Feb","Mar","Apr","May","Jun"]
        gross = [int(r.get("gross_sum") or 0) for r in rows] or [500000,520000,510000,530000,540000,550000]
        net = [int(r.get("net_sum") or 0) for r in rows] or [470000,490000,480000,500000,510000,520000]

        cur.close()
        conn.close()

        return jsonify({
            "stats": {
                "employees": employees,
                "payroll_total": payroll_total,
                "deductions_total": deductions_total,
                "pending_leave": 0
            },
            "deductionBreakdown": {"labels": deduction_labels, "values": deduction_values},
            "trend": {"months": months, "gross": gross, "net": net}
        })
    except Exception as e:
        logger.exception("Error building dashboard data: %s", e)
        # Fallback sample data
        return jsonify({
            "stats": {"employees": 128, "payroll_total": 3456000, "deductions_total": 456000, "pending_leave": 3},
            "deductionBreakdown": {"labels": ["PAYE","NSSF","NHIF","Other"], "values": [120000,90000,150000,96000]},
            "trend": {"months": ["Jan","Feb","Mar","Apr","May","Jun"], "gross": [500000,520000,510000,530000,540000,550000], "net": [470000,490000,480000,500000,510000,520000]}
        })



from datetime import datetime, timedelta

@app.route("/payroll")
def payroll():
    """
    Payroll overview page: lists recent payroll periods with aggregates.
    Passes months, current_year and now_month so templates don't call datetime().
    """
    try:
        conn = get_conn()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT
              pp.id AS period_id,
              pp.period_label,
              pp.period_start,
              pp.period_end,
              pp.status,
              COALESCE(SUM(p.gross), 0) AS gross_total,
              COALESCE(SUM(p.gross - p.net_pay), 0) AS deductions_total,
              COALESCE(SUM(p.net_pay), 0) AS net_total,
              COUNT(DISTINCT p.employee_id) AS employee_count,
              pp.processed_at
            FROM payroll_periods pp
            LEFT JOIN payslips p ON p.payroll_period_id = pp.id
            GROUP BY pp.id
            ORDER BY pp.period_start DESC
            LIMIT 50
            """
        )
        periods = cur.fetchall()
        cur.close()
        conn.close()
    except Exception as e:
        logger.exception("Error fetching payroll periods: %s", e)
        periods = []

    # Normalize processed_at to datetime objects if strings (optional)
    for p in periods:
        pa = p.get("processed_at")
        if pa and isinstance(pa, str):
            try:
                p["processed_at"] = datetime.fromisoformat(pa)
            except Exception:
                p["processed_at"] = None

    # Build months list and current year for the modal select
    months = [(i, datetime(2000, i, 1).strftime("%B")) for i in range(1, 13)]
    current_year = datetime.utcnow().year
    now_month = datetime.utcnow().month

    return render_template(
        "payroll.html",
        periods=periods,
        months=months,
        current_year=current_year,
        now_month=now_month
    )


@app.route("/payroll/new", methods=["POST"])
def payroll_new():
    """
    Create a new payroll period.
    Accepts JSON or form data: { month: int, year: int }.
    """
    try:
        data = request.get_json(silent=True) or request.form or {}
        month = int(data.get("month", 0))
        year = int(data.get("year", 0))
        if not (1 <= month <= 12) or year < 2000:
            return jsonify({"ok": False, "error": "Invalid month or year"}), 400

        period_label = datetime(year, month, 1).strftime("%B %Y")
        period_start = datetime(year, month, 1).date()
        # last day of month
        if month == 12:
            period_end = (datetime(year + 1, 1, 1) - timedelta(days=1)).date()
        else:
            period_end = (datetime(year, month + 1, 1) - timedelta(days=1)).date()

        conn = get_conn()
        cur = conn.cursor()
        # prevent duplicate
        cur.execute("SELECT id FROM payroll_periods WHERE period_label = %s LIMIT 1", (period_label,))
        if cur.fetchone():
            cur.close()
            conn.close()
            return jsonify({"ok": False, "error": "Payroll period already exists"}), 409

        cur.execute(
            """
            INSERT INTO payroll_periods (period_label, period_start, period_end, status, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (period_label, period_start, period_end, "draft")
        )
        new_id = cur.lastrowid
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"ok": True, "id": new_id, "label": period_label}), 201
    except Exception as e:
        logger.exception("Failed to create payroll period: %s", e)
        return jsonify({"ok": False, "error": "Server error"}), 500


@app.route("/api/payroll/run", methods=["POST"])
def run_payroll():
    """Start payroll run (placeholder). In production, protect this endpoint."""
    try:
        data = request.get_json(silent=True) or {}
        period = data.get("period")
        logger.info("Payroll run requested for period: %s by %s", period, request.remote_addr)
        # TODO: enqueue background job here
        return jsonify({"status": "accepted", "message": "Payroll run started"}), 202
    except Exception as e:
        logger.exception("Failed to start payroll run: %s", e)
        return jsonify({"error": "failed to start payroll run"}), 500


def _fetch_payslip(payslip_id):
    try:
        conn = get_conn()
    except Exception as e:
        logger.error("DB not available when fetching payslip %s: %s", payslip_id, e)
        return None

    try:
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute("SELECT * FROM payslips WHERE id = ?", (payslip_id,))
            row = cur.fetchone()
            cur.close()
            if not row:
                logger.info("Payslip %s not found (sqlite).", payslip_id)
                return None
            # sqlite3.Row -> dict
            if isinstance(row, sqlite3.Row):
                return dict(row)
            # fallback if tuple
            cols = [d[0] for d in cur.description] if cur.description else []
            return dict(zip(cols, row)) if cols else None

        else:
            cur = conn.cursor(dictionary=True)
            cur.execute("SELECT * FROM payslips WHERE id = %s", (payslip_id,))
            row = cur.fetchone()
            cur.close()
            conn.close()
            if not row:
                logger.info("Payslip %s not found (mysql).", payslip_id)
                return None
            return row

    except Exception as exc:
        logger.exception("Error fetching payslip %s: %s", payslip_id, exc)
        try:
            if DB_TYPE != "sqlite":
                conn.close()
        except Exception:
            pass
        return None


# Leave API endpoints for the UI

@app.route("/api/leave/types")
def api_leave_types():
    """Return available leave types (could be read from DB)."""
    types = [
        {"id": "annual", "label": "Annual Leave"},
        {"id": "sick", "label": "Sick Leave"},
        {"id": "maternity", "label": "Maternity Leave"},
        {"id": "paternity", "label": "Paternity Leave"},
        {"id": "compassionate", "label": "Compassionate Leave"},
        {"id": "unpaid", "label": "Unpaid Leave"},
        {"id": "other", "label": "Other"}
    ]
    return jsonify({"ok": True, "types": types})

@app.route("/api/employee/<int:employee_id>")
def api_employee(employee_id):
    """Return basic employee info for the modal autofill."""
    try:
        conn = get_conn()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT id, employee_code, first_name, last_name, email, department, position FROM employees WHERE id = %s LIMIT 1", (employee_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if not row:
            return jsonify({"ok": False, "error": "Not found"}), 404
        return jsonify({"ok": True, "employee": row})
    except Exception as e:
        logger.exception("Error fetching employee %s: %s", employee_id, e)
        return jsonify({"ok": False, "error": "Server error"}), 500

@app.route("/api/leave/request", methods=["POST"])
def api_leave_request():
    """
    Accepts JSON:
    { employee_id, leave_type, start_date, end_date, reason, days }
    Inserts into leave_requests table (adjust columns to your schema).
    """
    try:
        data = request.get_json(silent=True) or {}
        employee_id = int(data.get("employee_id", 0))
        leave_type = data.get("leave_type", "").strip()
        start_date = data.get("start_date")
        end_date = data.get("end_date")
        reason = data.get("reason", "").strip()
        days = int(data.get("days") or 0)

        if not employee_id or not leave_type or not start_date or not end_date:
            return jsonify({"ok": False, "error": "Missing required fields"}), 400

        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO leave_requests (employee_id, leave_type, start_date, end_date, days, reason, status, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
            """,
            (employee_id, leave_type, start_date, end_date, days, reason, "pending")
        )
        new_id = cur.lastrowid
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"ok": True, "id": new_id}), 201
    except Exception as e:
        logger.exception("Failed to create leave request: %s", e)
        return jsonify({"ok": False, "error": "Server error"}), 500


# Payslips API endpoints

# @app.route("/api/payslips/search")
# def api_payslips_search():
#     """
#     Query params:
#       q         - free text search (employee name, code, email)
#       period_id - optional payroll_period id to filter
#       limit     - optional integer
#     Returns JSON { ok: true, results: [...] }
#     """
#     q = (request.args.get("q") or "").strip()
#     period_id = request.args.get("period_id")
#     limit = int(request.args.get("limit") or 200)
#     try:
#         conn = get_conn()
#         cur = conn.cursor(dictionary=True)
#         if q:
#             like = f"%{q}%"
#             cur.execute(
#                 """
#                 SELECT p.id AS payslip_id, e.id AS employee_id, e.employee_code, e.first_name, e.last_name,
#                        pp.period_label, p.gross, p.net_pay, p.created_at
#                 FROM payslips p
#                 JOIN employees e ON p.employee_id = e.id
#                 JOIN payroll_periods pp ON p.payroll_period_id = pp.id
#                 WHERE e.employee_code LIKE %s OR e.first_name LIKE %s OR e.last_name LIKE %s OR CONCAT(e.first_name,' ',e.last_name) LIKE %s
#                 ORDER BY p.created_at DESC
#                 LIMIT %s
#                 """,
#                 (like, like, like, like, limit)
#             )
#         elif period_id:
#             cur.execute(
#                 """
#                 SELECT p.id AS payslip_id, e.id AS employee_id, e.employee_code, e.first_name, e.last_name,
#                        pp.period_label, p.gross, p.net_pay, p.created_at
#                 FROM payslips p
#                 JOIN employees e ON p.employee_id = e.id
#                 JOIN payroll_periods pp ON p.payroll_period_id = pp.id
#                 WHERE pp.id = %s
#                 ORDER BY p.created_at DESC
#                 LIMIT %s
#                 """,
#                 (period_id, limit)
#             )
#         else:
#             cur.execute(
#                 """
#                 SELECT p.id AS payslip_id, e.id AS employee_id, e.employee_code, e.first_name, e.last_name,
#                        pp.period_label, p.gross, p.net_pay, p.created_at
#                 FROM payslips p
#                 JOIN employees e ON p.employee_id = e.id
#                 JOIN payroll_periods pp ON p.payroll_period_id = pp.id
#                 ORDER BY p.created_at DESC
#                 LIMIT %s
#                 """,
#                 (limit,)
#             )
#         rows = cur.fetchall()
#         cur.close()
#         conn.close()
#         return jsonify({"ok": True, "results": rows})
#     except Exception as e:
#         logger.exception("Payslip search failed: %s", e)
#         return jsonify({"ok": False, "error": "Server error"}), 500


# @app.route("/api/payslips/generate", methods=["POST"])
# def api_payslips_generate():
#     """
#     Simple endpoint to trigger payslip generation for a payroll_period.
#     Expects JSON { period_id: int }.
#     In production this should enqueue a background job.
#     """
#     try:
#         data = request.get_json(silent=True) or {}
#         period_id = int(data.get("period_id", 0))
#         if not period_id:
#             return jsonify({"ok": False, "error": "Missing period_id"}), 400

#         # Placeholder: mark payroll_period as processing or enqueue job
#         conn = get_conn()
#         cur = conn.cursor()
#         cur.execute("UPDATE payroll_periods SET status = %s WHERE id = %s", ("processing", period_id))
#         conn.commit()
#         cur.close()
#         conn.close()

#         # Return accepted; UI will poll /payslips or /payroll for updates
#         return jsonify({"ok": True, "message": "Payslip generation started"}), 202
#     except Exception as e:
#         logger.exception("Failed to start payslip generation: %s", e)
#         return jsonify({"ok": False, "error": "Server error"}), 500


@app.route("/api/payslips/search")
def api_payslips_search():
    """
    Query params:
      q         - free text search (employee name, code, email)
      period_id - optional payroll_period id to filter
      limit     - optional integer (default 200)
    Returns JSON { ok: true, results: [...] }
    """
    q = (request.args.get("q") or "").strip()
    period_id = request.args.get("period_id")
    try:
        limit = int(request.args.get("limit") or 200)
    except (TypeError, ValueError):
        limit = 200

    try:
        conn = get_conn()

        # Base SQL selecting deduction columns
        sql = """
        SELECT p.id AS payslip_id,
               p.employee_id,
               e.employee_code,
               e.first_name,
               e.last_name,
               e.department,
               pp.period_label,
               p.gross,
               COALESCE(p.paye, 0) AS paye,
               COALESCE(p.shif, 0) AS shif,
               COALESCE(p.nssf, 0) AS nssf,
               COALESCE(p.housing_levy, 0) AS housing_levy,
               p.net_pay,
               p.created_at
        FROM payslips p
        JOIN employees e ON p.employee_id = e.id
        LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
        WHERE 1=1
        """

        params = []

        # Add filters for q and period_id using DB-specific placeholders
        if q:
            like = f"%{q}%"
            if DB_TYPE == "sqlite":
                sql += " AND (e.employee_code LIKE ? OR e.first_name LIKE ? OR e.last_name LIKE ? OR (e.first_name || ' ' || e.last_name) LIKE ?)"
                params.extend([like, like, like, like])
            else:
                sql += " AND (e.employee_code LIKE %s OR e.first_name LIKE %s OR e.last_name LIKE %s OR CONCAT(e.first_name, ' ', e.last_name) LIKE %s)"
                params.extend([like, like, like, like])

        if period_id:
            if DB_TYPE == "sqlite":
                sql += " AND pp.id = ?"
                params.append(period_id)
            else:
                sql += " AND pp.id = %s"
                params.append(period_id)

        # Order and limit
        if DB_TYPE == "sqlite":
            sql += " ORDER BY p.created_at DESC LIMIT ?"
            params.append(limit)
            cur = conn.cursor()
            cur.execute(sql, params)
            rows = cur.fetchall()
            cols = [c[0] for c in cur.description]
            results = []
            for r in rows:
                # r may be sqlite3.Row or tuple; convert to dict
                try:
                    results.append(dict(r))
                except Exception:
                    results.append({cols[i]: r[i] for i in range(len(cols))})
            cur.close()
            # sqlite connection is managed by teardown; do not close here
        else:
            # MySQL path
            sql += " ORDER BY p.created_at DESC LIMIT %s"
            params.append(limit)
            cur = conn.cursor(dictionary=True)
            cur.execute(sql, params)
            results = cur.fetchall()
            cur.close()
            conn.close()

        return jsonify({"ok": True, "results": results})
    except Exception as e:
        logger.exception("Payslip search failed: %s", e)
        return jsonify({"ok": False, "error": "Server error"}), 500


@app.route("/api/payslips/generate", methods=["POST"])
def api_payslips_generate():
    """
    Simple endpoint to trigger payslip generation for a payroll_period.
    Expects JSON { period_id: int }.
    In production this should enqueue a background job.
    """
    try:
        data = request.get_json(silent=True) or {}
        try:
            period_id = int(data.get("period_id", 0))
        except (TypeError, ValueError):
            period_id = 0

        if not period_id:
            return jsonify({"ok": False, "error": "Missing period_id"}), 400

        conn = get_conn()
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute("UPDATE payroll_periods SET status = ? WHERE id = ?", ("processing", period_id))
            conn.commit()
            cur.close()
            # sqlite connection closed by teardown
        else:
            cur = conn.cursor()
            cur.execute("UPDATE payroll_periods SET status = %s WHERE id = %s", ("processing", period_id))
            conn.commit()
            cur.close()
            conn.close()

        # In a real app you would enqueue a background job here to create payslips.
        return jsonify({"ok": True, "message": "Payslip generation started"}), 202
    except Exception as e:
        logger.exception("Failed to start payslip generation: %s", e)
        return jsonify({"ok": False, "error": "Server error"}), 500



# --- Reports routes (add to app.py) ---

import io
import csv
import json
import os
from datetime import datetime
# from flask import Response, send_from_directory, safe_join, g


# -------------------------
# Reports: create, list, download, saved page
# -------------------------
def _insert_report_record(name, rtype, params, file_path, created_by=None, status="ready", notes=None):
    """Insert a report metadata record and return new id."""
    params_json = json.dumps(params or {})
    conn = get_conn()
    try:
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO reports (name, type, params, file_path, created_by, status, notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))",
                (name, rtype, params_json, file_path, created_by, status, notes)
            )
            conn.commit()
            new_id = cur.lastrowid
            cur.close()
        else:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO reports (name, type, params, file_path, created_by, status, notes, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())",
                (name, rtype, params_json, file_path, created_by, status, notes)
            )
            new_id = cur.lastrowid
            conn.commit()
            cur.close()
            conn.close()
        return new_id
    except Exception:
        try:
            cur.close()
        except Exception:
            pass
        try:
            if DB_TYPE != "sqlite":
                conn.close()
        except Exception:
            pass
        raise

@app.route("/reports")
def reports_page():
    """Main interactive reports page (uses templates/reports.html)."""
    return render_template("reports.html")

@app.route("/reports/saved")
def reports_saved_page():
    """Saved reports listing page."""
    return render_template("reports_saved.html")

@app.route("/api/reports/create", methods=["POST"])
def api_reports_create():
    """
    Create a report metadata record.
    Body JSON: { name, type, params (dict), file_path (optional), created_by (optional), status (optional), notes (optional) }
    """
    try:
        payload = request.get_json(silent=True) or {}
        name = payload.get("name") or f"report-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        rtype = payload.get("type") or "payslips"
        params = payload.get("params") or {}
        file_path = payload.get("file_path")
        created_by = payload.get("created_by")
        status = payload.get("status") or "ready"
        notes = payload.get("notes")
        new_id = _insert_report_record(name, rtype, params, file_path, created_by, status, notes)
        return jsonify({"ok": True, "id": new_id}), 201
    except Exception as e:
        logger.exception("Failed to create report record: %s", e)
        return jsonify({"ok": False, "error": "Server error"}), 500

@app.route("/api/reports/list")
def api_reports_list():
    """Return saved reports (JSON)."""
    try:
        conn = get_conn()
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute("SELECT id, name, type, params, file_path, created_by, status, notes, created_at FROM reports ORDER BY created_at DESC LIMIT 200")
            rows = cur.fetchall()
            reports = [dict(r) for r in rows]
            cur.close()
        else:
            cur = conn.cursor(dictionary=True)
            cur.execute("SELECT id, name, type, params, file_path, created_by, status, notes, created_at FROM reports ORDER BY created_at DESC LIMIT 200")
            reports = cur.fetchall()
            cur.close()
            conn.close()
        # parse params JSON for sqlite rows
        for r in reports:
            if isinstance(r.get("params"), str):
                try:
                    r["params"] = json.loads(r["params"])
                except Exception:
                    r["params"] = {}
        return jsonify({"ok": True, "reports": reports})
    except Exception as e:
        logger.exception("Failed to list reports: %s", e)
        return jsonify({"ok": False, "error": "Server error"}), 500

@app.route("/reports/download/<int:report_id>")
def reports_download(report_id):
    """Download exported file for a saved report (if file exists)."""
    try:
        conn = get_conn()
        file_path = None
        name = None
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute("SELECT file_path, name FROM reports WHERE id = ?", (report_id,))
            row = cur.fetchone()
            cur.close()
            if row:
                # sqlite3.Row or tuple
                if isinstance(row, dict):
                    file_path = row.get("file_path")
                    name = row.get("name")
                else:
                    file_path = row[0]
                    name = row[1] if len(row) > 1 else None
        else:
            cur = conn.cursor(dictionary=True)
            cur.execute("SELECT file_path, name FROM reports WHERE id = %s", (report_id,))
            row = cur.fetchone()
            cur.close()
            conn.close()
            if row:
                file_path = row.get("file_path")
                name = row.get("name")

        if not file_path:
            return abort(404)

        safe_dir = os.path.abspath(REPORTS_DIR)
        target = os.path.abspath(os.path.join(safe_dir, file_path))
        if not target.startswith(safe_dir) or not os.path.exists(target):
            return abort(404)

        return send_from_directory(safe_dir, file_path, as_attachment=True)
    except Exception as e:
        logger.exception("Failed to download report file: %s", e)
        return abort(500)

# -------------------------
# CSV export endpoint: generates CSV, saves file, records report
# -------------------------
@app.route("/api/reports/payslips/csv")
def api_reports_payslips_csv():
    """
    Generate CSV for payslips (same filters as /api/reports/payslips).
    Query params: q, period_id
    Saves CSV to REPORTS_DIR and creates a reports record.
    Returns JSON with download id and URL.
    """
    q = (request.args.get("q") or "").strip()
    period_id = request.args.get("period_id")
    try:
        conn = get_conn()
        # build query (sqlite vs mysql param placeholders)
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            sql = """
              SELECT p.id AS payslip_id, e.employee_code, e.first_name, e.last_name,
                     pp.period_label, p.gross, p.net_pay, p.created_at
              FROM payslips p
              JOIN employees e ON p.employee_id = e.id
              LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
              WHERE 1=1
            """
            params = []
            if period_id:
                sql += " AND pp.id = ?"
                params.append(period_id)
            if q:
                sql += " AND (e.employee_code LIKE ? OR e.first_name LIKE ? OR e.last_name LIKE ?)"
                like = f"%{q}%"
                params.extend([like, like, like])
            sql += " ORDER BY p.created_at DESC LIMIT 5000"
            cur.execute(sql, params)
            rows = cur.fetchall()
            headers = ["payslip_id","employee_code","first_name","last_name","period_label","gross","net_pay","created_at"]
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(headers)
            for r in rows:
                # r may be sqlite3.Row or tuple
                if isinstance(r, dict):
                    writer.writerow([r.get(h) for h in headers])
                else:
                    # convert sqlite3.Row to mapping
                    try:
                        rowmap = dict(r)
                        writer.writerow([rowmap.get(h) for h in headers])
                    except Exception:
                        writer.writerow([r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]])
            cur.close()
        else:
            cur = conn.cursor(dictionary=True)
            sql = """
              SELECT p.id AS payslip_id, e.employee_code, e.first_name, e.last_name,
                     pp.period_label, p.gross, p.net_pay, p.created_at
              FROM payslips p
              JOIN employees e ON p.employee_id = e.id
              LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
              WHERE 1=1
            """
            params = []
            if period_id:
                sql += " AND pp.id = %s"
                params.append(period_id)
            if q:
                sql += " AND (e.employee_code LIKE %s OR e.first_name LIKE %s OR e.last_name LIKE %s)"
                like = f"%{q}%"
                params.extend([like, like, like])
            sql += " ORDER BY p.created_at DESC LIMIT 5000"
            cur.execute(sql, params)
            rows = cur.fetchall()
            headers = ["payslip_id","employee_code","first_name","last_name","period_label","gross","net_pay","created_at"]
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(headers)
            for r in rows:
                writer.writerow([r.get(h) for h in headers])
            cur.close()
            conn.close()

        # Save CSV to disk
        filename = f"payslips_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}.csv"
        path = os.path.join(REPORTS_DIR, filename)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(output.getvalue())

        # Create report record
        params_obj = {"q": q, "period_id": period_id}
        created_by = None
        try:
            created_by = getattr(g, "user", None) or None
        except Exception:
            created_by = None
        report_id = _insert_report_record(filename, "payslips", params_obj, filename, created_by, status="ready")

        # Return JSON with download URL
        download_url = url_for("reports_download", report_id=report_id)
        return jsonify({"ok": True, "id": report_id, "download_url": download_url})
    except Exception as e:
        logger.exception("Failed to export CSV: %s", e)
        return jsonify({"ok": False, "error": "Server error"}), 500



REPORTS_DIR = os.getenv("REPORTS_DIR", "exports")
os.makedirs(REPORTS_DIR, exist_ok=True)


# from flask import Response
# import csv
# import io

# @app.route("/reports")
# def reports_page():
#     """Render the reports UI page."""
#     return render_template("reports.html")

# @app.route("/api/periods")
# def api_periods():
#     """Return payroll periods for dropdown."""
#     try:
#         conn = get_conn()
#         if DB_TYPE == "sqlite":
#             cur = conn.cursor()
#             cur.execute("SELECT id, period_label FROM payroll_periods ORDER BY period_start DESC LIMIT 200")
#             periods = [dict(r) for r in cur.fetchall()]
#             cur.close()
#         else:
#             cur = conn.cursor(dictionary=True)
#             cur.execute("SELECT id, period_label FROM payroll_periods ORDER BY period_start DESC LIMIT 200")
#             periods = cur.fetchall()
#             cur.close()
#             conn.close()
#         return jsonify({"ok": True, "periods": periods})
#     except Exception as e:
#         logger.exception("Failed to load periods: %s", e)
#         return jsonify({"ok": False, "error": "Server error"}), 500

# @app.route("/api/reports/summary")
# def api_reports_summary():
#     """Return summary metrics and payroll series for charts."""
#     try:
#         conn = get_conn()
#         if DB_TYPE == "sqlite":
#             cur = conn.cursor()
#             cur.execute("SELECT COUNT(*) FROM employees")
#             headcount = cur.fetchone()[0]
#             cur.execute("""
#               SELECT pp.period_label,
#                      COALESCE(SUM(p.gross),0) AS gross_total,
#                      COALESCE(SUM(p.net_pay),0) AS net_total
#               FROM payroll_periods pp
#               LEFT JOIN payslips p ON p.payroll_period_id = pp.id
#               GROUP BY pp.id
#               ORDER BY pp.period_start DESC
#               LIMIT 6
#             """)
#             payroll_by_period = [dict(r) for r in cur.fetchall()]
#             cur.execute("SELECT leave_type, COUNT(*) AS count, COALESCE(SUM(days),0) AS days FROM leave_requests GROUP BY leave_type")
#             leave_by_type = [dict(r) for r in cur.fetchall()]
#             cur.close()
#         else:
#             cur = conn.cursor(dictionary=True)
#             cur.execute("SELECT COUNT(*) AS cnt FROM employees")
#             headcount = cur.fetchone()["cnt"]
#             cur.execute("""
#               SELECT pp.period_label,
#                      IFNULL(SUM(p.gross),0) AS gross_total,
#                      IFNULL(SUM(p.net_pay),0) AS net_total
#               FROM payroll_periods pp
#               LEFT JOIN payslips p ON p.payroll_period_id = pp.id
#               GROUP BY pp.id
#               ORDER BY pp.period_start DESC
#               LIMIT 6
#             """)
#             payroll_by_period = cur.fetchall()
#             cur.execute("SELECT leave_type, COUNT(*) AS count, IFNULL(SUM(days),0) AS days FROM leave_requests GROUP BY leave_type")
#             leave_by_type = cur.fetchall()
#             cur.close()
#             conn.close()

#         return jsonify({
#             "ok": True,
#             "headcount": headcount,
#             "payroll_by_period": payroll_by_period,
#             "leave_by_type": leave_by_type
#         })
#     except Exception as e:
#         logger.exception("Failed to build report summary: %s", e)
#         return jsonify({"ok": False, "error": "Server error"}), 500

# @app.route("/api/reports/payslips")
# def api_reports_payslips():
#     """Return payslip rows for the table. Query params: q, period_id"""
#     q = (request.args.get("q") or "").strip()
#     period_id = request.args.get("period_id")
#     try:
#         conn = get_conn()
#         if DB_TYPE == "sqlite":
#             cur = conn.cursor()
#             sql = """
#               SELECT p.id AS payslip_id, e.employee_code, e.first_name, e.last_name,
#                      pp.period_label, p.gross, p.net_pay, p.created_at
#               FROM payslips p
#               JOIN employees e ON p.employee_id = e.id
#               LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
#               WHERE 1=1
#             """
#             params = []
#             if period_id:
#                 sql += " AND pp.id = ?"
#                 params.append(period_id)
#             if q:
#                 sql += " AND (e.employee_code LIKE ? OR e.first_name LIKE ? OR e.last_name LIKE ?)"
#                 like = f"%{q}%"
#                 params.extend([like, like, like])
#             sql += " ORDER BY p.created_at DESC LIMIT 1000"
#             cur.execute(sql, params)
#             rows = [dict(r) for r in cur.fetchall()]
#             cur.close()
#         else:
#             cur = conn.cursor(dictionary=True)
#             sql = """
#               SELECT p.id AS payslip_id, e.employee_code, e.first_name, e.last_name,
#                      pp.period_label, p.gross, p.net_pay, p.created_at
#               FROM payslips p
#               JOIN employees e ON p.employee_id = e.id
#               LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
#               WHERE 1=1
#             """
#             params = []
#             if period_id:
#                 sql += " AND pp.id = %s"
#                 params.append(period_id)
#             if q:
#                 sql += " AND (e.employee_code LIKE %s OR e.first_name LIKE %s OR e.last_name LIKE %s)"
#                 like = f"%{q}%"
#                 params.extend([like, like, like])
#             sql += " ORDER BY p.created_at DESC LIMIT 1000"
#             cur.execute(sql, params)
#             rows = cur.fetchall()
#             cur.close()
#             conn.close()

#         return jsonify({"ok": True, "results": rows})
#     except Exception as e:
#         logger.exception("Failed to fetch payslips report: %s", e)
#         return jsonify({"ok": False, "error": "Server error"}), 500

# @app.route("/api/reports/payslips/csv")
# def api_reports_payslips_csv():
#     """CSV export for payslips. Query params: q, period_id"""
#     q = (request.args.get("q") or "").strip()
#     period_id = request.args.get("period_id")
#     try:
#         conn = get_conn()
#         if DB_TYPE == "sqlite":
#             cur = conn.cursor()
#             sql = """
#               SELECT p.id AS payslip_id, e.employee_code, e.first_name, e.last_name,
#                      pp.period_label, p.gross, p.net_pay, p.created_at
#               FROM payslips p
#               JOIN employees e ON p.employee_id = e.id
#               LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
#               WHERE 1=1
#             """
#             params = []
#             if period_id:
#                 sql += " AND pp.id = ?"
#                 params.append(period_id)
#             if q:
#                 sql += " AND (e.employee_code LIKE ? OR e.first_name LIKE ? OR e.last_name LIKE ?)"
#                 like = f"%{q}%"
#                 params.extend([like, like, like])
#             sql += " ORDER BY p.created_at DESC LIMIT 5000"
#             cur.execute(sql, params)
#             rows = cur.fetchall()
#             headers = ["payslip_id","employee_code","first_name","last_name","period_label","gross","net_pay","created_at"]
#             output = io.StringIO()
#             writer = csv.writer(output)
#             writer.writerow(headers)
#             for r in rows:
#                 # r is sqlite3.Row
#                 writer.writerow([r["payslip_id"], r["employee_code"], r["first_name"], r["last_name"], r["period_label"], r["gross"], r["net_pay"], r["created_at"]])
#             cur.close()
#         else:
#             cur = conn.cursor(dictionary=True)
#             sql = """
#               SELECT p.id AS payslip_id, e.employee_code, e.first_name, e.last_name,
#                      pp.period_label, p.gross, p.net_pay, p.created_at
#               FROM payslips p
#               JOIN employees e ON p.employee_id = e.id
#               LEFT JOIN payroll_periods pp ON p.payroll_period_id = pp.id
#               WHERE 1=1
#             """
#             params = []
#             if period_id:
#                 sql += " AND pp.id = %s"
#                 params.append(period_id)
#             if q:
#                 sql += " AND (e.employee_code LIKE %s OR e.first_name LIKE %s OR e.last_name LIKE %s)"
#                 like = f"%{q}%"
#                 params.extend([like, like, like])
#             sql += " ORDER BY p.created_at DESC LIMIT 5000"
#             cur.execute(sql, params)
#             rows = cur.fetchall()
#             headers = ["payslip_id","employee_code","first_name","last_name","period_label","gross","net_pay","created_at"]
#             output = io.StringIO()
#             writer = csv.writer(output)
#             writer.writerow(headers)
#             for r in rows:
#                 writer.writerow([r["payslip_id"], r["employee_code"], r["first_name"], r["last_name"], r["period_label"], r["gross"], r["net_pay"], r["created_at"]])
#             cur.close()
#             conn.close()

#         output.seek(0)
#         return Response(output.getvalue(), mimetype="text/csv",
#                         headers={"Content-Disposition":"attachment;filename=payslips_report.csv"})
#     except Exception as e:
#         logger.exception("Failed to export CSV: %s", e)
#         return jsonify({"ok": False, "error": "Server error"}), 500

# paste into your app.py (below imports). Assumes DB_TYPE and get_conn() exist.
from flask import request, jsonify
from payroll_utils import compute_statutory_deductions

@app.route("/api/payslips/create", methods=["POST"])
def api_create_payslip():
    """
    JSON body: { "employee_id": int, "basic_salary": number, "payroll_period_id": int|null }
    Returns created payslip row or error.
    """
    try:
        data = request.get_json(force=True)
        employee_id = int(data.get("employee_id") or 0)
        basic_salary = float(data.get("basic_salary") or 0.0)
        payroll_period_id = data.get("payroll_period_id")  # may be None

        if employee_id <= 0 or basic_salary <= 0:
            return jsonify(ok=False, error="employee_id and basic_salary must be provided and > 0"), 400

        # compute deductions
        ded = compute_statutory_deductions(basic_salary)

        # insert into DB
        conn = get_conn()
        if DB_TYPE == "sqlite":
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO payslips
                (employee_id, payroll_period_id, gross, paye, shif, nssf, housing_levy, net_pay, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
                """,
                (employee_id, payroll_period_id, ded["basic_salary"], ded["paye"], ded["shif"],
                 ded["nssf"], ded["housing_levy"], ded["net_pay"])
            )
            new_id = cur.lastrowid
            conn.commit()
            cur.close()
        else:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO payslips
                (employee_id, payroll_period_id, gross, paye, shif, nssf, housing_levy, net_pay, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
                """,
                (employee_id, payroll_period_id, ded["basic_salary"], ded["paye"], ded["shif"],
                 ded["nssf"], ded["housing_levy"], ded["net_pay"])
            )
            conn.commit()
            new_id = cur.lastrowid or None
            cur.close()
            if DB_TYPE != "sqlite":
                conn.close()

        # return the computed values and id
        result = {"id": new_id, **ded, "employee_id": employee_id, "payroll_period_id": payroll_period_id}
        logger.info("Created payslip %s for employee %s: %s", new_id, employee_id, ded)
        return jsonify(ok=True, payslip=result), 201

    except Exception as e:
        logger.exception("Error creating payslip: %s", e)
        return jsonify(ok=False, error=str(e)), 500



if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "1") == "1"
    port = int(os.getenv("PORT", 5000))
    app.run(debug=debug, host="0.0.0.0", port=port)
