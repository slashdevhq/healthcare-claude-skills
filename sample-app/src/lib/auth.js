function requireLogin(req, res, next) {
  if (!req.user) return res.status(401).json({ error: "Sign in first" });
  next();
}

function requireClinician(req, res, next) {
  if (!req.user) return res.status(401).json({ error: "Sign in first" });
  if (req.user.role !== "clinician") return res.status(403).json({ error: "Not allowed" });
  next();
}

module.exports = { requireLogin, requireClinician };
