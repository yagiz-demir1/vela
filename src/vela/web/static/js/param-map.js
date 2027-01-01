// Parametre aramanın beş rakamı ve sağlamlık haritası (G-844, 19.12: grafik altındaki Tarama sekmesi kaldırıldı; ısı haritası
// ve sağlam bölge (◆) buraya taşındı). Sunucu `param_map`'i hesaplar (vela.research.param_map): değişen iki parametre
// için Sharpe tablosu, en iyi kombinasyon (çerçeve), sağlam bölgenin ortası (◆) ve skor. 3'ten az işlemli kombinasyon
// en iyi sayılmaz; hücresinde "işlem yok" yazar.

import { decimal, percent } from './format.js';
import { bigFigure, element, tipMark } from './dom.js';

/** Hücrenin seviyesi; en iyinin Sharpe'ını koruma oranı, skorla aynı eşikler (0,7 / 0,4). */
export function heatLevel(value, best) {
  if (value === null || value === undefined) return 'bos';
  if (value <= 0 || best <= 0) return 'h0';
  const kept = value / best;
  return kept >= 0.7 ? 'h3' : (kept >= 0.4 ? 'h2' : 'h1');
}

/** "ad=değer, ad=değer" (adlar alfabetik): hücreyi kombinasyonla eşleştirmek için. */
export function paramsText(params) {
  return Object.entries(params).sort(([a], [b]) => a.localeCompare(b)).map(([name, value]) => `${name}=${value}`).join(', ');
}

function heatTable(map, robust, fewTrades) {
  const table = element('table', 'harita-tablosu');
  const head = element('tr');
  head.append(element('th', '', map.y ? `${map.y} ↓  ${map.x} →` : map.x), ...map.x_values.map((value) => element('th', '', String(value))));
  table.append(head);
  const rowValues = map.y ? map.y_values : [null];
  const best = paramsText(robust.best.params);
  const plateau = paramsText(robust.plateau.params);
  map.sharpe.forEach((row, i) => {
    const tr = element('tr');
    tr.append(element('th', '', map.y ? String(rowValues[i]) : 'Sharpe'));
    row.forEach((value, j) => {
      const at = paramsText({ ...map.fixed, [map.x]: map.x_values[j], ...(map.y ? { [map.y]: rowValues[i] } : {}) });
      const few = value === null && fewTrades.has(at);
      const td = element('td', few ? 'bos islem-yok' : heatLevel(value, robust.best.sharpe),
        few ? 'işlem yok' : (value === null ? '–' : decimal(value)));
      td.dataset.params = at;
      if (value > 0 && robust.best.sharpe > 0) td.style.setProperty('--koyuluk', `${Math.round(Math.min(1, value / robust.best.sharpe) ** 1.6 * 85)}%`);
      if (at === best) td.dataset.enIyi = '1';
      if (at === plateau && plateau !== best) td.dataset.saglam = '1';
      tr.append(td);
    });
    table.append(tr);
  });
  return table;
}

/** Haritanın nasıl okunduğu ("?" içinde); yalnız haritada olan işaretler anlatılır. */
function mapNotes(map, holder) {
  const notes = ["Renk koyulaştıkça Sharpe en iyiye yaklaşır; kırmızı: kaybettiriyor; – : denenmedi ya da hata."];
  if (holder.querySelector('td.islem-yok')) notes.push('"işlem yok": 3\'ten az işlem; Sharpe anlamlı değil, en iyi sayılmaz.');
  if (Object.keys(map.fixed).length) notes.push(`Sabit: ${paramsText(map.fixed)} (en iyinin değeri).`);
  return notes.map((text) => element('span', '', text));
}

