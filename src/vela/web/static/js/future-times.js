// G-2347: son mumun sağındaki boş alanda zaman ekseni ve imleç tarih yazsın diye gelecek mumların zamanları.
// Resmî tatiller bilinmez: o günler de sıradan gün gibi yazar.

const DAY = 86400;
const weekday = (time) => new Date(time * 1000).getUTCDay();
const dayOf = (time) => Math.floor(time / DAY) * DAY;

/** `times`: mumların zamanları (saniye, artan). Dönen: son mumdan sonraki `count` mumun zamanları. */
export function futureTimes(times, timeframe, count = 260) {
  const last = times.at(-1);
  if (last === undefined) return [];
  const upcoming = [];
  if (timeframe === '1mo') {
    const from = new Date(last * 1000);
    for (let i = 1; i <= count; i += 1) upcoming.push(Date.UTC(from.getUTCFullYear(), from.getUTCMonth() + i, 1) / 1000);
    return upcoming;
  }
  if (timeframe === '1w') {
    for (let i = 1; i <= count; i += 1) upcoming.push(last + i * 7 * DAY);
    return upcoming;
  }
  const recent = times.slice(-400);
  const open = new Set(recent.map(weekday)); // hafta sonu işlem gören kripto
  const trades = (time) => open.has(6) || (weekday(time) !== 0 && weekday(time) !== 6);
  // Gün içi mumların saatleri son bitmiş günden alınır; günlükte günde tek saat vardır.
  const days = [...new Set(recent.map(dayOf))].filter((day) => trades(day));
  const model = timeframe === '1d' ? dayOf(last) : days.at(-2) ?? days.at(-1) ?? dayOf(last);
  const slots = recent.filter((time) => dayOf(time) === model).map((time) => time - model);
  if (!slots.length) return [];
  for (let day = dayOf(last); upcoming.length < count; day += DAY) {
    if (trades(day)) upcoming.push(...slots.map((slot) => day + slot).filter((time) => time > last));
  }
  return upcoming.slice(0, count);
}
