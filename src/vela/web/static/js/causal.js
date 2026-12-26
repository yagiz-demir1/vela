// Strateji atölyesi → Nedensellik (G-146, 08.12; nedensellik 7. parça).
// Hesap sunucuda (vela.causal); sayfa tabloyu hazırlatır, zinciri kurdurur ve sonuçları okunur biçimde yazar.

import {
  askCausalQuestion, autoCausalChain, buildCausalTable, fetchCausalDeep, startCausalDeep, explainCausalResult, fetchCausalLoop, runCausalLoopRound, compareCausalRelation, explainSharpMoves, findContraryMoves, fetchCausalColumns, fetchCausalChainCard, addCausalForward,
  checkCausalConfounders, fetchCausalChainPredictions, fetchCausalEventForward, fetchCausalNewsLog, fetchCausalScorecard, fetchCausalStatus, fetchCausalTrials, proposeCausal, searchCausal, testCausalChain,
} from './api.js';
import { $, element } from './dom.js';
import { t, locale } from './i18n.js';
import { withPercent } from './format.js';
import { bindPageButton, showPage } from './pages.js';
import { loadAskTargets, localTime, setupAsk } from './causal-ask.js';
import { searchable } from './select-search.js';
import { periodText, setupSplit } from './causal-split.js';

const VERDICTS = {
  destekleniyor: 'Destekleniyor', desteklenmiyor: 'Desteklenmiyor', ters: 'Ters yönde', belirsiz: 'Belirsiz',
};
// G-205: zincir karnesinin sonucu (düzeltilmiş); "zayif" tek başına anlamlı ama düzeltmeden geçemeyen.
const CARD_RESULT = { erken: ['Erken', 'bilgi'], tutuyor: ['Tutuyor', 'tamam'], zayif: ['Zayıf', 'bilgi'],
  tutmuyor: ['Tutmuyor', 'uyari'], hata: ['Hata', 'uyari'] };
const CATEGORY_KIND = { 'bilinen neden': 'tamam', haber: 'bilgi', 'açıklanamadı': 'uyari' };
const DIRECTION = { up: '↑', down: '↓' };
const MAX_STEPS = 5;
const ADVANCED_KEY = 'vela.nedensellik.gelismis'; // "Gelişmiş" (elle zincir kurucu) açık mı (G-371); varsayılan kapalı
const OLD_TABS_KEY = 'vela.nedensellik.eski'; // "Diğer bölümler" sekmeleri (eski bölümler) açık mı (G-424); varsayılan kapalı
const STRONG_KEY = 'vela.nedensellik.guclu'; // "Güçlü model (ücretli)": varsayılan kapalı, seçim saklanır (G-153)
const SVG = 'http://www.w3.org/2000/svg';
let groups = []; // kendi zincirinin seçimleri (hisseler işaretliyse onlar da)
let sectorGroups = []; // arama ve sert hareket: hisse yok
let poll = null;
let lastBuiltAt = null;
let reportedError = null;
let rebuiltOutdated = false; // eski sürümle kurulmuş tablo bu oturumda bir kez kendiliğinden yeniden kurulur (G-746)
let looping = false; // otomatik araştırma döngüsü (G-155) sürüyor mu
let stopLoop = false;

const decimalText = (value, digits) => value.toLocaleString(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: false });
const pct = (value, digits = 1) => (value === null || value === undefined || Number.isNaN(value)
  ? '–' : `${value < 0 ? '−' : ''}${withPercent(decimalText(Math.abs(value * 100), digits))}`);
const num = (value, digits = 3) => (value === null || value === undefined ? '–'
  : value < 0.001 && value > 0 ? `<${decimalText(0.001, 3)}` : decimalText(value, digits));

function labelOf(column) {
  for (const group of [...groups, ...sectorGroups]) {
    const found = group.columns.find((item) => item.column === column);
    if (found) return found.label && found.label !== column ? t(found.label) : column;
  }
  return t(column.replace(/^close:sektor:/, '').replace(/^close:/, ''));
}

export function chainText(spec) {
  const parts = [`${labelOf(spec.cause.column)} ${DIRECTION[spec.cause.direction] ?? ''}`.trim()];
  for (const item of spec.steps) parts.push(`${labelOf(item.column)} ${DIRECTION[item.direction]}${item.tail ? ` ${t('büyük')}` : ''} ${t(`(${item.lag[0]}–${item.lag[1]} gün)`)}`);
  return parts.join(' → ');
}

function setStatus(text, kind = 'bos') {
  const box = $('nd-durum');
  box.textContent = text;
  box.dataset.durum = kind;
}

function badge(text, kind) {
  return element('span', `saglik-seviye ${kind}`, text);
}

/** Gemini'nin ya da kullanıcının yazdığı metin: veridir, sözlükten geçmez. */
function dataSpan(text) {
  const span = element('span', '', text);
  span.translate = false;
  return span;
}

/** Sunucunun birkaç cümlelik metni cümle cümle çevrilir ("2. adım" bölünmez: noktadan sonra küçük harf). */
function sentences(text) {
  return String(text ?? '').split(/(?<=\.) (?=[A-ZÇĞİÖŞÜ\d])/).map((part) => t(part)).join(' ');
}

function verdictKind(verdict) {
  return { destekleniyor: 'tamam', desteklenmiyor: 'uyari', ters: 'hata', belirsiz: 'bilgi' }[verdict] ?? 'bilgi';
}

function table(headers, rows) {
  const node = element('table', 'veri-tablosu nd-tablo');
  const head = element('tr');
  head.append(...headers.map((h) => element('th', '', h)));
  node.createTHead().append(head);
  const body = node.createTBody();
  for (const cells of rows) {
    const row = element('tr');
    for (const cell of cells) {
      const td = element('td');
      if (cell instanceof Node) td.append(cell); else td.textContent = cell ?? '';
      row.append(td);
    }
    body.append(row);
  }
  return node;
}

// --- sütun seçimi ----------------------------------------------------------------------------------------------

// G-476 (12.12): nedenin yönü seriye göre adlandırılır. Değerler hep "down" / "up"; motor faiz ve makro gibi
// çoğu gün değişmeyen serilerde olayı "değerin o yönde değiştiği gün" sayar. Takvim olayında yön yoktur.
const WAY_PAIRS = [['nd-neden', 'nd-neden-yon'], ['nd-ara-neden', 'nd-ara-yon'], ['nd-derin-neden', 'nd-derin-yon']];

function wayLabels(column, tail) {
  if (column.startsWith('olay:')) return [['down', 'olay günü']];
  if (column.startsWith('faiz:')) return [['down', 'indirim'], ['up', 'artırım']];
  // G-480: jeopolitik risk endeksi her gün değişir; motor kendi son bir yılının en sert %10 gününü olay sayar
  if (column.startsWith('jeopolitik:')) return [['down', 'yatışma (en sert %10 düşüş)'], ['up', 'sıçrama (en sert %10 yükseliş)']];
  if (!column || column.startsWith('close:')) {
    return tail ? [['down', 'sert düşüş (en kötü %10)'], ['up', 'sert yükseliş (en iyi %10)']] : [['down', 'sert düşüş'], ['up', 'sert yükseliş']];
  }
  return [['down', 'düştü (yeni değer)'], ['up', 'yükseldi (yeni değer)']];
}

// G-741 (13.12): aramalarda iki yön tek seferde ("ikisi de"); sunucu artışı ve düşüşü ayrı arar, ikisi de deneme
function withBoth(labels) {
  if (labels.length < 2) return labels;
  const name = (value) => labels.find(([v]) => v === value)[1].split(' (')[0]; // "sert düşüş (en kötü %10)" → kısa ad
  return [...labels, ['both', `ikisi de (${name('up')} + ${name('down')})`]];
}

function wayName(column, direction) {
  return wayLabels(column, false).find(([value]) => value === direction)?.[1] ?? direction;
}

function syncWay(causeId, wayId) {
  const way = $(wayId);
  const labels = withBoth(wayLabels($(causeId).value, wayId === 'nd-neden-yon'));
  // Karşılaştırma `data-ad` ile: görünen yazı seçili dile çevrilmiş olabilir
  if (labels.length === way.options.length && labels.every(([value, label], i) => way.options[i].value === value && way.options[i].dataset.ad === label)) return;
  const previous = way.value;
  way.replaceChildren(...labels.map(([value, label]) => {
    const option = element('option', '', label);
    option.value = value;
    option.dataset.ad = label;
    return option;
  }));
  if (labels.some(([value]) => value === previous)) way.value = previous;
}

/** Nedenin yönünü kurar: liste seriye göre yenilenir; istenen yön listede yoksa (takvim olayında tek seçenek) ilki seçilir. */
function setWay(direction) {
  syncWay('nd-neden', 'nd-neden-yon');
  const way = $('nd-neden-yon');
  way.value = direction;
  if (way.value !== direction) way.selectedIndex = 0;
}

function syncWays() {
  for (const [causeId, wayId] of WAY_PAIRS) syncWay(causeId, wayId);
}

const OWN_CHAIN = '#nd-neden, #nd-adimlar select.nd-sutun';

function fillSelect(select, keep = true, list = groups) {
  const previous = select.value;
  select.replaceChildren(...list.map((group) => {
    const optgroup = element('optgroup');
    optgroup.label = group.title;
    optgroup.append(...group.columns.map((item) => {
      const option = element('option', '', item.label && item.label !== item.column ? `${item.label}` : item.column);
      option.value = item.column;
      return option;
    }));
    return optgroup;
  }));
  if (keep && previous && [...select.options].some((o) => o.value === previous)) select.value = previous;
}

async function loadColumns() {
  try {
    sectorGroups = (await fetchCausalColumns(false)).groups;
    groups = $('nd-hisseler').checked ? (await fetchCausalColumns(true)).groups : sectorGroups;
  } catch (error) {
    groups = [];
    sectorGroups = [];
    setStatus(`Neden/Hedef listesi okunamadı: ${error.message}`, 'hata');
    return false;
  }
  for (const select of document.querySelectorAll(COLUMN_SELECTS)) select.disabled = false;
  for (const select of document.querySelectorAll(OWN_CHAIN)) fillSelect(select);
  fillSelect($('nd-sert-sutun'), true, sectorGroups);
  for (const prefix of ['nd-ara', 'nd-derin']) syncMode(prefix); // listeyi kipine göre doldurur (sayfa yenilenince de)
  // Hedef (G-371): isteğe bağlı; takvim olayı ve jeopolitik risk (G-480) hedef olamaz. İlk seçenek "hedef yok".
  const target = $('nd-hedef');
  const chosenTarget = target.value;
  fillSelect(target, false, groups.filter(canBeTarget));
  const none = element('option', '', 'hedef yok (motor seçsin)');
  none.value = '';
  target.prepend(none);
  target.value = [...target.options].some((o) => o.value === chosenTarget) ? chosenTarget : '';
  const cause = $('nd-neden');
  if (!cause.dataset.ilk && [...cause.options].some((o) => o.value === 'close:BZ=F')) {
    cause.value = 'close:BZ=F';
    $('nd-ara-neden').value = 'close:BZ=F';
    $('nd-derin-neden').value = 'close:BZ=F';
    cause.dataset.ilk = '1';
  }
  syncWays();
  const sharp = $('nd-sert-sutun');
  if (!sharp.dataset.ilk && [...sharp.options].some((o) => o.value === 'close:XU100.IS')) {
    sharp.value = 'close:XU100.IS';
    sharp.dataset.ilk = '1';
  }
  if (!$('nd-adimlar').children.length) { addStep(); addStep(); }
  await loadAskTargets();
  return true;
}

