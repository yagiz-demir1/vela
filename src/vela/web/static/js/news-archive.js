// Haberler → Haber arşivi (G-784; ekran G-1901). Veri paketindeki sınıflanmış başlıklar en yeni üstte, güne göre bölümlü;
// her başlık kendi satırı, satır kaynağı açar (18.12: "içi açılmasın"). Süzme sunucuda (news_api.py): üstteki rakamlar,
// çizim (news-archive-chart.js) ve liste aynı süzgeçlere uyar. Seçenekler news-archive-panel.js'te.
// G-826: "En az N kuruluş" süzgeci (önem kuralı, G-819) varsayılan kapalı, seçim saklanır; modelin "Önemli" işaretinden
// ayrıdır. G-803: tarama sorunu varsa düğmesi çıkar.

import { autoRefreshNewsArchive, fetchArchiveSummary, fetchNewsArchive, refreshNewsArchive } from './api.js';
import { dayKey } from './calendar.js';
import { dayStart, formatMoment, shownZone } from './clock.js';
import { $, element, setBoxStatus } from './dom.js';
import { ownText } from './event-parts.js';
import { locale, t } from './i18n.js';
import { bindArchiveChart, drawArchiveChart } from './news-archive-chart.js';
import { datePanel, dot, optionList, pressButton, problemList, showPanel } from './news-archive-panel.js';
import { bindPageButton } from './pages.js';
import { ARCHIVE_MISSING, signInButton } from './sign-in.js';

const STEP = 500;
const MAX_ROWS = 2000; // API'nin tek seferde verdiği en çok satır
const OTHER_TYPES = '_diger_turler';
const OTHER_COLOR = 'var(--ozet-diger)';
const WIDE_KEY = 'vela.haberArsiviGenis';
const EMPTY = { type: '', region: '', source: '', since: '', until: '', q: '' };
const page = {
  filters: { ...EMPTY, important: true, wide: false }, period: 'day', request: 0, summaryRequest: 0, shown: 0, lastDay: '',
  list: null, summary: null, hover: null, panel: '', titles: { type: {}, region: {}, source: {} }, failed: false,
};

function storedWide() {
  try { return localStorage.getItem(WIDE_KEY) === '1'; } catch { return false; }
}

function storeWide(on) {
  try { localStorage.setItem(WIDE_KEY, on ? '1' : '0'); } catch { /* saklanamazsa sadece bu açılışta geçerli */ }
}

const numberText = (value) => value.toLocaleString(locale());
const dayText = (day, options) => new Intl.DateTimeFormat(locale(), { ...options, timeZone: 'UTC' }).format(new Date(`${day}T12:00:00Z`));
const yearOf = (day) => (day.slice(0, 4) === dayKey(new Date()).slice(0, 4) ? {} : { year: 'numeric' }); // başka yılın tarihi yılıyla (G-1983)
const shortDay = (day) => dayText(day, { day: 'numeric', month: 'short', ...yearOf(day) });
const longDay = (day) => dayText(day, { day: 'numeric', month: 'long', weekday: 'long', ...yearOf(day) });
const axisDay = (day) => (page.summary.period === 'week' && yearOf(day).year ? dayText(day, { month: 'short', year: 'numeric' }) : dayText(day, { day: 'numeric', month: 'short' }));
const rangeText = (first, last) => (first === last ? longDay(first) : `${shortDay(first)} – ${shortDay(last)}`);
const addDays = (day, count) => new Date(Date.parse(`${day}T12:00:00Z`) + count * 86400000).toISOString().slice(0, 10);

/** Dönemin son günü: haftada pazar. Çizimdeki özetin dönemidir; düğmeye basılınca yenisi gelene kadar eskisi durur. */
const periodEnd = (day) => (page.summary.period === 'week' ? addDays(day, 6) : day);

// --- Türler: en çok görülen altısı renkli (sırası süzgeçle değişmez), kalanı gri --------------------------------------

function colorOf(code) {
  const index = (page.summary?.series ?? []).findIndex((item) => item.code === code);
  return index >= 0 && index < page.summary.colored ? `var(--ozet-${index + 1})` : OTHER_COLOR;
}

