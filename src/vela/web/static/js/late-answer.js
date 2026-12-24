// Uzun süren isteğin cevabını sonradan alır (G-1345). Sitede 25 saniyede bitmeyen iş sunucuda sürer ve cevap yerine işin
// kimliği gelir (`web/late_answer.py`); burada iş bitene kadar sorulur. Çağıran modüller bunu bilmez: `api.js` onlara
// işin asıl cevabını verir. Masaüstünde sunucu böyle bir cevap vermez. İş sürerken alt şeritte geçen süre görünür.

import { $ } from './dom.js';

const PENDING = 'X-Vela-Bekleyen';
const READY = 'X-Vela-Hazir';
const RETRY_MS = 2000;
const POLL_MS = 40000; // sunucu 25 saniyede cevap verir; bundan uzun süren soru yolda kalmıştır
const GIVE_UP_MS = 180000; // bu kadar süre sunucudan hiç haber yoksa vazgeçilir
const LOGIN = [401, 403, 409]; // sitenin kapısı: oturum bitti ya da sekme başkasına ait; beklemekle düzelmez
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

/** Bir soru; cevabın başlığı `pollMs`de gelmezse bırakılır (gövdenin okunması sınırlanmaz). */
async function ask(job, pollMs) {
  const control = new AbortController();
  const limit = setTimeout(() => control.abort(new Error('Sunucu cevap vermedi')), pollMs);
  try { return await fetch(`/api/bekleyen/${job}`, { signal: control.signal }); } finally { clearTimeout(limit); }
}

/** Biten cevap aynen döner; süren işin cevabı beklenir. Bağlantı kısa süre koparsa iş kaybolmaz, yeniden sorulur. */
export async function finalAnswer(response, startedAt, { retryMs = RETRY_MS, pollMs = POLL_MS, giveUpMs = GIVE_UP_MS } = {}) {
  const job = response.headers.get(PENDING);
  if (!job) return response;
  const mark = { valueOf: () => startedAt }; // aynı anda başlayan iki iş ayrı sayılsın
  running.add(mark);
  render();
  try {
    let heardAt = performance.now();
    for (;;) {
      let problem = null;
      try {
        const answer = await ask(job, pollMs);
        if (answer.headers.get(READY) || LOGIN.includes(answer.status)) return answer;
        if (answer.headers.get(PENDING)) { heardAt = performance.now(); continue; }
        problem = new Error(`HTTP ${answer.status}`); // işaretsiz cevap işin değil, aradaki tünelin ya da kapınındır
      } catch (error) { problem = error; }
      if (performance.now() - heardAt > giveUpMs) throw problem;
      await pause(retryMs);
    }
  } finally {
    running.delete(mark);
    render();
  }
}