/** Haritayı `box`'a çizer; harita yoksa kutuyu gizler. */
export function renderParamMap(box, robust) {
  box.hidden = !robust?.heatmaps?.length;
  if (box.hidden) {
    box.replaceChildren();
    return;
  }
  const fewTrades = new Set((robust.few_trades ?? []).map(paramsText));
  const title = element('div', 'harita-baslik', 'Sharpe haritası');
  const holder = element('div');
  const about = element('span', 'harita-bilgisi');
  const legend = element('span', 'harita-aciklama');
  const show = (index) => {
    const map = robust.heatmaps[index];
    holder.replaceChildren(heatTable(map, robust, fewTrades));
    about.replaceChildren(tipMark(...mapNotes(map, holder)));
    legend.textContent = holder.querySelector('td[data-saglam]') ? 'çerçeve: en iyi, ◆: sağlam bölgenin ortası' : 'çerçeve: en iyi';
  };
  if (robust.heatmaps.length > 1) { // 3 ve fazla parametrede eksen çifti seçilir
    const select = element('select', 'kucuk-kontrol');
    select.id = 'parametre-harita-eksen';
    select.setAttribute('aria-label', 'Haritanın eksenleri');
    robust.heatmaps.forEach((map, i) => select.append(new Option(`${map.x} × ${map.y}`, String(i))));
    select.addEventListener('change', () => show(Number(select.value)));
    title.append(select);
  }
  title.append(about, legend);
  show(0);
  box.replaceChildren(title, holder);
}

const dataText = (text) => Object.assign(element('small', '', text), { translate: false });
const spaced = (params) => paramsText(params).replaceAll('=', ' ');
const lines = (texts) => texts.map((text) => element('span', '', text));

function averageFigures(summary) {
  const income = (row) => `${percent(row.total_return, true)} getiri`;
  const averageNotes = ['Beklentini en iyi ayara değil ortalamaya göre kur: en iyi ayar sonraki yılı neredeyse göstermiyor (5 piyasa ölçümü, ilişki 0,08).'];
  if (summary.skipped) averageNotes.push(`Ortalamaya girmeyen ayar: ${summary.skipped} (hata ya da 3'ten az işlem)`);
  const holdNotes = summary.mixed
    ? ["Bazı ayarlar her sembolde çalışmadı: al-tut'ları farklı sembollerden, buradaki al-tut ayarların çoğununki."] : [];
  return [
    bigFigure('En iyi ayar', decimal(summary.best.sharpe), [income(summary.best), dataText(spaced(summary.best.params))]),
    bigFigure('Bütün ayarların ortalaması', decimal(summary.average.sharpe), [income(summary.average), `${summary.count} ayar`], lines(averageNotes)),
    bigFigure('Al-tut', decimal(summary.benchmark.sharpe), [income(summary.benchmark), `geçen ayar ${summary.beat} / ${summary.count}`], lines(holdNotes)),
  ];
}

/** Skorun açıklaması. Birbirine benzeyen zayıf ayarlar da "sağlam" çıkar (G-2113): hiçbiri al-tut'u geçmediyse o yazar. */
export const scoreText = (label, average) => (average?.beat === 0 ? "ayarlar benziyor ama hiçbiri al-tut'u geçmedi" : `${label}, 100 üzerinden`);

function robustFigures(robust, average) {
  const { best, plateau, score, label } = robust;
  const notes = ["En iyinin komşuları Sharpe'ının ne kadarını koruyor. 70 ve üstü sağlam, 40 altı kırılgan."];
  if (best.edge) notes.push('En iyi ayar aralığın kenarında: öte tarafı denenmedi; aralığı o yöne genişlet.');
  const figure = score === null
    ? bigFigure('Sağlamlık', '–', ['komşusu yok: bir parametreye en az 2 değer ver'], lines(notes))
    : bigFigure('Sağlamlık', String(score), [scoreText(label, average), best.edge ? 'en iyi ayar aralığın kenarında'
      : `komşuların ortalaması ${decimal(best.neighbor_mean)}`], lines(notes));
  if (label === 'kırılgan') figure.classList.add('ciddi');
  const same = paramsText(plateau.params) === paramsText(best.params);
  return [figure, bigFigure('Sağlam bölgenin ortası', decimal(plateau.sharpe),
    [dataText(spaced(plateau.params)), same ? 'en iyi ayarla aynı' : 'haritada ◆'],
    lines(['Tek bir tepe yerine bunu seçmek geçmişe uydurma riskini azaltır.']))];
}

/** Aramanın beş rakamı: en iyi ayar, bütün ayarların ortalaması, al-tut (G-1011), sağlamlık ve sağlam bölge (G-1852).
 * Ölçülen ayar 2'den azsa ilk üçü, harita yoksa son ikisi yoktur; hiçbiri yoksa kutu gizlenir. */
export function renderSearchFigures(box, average, robust) {
  const figures = [...(average ? averageFigures(average) : []), ...(robust?.heatmaps?.length ? robustFigures(robust, average) : [])];
  box.hidden = !figures.length;
  box.replaceChildren(...figures);
}
