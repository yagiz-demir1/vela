// Isı haritası (G-1110, Yağız 23.12): Piyasa bakışı → Isı haritası. Ülke → endeks → sektörlere ayrılmış hisse kutuları;
// boy piyasa değeri (ya da eşit), renk seçilen dönemdeki değişim. Üyeler ve sektörler `/api/explorer`'dan, fiyatlar
// `/api/heatmap`'ten 60'ar hisse gelir; her parça gelince harita yeniden çizilir. Seçim `vela.isi-haritasi`'nda saklanır.

import { fetchDataRefresh, fetchExplorer, fetchHeatmap } from './api.js';
import { $, element, setBoxStatus } from './dom.js';
import { decimal, isMissing, isoDay, percent } from './format.js';
import { t } from './i18n.js';
import { bindPageButton, currentPage, showPage } from './pages.js';
import { signInButton } from './sign-in.js';

const KEY = 'vela.isi-haritasi';
const CHUNK = 60; // sunucunun bir istekteki sınırı
const STALE_DAYS = 7; // en yeni hisseden bu kadar gün geride kalan fiyat (işlemi durmuş hisse) renksiz kalır
const HEADER = 18; // sektör adının yüksekliği
// [anahtar, ad, rengin doyduğu değişim (%)]
const PERIODS = [['1g', '1 gün', 3], ['1h', '1 hafta', 6], ['1a', '1 ay', 12], ['3a', '3 ay', 24], ['ybb', 'Yıl başı', 45], ['1y', '1 yıl', 45]];
const SIZES = [['deger', 'Piyasa değeri'], ['esit', 'Eşit']];
const FIRST_INDEX = { tr: 'BIST30', us: 'NASDAQ100' }; // öteki ülkelerde ilk endeks
const NEUTRAL = [64, 66, 70];
const UP = [14, 128, 110];
const DOWN = [200, 48, 52];

let openSymbol = () => {};
let tree = null;
let rows = new Map(); // seçili endeksin gelen satırları: sembol → satır
let request = 0;
const choice = { country: 'tr', index: 'BIST30', period: '1g', size: 'deger', group: '' };

/** Kareye yakın kutular (squarified treemap): `items` büyükten küçüğe [{value}]; döner [{item, x, y, width, height}]. */
export function treemap(items, x, y, width, height) {
  const boxes = [];
  let left = items.reduce((sum, item) => sum + item.value, 0);
  let start = 0;
  while (start < items.length && width > 0 && height > 0 && left > 0) {
    const side = Math.min(width, height);
    const scale = (width * height) / left;
    // Şeride, en kötü en-boy oranı bozulmadıkça bir kutu daha alınır.
    let end = start;
    let area = 0;
    let worst = Infinity;
    while (end < items.length) {
      const next = area + items[end].value * scale;
      const ratio = Math.max((side * side * items[start].value * scale) / (next * next),
        (next * next) / (side * side * items[end].value * scale));
      if (ratio > worst) break;
      worst = ratio;
      area = next;
      end += 1;
    }
    const depth = area / side;
    let offset = 0;
    for (const item of items.slice(start, end)) {
      const length = (item.value * scale) / depth;
      boxes.push(width >= height ? { item, x, y: y + offset, width: depth, height: length }
        : { item, x: x + offset, y, width: length, height: depth });
      offset += length;
      left -= item.value;
    }
    if (width >= height) { x += depth; width -= depth; } else { y += depth; height -= depth; }
    start = end;
  }
  return boxes;
}

/** Değişimin rengi: 0 gri, `limit` yüzdesinde ve ötesinde tam yeşil ya da kırmızı; değer yoksa koyu gri. */
export function heatColor(change, limit) {
  if (isMissing(change)) return 'rgb(51, 51, 51)';
  const strength = Math.min(1, Math.abs(change * 100) / limit) ** 0.75;
  const end = change >= 0 ? UP : DOWN;
  return `rgb(${NEUTRAL.map((from, i) => Math.round(from + (end[i] - from) * strength)).join(', ')})`;
}

/** Grubun değişimi: hisselerin dönem başındaki değeriyle ağırlıklı (toplam değerin değişimi). */
export function groupChange(items) {
  let now = 0;
  let before = 0;
  for (const { value, change } of items) {
    if (isMissing(change) || change <= -1) continue;
    now += value;
    before += value / (1 + change);
  }
  return before > 0 ? now / before - 1 : null;
}

