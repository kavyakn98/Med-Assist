from flask import Flask, render_template, request, jsonify
import sqlite3
import os
import smtplib
from email.message import EmailMessage
from datetime import datetime, date, timedelta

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
        for row in conn.execute(
            "PRAGMA table_info(medicines)"
        ).fetchall()
    ]

    new_columns = {
        "last_reminded": "TEXT",
        "attempts": "INTEGER DEFAULT 0",
        "snoozed_until": "TEXT",
        "action_date": "TEXT",
        "caregiver_alerted": "INTEGER DEFAULT 0",
        "caregiver_alert_due": "TEXT",
        "caregiver_status": "TEXT DEFAULT 'Pending'",
        "caregiver_email_sent": "INTEGER DEFAULT 0",
        "caregiver_email_error": "TEXT"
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
            caregiver_alert_due = NULL,
            caregiver_status = 'Pending',
            caregiver_email_sent = 0,
            caregiver_email_error = NULL
        WHERE action_date IS NULL OR action_date != ?
    """, (today, today))

    conn.commit()
    conn.close()


# ---------------- PROCESS DUE CAREGIVER ALERTS ----------------

def activate_due_caregiver_alerts(conn):
    now = datetime.now().isoformat()

    conn.execute("""
        UPDATE medicines
        SET caregiver_alerted = 1,
            caregiver_status = 'Pending'
        WHERE caregiver_alert_due IS NOT NULL
          AND caregiver_alert_due <= ?
          AND caregiver_alerted = 0
          AND status NOT IN ('Taken', 'Missed')
    """, (now,))


# ---------------- GMAIL CAREGIVER NOTIFICATION ----------------

def send_caregiver_email(medicine):

    sender = os.getenv("MEDASSIST_GMAIL_ADDRESS", "").strip()

    app_password = (
        os.getenv("MEDASSIST_GMAIL_APP_PASSWORD", "")
        .replace(" ", "")
        .strip()
    )

    caregiver_email = os.getenv(
        "MEDASSIST_CAREGIVER_EMAIL", ""
    ).strip()

    if not sender or not app_password or not caregiver_email:
        return False, (
            "Caregiver alert was recorded, but Gmail is not configured. "
            "Set MEDASSIST_GMAIL_ADDRESS, MEDASSIST_GMAIL_APP_PASSWORD, "
            "and MEDASSIST_CAREGIVER_EMAIL before starting Flask."
        )

    message = EmailMessage()

    message["Subject"] = (
        f"MedAssist: {medicine['name']} - Not Available"
    )

    message["From"] = sender
    message["To"] = caregiver_email

    message.set_content(
        "Hello,\n\n"
        "This is an automated notification from MedAssist.\n\n"
        "The user clicked 'Not Available' for a medicine reminder. "
        "Please follow up with them.\n\n"
        f"Medicine: {medicine['name']}\n"
        f"Dosage: {medicine['dosage']}\n"
        f"Scheduled time: {medicine['time']}\n"
        f"Alert time: {datetime.now().strftime('%d-%m-%Y %I:%M %p')}\n\n"
        "Regards,\nMedAssist"
    )

    try:
        with smtplib.SMTP(
            "smtp.gmail.com", 587, timeout=20
        ) as server:

            server.ehlo()
            server.starttls()
            server.ehlo()

            server.login(sender, app_password)
            server.send_message(message)

        return True, "Gmail notification sent successfully to the caregiver."

    except Exception:
        app.logger.exception(
            "Unable to send caregiver Gmail notification"
        )

        return False, (
            "Caregiver alert was recorded, but Gmail could not send the email. "
            "Check the Gmail address, App Password, and internet connection."
        )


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


# ---------------- CAREGIVER PAGE ----------------

@app.route("/caregiver")
def caregiver():
    return render_template("caregiver.html")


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
        (name, dosage, time, status, action_date,
         attempts, caregiver_alerted, caregiver_status)
        VALUES (?, ?, ?, 'Upcoming', ?, 0, 0, 'Pending')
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

    activate_due_caregiver_alerts(conn)

    medicines = conn.execute("""
        SELECT * FROM medicines
        ORDER BY time ASC
    """).fetchall()

    result = [dict(medicine) for medicine in medicines]

    conn.commit()
    conn.close()

    return jsonify(result)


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

    if (
        attempts >= 3
        and not medicine["caregiver_alerted"]
        and not medicine["caregiver_alert_due"]
    ):
        caregiver_due = (
            now + timedelta(minutes=30)
        ).isoformat()

    conn.execute("""
        UPDATE medicines
        SET attempts = ?,
            last_reminded = ?,
            caregiver_alert_due =
                COALESCE(?, caregiver_alert_due)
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


# ---------------- NOT AVAILABLE + IMMEDIATE CAREGIVER EMAIL ----------------

@app.route("/not_available/<int:medicine_id>", methods=["POST"])
def not_available(medicine_id):

    conn = get_db_connection()

    medicine = conn.execute(
        "SELECT * FROM medicines WHERE id = ?",
        (medicine_id,)
    ).fetchone()

    if medicine is None:
        conn.close()
        return jsonify({
            "success": False,
            "message": "Medicine not found."
        }), 404

    if medicine["status"] == "Taken":
        conn.close()
        return jsonify({
            "success": False,
            "message": "This medicine has already been marked as Taken."
        }), 400

    alert_time = datetime.now().isoformat()

    conn.execute("""
        UPDATE medicines
        SET status = 'Missed',
            action_date = ?,
            snoozed_until = NULL,
            caregiver_alerted = 1,
            caregiver_alert_due = ?,
            caregiver_status = 'Pending',
            caregiver_email_sent = 0,
            caregiver_email_error = NULL
        WHERE id = ?
    """, (
        date.today().isoformat(),
        alert_time,
        medicine_id
    ))

    conn.commit()
    conn.close()

    email_sent, email_message = send_caregiver_email(medicine)

    conn = get_db_connection()

    conn.execute("""
        UPDATE medicines
        SET caregiver_email_sent = ?,
            caregiver_email_error = ?
        WHERE id = ?
    """, (
        1 if email_sent else 0,
        None if email_sent else email_message,
        medicine_id
    ))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "email_sent": email_sent,
        "message": email_message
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
            caregiver_alert_due = NULL,
            caregiver_status = CASE
                WHEN ? IN ('Taken', 'Missed')
                THEN 'Resolved'
                ELSE caregiver_status
            END
        WHERE id = ?
    """, (
        status,
        date.today().isoformat(),
        status,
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


# ---------------- CHECK CAREGIVER ALERTS ----------------

@app.route("/check_caregiver_alerts", methods=["GET"])
def check_caregiver_alerts():

    conn = get_db_connection()

    activate_due_caregiver_alerts(conn)

    alerts = conn.execute("""
        SELECT * FROM medicines
        WHERE caregiver_alerted = 1
        ORDER BY caregiver_alert_due DESC
    """).fetchall()

    result = [dict(item) for item in alerts]

    conn.commit()
    conn.close()

    return jsonify(result)


# ---------------- GET CAREGIVER ALERTS ----------------

@app.route("/get_caregiver_alerts", methods=["GET"])
def get_caregiver_alerts():

    conn = get_db_connection()

    activate_due_caregiver_alerts(conn)

    alerts = conn.execute("""
        SELECT * FROM medicines
        WHERE caregiver_alerted = 1
        ORDER BY caregiver_alert_due DESC
    """).fetchall()

    result = [dict(item) for item in alerts]

    conn.commit()
    conn.close()

    return jsonify(result)


# ---------------- RESOLVE CAREGIVER ALERT ----------------

@app.route("/resolve_caregiver_alert/<int:medicine_id>", methods=["POST"])
def resolve_caregiver_alert(medicine_id):

    conn = get_db_connection()

    medicine = conn.execute("""
        SELECT id FROM medicines
        WHERE id = ? AND caregiver_alerted = 1
    """, (medicine_id,)).fetchone()

    if medicine is None:
        conn.close()
        return jsonify({
            "success": False,
            "message": "Caregiver alert not found."
        }), 404

    conn.execute("""
        UPDATE medicines
        SET caregiver_status = 'Resolved'
        WHERE id = ?
    """, (medicine_id,))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "message": "Caregiver alert marked as resolved."
    })


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":
    create_table()
    app.run(debug=True)