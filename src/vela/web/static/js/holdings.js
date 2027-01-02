// Uzun Vade → Takip (G-2323): elle yazılan gerçek alım ve satımlar, bugünkü değer, kâr, hedeften sapma.
// Hesap sunucuda (`web/holdings_api.py` → `engine/holdings.py`).
import { deleteTrade, fetchBaskets, fetchHoldings, saveTrade } from './api.js';
import { basketCurrency, chooseCurrency, money, savedChoices } from './basket-money.js';
import { $, bigFigure, confirmFirst, element, setBoxStatus, warningSign } from './dom.js';
import { isoDay, percent, tone } from './format.js';
import { locale } from './i18n.js';
import { bindPageButton } from './pages.js';
import { table } from './research-report.js';
import { attachSuggestions } from './symbol-suggest.js';

const KEY = 'vela.takip';
const WAIT_MS = 400;
const KINDS = ['hisse', 'fon'];
const WARNINGS = {
  olay: 'Temettü ve bölünme bilgisi alınamadı: adet ve kâr eksik olabilir.',
  fiyat: 'Yazılan fiyat o günkü kapanıştan çok uzak: adedi ve fiyatı kontrol et.',
  temettu: 'Kaynaktaki bir temettü hatalı göründüğü için sayılmadı.',
  eksi: 'Elde olandan çok satılmış görünüyor: alımları kontrol et.',
  bayat: 'Son fiyatı eski: borsadan çıkmış ya da güncellenememiş olabilir.',
};

const state = { baskets: [], answer: null, asked: 0, opening: 0, timer: null, editing: null, symbol: null, busy: false, typed: false, symbols: () => new Map() };

const saved = () => savedChoices(KEY);

function keep(change) {
  try { localStorage.setItem(KEY, JSON.stringify({ ...saved(), ...change })); } catch { /* saklama kapalı */ }
}

const nameOf = (symbol) => state.symbols().get(symbol)?.name ?? symbol;
const units = (value) => value.toLocaleString(locale(), { maximumFractionDigits: 4 });
const price = (value) => value.toLocaleString(locale(), { maximumFractionDigits: value < 10 ? 4 : 2, minimumFractionDigits: 2 });
const points = (value) => (value * 100).toLocaleString(locale(), { maximumFractionDigits: 1, minimumFractionDigits: 1, signDisplay: 'exceptZero' });
/** Fiyatın yazıldığı birim: Londra hisselerinde peni. */
function unitOf(symbol) {
  const info = state.symbols().get(symbol);
  return info?.exchange === 'LSE' && info.currency === 'GBP' ? 'peni' : info?.currency ?? '';
}

let target = null; // hedef payların okunduğu sepet; null: hedefsiz

function renderBaskets() {
  const choices = [...state.baskets.map(({ ad }) => [ad, ad]), [null, 'Hedefsiz']];
  $('takip-sepetleri').replaceChildren(...choices.map(([value, text]) => {
    const button = element('button', 'secenek', text);
    button.type = 'button';
    button.translate = value === null;
    button.setAttribute('aria-pressed', String(value === target));
    button.addEventListener('click', () => { target = value; keep({ sepet: value ?? '' }); renderBaskets(); run(); });
    return button;
  }));
}

function assetCell(symbol, warnings = []) {
  const cell = element('td', 'sepet-varlik');
  const title = element('span', 'satir-adi', nameOf(symbol));
  title.title = nameOf(symbol);
  cell.append(title, element('small', '', symbol), ...warnings.map((key) => warningSign(WARNINGS[key])));
  return cell;
}

function figures(answer) {
  const { deger, kazanc, oran, yillik, temettu } = answer.toplam;
  const asMoney = (value) => money(value, answer.para);
  const found = [
    bigFigure('Bugünkü değer', asMoney(deger), [`${isoDay(answer.gun)} kapanışı`]),
    bigFigure('Kâr', asMoney(kazanc), [oran === null ? '' : `alımların ${percent(oran, true)}`, temettu ? `${asMoney(temettu)} brüt temettü içinde` : ''].filter(Boolean),
      ['Bugünkü değer, satışlar ve brüt temettüler eksi alımlar ve masraflar. Her işlem kendi gününün kuruyla çevrilir; vergi düşülmez.']),
    bigFigure('Yıllık getiri', yillik === null ? '–' : percent(yillik, true), ['para ağırlıklı'],
      ['Paranın girdiği ve çıktığı günler sayılır. Bir yıldan kısa geçmişte yazılmaz.']),
  ];
  const compared = answer.varliklar.filter((row) => row.fark !== null);
  if (compared.length) {
    const most = compared.reduce((a, b) => (Math.abs(b.fark) > Math.abs(a.fark) ? b : a));
    const beyond = Math.abs(most.fark) > answer.sinir;
    found.push(bigFigure('Hedeften en büyük sapma', `${points(most.fark)} puan`, [nameOf(most.sembol), beyond ? '5 puan sınırını aştı' : '5 puan sınırının içinde']));
  }
  return found;
}

