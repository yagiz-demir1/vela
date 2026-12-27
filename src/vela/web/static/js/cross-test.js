// Çapraz test sayfası (G-540, 12.12; eski "İleri test" sekmesinin yerinde, Strateji fikirleri'nin sağında):
// seçilen strateji birkaç listenin her sembolünde ayrı test edilir; al-tut'u kaç sembolde yendiği, ortanca fark ve
// sembollerin benzerliğiyle düzeltilmiş şans olasılığı. Hesap sunucuda (`/api/strategy/batch`, `cross: true`).
// G-1853: liste başına büyük rakam (basınca o listenin sembolleri), nokta şeridi ve sembol tablosu.

import {
  fetchSavedStrategies, fetchSavedStrategy, fetchResearchSessions, fetchResearch, fetchUniverses, fetchRefusal, postCrossBatch,
} from './api.js';
import { isMissing, percent, decimal, tone } from './format.js';
import { $, bigFigure, element, setBoxStatus, messageRow, isDataWarning, isDefaultStart, svgNode, tipMark } from './dom.js';
import { bindPageButton, showPage } from './pages.js';
import { getAssumptions } from './assumptions.js';
import { getRisk } from './risk.js';
import { VERDICTS } from './cross-verdicts.js';
import { withBar } from './bar-line.js';
import { locale } from './i18n.js';
import { originOf } from './history-lists.js';
import { profitFactorText, worstBestText } from './trade-measures.js';
import { sentFields, showSent } from './sent-test.js';

const LISTS_KEY = 'vela.capraz.listeler'; // seçili listeler (JSON dizi metni; kalici.js dosyaya da yazar)
const DEFAULT_LISTS = ['BIST100', 'SP100', 'Emtia'];
const FIRST_ROWS = 25; // önce farkı en büyük bu kadar sembol; gerisi düğmeyle
const ALL = ''; // sekme: bütün listeler
const NOTES = '__notlar__';

const page = {
  sources: new Map(), // seçenek değeri → { label, code?, file?, discovery }
  pending: null, // Strateji fikirleri'nden gelen aday (sayfa açılınca seçilir)
  sent: null, // G-1263: Sonuç geçmişinden gönderilen; "Vazgeç"e kadar seçeneklerde kalır
  preselect: null, // G-771: Strateji fikirlerindeki kayıtlı stratejiden gelen seçenek değeri ("kayit:<dosya>")
  running: false,
  refused: null, // G-1700: seçili strateji burada ölçülemiyorsa nedeni; düğme o zaman pasiftir
  results: [], // { list, data?, error? }
  tab: ALL, // gösterilen liste ya da NOTES
  allRows: false,
  getEditorCode: () => '',
  onOpenSymbol: () => {},
};

/** Olasılık metni: çok küçükse "<%0,1". */
export function chanceText(value) {
  if (value === null || value === undefined) return '–';
  return value < 0.001 ? '<%0,1' : percent(value);
}

function storedLists() {
  try {
    const value = JSON.parse(localStorage.getItem(LISTS_KEY) ?? 'null');
    if (Array.isArray(value)) return value;
  } catch { /* bozuk ya da saklama kapalı: varsayılan */ }
  return DEFAULT_LISTS;
}

function storeLists() {
  const chosen = chosenLists();
  try { localStorage.setItem(LISTS_KEY, JSON.stringify(chosen)); } catch { /* seçim bu oturumda geçerli */ }
}

function chosenLists() {
  return [...$('capraz-listeler').querySelectorAll('input:checked')].map((box) => box.value);
}

/** Düğmede kaç sembolün deneneceği yazar. */
function labelButton() {
  const total = [...$('capraz-listeler').querySelectorAll('input:checked')].reduce((sum, box) => sum + Number(box.dataset.sayi), 0);
  $('capraz-baslat').textContent = total ? `${total.toLocaleString(locale())} sembolde test et` : 'Çapraz test et';
}

// --- Seçenekler -------------------------------------------------------------------

