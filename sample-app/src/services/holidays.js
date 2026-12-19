// Public holiday lookup. Only the date is sent.
async function isHoliday(day) {
  const year = String(day).slice(0, 4);
  const response = await fetch(`https://date.nager.at/api/v3/PublicHolidays/${year}/US`);
  const holidays = await response.json();
  return holidays.some((holiday) => holiday.date === day);
}

module.exports = { isHoliday };
