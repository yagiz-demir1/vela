// G-1821: büyüyen rapor penceresi. Basılan satırın yerinden ve boyundan büyür, kapanınca aynı satıra küçülür. İçeriği
// bilmez: çağıran `fill` ile doldurur; Sonuç geçmişi ve Parametre arama aynı pencereyi açar.
//
// Pencere baştan son yerinde durur, `clip-path` ile kaynağın kutusundan açılır. Kaynakta ve pencerede aynı
// `data-uc` adını taşıyan yazılar (ad, rakamlar) ve eğri kutusu (`data-uc="egri"`) yerinden uçar; ötekiler sonradan belirir.
import { element } from './dom.js';
import { translateTree } from './i18n.js';
import { onPageChange } from './pages.js';

const OPENING = { duration: 560, easing: 'cubic-bezier(.22,.8,.2,1)' };
const CLOSING = { duration: 440, easing: 'cubic-bezier(.75,0,.6,1)', direction: 'reverse' };
const state = { layer: null, shown: null, closing: false, moves: [], closings: 0 }; // shown: { key, source, dispose }

export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
/** `key` verilirse: açık olan o raporsa. */
export const reportIsOpen = (key = null) => Boolean(state.shown) && (key === null || state.shown.key === key);
/** Kaç kez kapatma istendi: hazırlanan rapor, arada kapatıldıysa ya da sayfa değiştiyse açılmaz. */
export const closeCount = () => state.closings;

const fontSize = (node) => parseFloat(getComputedStyle(node).fontSize);
const cut = (box, frame) => ({ left: Math.max(box.left, frame.left), top: Math.max(box.top, frame.top),
  right: Math.min(box.right, frame.right), bottom: Math.min(box.bottom, frame.bottom) });
const place = (box) => ({ left: `${box.left}px`, top: `${box.top}px`, width: `${box.right - box.left}px`, height: `${box.bottom - box.top}px` });

/** Kaynağın (satır ve açıksa altındaki özet) ekranda görünen kutusu; hiç görünmüyorsa null. */
function visibleBox(nodes) {
  const boxes = nodes.map((node) => node.getBoundingClientRect());
  let box = { left: Math.min(...boxes.map((b) => b.left)), top: Math.min(...boxes.map((b) => b.top)),
    right: Math.max(...boxes.map((b) => b.right)), bottom: Math.max(...boxes.map((b) => b.bottom)) };
  box = cut(box, { left: 0, top: 0, right: innerWidth, bottom: innerHeight });
  for (let parent = nodes[0].parentElement; parent; parent = parent.parentElement) {
    if (getComputedStyle(parent).overflowY !== 'visible') box = cut(box, parent.getBoundingClientRect());
  }
  return box.right - box.left > 1 && box.bottom - box.top > 1 ? box : null;
}

/** Açılışın hareketleri [öğe, kareler]; kapanışta aynı liste ters oynar. */
function motion(nodes, from, closing) {
  const { layer } = state;
  const report = layer.querySelector('.rapor-penceresi');
  const full = report.getBoundingClientRect();
  const inset = (box, round) => `inset(${box.top - full.top}px ${full.right - box.right}px ${full.bottom - box.bottom}px ${box.left - full.left}px round ${round}px)`;
  const later = (node, at) => [node, [{ opacity: 0 }, { opacity: 0, offset: at }, { opacity: 1 }]];
  const moves = [
    [report, [{ clipPath: inset(from, 0) }, { clipPath: inset(full, 14) }]],
    [report, [{ opacity: 0 }, { opacity: 1, offset: closing ? 0.42 : 0.14 }, { opacity: 1 }]],
    [layer.querySelector('.rapor-cizgisi'), [{ ...place(from), borderRadius: '0px' }, { ...place(full), borderRadius: '14px' }]],
    [layer.querySelector('.rapor-perdesi'), [{ opacity: 0 }, { opacity: 1 }]],
  ];
  const inView = (box) => box.width > 0 && box.top >= from.top - 2 && box.bottom <= from.bottom + 2;
  for (const node of report.querySelectorAll('[data-uc]')) {
    const twin = nodes.map((part) => part.querySelector(`[data-uc="${node.dataset.uc}"]`)).find(Boolean);
    const start = twin?.getBoundingClientRect();
    const end = node.getBoundingClientRect();
    const curve = node.dataset.uc === 'egri';
    const same = curve ? start && start.top < from.bottom && end.top < full.bottom && !report.querySelector('.rapor-govdesi').scrollTop && !report.scrollTop
      : start && inView(start) && twin.textContent === node.textContent;
    if (!same) moves.push(later(node, 0.3));
    else {
      const scale = curve ? `${start.width / end.width}, ${start.height / end.height}` : fontSize(twin) / fontSize(node);
      moves.push([node, [{ transform: `translate(${start.left - end.left}px, ${start.top - end.top}px) scale(${scale})` }, { transform: 'none' }]]);
    }
  }
  for (const node of report.querySelectorAll('[data-sonra]')) moves.push(later(node, node.closest('.rapor-ustu') ? 0.9 : 0.7));
  return moves;
}