function assetTable(answer) {
  const asMoney = (value) => money(value, answer.para);
  const withTarget = answer.varliklar.some((row) => row.hedef !== null);
  const withMoney = withTarget && answer.varliklar.some((row) => row.yeni > 0);
  const rows = [...answer.varliklar].sort((a, b) => b.deger - a.deger).map((row) => {
    const line = element('tr');
    line.dataset.sembol = row.sembol;
    line.append(assetCell(row.sembol, row.notlar), element('td', '', units(row.adet)),
      element('td', 'soluk', row.fiyat === null ? '–' : `${price(row.fiyat)} ${unitOf(row.sembol)}`),
      element('td', '', asMoney(row.deger)), element('td', tone(row.kazanc), asMoney(row.kazanc)), element('td', '', row.pay === null ? '–' : percent(row.pay)));
    if (withTarget) line.append(element('td', 'soluk', percent(row.hedef)), element('td', Math.abs(row.fark ?? 0) > answer.sinir ? 'sapti' : '', row.fark === null ? '–' : points(row.fark)));
    if (withMoney) {
      const share = element('td', '', row.yeni > 0 ? asMoney(row.yeni) : '–');
      if (row.yeni > 0 && row.birim_deger) share.append(element('small', 'soluk', ` ≈ ${(row.yeni / row.birim_deger).toLocaleString(locale(), { maximumFractionDigits: 2 })} adet`));
      line.append(share);
    }
    return line;
  });
  return table(['Varlık', 'Adet', 'Son fiyat', 'Değer', 'Kâr', 'Pay', ...(withTarget ? ['Hedef', 'Fark (puan)'] : []), ...(withMoney ? ['Yeni paradan'] : [])], rows, 'takip-tablosu');
}

function tradeTable(answer) {
  const rows = answer.islemler.map((row) => {
    const line = element('tr');
    line.dataset.kimlik = row.kimlik;
    const actions = element('td');
    const edit = element('button', 'secenek', 'Düzenle');
    const remove = element('button', 'secenek', 'Sil');
    edit.type = remove.type = 'button';
    edit.addEventListener('click', () => fillForm(row));
    remove.addEventListener('click', () => { if (confirmFirst(remove, 'Silinsin mi?')) change(async () => { await deleteTrade(row.kimlik); state.typed = false; }, row.kimlik); });
    actions.append(edit, remove);
    line.append(assetCell(row.sembol), element('td', '', isoDay(row.tarih)), element('td', '', row.yon === 'al' ? 'Alım' : 'Satım'), element('td', '', units(row.adet)),
      element('td', '', `${price(row.fiyat)} ${unitOf(row.sembol)}`), element('td', 'soluk', row.masraf ? price(row.masraf) : '–'), actions);
    return line;
  });
  return table(['Varlık', 'Tarih', 'İşlem', 'Adet', 'Fiyat', 'Masraf', ''], rows, 'takip-tablosu');
}

function render(answer) {
  state.answer = answer;
  const empty = answer.islemler.length === 0;
  $('takip-sonuc').hidden = empty || answer.gun === null;
  $('takip-islemleri').replaceChildren(...(empty ? [] : [tradeTable(answer)]));
  const unread = answer.okunamayan.map((row) => element('span', 'uyari', row.neden));
  if (unread.length) unread.push(element('span', 'uyari', 'toplama girmedi, paylar yazılmadı'));
  if (answer.gun === null) {
    setBoxStatus('takip-durum', empty ? 'Yaptığın ilk alımı aşağıya yaz.' : answer.okunamayan.map((row) => row.neden).join(' '), empty ? 'bos' : 'hata');
    return;
  }
  setBoxStatus('takip-durum', '');
  $('takip-ozet').replaceChildren(...figures(answer));
  $('takip-notlar').replaceChildren(...unread);
  $('takip-varliklar').replaceChildren(assetTable(answer));
}

function run() {
  clearTimeout(state.timer);
  state.asked += 1;
  state.answer = null; // geç gelen sembol listesi eski hesabı geri getirmesin
  const mine = state.asked;
  setBoxStatus('takip-durum', 'Hesaplanıyor…', 'calisiyor');
  state.timer = setTimeout(async () => {
    try {
      const answer = await fetchHoldings({ para: basketCurrency(), sepet: target, yeni_para: Number($('takip-yeni').value) || 0 });
      if (mine === state.asked) render(answer);
    } catch (error) {
      if (mine !== state.asked) return;
      $('takip-sonuc').hidden = true;
      setBoxStatus('takip-durum', error.message, 'hata');
    }
  }, WAIT_MS);
}