function save() {
  const { country, index, period, size } = choice;
  try { localStorage.setItem(KEY, JSON.stringify({ country, index, period, size })); } catch { /* saklama kapalı */ }
}

function restore() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || '{}');
    for (const name of ['country', 'index', 'period', 'size']) {
      if (typeof saved[name] === 'string') choice[name] = saved[name];
    }
  } catch { /* bozuk kayıt: varsayılan */ }
  if (!PERIODS.some(([key]) => key === choice.period)) choice.period = '1g';
  if (!SIZES.some(([key]) => key === choice.size)) choice.size = 'deger';
}

const indicesOf = (country) => country.indices.filter((index) => index.count > 0);

/** Saklanan seçim listede yoksa ülkenin ilk endeksi. */
function currentIndex() {
  const country = tree.countries.find((item) => item.key === choice.country) ?? tree.countries[0];
  choice.country = country.key;
  const indices = indicesOf(country);
  const wanted = [choice.index, FIRST_INDEX[country.key]];
  const index = wanted.map((key) => indices.find((item) => item.key === key)).find(Boolean) ?? indices[0];
  choice.index = index.key;
  return { country, index, members: country.companies.filter((company) => company.indices.includes(index.key)) };
}

function renderChoices(box, options, selected, onSelect) {
  // Yazı burada çevrilir: harita hemen ardından ölçülür; sonradan uzayan düğmeler satır taşırıp haritayı keserdi.
  $(box).replaceChildren(...options.map(([key, label]) => {
    const button = element('button', key === selected ? 'alt-sekme secili' : 'alt-sekme', t(label));
    button.type = 'button';
    button.dataset.deger = key;
    button.setAttribute('aria-pressed', String(key === selected));
    button.addEventListener('click', () => { onSelect(key); save(); });
    return button;
  }));
}

function renderControls(country) {
  renderChoices('isi-ulkeler', tree.countries.map((item) => [item.key, item.name]), choice.country,
    (key) => { Object.assign(choice, { country: key, index: '', group: '' }); load(); });
  renderChoices('isi-endeksler', indicesOf(country).map((item) => [item.key, item.name]), choice.index,
    (key) => { Object.assign(choice, { index: key, group: '' }); load(); });
  renderChoices('isi-donemler', PERIODS, choice.period, (key) => { choice.period = key; render(); });
  renderChoices('isi-boylar', SIZES, choice.size, (key) => { choice.size = key; render(); });
}

/** Kutular: gelen hisseler; değeri bilinmeyen hisse endeksin ortanca değerini alır. */
function boxItems(members) {
  const loaded = members.filter((company) => rows.has(company.symbol))
    .map((company) => ({ company, row: rows.get(company.symbol) }));
  const own = ({ row }) => (row.market_value ? row.market_value / row.classes : null);
  const known = loaded.map(own).filter(Boolean).sort((a, b) => a - b);
  const middle = known[Math.floor(known.length / 2)] ?? 1;
  const newest = loaded.reduce((day, { row }) => (row.last_date > day ? row.last_date : day), '');
  const items = loaded.map((item) => {
    const late = !item.row.last_date || Date.parse(newest) - Date.parse(item.row.last_date) > STALE_DAYS * 86_400_000;
    return { ...item, value: choice.size === 'esit' ? 1 : own(item) ?? middle, unknown: !item.row.market_value,
      change: late ? null : item.row[choice.period] };
  });
  return { items, newest };
}

function showTip(event, { company, row }) {
  const tip = $('isi-ipucu');
  const lines = [`${company.symbol} · ${t(company.sector)}`];
  if (row.error) lines.push(t(row.error));
  else {
    const value = row.market_value ? `${decimal(row.market_value / 1e9)} ${t('milyar')} ${row.value_currency}` : t('bilinmiyor');
    lines.push(`${t('Son')}: ${decimal(row.last)} (${isoDay(row.last_date)})`, `${t('Piyasa değeri')}: ${value}`,
      PERIODS.map(([key, label]) => `${t(label)} ${percent(row[key], true)}`).join(' · '));
  }
  tip.replaceChildren(element('b', '', company.name), ...lines.map((line) => element('div', '', line)));
  tip.hidden = false;
  const box = event.currentTarget.getBoundingClientRect();
  const x = event.clientX || box.left; // klavyeyle gelince fare yeri yok
  const y = event.clientY || box.top;
  tip.style.left = `${Math.max(4, Math.min(x + 14, window.innerWidth - tip.offsetWidth - 8))}px`;
  tip.style.top = `${Math.max(4, Math.min(y + 14, window.innerHeight - tip.offsetHeight - 8))}px`;
}

