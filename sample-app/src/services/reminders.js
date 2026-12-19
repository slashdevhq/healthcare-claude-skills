const twilio = require("twilio");

const client = twilio(process.env.TWILIO_SID, process.env.TWILIO_TOKEN);

async function sendReminder(appointment) {
  await client.messages.create({
    from: process.env.CLINIC_PHONE,
    to: appointment.phone,
    body: `Hi ${appointment.name}, your visit is booked for ${appointment.startsAt}.`,
  });
}

module.exports = { sendReminder };