const today = () => new Date().toLocaleDateString('sv-SE'); // yerel gün, YYYY-AA-GG

function fillForm(row = null) {
  state.editing = row?.kimlik ?? null;
  choose(row?.sembol ?? null);
  $('takip-gun').value = row?.tarih ?? today();
  $('takip-yon').value = row?.yon ?? 'al';
  $('takip-adet').value = row ? String(row.adet) : '';
  $('takip-fiyat').value = row ? String(row.fiyat) : '';
  $('takip-masraf').value = row?.masraf ? String(row.masraf) : '';
  $('takip-kaydet').textContent = row ? 'Kaydet' : 'Ekle';
  $('takip-vazgec').hidden = row === null;
  setBoxStatus('takip-form-durum', '');
  if (row) $('takip-adet').focus();
}

/** Seçenekten değil, tam kodu yazılarak girilen varlık. */
function typedSymbol() {
  const typed = $('takip-sembol').value.trim().toUpperCase();
  return KINDS.includes(state.symbols().get(typed)?.asset_class) ? typed : undefined;
}

const showUnit = (symbol) => { $('takip-birim').textContent = symbol ? `(${unitOf(symbol)})` : ''; };

function choose(symbol) {
  state.symbol = symbol;
  $('takip-sembol').value = symbol ?? '';
  showUnit(symbol);
}

/** Kayıt ya da silme: aynı anda tek istek; bitince sayfa yeniden hesaplanır. */
async function change(send, closing = null) {
  if (state.busy) return;
  state.busy = true;
  state.typed = false;
  $('takip-kaydet').disabled = true;
  try {
    await send();
    if (closing === state.editing && !state.typed) fillForm(); // başka kayıt ya da bu arada yazılan değer silinmez
    setBoxStatus('takip-form-durum', '');
  } catch (error) {
    setBoxStatus('takip-form-durum', error.message, 'hata');
  }
  state.busy = false;
  $('takip-kaydet').disabled = false;
  run();
}

function submit(event) {
  event.preventDefault();
  const symbol = state.symbol ?? typedSymbol();
  if (!symbol) { setBoxStatus('takip-form-durum', 'Varlığı listeden seç.', 'hata'); return; }
  const key = state.editing;
  const trade = { tarih: $('takip-gun').value, sembol: symbol, yon: $('takip-yon').value, adet: Number($('takip-adet').value),
    fiyat: Number($('takip-fiyat').value), masraf: Number($('takip-masraf').value) || 0 };
  change(() => saveTrade(trade, key), key);
}

async function open() {
  $('takip-para').value = basketCurrency();
  if (!$('takip-gun').value) fillForm();
  state.opening += 1;
  const mine = state.opening; // geç varan eski liste yenisinin yerine geçmesin
  run();
  try {
    const found = await fetchBaskets();
    if (mine !== state.opening) return;
    state.baskets = found;
  } catch { return; } // alımlar hedefsiz de görünür
  const names = state.baskets.map(({ ad }) => ad);
  const wanted = saved().sepet; // '' : bilerek hedefsiz
  const before = target;
  target = names.includes(wanted) ? wanted : wanted === '' ? null : names[0] ?? null;
  renderBaskets();
  if (target !== before) run();
}

/** Başka bilgisayardan alım ya da sepet geldi. */
export function holdingsArrived() {
  if (!$('takip').hidden) open();
}

/** Sembol listesi hesaptan sonra geldiyse adlar ve birimler yazılır. */
export function holdingsSymbolsArrived() {
  if (state.answer && !$('takip').hidden) render(state.answer);
}

/** `getSymbols()`: sembol → bilgisi (Map). */
export function setupHoldingsPage({ getSymbols }) {
  state.symbols = getSymbols;
  $('takip-yeni').value = saved().yeni ?? '';
  renderBaskets();
  bindPageButton('takip', open);
  $('takip-para').addEventListener('change', (event) => { chooseCurrency(event.target.value); run(); });
  $('takip-yeni').addEventListener('input', (event) => { keep({ yeni: event.target.value }); run(); });
  $('takip-sembol').addEventListener('input', () => { state.symbol = null; showUnit(typedSymbol()); });
  attachSuggestions($('takip-sembol'), $('takip-oneriler'), () => [...state.symbols().values()].filter((item) => KINDS.includes(item.asset_class)), choose);
  $('takip-formu').addEventListener('input', () => { state.typed = true; });
  $('takip-formu').addEventListener('submit', submit);
  $('takip-vazgec').addEventListener('click', () => fillForm());
}
