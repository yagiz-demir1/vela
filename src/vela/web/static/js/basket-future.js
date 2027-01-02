// Uzun Vade → Gelecek (G-2331): kayıtlı sepetin olası sonuç aralığı ve hedefe ulaşma olasılığı. Hesap sunucuda
// (`web/baskets_api.py` → `engine/future_range.py`).
import { fetchBasketFuture, fetchBaskets } from './api.js';
import { openBasketName } from './basket.js';
import { HISTORY_KEY, periodNotes, seconds } from './basket-growth.js';
import { basketButtons, basketCurrency, chooseCurrency, money, savedChoices } from './basket-money.js';
import { $, bigFigure, element, setBoxStatus, tipMark } from './dom.js';
import { locale } from './i18n.js';
import { bindPageButton } from './pages.js';
import { linesBox } from './report-charts.js';

const WAIT_MS = 500;
const KEY = 'vela.uzun.gelecek';
const METHOD = 'Sepetin geçmiş ayları 4.000 farklı sırayla dizilir. Geçmiş getiri olduğu gibi sürmez: uzun dönem ortalamasına yaklaştırılır, yanılma payı eklenir.';
const CALM = 'Tahvil ağırlıklı sepetlerde gerçek sonuç geçmişte bu aralığın altına daha sık düştü: faizler yükselince tahvil fonları değer kaybeder.';

const state = { baskets: [], name: null, asked: 0, opening: 0, timer: null, answer: null, chart: null, symbols: () => new Map() };

/** Para seçimi öteki sayfalarla ortaktır; TL seçiliyse burada avro kullanılır. */
const currencyHere = () => (basketCurrency() === 'TRY' ? 'EUR' : basketCurrency());

function fillChoices() {
  const { baslangic = 10000, aylik = 250 } = savedChoices(HISTORY_KEY);
  const found = { baslangic, aylik, yil: 15, hedef: 100000, ...savedChoices(KEY) };
  for (const key of ['baslangic', 'aylik', 'yil', 'hedef']) $(`gelecek-${key}`).value = String(found[key]);
  if (!$('gelecek-yil').value) $('gelecek-yil').value = '15';
}

function choices() {
  const found = Object.fromEntries(['baslangic', 'aylik', 'yil', 'hedef'].map((key) => [key, Number($(`gelecek-${key}`).value) || 0]));
  try { localStorage.setItem(KEY, JSON.stringify(found)); } catch { /* saklama kapalı */ }
  return found;
}

function renderList() {
  $('gelecek-listesi').replaceChildren(...basketButtons(state.baskets, state.name, (name) => {
    state.name = name;
    renderList();
    run();
  }));
}

/** Uçlarda kesinlik yazılmaz: %0 yerine "%1'den az". */
function chance(value) {
  if (value < 0.01) return '%1\'den az';
  if (value > 0.99) return '%99\'dan çok';
  return value.toLocaleString(locale(), { style: 'percent', maximumFractionDigits: 0 });
}

function showOutcome(shown) {
  for (const id of ['gelecek-sonuc', 'gelecek-notlar']) $(id).hidden = !shown;
}

function notes(answer) {
  const last = answer.bantlar.p50.at(-1);
  const promise = element('span', 'uyari', 'Söz değil, olasılık aralığı');
  promise.append(tipMark(METHOD));
  const found = [element('span', '', `Yatırılacak: ${money(answer.yatirilan.at(-1), answer.para)}`)];
  if (last > 0) found.push(element('span', '', `Ortadaki sonuç bugünün parasıyla: ${money(answer.bugunun_parasi, answer.para)} (yılda %2 enflasyonla)`));
  found.push(promise);
  if (answer.sakin) {
    const calm = element('span', 'uyari', 'Tahvil ağırlıklı sepet: aralık dar görünebilir');
    calm.append(tipMark(CALM));
    found.push(calm);
  }
  return [...found, element('span', '', 'Dayandığı geçmiş:'), ...periodNotes(answer, state.symbols(), state.computed)];
}

