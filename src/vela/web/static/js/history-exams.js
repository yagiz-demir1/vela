// G-1262: bir sonucun geçtiği, kaldığı ve ölçülmeyen sınavlar. Saf işlevler (DOM yok). Yeni hesap yapılmaz: her sınav
// sunucunun zaten ölçtüğü sayıdan okunur; sınırlar atölye raporundakilerle aynıdır.
import { bestTradesNote } from './best-trades.js';
import { CHANCE_LIMIT } from './chance-note.js';
import { VERDICTS } from './cross-verdicts.js';
import { beats, decimal, isMissing, isoDay, percent, windowsSummary } from './format.js';

const MIN_TRADES = 3; // sunucudaki store.MIN_BEST_TRADES

const exam = (name, status, text) => ({ name, status, text });
const verdict = (passed) => (passed ? 'gecti' : 'kaldi');
const NOT_HERE = 'Bu test türünde ölçülmez: geriye dönük teste gönderince ölçülür.';

function lookaheadExam({ lookahead, smoothed }) {
  const name = 'Geleceğe bakma';
  if (smoothed?.length) {
    return exam(name, 'kaldi', `Geleceğe bakıyor: ${smoothed.join(', ')} serisinin geçmiş değerleri sonradan değişiyor. `
      + 'Bu sonuç gerçekte elde edilemez.');
  }
  if (lookahead === null || lookahead === undefined) return exam(name, 'yok', 'Eski kayıt: bu denetim saklanmamış.');
  const found = Array.isArray(lookahead) ? lookahead.length > 0 : lookahead;
  if (!found) return exam(name, 'gecti', 'Geleceğe bakma testi geçti');
  return exam(name, 'kaldi', Array.isArray(lookahead)
    ? `Geleceğe bakıyor: ${lookahead.length} günde ileriki veriyi kullanıyor (ilk: ${isoDay(lookahead[0])}). Bu sonuç gerçekte elde edilemez.`
    : 'Geleceğe bakıyor: ileriki veriyi kullanıyor. Bu sonuç gerçekte elde edilemez.');
}

// Tek şans hükmü (G-2147): her kayıtta aynı test (`vela.validation.luck`). Deflated Sharpe başka bir ölçüdür, burada hüküm vermez.
function luckExam({ decision, chance, trials }) {
  const name = 'Şans testi';
  if (decision === 'ölçülüyor') return exam(name, 'yok', 'Şans testi arama bitince yapılır (bütün adaylar birlikte ölçülür)');
  if (decision === 'ölçülemedi') {
    return exam(name, 'yok', 'Şans testi yapılamadı: faiz ya da kur verisi alınamadı; sayfa yeniden açılınca denenir');
  }
  if (chance === undefined) return exam(name, 'yok', 'Bu kayıtta ölçülmemiş.'); // eski kayıt, final dönemi ya da saatlik mum
  if (isMissing(chance)) {
    return exam(name, 'yok', "Şans testi yapılamadı: veri bir yıldan kısa ya da aynı piyasa riskindeki al-tut'tan farkı yok");
  }
  return exam(name, verdict(chance <= CHANCE_LIMIT),
    `Şansla çıkma olasılığı ${percent(chance)} (${trials} deneme hesaba katıldı; en çok ${percent(CHANCE_LIMIT)} olmalı)`);
}

function windowsExam({ workshop, windows }) {
  const name = 'Kayan pencere';
  if (!workshop) return exam(name, 'yok', NOT_HERE);
  if (!windows?.length) return exam(name, 'yok', 'Kayan pencere: geliştirme dönemi kısa (3 yıl eğitim + 1 yıl test gerekir)');
  const beaten = windows.filter((window) => window.beat).length;
  return exam(name, verdict(2 * beaten >= windows.length), windowsSummary(windows));
}

function costExam({ workshop, cost }) {
  const name = 'İki kat maliyet';
  if (!workshop || !cost) return exam(name, 'yok', NOT_HERE);
  return exam(name, verdict(beats(cost.excess_at_double, 0)), `İşlem maliyeti ${cost.double_cost_bps} bps olunca al-tut'a fark `
    + `${percent(cost.excess, true)} → ${percent(cost.excess_at_double, true)}`);
}

function bestTradesExam({ withoutBest, metrics, benchmark }) {
  const name = 'En iyi 5 işlem olmadan';
  if (!isMissing(metrics.total_return) && metrics.total_return <= 0) return exam(name, 'yok', 'Strateji zaten kazandırmamış: bu sınav anlamlı değil.');
  const note = bestTradesNote(withoutBest, metrics.total_return, benchmark.total_return);
  return note ? exam(name, verdict(!note.warning), note.text) : exam(name, 'yok', 'Bu kayıtta ölçülmemiş.');
}

