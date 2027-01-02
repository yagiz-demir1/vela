// Uzun Vade → Sepet → Hesapla (G-2333): yöntemin önerdiği paylar, şimdikilerin yanında. "Bu payları kullan" denmeden sepet
// değişmez. Hesap sunucuda (`web/baskets_api.py` → `engine/weighting.py`).
import { fetchBasketWeights } from './api.js';
import { basketCurrency } from './basket-money.js';
import { $, element, setBoxStatus, tipMark } from './dom.js';
import { isoDay, percent } from './format.js';
import { locale } from './i18n.js';

const WAIT_MS = 500; // görüş yazılırken her tuşta hesaplanmasın
const METHODS = {
  risk: ['Risk Parity', 'Her varlık toplam dalgalanmaya eşit katkı verir.', 'Getiri tahmini kullanmaz. Az dalgalanan varlık (tahvil gibi) çok pay alır: düşüşler genelde küçülür, uzun vadede getiri de düşebilir.'],
  ortalama: ['Mean-Variance', 'Beklenen getiriyi riske göre tartar.', 'Beklenen getiri geçmişten tahmin edilir ve çok yanılabilir; paylar küçük değişikliklerle çok oynar. Tek varlığın payı sınırlıdır: 4 ve daha çok varlıkta %40.'],
  gorus: ['Black-Litterman', 'Şimdiki paylarından başlar, yazdığın görüşü ekler.', 'Kutudaki soluk sayı, şimdiki payların o varlıktan beklediği yıllık getiridir. Başka düşünüyorsan kendi sayını ve güvenini yaz; boş bırakılan değişmez.'],
};
const TRUST = [['az', 'Az'], ['orta', 'Normal'], ['cok', 'Çok']];
const FAIR = 'Paylar üç ayda bir yeniden hesaplanır; her gün yalnız o güne kadarki fiyatlar bilinir. Alım satım maliyeti düşülür.';

const state = { method: 'risk', asked: 0, timer: null, answer: null, basket: () => null, nameOf: (symbol) => symbol };

const share = (value) => (value / 100).toLocaleString(locale(), { style: 'percent', maximumFractionDigits: 1 });
const views = () => [...$('sepet-hesap-tablosu').tBodies[0].rows].flatMap((row) => {
  const typed = row.querySelector('input')?.value ?? '';
  return typed === '' ? [] : [{ sembol: row.dataset.sembol, getiri: Number(typed), guven: row.querySelector('select').value }];
});

function viewCells(symbol) {
  const input = element('input', 'kucuk-kontrol sayi');
  Object.assign(input, { type: 'number', min: '-50', max: '50', step: 'any' });
  input.setAttribute('aria-label', `${symbol} beklenen yıllık getiri`);
  const trust = element('select', 'kucuk-kontrol');
  trust.setAttribute('aria-label', `${symbol} güven`);
  trust.append(...TRUST.map(([value, text]) => new Option(text, value, value === 'orta', value === 'orta')));
  input.addEventListener('input', ask);
  trust.addEventListener('change', () => { if (input.value !== '') ask(); });
  return [input, trust].map((control) => { const cell = element('td'); cell.append(control); return cell; });
}

/** Satırlar yöntem seçilince bir kez kurulur: yanıt gelince yazılan kutu yeniden çizilmez, imleç yerinde kalır. */
function buildTable() {
  const { varliklar } = state.basket();
  const own = state.method === 'gorus';
  const head = element('tr');
  head.append(...['Varlık', ...(own ? ['Yılda %', 'Güven'] : []), 'Şimdi', 'Öneri'].map((text) => element('th', '', text)));
  $('sepet-hesap-tablosu').tHead.replaceChildren(head);
  $('sepet-hesap-tablosu').tBodies[0].replaceChildren(...varliklar.map(({ sembol, pay }, i) => {
    const row = element('tr');
    row.dataset.sembol = sembol;
    const name = element('td', 'sepet-varlik');
    const dot = element('i', 'uzun-nokta');
    dot.style.background = `var(--uzun-${(i % 8) + 1})`;
    const title = element('span', 'satir-adi', state.nameOf(sembol));
    title.title = state.nameOf(sembol);
    name.append(dot, title);
    row.append(name, ...(own ? viewCells(sembol) : []), element('td', 'soluk', share(pay)), element('td', 'oneri', '…'));
    return row;
  }));
}

