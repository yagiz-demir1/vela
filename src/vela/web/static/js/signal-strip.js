// AL / SAT şeridi (G-2348): her gösterge için hacmin üstünde tek satır; yön AL iken yeşil, SAT iken kırmızı.
// `signalRuns` sayfaya dokunmaz; `stripLayer` çizer.

const ROW = 15;
const STEP = 18;
const VOLUME_TOP = 0.815; // hacim çubukları bunun altında (app.js)
const PRICE_BOTTOM = 0.22; // şerit yokken mumların alt boşluğu (app.js)
const FONT = "600 10px 'Inter', 'Segoe UI', sans-serif";

/**
 * Yönün aynı kaldığı aralıklar: [{from, to, side}]. Bölge kuralında yön bir sonraki dönüşe kadar sürer; ötekilerde
 * değeri olmayan mum (0) aralığı keser.
 */
export function signalRuns(sides, rule) {
  const runs = [];
  sides.forEach((side, index) => {
    const last = runs.at(-1);
    const now = side || (rule.rule === 'bolge' ? last?.side ?? 0 : 0);
    if (!now) return;
    if (last && last.side === now && last.to === index - 1) last.to = index;
    else runs.push({ from: index, to: index, side: now });
  });
  return runs;
}

/** Şerit satırları mumların üstüne gelmesin diye fiyat ölçeğinin alt boşluğu. */
export const stripMargin = (count, height) => Math.min(0.5, PRICE_BOTTOM + (count && height > 0 ? (count * STEP + 4) / height : 0));

/** Ana seriye takılan katman. `read()`: {strips: [{name, runs}], open: kapanmamış mumun sırası ya da -1}. */
export function stripLayer(chart, read, { up, down, words }) {
  const draw = (target) => target.useMediaCoordinateSpace(({ context, mediaSize }) => {
    const { strips, open } = read();
    const scale = chart.timeScale();
    const range = scale.getVisibleLogicalRange();
    if (!range || !strips.length) return;
    const half = mediaSize.width / (range.to - range.from) / 2;
    context.save();
    context.font = FONT;
    context.textBaseline = 'middle';
    const top = mediaSize.height * VOLUME_TOP - strips.length * STEP;
    strips.forEach(({ name, runs }, row) => {
      const y = top + row * STEP;
      const width = context.measureText(name).width + 12; // solda göstergenin adı
      context.textAlign = 'center';
      for (const run of runs) {
        if (run.to < range.from - 1 || run.from > range.to + 1) continue;
        const [left, right] = [scale.logicalToCoordinate(run.from) - half, scale.logicalToCoordinate(run.to) + half];
        const sure = run.to === open ? right - 2 * half : right; // kapanmamış mum soluk
        context.fillStyle = run.side > 0 ? up : down;
        context.globalAlpha = 0.5;
        context.fillRect(left, y, Math.max(0, sure - left - (sure === right ? 1 : 0)), ROW);
        if (sure !== right) {
          context.globalAlpha = 0.25;
          context.fillRect(sure, y, right - sure, ROW);
        }
        context.globalAlpha = 1;
        const [from, to] = [Math.max(width, left), Math.min(mediaSize.width, right)];
        const word = words()[run.side > 0 ? 0 : 1];
        if (to - from < context.measureText(word).width + 8) continue;
        context.fillStyle = '#ffffff';
        context.fillText(word, (from + to) / 2, y + ROW / 2 + 0.5);
      }
      context.textAlign = 'left';
      context.fillStyle = chart.options().layout.background.color;
      context.fillRect(0, y, width, ROW);
      context.globalAlpha = 1;
      context.fillStyle = chart.options().layout.textColor;
      context.fillText(name, 6, y + ROW / 2 + 0.5);
    });
    context.restore();
  });
  const view = { zOrder: () => 'top', renderer: () => ({ draw }) };
  let update = null;
  return { attached: (param) => { update = param.requestUpdate; }, paneViews: () => [view], refresh: () => update?.() };
}
