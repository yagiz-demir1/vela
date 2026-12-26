// Strateji karşılaştırması (G-131): seçilen stratejiler aynı listede sırayla toplu test edilir (POST
// /api/strategy/batch; her biri Geçmiş'e yazılır, her strateji × sembol bir deneme sayılır). Sonuç strateji × sembol
// tablosudur: hücre = stratejinin Sharpe'ı − al-tut Sharpe'ı. Eski Streamlit karşılaştırma sayfasının karşılığı.
// 07.12 (istek): aynı pencere strateji panelindeki "Karşılaştır…" ile seçili sembolde de açılır
// (POST /api/strategy/compare): stratejiler ve al-tut aynı dönemde, aynı maliyet, varsayım ve risk kurallarıyla yan
// yana; al-tut'un Sharpe'ını geçemeyen strateji elenir. Tablo Sonuç sekmesinde, eğriler aynı grafikte.

import {
  fetchSavedStrategies, fetchSavedStrategy, fetchStrategyTemplates, fetchRefusal, postStrategyBatch, postStrategyCompare,
} from './api.js';
import { decimal, isoDay, percent, tone } from './format.js';
import { HOURLY_BARS, barLabel, barsLabel } from './bar-line.js';
import { $, card, element, setBoxStatus, resultNote } from './dom.js';
import { getAssumptions, assumptionsLabel } from './assumptions.js';
import { getRisk, riskLabel } from './risk.js';
import { PROFIT_FACTOR_HINT, SORTINO_HINT, WORST_BEST_HINT, WORST_BEST_LABEL, profitFactorText } from './trade-measures.js';
import { comparisonTable } from './compare-table.js';

const MAX_STRATEGIES = 8;
const PERIOD_NAMES = { gelistirme: 'Geliştirme', final: 'Final' };
const NOTES = {
  toplu: [
    'Seçilen her strateji Toplu test listesinde ayrı ayrı test edilir.',
    'Hücre: stratejinin Sharpe\'ı eksi al-tut Sharpe\'ı.',
    'Geliştirme dönemi; her strateji × sembol bir deneme sayılır.',
    'Aynı varsayım, maliyet ve risk kuralları; portföy özeti Geçmiş\'e yazılır.',
  ],
  tek: [
    'Seçilen stratejiler grafikteki sembolde al-tut ile yan yana test edilir.',
    'Al-tut\'un Sharpe\'ını geçemeyen elenir.',
    'Aynı dönem, maliyet, varsayım ve risk kuralları.',
    'Her strateji bir deneme sayılır ve Geçmiş\'e yazılır.',
  ],
};
const compare = {
  getCode: () => '', getCost: () => 10, onOpenSymbol: () => {}, getSymbol: () => '', getPeriod: () => 'gelistirme',
  showComparison: () => {}, running: false, mode: 'toplu',
};

function setStatus(text, kind) {
  setBoxStatus('toplu-durum', text, kind);
}

function option(value, label, checked = false) {
  const row = element('label');
  const box = element('input');
  box.type = 'checkbox';
  box.value = value;
  box.checked = checked;
  row.append(box, document.createTextNode(label));
  return row;
}

async function openDialog(mode) {
  compare.mode = mode;
  const notes = element('ul', 'aciklama');
  notes.append(...NOTES[mode].map((note) => element('li', '', note)));
  $('karsilastir-not').replaceChildren(notes);
  const error = $('karsilastir-hata');
  error.textContent = '';
  let templates = [];
  let saved = [];
  try {
    [templates, saved] = await Promise.all([fetchStrategyTemplates(), fetchSavedStrategies()]);
  } catch (problem) {
    error.textContent = `Stratejiler okunamadı: ${problem.message}`;
  }
  const items = [option('editor', 'Editördeki kod', true)];
  items.push(element('div', 'grup-basligi', 'Hazır stratejiler'));
  items.push(...templates.map((item, index) => option(`hazir:${item.key}`, item.title, index < 2)));
  if (saved.length) {
    items.push(element('div', 'grup-basligi', 'Kayıtlı stratejilerim'));
    items.push(...saved.map((item) => option(`kayitli:${item.file}`, item.name)));
  }
  compare.templates = templates;
  $('karsilastir-secenekleri').replaceChildren(...items);
  $('karsilastir-penceresi').showModal();
}