function renderPast(past) {
  const table = $('sepet-hesap-gecmisi');
  table.hidden = !past;
  if (!past) return;
  const head = element('tr');
  const since = element('th', '', `${isoDay(past.ilk)} gününden beri`);
  since.append(tipMark(FAIR));
  head.append(since, element('th', '', 'Yıllık getiri'), element('th', '', 'En büyük düşüş'));
  table.tHead.replaceChildren(head);
  table.tBodies[0].replaceChildren(...[[METHODS[state.method][0], past.yontem], ['Eşit pay', past.esit]].map(([name, { yillik, dusus }]) => {
    const row = element('tr');
    row.append(element('td', '', name), element('td', '', percent(yillik, true)), element('td', 'asagi', percent(dusus)));
    return row;
  }));
}

function render(answer) {
  state.answer = answer;
  for (const { sembol, oneri, varsayilan } of answer?.varliklar ?? []) {
    const row = $('sepet-hesap-tablosu').querySelector(`tr[data-sembol="${CSS.escape(sembol)}"]`);
    row.querySelector('.oneri').textContent = share(oneri);
    const input = row.querySelector('input');
    if (input) input.placeholder = varsayilan.toLocaleString(locale());
  }
  if (!answer) for (const cell of document.querySelectorAll('#sepet-hesap-tablosu .oneri')) cell.textContent = '–';
  renderPast(answer?.gecmis);
  $('sepet-hesap-kullan').disabled = !answer;
}

function ask() {
  clearTimeout(state.timer);
  state.asked += 1;
  const mine = state.asked;
  $('sepet-hesap-kullan').disabled = true;
  setBoxStatus('sepet-hesap-durum', 'Hesaplanıyor…', 'calisiyor');
  state.timer = setTimeout(async () => {
    try {
      const answer = await fetchBasketWeights({ ...state.basket(), para: basketCurrency(), hesap: state.method, gorusler: state.method === 'gorus' ? views() : [] });
      if (mine !== state.asked) return;
      setBoxStatus('sepet-hesap-durum', '');
      render(answer);
    } catch (error) {
      if (mine !== state.asked) return;
      render(null);
      setBoxStatus('sepet-hesap-durum', error.message, 'hata');
    }
  }, WAIT_MS);
}

function chooseWeights(method) {
  state.method = method;
  for (const button of $('sepet-hesap-yontemi').children) button.setAttribute('aria-pressed', String(button.dataset.hesap === method));
  const [, text, tip] = METHODS[method];
  $('sepet-hesap-aciklama').replaceChildren(element('span', '', text), tipMark(tip));
  renderPast(null);
  buildTable();
  ask();
}

export const weightsOpen = () => !$('sepet-hesap').hidden;

function show(shown) {
  $('sepet-hesap').hidden = !shown;
  $('sepet-hesapla').setAttribute('aria-pressed', String(shown));
  document.querySelector('.uzun-paylar').classList.toggle('hesapta', shown);
}

/** Başka sepet açıldı, pay yöntemi değişti ya da vazgeçildi: süren hesabın yanıtı kullanılmaz. */
export function closeWeights() {
  clearTimeout(state.timer);
  state.asked += 1;
  show(false);
}

/** Para birimi değişti: açıksa yeniden hesaplanır. */
export function weightsCurrencyChanged() {
  if (weightsOpen()) ask();
}

/** `getBasket()`: {yontem, varliklar}, paylar şimdiki haliyle. `onUse(paylar, hesap)`: sembol → pay (Map) ve kaynağı. */
export function setupWeights({ getBasket, nameOf, onUse }) {
  Object.assign(state, { basket: getBasket, nameOf });
  $('sepet-hesap-yontemi').replaceChildren(...Object.entries(METHODS).map(([method, [name]]) => {
    const button = element('button', 'secenek', name);
    button.type = 'button';
    button.dataset.hesap = method;
    button.addEventListener('click', () => chooseWeights(method));
    return button;
  }));
  $('sepet-hesapla').addEventListener('click', () => {
    if (weightsOpen()) return;
    show(true);
    chooseWeights(state.method);
  });
  $('sepet-hesap-vazgec').addEventListener('click', closeWeights);
  $('sepet-hesap-kullan').addEventListener('click', () => {
    const { varliklar, son } = state.answer;
    closeWeights();
    onUse(new Map(varliklar.map(({ sembol, oneri }) => [sembol, oneri])), { yontem: state.method, gun: son });
  });
}
