const router = require("express").Router();
const db = require("../lib/db");
const { audit } = require("../lib/audit");
const { requireLogin } = require("../lib/auth");
const { isHoliday } = require("../services/holidays");
const { sendReminder } = require("../services/reminders");
const { notifyFrontDesk } = require("../services/front-desk");
const { track } = require("../services/analytics");

const WEBSITE = { id: "website" };

router.get("/open-slots", async (req, res) => {
  if (await isHoliday(req.query.day)) return res.json([]);
  const slots = await db.query("SELECT starts_at FROM slots WHERE day = $1 AND taken = false", [req.query.day]);
  res.json(slots.rows);
});

router.post("/", async (req, res) => {
  const form = req.body;
  const saved = await db.query(
    "INSERT INTO appointments (name, phone, email, reason, starts_at) VALUES ($1, $2, $3, $4, $5) RETURNING id, patient_id",
    [form.name, form.phone, form.email, form.reason, form.startsAt]
  );
  await audit(WEBSITE, "appointment.create", saved.rows[0].patient_id);
  await sendReminder(form);
  await notifyFrontDesk(form);
  track("booking_completed", { email: form.email, reason: form.reason });
  res.redirect(`/thanks.html?name=${encodeURIComponent(form.name)}&reason=${encodeURIComponent(form.reason)}`);
});

router.post("/:id/cancel", requireLogin, async (req, res) => {
  const row = await db.query("UPDATE appointments SET status = 'cancelled' WHERE id = $1 RETURNING *", [req.params.id]);
  await audit(req.user, "appointment.cancel", row.rows[0].patient_id);
  track("booking_cancelled", { source: "portal" });
  res.json(row.rows[0]);
});

module.exports = router;