function addStep() {
  const box = $('nd-adimlar');
  if (box.children.length >= MAX_STEPS) return;
  const row = element('div', 'nd-satir nd-adim');
  const column = element('select', 'kucuk-kontrol nd-sutun');
  column.setAttribute('aria-label', 'Adımın serisi');
  fillSelect(column, false);
  const direction = element('select', 'kucuk-kontrol nd-yon');
  direction.setAttribute('aria-label', 'Adımın yönü');
  for (const [value, text] of [['up', 'yükselir'], ['down', 'düşer']]) {
    const option = element('option', '', text);
    option.value = value;
    direction.append(option);
  }
  const from = element('input', 'kucuk-kontrol nd-gun');
  const to = element('input', 'kucuk-kontrol nd-gun');
  for (const input of [from, to]) { input.type = 'number'; input.min = '1'; input.max = '20'; input.value = '1'; }
  from.setAttribute('aria-label', 'Pencere başı (gün)');
  to.setAttribute('aria-label', 'Pencere sonu (gün)');
  const remove = element('button', 'dugme', '×');
  remove.type = 'button';
  remove.title = 'Adımı sil';
  remove.addEventListener('click', () => { row.remove(); numberSteps(); });
  column.addEventListener('change', () => setMarket(row, null));
  row.append(element('span', 'etiket nd-no'), column, direction, element('span', 'soluk-not', 'sonraki'), from,
    element('span', 'soluk-not', '–'), to, element('span', 'soluk-not', 'iş günü içinde'), remove);
  searchable(column); // G-473: listede yazarak arama
  box.append(row);
  numberSteps();
}

function numberSteps() {
  [...$('nd-adimlar').children].forEach((row, index) => { row.querySelector('.nd-no').textContent = `${index + 1}. adım`; });
  $('nd-adim-ekle').disabled = $('nd-adimlar').children.length >= MAX_STEPS;
}

export function currentSpec() {
  const cause = { column: $('nd-neden').value, direction: $('nd-neden-yon').value };
  if (cause.direction === 'both') throw new Error('Elle kurulan zincirde nedenin tek yönünü seç ("ikisi de" sadece aramalarda).');
  // Sorudan gelen dilim/pencere (G-153): neden değişince silinir
  if ($('nd-neden').dataset.quantile) cause.quantile = Number($('nd-neden').dataset.quantile);
  if ($('nd-neden').dataset.window) cause.window = Number($('nd-neden').dataset.window);
  return {
    cause,
    steps: [...$('nd-adimlar').children].map((row) => ({
      column: row.querySelector('.nd-sutun').value,
      direction: row.querySelector('.nd-yon').value,
      lag: [...row.querySelectorAll('.nd-gun')].map((input) => Number.parseInt(input.value, 10) || 1),
      market: row.dataset.market || null,
    })),
  };
}

function setColumn(select, column) {
  if (![...select.options].some((o) => o.value === column)) {
    const option = element('option', '', labelOf(column));
    option.value = column;
    select.append(option);
  }
  select.value = column;
}

// Adımın endeksten arındırılması (sorudan gelir): satırda görünür, × ile ya da seri değişince kalkar.
function setMarket(row, market) {
  row.querySelector('.nd-endeks')?.remove();
  delete row.dataset.market;
  if (!market) return;
  row.dataset.market = market;
  const tag = element('span', 'saglik-seviye bilgi nd-endeks', `− ${labelOf(market)} `);
  tag.title = 'Bu adımda hissenin endeksten farkı ölçülür (piyasadan arındırılmış hareket).';
  const remove = element('button', 'dugme', '×');
  remove.type = 'button';
  remove.title = 'Endeksten arındırmayı kaldır';
  remove.addEventListener('click', () => setMarket(row, null));
  tag.append(remove);
  row.querySelector('.nd-yon').after(tag);
}

// Sorudan gelen tarifi zincir kurucuya yazar (G-153). Hisse geçiyorsa "Hisseleri de göster" açılır.
async function applySpec(spec) {
  const columns = [spec.cause.column, ...spec.steps.map((s) => s.column)];
  if (!$('nd-hisseler').checked && columns.some((c) => !groups.some((g) => g.columns.some((i) => i.column === c)))) {
    $('nd-hisseler').checked = true;
    await loadColumns();
  }
  setColumn($('nd-neden'), spec.cause.column);
  setWay(spec.cause.direction);
  $('nd-neden').dataset.quantile = spec.cause.quantile ?? '';
  $('nd-neden').dataset.window = spec.cause.window ?? '';
  $('nd-adimlar').replaceChildren();
  for (const item of spec.steps) {
    addStep();
    const row = $('nd-adimlar').lastElementChild;
    setColumn(row.querySelector('.nd-sutun'), item.column);
    row.querySelector('.nd-yon').value = item.direction;
    const [from, to] = row.querySelectorAll('.nd-gun');
    from.value = String(item.lag[0]);
    to.value = String(item.lag[1]);
    setMarket(row, item.market);
  }
}

const strong = () => $('nd-guclu').checked;

function openAdvanced(open = true) {
  $('nd-gelismis').open = open;
}

// Sade zincir (G-371): neden (+ hedef) gider; yönü, gecikmeyi, ara adımları motor seçer. En iyi zincir kurucuya da
// yazılır ki alttaki araçlar (ilişki değişti mi, ters vakalar, ortak neden) onun üstünde çalışsın.
async function runAuto() {
  const gemini = $('nd-oto-gemini').checked;
  await run($('nd-oto'), gemini ? 'Gemini aday serileri öneriyor, motor zincir arıyor…' : 'Motor en iyi zinciri arıyor (yarım dakika sürebilir)…', async () => {
    const result = await autoCausalChain({
      cause: { column: $('nd-neden').value, direction: $('nd-neden-yon').value },
      target: $('nd-hedef').value || null, gemini, strong: strong(),
    });
    const ways = result.ways ?? [result];
    $('nd-oto-sonuc').replaceChildren(...ways.flatMap((way) => [...wayHeading(result, way), ...autoNodes(way)]));
    // Kurucuya iki yönün en iyisi yazılır (sunucunun sırası: hüküm, sonra bulma p'si)
    const rank = (item) => [Object.keys(VERDICTS).indexOf(item.verdict), item.discovery.direct.p_analytic ?? 1];
    const best = ways.flatMap((way) => way.chains.slice(0, 1)).sort((a, b) => rank(a)[0] - rank(b)[0] || rank(a)[1] - rank(b)[1])[0];
    if (best) await applySpec(best.spec);
    const found = ways.reduce((total, way) => total + way.chains.length, 0);
    return `Bitti: ${result.screened} aday tarandı, ${found} zincir.`;
  });
}

/** "İkisi de" sonucunda her yönün başlığı (tek yönde başlık yok). */
function wayHeading(result, way) {
  return result.ways ? [element('h4', 'kucuk-baslik', wayName(way.cause.column, way.cause.direction))] : [];
}

function autoNodes(result) {
  const nodes = [element('p', 'soluk-not', `${result.screened} aday tarandı. ${sentences(result.note)}`)];
  if (result.suggested.length) {
    const list = element('ul', 'soluk-not nd-oneriler');
    list.append(...result.suggested.map((item) => {
      const row = element('li', '', `${item.label}: `);
      row.append(dataSpan(item.reason));
      return row;
    }));
    nodes.push(element('span', 'kucuk-baslik', 'Gemini\'nin önerdiği seriler'), list);
  }
  nodes.push(...result.chains.map(resultCard));
  if (!result.chains.length) nodes.unshift(noChainCard(result));
  return nodes;
}

/** G-398: zincir çıkmayınca açık kart: ne oldu, olası sebep, ne denenir (hedef seçiliyse tek tuşla hedefsiz arama). */
function noChainCard(result) {
  const box = element('div', 'nd-kart nd-bos');
  box.dataset.durum = 'belirsiz';
  box.append(element('strong', '', 'Zincir bulunamadı'),
    element('p', '', `${result.screened} aday tarandı; hiçbiri hem bulma hem doğrulama döneminde şans düzeltmesini geçemedi. Arama takılmadı, sonuç bu.`));
  const tips = element('ul', 'soluk-not');
  if (result.target) tips.append(element('li', '', 'Hedefi boş bırak: motor nedenin en güçlü etkisini kendisi arar.'));
  tips.append(element('li', '', 'Nedenin yönünü değiştir (sert düşüş ↔ sert yükseliş).'),
    element('li', '', 'Nadir değişen seriler (politika faizi gibi) az olay verir; olay sayısı azsa sonuç çıkmaz.'),
    element('li', '', 'Derin arama sekmesi 5 adıma kadar ve büyük hareketleri de tarar.'));
  box.append(tips);
  if (result.target) {
    const retry = element('button', 'dugme', 'Hedefsiz yeniden ara');
    retry.type = 'button';
    retry.id = 'nd-oto-hedefsiz';
    retry.addEventListener('click', () => { $('nd-hedef').value = ''; runAuto(); });
    box.append(retry);
  }
  return box;
}

async function askQuestion() {
  if ($('nd-sor').disabled) return; // iş sürerken ya da veri hazır değilken Enter yeni istek göndermez
  const text = $('nd-sor-metin').value.trim();
  $('nd-sor-not').hidden = true;
  $('nd-sor-not').textContent = '';
  if (text.length < 3) { setStatus('Bir soru yaz.', 'hata'); return; }
  await run($('nd-sor'), strong() ? 'Güçlü model (ücretli) soruyu zincire çeviriyor…' : 'Gemini soruyu zincire çeviriyor…', async () => {
    const result = await askCausalQuestion(text, strong());
    await applySpec(result.spec);
    openAdvanced();
    $('nd-etiket').value = result.mechanism.slice(0, 300);
    const note = $('nd-sor-not');
    note.replaceChildren(`${t('Mekanizma:')} `, dataSpan(result.mechanism), ` · ${t(result.note)}`);
    note.hidden = false;
  });
}

// --- zincir şeması (G-153) ----------------------------------------------------------------------------------------

function svgNode(tag, attrs = {}, text = null) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  if (text !== null) node.textContent = text;
  return node;
}

const short = (text, size = 20) => (text.length > size ? `${text.slice(0, size - 1)}…` : text);

