// Uzun Vade → Geçmiş (G-2318): kayıtlı sepet, aylık para ve dengelemeyle geçmişte ne olurdu. Hesap sunucuda
// (`web/baskets_api.py` → `engine/long_term.py`).
import { fetchBasketHistory, fetchBaskets } from './api.js';
import { openBasketName } from './basket.js';
import { basketCurrency, chooseCurrency, money } from './basket-money.js';
import { $, bigFigure, element, setBoxStatus, tipMark } from './dom.js';
import { isoDay, percent, tone } from './format.js';
import { bindPageButton, showPage } from './pages.js';
import { linesBox, monthTable } from './report-charts.js';
import { drawdownTable } from './report-content.js';
import { section, table } from './research-report.js';

const KEY = 'vela.uzun.gecmis';
const WAIT_MS = 500;
const NAMES = { sepet: 'Sepet', esit: 'Eşit pay', dunya: 'Dünya fonu' };
const COLORS = { sepet: '--parlak', esit: '--uyari-yazi', dunya: '--yukari' };
const HINDSIGHT = 'Bugün büyük olduğu bilinen hisseyi geçmişte denemek sonucu olduğundan iyi gösterir: o gün hangi hissenin kazanacağı belli değildi.';

const state = { baskets: [], name: null, asked: 0, opening: 0, timer: null, answer: null, charts: [], symbols: () => new Map() };

function savedSettings() {
  try { return JSON.parse(localStorage.getItem(KEY)) ?? {}; } catch { return {}; }
}

function fillSettings() {
  const { baslangic = 10000, aylik = 250, dengeleme = 'ceyrek' } = savedSettings();
  $('sepet-baslangic').value = String(baslangic);
  $('sepet-aylik').value = String(aylik);
  $('sepet-dengeleme').value = dengeleme;
  if (!$('sepet-dengeleme').value) $('sepet-dengeleme').value = 'ceyrek';
}

function settings() {
  const found = { baslangic: Number($('sepet-baslangic').value) || 0, aylik: Number($('sepet-aylik').value) || 0, dengeleme: $('sepet-dengeleme').value };
  try { localStorage.setItem(KEY, JSON.stringify(found)); } catch { /* saklama kapalı */ }
  return found;
}

function renderList() {
  $('sepet-gecmisi-listesi').replaceChildren(...state.baskets.map(({ ad }) => {
    const button = element('button', 'secenek', ad);
    button.type = 'button';
    button.translate = false;
    button.setAttribute('aria-pressed', String(ad === state.name));
    button.addEventListener('click', () => {
      if (ad !== state.name) $('sepet-ilk-gun').value = ''; // başka sepetin dönemi başkadır
      state.name = ad;
      renderList();
      run();
    });
    return button;
  }));
}

const seconds = (days) => days.map((day) => Date.parse(`${day}T00:00:00Z`) / 1000);
const points = (times, values) => times.map((time, i) => ({ time, value: values[i] }));

/** Zirveden uzaklık: her gün, o güne kadarki en yüksek değere göre. */
function underwater(values) {
  let top = 1;
  return values.map((value) => { top = Math.max(top, value); return value / top - 1; });
}

function yearly(monthly) {
  return monthly.map(({ year, months }) => ({ year, strategy: months.reduce((total, value) => total * (1 + (value ?? 0)), 1) - 1 }));
}