async function codeFor(value) {
  if (value === 'editor') return compare.getCode();
  if (value.startsWith('hazir:')) return compare.templates.find((item) => `hazir:${item.key}` === value).code;
  return (await fetchSavedStrategy(value.slice('kayitli:'.length))).code;
}

function renderMatrix(universe, results) {
  const table = $('karsilastirma-matrisi');
  const head = element('tr');
  head.append(element('th', '', 'Sembol'), element('th', '', 'Ad'));
  for (const result of results) {
    const th = element('th', '', result.name);
    const params = Object.entries(result.params ?? {}).map(([key, value]) => `${key}=${value}`).join(', ');
    if (params) th.append(element('span', 'alt-satir', params)); // aynı adlı iki strateji ayırt edilsin
    th.append(element('span', 'alt-satir', `al-tut'tan iyi ${result.summary.beat}/${result.summary.tested}`));
    head.append(th);
  }
  const thead = element('thead');
  thead.append(head);
  // Satırlar: listenin bütün sembolleri (bir stratejide hata veren sembol o hücrede "–").
  const symbols = new Map();
  for (const result of results) for (const row of result.rows) if (!symbols.has(row.symbol)) symbols.set(row.symbol, row.name);
  const tbody = element('tbody');
  for (const [symbol, name] of symbols) {
    const tr = element('tr');
    tr.dataset.sembol = symbol;
    tr.title = `${symbol} grafiğini aç`;
    tr.addEventListener('click', () => compare.onOpenSymbol(symbol));
    tr.append(element('td', '', symbol), element('td', '', name));
    const diffs = results.map((result) => {
      const row = result.rows.find((item) => item.symbol === symbol);
      return row && row.sharpe !== null && row.bench_sharpe !== null ? { row, diff: row.sharpe - row.bench_sharpe } : { row };
    });
    const best = Math.max(...diffs.map((item) => item.diff ?? -Infinity));
    for (const item of diffs) {
      const cell = element('td', item.diff === undefined ? '' : tone(item.diff), item.diff === undefined ? '–' : decimal(item.diff, true));
      if (item.diff !== undefined && item.diff === best && results.length > 1) cell.classList.add('en-iyi');
      if (item.row) cell.title = `Getiri ${percent(item.row.total_return, true)} (al-tut ${percent(item.row.bench_total_return, true)}), Sharpe ${decimal(item.row.sharpe)}, `
        + `Sortino ${decimal(item.row.sortino)}, kâr faktörü ${profitFactorText(item.row.profit_factor, item.row.hit_rate)}`;
      tr.append(cell);
    }
    tbody.append(tr);
  }
  table.replaceChildren(thead, tbody);
  table.hidden = false;
  $('toplu-tablosu').hidden = true;
  const first = results[0];
  $('toplu-baslik').textContent = `Karşılaştırma · ${universe} · Geliştirme dönemi ${isoDay(first.start)} – ${isoDay(first.end)} · `
    + `${compare.getCost()} bps · ${assumptionsLabel(first.assumptions)} · ${barsLabel(results.map((result) => result.timeframe))}`;
  $('toplu-ozet').replaceChildren(...results.map((result) => card(result.name,
    `${result.summary.beat}/${result.summary.tested} · ${percent(result.summary.portfolio.total_return, true)}`,
    tone(result.summary.portfolio.total_return))));
  const last = results[results.length - 1];
  $('toplu-notlar').replaceChildren(
    element('p', 'not', 'Hücre: stratejinin Sharpe\'ı eksi al-tut (artı: daha iyi); altı çizili: en iyisi. '
      + 'Kartlar: geçtiği sembol sayısı ve portföy getirisi.'),
    element('p', 'not', `Her stratejinin portföy özeti Geçmiş sayfasına yazıldı. Final dönemi (${isoDay(last.cutoff)} ve sonrası) `
      + `kullanılmadı. Ekrandan yapılan geliştirme denemesi: ${last.trials ?? '?'}; deneme arttıkça şans eseri iyi sonuç bulma olasılığı artar.`),
    ...(results.some((result) => result.lookahead)
      ? [element('p', 'uyari-kutusu ciddi', 'Uyarı: en az bir strateji gelecekteki veriye bakıyor; onun sonuçları geçersizdir.')] : []),
  );
}