// Neden ve adımlar kutu, aralarında ok; okun üstünde bulma, altında doğrulama olasılığı / taban oranı ve n.
export function chainDiagram(result) {
  const spec = result.spec;
  const names = [`${short(labelOf(spec.cause.column))} ${DIRECTION[spec.cause.direction] ?? ''}`.trim(),
    ...spec.steps.map((s) => `${short(labelOf(s.column))} ${DIRECTION[s.direction]}`)];
  const boxW = 150; const gap = 150; const boxH = 40; const top = 34;
  const width = names.length * boxW + (names.length - 1) * gap;
  const height = top * 2 + boxH;
  // Gerçek boyutunda çizilir (büyütülmez); dar ekranda CSS ile küçülür.
  const root = svgNode('svg', { class: 'nd-sema', viewBox: `0 0 ${width} ${height}`, width, height, role: 'img' });
  root.append(svgNode('title', {}, `Zincir şeması: ${names.join(' → ')}`));
  names.forEach((name, index) => {
    const x = index * (boxW + gap);
    const group = svgNode('g', { class: 'nd-dugum' });
    group.append(svgNode('title', {}, name), svgNode('rect', { x, y: top, width: boxW, height: boxH, rx: 6 }),
      svgNode('text', { x: x + boxW / 2, y: top + boxH / 2 + 4, 'text-anchor': 'middle' }, name));
    root.append(group);
    if (index === 0) return;
    const found = result.discovery.steps[index - 1];
    const later = result.confirmation.steps[index - 1];
    const x1 = x - gap + 4; const x2 = x - 6; const mid = (x1 + x2) / 2; const y = top + boxH / 2;
    const finite = [found.p_value, found.p_cond, found.base_rate, later.p_cond, later.base_rate].every(Number.isFinite);
    const holds = result.verdict === 'destekleniyor' && finite && found.p_value < 0.05 && later.p_cond > later.base_rate;
    const arrow = svgNode('g', { class: `nd-ok${holds ? ' guclu' : ''}` });
    const step = spec.steps[index - 1];
    arrow.append(svgNode('line', { x1, y1: y, x2, y2: y }),
      svgNode('polyline', { points: `${x2 - 7},${y - 5} ${x2},${y} ${x2 - 7},${y + 5}`, fill: 'none', stroke: 'currentColor' }),
      svgNode('text', { x: mid, y: y - 22, 'text-anchor': 'middle' }, `Bulma: ${pct(found.p_cond, 0)} · taban ${pct(found.base_rate, 0)}`),
      svgNode('text', { x: mid, y: y - 8, 'text-anchor': 'middle', class: 'nd-ok-alt' }, `n=${found.n} · ${step.lag[0]}–${step.lag[1]} gün`),
      svgNode('text', { x: mid, y: y + 20, 'text-anchor': 'middle', class: 'nd-ok-alt' },
        `Doğrulama: ${pct(later.p_cond, 0)} · taban ${pct(later.base_rate, 0)}`));
    root.append(arrow);
  });
  return root;
}

// --- sonuç kartları -------------------------------------------------------------------------------------------------

// G-740: dönem adları sonucun kendi tarihleriyle (ayrım ayarlanabilir; eski kayıtlar 2018 ayrımıyla ölçüldü)
const foundTitle = (result) => `${periodText(result.discovery.period)} (bulma)`;
const laterTitle = (result) => `${periodText(result.confirmation.period)} (doğrulama)`;
const FEW_EVENTS = 30;

function readingRows(result) {
  const rows = [];
  for (const [name, part] of [[foundTitle(result), result.discovery], [laterTitle(result), result.confirmation]]) {
    const d = part.direct;
    rows.push([name, String(d.n), pct(d.p_chain), pct(d.base_rate), pct(part.markov.p_chain), num(d.p_value),
      d.survivors.join(' → ')]);
  }
  return table(['Dönem', 'Olay', 'Yol olasılığı', 'Taban oran', 'Adımların çarpımı', 'Şans p', 'Yolda kalan'], rows);
}

function stepRows(result) {
  // G-1597: ilk kapanışa kadarki hareket tepkidir, öngörü sütunlarına girmez
  return table(['Adım', 'Bulma: olasılık / taban', 'p', 'Doğrulama: olasılık / taban', 'p', 'Tepki (bulma)'],
    result.discovery.steps.map((step, index) => {
      const other = result.confirmation.steps[index];
      return [`${index + 1}. ${labelOf(step.column)} ${DIRECTION[step.direction]}`,
        `${pct(step.p_cond)} / ${pct(step.base_rate)} (n=${step.n})`, num(step.p_value),
        `${pct(other.p_cond)} / ${pct(other.base_rate)} (n=${other.n})`, num(other.p_value),
        step.reaction ? `${pct(step.reaction.p_cond)} / ${pct(step.reaction.base_rate)}` : '–'];
    }));
}

function resultCard(result) {
  const box = element('div', 'nd-kart');
  box.dataset.hukum = result.verdict;
  const head = element('div', 'nd-satir');
  head.append(badge(VERDICTS[result.verdict] ?? result.verdict, verdictKind(result.verdict)),
    element('span', 'nd-zincir', chainText(result.spec)));
  box.append(head, element('p', 'soluk-not', `${result.reason}. Şans düzeltmesi: ${result.fdr.family} deneme, `
    + `düzeltilmiş değer ${num(result.fdr.q_value)} (eşik ${num(result.fdr.q, 2)}).`));
  if (result.holdout) { // G-370: aramayla bulunan zincir doğrulamada da finalistlerle birlikte düzeltilir
    box.append(element('p', 'soluk-not', `Doğrulama düzeltmesi: ${result.holdout.family} finalist, `
      + `düzeltilmiş değer ${num(result.holdout.q_value)} (eşik ${num(result.fdr.q, 2)}).`));
  }
  if (result.mechanism) {
    const mechanism = element('p', 'nd-mekanizma', `${t('Mekanizma:')} `);
    mechanism.append(dataSpan(result.mechanism));
    box.append(mechanism);
  }
  if (result.contaminated) box.append(element('p', 'soluk-not nd-uyari', result.contamination_note));
  if (result.discovery.suspicious || result.confirmation.suspicious) {
    box.append(element('p', 'soluk-not nd-uyari', 'Şüpheli: adımların çarpımı ile doğrudan yol tutmuyor ya da örnek az; ara adım gerçek aracı olmayabilir.'));
  }
  const laterEvents = result.confirmation.direct.n;
  if (laterEvents < FEW_EVENTS) {
    box.append(element('p', 'soluk-not nd-uyari', `Doğrulama döneminde ${laterEvents} olay var (30'dan az): hüküm verilemez. Ayrım tarihini geriye almak doğrulamayı uzatır.`));
  }
  box.append(chainDiagram(result), readingRows(result), stepRows(result),
    element('p', 'soluk-not', 'Günler, olaydan sonraki ilk kapanıştan sayılır. O kapanışa kadarki hareket "Tepki" sütunundadır; öngörü değildir.'));
  if (result.summary) box.append(summaryPart(result));
  box.append(element('p', 'soluk-not', result.note));
  return box;
}

// Kartın altındaki özet (G-154): motorun sayılarından yazılır; "Gemini ile anlat" sayıları denetlenen açıklama ister.
function summaryPart(result) {
  const part = element('div', 'nd-ozet-kutu');
  const explainButton = element('button', 'dugme nd-anlat', 'Gemini ile anlat');
  explainButton.type = 'button';
  explainButton.title = 'Gemini sonucu sade dille anlatır; motorda olmayan bir sayı yazarsa açıklama gösterilmez. Deneme sayılmaz.';
  const text = element('p', 'nd-aciklama');
  text.hidden = true;
  explainButton.addEventListener('click', () => run(explainButton, 'Gemini sonucu anlatıyor…', async () => {
    const answer = await explainCausalResult(result, strong());
    text.textContent = answer.text ?? answer.rejected;
    text.translate = !answer.text; // modelin açıklaması veridir; ret mesajı çevrilir
    text.classList.toggle('nd-uyari', !answer.text);
    text.hidden = false;
  }));
  const head = element('div', 'nd-satir');
  head.append(element('span', 'kucuk-baslik', 'Özet'), element('span', 'bosluk'), explainButton);
  part.append(head, element('p', 'nd-ozet', sentences(result.summary)), text);
  return part;
}

// --- işler ----------------------------------------------------------------------------------------------------------

async function run(button, message, job) {
  button.disabled = true;
  setStatus(message, 'calisiyor');
  try {
    const done = await job(); // iş bitince kısa bir sonuç cümlesi dönebilir (G-398): "takıldı mı" sorusu kalmaz
    setStatus(done ?? '', done ? 'tamam' : 'bos');
  } catch (error) {
    setStatus(error.message, 'hata');
  } finally {
    button.disabled = false;
    refreshStatus(); // deneme sayısı üst satırda güncellensin (durum satırına dokunmaz)
  }
}

async function testChain() {
  await run($('nd-test'), 'Zincir ölçülüyor (bulma, doğrulama, şans düzeltmesi)…', async () => {
    const result = await testCausalChain(currentSpec(), $('nd-etiket').value.trim() || null);
    $('nd-sonuc').replaceChildren(resultCard(result));
  });
}

async function compareRelation() {
  await run($('nd-degisim'), 'Önce / sonra karşılaştırılıyor…', async () => {
    const result = await compareCausalRelation(currentSpec(), $('nd-ayrim').value);
    const kind = { 'değişti': 'hata', 'değişmedi': 'tamam', belirsiz: 'bilgi' }[result.status] ?? 'bilgi';
    const box = element('div', 'nd-kart');
    box.dataset.durum = result.status;
    box.append(badge(result.status === 'değişti' ? 'Değişti' : result.status === 'değişmedi' ? 'Değişmedi' : 'Belirsiz', kind),
      table(['Dönem', 'Olay', 'Yol olasılığı', 'Taban oran'], [
        [`${result.split} öncesi`, String(result.before.n), pct(result.before.p_chain), pct(result.before.base_rate)],
        [`${result.split} sonrası`, String(result.after.n), pct(result.after.p_chain), pct(result.after.base_rate)],
      ]), element('p', 'soluk-not', `Fark testi p = ${num(result.p_value)}. ${result.note}`));
    $('nd-degisim-sonuc').replaceChildren(box);
  });
}

const CONTRARY = { belirgin: ['Sebep olabilecek etken var', 'uyari'], 'fark yok': ['Belirgin etken yok', 'bilgi'],
  yetersiz: ['Yetersiz vaka', 'bilgi'], 'ilişki yok': ['Zincirde ilişki yok', 'bilgi'] };

