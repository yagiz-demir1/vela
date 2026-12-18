// Haberler → Haber arşivi (G-784, Yağız 18.12: "haber kısmına arşiv ekleyelim ve kodu olan haberlerin içi
// açılmasın şimdilik ama tarih sıralamayla orda dursun"). Veri paketindeki sınıflanmış başlıklar en yeni üstte;
// her başlık kendi satırı, satırın içi (özet, aynı olayın diğer başlıkları) açılmaz. Süzme sunucuda (news_api.py).

import { fetchNewsArchive, refreshNewsArchive } from './api.js';
import { $, element, setBoxStatus } from './dom.js';
import { bindPageButton, showPage } from './pages.js';
import { newsTime } from './news.js';

const STEP = 500;
const MISSING = {
  anahtar: 'Haber arşivi yok: veri anahtarı yok (anahtarlar.env → VELA_VERI_ANAHTARI). Arşiv gizli veri deposundan iner.',
  inmedi: 'Haber arşivi henüz inmedi. "Arşivi güncelle"ye bas ya da biraz sonra yeniden aç.',
};
const page = { request: 0, shown: 0, filled: false };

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
  const source = element('td', 'soluk-not', row.source);
  source.setAttribute('translate', 'no'); // kaynak adı veridir
  tr.append(element('td', 'gun', newsTime(row.time)), element('td', '', row.type_title),
    element('td', 'soluk-not', row.region_title), source, title);
  return tr;
}

function fillFilters(data) {
  if (page.filled || data.missing) return;
  page.filled = true;
  for (const item of data.types) $('haber-arsivi-tur').append(new Option(`${item.title} (${item.n})`, item.code));
  for (const item of data.regions) $('haber-arsivi-bolge').append(new Option(`${item.title} (${item.n})`, item.code));
  for (const source of data.sources) $('haber-arsivi-kaynak').append(new Option(source, source));
}

function message(text) {
  const cell = element('td', 'soluk-not', text);
  cell.colSpan = 5;
  const tr = element('tr');
  tr.append(cell);
  return tr;
}

async function load({ more = false } = {}) {
  const mine = ++page.request;
  const params = {
    q: $('haber-arsivi-ara').value.trim(), type: $('haber-arsivi-tur').value, region: $('haber-arsivi-bolge').value,
    source: $('haber-arsivi-kaynak').value, important: $('haber-arsivi-onemli').checked,
    since: $('haber-arsivi-baslangic').value, until: $('haber-arsivi-bitis').value, limit: STEP,
    offset: more ? page.shown : 0,
  };
  try {
    const data = await fetchNewsArchive(params);
    if (mine !== page.request) return;
    fillFilters(data);
    const body = $('haber-arsivi-tablosu').querySelector('tbody');
    page.shown = (more ? page.shown : 0) + data.rows.length; // "Daha eski başlıklar": sonraki sayfa alta eklenir
    if (data.missing) body.replaceChildren(message(MISSING[data.missing] ?? data.missing));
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
    await load();
  } catch (error) {
    setStatus(`Eşitlenemedi: ${error.message}`, 'hata');
  } finally {
    button.disabled = false;
  }
}

export function setupNewsArchivePage() {
  bindPageButton('haber-arsivi', () => load());
  $('haber-arsivi-geri').addEventListener('click', () => showPage(null));
  $('haber-arsivi-guncelle').addEventListener('click', refresh);
  $('haber-arsivi-daha').addEventListener('click', () => load({ more: true }));
  let timer = null;
  $('haber-arsivi-ara').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(load, 250); });
  $('haber-arsivi-ara').addEventListener('keydown', (event) => event.stopPropagation()); // harfler grafik kısayoluna gitmesin
  for (const id of ['haber-arsivi-tur', 'haber-arsivi-bolge', 'haber-arsivi-kaynak', 'haber-arsivi-onemli',
    'haber-arsivi-baslangic', 'haber-arsivi-bitis']) $(id).addEventListener('change', () => load());
}