function render(answer, { yil, hedef }) {
  state.answer = answer;
  const asMoney = (value) => money(value, answer.para);
  const { p5, p25, p50, p75, p95 } = answer.bantlar;
  const figures = [bigFigure(`${yil} yıl sonra ortadaki sonuç`, asMoney(p50.at(-1)), [], ['Sonuçların yarısı bunun altında, yarısı üstündedir.'])];
  if (answer.hedef !== null) figures.push(bigFigure('Hedefe ulaşma olasılığı', chance(answer.hedef), [asMoney(hedef)]));
  figures.push(bigFigure('10 sonuçtan 9\'u bu arada', `${asMoney(p5.at(-1))} – ${asMoney(p95.at(-1))}`, ['kötü uç – iyi uç']),
    bigFigure('Yatırılandan az kalma', chance(answer.az_kalma), ['olasılık']));
  $('gelecek-ozet').replaceChildren(...figures);
  $('gelecek-notlar').replaceChildren(...notes(answer));

  const times = seconds(answer.gunler);
  const line = (values) => times.map((time, i) => ({ time, value: values[i] }));
  const band = (low, high) => times.map((time, i) => ({ time, low: low[i], high: high[i] }));
  const box = linesBox([
    { name: '10 sonuçtan 9\'u', points: band(p5, p95), color: '--yukari', band: '30' },
    { name: 'Sonuçların yarısı', points: band(p25, p75), color: '--yukari', band: '50' },
    { name: 'Yatırılan', points: line(answer.yatirilan), color: '--soluk' },
    ...(answer.hedef === null ? [] : [{ name: 'Hedef', points: times.map((time) => ({ time, value: hedef })), color: '--uyari-yazi', dashed: true }]),
    { name: 'Ortadaki sonuç', points: line(p50), color: '--yukari', width: 2 },
  ], { ends: true, text: asMoney, format: asMoney, clear: true });
  state.chart?.remove();
  showOutcome(true);
  $('gelecek-grafik').replaceChildren(box.node);
  state.chart = box.draw();
}

function run() {
  clearTimeout(state.timer);
  state.asked += 1;
  const mine = state.asked;
  const basket = state.baskets.find(({ ad }) => ad === state.name);
  const chosen = choices();
  if (!basket) {
    showOutcome(false);
    setBoxStatus('gelecek-durum', 'Önce Sepet sayfasında bir sepet kaydet.');
    return;
  }
  setBoxStatus('gelecek-durum', 'Hesaplanıyor…', 'calisiyor');
  state.timer = setTimeout(async () => {
    try {
      const { dengeleme = 'ceyrek' } = savedChoices(HISTORY_KEY);
      const answer = await fetchBasketFuture({ yontem: basket.yontem, varliklar: basket.varliklar, para: currencyHere(), dengeleme, ...chosen });
      if (mine !== state.asked) return;
      setBoxStatus('gelecek-durum', '');
      state.computed = basket.hesap;
      render(answer, chosen);
    } catch (error) {
      if (mine !== state.asked) return;
      showOutcome(false);
      setBoxStatus('gelecek-durum', error.message, 'hata');
    }
  }, WAIT_MS);
}

async function openFuture() {
  $('gelecek-para').value = currencyHere();
  state.opening += 1;
  const mine = state.opening; // geç varan eski liste yenisinin yerine geçmesin
  try {
    const found = await fetchBaskets();
    if (mine !== state.opening) return;
    state.baskets = found;
  } catch (error) {
    if (mine === state.opening) setBoxStatus('gelecek-durum', error.message, 'hata');
    return;
  }
  const names = state.baskets.map(({ ad }) => ad);
  const wanted = openBasketName() ?? state.name;
  state.name = names.includes(wanted) ? wanted : names[0] ?? null;
  renderList();
  run();
}

/** Sembol listesi hesaptan sonra geldiyse adlar ve hisse uyarısı yazılır. */
export function futureSymbolsArrived() {
  if (state.answer) $('gelecek-notlar').replaceChildren(...notes(state.answer));
}

/** `getSymbols()`: sembol → bilgisi (Map). */
export function setupBasketFuturePage({ getSymbols }) {
  state.symbols = getSymbols;
  fillChoices();
  bindPageButton('gelecek', openFuture);
  for (const id of ['gelecek-baslangic', 'gelecek-aylik', 'gelecek-hedef']) $(id).addEventListener('input', run);
  $('gelecek-yil').addEventListener('change', run);
  $('gelecek-para').addEventListener('change', (event) => { chooseCurrency(event.target.value); run(); });
}
