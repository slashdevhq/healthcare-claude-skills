const router = require("express").Router();
const db = require("../lib/db");
const logger = require("../lib/logger");
const { audit } = require("../lib/audit");
const { requireLogin, requireClinician } = require("../lib/auth");
const { openChart } = require("../lib/patient-store");
const { summarizeVisit } = require("../services/visit-summary");

router.get("/count", requireLogin, async (req, res) => {
  const result = await db.query("SELECT count(*) FROM patients");
  res.json({ total: Number(result.rows[0].count) });
});

router.get("/:id", requireClinician, async (req, res) => {
  const patient = await openChart(req.user, req.params.id);
  logger.info("patient name and date of birth loaded", { patientId: patient.id });
  res.json(patient);
});

router.get("/:id/notes", requireLogin, async (req, res) => {
  await audit(req.user, "notes.view", req.params.id);
  const notes = await db.query("SELECT * FROM notes WHERE patient_id = $1", [req.params.id]);
  res.json(notes.rows);
});

router.put("/:id", requireClinician, async (req, res) => {
  const { name, phone, email } = req.body;
  const updated = await db.query(
    "UPDATE patients SET name = $1, phone = $2, email = $3 WHERE id = $4 RETURNING *",
    [name, phone, email, req.params.id]
  );
  logger.info("patient updated", { changes: req.body });
  res.json(updated.rows[0]);
});

router.get("/:id/allergies", requireClinician, async (req, res) => {
  const result = await db.query("SELECT * FROM allergies WHERE patient_id = $1", [req.params.id]);
  logger.info("allergies viewed", { userId: req.user.id });
  res.json(result.rows);
});

router.post("/:id/summary", requireClinician, async (req, res) => {
  const patient = await openChart(req.user, req.params.id);
  const summary = await summarizeVisit(patient, req.body.visitNote);
  const label = `${patient.name} (${patient.dob})`;
  logger.info("summary ready for " + label);
  res.json({ summary });
});

module.exports = router;
