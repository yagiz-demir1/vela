// Haberler → Ekonomik takvim (07.12): faiz kararları ve önemli veri açıklamaları; resmi tarihler, açıklanan değer,
// bir önceki değer. Veri GitHub'da her iş günü resmi kaynaklardan yenilenir; sunucu indirir (calendar_api.py).
// Yaklaşan / geçmiş ayrımı ve süzme burada yapılır; saatler bilgisayarın saat dilimiyle gösterilir.

import { fetchCalendar } from './api.js';
import { $, element, setBoxStatus, messageRow } from './dom.js';
import { bindPageButton, showPage } from './pages.js';
import { dayStart, formatMoment } from './clock.js';
import { locale, t } from './i18n.js';
import { withPercent } from './format.js';

const FLAGS = { TR: 'TR', US: 'ABD', EA: 'EUR', GB: 'GBR', JP: 'JPN' };
const PAST_LIMIT = 80;
const state = { data: null, country: 'hepsi', category: 'hepsi', showAllPast: false };

/** Olayın anı (Date). Saat yoksa ekrandaki o günün sonu: gün bitmeden "geçmiş" sayılmaz, sıra görünen güne uyar (G-1499). */
export function eventMoment(row) {
  return row.time_utc ? new Date(`${row.date}T${row.time_utc}:00Z`) : new Date(Date.parse(dayStart(row.date, 1)) - 1000);
}

/** Satırları yaklaşan (eskiden yeniye) ve geçmiş (yeniden eskiye) olarak ayırır. */
export function splitEvents(rows, now = new Date()) {
  const upcoming = [];
  const past = [];
  for (const row of rows) (eventMoment(row) >= now ? upcoming : past).push(row);
  const byMoment = (a, b) => eventMoment(a) - eventMoment(b);
  upcoming.sort(byMoment);
  past.sort((a, b) => byMoment(b, a));
  return { upcoming, past };
}

/** Ülke ve tür süzgeci ('hepsi' süzmez). */
export function filterRows(rows, country = 'hepsi', category = 'hepsi') {
  return rows.filter((row) => (country === 'hepsi' || row.country === country)
    && (category === 'hepsi' || row.category === category));
}

