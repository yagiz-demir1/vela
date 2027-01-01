// Haberler → Başlıklar (11.12; ekran G-1991): resmî kurum duyuruları ve şirket bildirimleri (KAP, SEC, NSM), en yeni üstte ve
// güne göre bölümlü. Arşiv bu bilgisayarda (news_api.py); süzme sunucuda yapılır. Satır kaynağı tarayıcıda açar.
// "Kaynaklar" görünümü (G-1990) news-sources.js'te.

import { fetchNews, refreshNews } from './api.js';
import { dayKey } from './calendar.js';
import { formatMoment, shownZone } from './clock.js';
import { $, element, messageRow, setBoxStatus } from './dom.js';
import { ownText } from './event-parts.js';
import { headlineText } from './format.js';
import { t } from './i18n.js';
import { dot, optionList, pressButton, showPanel } from './panel-parts.js';
import { dayRow, numberText } from './news-days.js';
import { loadSources, setupSources } from './news-sources.js';
import { bindPageButton } from './pages.js';
import { openSignIn } from './sign-in.js';

const LIMIT = 500;
const COLUMNS = 5;
const KINDS = { resmi: ['Resmi', 'var(--ozet-1)'], sirket: ['Şirket', 'var(--ozet-2)'], sosyal: ['Sosyal', 'var(--ozet-3)'] };
const EMPTY = { kind: '', source: '', q: '', own: false };
const page = { getSymbol: () => '', filters: { ...EMPTY }, request: 0, shown: 0, lastDay: '', data: null, open: false, sources: false, failed: false };

const setStatus = (text, kind) => setBoxStatus('basliklar-durum', text, kind);
const colorOf = (kind) => KINDS[kind]?.[1] ?? 'var(--soluk)';

/** Başlık ve şirket kodu: şirket bildiriminin ilk kelimesi koddur. "Konu: Konu" gibi yinelenen başlık bir kez yazılır. */
export function headlineParts(row) {
  const text = headlineText(row);
  if (row.kind !== 'sirket') return ['', text];
  const [, code, rest] = /^(\S+)\s+(.+)$/s.exec(text) ?? [null, '', text];
  return [code, rest.replace(/^(.+): \1$/s, '$1')];
}

function newsRow(row) {
  const [code, text] = headlineParts(row);
  const tr = element('tr');
  tr.dataset.kaynak = row.source;
  const time = formatMoment(new Date(row.time), { hour: '2-digit', minute: '2-digit' });
  const when = ownText('td', '', row.time_is_first_seen ? `≈ ${time}` : time);
  if (row.time_is_first_seen) when.title = t('Kaynak yayın saati vermedi: ilk görüldüğü an'); // G-1244
  const mark = element('td');
  mark.append(dot(colorOf(row.kind)));
  mark.title = KINDS[row.kind]?.[0] ?? row.kind;
  const link = ownText('a', '', text); // haber başlığı veridir, çevrilmez
  Object.assign(link, { href: row.url, target: '_blank', rel: 'noopener noreferrer', title: text });
  const title = element('td', 'olay');
  title.append(link);
  const source = element('td', 'kaynak', row.source_title);
  source.title = row.source_title;
  tr.append(when, mark, ownText('td', 'kod', code), title, source);
  return tr;
}

function listRows(data) {
  return data.rows.flatMap((row) => {
    const day = dayKey(new Date(row.time));
    const fresh = day !== page.lastDay;
    page.lastDay = day;
    return fresh ? [dayRow(day, data.days[day] ?? 0, COLUMNS), newsRow(row)] : [newsRow(row)];
  });
}

// --- Süzgeçler ----------------------------------------------------------------------------------------------------------

function drawFilters() {
  const { filters, data } = page;
  const symbol = page.getSymbol();
  $('basliklar-sembol').textContent = symbol ? `Sadece ${symbol}` : 'Sadece seçili sembol';
  $('basliklar-sembol').setAttribute('aria-pressed', String(filters.own));
  $('basliklar-temizle').hidden = Object.keys(EMPTY).every((key) => !filters[key]);
  const chosen = data?.sources.find((source) => source.code === filters.source);
  $('basliklar-kaynak').firstElementChild.textContent = chosen?.title ?? 'Kaynak';
  $('basliklar-kaynak').classList.toggle('secili', Boolean(chosen));
  if (!data) return;
  const kinds = Object.keys(data.kinds).filter((code) => code !== 'sosyal' || data.kind_counts[code] || filters.kind === code);
  const all = Object.values(data.kind_counts).reduce((sum, n) => sum + n, 0);
  const focused = document.activeElement?.closest('#basliklar-tur [data-kod]')?.dataset.kod;
  $('basliklar-tur').replaceChildren(...['', ...kinds].map((code) => {
    const button = pressButton(filters.kind === code, () => change({ kind: code }), element('span', '', code ? KINDS[code][0] : 'Hepsi'),
      ownText('small', '', numberText(code ? data.kind_counts[code] ?? 0 : all)));
    button.dataset.kod = code;
    return button;
  }));
  if (focused !== undefined) $('basliklar-tur').querySelector(`[data-kod="${CSS.escape(focused)}"]`)?.focus();
}

