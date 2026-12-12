
from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3
import os

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "database.db")

# Use a private, stable secret key from an environment variable.
app.secret_key = os.environ.get(
    "SECRET_KEY",
    "medassist-development-key-change-before-deployment"
)


# DATABASE CONNECTION
def get_db_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# CREATE TABLES AND MIGRATE EXISTING DATABASE
def create_table():
    connection = get_db_connection()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            dosage TEXT NOT NULL,
            time TEXT NOT NULL,
            status TEXT DEFAULT 'Upcoming'
        )
    """)

    columns = [
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(medicines)"
        ).fetchall()
    ]

    if "user_id" not in columns:
        connection.execute(
            "ALTER TABLE medicines ADD COLUMN user_id INTEGER"
        )

    connection.commit()
    connection.close()


# LOGIN REQUIRED DECORATOR
def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/get_medicines"):
                return jsonify({"error": "Please log in"}), 401
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


# REGISTRATION
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not name or not email or not password or not confirm_password:
        return render_template(
            "register.html", error="Please fill in all fields."
        )

    if password != confirm_password:
        return render_template(
            "register.html", error="Passwords do not match."
        )

    if len(password) < 8:
        return render_template(
            "register.html",
            error="Password must contain at least 8 characters."
        )

    connection = get_db_connection()

    try:
        cursor = connection.execute(
            """INSERT INTO users (name, email, password)
               VALUES (?, ?, ?)""",
            (name, email, generate_password_hash(password))
        )

        user_id = cursor.lastrowid

        # Assign older medicines to the first registered user.
        user_count = connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        if user_count == 1:
            connection.execute(
                "UPDATE medicines SET user_id = ? WHERE user_id IS NULL",
                (user_id,)
            )

        connection.commit()

    except sqlite3.IntegrityError:
        connection.close()
        return render_template(
            "register.html", error="This email is already registered."
        )

    connection.close()

    return render_template(
        "login.html",
        message="Registration successful! Please log in."
    )


# LOGIN
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "GET":
        if "user_id" in session:
            return redirect(url_for("home"))
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    connection = get_db_connection()

    user = connection.execute(
        "SELECT * FROM users WHERE email = ?",
        (email,)
    ).fetchone()

    connection.close()

    if user is None or not check_password_hash(user["password"], password):
        return render_template(
            "login.html", error="Incorrect email or password."
        )

    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]

    return redirect(url_for("home"))


# LOGOUT
@app.route("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


# HOME PAGE
@app.route("/")
@login_required
def home():
    return render_template("index.html")


# MEDICINES PAGE
@app.route("/medicines")
@login_required
def medicines_page():
    return render_template("medicines.html")


# REMINDERS PAGE
@app.route("/reminders")
@login_required
def reminders_page():
    return render_template("reminders.html")


# ADD MEDICINE
@app.route("/add_medicine", methods=["POST"])
@login_required
def add_medicine():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data"}), 400

    name = data.get("name")
    dosage = data.get("dosage")
    time = data.get("time")

    if not all(
        isinstance(value, str) and value.strip()
        for value in (name, dosage, time)
    ):
        return jsonify({"error": "All fields are required"}), 400

    connection = get_db_connection()

    try:
        connection.execute(
            """INSERT INTO medicines (name, dosage, time, user_id)
               VALUES (?, ?, ?, ?)""",
            (
                name.strip(),
                dosage.strip(),
                time.strip(),
                session["user_id"]
            )
        )
        connection.commit()
    finally:
        connection.close()

    return jsonify({"message": "Medicine added successfully"}), 201


# GET LOGGED-IN USER'S MEDICINES
@app.route("/get_medicines", methods=["GET"])
@login_required
def get_medicines():

    connection = get_db_connection()

    try:
        medicines = connection.execute(
            """SELECT * FROM medicines
               WHERE user_id = ?
               ORDER BY id DESC""",
            (session["user_id"],)
        ).fetchall()

        return jsonify([dict(medicine) for medicine in medicines])
    finally:
        connection.close()


# EDIT MEDICINE
@app.route("/edit_medicine/<int:medicine_id>", methods=["PUT"])
@login_required
def edit_medicine(medicine_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data"}), 400

    name = data.get("name")
    dosage = data.get("dosage")
    time = data.get("time")

    if not all(
        isinstance(value, str) and value.strip()
        for value in (name, dosage, time)
    ):
        return jsonify({"error": "All fields are required"}), 400

    connection = get_db_connection()

    try:
        cursor = connection.execute(
            """UPDATE medicines
               SET name = ?, dosage = ?, time = ?
               WHERE id = ? AND user_id = ?""",
            (
                name.strip(),
                dosage.strip(),
                time.strip(),
                medicine_id,
                session["user_id"]
            )
        )
        connection.commit()

        if cursor.rowcount == 0:
            return jsonify({"error": "Medicine not found"}), 404
    finally:
        connection.close()

    return jsonify({"message": "Medicine updated successfully"})


# DELETE MEDICINE
@app.route("/delete_medicine/<int:medicine_id>", methods=["DELETE"])
@login_required
def delete_medicine(medicine_id):

    connection = get_db_connection()

    try:
        cursor = connection.execute(
            """DELETE FROM medicines
               WHERE id = ? AND user_id = ?""",
            (medicine_id, session["user_id"])
        )
        connection.commit()

        if cursor.rowcount == 0:
            return jsonify({"error": "Medicine not found"}), 404
    finally:
        connection.close()

    return jsonify({"message": "Medicine deleted successfully"})


# UPDATE MEDICINE STATUS
@app.route("/update_status/<int:medicine_id>", methods=["PUT"])
@login_required
def update_status(medicine_id):

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data"}), 400

    status = data.get("status")

    allowed_statuses = ["Upcoming", "Taken", "Missed", "Snoozed"]

    if status not in allowed_statuses:
        return jsonify({"error": "Invalid status"}), 400

    connection = get_db_connection()

    try:
        cursor = connection.execute(
            """UPDATE medicines SET status = ?
               WHERE id = ? AND user_id = ?""",
            (status, medicine_id, session["user_id"])
        )
        connection.commit()

        if cursor.rowcount == 0:
            return jsonify({"error": "Medicine not found"}), 404
    finally:
        connection.close()

    return jsonify({"message": "Status updated successfully"})


if __name__ == "__main__":
    create_table()
    app.run(debug=True)
