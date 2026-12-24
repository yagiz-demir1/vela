// G-1345: sitede uzun süren işin cevabı sonradan alınır; çağıran modül işin asıl cevabını görür.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { postStrategyBatch } from '../../src/vela/web/static/js/api.js';
import { clockText, finalAnswer } from '../../src/vela/web/static/js/late-answer.js';

const pending = () => new Response('{}', { status: 202, headers: { 'X-Site-Bekleyen': 'k1' } });
const ready = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'X-Site-Hazir': 'k1' } });

/** Sırayla bu cevapları veren sahte sunucu; istenen adresleri döndürür. */
async function withAnswers(answers, run) {
  const original = globalThis.fetch;
  const asked = [];
  globalThis.fetch = async (url) => {
    asked.push(String(url));
    const next = answers.shift();
    if (next instanceof Error) throw next;
    return next;
  };
  try { await run(); } finally { globalThis.fetch = original; }
  return asked;
}

test('iş bitene kadar sorulur ve asıl cevap döner', async () => {
  const asked = await withAnswers([pending(), pending(), ready({ rows: [1] })], async () => {
    assert.deepEqual(await postStrategyBatch('kod', 'Emtia', 10, {}), { rows: [1] });
  });
  assert.deepEqual(asked, ['/api/strategy/batch', '/api/bekleyen/k1', '/api/bekleyen/k1']);
});

test('işin kendi hatası mesajıyla gelir, yeniden sorulmaz', async () => {
  const asked = await withAnswers([pending(), ready({ detail: 'Kod hatalı' }, 503)], async () => {
    await assert.rejects(postStrategyBatch('kod', 'Emtia', 10, {}), /Kod hatalı/);
  });
  assert.equal(asked.length, 2);
});

test('kopan bağlantı ve geçici sunucu hatası işi kaybettirmez', async () => {
  const page = new Response('<html>', { status: 200 }); // işaretsiz cevap işin sonucu değildir
  const answers = [new TypeError('Failed to fetch'), new Response('', { status: 524 }), new Response('', { status: 429 }),
    new Response('', { status: 404 }), page, ready({ tamam: 1 })];
  await withAnswers(answers, async () => {
    const answer = await finalAnswer(pending(), 0, { retryMs: 1 });
    assert.deepEqual(await answer.json(), { tamam: 1 });
  });
});

test('oturum bittiyse hemen bildirilir', async () => {
  const asked = await withAnswers([pending(), new Response('{"detail":"Önce giriş yap."}', { status: 401 })], async () => {
    await assert.rejects(postStrategyBatch('kod', 'Emtia', 10, {}), /Önce giriş yap/);
  });
  assert.equal(asked.length, 2);
});

test('sunucuya uzun süre ulaşılamazsa vazgeçilir; işaretsiz cevap sonuç sayılmaz', async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async () => new Response('<html>', { status: 200 });
  try {
    await assert.rejects(finalAnswer(pending(), 0, { retryMs: 1, giveUpMs: 20 }));
  } finally { globalThis.fetch = original; }
});

test('cevapsız kalan soru yarıda bırakılıp yeniden sorulur', async () => {
  const original = globalThis.fetch;
  let asked = 0;
  globalThis.fetch = (url, { signal }) => {
    asked += 1;
    if (asked === 2) return Promise.resolve(ready({ tamam: 1 }));
    return new Promise((resolve, reject) => { signal.addEventListener('abort', () => reject(signal.reason)); });
  };
  try {
    const answer = await finalAnswer(pending(), 0, { retryMs: 1, pollMs: 10 });
    assert.deepEqual(await answer.json(), { tamam: 1 });
  } finally { globalThis.fetch = original; }
});

test('geçen süre dakika ve saniye olarak yazılır', () => {
  assert.equal(clockText(75_400), '1:15');
  assert.equal(clockText(9_000), '0:09');
});