/** "2026-11" → "Kas 2026" (seçili dilin kısa ay adı); boş → "". */
export function periodText(period) {
  if (!period) return '';
  return new Intl.DateTimeFormat(locale(), { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${period}-01T00:00:00Z`));
}

/** Değer metni: "3.875" + "%" → "%3,875"; "-6" + "bin kişi" → "-6 bin"; boş → "". */
export function valueText(value, unit) {
  if (value === '' || value === null || value === undefined) return '';
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  const text = number.toLocaleString(locale(), { maximumFractionDigits: 3 });
  if (unit === '%') return withPercent(text);
  if (unit === 'bin kişi') return `${number > 0 ? '+' : ''}${text} bin`;
  return text;
}

/** Açıklanan değerin önceki değere göre yönü: 'yukari', 'asagi' ya da ''. */
export function direction(actual, previous) {
  if (actual === '' || previous === '' || actual == null || previous == null) return '';
  const diff = Number(actual) - Number(previous);
  if (Number.isNaN(diff) || diff === 0) return '';
  return diff > 0 ? 'yukari' : 'asagi';
}

const DAY = { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' };
const TIME = { hour: '2-digit', minute: '2-digit' }; // 10.12: saat dilimi ve biçimi Ayarlar → Saat'ten

/** Gün ve saat metni bilgisayarın saat diliminde; saat bilinmiyorsa gün kaynaktaki gibi kalır. */
function whenText(row) {
  if (!row.time_utc) return [new Intl.DateTimeFormat(locale(), DAY).format(new Date(`${row.date}T12:00:00Z`)), '–'];
  const moment = eventMoment(row);
  return [formatMoment(moment, DAY), formatMoment(moment, TIME)];
}

function setStatus(text, kind) {
  setBoxStatus('takvim-durum', text, kind);
}

function eventRow(row, { past, next }) {
  const tr = element('tr');
  tr.dataset.olay = row.event;
  tr.dataset.ulke = row.country;
  if (next) tr.classList.add('siradaki');
  const [day, clock] = whenText(row);
  const countries = state.data?.countries ?? {};
  const country = element('td', 'ulke', FLAGS[row.country] ?? row.country);
  country.title = countries[row.country] ?? row.country;
  const title = element('td', 'olay');
  const link = element('a', '', row.title);
  link.href = row.url;
  link.target = '_blank';
  link.rel = 'noopener';
  link.title = `Resmi kaynak: ${row.source}`;
  title.append(link);
  let actualText = valueText(row.actual, row.unit);
  if (past && !actualText) actualText = 'veri bekleniyor';
  const actual = element('td', `deger ${direction(row.actual, row.previous)}`, actualText);
  if (past && !row.actual) actual.title = 'Olay geçti; değer resmi veri serisinde henüz yayımlanmadı. Faiz kararlarında seri birkaç gün gecikebilir.';
  if (!row.actual) actual.classList.add('soluk-not');
  // Gün ve saat seçili dilin biçiminde yazılır; sözlükten geçmez ("Sat" = cumartesi, "Sat" = sat değil).
  const dayCell = element('td', 'gun', day);
  if (next) dayCell.dataset.etiket = t('sıradaki'); // G-1196: etiket seçili dilde (CSS içeriği çevrilmiyordu)
  const clockCell = element('td', 'saat', clock);
  dayCell.translate = false;
  clockCell.translate = false;
  const periodCell = element('td', 'donem', periodText(row.period));
  periodCell.translate = false;
  tr.append(
    dayCell, clockCell, country, title,
    periodCell, actual,
    element('td', 'deger', valueText(row.previous, row.unit)),
    element('td', 'deger soluk-not', valueText(row.forecast, row.unit) || '–'),
  );
  return tr;
}

function render() {
  const data = state.data;
  if (!data) return;
  const rows = filterRows(data.rows, state.country, state.category);
  const { upcoming, past } = splitEvents(rows);
  const upcomingBody = $('takvim-yaklasan').querySelector('tbody');
  upcomingBody.replaceChildren(...(upcoming.length
    ? upcoming.map((row, i) => eventRow(row, { past: false, next: i === 0 }))
    : [messageRow('Bu süzgeçle yaklaşan olay yok.', 8)]));
  const shown = state.showAllPast ? past : past.slice(0, PAST_LIMIT);
  const pastBody = $('takvim-gecmis').querySelector('tbody');
  pastBody.replaceChildren(...(shown.length
    ? shown.map((row) => eventRow(row, { past: true, next: false }))
    : [messageRow('Bu süzgeçle geçmiş olay yok.', 8)]));
  const more = $('takvim-daha');
  more.hidden = state.showAllPast || past.length <= PAST_LIMIT;
  more.textContent = `Bütün geçmişi göster (${past.length})`;
  $('takvim-sayilar').textContent = `${upcoming.length} yaklaşan · ${past.length} geçmiş`;
}

function fillFilters(data) {
  const country = $('takvim-ulke');
  if (country.options.length <= 1) {
    for (const [code, name] of Object.entries(data.countries)) country.append(new Option(name, code));
  }
  const category = $('takvim-tur');
  if (category.options.length <= 1) {
    for (const [code, name] of Object.entries(data.categories)) category.append(new Option(name, code));
  }
}

async function load(refresh = false) {
  setStatus(refresh ? 'GitHub\'dan yenileniyor…' : 'Yükleniyor…', 'calisiyor');
  try {
    const data = await fetchCalendar(refresh);
    state.data = data;
    fillFilters(data);
    render();
    if (!data.rows.length) {
      setStatus(data.warning ?? 'Takvim henüz oluşturulmadı.', data.warning ? 'hata' : 'bos');
    } else if (data.warning) {
      setStatus(`${data.warning} Eldeki takvim gösteriliyor.`, 'hata');
    } else {
      setStatus('', 'bos');
    }
  } catch (error) {
    setStatus(`Takvim alınamadı: ${error.message}`, 'hata');
  }
}

export function setupCalendarPage() {
  bindPageButton('takvim', () => load(false));
  $('takvim-geri').addEventListener('click', () => showPage(null));
  $('takvim-yenile').addEventListener('click', () => load(true));
  $('takvim-ulke').addEventListener('change', (event) => { state.country = event.target.value; render(); });
  $('takvim-tur').addEventListener('change', (event) => { state.category = event.target.value; render(); });
  $('takvim-daha').addEventListener('click', () => { state.showAllPast = true; render(); });
}
