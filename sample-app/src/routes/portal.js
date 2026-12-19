const router = require("express").Router();
const db = require("../lib/db");
const logger = require("../lib/logger");
const { audit } = require("../lib/audit");
const { requireLogin } = require("../lib/auth");

// Everything below is for signed-in patients.
router.use(requireLogin);

router.get("/me", async (req, res) => {
  await audit(req.user, "portal.profile", req.user.patientId);
  const me = await db.query("SELECT * FROM patients WHERE id = $1", [req.user.patientId]);
  logger.info("portal profile", logger.redact(me.rows[0]));
  res.json(me.rows[0]);
});

router.get("/results/:resultId", async (req, res) => {
  const result = await db.query("SELECT * FROM lab_results WHERE id = $1", [req.params.resultId]);
  res.json(result.rows[0]);
});

router.get("/messages/:messageId", async (req, res) => {
  const message = await db.query(
    "SELECT * FROM messages WHERE id = $1 AND patient_id = $2",
    [req.params.messageId, req.user.patientId]
  );
  if (!message.rows[0]) return res.status(404).json({ error: "Not found" });
  await audit(req.user, "portal.message", req.user.patientId);
  res.json(message.rows[0]);
});

module.exports = router;
