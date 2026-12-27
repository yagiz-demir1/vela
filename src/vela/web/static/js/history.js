// Sonuç geçmişi sayfası (G-117): her test (tek sembol, toplu, tarama) kendiliğinden kaydedilir.
// Burada listelenir; seçilenler yan yana (deflated Sharpe ile) karşılaştırılır; kayıt silinir; kodu editöre açılır.
// G-1262, G-1820: satıra basınca özeti altında kayarak açılır; "Raporu aç" özeti büyüyen pencereye çevirir (history-detail.js).

import { expandPanel } from './panel-collapse.js';
import { fetchHistory, fetchHistoryItem, fetchHistoryStorage, deleteHistoryItem, compareHistory } from './api.js';
import { beats, percent, decimal, tone, isoDay } from './format.js';
import { $, element, confirmFirst, messageRow, setBoxStatus, tipMark } from './dom.js';
import { bindPageButton, showPage } from './pages.js';
import { assumptionsLabel } from './assumptions.js';
import { withBar } from './bar-line.js';
import { BAR_NAMES } from './research-bars.js';
import { riskLabel } from './risk.js';
import { formatMoment } from './clock.js';
import { WORST_BEST_LABEL, profitFactorText, worstBestText } from './trade-measures.js';
import { KINDS, historySummary, showReport } from './history-detail.js';
import { calm, closeReport, reportIsOpen } from './report-window.js';
import { nextSort, recordKey, sortHistory } from './history-lists.js';
import { activeList, forgetRecord, refreshLists, renderFavoriteBar, setupFavorites, showEverything, starButton } from './history-favorites.js';