async function findContrary() {
  await run($('nd-ters'), 'Ters giden vakalar ve olası sebepleri aranıyor…', async () => {
    const result = await findContraryMoves(currentSpec(), $('nd-ters-gemini').checked);
    const [text, kind] = CONTRARY[result.verdict] ?? [result.verdict, 'bilgi'];
    const box = element('div', 'nd-kart');
    box.dataset.durum = result.verdict;
    const nodes = [badge(text, kind), element('p', 'soluk-not', `${result.n_cases} olay: yol ${result.n_held} kez tuttu, `
      + `${result.n_contrary} kez koptu (adım adım: ${result.broken_at.join(', ')}). ${result.relation.note}`)];
    if (result.label_error) nodes.push(element('p', 'soluk-not nd-uyari', result.label_error));
    const factors = result.factors.slice(0, 10).map((f) => [badge(f.significant ? 'Belirgin' : 'Zayıf', f.significant ? 'uyari' : 'bilgi'),
      `${f.step}. adım (${labelOf(f.node)})`, `${labelOf(f.column)} (${t(f.kind)})`, `${pct(f.share_contrary, 0)} (${f.hits}/${f.cases})`,
      pct(f.base, 0), num(f.p_value)]);
    if (factors.length) nodes.push(table(['Hüküm', 'Kopan adım', 'Etken', 'Ters vakalarda', 'Tutan vakalarda', 'p'], factors));
    const rows = result.cases.map((c) => [c.date, `${c.broken_step}. adım: ${labelOf(c.broken_column)} ${DIRECTION[c.expected]} beklendi`,
      `${c.window.start} → ${c.window.end}: ${c.broken_column.startsWith('close:') ? pct(c.return) : num(c.return)}${c.market ? ' (endekse göre)' : ''}`,
      [causesText(c), c.movers.slice(0, 5).map((m) => `${labelOf(m.column)} ${pct(m.return)} (${m.date})`).join('; ')]
        .filter(Boolean).join('; ') || '–',
      headlineCell(c)]);
    nodes.push(table(['Olay günü', 'Kopan adım', 'Pencere', 'Aynı anda olanlar', 'Haber'], rows),
      element('p', 'soluk-not', `Sosyal medya: ${result.social_media ?? 'kaynak var'}. ${result.note}`));
    box.append(...nodes);
    $('nd-ters-sonuc').replaceChildren(box);
  });
}

async function runSearch() {
  await run($('nd-ara'), 'Sektör zincirleri aranıyor (birkaç saniye)…', async () => {
    const result = await searchCausal(reverseMode('nd-ara') ? { target: $('nd-ara-neden').value } : {
      cause: { column: $('nd-ara-neden').value, direction: $('nd-ara-yon').value },
      depth: Number($('nd-ara-derinlik').value), beam: 3, market: $('nd-ara-endeks').checked,
    });
    if (result.causes) { $('nd-ara-sonuc').replaceChildren(...reverseNodes(result, new Set())); return; }
    $('nd-ara-sonuc').replaceChildren(...(result.ways ?? [result]).flatMap((way) => [...wayHeading(result, way), ...searchNodes(way)]));
  });
}

function searchNodes(result) {
  const rows = result.chains.map((item) => [badge(VERDICTS[item.verdict] ?? item.verdict, verdictKind(item.verdict)),
    chainText(item.spec), pct(item.discovery.direct.p_chain), pct(item.discovery.direct.base_rate),
    num(item.discovery.direct.p_value), num(item.fdr.q_value), pct(item.confirmation.direct.p_chain)]);
  return [element('p', 'soluk-not', `${result.screened} aday tarandı; her biri deneme sayıldı. ${result.note}`),
    table(['Hüküm', 'Zincir', 'Bulma: olasılık', 'Taban', 'p', 'Düzeltilmiş', 'Doğrulama: olasılık'], rows)];
}

// --- derin arama (G-372) --------------------------------------------------------------------------------------------

const TAIL_KIND = { 'yön': 'Yönlü', 'oynaklık': 'Oynaklık (iki yön de arttı)', yetersiz: 'Yetersiz' };
let deepPoll = null;

function deepTrackButton(item, tracked) {
  if (tracked.has(item.id)) return badge('İzleniyor', 'bilgi');
  const button = element('button', 'dugme', 'İleri teste ekle');
  button.type = 'button';
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      await addCausalForward(item.id);
      button.replaceWith(badge('İzleniyor', 'bilgi'));
    } catch (error) {
      button.disabled = false;
      button.title = error.message;
    }
  });
  return button;
}

// --- hedeften geri arama (G-742, 13.12): sadece hedef seçilir; motor onu etkileyen nedenleri tarar ----------

const reverseMode = (prefix) => $(`${prefix}-kip`).value === 'hedef';

const canBeTarget = (group) => !group.columns.some((item) => /^(olay|jeopolitik):/.test(item.column));

function syncMode(prefix) {
  const reverse = reverseMode(prefix);
  // Hedef kipinde liste sadece hedef olabilenleri sunar (takvim olayı ve jeopolitik seri hedef olamaz: sunucu reddeder)
  fillSelect($(`${prefix}-neden`), true, reverse ? sectorGroups.filter(canBeTarget) : sectorGroups);
  $(`${prefix}-etiket`).textContent = reverse ? 'Hedef' : 'Neden';
  $(`${prefix}-yon`).hidden = reverse;
  if (prefix === 'nd-ara') {
    $('nd-ara-derinlik').hidden = reverse;
    $('nd-ara-endeks').closest('label').hidden = reverse;
  }
}

// Olay günü birlikte hareket (G-745): savaş ve siyaset haberi sıçradığı gün hedef ne yaptı. Öngörü değildir.
const SAME_DAY_READING = { belirgin: ['Belirgin fark', 'tamam'], belirti: ['Belirti', 'bilgi'], 'fark yok': ['Fark yok', 'uyari'] };
const SAME_DAY_OUTCOME = { buyuk: 'büyük hareket (yön fark etmez)', yukari: 'yükseldi' };

const SAME_DAY_MISSING = {
  veri: 'Olay günü tablosu (savaş ve siyaset haberleri) çıkarılamadı: veri tablonda savaş ve siyaset haber serisi yok. Bu bir veri eksiğidir, ölçüm sonucu değildir. Sayfanın üstündeki "Veriyi güncelle"ye bas (tablo yeniden kurulur), bitince aramayı yeniden çalıştır.',
  dosya: 'Olay günü tablosu (savaş ve siyaset haberleri) çıkarılamadı: programın savaş ve siyaset haberleri veri dosyası okunamadı (tablodaki sütunlar boş). Bu bir veri eksiğidir, ölçüm sonucu değildir. Programı son sürüme güncelle, sonra "Veriyi güncelle"ye bas.',
  hedef: 'Olay günü tablosu (savaş ve siyaset haberleri) yalnız fiyat serisi olan hedeflerde çıkar (hisse, endeks, emtia, kur).',
  sektor: 'Savaş ve siyaset haberlerinin olay günü tablosu bu aramada yok: "Derin arama" sekmesinde "Hedeften geri" ile aynı hedefi çalıştır.',
};

function sameDayNodes(sameDay) {
  if (!sameDay) return [];
  if (sameDay.missing) { // G-746: tablo çıkmıyorsa nedeni ve ne yapılacağı yazılır (eskiden sessizdi)
    const text = SAME_DAY_MISSING[sameDay.missing];
    const warn = sameDay.missing === 'veri' || sameDay.missing === 'dosya';
    return text ? [element('p', `${warn ? 'nd-uyari' : 'soluk-not'} nd-olay-gunu-yok`, text)] : [];
  }
  if (sameDay.error) return [element('p', 'nd-uyari', `${t('Olay günü tablosu hesaplanamadı:')} ${sameDay.error}`)];
  const share = (part) => `${pct(part.p_cond, 0)} / ${pct(part.base_rate, 0)}`;
  const nodes = [element('h4', 'kucuk-baslik', 'Olay günü birlikte hareket (savaş ve siyaset haberleri)'),
    element('p', 'soluk-not', sameDay.adjusted
      ? 'Haberin sıçradığı gün hedefin hareketi; genel piyasa hareketi (S&P 500) çıkarıldıktan sonra. Zincir aramaları en erken ertesi günü ölçer; habere aynı gün tepki veren hedeflerde etki burada görünür.'
      : 'Haberin sıçradığı gün hedefin hareketi. Zincir aramaları en erken ertesi günü ölçer; habere aynı gün tepki veren hedeflerde etki burada görünür.'),
    ...(sameDay.note ? [element('p', 'soluk-not', sentences(sameDay.note))] : [])];
  const { gpr = 1, gdelt = 1 } = sameDay.sources ?? {};
  const absent = sameDay.absent ?? {}; // sütun hiç yok: tablo eski, yeniden kurmak çözer; var ama boş: veri dosyası okunamadı
  if (!gdelt) {
    nodes.push(element('p', 'nd-uyari nd-olay-gunu-eksik', absent.gdelt
      ? 'Tablonda GDELT olay serileri yok (bölgesel çatışma, tehdit, yaptırım, protesto haberleri): aşağıda yalnız jeopolitik risk endeksi ölçüldü. Eklemek için sayfanın üstündeki "Veriyi güncelle"ye bas, bitince aramayı yeniden çalıştır.'
      : 'Tablonda GDELT olay serileri boş (veri dosyası okunamadı): aşağıda yalnız jeopolitik risk endeksi ölçüldü. Programı son sürüme güncelle, sonra "Veriyi güncelle"ye bas.'));
  } else if (!gpr) {
    nodes.push(element('p', 'nd-uyari nd-olay-gunu-eksik', absent.gpr
      ? 'Tablonda jeopolitik risk endeksi yok: aşağıda yalnız GDELT olay serileri ölçüldü. Eklemek için sayfanın üstündeki "Veriyi güncelle"ye bas, bitince aramayı yeniden çalıştır.'
      : 'Tablonda jeopolitik risk endeksi boş (veri dosyası okunamadı): aşağıda yalnız GDELT olay serileri ölçüldü. Programı son sürüme güncelle, sonra "Veriyi güncelle"ye bas.'));
  }
  if (!sameDay.rows.length) return [...nodes, element('p', 'soluk-not', 'Ölçülebilen karşılaştırma yok (olay sayısı 30\'un altında).')];
  nodes.push(table(['Okuma', 'Haber', 'Hedef aynı gün', 'Olay sayısı', 'Aynı gün: oran / normal', 'p (tek başına)', 'Düzeltilmiş p', 'Ertesi gün: oran / normal'],
    sameDay.rows.map((row) => {
      const [text, kind] = SAME_DAY_READING[row.reading] ?? [row.reading, 'bilgi'];
      return [badge(text, kind), `${labelOf(row.cause.column)}: ${t(row.cause.quantile <= 0.02 ? 'çok sert sıçrama (en uç %2)' : 'sıçrama (en uç %10)')}`,
        t(SAME_DAY_OUTCOME[row.outcome] ?? row.outcome), String(row.same_day.n), share(row.same_day), num(row.same_day.p_value),
        num(row.q_value), share(row.next_day)];
    })));
  return nodes;
}

