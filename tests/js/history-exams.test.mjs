import assert from 'node:assert/strict';
import test from 'node:test';

import { examSummary, exams, neighbourExam } from '../../src/vela/web/static/js/history-exams.js';

const strong = {
  workshop: true, metrics: { total_return: 1.2, sharpe: 0.9, trades: 12 }, benchmark: { total_return: 0.5, sharpe: 0.5 },
  lookahead: [], decision: 'aday', chance: 0.03, trials: 40,
  windows: [{ beat: true }, { beat: true }, { beat: false }], cost: { double_cost_bps: 20, excess: 0.7, excess_at_double: 0.6 },
  withoutBest: { trades: 12, total_return: 0.8 }, neighbour: { score: 82, label: 'sağlam' },
  crosses: [{ target: 'SP100', cross: { verdict: 'yayiliyor', beat: 70, tested: 100, share: 0.7 } }], final: null,
};
const status = (view) => Object.fromEntries(exams(view).map((exam) => [exam.name, exam.status]));

test('exams: güçlü atölye denemesi bütün ölçülen sınavları geçer (G-1262)', () => {
  const result = status(strong);
  assert.deepEqual([...new Set(Object.entries(result).filter(([name]) => name !== 'Final dönem').map(([, value]) => value))], ['gecti']);
  assert.equal(result['Final dönem'], 'yok');
  assert.deepEqual(examSummary(exams(strong)), { passed: 9, failed: 0, missing: 1 });
});

test('exams: her sınav kendi ölçüsünden kalır', () => {
  const weak = {
    ...strong, metrics: { total_return: 0.4, sharpe: 0.3, trades: 2 }, lookahead: ['2020-01-02'], chance: 0.4,
    windows: [{ beat: true }, { beat: false }, { beat: false }], cost: { double_cost_bps: 20, excess: 0.1, excess_at_double: -0.1 },
    withoutBest: { trades: 2, total_return: null }, neighbour: { score: 20, label: 'kırılgan' },
    crosses: [{ target: 'SP100', cross: { verdict: 'geride', beat: 20, tested: 100, share: 0.2 } }],
  };
  assert.deepEqual(examSummary(exams(weak)), { passed: 0, failed: 9, missing: 1 });
});

test('exams: ölçülmeyen sınav kaldı sayılmaz, nedeni yazılır', () => {
  const bare = { workshop: false, metrics: { total_return: 0.1, sharpe: 0.5, trades: 9 }, benchmark: { total_return: 0.2, sharpe: 0.4 },
    lookahead: null, deflated: null, trials: 1, withoutBest: null, neighbour: null, crosses: [] };
  const list = exams(bare);
  assert.equal(list.find((exam) => exam.name === 'Şans testi').status, 'yok');
  assert.equal(list.filter((exam) => exam.status === 'kaldi').length, 0);
  assert.ok(list.every((exam) => exam.text));
  assert.equal(status({ ...bare, chance: 0.03, trials: 8 })['Şans testi'], 'gecti');
  assert.equal(status({ ...bare, chance: 0.4, trials: 8 })['Şans testi'], 'kaldi');
  assert.equal(status({ ...bare, chance: null, trials: 8 })['Şans testi'], 'yok');
  assert.equal(status({ ...strong, decision: 'ölçülüyor', chance: null })['Şans testi'], 'yok');
});

test('exams: şans hükmü her kayıtta aynı testtendir, deflated Sharpe onu değiştirmez (G-2147)', () => {
  const luck = (view) => exams(view).find((exam) => exam.name === 'Şans testi');
  const saved = { ...strong, workshop: false, decision: undefined };
  assert.deepEqual(luck(saved), luck(strong));
  assert.deepEqual(luck({ ...saved, deflated: 0.99, chance: 0.4 }), luck({ ...strong, chance: 0.4 }));
  assert.equal(luck({ ...saved, deflated: 0.99, chance: undefined }).status, 'yok');
});

test('exams: kazandırmayan strateji "en iyi 5 işlem olmadan" sınavını geçmiş sayılmaz', () => {
  const losing = { ...strong, metrics: { ...strong.metrics, total_return: -0.16 }, withoutBest: { trades: 32, total_return: -0.43 } };
  assert.equal(status(losing)['En iyi 5 işlem olmadan'], 'yok');
});

test('neighbourExam: orta sağlamlık ne geçer ne kalır sayılmaz; komşusuz arama ölçülmedi', () => {
  assert.equal(neighbourExam({ score: 55, label: 'orta' }).status, 'orta');
  assert.equal(neighbourExam({ score: null, label: null }).status, 'yok');
  assert.equal(neighbourExam(null).status, 'yok');
  const other = { score: 85, label: 'sağlam', best: { params: { n: 10 } } };
  assert.equal(neighbourExam(other, { n: 10, m: 3 }).status, 'gecti');
  assert.equal(neighbourExam(other, { n: 35, m: 3 }).status, 'yok'); // aramanın en iyisi bu sonucun ayarı değil
});

test("exams: endekse ya da mevduata karşı yapılan testte al-tut sınavı ölçülmemiş sayılır", () => {
  assert.equal(status({ ...strong, benchmarkLabel: 'Mevduat' })["Riske göre al-tut'u geçme"], 'yok');
});

test('exams: eşit yıl kazanılmış sayılmaz ve ayrıca yazılır (G-1366)', () => {
  const tie = { strategy: 0.5, benchmark: 0.5, beat: false };
  const view = { ...strong, windows: [tie, tie, { strategy: 0.2, benchmark: 0.1, beat: true }] };
  const exam = exams(view).find((item) => item.name === 'Kayan pencere');
  assert.equal(exam.status, 'kaldi');
  assert.equal(exam.text, "Kayan pencere: al-tut'tan iyi 1 / 3 pencere (2 eşit)");
});

test("exams: al-tut'la aynı sonuç hesap artığıyla geçmiş sayılmaz (G-1366)", () => {
  const same = { ...strong, metrics: { ...strong.metrics, sharpe: 0.5 + 1e-15 }, cost: { ...strong.cost, excess_at_double: 1e-14 } };
  assert.equal(status(same)["Riske göre al-tut'u geçme"], 'kaldi');
  assert.equal(status(same)['İki kat maliyet'], 'kaldi');
});

test('exams: çapraz testin ölçüsü yeni kayıtta risk, eski kayıtta Sharpe', () => {
  const text = (edge) => exams({ ...strong, crosses: [{ target: 'SP100', cross: { ...strong.crosses[0].cross, ...edge } }] })
    .find((exam) => exam.name === 'Başka semboller').text;
  assert.match(text({}), /\(Sharpe\)/);
  assert.match(text({ edge: null }), /\(riske göre\)/);
});