function figures(answer) {
  const { sepet, dunya } = answer.ozet;
  const currency = answer.para;
  const beside = (value) => (dunya ? [`Dünya fonu: ${value}`] : []);
  const rate = (value) => (value === null ? '–' : percent(value, true));
  const short = sepet.time_weighted === null ? ['bir yıldan kısa: yıllık yazılmaz'] : null;
  return [
    bigFigure('Son değer', money(sepet.final, currency), [`${money(sepet.paid, currency)} yatırıldı`]),
    bigFigure('Senin paranın getirisi', rate(sepet.money_weighted), short ?? ['yıllık'], ['Her ödemenin yattığı gün sayılır: geç giren para az süre çalışmıştır. Bir hesabın yıllık faizi gibi okunur (para ağırlıklı getiri).']),
    bigFigure('Sepetin getirisi', rate(sepet.time_weighted), short ?? ['yıllık', ...beside(rate(dunya?.time_weighted ?? null))], ['Para girişlerinin gününden etkilenmez; sepeti bir fonla karşılaştırmak için buna bakılır (zaman ağırlıklı getiri).']),
    bigFigure('En büyük düşüş', percent(sepet.max_drawdown), ['zirveden dibe', ...beside(percent(dunya?.max_drawdown ?? null))]),
  ];
}

function compareTable(answer, label) {
  const currency = answer.para;
  const rows = Object.entries(answer.ozet).map(([key, row]) => {
    const line = element('tr');
    line.dataset.sira = key;
    line.append(label(key), element('td', '', money(row.final, currency)), element('td', tone(row.money_weighted), percent(row.money_weighted, true)),
      element('td', tone(row.time_weighted), percent(row.time_weighted, true)), element('td', '', percent(row.volatility)),
      element('td', 'asagi', percent(row.max_drawdown)), element('td', 'soluk', money(row.costs, currency)));
    return line;
  });
  return table(['', 'Son değer', 'Paranın getirisi', 'Sepetin getirisi', 'Oynaklık', 'En büyük düşüş', 'Maliyet'], rows, 'sepet-kiyas');
}

function assetTable(answer) {
  const rows = answer.varliklar.map((row) => {
    const line = element('tr');
    const name = element('th', '', state.symbols().get(row.sembol)?.name ?? row.sembol);
    line.append(name, element('td', '', percent(row.hedef)), element('td', '', percent(row.son)), element('td', 'soluk', isoDay(row.ilk)));
    return line;
  });
  return table(['Varlık', 'Hedef pay', 'Son gündeki pay', 'Verisi başlıyor'], rows, 'sepet-kiyas');
}

function dropCharts() {
  for (const chart of state.charts) chart.remove();
  state.charts = [];
}

function render(answer) {
  state.answer = answer;
  const world = answer.dunya;
  const label = (key) => {
    const cell = element('th', '', NAMES[key]);
    if (key === 'dunya') cell.append(element('small', '', world.ad));
    return cell;
  };
  $('sepet-gecmisi-ozet').replaceChildren(...figures(answer));

  const notes = [`${isoDay(answer.ilk)} – ${isoDay(answer.son)}`, 'temettüler dahil', 'vergi hesaba katılmadı'];
  const period = $('sepet-gecmisi-donem');
  period.replaceChildren(...notes.map((text) => element('span', '', text)));
  const youngest = state.symbols().get(answer.en_genc.sembol)?.name ?? answer.en_genc.sembol;
  if (answer.en_genc.gun === answer.ilk) period.append(element('span', '', `en genç varlık: ${youngest}`));
  if (answer.bitti) period.append(element('span', 'uyari', `${answer.bitti} artık işlem görmüyor: hesap onun son gününde bitiyor`));
  if (world.ilk && !answer.ozet.dunya) period.append(element('span', 'uyari', `${world.ad}: verisi ${isoDay(world.ilk)} gününde başlıyor, karşılaştırma için ilk günü ondan sonraya al`));
  if (world.hata) period.append(element('span', 'uyari', 'Dünya fonunun fiyatı alınamadı'));
  if (answer.varliklar.some((row) => state.symbols().get(row.sembol)?.asset_class === 'hisse')) {
    const warning = element('span', 'uyari', 'Hisseler bugün bilinerek seçildi');
    warning.append(tipMark(HINDSIGHT));
    period.append(warning);
  }

  const times = seconds(answer.gunler);
  const keys = ['dunya', 'esit', 'sepet'].filter((key) => answer.degerler[key]);
  const line = (key, values) => ({ name: NAMES[key], points: points(times, values), color: COLORS[key], width: key === 'sepet' ? 2 : 1 });
  const asMoney = (value) => money(value, answer.para);
  const growth = linesBox([{ name: 'Yatırılan', points: points(times, answer.yatirilan), color: '--soluk' },
    ...keys.map((key) => line(key, answer.degerler[key]))], { ends: true, text: asMoney, format: asMoney });
  const falls = linesBox(keys.filter((key) => key !== 'esit').map((key) => line(key, underwater(answer.endeksler[key]))),
    { ends: true, text: (value) => percent(value), format: (value) => percent(value) });
  const months = [...answer.aylar].reverse();
  dropCharts();
  $('sepet-gecmisi-sonuc').hidden = false;
  $('sepet-gecmisi-bolumler').replaceChildren(
    section('Birikim', growth.node), section('Karşılaştırma: aynı gün, aynı para', compareTable(answer, label)),
    section('Zirveden uzaklık', falls.node), section('Aylık getiri', monthTable(months, yearly(months))),
    drawdownTable(answer.dususler), section('Varlıklar', assetTable(answer)));
  state.charts = [growth.draw(), falls.draw()];
}

