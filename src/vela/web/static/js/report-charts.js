// Rapor penceresinin ve satır özetinin çizimleri (G-1822): sermaye eğrisi (adları ve değerleriyle), yıl yıl çift çubuk
// ve aylık getiri tablosu. Renkler yalnız tema değişkenlerinden.
import { element, svgNode } from './dom.js';
import { linesChart } from './equity-chart.js';
import { percent, tone } from './format.js';
import { locale } from './i18n.js';

const BAR_HEIGHT = 150;

/** Adı, rengi ve değeri görünen eğriler: `{node, draw}`. `lines` = [{name, points, color: tema değişkeni, width?, data?}]
 * (`data`: ad veridir, çevrilmez). İmleç yokken `ends` true ise son değerler, değilse yalnız adlar görünür. `draw()` kutu
 * ekrandayken çağrılır, grafiği döndürür. `text`: açıklamadaki değer, `format`: eksendeki yazı. */
export function linesBox(lines, { ends = false, text = (value) => percent(value - 1, true), format, clear } = {}) {
  const node = element('div', 'egri-kutusu');
  const legend = element('div', 'egri-aciklamasi');
  const values = lines.map(({ name, color, data, band }) => {
    const item = element('span', 'aciklama-ogesi');
    const dot = element('i', 'nokta');
    dot.style.background = band ? `color-mix(in srgb, var(${color}) ${parseInt(band, 16) / 2.55}%, transparent)` : `var(${color})`;
    const label = element('span', '', name);
    if (data) label.translate = false;
    const value = element('b');
    item.append(dot, label, value);
    legend.append(item);
    return value;
  });
  const day = element('span', 'egri-gunu');
  legend.append(day);
  const box = element('div', 'aday-grafigi');
  box.dataset.uc = 'egri';
  node.append(legend, box);
  const show = (time) => {
    const resting = time === undefined;
    lines.forEach(({ points }, i) => {
      const found = resting ? ends && points.at(-1) : points.find((point) => point.time === time);
      values[i].textContent = !found ? '' : found.low === undefined ? text(found.value) : `${text(found.low)} – ${text(found.high)}`;
    });
    day.textContent = resting ? '' : new Date(time * 1000)
      .toLocaleDateString(locale(), { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
  };
  show();
  return { node, draw() {
    const chart = linesChart(box, lines, { format, clear });
    chart.subscribeCrosshairMove(({ time }) => show(time));
    return chart;
  } };
}

/** Bir sonucun eğri kutusu (strateji ve al-tut). Eğrisi saklanmamış kayıtta `draw` yok; imleç yokken değer de yok:
 * dönemin getirisi zaten üstteki rakamlarda. */
export function curveBox(curves, benchmarkName = 'Al-tut') {
  if (!curves?.equity?.length) {
    const node = element('div', 'egri-kutusu');
    node.append(element('p', 'soluk-not', 'Bu kayıt eğriler saklanmadan önce yapıldı: eğriyi görmek için testi yeniden yap.'));
    return { node, draw: null };
  }
  return linesBox([{ name: benchmarkName, points: curves.benchmark_equity, color: '--soluk' },
    { name: 'Strateji', points: curves.equity, color: '--parlak', width: 2 }]);
}

/** Çift çubuk: `rows` = [{name, strategy, benchmark}]; üstüne gelince değerler görünür. */
export function pairBars(rows, benchmarkName = 'Al-tut') {
  const values = rows.flatMap((row) => [row.strategy ?? 0, row.benchmark ?? 0]);
  const [high, low] = [Math.max(0, ...values), Math.min(0, ...values)];
  const y = (value) => 6 + ((high - value) / (high - low || 1)) * (BAR_HEIGHT - 12);
  const bars = element('div', 'cift-cubuklar');
  bars.append(...rows.map(({ name, strategy, benchmark }) => {
    const column = element('div', 'cift-cubuk');
    column.tabIndex = 0;
    const svg = svgNode('svg', { viewBox: `0 0 40 ${BAR_HEIGHT}`, preserveAspectRatio: 'none', 'aria-hidden': 'true' });
    svg.append(svgNode('path', { d: `M0 ${y(0)}H40`, class: 'sifir-cizgisi' }));
    for (const [value, x, kind] of [[strategy, 9, 'strateji'], [benchmark, 21, 'altut']]) {
      const top = Math.min(y(value ?? 0), y(0));
      svg.append(svgNode('rect', { x, width: 10, y: top, height: Math.max(1, Math.abs(y(value ?? 0) - y(0))), class: kind }));
    }
    const tip = element('span', 'soru-metin');
    tip.setAttribute('role', 'tooltip');
    tip.append(element('span', '', name), ...[['Strateji', strategy], [benchmarkName, benchmark]].map(([label, value]) => {
      const line = element('span');
      line.append(element('b', '', label), ` ${percent(value, true)}`);
      return line;
    }));
    column.append(svg, element('span', 'cubuk-adi', name), tip);
    return column;
  }));
  return bars;
}

/** Aylık getiriler: yıl × ay; koyuluk getirinin büyüklüğüdür. `yearly`: son sütun (yılın getirisi). */
export function monthTable(monthly, yearly = []) {
  const table = element('table', 'rapor-aylar');
  const head = element('tr');
  const names = Array.from({ length: 12 }, (_, month) => {
    const cell = element('th', '', new Date(Date.UTC(2024, month)).toLocaleDateString(locale(), { month: 'short', timeZone: 'UTC' }));
    cell.translate = false; // seçili dilde yazıldı ("Ara" sözlükte arama düğmesidir)
    return cell;
  });
  head.append(element('th'), ...names, element('th', '', 'Yıl'));
  const body = element('tbody');
  body.append(...monthly.map(({ year, months }) => {
    const row = element('tr');
    row.append(element('th', '', String(year)), ...months.map((value) => {
      const cell = element('td', value === null ? '' : 'ay', value === null ? '' : percent(value, true));
      if (value) {
        cell.classList.add(value > 0 ? 'arti' : 'eksi');
        cell.style.setProperty('--koyuluk', `${Math.min(75, Math.max(8, Math.round(Math.abs(value) * 850)))}%`);
      }
      return cell;
    }));
    const total = yearly.find((item) => item.year === year)?.strategy;
    row.append(element('td', `yil ${tone(total)}`, percent(total, true)));
    return row;
  }));
  const top = element('thead');
  top.append(head);
  table.append(top, body);
  const frame = element('div', 'rapor-tablo-cercevesi');
  frame.append(table);
  return frame;
}
