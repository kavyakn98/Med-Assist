
from flask import Flask, render_template, request, jsonify
import sqlite3
import os

app = Flask(__name__)

# DATABASE CONFIGURATION
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "database.db")


# DATABASE CONNECTION
def get_db_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# CREATE DATABASE TABLE
def create_table():
    connection = get_db_connection()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            dosage TEXT NOT NULL,
            time TEXT NOT NULL,
            status TEXT DEFAULT 'Upcoming'
        )
    """)

    connection.commit()
    connection.close()


# HTML PAGE ROUTES
@app.route("/")
def home():
    return render_template("index.html")


@app.route("/medicines")
def medicines_page():
    return render_template("medicines.html")


@app.route("/reminders")
def reminders_page():
    return render_template("reminders.html")


# ADD MEDICINE
@app.route("/add_medicine", methods=["POST"])
def add_medicine():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data"}), 400

    name = data.get("name")
    dosage = data.get("dosage")
    time = data.get("time")

    if not all(isinstance(value, str) and value.strip()
               for value in (name, dosage, time)):
        return jsonify({"error": "All fields are required"}), 400

    connection = get_db_connection()
    try:
        connection.execute(
            """INSERT INTO medicines (name, dosage, time)
               VALUES (?, ?, ?)""",
            (name.strip(), dosage.strip(), time.strip())
        )
        connection.commit()
    finally:
        connection.close()

    return jsonify({"message": "Medicine added successfully"}), 201


# GET ALL MEDICINES
@app.route("/get_medicines", methods=["GET"])
def get_medicines():
    connection = get_db_connection()
    try:
        medicines = connection.execute(
            "SELECT * FROM medicines ORDER BY id DESC"
        ).fetchall()

        return jsonify([dict(medicine) for medicine in medicines])
    finally:
        connection.close()


# EDIT MEDICINE DETAILS
@app.route("/edit_medicine/<int:medicine_id>", methods=["PUT"])
def edit_medicine(medicine_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data"}), 400

    name = data.get("name")
    dosage = data.get("dosage")
    time = data.get("time")

    if not all(isinstance(value, str) and value.strip()
               for value in (name, dosage, time)):
        return jsonify({"error": "All fields are required"}), 400

    connection = get_db_connection()
    try:
        cursor = connection.execute(
            """UPDATE medicines
               SET name = ?, dosage = ?, time = ?
               WHERE id = ?""",
            (name.strip(), dosage.strip(), time.strip(), medicine_id)
        )
        connection.commit()

        if cursor.rowcount == 0:
            return jsonify({"error": "Medicine not found"}), 404
    finally:
        connection.close()

    return jsonify({"message": "Medicine updated successfully"})


# DELETE MEDICINE
@app.route("/delete_medicine/<int:medicine_id>", methods=["DELETE"])
def delete_medicine(medicine_id):
    connection = get_db_connection()
    try:
        cursor = connection.execute(
            "DELETE FROM medicines WHERE id = ?",
            (medicine_id,)
        )
        connection.commit()

        if cursor.rowcount == 0:
            return jsonify({"error": "Medicine not found"}), 404
    finally:
        connection.close()

    return jsonify({"message": "Medicine deleted successfully"})


# UPDATE MEDICINE STATUS
@app.route("/update_status/<int:medicine_id>", methods=["PUT"])
def update_status(medicine_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data"}), 400

    status = data.get("status")

    allowed_statuses = [
        "Upcoming",
        "Taken",
        "Missed",
        "Snoozed"
    ]

    if status not in allowed_statuses:
        return jsonify({"error": "Invalid status"}), 400

    connection = get_db_connection()
    try:
        cursor = connection.execute(
            "UPDATE medicines SET status = ? WHERE id = ?",
            (status, medicine_id)
        )
        connection.commit()

        if cursor.rowcount == 0:
            return jsonify({"error": "Medicine not found"}), 404
    finally:
        connection.close()

    return jsonify({"message": "Status updated successfully"})


# RUN APPLICATION
if __name__ == "__main__":
    create_table()
    app.run(debug=True)