/** Hedefin olaydan sonraki ilk kapanışa kadarki hareketi (G-1597): kanıt ya da öngörü değil, haberin fiyata girişi. */
function reactionNodes(result, share, causeCell) {
  const found = result.reactions;
  if (!found) return [];
  return [element('h4', 'kucuk-baslik', 'Tepki: olaydan sonraki ilk kapanış'),
    element('p', 'soluk-not', 'Hedefin olaydan önceki son kapanışından, olaydan sonraki ilk kapanışına hareketi. Bununla işlem yapılamaz: alınabilecek ilk fiyat bu hareketi zaten içerir. Yukarıdaki öngörü tablosunda günler bu ilk kapanıştan sonra sayılır.'),
    found.rows.length
      ? table(['Neden', 'Hedef', 'Bulma: olasılık / taban', 'Doğrulama: olasılık / taban'], found.rows.map((item) => [
        causeCell(item), `${labelOf(result.target)} ${DIRECTION[item.target_direction]}`, share(item.discovery), share(item.confirmation)]))
      : element('p', 'soluk-not', 'İki dönemde de tutan bir tepki yok.')];
}

function reverseNodes(result, tracked) {
  const counts = Object.entries(result.counts).map(([verdict, count]) => `${t(VERDICTS[verdict] ?? verdict)}: ${count}`).join(' · ');
  const share = (part) => (part ? `${pct(part.p_cond, 0)} / ${pct(part.base_rate, 0)} (n=${part.n})` : '–');
  const causeName = (cause) => `${labelOf(cause.column)}: ${t(wayName(cause.column, cause.direction))}`;
  const confirmed = result.finalists > 0; // doğrulamaya çıkan yoksa doğrulama sütunları boş kalır: gösterilmez
  const causeCell = (item) => {
    const cause = element('span', '', causeName(item.cause));
    if (item.similar) { // aynı günlerde olan nedenler tek satır (G-744): yüz sektörün aynı gün düşmesi tek olaydır
      const more = element('span', 'soluk-not', ` ${t(`+${item.similar} benzer`)}`);
      more.title = `${t('Aynı günlerde olan nedenler:')} ${item.similar_names.map(causeName).join('; ')}${item.similar > item.similar_names.length ? '; …' : ''}`;
      cause.append(more);
    }
    return cause;
  };
  const rows = result.causes.map((item) => {
    const verdict = badge(VERDICTS[item.verdict] ?? item.verdict, verdictKind(item.verdict));
    verdict.title = item.reason;
    const cells = [verdict, causeCell(item),
      `${labelOf(result.target)} ${DIRECTION[item.target_direction]} ${t(`(${item.lag[0]}–${item.lag[1]} gün)`)}`,
      share(item.discovery), num(item.discovery.p_value), num(item.q_value)];
    return confirmed ? [...cells, share(item.confirmation), num(item.confirmation_q)] : cells;
  });
  const nodes = [element('p', 'soluk-not', sentences(result.note))];
  if (result.passed === 0) {
    nodes.push(element('p', 'nd-tek-cumle', t(`Sonuç: ${result.measured ?? rows.length} neden–yön çiftinin hiçbiri bulma döneminde şans düzeltmesinden geçemedi. Aşağıdaki liste en yakın adaylardır; kanıt değildir.`)));
    nodes.push(element('p', 'soluk-not', `${periodText(result.periods[0])} (bulma)`));
  } else {
    nodes.push(element('p', 'soluk-not', `${periodText(result.periods[0])} (bulma) · ${periodText(result.periods[1])} (doğrulama). Hükümler: ${counts || '–'}`));
  }
  nodes.push(element('p', 'soluk-not', 'p (tek başına): bu satır tek deneme olsaydı şansla görülme olasılığı. Düzeltilmiş p: bütün adaylar birlikte sayılınca; 0,05\'in altı geçer. Hiçbir aday öne çıkmadığında birçok satır aynı düzeltilmiş değeri alır (hata değildir). Benzer: olay günlerinin yarısından fazlası aynı olan nedenler tek satırda toplanır.'));
  const headers = ['Hüküm', 'Neden', 'Hedef', 'Bulma: olasılık / taban', 'p (tek başına)', 'Düzeltilmiş p'];
  nodes.push(rows.length
    ? table(confirmed ? [...headers, 'Doğrulama: olasılık / taban', 'Düzeltilmiş (doğrulama)'] : headers, rows)
    : element('p', 'soluk-not', 'Bu hedefi bulma döneminde şanstan ayrılan bir neden yok.'));
  if (result.groups?.length) { // tabloya giremeyen grup (ör. savaş haberleri) "taranmadı" sanılmasın (G-744)
    nodes.push(element('p', 'soluk-not', 'Gruplara göre: her grupta taranan seri sayısı ve o grubun en yakın adayı. Tabloda görünmeyen grup da tarandı; adayı diğerlerinden zayıf kaldı.'));
    nodes.push(table(['Grup', 'Taranan seri', 'En yakın aday', 'Hedef', 'Bulma: olasılık / taban', 'p (tek başına)', 'Düzeltilmiş p'],
      result.groups.map((group) => (group.best
        ? [t(group.title), String(group.series), causeName(group.best.cause),
          `${labelOf(result.target)} ${DIRECTION[group.best.target_direction]} ${t(`(${group.best.lag[0]}–${group.best.lag[1]} gün)`)}`,
          share(group.best.discovery), num(group.best.discovery.p_value), num(group.best.q_value)]
        : [t(group.title), String(group.series), t('ölçülebilen aday yok (olay sayısı 30\'un altında)'), '', '', '', '']))));
  }
  nodes.push(...reactionNodes(result, share, causeCell), ...sameDayNodes(result.same_day));
  for (const item of result.causes.filter((cause) => cause.chains)) {
    nodes.push(element('h4', 'kucuk-baslik', `${labelOf(item.cause.column)}: ${t(wayName(item.cause.column, item.cause.direction))}`));
    nodes.push(item.chains.length
      ? table(['Hüküm', 'Zincir', 'Bulma: olasılık / taban', 'Doğrulama: olasılık / taban', ''], item.chains.map((found) => {
        const d = found.discovery.direct; const c = found.confirmation.direct;
        return [badge(VERDICTS[found.verdict] ?? found.verdict, verdictKind(found.verdict)), chainText(found.spec),
          `${pct(d.p_chain, 0)} / ${pct(d.base_rate, 0)} (n=${d.n})`, `${pct(c.p_chain, 0)} / ${pct(c.base_rate, 0)} (n=${c.n})`,
          deepTrackButton(found, tracked)];
      }))
      : element('p', 'soluk-not', 'Ara adımlı zincir bulunamadı: etki doğrudan görünüyor.'));
  }
  return nodes;
}

function deepResult(result, tracked) {
  if (result.causes) return reverseNodes(result, tracked);
  if (result.ways) return result.ways.flatMap((way) => [...wayHeading(result, way), ...deepResult(way, tracked)]);
  if (result.error) return [element('p', 'soluk-not nd-uyari', `Derin arama tamamlanamadı: ${result.error}`)];
  const counts = Object.entries(result.counts).map(([verdict, count]) => `${t(VERDICTS[verdict] ?? verdict)}: ${count}`).join(' · ');
  const share = (p, base, n) => `${pct(p, 0)} / ${pct(base, 0)} (n=${n})`;
  const rows = result.chains.map((item) => {
    const kinds = [...new Set(item.tail_kinds.filter(Boolean))].map((kind) => t(TAIL_KIND[kind] ?? kind)).join(', ') || '–';
    const x = item.extreme;
    const verdict = badge(VERDICTS[item.verdict] ?? item.verdict, verdictKind(item.verdict));
    verdict.title = item.reason; // gerekçe ipucunda: tablo dar ekrana sığsın
    return [verdict, chainText(item.spec), t(item.pass),
      share(x.p_discovery, x.base_discovery, x.n_discovery), share(x.p_confirmation, x.base_confirmation, x.n_confirmation),
      x.ratio === null ? '–' : `${decimalText(x.ratio, 1)}×`, kinds, deepTrackButton(item, tracked)];
  });
  const nodes = [element('p', 'soluk-not', sentences(result.note)),
    element('p', 'soluk-not', `${result.passes.length} geçiş, ${decimalText(result.seconds, 0)} saniye. Hükümler: ${counts || '–'}`)];
  nodes.push(rows.length
    ? table(['Hüküm', 'Zincir', 'Geçiş', 'Bulma: olasılık / taban', 'Doğrulama: olasılık / taban', 'Tabanın katı', 'Büyük hareket', ''], rows)
    : element('p', 'soluk-not', 'Doğrulamaya çıkan zincir yok: bu nedenden sonra tutarlı bir yol bulunamadı.'));
  return nodes;
}

async function refreshDeep() {
  let state;
  try {
    state = await fetchCausalDeep();
  } catch (error) {
    $('nd-derin-ilerleme').textContent = error.message;
    return;
  }
  const line = $('nd-derin-ilerleme');
  if (state.running) {
    const p = state.progress;
    const way = p?.ways > 1 ? `${t(`Yön ${p.way}/${p.ways}`)} (${t(wayName(p.column, p.direction))}) · ` : '';
    line.textContent = p ? `${way}${t(`Geçiş ${p.pass}/${p.passes} (${t(p.name)}): ${p.screened} aday tarandı…`)}` : 'Derin arama başlıyor…';
    if (!deepPoll) deepPoll = setInterval(refreshDeep, 1500);
  } else {
    if (deepPoll) { clearInterval(deepPoll); deepPoll = null; }
    line.textContent = state.error ? `Derin arama tamamlanamadı: ${state.error}` : '';
    if (state.result) $('nd-derin-sonuc').replaceChildren(...deepResult(state.result, new Set(state.tracked)));
    refreshStatus();
  }
}

async function runDeep() {
  $('nd-derin-sonuc').replaceChildren();
  try {
    await startCausalDeep(reverseMode('nd-derin') ? { target: $('nd-derin-neden').value }
      : { cause: { column: $('nd-derin-neden').value, direction: $('nd-derin-yon').value } });
  } catch (error) {
    $('nd-derin-ilerleme').textContent = error.message;
    return;
  }
  await refreshDeep();
}

async function runPropose() {
  const question = $('nd-soru').value.trim();
  if (question.length < 3) { setStatus('Bir soru yaz.', 'hata'); return; }
  await run($('nd-oner'), 'Gemini zincir öneriyor, motor ölçüyor…', async () => {
    const result = await proposeCausal(question, Number($('nd-oneri-sayi').value), strong());
    $('nd-oneri-sonuc').replaceChildren(element('p', 'soluk-not', sentences(result.note)), ...proposalNodes(result));
  });
}

function proposalNodes(result) {
  const nodes = result.chains.map(resultCard);
  if (!nodes.length) nodes.push(element('p', 'soluk-not', 'Ölçülen öneri yok.'));
  if (result.rejected.length) {
    const list = element('ul', 'soluk-not nd-reddedilen');
    list.append(...result.rejected.map((item) => element('li', '', item.reason)));
    nodes.push(element('span', 'kucuk-baslik', 'Ölçülmeyen öneriler (deneme sayılmadı)'), list);
  }
  return nodes;
}

function showBudget(budget) {
  $('nd-dongu-sayac').textContent = `Bugün ${budget.used}/${budget.limit} tur`;
}

async function refreshBudget() {
  try { showBudget(await fetchCausalLoop()); } catch { /* tablo yokken sayaç boş kalır */ }
}

