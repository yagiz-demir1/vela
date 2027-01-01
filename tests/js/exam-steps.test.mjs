// G-2021: strateji testinin düğmesi, adım yazıları, hazır liste önerisi ve komşu ayar tablosu.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { buttonState, neighbourGrid, recommendedLists, scoreRows, stepRows } from '../../src/vela/web/static/js/exam-steps.js';

const WAIT = { status: 'bekliyor' };
const exam = (status, steps = {}, more = {}) => ({ status, steps: { sans: WAIT, parametre: WAIT, capraz: WAIT, final: WAIT, ...steps }, ...more });
const PASS = { status: 'gecti' };

test('the button asks once, then stops, resumes, retries or shows', () => {
  assert.equal(buttonState(null).action, 'ask');
  assert.deepEqual(buttonState(exam('calisiyor', { sans: PASS, parametre: { status: 'calisiyor' } })), { action: 'stop', text: 'Durdur · 2 / 4' });
  assert.equal(buttonState(exam('durduruldu', { sans: PASS })).action, 'start');
  assert.equal(buttonState(exam('hata', { sans: { status: 'yok', error: 'x' } })).text, 'Yeniden dene');
  const failed = { sans: PASS, parametre: PASS, capraz: { status: 'yok', error: 'veri yok' }, final: { status: 'acilmadi', reason: ['capraz'] } };
  assert.deepEqual(buttonState(exam('bitti', failed)), { action: 'ask', text: 'Yeniden dene' }); // liste değiştirilebilsin
  assert.equal(buttonState(exam('bitti', { ...failed, parametre: { status: 'yok', error: 'x' }, capraz: PASS })).action, 'start');
  assert.equal(buttonState(exam('bitti', { ...failed, capraz: { status: 'yok' } })).action, 'ask'); // az sembol: yeni liste eklenebilir
  assert.equal(buttonState(exam('bitti', { ...failed, capraz: PASS })).action, 'show');
});

test('unmeasured steps never look measured', () => {
  const text = (steps, status = 'bitti') => stepRows(exam(status, steps)).map((row) => row.text);
  assert.deepEqual(text({}, 'durduruldu'), ['Koşmadı', 'Koşmadı', 'Koşmadı', 'Koşmadı']);
  const [sans, parametre, capraz, final] = text({
    sans: { status: 'kaldi', p: null, lookahead: ['2020-01-02'] }, parametre: { status: 'yok', score: null, neighbours: [] },
    capraz: { status: 'yok', error: 'veri yok' }, final: { status: 'acilmadi', reason: ['sans', 'capraz'] },
  });
  assert.equal(sans, 'Geleceğe bakıyor');
  assert.equal(parametre, 'Değişecek sayısal ayarı yok');
  assert.equal(capraz, 'Ölçülemedi');
  assert.equal(final, 'Açılmadı: Şans, Çapraz');
});

test('the list the strategy was found on is not recommended', () => {
  const names = ['BIST100', 'SP100', 'NASDAQ100', 'FTSE100'];
  assert.deepEqual(recommendedLists(names, 'THYAO.IS'), ['SP100', 'FTSE100']);
  assert.deepEqual(recommendedLists(names, 'SP100'), ['FTSE100', 'NASDAQ100']);
  assert.deepEqual(recommendedLists(['Benim'], 'SP100'), []);
});

test('an index or commodity strategy is not sent to stock lists', () => {
  const names = ['BIST100', 'SP100', 'FTSE100', 'Emtia'];
  assert.deepEqual(recommendedLists(names, '^GDAXI', 'endeks'), []);
  assert.deepEqual(recommendedLists(names, 'GC=F', 'emtia'), ['Emtia']);
  assert.deepEqual(recommendedLists(names, 'Emtia', 'karma'), []);
});

test('neighbours become a grid for up to two changing parameters', () => {
  const near = (params, sharpe) => ({ params, sharpe, error: null });
  const two = neighbourGrid({ params: { n: 10, k: 2, sabit: 1 }, sharpe: 0.8, neighbours: [
    near({ n: 8, k: 2, sabit: 1 }, 0.5), near({ n: 12, k: 2, sabit: 1 }, 0.6), near({ n: 10, k: 1, sabit: 1 }, 0.7), near({ n: 10, k: 3, sabit: 1 }, null)] });
  assert.deepEqual([two.names, two.columns, two.rows.map((row) => row.value)], [['n', 'k'], [8, 10, 12], [1, 2, 3]]);
  assert.equal(two.rows[1].cells[1].own, true);
  assert.equal(two.rows[0].cells[0], null); // denenmemiş köşe
  const one = neighbourGrid({ params: { n: 10 }, sharpe: 0.8, neighbours: [near({ n: 8 }, 0.5)] });
  assert.deepEqual([one.columns, one.rows.length], [[8, 10], 1]);
  assert.equal(neighbourGrid({ params: { a: 1, b: 2, c: 3 }, sharpe: 1, neighbours: [near({ a: 2, b: 2, c: 3 }, 1), near({ a: 1, b: 3, c: 3 }, 1), near({ a: 1, b: 2, c: 4 }, 1)] }), null);
});

test('score rows carry the points and why the score was cut', () => {
  const parts = [{ key: 'sans', points: 8, max: 30 }, { key: 'risk', points: 7, max: 10 }];
  assert.deepEqual(scoreRows({ raw: 58, cap: { limit: 40, step: 'sans' }, parts }), {
    rows: [{ name: 'Şans', text: '8 / 30', share: 8 / 30 }, { name: 'Risk ve maliyet', text: '7 / 10', share: 0.7 }],
    cut: 'Toplam 58; şans testini geçemediği için puan en çok 40.',
  });
  assert.equal(scoreRows({ raw: 15, cap: null, parts }).cut, '');
  assert.equal(scoreRows({ raw: 75, cap: { limit: 50, step: 'final' }, parts }).cut, 'Toplam 75; finalden kaldığı için puan en çok 50.');
});

test('the parameter row says when the setting or its neighbours trail buy and hold', () => {
  const text = (beats, sharpe = 0.8) => stepRows(exam('bitti', { parametre: { status: 'kaldi', score: 95, neighbours: [], sharpe, ...(beats && { beats }) } }))[1].text;
  assert.equal(text({ own: false, near: 8, of: 8 }), "Kendi ayarın riske göre al-tut'un gerisinde");
  assert.equal(text({ own: false, near: 8, of: 8 }, null), 'Kendi ayarın çok az işlem yaptı');
  assert.equal(text({ own: true, near: 3, of: 8 }), "Al-tut'u riske göre yenen komşu ayar: 3 / 8");
  assert.equal(text({ own: true, near: 4, of: 8 }), 'Komşu ayarlarda korunan sonuç: %95');
  assert.equal(text(null), 'Komşu ayarlarda korunan sonuç: %95'); // eski sonuç
});
