// G-1970…G-1973: ana ekranın ikinci yerleşimi "Pano" (Ayarlar → Arayüz → Ana ekran). Varsayılan "klasik" ekran değişmez.
// Üstte piyasa şeridi, solda çizgili liste, grafiğin üstünde sembol satırı, sağda çizim araçları. Görünüş app.css'te
// `:root[data-yerlesim="pano"]` altındadır; burada yalnız yer değiştiren öğeler taşınır ve geri konur. index.html'deki
// küçük betik aynı anahtarı ilk çizimden önce okur (açılışta ekran kaymasın).
import { fetchQuotes } from './api.js';
import { $, element, span } from './dom.js';
import { formatPrice, legendParts, percent, tone } from './format.js';
import { displayCode } from './lists.js';
import { sparkline } from './market.js';
import { candlesSoFar } from './renko.js';
import { state } from './state.js';

const KEY = 'vela.yerlesim';
const STRIP = [['XU100.IS', 'BIST 100'], ['^GSPC', 'S&P 500'], ['^NDX', 'NASDAQ 100'], ['^GDAXI', 'DAX'],
  ['USDTRY=X', 'USD/TRY'], ['GC=F', 'Altın'], ['BZ=F', 'Brent']];
const REFRESH_MS = 5 * 60 * 1000; // gecikmeli günlük veri: listeyle aynı aralık
const RETRY_MS = 15 * 1000; // istek bütünüyle düştüyse

let openSymbol = () => {};
let stripDue = 0; // şeridin yeniden sorulacağı an
let homes = []; // [öğe, eski yerindeki işaret]: klasik ekrana dönünce aynı yere konur

export const isPano = () => document.documentElement.dataset.yerlesim === 'pano';

function moveParts() {
  const row = $('grafik-ust');
  const move = (node, put) => {
    const mark = document.createComment('');
    node.before(mark);
    homes.push([node, mark]);
    put(node);
  };
  for (const node of [$('sekme-grafik').parentElement, $('zaman-dilimleri'), $('gostergeler').parentElement]) {
    move(node, () => row.append(node));
  }
  const gap = document.querySelector('.alt-sekmeler > .bosluk');
  for (const node of [$('hazir-stratejiler').parentElement, $('kural-kurucu')]) move(node, () => gap.before(node));
}

function restoreParts() {
  for (const [node, mark] of homes) mark.replaceWith(node);
  homes = [];
}

// --- Sembol satırı ---------------------------------------------------------------------------------------------

/** Grafiğin üstündeki satır: kod, ad, son fiyat ve değişim. `bars` boşsa (yükleniyor, veri yok) yalnız kod ve ad. */
export function showPanoSymbol(bars) {
  if (!isPano()) return;
  const box = $('sembol-ozeti');
  const name = state.bySymbol.get(state.symbol)?.name ?? '';
  box.replaceChildren(element('b', '', displayCode(state.symbol)), span('ad', name));
  box.title = [state.symbol, name].filter(Boolean).join(' · ');
  const bar = bars.at(-1);
  if (!bar) return;
  const parts = legendParts(bar, bars.at(-2)?.close, state.decimals);
  box.append(element('strong', '', parts.close));
  if (state.currency) box.append(span('para', state.currency)); // G-340: çevrilmiş fiyat
  box.append(span(parts.up ? 'yukari' : 'asagi', parts.change));
}

// --- Piyasa şeridi ---------------------------------------------------------------------------------------------

function stripButton([symbol, name]) {
  const button = element('button');
  button.type = 'button';
  button.dataset.sembol = symbol;
  button.append(span('ad', name), element('strong'), span('degisim'), span('ay-cizgisi'));
  button.addEventListener('click', () => openSymbol(symbol));
  return button;
}

function fillStrip(rows) {
  for (const button of $('piyasa-seridi').children) {
    const quote = rows.find((row) => row.symbol === button.dataset.sembol);
    const [, price, change, line] = button.children;
    if (typeof quote?.close !== 'number') {
      if (!price.textContent) price.textContent = '–';
      if (price.textContent === '–') button.title = quote?.error ?? '';
      continue; // eldeki eski fiyat kalır
    }
    price.textContent = formatPrice(quote.close, quote.close >= 10_000 ? 0 : 2);
    change.textContent = percent(quote.change, true);
    change.className = `degisim ${tone(quote.change)}`.trim();
    line.replaceChildren(sparkline(quote.spark ?? [], 64));
    button.title = quote.date ? `Son kapanış: ${quote.date}` : '';
  }
}

async function loadStrip() {
  if (!isPano() || document.hidden || Date.now() < stripDue) return;
  stripDue = Date.now() + REFRESH_MS;
  const symbols = STRIP.map(([symbol]) => symbol);
  try {
    fillStrip(await fetchQuotes(symbols, true));
  } catch (error) {
    stripDue = Date.now() + RETRY_MS;
    fillStrip(symbols.map((symbol) => ({ symbol, close: null, error: error.message })));
  }
}

// --- Kurulum ve seçim ------------------------------------------------------------------------------------------

function apply() {
  const on = isPano();
  if (on === homes.length > 0) return;
  if (on) moveParts(); else restoreParts();
  $('grafik-ust').hidden = !on;
  $('piyasa-seridi').hidden = !on;
  showPanoSymbol(candlesSoFar(state));
  loadStrip();
}

export function setupPano({ onOpenSymbol, redrawList }) {
  openSymbol = onOpenSymbol;
  $('piyasa-seridi').append(...STRIP.map(stripButton));
  // Bu ikisi Pano'da sekme satırındadır: başka sekmeden ya da küçük panelden basılınca önce kod sekmesi açılır.
  for (const id of ['hazir-stratejiler', 'kural-kurucu']) {
    $(id).addEventListener('click', () => {
      const shown = $('sekme-kod').getAttribute('aria-selected') === 'true' && !document.body.classList.contains('panel-kucuk');
      if (isPano() && !shown) $('sekme-kod').click(); // zaten açıkken basmak açık menüyü kapatıp yeniden açtırırdı
    }, true);
  }
  const select = $('ayarlar-yerlesim');
  select.value = isPano() ? 'pano' : 'klasik';
  select.addEventListener('change', () => {
    document.documentElement.dataset.yerlesim = select.value;
    try { localStorage.setItem(KEY, select.value); } catch { /* saklama kapalı: bu oturumda geçerli */ }
    apply();
    redrawList();
  });
  apply();
  setInterval(loadStrip, RETRY_MS); // vakti gelmediyse sormaz
  document.addEventListener('visibilitychange', loadStrip); // gizli pencerede sorulmaz
}
