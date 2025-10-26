import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, jsonify
import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv

# Load environment variables from .env if present
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-key")

# Database configuration from environment variables
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "toll_plaza_db"),
    "port": int(os.getenv("DB_PORT", "3306")),
}


def get_connection():
    return mysql.connector.connect(**DB_CONFIG)


def query_all(sql, params=None):
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        rows = cur.fetchall()
        cur.close()
        return rows
    finally:
        if conn:
            conn.close()


def query_one(sql, params=None):
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute(sql, params=None):
    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute(sql, params or ())
        conn.commit()
        last_id = cur.lastrowid
        cur.close()
        return last_id
    finally:
        if conn:
            conn.close()


# Helper: lists commonly needed in forms
def get_common_lists():
    vehicle_types = query_all("SELECT type_id, type_name FROM VEHICLE_TYPE ORDER BY type_name")
    plazas = query_all("SELECT plaza_id, name, location FROM TOLL_PLAZA ORDER BY name")
    booths = query_all(
        """
        SELECT b.booth_id, b.booth_no, b.plaza_id, p.name AS plaza_name
        FROM TOLL_BOOTH b
        JOIN TOLL_PLAZA p ON p.plaza_id = b.plaza_id
        ORDER BY p.name, b.booth_no
        """
    )
    return vehicle_types, plazas, booths


"""Pre-Paid, Point-to-Point Model Routes"""

@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        # Full transaction logic at entry time (with vehicle upsert)
        plate_no = request.form.get("plate_no", "").strip().upper()
        type_id = request.form.get("type_id")
        start_booth_id = request.form.get("start_booth_id")
        destination_plaza_id = request.form.get("destination_plaza_id")
        payment_mode = request.form.get("payment_mode")

        if not plate_no or not type_id or not start_booth_id or not destination_plaza_id or not payment_mode:
            return redirect(url_for("index", error="All fields are required"))

        # Ensure start booth and destination plaza exist
        start_booth = query_one("SELECT booth_id, plaza_id FROM TOLL_BOOTH WHERE booth_id = %s", (start_booth_id,))
        if not start_booth:
            return redirect(url_for("index", error="Invalid start booth selected."))
        dest_plaza = query_one("SELECT plaza_id FROM TOLL_PLAZA WHERE plaza_id = %s", (destination_plaza_id,))
        if not dest_plaza:
            return redirect(url_for("index", error="Invalid destination plaza selected."))

        # Upsert vehicle with type
        execute(
            """
            INSERT INTO VEHICLE (plate_no, type_id)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE type_id = VALUES(type_id)
            """,
            (plate_no, type_id),
        )

        # Fare lookup
        fare_row = query_one(
            """
            SELECT fare FROM FARE_RULES
            WHERE start_plaza_id = %s AND destination_plaza_id = %s AND type_id = %s
            """,
            (start_booth["plaza_id"], destination_plaza_id, type_id),
        )
        if not fare_row:
            return redirect(url_for("index", error="Fare rule not found for selected route and vehicle type."))

        fare_amount = fare_row["fare"]

        # Insert completed transaction
        execute(
            """
            INSERT INTO TOLL_TRANSACTION (plate_no, entry_time, start_booth_id, destination_plaza_id, payment_mode, fare_amount)
            VALUES (%s, NOW(), %s, %s, %s, %s)
            """,
            (plate_no, start_booth_id, destination_plaza_id, payment_mode, fare_amount),
        )
        return redirect(url_for("index", success="Transaction logged and payment received."))

    # GET: show Live Toll Entry form
    vehicle_types, plazas, booths = get_common_lists()
    payment_modes = ["Cash", "Card", "UPI", "FASTag"]
    error = request.args.get("error")
    success = request.args.get("success")
    return render_template(
        "index.html",
        vehicle_types=vehicle_types,
        plazas=plazas,
        booths=booths,
        payment_modes=payment_modes,
        error=error,
        success=success,
    )