// Otomatik araştırma döngüsü (G-155): turlar tek tek istenir; "Durdur" sonraki turu başlatmaz.
async function runLoop() {
  const button = $('nd-dongu');
  if (looping) {
    stopLoop = true;
    button.textContent = 'Durduruluyor…';
    button.disabled = true;
    return;
  }
  const question = $('nd-soru').value.trim();
  if (question.length < 3) { setStatus('Bir soru yaz.', 'hata'); return; }
  const rounds = Number($('nd-dongu-tur').value);
  looping = true;
  stopLoop = false;
  button.textContent = 'Durdur';
  const box = $('nd-dongu-sonuc');
  box.replaceChildren();
  let failed = false;
  let done = 0;
  let limitHit = false;
  try {
    for (let index = 1; index <= rounds && !stopLoop && !limitHit; index += 1) {
      setStatus(`Otomatik araştırma: tur ${index}/${rounds} (Gemini öneriyor, motor ölçüyor)…`, 'calisiyor');
      let result;
      try {
        result = await runCausalLoopRound({
          request: question, count: Number($('nd-oneri-sayi').value), strong: strong(),
          paid_fallback: $('nd-dongu-ucretli').checked, stocks: $('nd-dongu-hisse').checked,
        });
      } catch (error) {
        setStatus(error.message, 'hata');
        failed = true;
        break;
      }
      showBudget(result.budget);
      box.append(element('span', 'kucuk-baslik nd-tur', `Tur ${index} · bugünün ${result.round}. turu`), ...proposalNodes(result));
      done = index;
      limitHit = result.budget.left === 0 && index < rounds;
    }
  } finally {
    looping = false;
    button.textContent = 'Döngüyü başlat';
    button.disabled = false;
    if (!failed) {
      if (limitHit) setStatus(`Günlük tur sınırı doldu: ${done} tur yapıldı.`, 'bilgi');
      else if (done < rounds) setStatus(`Döngü durduruldu: ${done}/${rounds} tur yapıldı.`, 'bilgi');
      else setStatus('', 'bos');
    }
    refreshBudget();
    refreshStatus();
  }
}

function causesText(move) {
  return move.known_causes.map((c) => `${t(c.kind)}: ${t(c.detail)}`).join('; ');
}

function headlineCell(move) {
  const cell = element('div');
  for (const item of move.cited) {
    const text = `[${item.source}] ${item.title}`;
    if (/^https?:\/\//i.test(item.url ?? '')) { // akıştan gelen adres: sadece http(s) bağlantı olur
      const link = element('a', '', text);
      link.href = item.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      cell.append(link, element('br'));
    } else {
      cell.append(element('span', '', text), element('br'));
    }
  }
  if (move.news_reason) cell.append(element('span', 'soluk-not', move.news_reason));
  if (!move.cited.length) cell.append(element('span', 'soluk-not', move.news_note ?? `${move.headlines.length} aday başlık`));
  return cell;
}

async function runSharp() {
  await run($('nd-sert'), 'Sert hareketler bulunuyor…', async () => {
    const result = await explainSharpMoves({
      column: $('nd-sert-sutun').value, since: $('nd-sert-bas').value || null,
      label: $('nd-sert-gemini').checked, refresh_news: $('nd-sert-haber').checked,
    });
    const counts = Object.entries(result.counts).map(([k, v]) => `${t(k)}: ${v}`).join(' · ');
    const summary = `${result.moves.length} sert gün · ${counts || 'yok'}. Bilinen nedeni olan gün oranı: sert günlerde `
      + `${pct(result.share_known, 0)}, sıradan günlerde ${pct(result.base_known, 0)}. Sosyal medya: veri yok.`;
    const rows = result.moves.map((move) => {
      const tag = badge(move.category, CATEGORY_KIND[move.category] ?? 'bilgi');
      return [move.date, pct(move.return), tag, causesText(move) || '–', headlineCell(move)];
    });
    const nodes = [element('p', 'soluk-not', summary)];
    if (result.news_info) nodes.push(element('p', 'soluk-not', result.news_info)); // G-167
    for (const note of [result.warning, result.label_error]) if (note) nodes.push(element('p', 'soluk-not nd-uyari', note));
    nodes.push(table(['Gün', 'Getiri', 'Sınıf', 'Bilinen neden', 'Haber'], rows), element('p', 'soluk-not', result.note));
    $('nd-sert-sonuc').replaceChildren(...nodes);
  });
}

const SCORE_SOURCES = new Set(['gemini', 'arama', 'hipotez']);

// G-172: ileri test sayıları zaten çekilen zincir karnesinden sayılır (sunucuda ikinci kez ölçülmez). G-205: karnedeki
// düzeltilmiş sonuçla; "zayıf" (düzeltmeden geçemeyen) tutmuyor, "erken" bekliyor sayılır, iki tablo çelişmesin.
const CARD_COUNT = { tutuyor: 'tutuyor', zayif: 'tutmuyor', tutmuyor: 'tutmuyor', erken: 'bekliyor', hata: 'hata' };
function scorecardTable(card, forwardRows) {
  const counts = {};
  for (const row of forwardRows ?? []) {
    const source = SCORE_SOURCES.has(row.source) ? row.source : 'diger';
    counts[source] ??= { tutuyor: 0, tutmuyor: 0, bekliyor: 0, hata: 0 };
    const key = CARD_COUNT[row.result];
    if (key) counts[source][key] += 1;
  }
  const forwardText = (source) => {
    if (!forwardRows) return '–';
    const c = counts[source] ?? { tutuyor: 0, tutmuyor: 0, bekliyor: 0, hata: 0 };
    return `${c.tutuyor} / ${c.tutmuyor} / ${c.bekliyor}` + (c.hata ? ` · hata ${c.hata}` : '');
  };
  const rows = card.rows.map((row) => [row.name, String(row.trials), String(row.unmeasured),
    row.pass_rate === null ? String(row.passed) : `${row.passed} (${pct(row.pass_rate)})`, String(row.supported),
    forwardText(row.source)]);
  const screened = card.rows.find((row) => row.source === 'arama')?.screened ?? 0;
  const notes = [card.comparison.text];
  if (screened) notes.push(`Tarama ayrıca ${screened} tek adımlı aday taradı: şans düzeltmesine girer ama zincir değildir, karşılaştırmada sayılmaz.`);
  if (!forwardRows) notes.push('İleri test sayıları okunamadı (veri tablosu yok).');
  const claims = card.events; // G-425: olay tahminleri zincir değildir, ayrı sayılır
  if (claims?.available && claims.claims) notes.push(`Olay tahminleri: ${claims.claims} kayıt; ileri testte tutuyor ${claims.forward.tutuyor}, tutmuyor ${claims.forward.tutmuyor}, bekliyor ${claims.forward.bekliyor}.`);
  notes.push(card.note);
  return [table(['Kaynak', 'Zincir', 'Ölçülemeyen', 'Düzeltmeden geçen', 'Destekleniyor', 'İleri test: tutuyor / tutmuyor / bekliyor'], rows),
    ...notes.map((text) => element('p', 'soluk-not', text))];
}

function forwardButton(row, tracked) {
  if (tracked.has(row.id)) return badge('İzleniyor', 'bilgi');
  const button = element('button', 'dugme', 'İleri teste ekle');
  button.type = 'button';
  button.title = 'Bu zinciri ertesi iş gününden itibaren olan olaylarla ölç (zincir karnesine girer)';
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      await addCausalForward(row.id);
      await loadRecords();
    } catch (error) {
      button.disabled = false;
      button.title = error.message;
      button.parentElement?.querySelector('.nd-ekle-hata')?.remove();
      button.after(element('span', 'soluk-not nd-ekle-hata', ` ${error.message}`));
    }
  });
  return button;
}

// G-205: geçmiş hüküm (bulma + doğrulama) ve kayıttan sonraki sonuç tek tabloda, izlenen bütün zincirlerle düzeltilmiş.
function chainCardNodes(card) {
  if (!card.rows.length) {
    return [element('p', 'soluk-not', 'İleri testte zincir yok. Gemini önerileri kendiliğinden girer; kendi zincirini Denemeler tablosundan ekle.')];
  }
  const rows = card.rows.map((row) => {
    const [text, kind] = CARD_RESULT[row.result] ?? [row.result, 'bilgi'];
    const past = row.past ? badge(VERDICTS[row.past] ?? row.past, verdictKind(row.past)) : '–';
    return [String(row.id), t(row.source ?? ''), dataSpan(row.label ?? ''), past, row.start ?? '–',
      row.days === null || row.days === undefined ? '–' : String(row.days), String(row.n ?? '–'),
      `${pct(row.p_chain)} / ${pct(row.base_rate)}`, num(row.p_value), num(row.q_value), badge(text, kind)];
  });
  return [
    element('p', 'soluk-not', sentences(card.summary.text)),
    element('p', 'soluk-not', sentences(card.past_vs_forward.text)),
    table(['#', 'Kaynak', 'Not', 'Geçmiş hüküm', 'Başlangıç', 'Gün', 'Olay', 'Yol / taban', 'p', 'Düzeltilmiş', 'İleri sonuç'], rows),
    element('p', 'soluk-not', sentences(card.note)),
  ];
}

// G-425: soru kutusunun belirgin cevapları; kayıttan sonraki olaylarla sınanır.
const CLAIM_STATUS = { tutuyor: ['Tutuyor', 'tamam'], tutmuyor: ['Tutmuyor', 'uyari'], bekliyor: ['Bekliyor', 'bilgi'], hata: ['Hata', 'uyari'] };
const CLAIM_DIRECTION = {
  yukari: 'olağandan sık yükselir', asagi: 'olağandan seyrek yükselir',
  buyuk: 'olağandan sık büyük hareket eder', kucuk: 'olağandan seyrek büyük hareket eder', // G-471: büyüklük tahmini
};

function eventForwardNodes(answer) {
  if (!answer.rows.length) {
    return [element('p', 'soluk-not', 'Henüz olay tahmini yok. Soru kutusunda belirgin çıkan cevaplar kendiliğinden buraya yazılır.')];
  }
  const rows = answer.rows.map((row) => {
    const target = dataSpan(row.label ?? row.target ?? '');
    const status = badge(...(CLAIM_STATUS[row.status] ?? CLAIM_STATUS.hata));
    if (row.status === 'hata') return [row.title ?? row.type, target, '–', '–', '–', '–', row.start ?? '–', '–', '–', status];
    // G-472: "_sonra" ölçülerinde pencere olaydan sonraki günün kapanışında başlar
    const span = String(row.measure ?? '').endsWith('_sonra') ? t(`sonraki ${row.days} gün`) : t(`${row.days} gün`);
    return [row.title, target, span, CLAIM_DIRECTION[row.direction] ?? row.direction, pct(row.claimed_p_up), pct(row.base_rate),
      row.start, row.pending ? `${row.n} (+${row.pending})` : String(row.n), row.n ? pct(row.p_up) : '–', status];
  });
  return [
    table(['Olay', 'Hedef', 'Pencere', 'Tahmin', 'Geçmiş oran', 'Olağan günler', 'Başlangıç', 'Yeni olay', 'Yeni oran', 'Durum'], rows),
    element('p', 'soluk-not', `Sadece başlangıç gününden sonraki olaylar sayılır; parantez içi penceresi henüz kapanmamış olaylardır. Tutuyor: tahmin yönünde fark şansla açıklanamıyor. Tutmuyor: ${answer.min_events} yeni olay birikti ve fark hâlâ belirgin değil. Büyük hareket tahminlerinde oranlar yükselme değil, büyük hareket sıklığıdır. "Sonraki N gün" tahminlerinde pencere olay günü ve ertesi gün bittikten sonra başlar.`),
  ];
}

