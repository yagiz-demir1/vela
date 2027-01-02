// Mum mum tekrar oynatma (G-2351): geçmişte bir gün seçilir, sonrası gizlenir, mumlar tek tek gelir.
// Gelecek yalnız örtülmez: `state.bars` o güne kadar kısalır; gösterge, işaret, eksen ve profil sonrasını görmez.

import { $ } from './dom.js';
import { state } from './state.js';
import { locale } from './i18n.js';
import { isIntraday } from './timeframes.js';
import { clampCount, keepInView, nextSpeed, SPEEDS } from './replay-steps.js';

const SHADE = 'rgba(41, 98, 255, 0.10)';
const EDGE = 'rgba(41, 98, 255, 0.85)';

/** `onBars()`: `state.bars` değişti, grafik yeniden doldurulsun. `setTimes(times)`: zaman ekseninde kalacak tarihler.
 * `room()`: son mumun sağında boş kalacak mum sayısı (hacim profili). */
export function setupBarReplay({ chart, onBars, setTimes, room }) {
  const button = $('tekrar-oynat');
  const bar = $('tekrar-cubugu');
  const control = (name) => bar.querySelector(`[data-tekrar="${name}"]`);
  let picking = false;
  let pointed = null; // seçerken imlecin mumu
  let timer = null;
  let speed = SPEEDS[0];
  let refresh = null;

  const total = () => state.allBars?.length ?? state.bars.length;

  // Gizli bölüm: kesikli çizgi ve açık mavi alan.
  const draw = (target) => target.useMediaCoordinateSpace(({ context, mediaSize }) => {
    const last = picking ? pointed : state.allBars ? state.bars.length - 1 : null;
    if (last === null) return;
    const scale = chart.timeScale();
    const at = scale.logicalToCoordinate(last);
    if (at === null) return;
    const x = at + scale.options().barSpacing / 2;
    if (x > mediaSize.width) return;
    context.save();
    context.fillStyle = SHADE;
    context.fillRect(Math.max(0, x), 0, mediaSize.width - Math.max(0, x), mediaSize.height);
    context.strokeStyle = EDGE;
    context.setLineDash([5, 4]);
    context.beginPath();
    context.moveTo(x, 0);
    context.lineTo(x, mediaSize.height);
    context.stroke();
    context.restore();
  });
  const view = { zOrder: () => 'top', renderer: () => ({ draw }) };
  const layer = { attached: (param) => { refresh = param.requestUpdate; }, paneViews: () => [view] };

  function pause() {
    clearInterval(timer);
    timer = null;
    render();
  }

  function render() {
    const open = picking || Boolean(state.allBars);
    bar.hidden = !open;
    button.setAttribute('aria-pressed', String(open));
    const date = new Date((state.bars.at(-1)?.time ?? 0) * 1000);
    const clock = isIntraday(state.timeframe) ? { hour: '2-digit', minute: '2-digit' } : {};
    const text = date.toLocaleString(locale(), { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric', ...clock });
    $('tekrar-tarihi').textContent = picking ? 'Başlangıç için bir muma tıkla' : text;
    const [count, all] = [state.bars.length, total()];
    control('geri').disabled = picking || count <= 2;
    for (const name of ['oynat', 'ileri', 'son']) control(name).disabled = picking || count >= all;
    control('oynat').textContent = timer ? '❚❚' : '▶';
    control('oynat').setAttribute('aria-label', timer ? 'Duraklat' : 'Oynat');
    control('oynat').title = timer ? 'Duraklat' : 'Oynat';
    control('hiz').textContent = `${speed}×`;
    control('hiz').setAttribute('aria-label', `Hız: ${speed}×`);
    $('grafik').dataset.tekrar = picking ? 'sec' : state.allBars ? String(count) : '';
    refresh?.();
  }

  /** Kütüphane ekranı son dolu muma göre tutar: mumlar kısalınca görünüm kaymasın diye aralık geri konur. */
  function refill(after = () => {}) {
    const range = chart.timeScale().getVisibleLogicalRange();
    onBars();
    after();
    if (range) chart.timeScale().setVisibleLogicalRange((state.allBars && keepInView(range, state.bars.length - 1, room())) || range);
  }

  function show(count) {
    const all = state.allBars;
    state.bars = all.slice(0, clampCount(count, all.length));
    refill();
    if (state.bars.length >= all.length) pause();
    else render();
  }

  function begin(index) {
    picking = false;
    if (!state.allBars) {
      state.allBars = state.bars;
      setTimes(state.allBars.map((item) => item.time)); // eksen kaymasın: gizlenen günlerin tarihi kalır
    }
    show(index + 1);
  }

  /** Bütün mumlar geri gelir. `redraw` false: sembol ya da zaman dilimi değişiyor, grafiği yükleyen dolduracak. */
  function stop(redraw = true) {
    picking = false;
    clearInterval(timer);
    timer = null;
    const all = state.allBars;
    state.allBars = null;
    if (all && redraw) {
      state.bars = all;
      refill(() => setTimes([]));
    }
    render();
  }

  function pick() {
    clearInterval(timer);
    timer = null;
    picking = true;
    pointed = null;
    render();
  }

  button.addEventListener('click', () => {
    if (picking || state.allBars) stop();
    else if (state.barsReady && state.bars.length > 2) pick();
  });
  bar.addEventListener('click', (event) => {
    const name = event.target.closest('button')?.dataset.tekrar;
    if (name === 'sec') pick();
    else if (name === 'kapat') stop();
    else if (name === 'geri') { pause(); show(state.bars.length - 1); }
    else if (name === 'ileri') { pause(); show(state.bars.length + 1); }
    else if (name === 'son') { pause(); show(total()); }
    else if (name === 'oynat' && timer) pause();
    else if (name === 'oynat' || name === 'hiz') {
      if (name === 'hiz') speed = nextSpeed(speed);
      if (name === 'oynat' || timer) {
        clearInterval(timer);
        timer = setInterval(() => show(state.bars.length + 1), 1000 / speed);
      }
      render();
    }
  });
  const barAt = (param) => (param.logical === undefined || param.logical === null ? null
    : Math.min(total() - 1, Math.max(1, Math.round(param.logical))));
  chart.subscribeCrosshairMove((param) => {
    if (!picking) return;
    pointed = param.point ? barAt(param) : null;
    refresh?.();
  });
  chart.subscribeClick((param) => {
    const index = picking ? barAt(param) : null;
    if (index !== null) begin(index);
  });

  return { stop, layer };
}