# Removed /exit and /calculate_and_pay for pre-paid model


# Transactions list with filters (completed only)
@app.route("/transactions", methods=["GET"]) 
def transactions():
    # Filters
    plate_no = request.args.get("plate_no", "").strip()
    payment_mode = request.args.get("payment_mode", "").strip()
    plaza_id = request.args.get("plaza_id", "").strip()
    booth_id = request.args.get("booth_id", "").strip()
    type_id = request.args.get("type_id", "").strip()
    date_from = request.args.get("date_from", "").strip()  # YYYY-MM-DD
    date_to = request.args.get("date_to", "").strip()      # YYYY-MM-DD

    where = []
    params = []
    if plate_no:
        where.append("v.plate_no LIKE %s")
        params.append(f"%{plate_no}%")
    if payment_mode:
        where.append("tt.payment_mode = %s")
        params.append(payment_mode)
    if plaza_id:
        where.append("sp.plaza_id = %s")  # filter by start plaza
        params.append(plaza_id)
    if booth_id:
        where.append("sb.booth_id = %s")  # filter by start booth
        params.append(booth_id)
    if type_id:
        where.append("vt.type_id = %s")
        params.append(type_id)
    if date_from:
        where.append("tt.entry_time >= %s")
        try:
            params.append(datetime.strptime(date_from, "%Y-%m-%d"))
        except ValueError:
            params.append(date_from)
    if date_to:
        where.append("tt.entry_time < DATE_ADD(%s, INTERVAL 1 DAY)")
        try:
            params.append(datetime.strptime(date_to, "%Y-%m-%d"))
        except ValueError:
            params.append(date_to)

    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    # All transactions are completed in pre-paid model
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    rows = query_all(
        f"""
        SELECT 
            tt.ticket_id, tt.plate_no, tt.entry_time, tt.payment_mode, tt.fare_amount,
            v.type_id, vt.type_name,
            sb.booth_no AS start_booth_no, sp.name AS start_plaza_name,
            dp.name AS dest_plaza_name
        FROM TOLL_TRANSACTION tt
        JOIN VEHICLE v ON v.plate_no = tt.plate_no
        JOIN VEHICLE_TYPE vt ON vt.type_id = v.type_id
        JOIN TOLL_BOOTH sb ON sb.booth_id = tt.start_booth_id
        JOIN TOLL_PLAZA sp ON sp.plaza_id = sb.plaza_id
        JOIN TOLL_PLAZA dp ON dp.plaza_id = tt.destination_plaza_id
        {where_sql}
        ORDER BY tt.entry_time DESC, tt.ticket_id DESC
        """,
        params,
    )

    vehicle_types, plazas, booths = get_common_lists()
    payment_modes = ["Cash", "Card", "UPI", "FASTag"]
    success = request.args.get("success")

    return render_template(
        "transactions.html",
        transactions=rows,
        vehicle_types=vehicle_types,
        plazas=plazas,
        booths=booths,
        payment_modes=payment_modes,
        success=success,
    )


# Staff CRUD
@app.route("/staff", methods=["GET", "POST"])
def staff():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        role = request.form.get("role", "").strip()
        phone = request.form.get("phone", "").strip()
        booth_id = request.form.get("booth_id") or None
        if booth_id == "":
            booth_id = None
        if not name or not role:
            return redirect(url_for("staff", error="Name and role are required"))
        execute(
            "INSERT INTO STAFF (name, role, phone, booth_id) VALUES (%s, %s, %s, %s)",
            (name, role, phone, booth_id),
        )
        return redirect(url_for("staff", success="Staff added"))

    staff_rows = query_all(
        """
        SELECT s.staff_id, s.name, s.role, s.phone, s.booth_id,
               b.booth_no, p.plaza_id, p.name AS plaza_name
        FROM STAFF s
        LEFT JOIN TOLL_BOOTH b ON b.booth_id = s.booth_id
        LEFT JOIN TOLL_PLAZA p ON p.plaza_id = b.plaza_id
        ORDER BY s.staff_id DESC
        """
    )
    _, plazas, booths = get_common_lists()
    error = request.args.get("error")
    success = request.args.get("success")
    return render_template("staff.html", staff=staff_rows, plazas=plazas, booths=booths, error=error, success=success)