// --- Seçili sembolde karşılaştırma (07.12) ---------------------------------------

function setSingleStatus(text, kind) {
  setBoxStatus('strateji-durum', text, kind);
}

function renderSingle(result) {
  const table = $('strateji-metrikler');
  const { columns, rows } = comparisonTable(result);
  const caption = element('caption', 'toplu-baslik', `Karşılaştırma · ${result.symbol} · ${PERIOD_NAMES[result.period]} `
    + `dönemi ${isoDay(result.start)} – ${isoDay(result.end)} · ${result.cost_bps} bps · ${assumptionsLabel(result.assumptions)}`
    + (result.rows.some((row) => row.risk) ? ` · ${riskLabel(result.rows.find((row) => row.risk).risk.settings)}` : ''));
  const head = element('thead');
  const headRow = element('tr');
  const titles = { Reel: 'Enflasyondan arındırılmış getiri', Düşüş: 'En büyük düşüş',
    Sortino: SORTINO_HINT, 'Kâr faktörü': PROFIT_FACTOR_HINT, [WORST_BEST_LABEL]: WORST_BEST_HINT,
    p: 'Al-tut\'a göre Sharpe farkının p değeri: 0,05\'ten küçükse fark şanstan ayırt edilebiliyor' };
  for (const column of columns) {
    const th = element('th', '', column);
    if (titles[column]) th.title = titles[column];
    headRow.append(th);
  }
  head.append(headRow);
  const body = element('tbody');
  for (const row of rows) {
    const tr = element('tr', `karsilastirma-${row.kind} sonuc-${row.verdict}`);
    if (row.title) tr.title = row.title;
    row.cells.forEach((text, index) => {
      const className = index === 2 ? tone(row.tone) : '';
      tr.append(element('td', className, text));
    });
    if (row.bar && row.bar !== '1d') tr.cells[0].append(' ', element('span', 'soluk-not', barLabel(row.bar))); // G-1774
    if (!row.title) tr.cells[0].title = row.cells[0]; // dar pencerede kısalan ad ve parametreler
    body.append(tr);
  }
  table.replaceChildren(caption, head, body);

  const tested = result.rows.filter((row) => !row.error).length;
  const summary = $('strateji-ozet');
  summary.replaceChildren(element('div', 'baslik', caption.textContent));
  const cards = element('div', 'kartlar');
  cards.append(
    card('Al-tut\'u geçen', `${result.passed}/${tested}`, result.passed > 0 ? 'yukari' : 'asagi'),
    card('Al-tut getirisi', percent(result.benchmark.total_return, true), tone(result.benchmark.total_return)),
    card('Al-tut Sharpe', decimal(result.benchmark.sharpe)),
  );
  summary.append(cards);
  const notes = $('strateji-notlar');
  notes.replaceChildren(
    element('p', 'not', 'Sharpe\'ı al-tut\'tan büyükse "Geçti", değilse "Elendi". Geçmek yetmez: p 0,05\'ten '
      + 'büyükse fark şans olabilir.'),
    ...result.notes.map(resultNote),
    element('p', 'uyari-kutusu', `Bu dönemde ekrandan ${result.trials ?? '?'} deneme yapıldı. Ne kadar çok strateji denenirse `
      + 'en iyi görünenin şans olma ihtimali o kadar artar.'),
  );
  if (result.rows.some((row) => row.verdict === 'gecersiz')) {
    notes.append(element('p', 'uyari-kutusu ciddi', 'Uyarı: en az bir strateji gelecekteki veriye bakıyor; onun sonucu geçersizdir.'));
  }
  if (result.cutoff && result.period === 'gelistirme') {
    notes.append(element('p', 'not', `Final dönemi (${isoDay(result.cutoff)} ve sonrası) bu karşılaştırmaya dahil değil.`));
  }
  if (result.warning) notes.append(element('p', 'not', result.warning));
}