const hideTip = () => { $('isi-ipucu').hidden = true; };

function place(node, box) {
  Object.assign(node.style, { left: `${box.x}px`, top: `${box.y}px`, width: `${box.width}px`, height: `${box.height}px` });
}

function stockBox(box, limit) {
  const { item, width, height } = box;
  const { symbol, name } = item.company;
  const code = symbol.replace(/\.(IS|DE|L|T)$/, '');
  const label = symbol.endsWith('.T') ? name : code; // Japon kodları sayı: ad daha okunur
  const node = element('button', 'isi-kutu');
  node.type = 'button';
  node.classList.toggle('bilinmiyor', item.unknown && choice.size === 'deger');
  node.dataset.sembol = symbol;
  node.setAttribute('aria-label', `${name} ${percent(item.change, true)}`);
  place(node, box);
  node.style.background = heatColor(item.change, limit);
  // Yazı kutuya sığdığı kadar büyür; küçülünce önce değişim, sonra ad düşer.
  const size = Math.min(30, width / (Math.max(Math.min(label.length, 10), 5.5) * 0.8), height / 2.7);
  if (size >= 8 || (width > Math.min(label.length, 7) * 6 + 2 && height > 11)) {
    const title = element('b', '', label);
    title.style.fontSize = `${Math.max(8, size)}px`;
    node.append(title);
  }
  if (size >= 8) {
    const change = element('span', '', percent(item.change, true));
    change.style.fontSize = `${Math.max(8, size * 0.72)}px`;
    node.append(change);
  }
  node.addEventListener('mousemove', (event) => showTip(event, item));
  node.addEventListener('focus', (event) => showTip(event, item));
  node.addEventListener('mouseleave', hideTip);
  node.addEventListener('blur', hideTip);
  node.addEventListener('click', () => {
    hideTip();
    showPage(null);
    openSymbol(symbol);
  });
  return node;
}

function groupBox(box, limit) {
  const node = element('div', 'isi-grup');
  const inner = { width: Math.max(0, box.width - 2), height: Math.max(0, box.height - 2) };
  place(node, { x: box.x + 1, y: box.y + 1, ...inner });
  const { name, items } = box.item;
  node.dataset.grup = name;
  const header = inner.height > 42 && inner.width > 38 ? HEADER : 0;
  if (header) {
    const title = element('button', 'isi-grup-adi', `${t(name)} ${percent(groupChange(items), true)}`);
    title.type = 'button';
    title.addEventListener('click', () => {
      choice.group = choice.group ? '' : name;
      render();
    });
    node.append(title);
  }
  node.append(...treemap(items, 0, header, inner.width, inner.height - header).map((inside) => stockBox(inside, limit)));
  return node;
}

function renderScale(limit) {
  $('isi-olcek').replaceChildren(...[-1, -2 / 3, -1 / 3, 0, 1 / 3, 2 / 3, 1].map((part) => {
    const step = element('span', '', percent((part * limit) / 100, true));
    step.style.background = heatColor((part * limit) / 100, limit);
    return step;
  }));
}

function render() {
  if (!tree) return;
  hideTip();
  const { country, index, members } = currentIndex();
  renderControls(country);
  const limit = PERIODS.find(([key]) => key === choice.period)[2];
  renderScale(limit);
  const { items, newest } = boxItems(members);
  const shown = choice.group ? items.filter(({ company }) => company.group === choice.group) : items;
  $('isi-sektor-geri').hidden = !choice.group;

  // Bütün endekste geniş sektörler, bir sektör büyütülünce onun ince sektörleri.
  const groups = new Map();
  for (const item of shown) {
    const name = choice.group ? item.company.sector : item.company.group;
    groups.set(name, [...(groups.get(name) ?? []), item]);
  }
  const sorted = [...groups].map(([name, list]) => ({ name, items: list.sort((a, b) => b.value - a.value),
    value: list.reduce((sum, item) => sum + item.value, 0) })).sort((a, b) => b.value - a.value);
  const box = $('isi-kutular');
  box.replaceChildren(...treemap(sorted, 0, 0, box.clientWidth, box.clientHeight).map((group) => groupBox(group, limit)));

  if (rows.size < members.length) {
    setBoxStatus('isi-ozet', `Yükleniyor… ${rows.size}/${members.length} hisse`, 'calisiyor');
    return;
  }
  const up = shown.filter(({ change }) => change > 0).length;
  const down = shown.filter(({ change }) => change < 0).length;
  const missing = shown.filter(({ row }) => row.error).length;
  const parts = [index.name, ...(choice.group ? [choice.group] : []), `${shown.length} hisse`, `${up} yükselen`,
    `${down} düşen`, ...(newest ? [isoDay(newest)] : []), ...(missing ? [`${missing} hissenin verisi alınamadı`] : [])];
  setBoxStatus('isi-ozet', parts.join(' · '), missing && missing === shown.length ? 'hata' : 'tamam');
}