@app.route("/staff/update/<int:staff_id>", methods=["POST"])
def staff_update(staff_id):
    name = request.form.get("name", "").strip()
    role = request.form.get("role", "").strip()
    phone = request.form.get("phone", "").strip()
    booth_id = request.form.get("booth_id") or None
    if booth_id == "":
        booth_id = None
    execute(
        "UPDATE STAFF SET name=%s, role=%s, phone=%s, booth_id=%s WHERE staff_id=%s",
        (name, role, phone, booth_id, staff_id),
    )
    return redirect(url_for("staff", success="Staff updated"))


@app.route("/staff/delete/<int:staff_id>", methods=["POST", "GET"])
def staff_delete(staff_id):
    execute("DELETE FROM STAFF WHERE staff_id=%s", (staff_id,))
    return redirect(url_for("staff", success="Staff deleted"))


# Vehicle routes removed for pre-paid model (vehicle upsert happens on /)


# Fare Rules CRUD (start/destination plazas)
@app.route("/fares", methods=["GET", "POST"])
def fares():
    if request.method == "POST":
        start_plaza_id = request.form.get("start_plaza_id")
        destination_plaza_id = request.form.get("destination_plaza_id")
        type_id = request.form.get("type_id")
        fare = request.form.get("fare")
        if not start_plaza_id or not destination_plaza_id or not type_id or not fare:
            return redirect(url_for("fares", error="Start plaza, destination plaza, vehicle type and fare are required"))
        try:
            execute(
                "INSERT INTO FARE_RULES (start_plaza_id, destination_plaza_id, type_id, fare) VALUES (%s, %s, %s, %s)",
                (start_plaza_id, destination_plaza_id, type_id, fare),
            )
        except Error as e:
            return redirect(url_for("fares", error=f"Error adding fare: {e.msg if hasattr(e, 'msg') else str(e)}"))
        return redirect(url_for("fares", success="Fare rule added"))

    rows = query_all(
        """
        SELECT f.rule_id, f.fare,
               sp.plaza_id AS start_plaza_id, sp.name AS start_plaza_name,
               dp.plaza_id AS destination_plaza_id, dp.name AS destination_plaza_name,
               vt.type_id, vt.type_name
        FROM FARE_RULES f
        JOIN TOLL_PLAZA sp ON sp.plaza_id = f.start_plaza_id
        JOIN TOLL_PLAZA dp ON dp.plaza_id = f.destination_plaza_id
        JOIN VEHICLE_TYPE vt ON vt.type_id = f.type_id
        ORDER BY sp.name, dp.name, vt.type_name
        """
    )
    vehicle_types, plazas, _ = get_common_lists()
    error = request.args.get("error")
    success = request.args.get("success")
    return render_template("fares.html", fares=rows, vehicle_types=vehicle_types, plazas=plazas, error=error, success=success)


@app.route("/fares/update/<int:rule_id>", methods=["POST"])
def fares_update(rule_id):
    start_plaza_id = request.form.get("start_plaza_id")
    destination_plaza_id = request.form.get("destination_plaza_id")
    type_id = request.form.get("type_id")
    fare = request.form.get("fare")
    execute(
        "UPDATE FARE_RULES SET start_plaza_id=%s, destination_plaza_id=%s, type_id=%s, fare=%s WHERE rule_id=%s",
        (start_plaza_id, destination_plaza_id, type_id, fare, rule_id),
    )
    return redirect(url_for("fares", success="Fare rule updated"))


@app.route("/fares/delete/<int:rule_id>", methods=["POST", "GET"])
def fares_delete(rule_id):
    execute("DELETE FROM FARE_RULES WHERE rule_id=%s", (rule_id,))
    return redirect(url_for("fares", success="Fare rule deleted"))


