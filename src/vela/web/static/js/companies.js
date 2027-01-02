// Uzun Vade → Şirketler (G-2324): seçilen sepetteki hisselerin bilançosu, değerlemesi ve puanı.
// Bilanço sayfa açılınca okunur. Değerleme (`/api/scan/valuation`) ve puan (`/api/factor/score`) çok şirket indirdiği için düğmeyle istenir.
import { fetchBaskets, fetchFinancials, fetchValuation, postFactorScore } from './api.js';
import { savedChoices } from './basket-money.js';
import { $, element, setBoxStatus, warningSign } from './dom.js';
import { REFRESH_WAITS } from './financials.js';
import { decimal, percent, tone } from './format.js';
import { locale } from './i18n.js';
import { bindPageButton } from './pages.js';
import { sortableTable } from './sort-table.js';

const KEY = 'vela.sirketler';
const TOGETHER = 4; // aynı anda okunan bilanço
const VALUATION_LIMIT = 30; // sunucunun bir istekte aldığı hisse
const SCORE_LISTS = [['BIST100', 'BIST 100'], ['SP500', 'S&P 500'], ['NASDAQ100', 'Nasdaq 100'], ['DAX40', 'DAX'], ['MDAX', 'MDAX'], ['FTSE100', 'FTSE 100'], ['N225', 'Nikkei 225']];
const VERDICTS = { ucuz: 0, notr: 1, karisik: 2, pahali: 3 };
const MAX_SCORE = 69;

const state = { day: '', baskets: [], chosen: null, opening: 0, reading: 0, busy: false, symbols: () => new Map(), openFinancials: () => {} };
const stats = new Map(); // sembol → { ...oranlar } ya da { hata }
const verdicts = new Map(); // sembol → { key, label, cheap, expensive, signals } ya da { hata }
const scores = new Map(); // sembol → { toplam, liste } ya da { hata }
let sorting = null;

const statements = (symbol) => fetchFinancials(symbol, 'annual', false, true);
const infoOf = (symbol) => state.symbols().get(symbol);
const assets = () => state.baskets.find(({ ad }) => ad === state.chosen)?.varliklar ?? [];
const stocks = () => assets().filter(({ sembol }) => infoOf(sembol)?.asset_class === 'hisse').map(({ sembol }) => sembol);
const scoreList = (symbol) => SCORE_LISTS.find(([key]) => infoOf(symbol)?.indices?.includes(key));

/** Özkaynak eksiyse ona bölünen oranların anlamı yoktur: zarar ÷ eksi özkaynak artı görünür. */
export function readable(found) {
  return found.debt_to_equity < 0 ? { ...found, debt_to_equity: null, roe: null, pb: null, eksi: true } : found;
}

const stat = (key) => (symbol) => stats.get(symbol)?.[key] ?? null;
const COLUMNS = [(symbol) => infoOf(symbol)?.name ?? symbol, ...['revenue_growth', 'net_margin', 'roe', 'debt_to_equity', 'pe', 'pb'].map(stat),
  (symbol) => VERDICTS[verdicts.get(symbol)?.key] ?? null, (symbol) => scores.get(symbol)?.toplam ?? null];

function failedCell(reason) {
  const cell = element('td', '', '–');
  cell.title = reason ?? '';
  return cell;
}

function verdictCell(found) {
  if (!found || found.hata) return failedCell(found?.hata);
  const cell = element('td', { ucuz: 'yukari', pahali: 'asagi' }[found.key] ?? '', found.label);
  cell.title = `${found.cheap} ucuz, ${found.expensive} pahalı işaret (${found.signals} karşılaştırmadan)`;
  return cell;
}

function scoreCell(found) {
  if (!found || found.hata) return failedCell(found?.hata);
  const cell = element('td', '', found.toplam.toLocaleString(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }));
  cell.append(element('small', 'soluk', ` / ${MAX_SCORE}`));
  cell.title = `${found.liste} hisseleri arasında`;
  return cell;
}

