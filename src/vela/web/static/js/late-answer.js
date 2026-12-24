// Uzun süren isteğin cevabını sonradan alır (G-1345). Sitede 25 saniyede bitmeyen iş sunucuda sürer ve cevap yerine işin
// kimliği gelir (`web/late_answer.py`); burada iş bitene kadar sorulur. Çağıran modüller bunu bilmez: `api.js` onlara
// işin asıl cevabını verir. Masaüstünde sunucu böyle bir cevap vermez. İş sürerken alt şeritte geçen süre görünür.

import { $ } from './dom.js';

const PENDING = 'X-Vela-Bekleyen';
const READY = 'X-Vela-Hazir';
const RETRY_MS = 2000;
const MAX_FAILURES = 60; // art arda; ~2 dakika bağlantı yoksa vazgeçilir
const running = new Set(); // süren işlerin başlangıç anları
let timer = null;

const pause = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

/** 75 → "1:15" */
export function clockText(ms) {
  const seconds = Math.floor(ms / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

function render() {
  if (running.size === 0) {
    clearInterval(timer);
    timer = null;
  } else timer ??= setInterval(render, 1000);
  if (typeof document === 'undefined') return; // Node testleri (tests/js) sayfasız çalışır
  $('uzun-is').hidden = running.size === 0;
  if (running.size) $('uzun-is-sure').textContent = clockText(performance.now() - Math.min(...running));
}

/** Biten cevap aynen döner; süren işin cevabı beklenir. Bağlantı kısa süre koparsa iş kaybolmaz, yeniden sorulur. */
export async function finalAnswer(response, startedAt, retryMs = RETRY_MS) {
  const job = response.headers.get(PENDING);
  if (!job) return response;
  const mark = { valueOf: () => startedAt }; // aynı anda başlayan iki iş ayrı sayılsın
  running.add(mark);
  render();
  try {
    for (let failures = 0; ;) {
      let answer = null;
      let problem = null;
      try { answer = await fetch(`/api/bekleyen/${job}`); } catch (error) { problem = error; }
      if (answer?.headers.get(PENDING)) { failures = 0; continue; }
      // 5xx işin kendi hatası olabilir (READY) ya da aradaki tünelin, kapının geçici hatası.
      if (answer && (answer.status < 500 || answer.headers.get(READY))) return answer;
      failures += 1;
      if (failures >= MAX_FAILURES) {
        if (answer) return answer;
        throw problem;
      }
      await pause(retryMs);
    }
  } finally {
    running.delete(mark);
    render();
  }
}