function run() {
  clearTimeout(state.timer);
  state.asked += 1;
  const mine = state.asked;
  const basket = state.baskets.find(({ ad }) => ad === state.name);
  const inputs = settings();
  if (!basket) {
    $('sepet-gecmisi-sonuc').hidden = true;
    setBoxStatus('sepet-gecmisi-durum', 'Önce Sepet sayfasında bir sepet kaydet.');
    return;
  }
  setBoxStatus('sepet-gecmisi-durum', 'Hesaplanıyor…', 'calisiyor');
  state.timer = setTimeout(async () => {
    try {
      const answer = await fetchBasketHistory({ yontem: basket.yontem, varliklar: basket.varliklar, para: basketCurrency(),
        bas: $('sepet-ilk-gun').value || null, ...inputs });
      if (mine !== state.asked) return;
      setBoxStatus('sepet-gecmisi-durum', '');
      render(answer);
    } catch (error) {
      if (mine !== state.asked) return;
      $('sepet-gecmisi-sonuc').hidden = true;
      setBoxStatus('sepet-gecmisi-durum', error.message, 'hata');
    }
  }, WAIT_MS);
}

async function open() {
  $('sepet-gecmisi-para').value = basketCurrency();
  state.opening += 1;
  const mine = state.opening; // geç varan eski liste yenisinin yerine geçmesin
  let found;
  try {
    found = await fetchBaskets();
  } catch (error) {
    if (mine === state.opening) setBoxStatus('sepet-gecmisi-durum', error.message, 'hata');
    return;
  }
  if (mine !== state.opening) return;
  state.baskets = found;
  const names = state.baskets.map(({ ad }) => ad);
  const wanted = openBasketName() ?? state.name;
  if (wanted !== state.name) $('sepet-ilk-gun').value = '';
  state.name = names.includes(wanted) ? wanted : names[0] ?? null;
  renderList();
  run();
}

/** Sembol listesi hesaptan sonra geldiyse adlar ve hisse uyarısı yazılır. */
export function historySymbolsArrived() {
  if (state.answer && !$('sepet-gecmisi').hidden && !$('sepet-gecmisi-sonuc').hidden) render(state.answer);
}

/** `getSymbols()`: sembol → bilgisi (Map). */
export function setupBasketHistoryPage({ getSymbols }) {
  state.symbols = getSymbols;
  fillSettings();
  bindPageButton('sepet-gecmisi', open);
  $('sepet-dene').addEventListener('click', () => showPage('sepet-gecmisi'));
  for (const id of ['sepet-baslangic', 'sepet-aylik']) $(id).addEventListener('input', run);
  for (const id of ['sepet-dengeleme', 'sepet-ilk-gun']) $(id).addEventListener('change', run);
  $('sepet-gecmisi-para').addEventListener('change', (event) => { chooseCurrency(event.target.value); run(); });
}
