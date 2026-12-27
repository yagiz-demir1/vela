// Haberler → Ekonomik takvim (07.12; ekran G-1833): üstte merkez bankası faizleri, solda ay görünümü, sağda yaklaşan ya
// da geçmiş olaylar. Satıra basınca olayın geçmişi açılır (calendar-chart.js). Veri GitHub'da her gün resmi kaynaklardan
// yenilenir; sunucu indirir (calendar_api.py). Günler ve saatler Ayarlar → Saat seçimine göredir.

import { fetchCalendar } from './api.js';
import { drawHistory } from './calendar-chart.js';
import { $, element, setBoxStatus } from './dom.js';
import { ownText } from './event-parts.js';
import { flag } from './flags.js';
import { bindPageButton } from './pages.js';
import { clockOptions, dayStart, formatMoment } from './clock.js';
import { locale, t } from './i18n.js';
import { withPercent } from './format.js';

const FLAGS = { US: 'us', EA: 'eu', TR: 'tr', GB: 'gb', JP: 'jp' };
const BANKS = [['fed_faiz', 'Fed'], ['ecb_faiz', 'ECB'], ['tcmb_faiz', 'TCMB'], ['boe_faiz', 'BoE'], ['boj_faiz', 'BoJ']];
// Ülke ayrı sütunda yazdığı için olay adında tekrarlanmaz.
const NAMES = {
  ecb_faiz: 'ECB faiz kararı', tcmb_faiz: 'TCMB faiz kararı', us_tufe: 'Enflasyon, yıllık',
  us_istihdam: 'Tarım dışı istihdam, aylık', us_issizlik: 'İşsizlik oranı', ea_tufe: 'Öncü enflasyon, yıllık',
  uk_tufe: 'Enflasyon, yıllık', tr_tufe: 'Enflasyon, yıllık', jp_tufe: 'Enflasyon, yıllık',
};
const FED_HALF_RANGE = 0.125; // Fed faizi dosyada hedef aralığın ortasıdır; ekranda aralık yazılır
const FIRST_MONTHS = 3;
const MORE_MONTHS = 6;
const state = { data: null, past: false, category: '', openId: null, month: '', day: '', months: FIRST_MONTHS };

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

/** Tür süzgeci (boş süzmez). */
export const filterRows = (rows, category = '') => rows.filter((row) => !category || row.category === category);

/** Bir anın ekrandaki günü: "2026-12-27" (Ayarlar → Saat dilimiyle). */
export function dayKey(moment) {
  const parts = new Intl.DateTimeFormat('en-US', clockOptions({ year: 'numeric', month: '2-digit', day: '2-digit' }));
  const seen = Object.fromEntries(parts.formatToParts(moment).map((part) => [part.type, part.value]));
  return `${seen.year}-${seen.month}-${seen.day}`;
}

/** Yaklaşanlarda "önceki" yalnız olayın ilk satırında bilinir: arada yeni değer açıklanacak. */
export function nextOccurrences(upcoming) {
  const seen = new Set();
  return new Set(upcoming.filter((row) => !seen.has(row.event) && seen.add(row.event)).map((row) => row.id));
}

const dayFormat = (day, options) => new Intl.DateTimeFormat(locale(), { ...options, timeZone: 'UTC' }).format(new Date(`${day}T12:00:00Z`));
const shortDay = (day) => dayFormat(day, { day: 'numeric', month: 'short' });
const monthName = (month) => dayFormat(`${month}-15`, { month: 'long', year: 'numeric' });

/** "2026-11" → "Kas 2026" (seçili dilin kısa ay adı); boş → "". */
export const periodText = (period) => (period ? dayFormat(`${period}-15`, { month: 'short', year: 'numeric' }) : '');

const numberText = (number) => number.toLocaleString(locale(), { maximumFractionDigits: 3 });

