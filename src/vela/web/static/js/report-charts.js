// Rapor penceresinin ve satır özetinin çizimleri (G-1822): sermaye eğrisi (adları ve değerleriyle), yıl yıl çift çubuk
// ve aylık getiri tablosu. Renkler yalnız tema değişkenlerinden.
import { element, svgNode } from './dom.js';
import { equityChart } from './equity-chart.js';
import { percent, tone } from './format.js';
import { locale } from './i18n.js';

const BAR_HEIGHT = 150;

function legendItem(className, name) {
  const item = element('span', 'aciklama-ogesi');
  const value = element('b');
  item.append(element('i', `nokta ${className}`), element('span', '', name), value);
  return { item, value };
}

/** Eğri kutusu: `{node, draw}`; `draw()` kutu ekrandayken çağrılır, grafiği döndürür. Eğrisi saklanmamış kayıtta `draw` yok. */
export function curveBox(curves, benchmarkName = 'Al-tut') {
  const node = element('div', 'egri-kutusu');
  if (!curves?.equity?.length) {
    node.append(element('p', 'soluk-not', 'Bu kayıt eğriler saklanmadan önce yapıldı: eğriyi görmek için testi yeniden yap.'));
    return { node, draw: null };
  }
  const legend = element('div', 'egri-aciklamasi');
  const ours = legendItem('strateji', 'Strateji');
  const theirs = legendItem('altut', benchmarkName);
  const day = element('span', 'egri-gunu');
  legend.append(ours.item, theirs.item, day);
  const box = element('div', 'aday-grafigi');
  box.dataset.uc = 'egri';
  node.append(legend, box);
  const change = (points, time) => {
    const found = points.find((point) => point.time === time);
    return found ? percent(found.value - 1, true) : '';
  };
  const show = (time) => { // imleç yokken boş: dönemin getirisi zaten üstteki rakamlarda
    ours.value.textContent = change(curves.equity, time);
    theirs.value.textContent = change(curves.benchmark_equity, time);
    day.textContent = time === undefined ? '' : new Date(time * 1000)
      .toLocaleDateString(locale(), { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
  };
  return { node, draw() {
    const chart = equityChart(box, curves);
    chart.subscribeCrosshairMove(({ time }) => show(time));
    return chart;
  } };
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