/** G-1190: atölye denemesi araştırma tablolarından okunur; karşılaştırmaya ve silmeye girmez. */
const fromWorkshop = (item) => item.kind === 'atolye' || item.kind === 'parametre';
const PERIODS = { gelistirme: 'Geliştirme', final: 'Final' };
const MAX_COMPARE = 20;
const DSR_GOOD = 0.95;
const DATE_TIME = { dateStyle: 'short', timeStyle: 'short' }; // 10.12: Ayarlar → Saat
const DAY = { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' };

const COLUMNS = 11;
const page = { rows: [], selected: new Set(), kinds: new Set(), sort: null, open: null }; // open: { key, row, summary }, özeti açık satır
/** G-1200: zayıf atölye denemesi (umut vermeyen) kutu işaretlenmedikçe listelenmez. */
const hiddenWeak = (item) => fromWorkshop(item) && !item.promising && !$('gecmis-zayiflar').checked;

/** Açık listenin kayıtları, bütün türleriyle. Favori listesinde zayıf denemeler de görünür: kullanıcı kendi ekledi. */
function listedRows() {
  const list = activeList();
  const keys = new Set(list?.items);
  return page.rows.filter((item) => (list ? keys.has(recordKey(item)) : !hiddenWeak(item)));
}

/** Ekrandaki kayıtlar, ekrandaki sırayla: seçili tür yoksa hepsi (G-1850). */
function visibleRows() {
  return sortHistory(listedRows().filter((item) => page.kinds.size === 0 || page.kinds.has(item.kind)), page.sort);
}

function setStatus(text, kind) {
  setBoxStatus('gecmis-durum', text, kind);
}

function paramsText(params) {
  const entries = Object.entries(params ?? {});
  return entries.length ? entries.map(([name, value]) => `${name}=${value}`).join(', ') : '–';
}

function updateCompareButton() {
  const count = page.selected.size;
  const button = $('gecmis-karsilastir');
  button.disabled = count < 2 || count > MAX_COMPARE;
  button.textContent = count >= 2 ? `Karşılaştır (${count})` : 'Karşılaştır';
  $('gecmis-secimi-kaldir').hidden = count === 0;
}

async function openCode({ id }) {
  try {
    const item = await fetchHistoryItem(id);
    if (!item.code) {
      setStatus('Bu kayıtta kod saklanmamış.', 'hata');
      return;
    }
    const editor = $('strateji-kodu');
    editor.value = withBar(item.code, item.assumptions?.timeframe); // G-1774: kaydın mumuyla
    editor.dispatchEvent(new Event('input')); // strateji paneli kodu saklar (G-095)
    expandPanel();
    showPage(null);
  } catch (error) {
    setStatus(error.message, 'hata');
  }
}

const chosen = (item) => page.selected.has(item.id);

function selectBox(row, item) {
  const box = element('input');
  box.type = 'checkbox';
  box.checked = chosen(item);
  box.setAttribute('aria-label', `${item.strategy} kaydını seç`);
  box.addEventListener('change', () => {
    if (box.checked) page.selected.add(item.id);
    else page.selected.delete(item.id);
    row.classList.toggle('secili', box.checked);
    updateCompareButton();
  });
  return box;
}

async function removeRecord(item, button) {
  if (!confirmFirst(button, 'Emin misin?')) return;
  closeReport(true);
  try {
    await deleteHistoryItem(item.id);
    page.selected.delete(item.id);
    await forgetRecord(item);
  } catch (error) {
    setStatus(error.message, 'hata');
  }
  load();
}

function recordRow(item) {
  const row = element('tr', 'tiklanir');
  const key = recordKey(item);
  row.dataset.kayit = key;
  const pick = element('td');
  if (fromWorkshop(item)) row.dataset.aday = String(item.candidate_id);
  else {
    row.dataset.id = String(item.id);
    row.classList.toggle('secili', chosen(item));
    pick.addEventListener('click', (event) => event.stopPropagation()); // kutunun çevresine basmak özeti açmaz
    pick.append(selectBox(row, item));
  }
  row.append(pick, ...valueCells(item));
  row.addEventListener('click', () => toggleSummary(key)); // klavyede addaki düğme
  markOpen(row, page.open?.key === key);
  return row;
}

function markOpen(row, open) {
  row.classList.toggle('acik', open);
  row.querySelector('.satir-adi').setAttribute('aria-expanded', String(open));
}

const rowOf = (key) => $('gecmis-tablosu').querySelector(`tr[data-kayit="${key}"]`);

function renderRows() {
  const body = $('gecmis-tablosu').querySelector('tbody');
  const shown = visibleRows();
  if (page.open && !shown.some((item) => recordKey(item) === page.open.key)) closeSummary(false);
  if (shown.length === 0) {
    let text = 'Listelenecek kayıt yok: bütün denemeler zayıf. Görmek için "Zayıfları göster"i işaretle.';
    if (page.rows.length === 0) text = 'Henüz kayıt yok. Strateji panelinde bir test yapınca burada görünür.';
    else if (listedRows().length) text = 'Seçtiğin türde kayıt yok.';
    else if (activeList()) text = 'Bu liste boş. "Hepsi"ne geçip bir satırın yıldızına basarak kayıt ekle.';
    body.replaceChildren(messageRow(text, COLUMNS));
    return;
  }
  const today = formatMoment(new Date(), DAY);
  let day = '';
  body.replaceChildren(...shown.flatMap((item) => {
    const nodes = [recordRow(item)];
    if (page.open?.key === recordKey(item)) nodes.push(page.open.row);
    const own = formatMoment(new Date(item.created_at), DAY);
    if (!page.sort && own !== day) nodes.unshift(dayRow(own, own === today)); // sıralanmış listede günler karışıktır
    day = own;
    return nodes;
  }));
}

function dayRow(day, today) {
  const row = element('tr', 'gun-satiri');
  const cell = element('td', '', today ? 'Bugün' : day);
  cell.colSpan = COLUMNS;
  cell.translate = today; // tarih zaten seçili dilde
  row.append(cell);
  return row;
}

/** Tür düğmeleri: noktanın adı ve açık listedeki kayıt sayısı; birden çoğu birlikte seçilebilir (G-1850). */
function renderKinds() {
  const counts = new Map();
  for (const { kind } of listedRows()) counts.set(kind, (counts.get(kind) ?? 0) + 1);
  const present = new Set(page.rows.map((item) => item.kind));
  $('gecmis-zayif-sayisi').textContent = String(page.rows.filter((item) => fromWorkshop(item) && !item.promising).length);
  $('gecmis-turleri').replaceChildren(...Object.keys(KINDS).filter((kind) => present.has(kind)).map((kind) => {
    const button = element('button', 'secenek');
    button.type = 'button';
    button.dataset.tur = kind;
    button.setAttribute('aria-pressed', String(page.kinds.has(kind)));
    button.append(element('i', 'tur-noktasi'), element('span', '', KINDS[kind].replace(' (en iyi)', '')), element('span', 'sayi', String(counts.get(kind) ?? 0)));
    button.addEventListener('click', () => {
      if (!page.kinds.delete(kind)) page.kinds.add(kind);
      refresh();
      $('gecmis-turleri').querySelector(`[data-tur="${kind}"]`)?.focus(); // düğmeler yeniden çizildi
    });
    return button;
  }));
}

// --- Satırın özeti (G-1820) ---------------------------------------------------------

/** Özet kutusunun kayması: yüksekliği 0'dan kendi boyuna (`closing`: tersi). */
function slide(box, closing) {
  const height = `${box.offsetHeight}px`;
  const { paddingTop, paddingBottom } = getComputedStyle(box);
  box.style.overflow = 'hidden';
  return box.animate([{ height: 0, paddingTop: 0, paddingBottom: 0 }, { height, paddingTop, paddingBottom }],
    { duration: closing ? 260 : 340, easing: 'cubic-bezier(.22,.8,.2,1)', direction: closing ? 'reverse' : 'normal' })
    .finished.catch(() => {}).then(() => { box.style.overflow = ''; });
}

function closeSummary(sliding = true) {
  const old = page.open;
  if (!old) return;
  page.open = null;
  const row = rowOf(old.key);
  if (row) markOpen(row, false);
  const drop = () => { old.row.remove(); old.summary.chart()?.remove(); };
  if (!sliding || calm() || !old.row.isConnected) { drop(); return; }
  old.row.inert = true;
  old.row.classList.add('kapaniyor');
  slide(old.summary.node, true).then(drop);
}

function toggleSummary(key) {
  const same = page.open?.key === key;
  closeSummary();
  if (!same) openSummary(key);
}

function openSummary(key, sliding = true) {
  const item = page.rows.find((row) => recordKey(row) === key);
  const row = rowOf(key);
  if (!item || !row) return;
  const cell = element('td', 'ozet-hucresi');
  cell.colSpan = COLUMNS;
  const holder = element('tr', 'ozet-satiri');
  holder.append(cell);
  row.after(holder);
  const summary = historySummary(item, tools);
  cell.append(summary.node);
  page.open = { key, row: holder, summary };
  markOpen(row, true);
  if (sliding && !calm()) slide(summary.node, false);
  row.scrollIntoView({ block: 'nearest' });
}

/** Özetin ve raporun sayfadan istedikleri. `source`: büyümenin başladığı satır ve açıksa altındaki özeti. */
const tools = {
  rows: async () => page.rows,
  open: openLinked,
  openCode,
  remove: removeRecord,
  fail: (error) => setStatus(error.message, 'hata'),
  source: (item) => {
    const row = rowOf(recordKey(item));
    if (!row) return null;
    return page.open?.key === recordKey(item) ? [row, page.open.summary.node] : [row];
  },
};

/** Bağlı kayda geçiş: açık favori listesinde ya da zayıf olduğu için gizliyse önce görünür yapılır. */
function openLinked(key) {
  const item = page.rows.find((row) => recordKey(row) === key);
  if (!item) return;
  if (!visibleRows().includes(item)) {
    showEverything();
    page.kinds.clear();
    if (hiddenWeak(item)) $('gecmis-zayiflar').checked = true;
  }
  closeSummary(false);
  refresh();
  openSummary(key, false);
  if (reportIsOpen()) showReport(item, tools).catch(tools.fail);
}

/** Adın önünde türün noktası; başka sonuçtan gönderilen testte "↳" (G-1264). Arkasında küçük yazıyla günlük olmayan mum
 * (G-1712), aramadaki ayar sayısı ve atölye denemesinin umut verip vermediği. */
function strategyCell(item) {
  const cell = element('td', 'sol');
  const box = element('div', 'strateji-adi');
  const dot = element('i', 'tur-noktasi');
  dot.dataset.tur = item.kind;
  dot.title = KINDS[item.kind] ?? item.kind;
  dot.role = 'img';
  dot.ariaLabel = dot.title;
  box.append(dot);
  if (item.origin) {
    const mark = element('span', 'soluk-not', '↳');
    mark.title = 'Bu listedeki başka bir sonuçtan gönderildi';
    box.append(mark);
  }
  const name = element('button', 'satir-adi', item.strategy);
  name.type = 'button';
  name.dataset.uc = 'ad';
  name.title = 'Özeti aç ya da kapat';
  box.append(name);
  const bar = item.assumptions?.timeframe;
  if (bar && bar !== '1d') box.append(element('small', '', BAR_NAMES[bar]));
  if (item.count > 1) box.append(element('small', '', `${item.count} ayar`));
  if (fromWorkshop(item)) box.append(item.promising ? element('small', 'yukari', 'umut veren') : element('small', '', 'zayıf'));
  cell.append(box);
  return cell;
}

function targetCell(item) {
  const cell = element('td', 'sol hedef', item.target);
  cell.title = item.target;
  if (item.period === 'final') cell.prepend(element('small', 'uyari', 'final'), ' ');
  return cell;
}

function valueCells(item) {
  const star = element('td', 'yildiz-hucresi');
  star.append(starButton(item));
  return [
    star,
    element('td', 'tarih', formatMoment(new Date(item.created_at), page.sort ? DATE_TIME : { timeStyle: 'short' })),
    strategyCell(item),
    targetCell(item),
    element('td', tone(item.metrics.total_return), percent(item.metrics.total_return, true)),
    element('td', 'soluk', percent(item.metrics.real_total_return, true)), // eski kayıtta yok: "–"
    element('td', 'soluk', percent(item.benchmark.total_return, true)),
    element('td', beats(item.metrics.sharpe, item.benchmark.sharpe) ? 'iyi' : 'parlak', decimal(item.metrics.sharpe)),
    element('td', 'soluk', decimal(item.benchmark.sharpe)),
    element('td', '', String(item.metrics.trades ?? '–')),
  ];
}

async function load() {
  try {
    [page.rows] = await Promise.all([fetchHistory(), refreshLists()]);
  } catch (error) {
    setStatus(`Geçmiş okunamadı: ${error.message}`, 'hata');
    return;
  }
  const key = page.open?.key;
  closeSummary(false);
  refresh();
  if (visibleRows().some((item) => recordKey(item) === key)) openSummary(key, false); // bu arada yapılan testler de görünsün
}

/** Liste, sıralama ya da kayıtlar değişince: görünmeyen satırın seçimi kalkar (gizli kayıt karşılaştırmaya girmesin). */
function refresh() {
  const ids = new Set(visibleRows().map((item) => item.id));
  for (const id of [...page.selected]) if (!ids.has(id)) page.selected.delete(id);
  renderFavoriteBar(page.rows, page.rows.filter((item) => !hiddenWeak(item)).length);
  $('gecmis-zayiflar').disabled = Boolean(activeList()); // listede zayıflar zaten görünür
  setStatus('');
  renderKinds();
  renderRows();
  updateCompareButton();
}

function setupSorting() {
  const heads = [...$('gecmis-tablosu').querySelectorAll('th[data-sirala]')];
  const sortBy = (key) => {
    page.sort = nextSort(page.sort, key);
    for (const head of heads) {
      if (head.dataset.sirala === page.sort?.key) head.setAttribute('aria-sort', page.sort.descending ? 'descending' : 'ascending');
      else head.removeAttribute('aria-sort');
    }
    renderRows();
  };
  for (const head of heads) {
    head.classList.add('siralanir');
    head.tabIndex = 0;
    head.addEventListener('click', () => sortBy(head.dataset.sirala));
    head.addEventListener('keydown', (event) => { if (event.key === 'Enter') sortBy(head.dataset.sirala); });
  }
}

async function showStorage() {
  const box = $('gecmis-yer');
  try {
    const info = await fetchHistoryStorage();
    box.hidden = !info.warn;
    if (info.warn) box.textContent = `Deneme kayıtları ${Math.round(info.bytes / 1048576)} MB yer tutuyor (sıkıştırma öncesi yedek: ${Math.round(info.backup_bytes / 1048576)} MB). Hiçbir şey kendiliğinden silinmez.`;
  } catch {
    box.hidden = true;
  }
}

/** Karşılaştırmanın satırları: [ölçü, hücre(kayıt)]. Kayıtlar yan yanadır (G-1850). */
const COMPARED = [
  ['Hedef', (row) => element('td', '', row.target)],
  ['Parametreler', (row) => element('td', '', paramsText(row.params))],
  ['Varsayımlar', (row) => element('td', '', `${assumptionsLabel(row.assumptions)} · ${row.cost_bps} bps`
    + (row.assumptions?.risk ? ` · ${riskLabel(row.assumptions.risk)}` : ''))],
  ['Dönem', (row) => element('td', '', `${PERIODS[row.period] ?? row.period} ${isoDay(row.start)} – ${isoDay(row.end)}`)],
  ['Getiri', (row) => element('td', tone(row.total_return), percent(row.total_return, true))],
  ['Al-tut', (row) => element('td', tone(row.bench_total_return), percent(row.bench_total_return, true))],
  ['Fark', (row) => element('td', tone(row.excess_return), percent(row.excess_return, true))],
  ['Reel', (row) => element('td', tone(row.real_total_return), percent(row.real_total_return, true))], // eski kayıtta yok: "–"
  ['Al-tut reel', (row) => element('td', tone(row.bench_real_total_return), percent(row.bench_real_total_return, true))],
  ['Sharpe', (row) => element('td', row.beat ? 'iyi' : '', decimal(row.sharpe))],
  ['Al-tut Sharpe', (row) => element('td', '', decimal(row.bench_sharpe))],
  ['Deflated Sharpe', (row) => element('td', row.deflated_sharpe !== null && row.deflated_sharpe >= DSR_GOOD ? 'iyi' : '', decimal(row.deflated_sharpe))],
  ['Sortino', (row) => element('td', '', decimal(row.sortino))], // G-1460; eski kayıtta "–"
  ['Al-tut Sortino', (row) => element('td', '', decimal(row.bench_sortino))],
  ['Kâr faktörü', (row) => element('td', '', profitFactorText(row.profit_factor, row.hit_rate))],
  ['Düşüş', (row) => element('td', row.max_drawdown < 0 ? 'asagi' : '', percent(row.max_drawdown))],
  [WORST_BEST_LABEL, (row) => element('td', '', worstBestText(row))],
  ['İşlem', (row) => element('td', '', String(row.trades ?? '–'))],
];

function dsrNote(rows) {
  const trials = Math.max(...rows.map((row) => row.n_trials));
  return `Deflated Sharpe: yapılan deneme sayısı (${trials}) hesaba katılınca sonucun gerçek olma olasılığı; `
    + `${decimal(DSR_GOOD)} ve üstü güçlü. "–": kayıtta günlük istatistik yok (toplu test ve tarama) ya da karşılaştıracak ikinci kayıt yok.`;
}

function renderComparison(rows) {
  const box = $('gecmis-karsilastirma');
  const table = element('table', 'veri-tablosu');
  table.id = 'karsilastirma-tablosu';
  const head = element('tr');
  head.append(element('th'), ...rows.map((row) => {
    const name = element('th', '', `${row.strategy} (${KINDS[row.kind] ?? row.kind})`);
    name.dataset.id = String(row.id);
    name.title = name.textContent; // uzun ad kısalır
    return name;
  }));
  const thead = element('thead');
  thead.append(head);
  const tbody = element('tbody');
  for (const [title, cell] of COMPARED) {
    const line = element('tr');
    const name = element('th', '', title);
    if (title === 'Deflated Sharpe') name.append(' ', tipMark(dsrNote(rows)));
    line.append(name, ...rows.map(cell));
    tbody.append(line);
  }
  table.append(thead, tbody);
  const sameTarget = new Set(rows.map((row) => `${row.target}|${row.period}|${row.start}|${row.end}`)).size === 1;
  const notes = [];
  if (!sameTarget) {
    notes.push(element('p', 'uyari-kutusu', 'Bu kayıtların hedefi ya da dönemi farklı: getiriler doğrudan karşılaştırılamaz. '
      + 'Her kaydı kendi al-tut sonucuyla ("Fark") değerlendir.'));
  }
  const close = element('button', 'dugme', 'Karşılaştırmayı kapat');
  close.type = 'button';
  close.id = 'karsilastirma-kapat';
  close.addEventListener('click', () => { box.hidden = true; });
  const wrap = element('div', 'tablo-cercevesi');
  wrap.append(table);
  box.replaceChildren(wrap, ...notes, close);
  box.hidden = false;
}

async function compare() {
  const ids = visibleRows().filter((item) => page.selected.has(item.id)).map((item) => item.id); // ekrandaki sırayla
  try {
    renderComparison(await compareHistory(ids));
    setStatus('');
  } catch (error) {
    setStatus(error.message, 'hata');
    load();
  }
}

export function setupHistoryPage() {
  setupFavorites(refresh);
  setupSorting();
  bindPageButton('gecmis', () => { showStorage(); return load(); });
  $('gecmis-zayiflar').addEventListener('change', refresh); // sayfa her açıldığında liste yenilenir (geri/ileri tuşuyla da)
  $('gecmis-karsilastir').addEventListener('click', compare);
  $('gecmis-secimi-kaldir').addEventListener('click', () => {
    page.selected.clear();
    refresh();
  });
}
