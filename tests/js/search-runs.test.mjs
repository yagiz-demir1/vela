// G-1595: search-runs.js (node --test): Sonuç geçmişinde bir aramanın bütün denemeleri.
import assert from 'node:assert/strict';
import test from 'node:test';

import { orderRuns, runLabel, valueNotes } from '../../src/vela/web/static/js/search-runs.js';

const IDEAS = ['Hafta sonu haberi', 'Düşen pazartesi', 'Ay başı: ilk 15 gün', 'Eylül zayıflığı', 'Yılbaşı haftası'];
const code = (ideas) => ['@strateji(ad="E1", parametreler={"fikir": 1})', 'def e1(f, g, p):', '    K = [',
  ...ideas.map((text, i) => `        lambda: f.close > ${i},  # ${i + 1} ${text}`), '    ]'].join('\n');
const run = (id, sharpe, extra = {}) => ({ id, result: sharpe === undefined ? null : { metrics: { sharpe } }, ...extra });

test('valueNotes: numaralı fikir listesinde her değerin yanındaki açıklama okunur', () => {
  const notes = valueNotes(code(IDEAS), [1, 2, 3, 4, 5]);
  assert.equal(notes.get(1), 'Hafta sonu haberi');
  assert.equal(notes.get(3), 'Ay başı: ilk 15 gün');
  assert.equal(notes.size, 5);
});

test('valueNotes: 12 değeri 1 sanılmaz', () => {
  const many = Array.from({ length: 12 }, (_, i) => `Fikir adı ${i + 1}`);
  assert.equal(valueNotes(code(many), many.map((_, i) => i + 1)).get(12), 'Fikir adı 12');
});

test('valueNotes: bir değerin açıklaması yoksa ya da iki taneyse hiçbirine ad verilmez', () => {
  assert.equal(valueNotes(code(IDEAS), [1, 2, 3, 4, 5, 6]).size, 0);
  assert.equal(valueNotes(`${code(IDEAS)}\n# 2 başka bir not`, [1, 2, 3, 4, 5]).size, 0);
});

test('valueNotes: birkaç değerli aramada kodun "1., 2., 3. adım" yorumları fikir adı sayılmaz', () => {
  assert.equal(valueNotes(code(IDEAS), [1, 2, 3]).size, 0);
});

test('valueNotes: kodun numaralı adım yorumları (ayrı satırda ya da komutun sonunda) fikir adı sayılmaz', () => {
  const steps = ['Trend filtresi', 'Hacim', 'Giriş', 'Korkuluk', 'Çıkış'];
  assert.equal(valueNotes(steps.map((text, i) => `    # ${i + 1}. ${text}\n    a${i} = g.sma(p.gun)`).join('\n'), [1, 2, 3, 4, 5]).size, 0);
  assert.equal(valueNotes(steps.map((text, i) => `    a${i} = g.sma(p.gun)  # ${i + 1}. ${text}`).join('\n'), [1, 2, 3, 4, 5]).size, 0);
});

test('valueNotes: listenin son öğesinde virgül olmayabilir', () => {
  assert.equal(valueNotes(code(IDEAS).replace('> 4,  # 5', '> 4  # 5'), [1, 2, 3, 4, 5]).get(5), 'Yılbaşı haftası');
});

test('runLabel: aramada değişen değerler; sabit kalan yazılmaz', () => {
  assert.equal(runLabel({ code_params: { hizli: 10, yavas: 50 } }, ['hizli']), 'hizli = 10');
  assert.equal(runLabel({ code_params: { hizli: 10, yavas: 50 } }, ['hizli', 'yavas']), 'hizli = 10, yavas = 50');
});

test('orderRuns: en iyi Sharpe üstte; az işlemli olanlar altında, hatalılar en sonda; verilen dizi değişmez', () => {
  const runs = [run(1, 0.2), run(2), run(3, 9, { few_trades: true }), run(4, 0.7), run(5, null)];
  assert.deepEqual(orderRuns(runs).map((item) => item.id), [4, 1, 5, 3, 2]);
  assert.deepEqual(runs.map((item) => item.id), [1, 2, 3, 4, 5]);
});