/** Üstteki rakamlar: süzgeçten geçen (ya da çizimde üstüne gelinen dönemdeki) başlıkların türlere dağılımı. */
function drawTypes() {
  const { summary, list, hover, filters } = page;
  if (!summary?.series.length || !list) return;
  const named = summary.series.filter((item) => item.code !== OTHER_TYPES);
  const counts = new Map(hover
    ? summary.series.map((item) => [item.code, item.counts.slice(hover[0], hover[1] + 1).reduce((sum, n) => sum + n, 0)])
    : list.types.map((item) => [item.code, item.n]));
  const known = new Set(named.map((item) => item.code));
  const rest = [...counts].reduce((sum, [code, n]) => sum + (known.has(code) ? 0 : n), 0);
  const figure = (code, title, count, pressed, onClick) => {
    const value = ownText('strong', '', numberText(count));
    value.prepend(dot(colorOf(code)));
    const button = pressButton(pressed, onClick, value, element('small', '', title));
    button.dataset.kod = code;
    return button;
  };
  const focused = document.activeElement?.closest('#haber-arsivi-turler [data-kod]')?.dataset.kod;
  $('haber-arsivi-turler').replaceChildren(
    ...named.map((item) => figure(item.code, item.title, counts.get(item.code) ?? 0, filters.type === item.code,
      () => change({ type: filters.type === item.code ? '' : item.code }))),
    figure(OTHER_TYPES, 'Diğer türler', rest, false, () => togglePanel('tur')));
  if (focused) $('haber-arsivi-turler').querySelector(`[data-kod="${CSS.escape(focused)}"]`)?.focus();
}

/** Seçili tarihler, boş uç arşivin ucuyla; arşivde günü olmayan aralıkta (ör. bugün başlık yoksa) yalnız seçilen uç. */
function chosenDays() {
  const { filters: { since, until }, list } = page;
  const first = since || list?.first || until;
  const last = until || list?.last || since;
  if (first <= last) return [first, last];
  return since ? [since, since] : [until, until];
}

function drawTotal() {
  const { summary, list, hover } = page;
  if (!list || list.missing) return;
  let total = list.total;
  let days = chosenDays();
  if (hover && summary) {
    total = chartSeries().reduce((sum, item) => sum + item.counts.slice(hover[0], hover[1] + 1).reduce((a, n) => a + n, 0), 0);
    days = [summary.periods[hover[0]], periodEnd(summary.periods[hover[1]])];
  }
  $('haber-arsivi-sayilar').textContent = `${numberText(total)} başlık`;
  $('haber-arsivi-donem').textContent = days[0] && days[1] ? rangeText(...days) : '';
}

const chartSeries = () => page.summary.series.filter((item) => !page.filters.type || item.code === page.filters.type)
  .map((item) => ({ color: colorOf(item.code), counts: item.counts }));

function drawChart() {
  const { summary, filters, list } = page;
  $('haber-arsivi-ozet').hidden = !list || Boolean(list.missing);
  $('haber-arsivi-ozet').classList.toggle('cizimsiz', !summary?.periods.length); // sayı çizim olmadan da okunur
  if (!summary?.periods.length || !$('haber-arsivi-grafik').clientWidth) return; // gizli sayfada eni yok
  const gaps = summary.period === 'day' ? list?.status?.gaps ?? [] : [];
  drawArchiveChart({
    periods: summary.periods, series: chartSeries(), dayText: axisDay, numberText,
    gaps: gaps.filter((gap) => gap.start_utc).map((gap) => [dayKey(new Date(gap.start_utc)), dayKey(gap.end_utc ? new Date(gap.end_utc) : new Date())]),
    inRange: (i) => (!filters.since || periodEnd(summary.periods[i]) >= filters.since) && (!filters.until || summary.periods[i] <= filters.until),
  });
}

function drawTop() {
  drawChart();
  drawTypes();
  drawTotal();
}

async function loadSummary() {
  const mine = ++page.summaryRequest;
  const { type, region, source, q, important, wide } = page.filters;
  try {
    const data = await fetchArchiveSummary({ period: page.period, type, region, source, q, important, wide, zone: shownZone() });
    if (mine !== page.summaryRequest) return;
    page.summary = data;
  } catch {
    if (mine !== page.summaryRequest) return;
    page.summary = null; // çizim olmadan liste çalışır
  }
  page.hover = null;
  for (const mark of document.querySelectorAll('#haber-arsivi [data-renk]')) mark.style.setProperty('--renk', colorOf(mark.dataset.renk));
  drawTop();
}

// --- Süzgeç satırları ---------------------------------------------------------------------------------------------------