function row(symbol) {
  const found = stats.get(symbol) ?? {};
  const line = element('tr');
  line.dataset.sembol = symbol;
  const name = element('td', 'sepet-varlik');
  const open = element('button', 'satir-adi', infoOf(symbol).name);
  open.type = 'button';
  open.translate = false;
  open.title = 'Finansalları aç';
  name.append(open, element('small', '', symbol));
  if (found.hata) name.append(warningSign(found.hata));
  if (found.eksi) name.append(warningSign('Özkaynak eksi: özkaynağa bölünen oranlar yazılmadı.'));
  line.append(name, element('td', tone(found.revenue_growth), percent(found.revenue_growth, true)), element('td', tone(found.net_margin), percent(found.net_margin)),
    element('td', tone(found.roe), percent(found.roe)), ...['debt_to_equity', 'pe', 'pb'].map((key) => element('td', '', decimal(found[key]))),
    verdictCell(verdicts.get(symbol)), scoreCell(scores.get(symbol)));
  line.addEventListener('click', () => state.openFinancials(symbol));
  return line;
}

function render() {
  const found = stocks();
  const others = assets().map(({ sembol }) => sembol).filter((symbol) => !found.includes(symbol));
  $('sirketler-cerceve').hidden = !found.length;
  $('sirketler-hesapla').hidden = !found.length;
  $('sirketler-tablosu').tBodies[0].replaceChildren(...sorting.sort(found).map(row));
  $('sirketler-not').textContent = found.length && others.length ? `Hisse olmadığı için burada yok: ${others.join(', ')}` : '';
}

function renderBaskets() {
  $('sirketler-sepetleri').replaceChildren(...state.baskets.map(({ ad }) => {
    const button = element('button', 'secenek', ad);
    button.type = 'button';
    button.translate = false;
    button.setAttribute('aria-pressed', String(ad === state.chosen));
    button.addEventListener('click', () => {
      state.chosen = ad;
      try { localStorage.setItem(KEY, JSON.stringify({ sepet: ad })); } catch { /* saklama kapalı */ }
      renderBaskets();
      read();
    });
    return button;
  }));
}

/** Süresi geçmiş kayıt beklemeden gelir (fiyatlı oranları boş olabilir), yenisi arka planda iner: hazır olana kadar yeniden sorulur (G-2328). */
function waitForFresh(mine, waiting, attempt = 0) {
  if (!waiting.length || attempt >= REFRESH_WAITS.length) return;
  const here = () => mine === state.reading && !$('sirketler').hidden;
  setTimeout(async () => {
    if (!here()) return;
    const left = [];
    for (const symbol of waiting) {
      const answer = await statements(symbol).catch(() => null);
      if (!here()) return;
      if (!answer || answer.stale || !answer.available) left.push(symbol);
      else { stats.set(symbol, readable(answer.stats)); render(); }
    }
    waitForFresh(mine, left, attempt + 1);
  }, REFRESH_WAITS[attempt] * 1000);
}

/** Seçili sepetin bilançolarını okur; okunan şirket hemen tabloya yazılır. */
async function read() {
  state.reading += 1;
  const mine = state.reading;
  render();
  const found = stocks();
  if (!found.length) {
    if (!state.busy) setBoxStatus('sirketler-durum', state.baskets.length ? 'Bu sepette hisse yok.' : 'Önce Sepet sayfasında bir sepet kaydet.');
    return;
  }
  const waiting = [...found];
  const old = [];
  if (!state.busy) setBoxStatus('sirketler-durum', 'Finansallar okunuyor…', 'calisiyor');
  const next = async () => {
    while (waiting.length && mine === state.reading) {
      const symbol = waiting.shift();
      try {
        const answer = await statements(symbol);
        stats.set(symbol, answer.available ? readable(answer.stats) : { hata: answer.message });
        if (answer.stale) old.push(symbol);
      } catch (error) { stats.set(symbol, { hata: error.message }); }
      if (mine === state.reading) render();
    }
  };
  await Promise.all(Array.from({ length: TOGETHER }, next));
  if (mine !== state.reading) return;
  if (!state.busy) setBoxStatus('sirketler-durum', '');
  waitForFresh(mine, old);
}