// G-1273: hazır veri gelmiyorsa piyasa değerleri boş, fiyatlar eksik kalır; harita nedenini söyler.
const NO_ACCESS = {
  giris: 'Haritanın çoğu eksik kalabilir: hazır fiyatların ve piyasa değerlerinin inmesi için giriş yap (Ayarlar → Hesap).',
  site: 'Haritanın çoğu eksik kalabilir: hazır veri paketi sunucuda okunamıyor. Programı yöneten kişiye haber ver.',
  onay: 'Haritanın çoğu eksik kalabilir: hazır fiyatlar ve piyasa değerleri hesabın onaylanınca iner (kod: Ayarlar → Hesap).',
};

function showAccess(pack) {
  const reason = pack?.onay ? 'onay' : pack && !pack.anahtar ? (pack.anahtar_yeri === 'site' ? 'site' : 'giris') : null;
  const note = $('isi-erisim');
  note.hidden = !reason;
  note.replaceChildren(...(reason ? [element('span', '', NO_ACCESS[reason])] : []),
    ...(reason === 'giris' ? [' ', signInButton(load)] : []));
}

/** Hazır veri ilk kez iniyorsa bitene kadar bekler: beklenmezse her hisse tek tek Yahoo'dan istenirdi. */
async function dataReady(current) {
  while (current === request && currentPage() === 'isi-haritasi') {
    const pack = await fetchDataRefresh().then((state) => state.paket).catch(() => null); // okunamadı: harita yine çizilir
    if (current !== request) return false;
    showAccess(pack);
    if (typeof pack?.ilk_inis !== 'number') return true;
    setBoxStatus('isi-ozet', `Hazır veri ilk kez iniyor: ${Math.round(pack.ilk_inis / 1e6)} MB indi. Bitince harita kendiliğinden dolar.`, 'calisiyor');
    await new Promise((resolve) => { setTimeout(resolve, 2000); });
  }
  return false;
}

/** Seçili endeksin fiyatlarını parça parça ister; seçim değişince eski istek bırakılır. */
async function load() {
  const current = ++request;
  try {
    tree ??= await fetchExplorer();
    if (current !== request) return;
    rows = new Map();
    const symbols = currentIndex().members.map((company) => company.symbol);
    render();
    if (!await dataReady(current)) return;
    for (let start = 0; start < symbols.length; start += CHUNK) {
      const wanted = symbols.slice(start, start + CHUNK);
      // Gelmeyen parça ötekileri durdurmaz: hisseleri "verisi alınamadı" sayılır, Yenile yeniden ister.
      const part = await fetchHeatmap(wanted)
        .catch((error) => wanted.map((symbol) => ({ symbol, error: `Veri alınamadı: ${error.message}` })));
      if (current !== request) return;
      for (const row of part) rows.set(row.symbol, row);
      render();
    }
  } catch (error) {
    if (current === request) setBoxStatus('isi-ozet', `Isı haritası yüklenemedi: ${error.message}`, 'hata');
  }
}

export function setupHeatmapPage({ onOpenSymbol } = {}) {
  openSymbol = onOpenSymbol ?? (() => {});
  restore();
  $('isi-geri').addEventListener('click', () => showPage(null));
  $('isi-yenile').addEventListener('click', load);
  $('isi-sektor-geri').addEventListener('click', () => {
    choice.group = '';
    render();
  });
  new ResizeObserver(() => { if (currentPage() === 'isi-haritasi') render(); }).observe($('isi-kutular'));
  bindPageButton('isi-haritasi', load);
}