function drawPanel() {
  const { data, filters } = page;
  if (!page.open || !data) { showPanel('basliklar', '', null); return; }
  const items = data.sources.map((source) => ({ ...source, n: data.source_counts[source.code] ?? 0 })).sort((a, b) => b.n - a.n);
  const kindOf = new Map(items.map((item) => [item.code, item.kind]));
  showPanel('basliklar', 'kaynak', optionList(items, {
    chosen: filters.source, numberText, color: (code) => colorOf(kindOf.get(code)),
    onPick: (code) => { page.open = false; change({ source: code }); $('basliklar-kaynak').focus(); },
  }));
}

function change(next) {
  Object.assign(page.filters, next);
  drawFilters();
  drawPanel();
  load();
}

function togglePanel() {
  page.open = !page.open;
  drawPanel();
}

// --- Liste --------------------------------------------------------------------------------------------------------------

function setUpdated(text = '') {
  const moment = new Date(page.data?.updated || NaN);
  $('basliklar-guncellendi').textContent = text || (Number.isNaN(moment.getTime()) ? ''
    : formatMoment(moment, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }));
}

async function load({ more = false } = {}) {
  const mine = ++page.request;
  const { own, ...filters } = page.filters;
  if (!more) $('basliklar-daha').hidden = true; // yeni liste gelmeden basılırsa iki süzgecin satırları karışırdı
  try {
    const data = await fetchNews({ ...filters, symbol: own ? page.getSymbol() : '', zone: shownZone(), limit: LIMIT, offset: more ? page.shown : 0 });
    if (mine !== page.request) return null;
    page.data = data;
    if (page.failed) setStatus('');
    page.failed = false;
    $('basliklar-giris').hidden = data.archive_key !== false; // G-914
    if (!more) page.lastDay = '';
    page.shown = (more ? page.shown : 0) + data.rows.length;
    const body = $('basliklar-tablosu').tBodies[0];
    const bare = Object.keys(EMPTY).every((key) => !page.filters[key]);
    if (more) body.append(...listRows(data));
    else body.replaceChildren(...(data.rows.length ? listRows(data) : [messageRow(bare ? 'Arşivde başlık yok. Sağ üstteki düğmeyle güncelle.' : 'Bu süzgeçle başlık yok.', COLUMNS)]));
    $('basliklar-tablosu').dataset.toplam = String(data.total);
    $('basliklar-daha').hidden = !(data.total > page.shown);
    if ($('basliklar-guncelle').dataset.durum !== 'calisiyor') setUpdated();
    drawFilters();
    if (page.open && !$('basliklar-panel').contains(document.activeElement)) drawPanel();
    return data;
  } catch (error) {
    if (mine !== page.request) return null;
    page.failed = true;
    setStatus(`Başlıklar okunamadı: ${error.message}`, 'hata');
    return null;
  }
}

async function refresh() {
  const button = $('basliklar-guncelle');
  button.disabled = true;
  button.dataset.durum = 'calisiyor';
  setStatus('');
  page.failed = false;
  setUpdated('Güncelleniyor…');
  try {
    const result = await refreshNews();
    setStatus([result.note, result.warning].filter(Boolean).join(' · '), result.warning ? 'hata' : 'tamam');
    await Promise.all([load(), loadSources()]);
  } catch (error) {
    setStatus(`Başlıklar güncellenemedi: ${error.message}`, 'hata');
  } finally {
    button.disabled = false;
    delete button.dataset.durum;
    setUpdated();
  }
}

function showView(sources) {
  page.sources = sources;
  for (const button of document.querySelectorAll('[data-baslik-gorunumu]')) {
    button.setAttribute('aria-pressed', String((button.dataset.baslikGorunumu === 'kaynaklar') === sources));
  }
  for (const node of document.querySelectorAll('#basliklar [data-gorunum]')) node.hidden = (node.dataset.gorunum === 'kaynaklar') !== sources;
  if (sources) loadSources();
}

function setupSearch() {
  let timer = null;
  const input = $('basliklar-ara');
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => change({ q: input.value.trim() }), 250); });
  input.addEventListener('keydown', (event) => event.stopPropagation()); // harfler grafik kısayoluna gitmesin
  $('basliklar-temizle').addEventListener('click', () => {
    clearTimeout(timer);
    input.value = '';
    page.open = false;
    change({ ...EMPTY });
  });
}

export function setupNewsPage({ getSymbol }) {
  page.getSymbol = getSymbol;
  bindPageButton('basliklar', async () => {
    loadSources(); // "Kaynaklar" düğmesindeki sayı
    const data = await load();
    if (data?.stale && !$('basliklar-guncelle').disabled) refresh(); // G-1051: eski liste düğme beklemez
  });
  setupSources();
  setupSearch();
  for (const button of document.querySelectorAll('[data-baslik-gorunumu]')) button.addEventListener('click', () => showView(button.dataset.baslikGorunumu === 'kaynaklar'));
  $('basliklar-guncelle').addEventListener('click', refresh);
  $('basliklar-giris-gir').addEventListener('click', () => openSignIn(() => load()));
  $('basliklar-kaynak').addEventListener('click', togglePanel);
  $('basliklar-sembol').addEventListener('click', () => change({ own: !page.filters.own }));
  $('basliklar-daha').addEventListener('click', () => load({ more: true }));
  $('basliklar').addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || !page.open) return;
    event.stopPropagation();
    togglePanel();
    $('basliklar-kaynak').focus();
  });
}
