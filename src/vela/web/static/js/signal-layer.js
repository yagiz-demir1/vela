// AL / SAT etiketleri (G-2341): mumlardan ve gösterge çizgilerinden uzakta durur, ince noktalı çizgiyle mumuna bağlanır.
// `placeMarks` sayfaya dokunmaz: hangi etiketin nereye geleceğini hesaplar; `signalLayer` çizer.

const GAP = 26; // etiketin en yakın mum ya da çizgiye uzaklığı
const HEIGHT = 17;
const SMALL = 7; // çok mum görünürken yazısız nokta
const FONT = "600 11px 'Inter', 'Segoe UI', sans-serif";

/**
 * marks: [{x, side, width}] (soldan sağa), obstacles: [{x, top, bottom}] mumların ve çizgilerin ekrandaki aralığı.
 * AL altta, SAT üstte durur; etiketin genişliği boyunca hiçbir engele değmez, aynı taraftaki komşusuyla üst üste gelmez.
 * Ekrandan taşacaksa kenarda kalır. Dönen: [{...mark, y}] (etiketin orta yüksekliği).
 */
export function placeMarks(marks, obstacles, { height, top = 0, gap = GAP, size = HEIGHT }) {
  const placed = [];
  for (const mark of marks) {
    const reach = mark.width / 2 + 4;
    const near = obstacles.filter((item) => Math.abs(item.x - mark.x) <= reach);
    const down = mark.side > 0;
    let y = down ? Math.max(...near.map((item) => item.bottom)) + gap : Math.min(...near.map((item) => item.top)) - gap;
    if (!Number.isFinite(y)) continue;
    const step = size + 3;
    const inside = (value) => Math.min(height - size, Math.max(top + size, value));
    const beside = placed.slice(-12) // yalnız yakın komşular çakışabilir
      .filter((other) => other.side === mark.side && Math.abs(other.x - mark.x) < (other.width + mark.width) / 2 + 2);
    const free = (from, away) => { // `away` yönünde komşulara değmeyen ilk yer
      let value = from;
      const order = [...beside].sort((a, b) => (a.y - b.y) * away);
      for (const other of order) if (Math.abs(other.y - value) < step) value = other.y + away * step;
      return value;
    };
    y = free(y, down ? 1 : -1);
    if (y !== inside(y)) y = free(inside(y), down ? -1 : 1); // kenarda yer kalmadı: öteki yöne dizilir
    placed.push({ ...mark, y: inside(y) });
  }
  return placed;
}

/** Ana seriye takılan katman. `read()`: {marks: [{time, index, side, text, unsure}], withText, rows: [{low, high}]}. */
export function signalLayer(chart, series, read, { up, down }) {
  const draw = (target) => target.useMediaCoordinateSpace(({ context, mediaSize }) => {
    const { marks, rows, withText } = read();
    const range = chart.timeScale().getVisibleLogicalRange();
    if (!range || !marks.length) return;
    const first = Math.max(0, Math.floor(range.from) - 5);
    const last = Math.min(rows.length - 1, Math.ceil(range.to) + 5);
    const at = (index) => chart.timeScale().logicalToCoordinate(index);
    const obstacles = [];
    for (let i = first; i <= last; i += 1) {
      obstacles.push({ index: i, x: at(i), top: series.priceToCoordinate(rows[i].high), bottom: series.priceToCoordinate(rows[i].low) });
    }
    context.save();
    context.font = FONT;
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    const size = withText ? HEIGHT : SMALL;
    const seen = marks.filter((mark) => mark.index >= first && mark.index <= last).map((mark) => ({
      ...mark, x: at(mark.index), width: withText ? context.measureText(mark.text).width + 12 : SMALL,
    }));
    for (const mark of placeMarks(seen, obstacles, { height: mediaSize.height, size, gap: withText ? GAP : 14 })) {
      const color = mark.side > 0 ? up : down;
      const own = obstacles[mark.index - first];
      const edge = mark.y - mark.side * size / 2; // etiketin muma bakan kenarı
      context.globalAlpha = mark.unsure ? 0.5 : 1;
      context.strokeStyle = color;
      context.fillStyle = color;
      context.lineWidth = 1;
      context.setLineDash([2, 3]);
      context.beginPath();
      context.moveTo(mark.x, (mark.side > 0 ? own.bottom : own.top) + mark.side * 3);
      context.lineTo(mark.x, edge);
      context.stroke();
      context.setLineDash([]);
      context.beginPath();
      context.roundRect(mark.x - mark.width / 2, mark.y - size / 2, mark.width, size, size / 2);
      context.fill();
      if (!withText) continue;
      context.fillStyle = '#ffffff';
      context.fillText(mark.text, mark.x, mark.y + 0.5);
    }
    context.restore();
  });
  const view = { zOrder: () => 'top', renderer: () => ({ draw }) };
  let update = null;
  return { attached: (param) => { update = param.requestUpdate; }, paneViews: () => [view], refresh: () => update?.() };
}