# Plazas and Booths
@app.route("/plazas", methods=["GET", "POST"])
def plazas():
    if request.method == "POST":
        form_type = request.form.get("form_type", "plaza_add")
        if form_type == "plaza_add":
            name = request.form.get("name", "").strip()
            location = request.form.get("location", "").strip()
            if not name or not location:
                return redirect(url_for("plazas", error="Name and location required"))
            execute("INSERT INTO TOLL_PLAZA (name, location) VALUES (%s, %s)", (name, location))
            return redirect(url_for("plazas", success="Plaza added"))
        elif form_type == "booth_add":
            booth_no = request.form.get("booth_no")
            plaza_id = request.form.get("plaza_id")
            if not booth_no or not plaza_id:
                return redirect(url_for("plazas", error="Booth No and Plaza required"))
            execute("INSERT INTO TOLL_BOOTH (booth_no, plaza_id) VALUES (%s, %s)", (booth_no, plaza_id))
            return redirect(url_for("plazas", success="Booth added"))

    plaza_rows = query_all("SELECT plaza_id, name, location FROM TOLL_PLAZA ORDER BY name")
    booth_rows = query_all(
        """
        SELECT b.booth_id, b.booth_no, b.plaza_id, p.name AS plaza_name
        FROM TOLL_BOOTH b
        JOIN TOLL_PLAZA p ON p.plaza_id = b.plaza_id
        ORDER BY p.name, b.booth_no
        """
    )
    error = request.args.get("error")
    success = request.args.get("success")
    return render_template("plazas.html", plazas=plaza_rows, booths=booth_rows, error=error, success=success)


@app.route("/plazas/update/<int:plaza_id>", methods=["POST"])
def plazas_update(plaza_id):
    name = request.form.get("name", "").strip()
    location = request.form.get("location", "").strip()
    execute("UPDATE TOLL_PLAZA SET name=%s, location=%s WHERE plaza_id=%s", (name, location, plaza_id))
    return redirect(url_for("plazas", success="Plaza updated"))


@app.route("/plazas/delete/<int:plaza_id>", methods=["POST", "GET"])
def plazas_delete(plaza_id):
    execute("DELETE FROM TOLL_PLAZA WHERE plaza_id=%s", (plaza_id,))
    return redirect(url_for("plazas", success="Plaza deleted"))


# Optional endpoints for Booth update/delete to fully manage booths from the same page
@app.route("/plazas/booth/update/<int:booth_id>", methods=["POST"])
def booth_update(booth_id):
    booth_no = request.form.get("booth_no")
    plaza_id = request.form.get("plaza_id")
    execute("UPDATE TOLL_BOOTH SET booth_no=%s, plaza_id=%s WHERE booth_id=%s", (booth_no, plaza_id, booth_id))
    return redirect(url_for("plazas", success="Booth updated"))


@app.route("/plazas/booth/delete/<int:booth_id>", methods=["POST", "GET"])
def booth_delete(booth_id):
    execute("DELETE FROM TOLL_BOOTH WHERE booth_id=%s", (booth_id,))
    return redirect(url_for("plazas", success="Booth deleted"))


# Small JSON helper to fetch booths by plaza (useful for dependent dropdowns)
@app.route("/api/booths", methods=["GET"])
def api_booths():
    plaza_id = request.args.get("plaza_id")
    if not plaza_id:
        return jsonify({"error": "plaza_id required"}), 400
    rows = query_all("SELECT booth_id, booth_no FROM TOLL_BOOTH WHERE plaza_id=%s ORDER BY booth_no", (plaza_id,))
    return jsonify(rows)


if __name__ == "__main__":
    # Bind host and port from env for flexibility
    host = os.getenv("FLASK_RUN_HOST", "0.0.0.0")
    port = int(os.getenv("FLASK_RUN_PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "1") == "1"
    app.run(host=host, port=port, debug=debug)