async function loadLists() {
  const box = $('capraz-listeler');
  const universes = await fetchUniverses().catch(() => []);
  const chosen = new Set(box.childElementCount ? chosenLists() : storedLists());
  box.replaceChildren(...universes.map(({ name, count }) => {
    const label = element('label', 'secenek');
    const input = element('input');
    input.type = 'checkbox';
    input.value = name;
    input.checked = chosen.has(name);
    input.dataset.sayi = String(count);
    input.addEventListener('change', () => { storeLists(); labelButton(); });
    const text = element('span', '', name);
    text.translate = false;
    label.append(input, text, element('span', 'sayi', String(count)));
    return label;
  }));
  labelButton();
}

/** Adayın listedeki adı: parametre aramasının 20 adayı aynı adı taşır, ayarı yanında görünür (G-1171). */
export function candidateLabel(candidate) {
  const name = candidate.name ?? `Aday ${candidate.id}`;
  const params = Object.entries(candidate.result?.params ?? {});
  return params.length ? `${name} (${params.map(([key, value]) => `${key} = ${value}`).join(', ')})` : name;
}

function option(value, label) {
  const node = element('option', '', label);
  node.value = value;
  node.translate = false;
  return node;
}

async function loadStrategies() {
  const select = $('capraz-strateji');
  const previous = select.value;
  page.sources.clear();
  const editor = element('optgroup');
  editor.label = 'Editör';
  page.sources.set('editor', { label: 'Editördeki strateji', discovery: [] });
  const editorOption = option('editor', 'Editördeki strateji');
  editorOption.translate = true;
  editor.append(editorOption);
  const groups = [editor];

  const held = page.pending ?? page.sent;
  if (held) {
    const pending = element('optgroup');
    pending.label = held === page.sent ? 'Sonuç geçmişinden' : 'Geriye dönük testten';
    page.sources.set('secilen', held);
    pending.append(option('secilen', held.label));
    groups.push(pending);
  }

  const saved = await fetchSavedStrategies().catch(() => []);
  if (saved.length) {
    const group = element('optgroup');
    group.label = 'Kayıtlı stratejiler';
    for (const item of saved) {
      const value = `kayit:${item.file}`;
      // G-771: Strateji fikirlerinden kaydedilenin keşif listesi kodun başındaki satırdan (sunucu okur).
      page.sources.set(value, { label: item.name ?? item.file, file: item.file, discoveryName: item.discovery_name,
        discovery: [...(item.discovery ?? []), ...(item.discovery_former ?? [])] });
      group.append(option(value, item.name ?? item.file));
    }
    groups.push(group);
  }

  // Son Strateji fikirleri oturumunun değerlendirilmiş adayları; keşif evreni o oturumun sembolleri.
  const sessions = await fetchResearchSessions().catch(() => []);
  if (sessions.length) {
    const data = await fetchResearch(sessions[0].id).catch(() => null);
    const candidates = (data?.candidates ?? []).filter((candidate) => candidate.result && candidate.code);
    if (candidates.length) {
      const group = element('optgroup');
      group.label = `Geriye dönük test (son oturum: ${data.session.universe_name})`;
      for (const candidate of candidates) {
        const value = `aday:${candidate.id}`;
        page.sources.set(value, candidateSource(candidate, data.session));
        group.append(option(value, candidateLabel(candidate)));
      }
      groups.push(group);
    }
  }
  select.replaceChildren(...groups);
  if (page.pending) select.value = 'secilen';
  else if (page.preselect && page.sources.has(page.preselect)) select.value = page.preselect;
  else if (page.sources.has(previous)) select.value = previous;
  await showSelected();
}

function candidateSource(candidate, session) {
  return {
    label: candidateLabel(candidate),
    origin: originOf({ kind: session.source === 'parametre' ? 'parametre' : 'atolye', id: `atolye-${candidate.id}`,
      session_id: session.id, candidate_id: candidate.id }), // G-1264: çapraz test hangi sonuçtan yapıldı
    code: withBar(candidate.code, session.timeframe),
    discovery: [...(session.universe ?? []), ...(session.former ?? [])], // G-1032: eski üyeler de görüldü
    discoveryName: session.universe_name,
  };
}

