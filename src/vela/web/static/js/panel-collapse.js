// G-1670: strateji panelini ince sekme çubuğuna küçültme (▾/▴). Seçim saklanır. Panelde bir şey gösterecek her işlem
// (sekme, Test et, Kaydet, başka sayfadan editöre kod gönderme) `expandPanel` ile paneli geri açar.
import { $ } from './dom.js';
import { t } from './i18n.js';

const KEY = 'vela.altPanelKucuk';
const CLASS = 'panel-kucuk';
const OPENERS = ['strateji-test-et', 'strateji-kaydet', 'strateji-karsilastir'];

function set(on) {
  const button = $('paneli-kucult');
  document.body.classList.toggle(CLASS, on);
  button.textContent = on ? '▴' : '▾';
  button.setAttribute('aria-pressed', String(on));
  button.setAttribute('aria-label', t(on ? 'Paneli aç' : 'Paneli küçült'));
  button.title = t(on ? 'Paneli eski yüksekliğiyle aç' : 'Paneli küçült: yalnız sekme çubuğu kalır, grafik büyür');
  try { localStorage.setItem(KEY, on ? '1' : '0'); } catch { /* seçim bu oturumda geçerli */ }
}

export function expandPanel() {
  if (document.body.classList.contains(CLASS)) set(false);
}

export function setupPanelCollapse() {
  const button = $('paneli-kucult');
  if (!button) return;
  button.addEventListener('click', () => {
    const on = !document.body.classList.contains(CLASS);
    // "Grafiği gizle" açıkken küçültmek grafiği geri getirir: ikisi birlikte boş pencere bırakırdı.
    if (on && document.body.classList.contains('panel-buyuk')) $('grafigi-gizle').click();
    set(on);
  });
  $('grafigi-gizle').addEventListener('click', expandPanel);
  for (const id of OPENERS) $(id).addEventListener('click', expandPanel);
  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch { /* varsayılan: açık */ }
  if (saved === '1') set(true);
}
