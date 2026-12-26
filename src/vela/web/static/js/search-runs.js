// G-1595: bir parametre aramasının denemeleri. Sonuç geçmişinde arama tek satırdır (en iyisi); satırın ayrıntısında bütün
// denemeler buradaki tabloyla listelenir. Kayıtlar kopyalanmaz: aramanın kendi adayları gösterilir, deneme sayısı değişmez.
import { element } from './dom.js';
import { beats, decimal, percent, tone } from './format.js';

const FIRST_ROWS = 50; // önce en iyi bu kadar satır; gerisi düğmeyle
const MIN_NOTES = 5; // daha az değerde "# 1 …, # 2 …" yorumları kodun adımları da olabilir
const DECISION_CLASSES = {
  'final testine hazır': 'hazir', 'geleceğe bakıyor': 'ciddi', 'zayıf': 'zayif', hata: 'hata', 'ölçülüyor': 'zayif', 'ölçülemedi': 'zayif',
};
const capital = (text) => text.charAt(0).toLocaleUpperCase('tr-TR') + text.slice(1);

/** Denemelerde değişen sayı parametrelerinin adları (hatalı denemede de kodundan okunur). */
export function changingParams(runs) {
  const values = runs.map((run) => run.code_params ?? {});
  return Object.keys(values[0] ?? {}).filter((name) => new Set(values.map((value) => value[name])).size > 1);
}

/** En iyi Sharpe üstte. G-844: 3'ten az işlemli deneme (nakit faiziyle yüksek Sharpe gösterebilir) işlemlilerin
 * altında, sonuç vermeyen en sonda. */
export function orderRuns(runs) {
  const rank = (run) => (run.result ? (run.few_trades ? 1 : 0) : 2);
  return [...runs].sort((a, b) => rank(a) - rank(b)
    || (b.result?.metrics.sharpe ?? -Infinity) - (a.result?.metrics.sharpe ?? -Infinity));
}

export const runLabel = (run, names) => names.map((name) => `${name} = ${run.code_params?.[name] ?? '–'}`).join(', ');

/** Tek sayının ayrı fikirleri seçtiği kodda (fikir = 8) her değerin yanındaki "# 8 Yılbaşı haftası" açıklaması.
 * Yalnız liste öğesinin satır sonundaki açıklama sayılır (öğe virgülle biter, sonuncusu bitmeyebilir); kodun "# 1. adım"
 * yorumları sayılmaz. Bir değerin açıklaması yoksa ya da birden çoksa hiçbiri kullanılmaz: yanlış ad yerine sayı kalır. */
export function valueNotes(code, values) {
  const wanted = new Set(values);
  const notes = new Map();
  if (wanted.size < MIN_NOTES) return notes;
  let listEnded = false;
  for (const line of code.split('\n')) {
    const [, item, number, text] = /^(.*?)#\s*(\d+)[\s.:)]+(\S.*)$/.exec(line) ?? [];
    if (!text || !wanted.has(Number(number))) continue;
    if (listEnded || !item.trim() || notes.has(Number(number))) return new Map();
    listEnded = !item.trimEnd().endsWith(',');
    notes.set(Number(number), text.trim());
  }
  return notes.size === wanted.size ? notes : new Map();
}

export function decisionCell(run) {
  if (!run.result) {
    const failed = element('td', 'karar hata', 'Hata');
    if (run.error) failed.title = run.error;
    return failed;
  }
  if (!run.few_trades) return element('td', `karar ${DECISION_CLASSES[run.decision] ?? ''}`, capital(run.decision));
  const { trades } = run.result.metrics;
  const few = element('td', 'karar zayif', trades ? `Çok az işlem (${trades})` : 'İşlem yok');
  few.title = "3'ten az işlem: Sharpe'ı anlamlı değil (para nakitte faiz kazanmış olabilir); en iyi sayılmaz";
  return few;
}

export function reportButton(onClick) {
  const button = element('button', 'dugme kucuk-dugme', 'Raporu aç');
  button.type = 'button';
  button.title = 'Geriye dönük testte bu kombinasyonun raporunu aç: kaydet, final ve çapraz test oradan';
  button.addEventListener('click', onClick);
  return button;
}

function runRow(run, names, notes, open) {
  const row = element('tr');
  row.dataset.aday = String(run.id);
  const name = element('td', 'deneme-adi');
  name.translate = false; // parametre adı ve fikrin açıklaması veridir
  const note = notes.get(run.code_params?.[names[0]]);
  if (note) name.append(element('span', '', note), ' ');
  name.append(element('span', note ? 'soluk-not' : '', runLabel(run, names)));
  const { metrics = {}, benchmark = {} } = run.result ?? {};
  const action = element('td');
  action.append(reportButton(() => open(run.id)));
  row.append(name,
    element('td', tone(metrics.total_return), percent(metrics.total_return, true)),
    element('td', tone(benchmark.total_return), percent(benchmark.total_return, true)),
    element('td', beats(metrics.sharpe, benchmark.sharpe) ? 'iyi' : '', decimal(metrics.sharpe)),
    element('td', '', decimal(benchmark.sharpe)),
    element('td', '', String(metrics.trades ?? '–')),
    decisionCell(run), action);
  return row;
}

/** Aramanın bütün denemeleri; `makeTable` ve `makeSection` raporun ortak kurucuları, `open(aday)` raporu açar. */
export function runsSection(runs, { makeTable, makeSection, open }) {
  const names = changingParams(runs);
  const notes = names.length === 1 ? valueNotes(runs[0].code, runs.map((run) => run.code_params[names[0]])) : new Map();
  const ordered = orderRuns(runs);
  const rowsOf = (list) => list.map((run) => runRow(run, names, notes, open));
  const table = makeTable(['Deneme', 'Getiri', 'Al-tut', 'Sharpe', 'Al-tut Sharpe', 'İşlem', 'Karar', ''],
    rowsOf(ordered.slice(0, FIRST_ROWS)), 'arama-denemeleri');
  const more = element('button', 'dugme', `İlk ${FIRST_ROWS} gösteriliyor; ${ordered.length} satırın hepsini göster`);
  more.type = 'button';
  more.dataset.islem = 'butun-denemeler';
  more.hidden = ordered.length <= FIRST_ROWS;
  more.addEventListener('click', () => {
    table.querySelector('tbody').append(...rowsOf(ordered.slice(FIRST_ROWS)));
    more.hidden = true;
  });
  return makeSection(`Bu aramadaki bütün denemeler (${ordered.length})`, table, more);
}
