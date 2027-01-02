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
  if (timeframe === '1mo') { // aylık mumun tarihi ayın son günüdür
    const from = new Date(last * 1000);
    for (let i = 1; i <= count; i += 1) upcoming.push(Date.UTC(from.getUTCFullYear(), from.getUTCMonth() + i + 1, 0) / 1000);
    return upcoming;
  }
  if (timeframe === '1w') {
    for (let i = 1; i <= count; i += 1) upcoming.push(last + i * 7 * DAY);
    return upcoming;
  }
  const recent = times.slice(-400);
  const open = new Set(recent.map(weekday)); // hafta sonu işlem gören kripto
  const trades = (time) => open.has(6) || (weekday(time) !== 0 && weekday(time) !== 6);
  // Gün içi mumların saatleri son günlerden alınır; günlükte günde tek saat vardır.
  const days = [...new Set(recent.map(dayOf))].filter((day) => trades(day));
  const slotsOf = (day) => recent.filter((time) => dayOf(time) === day).map((time) => time - day);
  // En çok mumu olan yakın gün örnek alınır: yarım gün çalışılan günün kısa saatleri geleceğe taşınmaz.
  const model = timeframe === '1d' ? slotsOf(dayOf(last))
    : days.slice(-6, -1).map(slotsOf).reduce((best, next) => (next.length >= best.length ? next : best), slotsOf(days.at(-1) ?? dayOf(last)));
  // Yaz / kış saati değişti: borsa aynı yerel saatte açılır, mumların saati bir saat kayar.
  const moved = slotsOf(dayOf(last))[0] - model[0];
  const slots = Math.abs(moved) === 3600 ? model.map((slot) => slot + moved) : model;
  if (!slots.length) return [];
  for (let day = dayOf(last); upcoming.length < count; day += DAY) {
    if (trades(day)) upcoming.push(...slots.map((slot) => day + slot).filter((time) => time > last));
  }
  return upcoming.slice(0, count);
}
