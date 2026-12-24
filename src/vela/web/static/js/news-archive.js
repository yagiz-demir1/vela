// Haberler → Haber arşivi (G-784, 18.12: "haber kısmına arşiv ekleyelim ve kodu olan haberlerin içi
// açılmasın şimdilik ama tarih sıralamayla orda dursun"). Veri paketindeki sınıflanmış başlıklar en yeni üstte;
// her başlık kendi satırı, satırın içi (özet, aynı olayın diğer başlıkları) açılmaz. Süzme sunucuda (news_api.py).
// G-826: başlığın olayını kaç kuruluşun yazdığı sütunda; "En az N kuruluş" süzgeci (önem kuralı, G-819) varsayılan
// kapalı, seçim saklanır; modelin "Sadece önemli" süzgecinden ayrıdır.
// G-803: arşivin içerik listesindeki tarama durumu (sorunlu kaynaklar, kaydın eksik olduğu dönemler) üstte uyarı
// kutusu olur; sorun yoksa görünmez.

import { autoRefreshNewsArchive, fetchArchiveSummary, fetchNewsArchive, refreshNewsArchive } from './api.js';
import { $, element, setBoxStatus } from './dom.js';
import { bindPageButton, showPage } from './pages.js';
import { newsTime } from './news.js';
import { dayStart } from './clock.js';
import { isoDay } from './format.js';
import { t } from './i18n.js';
import { ARCHIVE_MISSING, signInButton } from './sign-in.js';

const STEP = 500;
const MAX_ROWS = 2000; // API'nin tek seferde verdiği en çok satır
const page = { request: 0, shown: 0, filled: false, period: 'day', summaryRequest: 0 };
const SVG = 'http://www.w3.org/2000/svg';
const OTHER_TYPES = '_diger_turler';
const WIDE_KEY = 'vela.haberArsiviGenis';

function storedWide() {
  try { return localStorage.getItem(WIDE_KEY) === '1'; } catch { return false; }
}

function storeWide(on) {
  try { localStorage.setItem(WIDE_KEY, on ? '1' : '0'); } catch { /* saklanamazsa sadece bu açılışta geçerli */ }
}

// --- Özet grafik (18.12): dönem başına önemli başlık sayısı, olay türüne göre yığılmış çubuk -------------------

function svgNode(tag, attributes = {}) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, String(value));
  return node;
}

/** Türün rengi: sırası sabit (en çok görülen ilk renk), "Diğer türler" gri. */
function seriesColor(code, index) {
  return code === OTHER_TYPES ? 'var(--ozet-diger)' : `var(--ozet-${index + 1})`;
}

