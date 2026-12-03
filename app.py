
from flask import Flask, render_template, request, jsonify
import sqlite3
from datetime import datetime, date, timedelta
from predict import predict_missed_dose
app = Flask(__name__)

DATABASE = "database.db"


# ---------------- DATABASE CONNECTION ----------------

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------- CREATE TABLE ----------------

def create_table():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            dosage TEXT NOT NULL,
            time TEXT NOT NULL,
            status TEXT DEFAULT 'Upcoming'
        )
    """)

    existing_columns = [
        row["name"]
        for row in conn.execute("PRAGMA table_info(medicines)").fetchall()
    ]

    new_columns = {
        "last_reminded": "TEXT",
        "attempts": "INTEGER DEFAULT 0",
        "snoozed_until": "TEXT",
        "action_date": "TEXT",
        "caregiver_alerted": "INTEGER DEFAULT 0",
        "caregiver_alert_due": "TEXT"
    }

    for column, data_type in new_columns.items():
        if column not in existing_columns:
            conn.execute(
                f"ALTER TABLE medicines ADD COLUMN {column} {data_type}"
            )

    conn.commit()
    conn.close()


# ---------------- DAILY RESET ----------------

def reset_daily_status():
    today = date.today().isoformat()

    conn = get_db_connection()

    conn.execute("""
        UPDATE medicines
        SET status = 'Upcoming',
            attempts = 0,
            last_reminded = NULL,
            snoozed_until = NULL,
            action_date = ?,
            caregiver_alerted = 0,
            caregiver_alert_due = NULL
        WHERE action_date IS NULL OR action_date != ?
    """, (today, today))

    conn.commit()
    conn.close()


# ---------------- HOME PAGE ----------------

@app.route("/")
def home():
    return render_template("index.html")


# ---------------- MEDICINES PAGE ----------------

@app.route("/medicines")
def medicines():
    return render_template("medicines.html")


# ---------------- REMINDERS PAGE ----------------

@app.route("/reminders")
def reminders():
    return render_template("reminders.html")


# ---------------- ADD MEDICINE ----------------

@app.route("/add_medicine", methods=["POST"])
def add_medicine():

    data = request.get_json(silent=True) or {}

    name = data.get("name", "").strip()
    dosage = data.get("dosage", "").strip()
    medicine_time = data.get("time", "").strip()

    if not name or not dosage or not medicine_time:
        return jsonify({
            "success": False,
            "message": "Please fill in all fields."
        }), 400

    try:
        datetime.strptime(medicine_time, "%H:%M")
    except ValueError:
        return jsonify({
            "success": False,
            "message": "Invalid medicine time."
        }), 400

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO medicines
        (name, dosage, time, status, action_date, attempts,
         caregiver_alerted)
        VALUES (?, ?, ?, 'Upcoming', ?, 0, 0)
    """, (
        name,
        dosage,
        medicine_time,
        date.today().isoformat()
    ))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "message": "Medicine added successfully."
    })


# ---------------- GET MEDICINES ----------------

@app.route("/get_medicines", methods=["GET"])
def get_medicines():

    reset_daily_status()

    conn = get_db_connection()

    medicines = conn.execute("""
        SELECT * FROM medicines
        ORDER BY time ASC
    """).fetchall()

    result = [dict(medicine) for medicine in medicines]

    conn.close()

    return jsonify(result)

# ---------------- ML DOSE PREDICTION ----------------

@app.route("/predict_missed_dose", methods=["POST"])
def predict_dose():

    data = request.get_json(silent=True) or {}

    missed_before = data.get("missed_before")
    snoozed_before = data.get("snoozed_before")
    dose_hour = data.get("dose_hour")
    day_of_week = data.get("day_of_week")

    if None in [missed_before, snoozed_before,
                dose_hour, day_of_week]:
        return jsonify({
            "error": "All fields are required"
        }), 400

    result = predict_missed_dose(
        missed_before,
        snoozed_before,
        dose_hour,
        day_of_week
    )

    return jsonify({"prediction": result})

# ---------------- RECORD REMINDER ATTEMPT ----------------

