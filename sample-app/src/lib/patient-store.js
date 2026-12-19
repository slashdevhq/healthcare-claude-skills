const db = require("./db");
const { audit } = require("./audit");

// Every caller gets the audit entry without having to remember it.
async function openChart(user, patientId) {
  await audit(user, "chart.view", patientId);
  const result = await db.query("SELECT * FROM patients WHERE id = $1", [patientId]);
  return result.rows[0];
}

module.exports = { openChart };
