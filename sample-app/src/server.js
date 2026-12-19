const express = require("express");
const Sentry = require("@sentry/node");
const db = require("./lib/db");
const logger = require("./lib/logger");

Sentry.init({ dsn: process.env.SENTRY_DSN });

const app = express();
app.use(express.json());
app.use(express.static("public"));

app.get("/health", (req, res) => res.json({ ok: true }));

app.get("/internal/recent-patients", async (req, res) => {
  const result = await db.query("SELECT * FROM patients ORDER BY created_at DESC LIMIT 20");
  res.json(result.rows);
});

app.use("/patients", require("./routes/patients"));
app.use("/portal", require("./routes/portal"));
app.use("/appointments", require("./routes/appointments"));

app.use((err, req, res, next) => {
  Sentry.captureException(err, {
    extra: { path: req.route && req.route.path, body: req.body },
  });
  logger.error("request failed", { code: err.code, route: req.route && req.route.path });
  res.status(500).json({ error: "Something went wrong" });
});

module.exports = app;
