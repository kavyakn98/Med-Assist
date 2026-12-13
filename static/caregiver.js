
const alertList = document.getElementById("caregiverAlertList");

async function loadCaregiverAlerts() {
    try {
        const response = await fetch("/get_caregiver_alerts");

        if (!response.ok) {
            throw new Error("Unable to load alerts");
        }

        const alerts = await response.json();

        displayCaregiverAlerts(alerts);

    } catch (error) {
        alertList.innerHTML =
            "<p>Unable to load caregiver alerts. Please refresh.</p>";

        console.error(error);
    }
}

function displayCaregiverAlerts(alerts) {

    if (!alerts.length) {
        alertList.innerHTML = `
            <div class="empty-alerts">
                <div style="font-size:40px;">💚</div>
                <h3>No caregiver alerts</h3>
                <p>All medicine reminders are currently under control.</p>
            </div>
        `;
        return;
    }

    alertList.innerHTML = alerts.map(alert => {

        const resolved = alert.caregiver_status === "Resolved";

        const alertTime = alert.caregiver_alert_due
            ? new Date(alert.caregiver_alert_due).toLocaleString()
            : "Not available";

        return `
            <div class="caregiver-card">

                <div style="display:flex; justify-content:space-between;
                            align-items:center; gap:10px; flex-wrap:wrap;">

                    <h3>💊 ${escapeHTML(alert.name)}</h3>

                    <span class="alert-status ${resolved ? "resolved" : ""}">
                        ${resolved ? "Resolved" : "Pending"}
                    </span>

                </div>

                <p><strong>Dosage:</strong> ${escapeHTML(alert.dosage)}</p>

                <p><strong>Scheduled time:</strong>
                    ${escapeHTML(alert.time)}</p>

                <p><strong>Reminder attempts:</strong>
                    ${alert.attempts}</p>

                <p><strong>Caregiver follow-up time:</strong>
                    ${escapeHTML(alertTime)}</p>

                <p><strong>Medicine status:</strong>
                    ${escapeHTML(alert.status)}</p>

                <button
                    onclick="resolveAlert(${alert.id})"
                    ${resolved ? "disabled" : ""}>
                    ${resolved ? "Alert Resolved" : "Mark as Resolved"}
                </button>

            </div>
        `;

    }).join("");
}

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

async function resolveAlert(id) {

    try {
        const response = await fetch(
            `/resolve_caregiver_alert/${id}`,
            { method: "POST" }
        );

        const result = await response.json();

        if (!response.ok || !result.success) {
            alert(result.message || "Unable to resolve alert.");
            return;
        }

        loadCaregiverAlerts();

    } catch (error) {
        alert("Unable to connect to the server.");
        console.error(error);
    }
}

// Load alerts immediately and refresh every 15 seconds.
loadCaregiverAlerts();
setInterval(loadCaregiverAlerts, 15000);
