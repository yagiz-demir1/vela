// Strateji panelinin yüksekliği (G-896): üst kenarındaki ayırıcı sürüklenerek ya da ↑/↓ ile değişir, çift tık varsayılana
// döner. Varsayılan yükseklik ve pencereye göre üst sınır app.css'tedir (`--alt-panel-yuksekligi`, `max-height`).
import { $ } from './dom.js';

const KEY = 'vela.altPanelYuksekligi';
const MIN = 120;
const STEP = 24;

export function setupPanelHeight() {
  const panel = $('alt-panel');
  const handle = $('alt-panel-ayirici');
  if (!panel || !handle) return;
  const height = () => Math.round(panel.getBoundingClientRect().height);
  const show = (px) => {
    if (px === null) panel.style.removeProperty('--alt-panel-yuksekligi');
    else panel.style.setProperty('--alt-panel-yuksekligi', `${Math.max(MIN, Math.round(px))}px`);
  };
  const store = () => {
    show(height()); // pencereye sığan gerçek yükseklik saklanır
    try { localStorage.setItem(KEY, String(height())); } catch { /* yükseklik bu oturumda geçerli */ }
  };
  try {
    const saved = Number.parseFloat(localStorage.getItem(KEY));
    if (Number.isFinite(saved)) show(saved);
  } catch { /* varsayılan yükseklik */ }

  let start = null; // { y, height }: sürükleme başlangıcı
  handle.addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    start = { y: event.clientY, height: height(), moved: false };
    handle.setPointerCapture(event.pointerId);
    event.preventDefault(); // yazı seçilmesin
    handle.focus({ preventScroll: true });
  });
  handle.addEventListener('pointermove', (event) => {
    if (!start) return;
    start.moved ||= event.clientY !== start.y;
    if (start.moved) show(start.height + start.y - event.clientY);
  });
  const finish = () => {
    if (start?.moved) store();
    start = null;
  };
  handle.addEventListener('pointerup', finish);
  handle.addEventListener('pointercancel', finish);
  handle.addEventListener('dblclick', () => {
    show(null);
    try { localStorage.removeItem(KEY); } catch { /* saklama kapalı */ }
  });
  handle.addEventListener('keydown', (event) => {
    if (!['ArrowUp', 'ArrowDown'].includes(event.key)) return;
    event.preventDefault();
    show(height() + (event.key === 'ArrowUp' ? STEP : -STEP));
    store();
  });
}
