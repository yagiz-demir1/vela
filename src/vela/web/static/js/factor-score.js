// Teknik temel puanlama (G-931, Yağız 22.12): Faktör testleri sayfasının orta sekmesi. Listenin bugünkü hisseleri 69
// üzerinden puanlanır (46 temel, 23 teknik; hesap sunucuda, engine/score.py). Temel, teknik ve toplam ayrı sütunlarda
// durur; sıralama hangi puana göre istenirse sunucuya gitmeden değişir. Test değildir, deneme sayılmaz.

import { postFactorScore } from './api.js';
import { decimal, isMissing, isoDay, percent } from './format.js';
import { $, element, setBoxStatus } from './dom.js';
import { locale } from './i18n.js';

const LIST_KEY = 'vela.puan.liste';
const POINTS = ['toplam', 'temel', 'teknik', 'ucuzluk', 'kalite'];
const PERCENT = new Set(['net_marj', 'brut_varlik', 'momentum']);
const pointFormat = new Intl.NumberFormat(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });

let last = null; // son cevap: sıralama değişince yeniden çizilir

const setStatus = (text, kind) => setBoxStatus('puan-durum', text, kind);

/** Hisse listelerini doldurur (faktör testiyle aynı listeler); son seçilen liste hatırlanır. */
export function fillScoreLists(lists) {
  $('puan-liste').replaceChildren(...lists.map((item) => new Option(`${item.name} (${item.count})`, item.name)));
  let saved = null;
  try { saved = localStorage.getItem(LIST_KEY); } catch { /* saklama kapalı */ }
  if (lists.some((item) => item.name === saved)) $('puan-liste').value = saved;
}

function comparison(share) {
  if (share === 1) return 'Sektör';
  return share === 0 ? 'Liste' : 'Karışık';
}

function measuresCell(measures) {
  const cell = element('td', 'sol puan-olculeri');
  measures.forEach((item, index) => {
    if (index) cell.append(' · ');
    const value = PERCENT.has(item.key) && !isMissing(item.value) ? percent(item.value / 100) : decimal(item.value);
    const part = element('span', 'girdi');
    part.dataset.olcu = item.key;
    part.append(element('span', '', item.title), ': ', element('b', '', value));
    cell.append(part);
  });
  return cell;
}

function render() {
  if (!last) return;
  const order = $('puan-sira').value;
  const rows = [...last.rows].sort((a, b) => b[order] - a[order] || a.symbol.localeCompare(b.symbol));
  $('puan-baslik').textContent = `${last.universe} · bugünkü puanlar (${isoDay(last.day)})`;
  $('puan-tablosu').tBodies[0].replaceChildren(...rows.map((row, index) => {
    const tr = element('tr');
    tr.dataset.sembol = row.symbol;
    tr.append(
      element('td', '', String(index + 1)),
      element('td', 'sol', row.symbol),
      element('td', 'sol', row.sector ?? '–'),
      ...POINTS.map((key) => {
        const cell = element('td', key === order ? 'secili-puan' : '', pointFormat.format(row[key]));
        cell.dataset.puan = key;
        return cell;
      }),
      element('td', 'sol', comparison(row.sektor_ici)),
      measuresCell(row.measures),
    );
    return tr;
  }));
  const missing = Object.entries(last.missing);
  $('puan-eksik').textContent = missing.length
    ? `Puanlanmayan ${missing.length} hisse: ${missing.map(([symbol]) => symbol).join(', ')}` : '';
  $('puan-eksik').title = missing.map(([symbol, reason]) => `${symbol}: ${reason}`).join('\n');
  $('puan-notlar').replaceChildren(...last.notes.map((text) => element('p', 'not', text)));
}

async function run() {
  const universe = $('puan-liste').value;
  if (!universe) {
    setStatus('Bir liste seç.', 'hata');
    return;
  }
  try { localStorage.setItem(LIST_KEY, universe); } catch { /* saklama kapalı */ }
  $('puan-hesapla').disabled = true;
  setStatus('Puanlar hesaplanıyor… (ilk seferde hisselerin verisi indirilir)', 'calisiyor');
  try {
    last = await postFactorScore({ universe });
    render();
    setStatus(`${last.rows.length} hisse puanlandı.`, 'tamam');
  } catch (problem) {
    setStatus(`Puanlama yapılamadı: ${problem.message}`, 'hata');
  } finally {
    $('puan-hesapla').disabled = false;
  }
}

export function setupScoreTab() {
  $('puan-hesapla').addEventListener('click', run);
  $('puan-sira').addEventListener('change', render);
}
