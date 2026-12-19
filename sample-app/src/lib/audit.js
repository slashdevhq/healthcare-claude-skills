const db = require("./db");

// One row for each time somebody opens or changes a patient's record.
async function audit(user, action, patientId) {
  await db.query(
    "INSERT INTO audit_log (user_id, action, patient_id, at) VALUES ($1, $2, $3, now())",
    [user.id, action, patientId]
  );
}

module.exports = { audit };