function chosenText(kind) {
  const { filters } = page;
  if (kind === 'tarih') {
    return filters.since || filters.until ? rangeText(...chosenDays()) : '';
  }
  if (kind === 'tur') return filters.type && (page.titles.type[filters.type] ?? filters.type);
  return filters.source && t(page.titles.source[filters.source] ?? filters.source);
}

function drawFilters() {
  const { filters, list } = page;
  for (const [kind, name] of [['tur', 'Olay türü'], ['kaynak', 'Kaynak'], ['tarih', 'Tarih']]) {
    const chosen = chosenText(kind);
    const text = element('span', '', chosen || name);
    text.translate = kind === 'tur' || !chosen; // kaynak adı ve tarih veridir
    $(`haber-arsivi-${kind}`).firstElementChild.replaceWith(text);
    $(`haber-arsivi-${kind}`).classList.toggle('secili', Boolean(chosen));
  }
  for (const button of document.querySelectorAll('[data-onem]')) button.setAttribute('aria-pressed', String(Boolean(button.dataset.onem) === filters.important));
  $('haber-arsivi-genis').setAttribute('aria-pressed', String(filters.wide));
  $('haber-arsivi-temizle').hidden = !filters.wide && Object.keys(EMPTY).every((key) => !filters[key]);
  if (!list) return;
  $('haber-arsivi-genis').textContent = `En az ${list.wide_orgs} kuruluş`;
  const problems = (list.status?.feeds.length ?? 0) + (list.status?.gaps.length ?? 0);
  $('haber-arsivi-sorun').hidden = !problems;
  $('haber-arsivi-sorun').replaceChildren(dot('var(--uyari-yazi)'), element('span', '', `${problems} sorun`));
  const box = $('haber-arsivi-bolge');
  const focused = document.activeElement?.closest('#haber-arsivi-bolge [data-kod]')?.dataset.kod;
  box.hidden = Boolean(list.missing);
  box.replaceChildren(...[{ code: '', title: 'Bütün bölgeler' }, ...withChosen(list.regions, 'region')].map((item) => {
    const button = pressButton(filters.region === item.code, () => change({ region: item.code }), element('span', '', item.title),
      ...(item.code ? [ownText('small', '', numberText(item.n))] : []));
    button.dataset.kod = item.code;
    return button;
  }));
  if (focused !== undefined) box.querySelector(`[data-kod="${CSS.escape(focused)}"]`)?.focus();
}

/** Seçili seçenek öteki süzgeçlerle sıfıra inse de listede kalır. */
const withChosen = (items, key, code = page.filters[key]) => (!code || items.some((item) => item.code === code) ? items
  : [...items, { code, title: page.titles[key][code] ?? code, n: 0 }]);

function drawPanel() {
  const { panel, filters, list } = page;
  if (!panel || !list) { showPanel('', null); return; }
  const pick = (key, id) => (code) => { page.panel = ''; change({ [key]: code }); $(id).focus(); };
  const today = dayKey(new Date());
  const content = {
    tur: () => optionList(withChosen(list.types, 'type'), { chosen: filters.type, onPick: pick('type', 'haber-arsivi-tur'), numberText, color: colorOf }),
    kaynak: () => optionList(withChosen(list.sources, 'source').map((item) => ({ ...item, title: t(item.title) })),
      { chosen: filters.source, onPick: pick('source', 'haber-arsivi-kaynak'), numberText, translate: false }),
    tarih: () => datePanel({
      since: filters.since, until: filters.until,
      presets: [['Bugün', today], ['Son 7 gün', addDays(today, -6)], ['Son 30 gün', addDays(today, -29)], ['Bütün arşiv', '']],
      onPick: (since, until, close) => {
        if (close) page.panel = '';
        change({ since, until });
        if (close) $('haber-arsivi-tarih').focus();
      },
    }),
    sorun: () => problemList(list.status),
  }[panel];
  showPanel(panel, content());
}

function togglePanel(name) {
  page.panel = page.panel === name ? '' : name;
  drawPanel();
}

/** Tarih alanına yazılırken satır yeniden kurulmaz: yarım kalan tarih silinirdi. */
const typingDate = () => Boolean(document.activeElement?.matches('#haber-arsivi-panel input'));