function drawSummary(data) {
  const box = $('haber-arsivi-ozet');
  box.hidden = !data.periods.length;
  if (!data.periods.length) return;
  const legend = $('haber-arsivi-lejant');
  legend.replaceChildren(...data.series.map((item, i) => {
    const entry = element('span');
    const swatch = element('i');
    swatch.style.background = seriesColor(item.code, i);
    entry.append(swatch, document.createTextNode(item.title));
    return entry;
  }));
  const svg = $('haber-arsivi-grafik');
  const width = Math.max(300, svg.clientWidth || 800);
  const height = 120;
  const left = 34;
  const bottom = 16;
  const top = 6;
  const plot = height - bottom - top;
  const max = Math.max(1, ...data.totals);
  const slot = (width - left) / data.periods.length;
  const bar = Math.max(2, Math.min(28, slot - 4));
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  const hits = []; // dönem başına görünmez alan: çubukların altında, çubuğun kendi ipucu önce gelir
  const nodes = [svgNode('line', { class: 'eksen', x1: left, x2: width, y1: top + plot, y2: top + plot })];
  for (const value of [max, Math.round(max / 2)]) {
    const y = top + plot - (value / max) * plot;
    const label = svgNode('text', { x: left - 4, y: y + 3, 'text-anchor': 'end' });
    label.textContent = String(value);
    nodes.push(label, svgNode('line', { class: 'eksen', x1: left, x2: width, y1: y, y2: y, 'stroke-dasharray': '2 3' }));
  }
  const labelEvery = Math.ceil(data.periods.length / Math.max(1, Math.floor((width - left) / 70)));
  data.periods.forEach((period, p) => {
    const x = left + p * slot + (slot - bar) / 2;
    let y = top + plot;
    data.series.forEach((item, i) => {
      const count = item.counts[p];
      if (!count) return;
      const h = Math.max(1, (count / max) * plot - 1); // 1 px boşluk: yığılmış parçalar ayrı görünsün
      y -= (count / max) * plot;
      const rect = svgNode('rect', { x, y, width: bar, height: h, rx: 1.5, fill: seriesColor(item.code, i) });
      const tip = svgNode('title');
      tip.textContent = `${isoDay(period)} · ${item.title} · ${count}`;
      rect.append(tip);
      nodes.push(rect);
    });
    const hit = svgNode('rect', { x: left + p * slot, y: top, width: slot, height: plot, fill: 'transparent' });
    hit.dataset.donem = period;
    const total = svgNode('title');
    total.textContent = `${isoDay(period)} · ${data.totals[p]} önemli başlık`;
    hit.append(total);
    hits.push(hit);
    if (p % labelEvery === 0) {
      const label = svgNode('text', { x: left + p * slot + slot / 2, y: height - 4, 'text-anchor': 'middle' });
      label.textContent = isoDay(period);
      nodes.push(label);
    }
  });
  svg.replaceChildren(...hits, ...nodes);
  svg.dataset.donemSayisi = String(data.periods.length);
}

async function loadSummary() {
  const mine = ++page.summaryRequest;
  try {
    const data = await fetchArchiveSummary(page.period);
    if (mine !== page.summaryRequest) return;
    drawSummary(data);
  } catch {
    if (mine === page.summaryRequest) $('haber-arsivi-ozet').hidden = true; // özet olmadan liste çalışır
  }
}

function setPeriod(period) {
  page.period = period;
  for (const button of document.querySelectorAll('[data-ozet-donem]')) {
    button.setAttribute('aria-pressed', String(button.dataset.ozetDonem === period));
  }
  loadSummary();
}

// --- Tarama durumu (G-803) -------------------------------------------------------------------------------------------

const FEED_STATUS = { hata: 'okunamıyor', aksak: 'aksıyor', sessiz: 'sessiz', tasma: 'taşıyor' };

function feedItem(feed) {
  const item = element('span', 'arsiv-sorun');
  item.dataset.durum = feed.status;
  if (feed.error) { // ham hata (ör. "ValueError: …") kullanıcıya bir şey söylemez; konsolda durur (G-1374)
    item.title = 'Kaynağın haber listesi son taramada okunamadı; sonraki taramada yeniden denenir.';
    console.info(`Haber kaynağı ${feed.code}: ${feed.error}`);
  }
  const name = element('b', '', feed.title || feed.code); // "(İngilizce)" gibi ekler sözlükte
  item.append(name, element('span', '', FEED_STATUS[feed.status] ?? feed.status));
  const [bad, total] = String(feed.detail || '').split('/');
  const detail = feed.status === 'aksak' && total ? `${bad}/${total} okuma hatalı`
    : feed.status === 'tasma' && total ? `${bad}/${total} okumada liste tümüyle yenilendi`
      : feed.since ? `${newsTime(feed.since)} tarihinden beri` : '';
  if (detail) item.append(element('span', 'soluk-not', detail));
  return item;
}

function gapItem(gap) {
  const item = element('span', 'arsiv-sorun');
  item.append(element('span', '', `${newsTime(gap.start_utc)} – ${gap.end_utc ? newsTime(gap.end_utc) : '…'}`));
  if (gap.note) {
    item.append(element('span', 'soluk-not', gap.note)); // G-1388: bilinen kesintinin notu sözlükte çevrilir
  }
  return item;
}

