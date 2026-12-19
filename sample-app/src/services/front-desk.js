// Posts new bookings to the team chat. The address is set per clinic.
async function notifyFrontDesk(booking) {
  await fetch(process.env.FRONT_DESK_WEBHOOK, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: `New booking: ${booking.name}, ${booking.reason}` }),
  });
}

module.exports = { notifyFrontDesk };