/** Seçili stratejiye bağlı satırlar: gönderilen sonuç (G-1263) ve keşif listesi. */
function showDiscovery() {
  const source = page.sources.get($('capraz-strateji').value);
  showSent('capraz', source && source === page.sent ? source : null, { onCancel: dropSent, riskSupported: true });
  const note = $('capraz-kesif');
  note.hidden = !source?.discovery?.length;
  if (!note.hidden) {
    note.replaceChildren(tipMark(`Bu fikir ${source.discoveryName ?? '–'} listesinde bulundu (${source.discovery.length} sembol). `
      + 'O semboller sayıma girmez: strateji zaten onlara uydu; sonuçları ayrıca gösterilir.'));
  }
}

function showSelected() {
  showDiscovery();
  return checkSelected();
}

const riskOf = (source) => (source && source === page.sent ? source.risk ?? {} : getRisk());

/** G-1700: seçili strateji çapraz testte ölçülemiyorsa bunu test başlamadan söyler: tek mesaj, pasif düğme, gizli tablolar. */
async function checkSelected() {
  const source = page.sources.get($('capraz-strateji').value);
  let refused = null;
  try {
    const code = source && (await codeOf(source))?.trim();
    if (code) refused = await fetchRefusal(code, 'capraz', riskOf(source));
  } catch { /* kayıt ya da sunucu okunamadı: nedenini "Çapraz test et" yazar */ }
  if (source !== page.sources.get($('capraz-strateji').value)) return; // bu arada başka strateji seçildi
  showRefusal(refused);
}

function showRefusal(refused, keepStatus = false) {
  const before = page.refused;
  page.refused = refused;
  if (page.running) return; // test bitince yeniden bakılır
  $('capraz-baslat').disabled = refused !== null;
  $('capraz-sonuclar').hidden = refused !== null;
  if (refused !== null) setBoxStatus('capraz-durum', refused, 'uyari');
  else if (before !== null && !keepStatus) setBoxStatus('capraz-durum', '', 'bos');
}

function dropSent() {
  if (page.running) return;
  page.sent = null;
  showSent('capraz', null);
  loadStrategies();
}

async function codeOf(source) {
  if (source.code) return source.code;
  if (source.file) return (await fetchSavedStrategy(source.file)).code;
  return page.getEditorCode();
}

// --- Çalıştırma ve gösterim -------------------------------------------------------

async function run() {
  if (page.running) return;
  const source = page.sources.get($('capraz-strateji').value);
  const lists = chosenLists();
  const sent = source === page.sent ? source : null; // test sürerken değişmesin
  if (!source) return setBoxStatus('capraz-durum', 'Önce bir strateji seç.', 'uyari');
  if (!lists.length) return setBoxStatus('capraz-durum', 'En az bir liste seç.', 'uyari');
  let code;
  try {
    code = (await codeOf(source))?.trim();
  } catch (error) {
    return setBoxStatus('capraz-durum', error.message, 'hata');
  }
  if (!code) return setBoxStatus('capraz-durum', 'Editörde strateji kodu yok.', 'uyari');
  const risk = riskOf(source);
  try { // seçimden sonra Risk penceresi değişmiş olabilir
    const refused = await fetchRefusal(code, 'capraz', risk);
    if (refused !== null) return showRefusal(refused);
  } catch (error) {
    return setBoxStatus('capraz-durum', error.message, 'hata');
  }
  if (page.running) return;
  const cost = Number.parseFloat($('capraz-maliyet').value);
  page.running = true;
  page.results = [];
  page.tab = ALL;
  page.allRows = false;
  $('capraz-baslat').disabled = true;
  render();
  try {
    for (const [index, list] of lists.entries()) {
      setBoxStatus('capraz-durum', `${list} test ediliyor (${index + 1}/${lists.length})…`, 'calisiyor');
      try {
        const data = await postCrossBatch({
          code, universe: list, cost_bps: Number.isFinite(cost) && cost >= 0 ? cost : 10,
          assumptions: getAssumptions(), risk, cross: true,
          discovery: source.discovery ?? [], ...(source.origin && { origin: source.origin }),
          ...sentFields(sent),
        });
        page.results.push({ list, data, discovery: new Set(data.discovery) });
      } catch (error) {
        page.results.push({ list, error: error.message });
      }
      render();
    }
    const done = page.results.filter((result) => result.data).length;
    setBoxStatus('capraz-durum', `${done}/${lists.length} liste test edildi. Her sembol bir deneme olarak kaydedildi.`,
      done ? 'tamam' : 'hata');
  } finally {
    page.running = false;
    // Test sürerken ölçülemeyen bir strateji seçildiyse biten sonuç gizlenmez; nedeni düğmeye basınca söylenir.
    showRefusal(null, true);
  }
}