async function valuations(found) {
  for (let start = 0; start < found.length; start += VALUATION_LIMIT) {
    const answer = await fetchValuation(found.slice(start, start + VALUATION_LIMIT));
    for (const item of answer.rows) verdicts.set(item.symbol, item.verdict);
    for (const [symbol, hata] of Object.entries(answer.errors)) verdicts.set(symbol, { hata });
    render();
  }
}

/** Puan bir liste içindeki yerdir: her hisse kendi endeksinin hisseleriyle puanlanır. */
async function score([universe, liste], members) {
  const answer = await postFactorScore({ universe });
  const points = new Map(answer.rows.map((item) => [item.symbol, item.toplam]));
  for (const symbol of members) scores.set(symbol, points.has(symbol) ? { toplam: points.get(symbol), liste } : { hata: answer.missing[symbol] ?? 'Puanlanamadı' });
  render();
}

async function calculate() {
  if (state.busy) return;
  state.busy = true;
  $('sirketler-hesapla').disabled = true;
  const found = stocks();
  const groups = new Map();
  for (const symbol of found) {
    const list = scoreList(symbol);
    if (list) groups.set(list, [...(groups.get(list) ?? []), symbol]);
    else scores.set(symbol, { hata: 'Puan yalnız endeks listelerindeki hisselerde hesaplanır.' });
  }
  const failures = [];
  const attempt = async (text, work) => {
    setBoxStatus('sirketler-durum', text, 'calisiyor');
    try { await work(); } catch (error) { failures.push(error.message); }
  };
  await attempt('Değerleme hesaplanıyor; ilk seferde birkaç dakika sürebilir…', () => valuations(found));
  for (const [list, members] of groups) {
    await attempt(`Puan hesaplanıyor: ${list[1]} hisseleri okunuyor; ilk seferde birkaç dakika sürebilir…`, () => score(list, members));
  }
  state.busy = false;
  $('sirketler-hesapla').disabled = false;
  setBoxStatus('sirketler-durum', [...new Set(failures)].join(' '), failures.length ? 'hata' : 'bos');
  render();
}

async function open() {
  const today = new Date().toDateString();
  if (state.day !== today) { // dünün değerlemesi ve puanı bugünkü gibi görünmesin
    state.day = today;
    verdicts.clear();
    scores.clear();
  }
  state.opening += 1;
  const mine = state.opening; // geç varan eski liste yenisinin yerine geçmesin
  if (!state.busy) setBoxStatus('sirketler-durum', 'Finansallar okunuyor…', 'calisiyor');
  try {
    const found = await fetchBaskets();
    if (mine !== state.opening) return;
    state.baskets = found;
  } catch (error) {
    if (mine === state.opening) setBoxStatus('sirketler-durum', error.message, 'hata');
    return;
  }
  const names = state.baskets.map(({ ad }) => ad);
  const wanted = state.chosen ?? savedChoices(KEY).sepet;
  state.chosen = names.includes(wanted) ? wanted : names[0] ?? null;
  renderBaskets();
  read();
}

/** Başka bilgisayardan sepet ya da (sayfa açıkken) sembol listesi geldi. */
export function companiesArrived() {
  if (!$('sirketler').hidden) open();
}

/** `getSymbols()`: sembol → bilgisi (Map). `onOpenFinancials(sembol)`: satıra basınca. */
export function setupCompaniesPage({ getSymbols, onOpenFinancials }) {
  state.symbols = getSymbols;
  state.openFinancials = onOpenFinancials;
  sorting = sortableTable($('sirketler-tablosu'), COLUMNS, { ascending: [0, 4, 5, 6, 7], onChange: render });
  $('sirketler-hesapla').addEventListener('click', calculate);
  bindPageButton('sirketler', open);
}
