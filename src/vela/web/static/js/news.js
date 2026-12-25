// Haberler → Başlıklar (11.12): resmi kurum duyuruları ve şirket bildirimleri (KAP, SEC, NSM). Arşiv bu
// bilgisayarda (news_api.py); süzme sunucuda yapılır. Başlığa tıklayınca kaynak tarayıcıda açılır.

import { fetchNews, refreshNews } from './api.js';
import { $, element, setBoxStatus } from './dom.js';
import { bindPageButton, showPage } from './pages.js';
import { formatMoment } from './clock.js';
import { headlineText } from './format.js';
import { openSignIn } from './sign-in.js';

const LIMIT = 500;
const KIND_NAMES = { resmi: 'Resmi', sirket: 'Şirket', sosyal: 'Sosyal' };
const page = { getSymbol: () => '', request: 0, filled: false };

function setStatus(text, kind) {
  setBoxStatus('basliklar-durum', text, kind);
}

/** Satırın zamanı: "11.12.2026 09:15" (Ayarlar → Saat); bozuk zaman aynen yazılır. */
export function newsTime(value) {
  const moment = new Date(value);
  return Number.isNaN(moment.getTime()) ? String(value ?? '') : formatMoment(moment, { dateStyle: 'short', timeStyle: 'short' });
}

function newsRow(row) {
  const tr = element('tr');
  const link = element('a', 'baslik-baglanti', headlineText(row));
  link.href = row.url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  link.setAttribute('translate', 'no'); // haber başlığı veridir, çevrilmez
  const title = element('td');
  title.append(link);
  tr.dataset.kaynak = row.source;
  const time = element('td', 'soluk-not', row.time_is_first_seen ? `≈ ${newsTime(row.time)}` : newsTime(row.time));
  if (row.time_is_first_seen) time.append(element('div', 'ilk-gorulme', 'ilk görülme'));
  if (row.time_is_first_seen) time.title = 'Kaynak yayın saati vermedi: ilk görüldüğü an'; // G-1244
  tr.append(time, element('td', '', KIND_NAMES[row.kind] ?? row.kind),
    element('td', 'soluk-not', row.source_title), title);
  return tr;
}

function fillFilters(data) {
  if (page.filled) return;
  page.filled = true;
  for (const [code, name] of Object.entries(data.kinds ?? {})) $('basliklar-tur').append(new Option(KIND_NAMES[code] ?? name, code));
  for (const source of data.sources ?? []) $('basliklar-kaynak').append(new Option(source.title, source.code));
}

async function load() {
  const mine = ++page.request;
  const symbol = page.getSymbol();
  $('basliklar-sembol-adi').textContent = symbol ? `Sadece ${symbol}` : 'Sadece seçili sembol';
  const params = {
    q: $('basliklar-ara').value.trim(), kind: $('basliklar-tur').value, source: $('basliklar-kaynak').value,
    symbol: $('basliklar-sembol').checked ? symbol : '', limit: LIMIT,
  };
  try {
    const data = await fetchNews(params);
    if (mine !== page.request) return;
    fillFilters(data);
    $('basliklar-giris').hidden = data.archive_key !== false; // G-914
    const body = $('basliklar-tablosu').querySelector('tbody');
    if (data.rows.length) {
      body.replaceChildren(...data.rows.map(newsRow));
    } else {
      const cell = element('td', 'soluk-not', data.total === 0 && !params.q && !params.kind && !params.source && !params.symbol
        ? 'Arşivde başlık yok. "Başlıkları güncelle"ye bas.' : 'Bu süzgeçle başlık yok.');
      cell.colSpan = 4;
      const tr = element('tr');
      tr.append(cell);
      body.replaceChildren(tr);
    }
    $('basliklar-sayilar').textContent = data.total > data.rows.length
      ? `${data.total} başlık (en yeni ${data.rows.length} gösteriliyor)` : `${data.total} başlık`;
    return data;
  } catch (error) {
    if (mine !== page.request) return;
    setStatus(`Başlıklar okunamadı: ${error.message}`, 'hata');
  }
}

async function refresh() {
  const button = $('basliklar-guncelle');
  button.disabled = true;
  setStatus('Başlıklar güncelleniyor… (kaynaklar sırayla okunur)', 'calisiyor');
  try {
    const result = await refreshNews();
    setStatus([result.note, result.warning].filter(Boolean).join(' · '), result.warning ? 'hata' : 'tamam');
    await load();
  } catch (error) {
    setStatus(`Başlıklar güncellenemedi: ${error.message}`, 'hata');
  } finally {
    button.disabled = false;
  }
}

export function setupNewsPage({ getSymbol }) {
  page.getSymbol = getSymbol;
  bindPageButton('basliklar', async () => {
    const data = await load();
    if (data?.stale && !$('basliklar-guncelle').disabled) refresh(); // G-1051: eski liste düğme beklemez
  });
  $('basliklar-geri').addEventListener('click', () => showPage(null));
  $('basliklar-guncelle').addEventListener('click', refresh);
  $('basliklar-giris-gir').addEventListener('click', () => openSignIn(() => load()));
  let timer = null;
  $('basliklar-ara').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(load, 250); });
  $('basliklar-ara').addEventListener('keydown', (event) => event.stopPropagation()); // harfler grafik kısayoluna gitmesin
  for (const id of ['basliklar-tur', 'basliklar-kaynak', 'basliklar-sembol']) $(id).addEventListener('change', load);
}