// G-475: haberden zincir kipinin tahminleri; süresi dolunca gerçekleşenle karşılaştırılır.
const PREDICTION_STATUS = { tuttu: ['Tuttu', 'tamam'], 'tutmadı': ['Tutmadı', 'uyari'], bekliyor: ['Bekliyor', 'bilgi'], hata: ['Hata', 'uyari'] };

function chainPredictionNodes(answer) {
  if (!answer.rows.length) {
    return [element('p', 'soluk-not', 'Henüz zincir tahmini yok. "Zincir kur" ile kurulan her zincirin son tahmini kendiliğinden buraya yazılır.')];
  }
  const score = answer.score;
  const verdict = score.verdict === 'yetersiz' ? t(`Hüküm için en az ${answer.min} ana tahminin süresi dolmalı.`)
    : score.verdict === 'fark yok' ? t(`Fark şansla açıklanabilir (p = ${num(score.p_value)}).`)
      : t(`Fark şansla açıklanamıyor (p = ${num(score.p_value)}).`);
  const summary = element('p', 'nd-tek-cumle nd-zincir-karne');
  summary.dataset.hukum = score.verdict;
  summary.append(element('span', '', score.n
    ? `Süresi dolan ${score.n} ana tahminin ${score.hits} tanesi tuttu (${pct(score.rate, 0)}); hiçbir şey bilmeden beklenen ${num(score.expected, 1)}.`
    : 'Süresi dolan ana tahmin yok.'), ' ', element('span', '', verdict));
  const rows = answer.rows.map((row) => {
    const status = badge(...(PREDICTION_STATUS[row.status] ?? PREDICTION_STATUS.hata));
    const claim = element('span', '');
    claim.append(dataSpan(row.label ?? row.series ?? ''), ' ', element('span', '', row.direction === 'yukari' ? t(`${row.days} günde yükselir`) : t(`${row.days} günde düşer`)));
    const end = row.status === 'bekliyor' ? t(`${row.left} işlem günü kaldı`) : row.end ?? '–';
    return [dataSpan(localTime(row.made_at)), dataSpan(row.premise || (row.texts ?? [])[0] || ''), claim, row.rank === 1 ? 'Ana tahmin' : 'Alternatif',
      pct(row.benchmark ?? row.base_rate), row.start ?? '–', end, row.status === 'hata' ? '–' : pct(row.return), status];
  });
  const node = table(['Kurulma zamanı', 'Öncül', 'Tahmin', 'Sıra', 'Taban oran', 'Başlangıç', 'Bitiş', 'Gerçekleşen', 'Durum'], rows);
  node.classList.add('nd-zincir-tahmin');
  return [summary, node,
    element('p', 'soluk-not', `${score.waiting} ana tahmin süresini bekliyor. Karneye sadece her cevabın ilk zinciri (modelin en olası bulduğu) girer: ${score.alternatives} alternatif zincir ve aynı seride penceresi üst üste binen ${score.overlapping} tahmin sayılmaz.`),
    element('p', 'soluk-not', 'Ölçüm tahminden sonraki ilk iş gününün kapanışında başlar; o günden önceki hareket sayılmaz. Taban oran tahmin kurulduğu anda dondurulur: bütün geçmişin ve son beş yılın oranından yüksek olanı alınır (piyasa uzun süre tek yöne giderken hep o yönü söylemek karneyi geçmesin diye). Değişmeyen fiyat tutmadı sayılır. Tek tahminin tutması bir şey göstermez; hüküm toplamdan çıkar.'),
  ];
}

// G-470: haber aramasının bulduğu haberler (YZ çıkarımı); özet modelin tek cümlesidir, haber metni saklanmaz.
function newsLogNodes(answer) {
  if (!answer.items.length) {
    return [element('p', 'soluk-not', 'Henüz kayıtlı haber yok. Soru kutusunda "Güncel haberleri de ara" işaretliyken bulunan haberler buraya yazılır.')];
  }
  const rows = answer.items.map((item) => [dataSpan(localTime(item.found_at)), item.date, dataSpan(item.label ?? item.target ?? ''), item.title,
    dataSpan(item.summary ?? ''), dataSpan(item.source ?? ''), String(item.seen)]);
  const node = table(['Bulunma zamanı', 'Haber tarihi', 'Hedef', 'Olay', 'Özet', 'Kaynak', 'Kaç aramada'], rows);
  node.classList.add('nd-haber-kayit');
  return [node, element('p', 'soluk-not', `Toplam ${answer.searches} arama kayıtlı. Aynı hedef ${answer.hours} saat içinde yeniden sorulursa arama yapılmaz, kayıttaki sonuç kullanılır. Satırlar YZ çıkarımıdır; ölçüm değildir.`)];
}

function verdictNow(row) {
  const node = badge(VERDICTS[row.verdict_now] ?? row.verdict_now, verdictKind(row.verdict_now));
  if (row.old_clock) node.title = t('Eski ölçüm: olaydan sonraki ilk kapanışa kadarki tepki öngörü sayılmıştı. Zinciri yeniden ölç.');
  return node;
}

async function loadRecords() {
  fetchCausalEventForward().then((answer) => $('nd-olay-ileri').replaceChildren(...eventForwardNodes(answer)))
    .catch((error) => $('nd-olay-ileri').replaceChildren(element('p', 'soluk-not', error.message)));
  fetchCausalChainPredictions().then((answer) => $('nd-zincir-tahmin').replaceChildren(...chainPredictionNodes(answer)))
    .catch((error) => $('nd-zincir-tahmin').replaceChildren(element('p', 'soluk-not', error.message)));
  fetchCausalNewsLog().then((answer) => $('nd-haber-kayit').replaceChildren(...newsLogNodes(answer)))
    .catch((error) => $('nd-haber-kayit').replaceChildren(element('p', 'soluk-not', error.message)));
  const [card, trials, chains] = await Promise.allSettled([fetchCausalScorecard(), fetchCausalTrials(), fetchCausalChainCard()]);
  if (trials.status === 'fulfilled') {
    const tracked = new Set(trials.value.tracked ?? []);
    $('nd-denemeler').replaceChildren(
      element('p', 'soluk-not', 'Her sonuç kendi ailesinin deneme sayısına göre düzeltilir (taranan adaylar dahil). Aileye yeni deneme eklendikçe eski sonuçların eşiği de yükselir.'),
      table(['#', 'Kaynak', 'Zincir', 'Hüküm (bugün)', 'Not', 'Ailedeki deneme', 'Ayrım', 'Doğrulama olayı', 'Bulma p', 'Düzeltilmiş', 'İleri test'], trials.value.rows.map((row) => [
        String(row.id), t(row.source), row.cause && row.target ? `${labelOf(row.cause)} → ${labelOf(row.target)}` : '–',
        verdictNow(row), // G-1534: zincirin yanında
        dataSpan(row.label ?? ''), Number(row.family).toLocaleString(locale()), periodText([row.split, null]).slice(0, -1),
        row.n_confirmation === null || row.n_confirmation === undefined ? '–' : String(row.n_confirmation), num(row.p_discovery), num(row.q_value),
        forwardButton(row, tracked)])));
  } else {
    $('nd-denemeler').replaceChildren(element('p', 'soluk-not', trials.reason.message));
  }
  if (chains.status === 'fulfilled') {
    $('nd-ileri').replaceChildren(...chainCardNodes(chains.value));
  } else {
    $('nd-ileri').replaceChildren(element('p', 'soluk-not', chains.reason.message));
  }
  if (card.status === 'fulfilled') {
    const rows = chains.status === 'fulfilled' ? chains.value.rows : null;
    $('nd-karne').replaceChildren(...scorecardTable(card.value, rows));
  } else {
    $('nd-karne').replaceChildren(element('p', 'soluk-not', card.reason.message));
  }
}

// --- ortak neden kontrolü (G-173) ---------------------------------------------------------------------------------

const CONFOUND = { 'ilişki sürüyor': ['İlişki sürüyor', 'tamam'], 'ortak neden olabilir': ['Ortak neden olabilir', 'uyari'],
  yetersiz: ['Yetersiz olay', 'bilgi'], 'zincir anlamlı değil': ['Zincir bu dönemde anlamlı değil', 'bilgi'],
  'aday yok': ['Aday yok', 'bilgi'], belirsiz: ['Belirsiz', 'bilgi'] };

function confoundPart(title, part) {
  const [text, kind] = CONFOUND[part.verdict] ?? [part.verdict, 'bilgi'];
  const o = part.original;
  const nodes = [element('span', 'kucuk-baslik', title), badge(text, kind),
    element('p', 'soluk-not', `Bütün olaylar: ${o.n} olay, yol ${pct(o.p_chain)}, taban ${pct(o.base_rate)}, p ${num(o.p_analytic)}. `
      + `Fark temiz olaylarda en az yarı kalırsa ilişki sürüyor; yarıdan çok düşer ve adaylı olaylarda yol anlamlı sıksa `
      + `(Fisher, eşik ${num(part.alpha_each)}, Bonferroni) ortak neden olabilir.`)];
  const row = (name, reason, r) => [name, reason ?? '', pct(r.share, 0), String(r.n), pct(r.p_chain),
    `${pct(r.tainted_p_chain)} (${r.tainted_n})`, pct(r.base_rate), r.kept === null ? '–' : pct(r.kept, 0), num(r.p_fisher),
    badge((CONFOUND[r.verdict] ?? [r.verdict])[0], (CONFOUND[r.verdict] ?? [0, 'bilgi'])[1])];
  const rows = part.confounders.map((r) => row(labelOf(r.column), r.reason, r));
  if (part.all_removed) rows.push(row('Hepsi birlikte (ayrıca)', '', part.all_removed));
  if (rows.length) {
    nodes.push(table(['Aday', 'Gerekçe', 'Adaylı olay', 'Temiz olay', 'Yol (temiz)', 'Yol (adaylı)', 'Taban',
      'Kalan fark', 'Fisher p', 'Hüküm'], rows));
  }
  if (part.skipped?.length) nodes.push(element('p', 'soluk-not', `Ölçülmeyen fazla aday: ${part.skipped.map(labelOf).join(', ')}`));
  return nodes;
}