function cell(text, className = '') {
  return element('td', className, text);
}

const DOTS = { hazir: 'var(--yukari)', ciddi: 'var(--asagi)' };
const verdictOf = (cross) => VERDICTS[cross.verdict] ?? VERDICTS.karisik;

/** Listenin rakamı: kaç sembolde al-tut'u yendi ve hükmü. Basınca yalnız o listenin sembolleri görünür. */
/** Listenin sonucunu şişiren ya da eksik bırakan şeyler; rakamın yanında ⚠ olur, "Notlar"da da yazar. */
function listWarnings(data) {
  const failed = Object.entries(data.errors ?? {});
  return [...(data.notes ?? []).filter(isDataWarning),
    ...(failed.length ? [`${failed.length} sembol ölçülemedi (ör. ${failed[0][0]}: ${failed[0][1]})`] : []),
    ...(data.survivorship ? [data.survivorship] : [])];
}

function listFigure({ list, data, error }) {
  const cross = data?.cross;
  const [verdict, kind] = cross ? verdictOf(cross) : [error, 'ciddi'];
  const box = bigFigure('', cross ? `${cross.beat} / ${cross.tested}` : '–',
    [cross?.tested ? `sembolde al-tut'u yendi (${percent(cross.share)})` : 'sayılan sembol yok', element('small', 'karar', verdict)], [], 'button', data ? listWarnings(data) : []);
  const dot = element('span', 'tur-noktasi');
  dot.style.setProperty('--renk', DOTS[kind] ?? 'var(--uyari-yazi)');
  const name = element('span', '', list);
  name.translate = false;
  box.querySelector('.rakam-adi').prepend(dot, name);
  box.dataset.liste = list;
  box.setAttribute('aria-pressed', String(page.tab === list));
  box.addEventListener('click', () => showTab(page.tab === list ? ALL : list));
  return box;
}

const STRIP = { width: 400, height: 44, reach: 190 }; // reach: 1 Sharpe farkın ortadan uzaklığı; ötesi kenarda durur
const lead = (item) => (isMissing(item.sharpe) || isMissing(item.bench_sharpe) ? null : item.sharpe - item.bench_sharpe);

/** Her sembol bir nokta: ortadaki çizginin sağında strateji, solunda al-tut daha iyi (Sharpe farkı). */
function dotStrip({ list, data, discovery }) {
  const { width, height, reach } = STRIP;
  const strip = svgNode('svg', { viewBox: `0 0 ${width} ${height}`, preserveAspectRatio: 'none', class: 'nokta-seridi', role: 'img' });
  strip.setAttribute('aria-label', `${list}: ${data.cross.beat} / ${data.cross.tested}`);
  strip.append(svgNode('path', { d: `M${width / 2} 0V${height}`, class: 'orta' }));
  data.rows.forEach((item, i) => {
    const difference = lead(item);
    if (difference === null) return;
    const x = width / 2 + Math.max(-1, Math.min(1, difference)) * reach;
    const dot = svgNode('path', { d: `M${x.toFixed(1)} ${8 + ((i * 7) % 29)}h.01`,
      class: discovery.has(item.symbol) ? 'kesif' : item.beat ? 'yendi' : '' });
    const title = svgNode('title');
    title.textContent = `${item.symbol}: Sharpe ${decimal(item.sharpe)}, al-tut ${decimal(item.bench_sharpe)}`;
    dot.append(title);
    strip.append(dot);
  });
  return strip;
}

function summaryRow(result) {
  const { list, data, error } = result;
  const row = element('tr');
  const name = cell(list, 'parlak');
  name.translate = false;
  if (error) {
    row.append(name, cell(error, 'soluk-not'));
    row.lastChild.colSpan = 5;
    return row;
  }
  const { cross } = data;
  const strip = cell('', 'serit');
  strip.append(dotStrip(result));
  row.append(name, strip,
    cell(`${cross.beat_return} / ${cross.tested_return}`),
    cell(percent(cross.median_excess_return, true), tone(cross.median_excess_return)),
    cell(cross.effective_n === null ? '–' : decimal(cross.effective_n)),
    cell(chanceText(cross.chance), 'soluk'));
  return row;
}

