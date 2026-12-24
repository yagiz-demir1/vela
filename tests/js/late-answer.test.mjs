// G-1345: sitede uzun süren işin cevabı sonradan alınır; çağıran modül işin asıl cevabını görür.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { postStrategyBatch } from '../../src/vela/web/static/js/api.js';
import { clockText, finalAnswer } from '../../src/vela/web/static/js/late-answer.js';

const pending = () => new Response('{}', { status: 202, headers: { 'X-Vela-Bekleyen': 'k1' } });
const ready = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'X-Vela-Hazir': 'k1' } });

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
  const answers = [new TypeError('Failed to fetch'), new Response('', { status: 524 }), ready({ tamam: 1 })];
  await withAnswers(answers, async () => {
    const answer = await finalAnswer(pending(), 0, 1);
    assert.deepEqual(await answer.json(), { tamam: 1 });
  });
});

test('geçen süre dakika ve saniye olarak yazılır', () => {
  assert.equal(clockText(75_400), '1:15');
  assert.equal(clockText(9_000), '0:09');
});