function drawScanStatus(status) {
  const feeds = status?.feeds ?? [];
  const gaps = status?.gaps ?? [];
  for (const [id, items] of [['haber-arsivi-kaynak-sorunlari', feeds.map(feedItem)],
    ['haber-arsivi-bosluklar', gaps.map(gapItem)]]) {
    const box = $(id);
    box.replaceChildren(box.firstElementChild, ...items); // ilk öğe sabit etiket
    box.hidden = !items.length;
  }
  $('haber-arsivi-saglik').hidden = !feeds.length && !gaps.length;
}

function setStatus(text, kind) {
  setBoxStatus('haber-arsivi-durum', text, kind);
}

function archiveRow(row) {
  const tr = element('tr');
  tr.dataset.tur = row.type;
  if (row.important) tr.dataset.onemli = '1';
  const link = element('a', 'baslik-baglanti', row.title);
  if (row.url) link.href = row.url; // sunucu sadece http(s) adresi gönderir
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  link.setAttribute('translate', 'no'); // haber başlığı veridir, çevrilmez
  const title = element('td', 'olay');
  title.append(link);
  const source = element('td', 'soluk-not', t(row.source));
  source.setAttribute('translate', 'no'); // kaynak adı veridir
  const orgs = element('td', 'kurulus', row.orgs ? String(row.orgs) : '');
  tr.append(element('td', 'gun', newsTime(row.time)), element('td', '', row.type_title),
    element('td', 'soluk-not', row.region_title), source, orgs, title);
  return tr;
}

function fillFilters(data) {
  if (page.filled || data.missing) return;
  page.filled = true;
  // G-1054: ad sayıdan önce çevrilir; "{} ({})" kalıbı parantezli adı ("Elendi (spor, …)") yanlış yerden bölüyor
  const named = (items) => items.map((item) => new Option(`${t(item.title)} (${item.n})`, item.code));
  setOptions('haber-arsivi-tur', named(data.types));
  setOptions('haber-arsivi-bolge', named(data.regions));
  setOptions('haber-arsivi-kaynak', data.sources.map((source) => new Option(t(source), source)));
}

// Listeyi yeniler ("Hepsi" kalır); seçim yeni listede de varsa korunur.
function setOptions(id, options) {
  const select = $(id);
  const chosen = select.value;
  select.length = 1;
  select.append(...options);
  if (options.some((option) => option.value === chosen)) select.value = chosen;
}

function message(text) {
  const cell = element('td', 'soluk-not', text);
  cell.colSpan = 6;
  const tr = element('tr');
  tr.append(cell);
  return tr;
}