function notes() {
  const items = [];
  for (const { list, data } of page.results) {
    if (!data) continue;
    const { cross } = data;
    if (cross.discovery.tested) {
      items.push(`${list}: fikrin bulunduğu ${cross.discovery.tested} sembol sayılmadı (${cross.discovery.beat} tanesinde al-tut'u yendi).`);
    }
    if (cross.tied) {
      items.push(`${list}: ${cross.tied} sembolde strateji al-tut'la aynı sonucu verdi; şans hesabında yarım sayıldı.`);
    }
    if (cross.correlation !== null && cross.tested >= 2) {
      items.push(`${list}: sembollerin günlük farkları ortalama ${decimal(cross.correlation)} korelasyonlu; `
        + `${cross.tested} sembol yaklaşık ${decimal(cross.effective_n)} bağımsız deneme gibi sayıldı.`);
    }
    for (const text of (data.notes ?? []).filter(isDefaultStart)) items.push(`${list}: ${text}`);
    for (const text of listWarnings(data)) items.push(`${list}: ${text}`);
  }
  if (page.results.some((result) => result.data?.timeframe === '1w')) {
    items.push('Haftalık mum: karar haftanın son işlem gününün kapanışında verilir; ölçüler günlük sermayeden.');
  }
  if (page.results.some((result) => result.data?.layers?.rows.some((row) => row.kind === 'opsiyon'))) {
    items.push('Opsiyon primleri tahmindir: ücretsiz geçmiş opsiyon fiyatı yok.');
  }
  if (page.results.some((result) => result.data)) {
    items.push('Yenme ölçüsü Sharpe (risk başına getiri): al-sat stratejileri çoğu zaman nakitte beklediği için '
      + 'yükselen piyasada toplam getiride al-tut\'un gerisinde kalabilir.');
  }
  return items;
}

/** Sonuç satırın başındaki noktada: yeşil yendi, gri yenemedi, içi boş keşif sembolü (sayılmaz). */
function outcomeDot(item, discovery) {
  const found = discovery.has(item.symbol);
  const dot = element('span', `tur-noktasi${found ? ' bos' : ''}`);
  const text = found ? 'Keşif sembolü' : item.beat ? 'Yendi' : 'Yenemedi';
  if (item.beat && !found) dot.style.setProperty('--renk', 'var(--yukari)');
  dot.title = text;
  dot.setAttribute('role', 'img');
  dot.setAttribute('aria-label', text);
  return dot;
}

function symbolRow(item, discovery) {
  const row = element('tr', 'tiklanir');
  const mark = cell('');
  mark.append(outcomeDot(item, discovery));
  const symbol = cell(item.symbol, 'parlak');
  const name = cell(item.name ?? '', 'soluk');
  for (const node of [symbol, name]) node.translate = false;
  row.append(mark, symbol, name, cell(percent(item.total_return, true), tone(item.total_return)),
    cell(percent(item.bench_total_return, true), 'soluk'), cell(decimal(item.sharpe), 'parlak'),
    cell(decimal(item.bench_sharpe), 'soluk'), cell(decimal(item.sortino)),
    cell(profitFactorText(item.profit_factor, item.hit_rate)), cell(worstBestText(item), 'soluk'), cell(String(item.trades)));
  row.title = 'Grafikte aç';
  row.addEventListener('click', () => page.onOpenSymbol(item.symbol));
  return row;
}

/** Seçili listelerin sembolleri; stratejinin al-tut'u en çok geçtiği üstte, ölçülemeyen en altta. */
function chosenSymbols() {
  return page.results.filter(({ list, data }) => data && (page.tab === ALL || page.tab === list))
    .flatMap(({ data, discovery }) => data.rows.map((item) => ({ item, discovery })))
    .sort((a, b) => (lead(b.item) ?? -Infinity) - (lead(a.item) ?? -Infinity) || 0);
}