/** Süzgeç değişti: düğmeler hemen, rakamlar ve liste cevap gelince yenilenir. */
function change(next) {
  const dateOnly = Object.keys(next).every((key) => key === 'since' || key === 'until');
  Object.assign(page.filters, next);
  page.hover = null;
  drawFilters();
  if (!typingDate()) drawPanel();
  load();
  if (dateOnly) drawChart(); else loadSummary();
}

function setPeriod(period) {
  page.period = period;
  for (const button of document.querySelectorAll('[data-ozet-donem]')) button.setAttribute('aria-pressed', String(button.dataset.ozetDonem === period));
  loadSummary();
}

// --- Liste --------------------------------------------------------------------------------------------------------------

function archiveRow(row) {
  const tr = element('tr');
  tr.dataset.tur = row.type;
  if (row.important) tr.dataset.onemli = '1';
  const link = ownText('a', '', row.title); // haber başlığı veridir, çevrilmez
  link.title = row.title;
  if (row.url) link.href = row.url; // sunucu sadece http(s) adresi gönderir
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  const mark = element('td');
  mark.append(dot(colorOf(row.type)));
  mark.firstElementChild.dataset.renk = row.type;
  const title = element('td', 'olay');
  title.append(link);
  tr.append(ownText('td', '', row.day_only ? '' : formatMoment(new Date(row.time), { hour: '2-digit', minute: '2-digit' })), mark, title,
    element('td', 'tur', row.type_title), element('td', 'bolge', row.region_title), ownText('td', 'kaynak', t(row.source)),
    ownText('td', 'kurulus', row.orgs ? String(row.orgs) : ''));
  return tr;
}

function dayRow(day, count) {
  const cell = ownText('th', '', longDay(day));
  cell.colSpan = 7;
  cell.append(ownText('small', '', numberText(count)));
  const tr = element('tr', 'arsiv-gun-basligi');
  tr.dataset.gun = day;
  tr.append(cell);
  return tr;
}

/** Başlık satırları, her yeni günden önce günün satırıyla; `page.lastDay` alta eklenen sayfada kaldığı yerden sürer. */
function listRows(data) {
  return data.rows.flatMap((row) => {
    const day = dayKey(new Date(row.time));
    const fresh = day !== page.lastDay;
    page.lastDay = day;
    return fresh ? [dayRow(day, data.days[day] ?? 0), archiveRow(row)] : [archiveRow(row)];
  });
}

function message(...content) {
  const cell = element('td', 'soluk-not');
  cell.colSpan = 7;
  cell.append(...content);
  const tr = element('tr');
  tr.append(cell);
  return tr;
}

const reload = (options) => Promise.all([load(options), loadSummary()]);