@app.route("/record_attempt/<int:medicine_id>", methods=["POST"])
def record_attempt(medicine_id):

    conn = get_db_connection()

    medicine = conn.execute("""
        SELECT * FROM medicines WHERE id = ?
    """, (medicine_id,)).fetchone()

    if medicine is None:
        conn.close()
        return jsonify({
            "success": False,
            "message": "Medicine not found."
        }), 404

    if medicine["status"] in ["Taken", "Missed"]:
        conn.close()
        return jsonify({
            "success": False,
            "message": "This reminder has already been completed."
        }), 400

    attempts = (medicine["attempts"] or 0) + 1
    now = datetime.now()

    caregiver_due = None

    if attempts >= 3 and not medicine["caregiver_alerted"]:
        caregiver_due = (now + timedelta(minutes=30)).isoformat()

    conn.execute("""
        UPDATE medicines
        SET attempts = ?,
            last_reminded = ?,
            caregiver_alert_due = COALESCE(?, caregiver_alert_due)
        WHERE id = ?
    """, (
        attempts,
        now.isoformat(),
        caregiver_due,
        medicine_id
    ))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "attempts": attempts,
        "caregiver_followup_due": caregiver_due is not None
    })


# ---------------- SNOOZE REMINDER ----------------

@app.route("/snooze_reminder/<int:medicine_id>", methods=["POST"])
def snooze_reminder(medicine_id):

    conn = get_db_connection()

    medicine = conn.execute("""
        SELECT * FROM medicines WHERE id = ?
    """, (medicine_id,)).fetchone()

    if medicine is None:
        conn.close()
        return jsonify({
            "success": False,
            "message": "Medicine not found."
        }), 404

    if medicine["status"] in ["Taken", "Missed"]:
        conn.close()
        return jsonify({
            "success": False,
            "message": "This reminder is already completed."
        }), 400

    snooze_time = (
        datetime.now() + timedelta(minutes=10)
    ).isoformat()

    conn.execute("""
        UPDATE medicines
        SET status = 'Snoozed',
            snoozed_until = ?
        WHERE id = ?
    """, (snooze_time, medicine_id))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "message": "Reminder snoozed for 10 minutes.",
        "snoozed_until": snooze_time
    })


# ---------------- UPDATE MEDICINE STATUS ----------------

@app.route("/update_status/<int:medicine_id>", methods=["PUT"])
def update_status(medicine_id):

    data = request.get_json(silent=True) or {}
    status = data.get("status")

    allowed_statuses = [
        "Upcoming",
        "Taken",
        "Missed",
        "Snoozed"
    ]

    if status not in allowed_statuses:
        return jsonify({
            "success": False,
            "message": "Invalid status."
        }), 400

    conn = get_db_connection()

    medicine = conn.execute("""
        SELECT id FROM medicines WHERE id = ?
    """, (medicine_id,)).fetchone()

    if medicine is None:
        conn.close()
        return jsonify({
            "success": False,
            "message": "Medicine not found."
        }), 404

    conn.execute("""
        UPDATE medicines
        SET status = ?,
            action_date = ?,
            snoozed_until = NULL,
            caregiver_alert_due = NULL
        WHERE id = ?
    """, (
        status,
        date.today().isoformat(),
        medicine_id
    ))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "message": "Medicine status updated successfully."
    })


# ---------------- DELETE MEDICINE ----------------

@app.route("/delete_medicine/<int:medicine_id>", methods=["DELETE"])
def delete_medicine(medicine_id):

    conn = get_db_connection()

    cursor = conn.execute("""
        DELETE FROM medicines WHERE id = ?
    """, (medicine_id,))

    conn.commit()
    conn.close()

    if cursor.rowcount == 0:
        return jsonify({
            "success": False,
            "message": "Medicine not found."
        }), 404

    return jsonify({
        "success": True,
        "message": "Medicine deleted successfully."
    })


# ---------------- CAREGIVER FOLLOW-UP ----------------

@app.route("/check_caregiver_alerts", methods=["GET"])
def check_caregiver_alerts():

    now = datetime.now().isoformat()

    conn = get_db_connection()

    pending_alerts = conn.execute("""
        SELECT * FROM medicines
        WHERE caregiver_alert_due IS NOT NULL
        AND caregiver_alert_due <= ?
        AND caregiver_alerted = 0
        AND status NOT IN ('Taken', 'Missed')
    """, (now,)).fetchall()

    alerts = [dict(item) for item in pending_alerts]

    for item in pending_alerts:
        conn.execute("""
            UPDATE medicines
            SET caregiver_alerted = 1
            WHERE id = ?
        """, (item["id"],))

    conn.commit()
    conn.close()

    return jsonify(alerts)


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":
    create_table()
    app.run(debug=True)