function showTab(name) {
  page.tab = name;
  page.allRows = false;
  render();
}

function tabButton(name, label, count) {
  const button = element('button', 'secenek');
  button.type = 'button';
  const text = element('span', '', label);
  text.translate = name === ALL;
  button.append(text, element('span', 'sayi', String(count)));
  button.dataset.liste = name;
  button.setAttribute('aria-pressed', String(page.tab === name));
  button.addEventListener('click', () => showTab(name));
  return button;
}

function render() {
  const { results } = page;
  const measured = results.filter((result) => result.data);
  $('capraz-sonuclar').classList.toggle('sonuc-yok', !results.length);
  $('capraz-rakamlar').hidden = !results.length;
  $('capraz-rakamlar').replaceChildren(...results.map(listFigure));
  $('capraz-ozet').tBodies[0].replaceChildren(...(results.length ? results.map(summaryRow)
    : [messageRow(page.running ? 'Test ediliyor…' : 'Strateji ve en az bir liste seçip "Çapraz test et"e bas.', 6)]));
  const total = measured.reduce((sum, { data }) => sum + data.rows.length, 0);
  $('capraz-sekmeleri').replaceChildren(tabButton(ALL, 'Hepsi', total), ...measured.map(({ list, data }) => tabButton(list, list, data.rows.length)));
  const lines = notes();
  const onNotes = page.tab === NOTES;
  $('capraz-not-sekmesi').querySelector('.sayi').textContent = String(lines.length);
  $('capraz-not-sekmesi').setAttribute('aria-pressed', String(onNotes));
  $('capraz-notlar').hidden = !onNotes;
  $('capraz-notlar').replaceChildren(...lines.map((text) => element('li', '', text)));
  $('capraz-semboller').hidden = onNotes;
  const symbols = onNotes ? [] : chosenSymbols();
  const shown = page.allRows ? symbols : symbols.slice(0, FIRST_ROWS);
  $('capraz-semboller').tBodies[0].replaceChildren(...(shown.length
    ? shown.map(({ item, discovery }) => symbolRow(item, discovery)) : [messageRow('Sonuç yok.', 11)]));
  const more = $('capraz-hepsi');
  more.hidden = shown.length === symbols.length;
  more.textContent = `${symbols.length - shown.length} sembol daha`;
}

/** Strateji fikirleri'ndeki "Başka sembollerde test et": adayı seçili getirip bu sayfayı açar. */
export function openCrossTest(candidate, session) {
  page.sent = null; // bu sayfaya artık atölyenin adayı seçili gelir
  page.pending = candidateSource(candidate, session);
  showPage('capraz');
}

/** G-1263: Sonuç geçmişinden gönderilen stratejiyi seçili getirir. Test sürüyorsa `false` (seçim araya girmez). */
export function sendToCrossTest(sent) {
  if (page.running) return false;
  page.sent = page.pending = sent;
  showPage('capraz');
  return true;
}

/** G-771: kayıtlı stratejiyi Çapraz test sayfasında seçili açar. */
export function openSavedInCrossTest(file) {
  page.preselect = `kayit:${file}`;
  showPage('capraz');
}

async function openPage() {
  if (page.running) { // test sürüyor: durum satırı ve seçim yerinde kalır; bekleyen seçim sonra araya girmesin
    page.preselect = null;
    return;
  }
  setBoxStatus('capraz-durum', '', 'bos');
  await Promise.all([loadLists(), loadStrategies()]);
  page.pending = null; // bir kez seçilir; liste sonra yeniden kurulursa normal seçeneklere döner
  page.preselect = null;
}

export function setupCrossTestPage({ getEditorCode, onOpenSymbol }) {
  page.getEditorCode = getEditorCode ?? (() => '');
  page.onOpenSymbol = (symbol) => {
    showPage(null);
    onOpenSymbol?.(symbol);
  };
  bindPageButton('capraz', openPage);
  $('capraz-baslat').addEventListener('click', run);
  $('capraz-strateji').addEventListener('change', showSelected);
  $('capraz-not-sekmesi').addEventListener('click', () => showTab(page.tab === NOTES ? ALL : NOTES));
  $('capraz-hepsi').addEventListener('click', () => { page.allRows = true; render(); });
  render();
}