async function load({ more = false, keep = false } = {}) {
  const mine = ++page.request;
  const params = {
    q: $('haber-arsivi-ara').value.trim(), type: $('haber-arsivi-tur').value, region: $('haber-arsivi-bolge').value,
    source: $('haber-arsivi-kaynak').value, important: $('haber-arsivi-onemli').checked,
    wide: $('haber-arsivi-genis').checked,
    // G-1385: gün, ekrandaki saatin günüdür (Ayarlar → Saat); bitiş günü de listededir
    since: $('haber-arsivi-baslangic').value && dayStart($('haber-arsivi-baslangic').value),
    until: $('haber-arsivi-bitis').value && dayStart($('haber-arsivi-bitis').value, 1),
    limit: keep ? Math.min(Math.max(page.shown, STEP), MAX_ROWS) : STEP, // keep: gösterilen satır sayısı kalır
    offset: more ? page.shown : 0,
  };
  try {
    const data = await fetchNewsArchive(params);
    if (mine !== page.request) return;
    fillFilters(data);
    if (!more) drawScanStatus(data.status);
    if (data.wide_orgs) $('haber-arsivi-genis-etiket').querySelector('span').textContent = `En az ${data.wide_orgs} kuruluş`;
    const body = $('haber-arsivi-tablosu').querySelector('tbody');
    page.shown = (more ? page.shown : 0) + data.rows.length; // "Daha eski başlıklar": sonraki sayfa alta eklenir
    if (data.missing) {
      const row = message(ARCHIVE_MISSING[data.missing] ?? data.missing);
      if (data.missing === 'giris') row.firstChild.append(' ', signInButton(() => { load(); loadSummary(); }));
      body.replaceChildren(row);
    }
    else if (more) body.append(...data.rows.map(archiveRow));
    else if (data.rows.length) body.replaceChildren(...data.rows.map(archiveRow));
    else body.replaceChildren(message('Bu süzgeçle başlık yok.'));
    $('haber-arsivi-sayilar').textContent = data.missing ? ''
      : data.total > page.shown ? `${data.total} başlık (en yeni ${page.shown} gösteriliyor)`
        : `${data.total} başlık`;
    $('haber-arsivi-daha').hidden = !(data.total > page.shown);
  } catch (error) {
    if (mine !== page.request) return;
    setStatus(`Haber arşivi okunamadı: ${error.message}`, 'hata');
  }
}

async function refresh() {
  const button = $('haber-arsivi-guncelle');
  button.disabled = true;
  setStatus('Veri paketi eşitleniyor…', 'calisiyor');
  try {
    const result = await refreshNewsArchive();
    setStatus(result.error ? `Eşitlenemedi: ${result.error}` : 'Arşiv güncel.', result.error ? 'hata' : 'tamam');
    page.filled = false;
    for (const id of ['haber-arsivi-tur', 'haber-arsivi-bolge', 'haber-arsivi-kaynak']) $(id).length = 1;
    await Promise.all([load(), loadSummary()]);
  } catch (error) {
    setStatus(`Eşitlenemedi: ${error.message}`, 'hata');
  } finally {
    button.disabled = false;
  }
}

// G-1051: eskiyen arşiv sayfa açılınca eşitlenir; yeni dosya geldiyse liste yeniden okunur (süzgeçler ve alta
// eklenen sayfalar kalır).
async function autoRefresh() {
  try {
    if (!(await autoRefreshNewsArchive()).updated) return;
    page.filled = false; // süzgeç listeleri yeni verinin türleri ve sayılarıyla yeniden kurulur
    await Promise.all([load({ keep: true }), loadSummary()]);
  } catch { /* kendiliğinden deneme sessizdir; "Arşivi güncelle" hatayı yazar */ }
}

export function setupNewsArchivePage() {
  bindPageButton('haber-arsivi', () => { load(); loadSummary(); autoRefresh(); });
  for (const button of document.querySelectorAll('[data-ozet-donem]')) {
    button.addEventListener('click', () => setPeriod(button.dataset.ozetDonem));
  }
  $('haber-arsivi-geri').addEventListener('click', () => showPage(null));
  $('haber-arsivi-guncelle').addEventListener('click', refresh);
  $('haber-arsivi-daha').addEventListener('click', () => load({ more: true }));
  let timer = null;
  $('haber-arsivi-ara').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(load, 250); });
  $('haber-arsivi-ara').addEventListener('keydown', (event) => event.stopPropagation()); // harfler grafik kısayoluna gitmesin
  $('haber-arsivi-genis').checked = storedWide();
  $('haber-arsivi-genis').addEventListener('change', (event) => storeWide(event.target.checked));
  for (const id of ['haber-arsivi-tur', 'haber-arsivi-bolge', 'haber-arsivi-kaynak', 'haber-arsivi-onemli',
    'haber-arsivi-genis',    'haber-arsivi-baslangic', 'haber-arsivi-bitis']) $(id).addEventListener('change', () => load());
}
