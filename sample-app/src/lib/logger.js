function write(level, message, fields = {}) {
  process.stdout.write(JSON.stringify({ level, message, ...fields }) + "\n");
}

// Keeps only the fields that are safe to store in a log.
function redact(record) {
  return { id: record.id, status: record.status };
}

module.exports = {
  info: (message, fields) => write("info", message, fields),
  warn: (message, fields) => write("warn", message, fields),
  error: (message, fields) => write("error", message, fields),
  redact,
};