async function checkConfounders() {
  await run($('nd-ortak'), 'Ortak neden adayları çıkarılıp zincir yeniden ölçülüyor…', async () => {
    const result = await checkCausalConfounders({ spec: currentSpec(), mechanism: $('nd-etiket').value || null,
      gemini: $('nd-ortak-gemini').checked, strong: strong() });
    const box = element('div', 'nd-kart');
    box.dataset.durum = result.discovery.verdict;
    box.append(...confoundPart(`${periodText(result.discovery.period)} (bulma)`, result.discovery),
      ...confoundPart(`${periodText(result.confirmation.period)} (doğrulama)`, result.confirmation));
    if (result.rejected?.length) {
      box.append(element('p', 'soluk-not', `Gemini'nin reddedilen önerileri: ${result.rejected.map((r) => t(r.reason)).join('; ')}`));
    }
    box.append(element('p', 'soluk-not', result.note));
    $('nd-ortak-sonuc').replaceChildren(box);
  });
}

// --- tablo durumu --------------------------------------------------------------------------------------------------

function describe(status) {
  if (status.building) {
    const phase = status.phase === 'okunuyor' ? `okunuyor ${status.done}/${status.total}` : status.phase ?? '';
    return `Veri hazırlanıyor: ${phase}…`;
  }
  if (!status.ready) return 'Veri tablosu yok: "Veriyi hazırla"ya bas (ilk sefer birkaç dakika).';
  const failed = status.failed?.length ? ` · okunamayan ${status.failed.length} sembol` : '';
  return `Veri: ${status.first_date} – ${status.last_date} · ${status.sectors} sektör · ${status.trials} deneme${failed}`;
}

// Seçim kutuları: tablo yokken boştur, kapalı tutulur (G-397).
const COLUMN_SELECTS = '#nedensellik select.nd-sutun, #nd-ara-neden, #nd-sert-sutun, #nd-derin-neden';

/** Tablo yoksa listelerin neden boş olduğunu ve ilerlemeyi büyük kutuda gösterir (G-397). Eski tablo dururken yeniden
 * kuruluyorsa listeler doludur, ilerleme üst satırda yazar (G-1495). */
function showNotReady(status) {
  const waiting = !status.ready || status.building;
  $('nd-hazir-degil').hidden = Boolean(status.ready);
  $('nd-hazirla-buyuk').disabled = Boolean(status.building);
  $('nd-hazirla-buyuk').textContent = status.ready ? 'Veriyi güncelle' : 'Veriyi hazırla';
  let note = 'İlk sefer birkaç dakika sürer.';
  if (status.building) note = describe(status);
  else if (status.error) note = `Veri hazırlanamadı: ${status.error}`;
  $('nd-hazir-ilerleme').textContent = note;
  for (const select of document.querySelectorAll(COLUMN_SELECTS)) select.disabled = waiting && !select.options.length;
}

const REBUILD_TEXT = 'Veri tablosu programın eski bir sürümüyle kurulmuş: sonradan eklenen seriler (savaş ve siyaset haberleri gibi) içinde yok. Tablo şimdi kendiliğinden yeniden kuruluyor (birkaç dakika).';
let rebuildNote = false; // duran "yeniden kuruluyor" yazısı; kurulum bitince değişir (G-1495)

async function refreshStatus() {
  let status;
  try {
    status = await fetchCausalStatus();
  } catch (error) {
    $('nd-veri').textContent = error.message;
    return null;
  }
  $('nd-veri').textContent = describe(status);
  showNotReady(status);
  $('nd-hazirla').disabled = Boolean(status.building);
  $('nd-hazirla').textContent = status.ready ? 'Veriyi güncelle' : 'Veriyi hazırla';
  // Kurulum hatası bir kez gösterilir; sonraki işlerin kendi mesajını ezmez.
  if (status.error && !status.building && status.error !== reportedError) {
    reportedError = status.error;
    setStatus(`Veri hazırlanamadı: ${status.error}`, 'hata');
  }
  if (status.ready && status.built_at !== lastBuiltAt) {
    lastBuiltAt = status.built_at; // ilk kez hazır ya da yeniden kuruldu: sütun listesi yenilenir
    await loadColumns();
  }
  if (rebuildNote && status.ready && !status.building && !status.outdated) {
    if ([REBUILD_TEXT, t(REBUILD_TEXT)].includes($('nd-durum').textContent)) setStatus('Veri tablosu yeniden kuruldu.', 'tamam'); // başka işin yazısını ezmez
    rebuildNote = false;
  }
  // Eski sürümle kurulmuş tablo (G-746): yeni seriler içinde yok; sayfa bir kez kendisi yeniden kurar.
  if (status.outdated && !status.building && !status.error && !rebuiltOutdated) {
    rebuiltOutdated = true;
    setStatus(REBUILD_TEXT, 'bilgi');
    rebuildNote = true;
    try {
      await buildCausalTable();
      return refreshStatus();
    } catch (error) {
      setStatus(error.message, 'hata');
    }
  }
  for (const id of ['nd-tek-sor', 'nd-tek-zincir', 'nd-kisim-goster', 'nd-test', 'nd-derin', 'nd-oto', 'nd-sor', 'nd-ara', 'nd-oner', 'nd-sert', 'nd-degisim', 'nd-ters', 'nd-ortak', ...(looping ? [] : ['nd-dongu'])]) $(id).disabled = !status.ready || status.building;
  if (status.building && !poll) {
    poll = setInterval(async () => {
      const next = await refreshStatus();
      if (next && !next.building) {
        clearInterval(poll);
        poll = null;
      }
    }, 1500);
  }
  return status;
}

async function build() {
  try {
    await buildCausalTable();
  } catch (error) {
    setStatus(error.message, 'hata');
  }
  await refreshStatus();
}

/** Eski bölümlerin sekmeleri "Diğer bölümler" altında (G-424, adı G-480): kapalıyken sadece "Soru" görünür. */
function showOldTabs(open) {
  for (const button of document.querySelectorAll('#nedensellik .nd-eski')) button.hidden = !open;
  $('nd-eski-ac').setAttribute('aria-expanded', String(open));
  $('nd-eski-ac').textContent = open ? 'Diğer bölümler ▴' : 'Diğer bölümler ▾';
  try { localStorage.setItem(OLD_TABS_KEY, open ? '1' : '0'); } catch { /* saklama kapalı */ }
  // Kapanırken eski bir bölüm açıksa sekmesi görünmez kalırdı: soruya dönülür.
  if (!open && document.querySelector('#nedensellik .nd-eski.secili')) selectSection('soru');
}

/** Hisse görünümündeki "Zincir ara" (G-424): Diğer bölümler → Zincir'i bu neden ve hedefle doldurur; aramayı kullanıcı başlatır. */
async function openChain(cause, target) {
  showOldTabs(true);
  selectSection('zincir');
  if (![...$('nd-hedef').options].some((o) => o.value === target) && !$('nd-hisseler').checked) {
    $('nd-hisseler').checked = true;
    await loadColumns();
  }
  setColumn($('nd-neden'), cause.column);
  setWay(cause.direction);
  if ([...$('nd-hedef').options].some((o) => o.value === target)) $('nd-hedef').value = target;
  setStatus('Neden ve hedef dolduruldu: "En iyi zinciri bul" ile ara adımlı zincir aranır.', 'tamam');
}

function selectSection(name) {
  for (const button of document.querySelectorAll('#nedensellik .alt-sekme[data-bolum]')) {
    button.classList.toggle('secili', button.dataset.bolum === name);
  }
  for (const part of document.querySelectorAll('#nedensellik .nd-bolum')) part.hidden = part.dataset.bolum !== name;
  $('nd-eski-not').hidden = name === 'soru'; // zincir araçlarının açıklaması soru kutusunda gösterilmez (G-424)
  if (name === 'kayit') loadRecords();
  if (name === 'derin') refreshDeep();
  if (name === 'gemini') refreshBudget();
}

export function setupCausalPage() {
  // G-473: uzun seri listelerinde aşağı kaydırmak yerine yazarak aranır (adım satırları eklenirken kendi kutusunu alır)
  for (const select of document.querySelectorAll(`${COLUMN_SELECTS}, #nd-tek-hedef, #nd-kisim-hisse, #nd-kisim-olay`)) searchable(select);
  $('nd-geri').addEventListener('click', () => showPage(null));
  $('nd-hazirla').addEventListener('click', build);
  $('nd-hazirla-buyuk').addEventListener('click', build);
  $('nd-adim-ekle').addEventListener('click', addStep);
  $('nd-test').addEventListener('click', testChain);
  $('nd-degisim').addEventListener('click', compareRelation);
  $('nd-ters').addEventListener('click', findContrary);
  $('nd-ortak').addEventListener('click', checkConfounders);
  $('nd-ara').addEventListener('click', runSearch);
  $('nd-oner').addEventListener('click', runPropose);
  $('nd-sor').addEventListener('click', askQuestion);
  $('nd-oto').addEventListener('click', runAuto);
  $('nd-derin').addEventListener('click', runDeep);
  try { openAdvanced(localStorage.getItem(ADVANCED_KEY) === '1'); } catch { /* saklama kapalı */ }
  $('nd-gelismis').addEventListener('toggle', () => {
    try { localStorage.setItem(ADVANCED_KEY, $('nd-gelismis').open ? '1' : '0'); } catch { /* saklama kapalı */ }
  });
  $('nd-dongu').addEventListener('click', runLoop);
  $('nd-neden').addEventListener('change', () => { $('nd-neden').dataset.quantile = ''; $('nd-neden').dataset.window = ''; });
  for (const [causeId, wayId] of WAY_PAIRS) $(causeId).addEventListener('change', () => syncWay(causeId, wayId));
  $('nd-sor-metin').addEventListener('keydown', (event) => { if (event.key === 'Enter') askQuestion(); });
  try { $('nd-guclu').checked = localStorage.getItem(STRONG_KEY) === '1'; } catch { /* saklama kapalı */ }
  $('nd-guclu').addEventListener('change', () => {
    try { localStorage.setItem(STRONG_KEY, $('nd-guclu').checked ? '1' : '0'); } catch { /* saklama kapalı */ }
  });
  setupSplit();
  for (const prefix of ['nd-derin', 'nd-ara']) $(`${prefix}-kip`).addEventListener('change', () => syncMode(prefix));
  $('nd-sert').addEventListener('click', runSharp);
  $('nd-hisseler').addEventListener('change', loadColumns);
  for (const button of document.querySelectorAll('#nedensellik .alt-sekme[data-bolum]')) {
    button.addEventListener('click', () => selectSection(button.dataset.bolum));
  }
  let oldTabs = false;
  try { oldTabs = localStorage.getItem(OLD_TABS_KEY) === '1'; } catch { /* saklama kapalı */ }
  showOldTabs(oldTabs);
  $('nd-eski-ac').addEventListener('click', () => showOldTabs($('nd-eski-ac').getAttribute('aria-expanded') !== 'true'));
  setupAsk({ run, badge, table, dataSpan, pct, num, strong, setStatus, openChain });
  bindPageButton('nedensellik', () => refreshStatus());
}