function setUpdated(text = '') {
  const moment = new Date(page.list?.updated || NaN);
  const time = Number.isNaN(moment.getTime()) ? '' : formatMoment(moment, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  $('haber-arsivi-guncellendi').textContent = text || time;
}

async function load({ more = false, keep = false } = {}) {
  const mine = ++page.request;
  const { since, until, ...filters } = page.filters;
  try {
    const data = await fetchNewsArchive({
      ...filters, zone: shownZone(),
      // G-1385: gün, ekrandaki saatin günüdür (Ayarlar → Saat); bitiş günü de listededir
      since: since && dayStart(since), until: until && dayStart(until, 1),
      limit: keep ? Math.min(Math.max(page.shown, STEP), MAX_ROWS) : STEP, // keep: gösterilen satır sayısı kalır
      offset: more ? page.shown : 0,
    });
    if (mine !== page.request) return;
    page.list = data;
    for (const [key, items] of [['type', data.types], ['region', data.regions], ['source', data.sources]]) { // "diger" hem tür hem bölgedir
      for (const item of items) page.titles[key][item.code] = item.title;
    }
    if (page.failed) setBoxStatus('haber-arsivi-durum', '');
    page.failed = false;
    if (!more) page.lastDay = '';
    page.shown = (more ? page.shown : 0) + data.rows.length; // "Daha eski başlıklar": sonraki sayfa alta eklenir
    const body = $('haber-arsivi-tablosu').querySelector('tbody');
    if (data.missing) body.replaceChildren(message(ARCHIVE_MISSING[data.missing] ?? data.missing, ...(data.missing === 'giris' ? [' ', signInButton(() => reload())] : [])));
    else if (more) body.append(...listRows(data));
    else body.replaceChildren(...(data.rows.length ? listRows(data) : [message('Bu süzgeçle başlık yok.')]));
    $('haber-arsivi-tablosu').tHead.hidden = !data.rows.length && !more;
    $('haber-arsivi-daha').hidden = !(data.total > page.shown);
    if ($('haber-arsivi-guncelle').dataset.durum !== 'calisiyor') setUpdated();
    drawFilters();
    if (page.panel && !$('haber-arsivi-panel').contains(document.activeElement)) drawPanel();
    drawTop();
  } catch (error) {
    if (mine !== page.request) return;
    page.failed = true;
    setBoxStatus('haber-arsivi-durum', `Haber arşivi okunamadı: ${error.message}`, 'hata');
  }
}

async function refresh() {
  const button = $('haber-arsivi-guncelle');
  button.disabled = true;
  button.dataset.durum = 'calisiyor';
  setBoxStatus('haber-arsivi-durum', '');
  page.failed = false; // sonraki okuma eşitleme cevabını silmesin
  setUpdated('Güncelleniyor…');
  try {
    const result = await refreshNewsArchive();
    if (result.error) setBoxStatus('haber-arsivi-durum', `Eşitlenemedi: ${result.error}`, 'hata');
    else setBoxStatus('haber-arsivi-durum', 'Arşiv güncel.', 'tamam');
    await reload();
  } catch (error) {
    setBoxStatus('haber-arsivi-durum', `Eşitlenemedi: ${error.message}`, 'hata');
  } finally {
    button.disabled = false;
    delete button.dataset.durum;
    setUpdated();
  }
}

// G-1051: eskiyen arşiv sayfa açılınca eşitlenir; yeni dosya geldiyse liste yeniden okunur (süzgeçler ve alta
// eklenen sayfalar kalır).
async function autoRefresh() {
  try {
    if ((await autoRefreshNewsArchive()).updated) await reload({ keep: true });
  } catch { /* kendiliğinden deneme sessizdir; "Arşivi güncelle" hatayı yazar */ }
}

function setupSearch() {
  let timer = null;
  const input = $('haber-arsivi-ara');
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => change({ q: input.value.trim() }), 250); });
  input.addEventListener('keydown', (event) => event.stopPropagation()); // harfler grafik kısayoluna gitmesin
  $('haber-arsivi-temizle').addEventListener('click', () => {
    clearTimeout(timer);
    input.value = '';
    page.panel = '';
    storeWide(false);
    change({ ...EMPTY, wide: false });
  });
}

function setupChart() {
  bindArchiveChart({
    onHover: (first, last) => { page.hover = first === null ? null : [first, last]; drawTypes(); drawTotal(); },
    onPick: (first, last) => {
      const since = page.summary.periods[first];
      const until = periodEnd(page.summary.periods[last]);
      const again = page.filters.since === since && page.filters.until === until; // aynı seçim: süzgeç kalkar
      change(again ? { since: '', until: '' } : { since, until });
    },
  });
  let width = 0;
  new ResizeObserver(([entry]) => {
    if (Math.round(entry.contentRect.width) === width) return;
    width = Math.round(entry.contentRect.width);
    drawChart();
  }).observe($('haber-arsivi-ozet'));
}

export function setupNewsArchivePage() {
  bindPageButton('haber-arsivi', () => { reload(); autoRefresh(); });
  page.filters.wide = storedWide();
  drawFilters();
  setupSearch();
  setupChart();
  for (const button of document.querySelectorAll('[data-ozet-donem]')) button.addEventListener('click', () => setPeriod(button.dataset.ozetDonem));
  for (const button of document.querySelectorAll('[data-onem]')) button.addEventListener('click', () => change({ important: Boolean(button.dataset.onem) }));
  for (const button of document.querySelectorAll('#haber-arsivi [data-panel]')) button.addEventListener('click', () => togglePanel(button.dataset.panel));
  $('haber-arsivi').addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || !page.panel) return;
    event.stopPropagation();
    const opener = document.querySelector(`#haber-arsivi [data-panel="${page.panel}"]`);
    togglePanel(page.panel);
    opener.focus();
  });
  $('haber-arsivi-genis').addEventListener('click', () => { storeWide(!page.filters.wide); change({ wide: !page.filters.wide }); });
  $('haber-arsivi-guncelle').addEventListener('click', refresh);
  $('haber-arsivi-daha').addEventListener('click', () => load({ more: true }));
}