/** Hareketi oynatır; sonuna kadar oynadıysa true (yarıda ters çevrilmiş ya da kesilmişse de biter). */
async function play(nodes, closing) {
  const from = nodes?.length && !calm() ? visibleBox(nodes) : null;
  if (!from) return;
  state.moves = motion(nodes, from, closing).map(([node, frames]) => node.animate(frames, { ...(closing ? CLOSING : OPENING), fill: 'both' }));
  await finished();
}

const finished = () => Promise.all(state.moves.map((move) => move.finished)).catch(() => {});

function stopMoves() {
  for (const move of state.moves) move.cancel();
  state.moves = [];
}

function buildLayer() {
  const layer = element('dialog', 'rapor-katmani');
  const shade = element('div', 'rapor-perdesi');
  const report = element('section', 'rapor-penceresi');
  report.tabIndex = -1;
  layer.append(shade, report, element('div', 'rapor-cizgisi'));
  shade.addEventListener('click', () => closeReport());
  layer.addEventListener('cancel', (event) => { // Esc: tarayıcı hemen kapatmasın, küçülerek kapansın
    event.preventDefault();
    closeReport();
  });
  layer.addEventListener('close', () => { // tarayıcı yine de kapattıysa (art arda Esc)
    if (!layer.open) clear(); // olay geç gelir: bu arada yeni rapor açılmış olabilir
  });
  document.body.append(layer);
  return layer;
}

function clear() {
  if (!state.shown) return;
  const { dispose } = state.shown;
  state.shown = null;
  state.closing = false;
  stopMoves();
  if (state.layer.open) state.layer.close();
  dispose?.();
  state.layer.querySelector('.rapor-penceresi').replaceChildren();
}

function fillWindow({ title, key, source, fill }) {
  const report = state.layer.querySelector('.rapor-penceresi');
  state.shown?.dispose?.();
  state.shown = { key, source, dispose: null };
  report.replaceChildren();
  state.layer.setAttribute('aria-label', title);
  state.shown.dispose = fill(report);
  translateTree(report); // hareket, yazıların çevrilmiş hâlini ölçer (gözlemci bir an sonra çevirirdi)
}

/** Pencereyi açar; zaten açıksa yalnız içeriğini değiştirir.
 *
 * `key`: gösterilen kayıt (`reportIsOpen`). `source()`: büyümenin başladığı öğeler ([satır] ya da [satır, özet kutusu]); kapanırken yeniden sorulur, satır yoksa null.
 * `fill(pencere)`: içeriği yazar, temizlik işlevini döndürür. */
export async function openReport(options) {
  const already = Boolean(state.shown) && !state.closing;
  if (state.closing) clear();
  state.layer ??= buildLayer();
  const report = state.layer.querySelector('.rapor-penceresi');
  if (!already) state.layer.showModal(); // içerik görünür kutuda çizilir: gizli kutunun genişliği yoktur
  fillWindow(options);
  report.scrollTop = 0;
  report.focus({ preventScroll: true });
  if (already) return;
  await play(options.source(), false);
  if (!state.closing) stopMoves();
}

/** Pencereyi satırına küçülterek kapatır. `now`: hareketsiz (başka sayfaya geçerken). */
export async function closeReport(now = false) {
  const { shown } = state;
  state.closings += 1;
  if (!shown || (state.closing && !now)) return;
  state.closing = true;
  if (now) {
    clear();
    return;
  }
  const row = shown.source()?.[0];
  if (state.moves.some((move) => move.playState === 'running')) { // açılırken kapatıldı: geldiği yoldan döner
    for (const move of state.moves) move.reverse();
    await finished();
  } else if (row) {
    const box = visibleBox([row]);
    if (!box || box.bottom - box.top < row.getBoundingClientRect().height - 1) row.scrollIntoView({ block: 'center' });
    await play(shown.source(), true);
  }
  if (state.shown !== shown) return; // bu arada başka rapor açıldı ya da sayfa değişti
  clear();
  row?.querySelector('[aria-expanded], [data-islem="rapor"]')?.focus({ preventScroll: true });
}

export function setupReportWindow() {
  onPageChange(() => closeReport(true));
}