async function runSingle(values) {
  const symbol = compare.getSymbol();
  const button = $('strateji-karsilastir');
  compare.running = true;
  button.disabled = true;
  setSingleStatus(`${symbol}: ${values.length} strateji test ediliyor…`, 'calisiyor');
  try {
    const strategies = [];
    for (const value of values) strategies.push({ code: await codeFor(value) });
    const result = await postStrategyCompare({
      symbol, strategies, period: compare.getPeriod(), cost_bps: compare.getCost(), assumptions: getAssumptions(),
      risk: getRisk(),
    });
    renderSingle(result);
    compare.showComparison(result);
    setSingleStatus(`${values.length} strateji karşılaştırıldı: ${result.passed} tanesi al-tut'u geçti.`, 'tamam');
  } catch (problem) {
    setSingleStatus(`Karşılaştırılamadı: ${problem.message}`, 'hata');
  } finally {
    compare.running = false;
    button.disabled = false;
  }
}

async function run(event) {
  event.preventDefault();
  if (compare.running) return;
  const values = [...$('karsilastir-secenekleri').querySelectorAll('input:checked')].map((box) => box.value);
  const error = $('karsilastir-hata');
  if (values.length < 2) {
    error.textContent = 'En az iki strateji seç.';
    return;
  }
  if (values.length > MAX_STRATEGIES) {
    error.textContent = `En çok ${MAX_STRATEGIES} strateji seçilebilir.`;
    return;
  }
  if (compare.mode === 'tek') {
    $('karsilastir-penceresi').close();
    await runSingle(values);
    return;
  }
  const universe = $('toplu-evren').value;
  if (!universe) {
    error.textContent = 'Önce Toplu test sekmesinde bir liste seç.';
    return;
  }
  // G-1700: ölçülemeyen strateji yarıda değil, hiçbiri test edilmeden söylenir.
  const codes = [];
  try {
    for (const value of values) {
      const code = await codeFor(value);
      const refused = await fetchRefusal(code, 'toplu', getRisk());
      if (refused !== null) throw new Error(refused);
      codes.push(code);
    }
  } catch (problem) {
    error.textContent = `${codes.length + 1}. strateji: ${problem.message}`;
    return;
  }
  if (compare.running) return;
  $('karsilastir-penceresi').close();
  compare.running = true;
  const buttons = [$('toplu-karsilastir'), $('toplu-test-et')];
  for (const button of buttons) button.disabled = true;
  const results = [];
  try {
    for (const [index, code] of codes.entries()) {
      setStatus(`${index + 1}/${values.length}: ${universe} listesinde test ediliyor…`, 'calisiyor');
      results.push(await postStrategyBatch(code, universe, compare.getCost(), getAssumptions(), getRisk()));
    }
    renderMatrix(universe, results);
    setStatus(`${results.length} strateji karşılaştırıldı.`, 'tamam');
  } catch (problem) {
    if (results.length >= 2) renderMatrix(universe, results);
    setStatus(`${results.length + 1}. strateji test edilemedi: ${problem.message}`, 'hata');
  } finally {
    compare.running = false;
    for (const button of buttons) button.disabled = false;
  }
}

export function setupStrategyCompare({ getCode, getCost, onOpenSymbol, getSymbol, getPeriod, showComparison }) {
  Object.assign(compare, { getCode, getCost, onOpenSymbol, getSymbol, getPeriod, showComparison });
  $('toplu-karsilastir').addEventListener('click', () => openDialog('toplu'));
  $('strateji-karsilastir').addEventListener('click', () => {
    if (HOURLY_BARS.includes($('strateji-mum').value)) setSingleStatus('Karşılaştırma saatlik mumla çalışmaz; Test ayarlarında mumu Günlük ya da Haftalık seç.', 'hata');
    else openDialog('tek');
  });
  $('karsilastir-formu').addEventListener('submit', run);
  $('karsilastir-iptal').addEventListener('click', () => $('karsilastir-penceresi').close());
}
