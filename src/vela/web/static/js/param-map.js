// Parametre aramanın sağlamlık haritası (G-844, Yağız 19.12: grafik altındaki Tarama sekmesi kaldırıldı; ısı haritası
// ve sağlam bölge (◆) buraya taşındı). Sunucu `param_map`'i hesaplar (vela.research.param_map): değişen iki parametre
// için Sharpe tablosu, en iyi kombinasyon (çerçeve), sağlam bölgenin ortası (◆) ve skor. 3'ten az işlemli kombinasyon
// en iyi sayılmaz; hücresinde "işlem yok" yazar.

import { decimal, percent } from './format.js';
import { element } from './dom.js';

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
      if (at === best) td.dataset.enIyi = '1';
      if (at === plateau && plateau !== best) td.dataset.saglam = '1';
      tr.append(td);
    });
    table.append(tr);
  });
  return table;
}

function scoreText(robust) {
  if (robust.score === null) return "Sağlamlık ölçülemedi: en iyinin komşusu yok (bir parametreye en az 2 değer ver).";
  return `Sağlamlık ${robust.score}/100 (${robust.label}): en iyinin komşuları en iyinin Sharpe'ının ortalama `
    + `%${robust.score}'ini koruyor. 70 ve üstü sağlam, 40 altı kırılgan; bir adım yanında çalışmayan ayar büyük `
    + 'olasılıkla geçmişe uydurulmuştur.';
}

/** Haritayı `box`'a çizer; harita yoksa kutuyu gizler. */
export function renderParamMap(box, robust) {
  if (!robust || !robust.heatmaps?.length) {
    box.replaceChildren();
    box.hidden = true;
    return;
  }
  const fewTrades = new Set((robust.few_trades ?? []).map(paramsText));
  const title = element('div', 'harita-baslik', 'Sağlamlık haritası (Sharpe)');
  const holder = element('div');
  const legend = element('div');
  const show = (index) => {
    const map = robust.heatmaps[index];
    holder.replaceChildren(heatTable(map, robust, fewTrades));
    const marked = holder.querySelector('td[data-saglam]') ? '; ◆: sağlam bölge ortası' : '';
    const lines = [element('p', 'harita-aciklama', "Koyu yeşil: en iyinin Sharpe'ının %70'i ve üstü; açık: %40–70; soluk: "
      + `%40 altı; kırmızı: kaybettiriyor; – : denenmedi ya da hata. Çerçeve: en iyi${marked}.`)];
    if (Object.keys(map.fixed).length) {
      lines.push(element('p', 'harita-aciklama', `Sabit: ${paramsText(map.fixed)} (en iyinin değeri).`));
    }
    if (holder.querySelector('td.islem-yok')) {
      lines.push(element('p', 'harita-aciklama', '"işlem yok": 3\'ten az işlem; Sharpe anlamlı değil, en iyi sayılmaz.'));
    }
    legend.replaceChildren(...lines);
  };
  if (robust.heatmaps.length > 1) { // 3 ve fazla parametrede eksen çifti seçilir
    const select = element('select', 'kucuk-kontrol');
    select.id = 'parametre-harita-eksen';
    select.setAttribute('aria-label', 'Haritanın eksenleri');
    robust.heatmaps.forEach((map, i) => select.append(new Option(`${map.x} × ${map.y}`, String(i))));
    select.addEventListener('change', () => show(Number(select.value)));
    title.append(select);
  }
  show(0);
  const notes = [element('p', robust.label === 'kırılgan' ? 'uyari-kutusu' : 'harita-aciklama', scoreText(robust))];
  if (paramsText(robust.plateau.params) !== paramsText(robust.best.params)) {
    notes.push(element('p', 'harita-aciklama', `Sağlam bölgenin ortası: ${paramsText(robust.plateau.params)} (Sharpe `
      + `${decimal(robust.plateau.sharpe)}). Tek bir tepe yerine bunu seçmek geçmişe uydurma riskini azaltır.`));
  }
  if (robust.best.edge) {
    notes.push(element('p', 'harita-aciklama', 'En iyi ayar aralığın kenarında: öte tarafı denenmedi; aralığı o yöne genişlet.'));
  }
  box.replaceChildren(title, holder, legend, ...notes);
  box.hidden = false;
}

/** G-1011: en iyi ayar, bütün ayarların ortalaması ve al-tut yan yana; ölçülen ayar 2'den azsa kutu gizli. */
export function renderAverage(box, summary) {
  box.hidden = !summary;
  if (!summary) {
    box.replaceChildren();
    return;
  }
  const table = element('table', 'veri-tablosu');
  const head = element('thead');
  const headRow = element('tr');
  headRow.append(...['', 'Sharpe', 'Toplam getiri'].map((text) => element('th', '', text)));
  head.append(headRow);
  const body = element('tbody');
  for (const [label, row] of [['En iyi ayar', summary.best], ['Bütün ayarların ortalaması', summary.average], ['Al-tut', summary.benchmark]]) {
    const tr = element('tr');
    tr.append(element('td', '', label), element('td', '', decimal(row.sharpe)), element('td', '', percent(row.total_return, true)));
    body.append(tr);
  }
  table.append(head, body);
  const lines = [element('p', 'harita-aciklama', 'Gelecek için beklentiyi en iyi ayara değil ortalamaya göre kur: geçmişin en iyi '
    + 'ayarı sonraki yılın en iyisini neredeyse hiç göstermiyor (22.12 ölçümü, 5 piyasa: sıra ilişkisi 0,08).')];
  lines.push(element('p', 'harita-aciklama', `Al-tut'tan çok kazandıran ayar: ${summary.beat} / ${summary.count}`));
  if (summary.mixed) {
    lines.push(element('p', 'harita-aciklama', "Bazı ayarlar her sembolde çalışmadı: al-tut'ları farklı sembollerden, tablodaki al-tut ayarların çoğununki."));
  }
  if (summary.skipped) {
    lines.push(element('p', 'harita-aciklama', `Ortalamaya girmeyen ayar: ${summary.skipped} (hata ya da 3'ten az işlem)`));
  }
  box.replaceChildren(element('div', 'harita-baslik', 'En iyi ayar ve ortalama'), table, ...lines);
}
