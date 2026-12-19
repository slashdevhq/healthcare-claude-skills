const logger = require("../lib/logger");

// The records service runs inside the clinic's own network.
async function syncVisit(visit) {
  const response = await fetch("http://records.internal/visits", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(visit),
  });
  if (!response.ok) {
    logger.warn("visit sync failed", { visitId: visit.id, status: response.status });
    throw new Error(`Could not sync visit for ${visit.patientName}, born ${visit.dob}`);
  }
}

module.exports = { syncVisit };