/** Değer metni: "3.875" + "%" → "%3,875"; "-6" + "bin kişi" → "-6 bin"; Fed → aralık "%3,75–4"; boş → "". */
export function valueText(value, unit, event = '') {
  if (value === '' || value === null || value === undefined) return '';
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  if (event === 'fed_faiz') return withPercent(`${numberText(number - FED_HALF_RANGE)}–${numberText(number + FED_HALF_RANGE)}`);
  const text = numberText(number);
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

/** Ay görünümü: ayın ilk gününden önceki boş kutu sayısı (hafta pazartesi başlar) ve gün sayısı. */
export function monthShape(month) {
  const [year, number] = month.split('-').map(Number);
  return { blanks: (new Date(Date.UTC(year, number - 1, 1)).getUTCDay() + 6) % 7, days: new Date(Date.UTC(year, number, 0)).getUTCDate() };
}

export function shiftMonth(month, step) {
  const [year, number] = month.split('-').map(Number);
  return new Date(Date.UTC(year, number - 1 + step, 1)).toISOString().slice(0, 7);
}

const daysBetween = (from, to) => Math.round((Date.parse(to) - Date.parse(from)) / 86400000);
const nameOf = (row) => NAMES[row.event] ?? row.title;
const countryOf = (row) => state.data.countries[row.country] ?? row.country;

function bankCard([code, label], split) {
  const last = split.past.find((row) => row.event === code && row.actual !== '');
  if (!last) return null;
  const next = split.upcoming.find((row) => row.event === code);
  const button = element('button');
  button.type = 'button';
  button.dataset.olay = code;
  const head = element('span', 'takvim-banka');
  head.append(flag(FLAGS[last.country]), label);
  const change = last.previous === '' ? 0 : Number(last.actual) - Number(last.previous);
  const moved = change ? `${change > 0 ? '▲' : '▼'} ${t(`${numberText(Math.abs(change))} puan`)}` : t('değişmedi');
  button.append(head, ownText('strong', '', valueText(last.actual, last.unit, code)),
    ownText('small', '', `${moved}, ${shortDay(last.day)}`),
    ownText('small', '', next ? `${t('sıradaki')} ${shortDay(next.day)}` : ''));
  button.addEventListener('click', () => {
    if (!next) return;
    state.category = '';
    state.openId = next.id;
    goToDay(next.day);
  });
  return button;
}

function renderMonth(rows) {
  const today = dayKey(new Date());
  const { blanks, days } = monthShape(state.month);
  const byDay = groupRows(rows);
  const cells = ['2024-01-01', '2024-01-02', '2024-01-03', '2024-01-04', '2024-01-05', '2024-01-06', '2024-01-07']
    .map((day) => ownText('i', '', dayFormat(day, { weekday: 'short' })));
  for (let i = 0; i < blanks; i += 1) cells.push(element('span'));
  for (let number = 1; number <= days; number += 1) {
    const day = `${state.month}-${String(number).padStart(2, '0')}`;
    const events = byDay.get(day) ?? [];
    const cell = ownText(events.length ? 'button' : 'span', '', String(number));
    cell.classList.toggle('bugun', day === today);
    cell.classList.toggle('secili', day === state.day);
    const dots = element('span', 'takvim-noktalar');
    for (const category of new Set(events.map((row) => row.category))) {
      const dot = element('u');
      dot.dataset.tur = category;
      dots.append(dot);
    }
    cell.append(dots);
    if (events.length) {
      cell.type = 'button';
      cell.dataset.gun = day;
      cell.title = events.map((row) => `${t(countryOf(row))}: ${t(nameOf(row))}`).join('\n');
      cell.setAttribute('aria-label', `${dayFormat(day, { day: 'numeric', month: 'long' })}, ${cell.title.replaceAll('\n', ', ')}`);
      cell.addEventListener('click', () => goToDay(day));
    }
    cells.push(cell);
  }
  $('takvim-izgara').replaceChildren(...cells);
  $('takvim-ay-adi').textContent = monthName(state.month);
  const months = state.data.rows.map((row) => row.day.slice(0, 7)).sort();
  $('takvim-onceki-ay').disabled = state.month <= months[0];
  $('takvim-sonraki-ay').disabled = state.month >= months.at(-1);
}

function countdown(day) {
  const left = daysBetween(dayKey(new Date()), day);
  if (left === 0) return t('bugün');
  return left === 1 ? t('yarın') : t(`${left} gün`);
}

function actualCell(row, first) {
  if (!state.past) return ownText('span', 'takvim-deger takvim-kalan', first ? countdown(row.day) : '');
  const text = valueText(row.actual, row.unit, row.event);
  if (!text) {
    return element('span', 'takvim-deger soluk-not', state.data.not_published?.includes(row.id) ? 'yıllık yok' : 'veri bekleniyor');
  }
  const cell = element('span', 'takvim-deger');
  const way = direction(row.actual, row.previous);
  if (way) cell.append(element('em', '', way === 'yukari' ? '▲' : '▼'));
  cell.append(element('span', '', text));
  return cell;
}

function eventRow(row, { firstOfDay, first, showPrevious }) {
  const day = row.day;
  const button = element('button', 'takvim-satir');
  button.type = 'button';
  button.dataset.id = row.id;
  button.dataset.olay = row.event;
  button.dataset.gun = day;
  button.setAttribute('aria-expanded', String(state.openId === row.id));
  const country = element('span', 'takvim-ulke');
  country.append(flag(FLAGS[row.country]), element('span', '', countryOf(row)));
  const clock = row.time_utc ? ownText('span', 'takvim-saat', formatMoment(eventMoment(row), { hour: '2-digit', minute: '2-digit' }))
    : element('span', 'takvim-saat', 'gün içinde');
  button.append(
    ownText('span', 'takvim-gun', firstOfDay ? dayFormat(day, { day: 'numeric', month: 'short', weekday: 'short' }) : ''),
    clock, country, element('span', 'takvim-olay', nameOf(row)), ownText('span', 'takvim-donem', periodText(row.period)),
    actualCell(row, first), element('span', 'takvim-onceki', showPrevious ? valueText(row.previous, row.unit, row.event) : ''),
  );
  button.addEventListener('click', () => {
    state.openId = state.openId === row.id ? null : row.id;
    render();
    findRow(row.id)?.focus({ preventScroll: true });
  });
  return button;
}

const findRow = (id) => $('takvim-liste').querySelector(`[data-id="${CSS.escape(id)}"]`);

/** Açılan satır: değer ve günü, resmi sayfa, olayın bütün geçmişinin çizimi. */
function detail(row) {
  const box = element('div', 'takvim-ayrinti');
  box.dataset.tur = row.category;
  const head = element('div', 'takvim-ayrinti-ust');
  const value = element('b');
  const when = ownText('span', '', '');
  const link = element('a', '', 'Resmi sayfa');
  link.href = row.url;
  link.target = '_blank';
  link.rel = 'noopener';
  head.append(value, when, link);
  box.append(head);
  const history = splitEvents(state.data.rows.filter((item) => item.event === row.event && item.actual !== '')).past.reverse();
  const show = (item) => {
    value.textContent = valueText(item.actual, item.unit, item.event);
    when.textContent = dayFormat(item.day, { day: 'numeric', month: 'long', year: 'numeric' });
  };
  if (history.length) {
    const chosen = history.find((item) => item.id === row.id) ?? history.at(-1);
    show(chosen);
    box.append(drawHistory(history.map((item) => ({ at: eventMoment(item).getTime(), value: Number(item.actual), item })), {
      kind: row.category === 'faiz' ? 'basamak' : row.event === 'us_istihdam' ? 'cubuk' : 'cizgi',
      label: `${t(countryOf(row))}, ${t(nameOf(row))}`,
      axis: (point) => periodText(point.item.day.slice(0, 7)),
      onPick: (point) => show(point?.item ?? chosen),
    }));
  }
  return box;
}

function groupRows(rows, key = (row) => row.day) {
  const groups = new Map();
  for (const row of rows) {
    if (!groups.has(key(row))) groups.set(key(row), []);
    groups.get(key(row)).push(row);
  }
  return groups;
}

function renderList(rows) {
  const split = splitEvents(rows);
  const list = state.past ? split.past : split.upcoming;
  const next = nextOccurrences(split.upcoming);
  const months = [...groupRows(list, (row) => row.day.slice(0, 7))];
  const nodes = [];
  months.slice(0, state.months).forEach(([month, events], index) => {
    const head = element('div', 'takvim-satir takvim-ay-basligi');
    head.append(ownText('h2', '', monthName(month)));
    if (index === 0) {
      head.append(element('span', 'takvim-deger', state.past ? 'Açıklanan' : ''), element('span', 'takvim-onceki', 'Önceki'));
    }
    nodes.push(head);
    let shownDay = '';
    for (const row of events) {
      const day = row.day;
      nodes.push(eventRow(row, { firstOfDay: day !== shownDay, first: row === list[0], showPrevious: state.past || next.has(row.id) }));
      if (state.openId === row.id) nodes.push(detail(row));
      shownDay = day;
    }
  });
  if (!nodes.length) nodes.push(element('p', 'soluk-not', 'Bu seçimle olay yok.'));
  $('takvim-liste').replaceChildren(...nodes);
  const more = $('takvim-daha');
  more.hidden = months.length <= state.months;
  more.textContent = state.past ? 'Daha eski' : 'Daha ileri';
}

/** Satırların ekrandaki günü; sayfa açıkken saat dilimi ayarı değişebilir, her çizimde yenilenir. */
function stampDays() {
  for (const row of state.data.rows) row.day = dayKey(eventMoment(row));
}

function render() {
  if (!state.data?.rows.length) return;
  stampDays();
  const rows = filterRows(state.data.rows, state.category);
  const everything = splitEvents(state.data.rows);
  $('takvim-faizler').replaceChildren(...BANKS.map((bank) => bankCard(bank, everything)).filter(Boolean));
  for (const button of $('takvim-turler').children) button.setAttribute('aria-pressed', String(button.dataset.tur === state.category));
  $('takvim-yaklasan').setAttribute('aria-pressed', String(!state.past));
  $('takvim-gecmis').setAttribute('aria-pressed', String(state.past));
  renderMonth(rows);
  renderList(rows);
}

/** Güne gider: doğru sekmeyi açar, gereken ayları gösterir, o günün ilk satırına kaydırır. */
function goToDay(day) {
  const split = splitEvents(filterRows(state.data.rows, state.category));
  const onDay = (row) => row.day === day;
  state.past = !split.upcoming.some(onDay);
  const list = state.past ? split.past : split.upcoming;
  const months = [...new Set(list.map((row) => row.day.slice(0, 7)))];
  state.months = Math.max(state.months, months.indexOf(day.slice(0, 7)) + 1);
  state.day = day;
  state.month = day.slice(0, 7);
  render();
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  $('takvim-liste').querySelector(`[data-gun="${day}"]`)?.scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' });
}

function showTab(past) {
  Object.assign(state, { past, months: FIRST_MONTHS, openId: null, day: '' });
  const split = splitEvents(state.data?.rows ?? []);
  const first = (past ? split.past : split.upcoming)[0];
  if (first) state.month = first.day.slice(0, 7);
  render();
}

async function load(refresh = false) {
  if (refresh || !state.data) setBoxStatus('takvim-durum', refresh ? 'GitHub\'dan yenileniyor…' : 'Yükleniyor…', 'calisiyor');
  try {
    const data = await fetchCalendar(refresh);
    state.data = data;
    stampDays();
    if (state.month) render(); else showTab(false);
    const updated = data.updated ? formatMoment(new Date(data.updated), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '';
    if (updated) $('takvim-yenile').replaceChildren(element('span', '', 'Son güncelleme'), ' ', ownText('span', '', updated));
    if (!data.rows.length) {
      setBoxStatus('takvim-durum', data.warning ?? 'Takvim henüz oluşturulmadı.', data.warning ? 'hata' : 'bos');
    } else if (data.warning) {
      setBoxStatus('takvim-durum', `${data.warning} Eldeki takvim gösteriliyor.`, 'hata');
    } else {
      setBoxStatus('takvim-durum', '', 'bos');
    }
  } catch (error) {
    setBoxStatus('takvim-durum', `Takvim alınamadı: ${error.message}`, 'hata');
  }
}

export function setupCalendarPage() {
  bindPageButton('takvim', () => load(false));
  $('takvim-yenile').addEventListener('click', () => load(true));
  $('takvim-yaklasan').addEventListener('click', () => showTab(false));
  $('takvim-gecmis').addEventListener('click', () => showTab(true));
  $('takvim-daha').addEventListener('click', () => { state.months += MORE_MONTHS; render(); });
  for (const [id, step] of [['takvim-onceki-ay', -1], ['takvim-sonraki-ay', 1]]) {
    $(id).addEventListener('click', () => {
      if (!state.data?.rows.length) return;
      stampDays();
      state.month = shiftMonth(state.month, step);
      renderMonth(filterRows(state.data.rows, state.category));
    });
  }
  for (const button of $('takvim-turler').children) {
    button.addEventListener('click', () => {
      state.category = state.category === button.dataset.tur ? '' : button.dataset.tur;
      state.openId = null;
      render();
    });
  }
}
