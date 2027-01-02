// İki değer arasını dolduran grafik serisi (G-2331): Uzun Vade → Gelecek'in olasılık bantları. Nokta: {time, low, high}.
class BandRenderer {
  constructor() {
    this.data = null;
    this.color = 'transparent';
  }

  draw(target, toY) {
    const { bars = [], visibleRange } = this.data ?? {};
    if (!visibleRange) return;
    const shown = bars.slice(visibleRange.from, visibleRange.to);
    if (shown.length < 2) return;
    target.useBitmapCoordinateSpace(({ context, horizontalPixelRatio: wide, verticalPixelRatio: tall }) => {
      context.beginPath();
      for (const { x, originalData } of shown) context.lineTo(x * wide, toY(originalData.high) * tall);
      for (const { x, originalData } of [...shown].reverse()) context.lineTo(x * wide, toY(originalData.low) * tall);
      context.closePath();
      context.fillStyle = this.color;
      context.fill();
    });
  }
}

/** `chart.addCustomSeries(bandView(), { color })` ile çizilir. */
export function bandView() {
  const renderer = new BandRenderer();
  return {
    renderer: () => renderer,
    update(data, { color }) { Object.assign(renderer, { data, color }); },
    priceValueBuilder: ({ low, high }) => [low, high, high],
    isWhitespace: ({ low }) => low === undefined,
    defaultOptions: () => ({ color: 'transparent' }),
  };
}
