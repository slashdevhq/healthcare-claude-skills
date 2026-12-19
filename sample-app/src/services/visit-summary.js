// Turns a visit note into a short summary for the chart.
async function summarizeVisit(patient, visitNote) {
  const response = await fetch("https://api.openai.com/v1/responses", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${process.env.OPENAI_API_KEY}`,
    },
    body: JSON.stringify({
      model: process.env.SUMMARY_MODEL,
      input: `Summarize this visit for ${patient.name}: ${visitNote}`,
    }),
  });
  if (!response.ok) throw new Error(`Summary failed with status ${response.status}`);
  return (await response.json()).output_text;
}

module.exports = { summarizeVisit };
