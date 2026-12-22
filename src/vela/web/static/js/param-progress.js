// Süren parametre aramasının ilerlemesi (G-906, Yağız 20.12 "evet derse sayfa değişse de devam etsin"): arama sunucuda
// sürer; sayfa açılınca ve arama başlayınca `GET /api/research/active` sorulur, arama sürdükçe 2 saniyede bir
// yenilenir. Başka sayfalarda alt şeritte "Parametre araması sürüyor i / N" düğmesi görünür; basınca sayfaya götürür.

import { fetchActiveResearch } from './api.js';
import { $ } from './dom.js';
import { currentPage, onPageChange, showPage } from './pages.js';

const POLL_MS = 2000;
const listeners = [];
const state = { progress: null, timer: null, turn: 0 };

/** Saniyeden "yaklaşık N dk"; bir dakikanın altında "1 dakikadan az". */
export function durationText(seconds) {
  return seconds < 60 ? '1 dakikadan az' : `yaklaşık ${Math.round(seconds / 60)} dk`;
}

/** Her yenilemede çağrılır: listener({session_id, done, total, seconds_left}) ya da süren arama yoksa listener(null). */
export function onProgress(listener) {
  listeners.push(listener);
}

function renderIndicator() {
  const button = $('arama-gostergesi');
  const { progress } = state;
  button.hidden = !progress || currentPage() === 'parametre';
  if (progress) button.textContent = `Parametre araması sürüyor ${progress.done} / ${progress.total}`;
}

/** Süren aramayı izlemeye başlar; arama bitince kendiliğinden durur. */
export async function watchSearch() {
  clearTimeout(state.timer);
  const turn = ++state.turn;
  let progress = null;
  try {
    const active = await fetchActiveResearch();
    if (active?.source === 'parametre') progress = active;
  } catch {
    progress = state.progress; // geçici hata: gösterge kalır, yeniden sorulur
  }
  if (turn !== state.turn) return;
  state.progress = progress;
  renderIndicator();
  for (const listener of listeners) listener(progress);
  if (progress) state.timer = setTimeout(watchSearch, POLL_MS);
}

export function setupParamProgress() {
  $('arama-gostergesi').addEventListener('click', () => showPage('parametre'));
  onPageChange(renderIndicator);
  watchSearch();
}
