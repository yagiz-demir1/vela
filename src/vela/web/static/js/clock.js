// Saat ayarı (10.12): saatlerin gösterildiği saat dilimi ve 24/12 saat biçimi. Ayarlar penceresinden seçilir,
// bu tarayıcıda saklanır. Sadece "an" gösteren yerler kullanır (takvim, kayıt zamanları, son güncelleme);
// günlük mum tarihleri (UTC gün) ve grafiğin saatlik ekseni (borsa saati) değişmez.
import { locale } from './i18n.js';

const KEY = 'vela.saat';
export const ZONES = [
  ['', 'Bilgisayarın saati'],
  ['Europe/Istanbul', 'İstanbul'],
  ['Europe/London', 'Londra'],
  ['Europe/Berlin', 'Frankfurt'],
  ['America/New_York', 'New York'],
  ['Asia/Tokyo', 'Tokyo'],
  ['UTC', 'UTC'],
];

function clean(value) {
  const zone = ZONES.some(([code]) => code === value?.zone) ? value.zone : '';
  return { zone, hour12: value?.hour12 === true };
}

let current = { zone: '', hour12: false };
try { current = clean(JSON.parse(localStorage.getItem(KEY))); } catch { /* bozuk ya da kapalı: varsayılan */ }

export const clockSettings = () => ({ ...current });

export function setClockSettings(value) {
  current = clean(value);
  try { localStorage.setItem(KEY, JSON.stringify(current)); } catch { /* saklama kapalı: bu oturumda geçerli */ }
}

// Intl seçenekleri + ayarlanan saat dilimi ve biçim. `options` saat içermiyorsa biçim eklenmez.
export function clockOptions(options) {
  const withTime = options.hour !== undefined || options.timeStyle !== undefined;
  return { ...options, ...(current.zone ? { timeZone: current.zone } : {}), ...(withTime ? { hour12: current.hour12 } : {}) };
}

/** Ekrandaki saatin dilimi (IANA adı): ayarlanan ya da bilgisayarınki. */
export const shownZone = () => current.zone || Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';

/** Takvim gününün ("2026-12-23") ayarlanan saat diliminde başladığı an, UTC ("2026-12-22T21:00:00Z"); `add` gün eklenir. */
export function dayStart(day, add = 0) {
  const [year, month, date] = day.split('-').map(Number);
  const wanted = Date.UTC(year, month - 1, date + add);
  const parts = new Intl.DateTimeFormat('en-US', { ...(current.zone ? { timeZone: current.zone } : {}), hourCycle: 'h23',
    year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric' });
  let moment = wanted;
  for (let i = 0; i < 2; i += 1) { // ikinci tur: yaz saati geçiş günü
    const seen = Object.fromEntries(parts.formatToParts(new Date(moment)).map((part) => [part.type, Number(part.value)]));
    moment += wanted - Date.UTC(seen.year, seen.month - 1, seen.day, seen.hour, seen.minute, seen.second);
  }
  return new Date(moment).toISOString().replace('.000Z', 'Z');
}

export function formatMoment(date, options) {
  return new Intl.DateTimeFormat(locale(), clockOptions(options)).format(date);
}