/** `map`: parametre aramasının `param_map`'i (bu sonucun kendisi ya da ondan gönderilen arama); yoksa null. */
export function neighbourExam(map, params = null) {
  const name = 'Komşu ayarlar';
  if (!map) return exam(name, 'yok', 'Henüz ölçülmedi: parametre aramaya gönder.');
  if (isMissing(map.score)) return exam(name, 'yok', 'Sağlamlık ölçülemedi: en iyinin komşusu yok (bir parametreye en az 2 değer ver).');
  const best = map.best?.params ?? {};
  if (params && Object.entries(best).some(([key, value]) => params[key] !== value)) {
    return exam(name, 'yok', `Arama başka bir ayarı en iyi buldu (${Object.entries(best).map(([key, value]) => `${key} = ${value}`).join(', ')}): bu ayarın komşuları ölçülmedi.`);
  }
  const status = map.label === 'orta' ? 'orta' : verdict(map.label === 'sağlam');
  return exam(name, status, `Sağlamlık ${map.score}/100 (${map.label}): 70 ve üstü sağlam, 40 altı kırılgan`);
}

function crossExams(crosses) {
  const name = 'Başka semboller';
  if (!crosses.length) return [exam(name, 'yok', 'Henüz ölçülmedi: çapraz teste gönder.')];
  return crosses.map(({ target, cross }) => {
    const text = `${target}: ${cross.tested} sembolün ${cross.beat} tanesinde al-tut'u yendi (${cross.edge === undefined ? 'Sharpe' : 'riske göre'})`;
    const status = { yayiliyor: 'gecti', geride: 'kaldi', karisik: 'kaldi' }[cross.verdict] ?? 'yok';
    return exam(name, status, `${text} · ${VERDICTS[cross.verdict]?.[0] ?? '–'}`);
  });
}

function finalExam({ workshop, period, final }) {
  const name = 'Final dönem';
  if (!workshop) {
    return exam(name, 'yok', period === 'final' ? 'Bu sonuç zaten final döneminde ölçüldü.' : 'Final dönem: henüz açılmadı');
  }
  if (!final) return exam(name, 'yok', 'Final dönem: henüz açılmadı');
  return exam(name, verdict(beats(final.metrics.total_return, final.benchmark.total_return)),
    `Final dönemde getiri ${percent(final.metrics.total_return, true)}, al-tut ${percent(final.benchmark.total_return, true)}`);
}

/** Sınav listesi: `{name, status: gecti | kaldi | orta | yok, text}`. `view`, `history-detail.js`'te kurulur. */
export function exams(view) {
  const { metrics, benchmark } = view;
  const trades = metrics.trades ?? 0;
  const measured = !isMissing(metrics.sharpe) && !isMissing(benchmark.sharpe);
  return [
    view.benchmarkLabel // karşılaştırma al-tut değilse bu sınav ölçülmemiştir
      ? exam("Riske göre al-tut'u geçme", 'yok', `Al-tut ölçülmedi, karşılaştırma başka (${view.benchmarkLabel}): `
        + `Sharpe ${decimal(metrics.sharpe)}, karşılaştırma ${decimal(benchmark.sharpe)}`)
      : exam("Riske göre al-tut'u geçme", measured ? verdict(beats(metrics.sharpe, benchmark.sharpe)) : 'yok',
        `Sharpe ${decimal(metrics.sharpe)}, al-tut ${decimal(benchmark.sharpe)}`),
    exam('İşlem sayısı', verdict(trades >= MIN_TRADES), `${trades} işlem (en az ${MIN_TRADES} gerekir)`),
    lookaheadExam(view), luckExam(view), windowsExam(view), costExam(view), bestTradesExam(view),
    neighbourExam(view.neighbour, view.params), ...crossExams(view.crosses), finalExam(view),
  ];
}

const IN_STRATEGY_TEST = ['Şans testi', 'Komşu ayarlar', 'Başka semboller', 'Final dönem'];
/** Strateji testinin dört adımının karşılığı olmayan sınavlar. */
export const otherExams = (view) => exams(view).filter(({ name }) => !IN_STRATEGY_TEST.includes(name));

/** Kaç sınav geçti, kaldı, ölçülmedi ("orta" kalmış sayılmaz, ayrıca sayılmaz). */
export function examSummary(list) {
  const count = (status) => list.filter((item) => item.status === status).length;
  return { passed: count('gecti'), failed: count('kaldi'), missing: count('yok') };
}
