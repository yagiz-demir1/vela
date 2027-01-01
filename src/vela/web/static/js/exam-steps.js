// Strateji testinin dört adımının (G-2020) ekrandaki sonucu ve düğmenin hâli. Saf işlevler (DOM yok): sayılar ve hükümler
// sunucudan gelir (`/api/strategy-exam`), burada yalnız yazıya çevrilir.
import { isMissing, percent } from './format.js';

export const STEPS = { sans: 'Şans', parametre: 'Parametre', capraz: 'Çapraz', final: 'Final' };
const RECOMMENDED = { hisse: ['SP100', 'FTSE100', 'NASDAQ100', 'BIST100'], emtia: ['Emtia'] }; // varlık türü → listeler
const RECOMMENDED_COUNT = 2;
export const MAX_LISTS = 5; // sunucudaki exam_api.MAX_LISTS

const running = {
  sans: () => 'Bütün denemeler birlikte ölçülüyor',
  parametre: (progress) => (progress ? `Komşu ayar ${progress.done} / ${progress.total}` : 'Komşu ayarlar ölçülüyor'),
  capraz: () => 'Listelerin sembolleri ölçülüyor',
  final: () => 'Final dönemi ölçülüyor',
};

const finished = {
  sans({ p, lookahead }) {
    if (lookahead?.length) return 'Geleceğe bakıyor';
    return isMissing(p) ? "Al-tut'tan ayrı bir getirisi yok" : `Şansla çıkma olasılığı ${percent(p)}`;
  },
  parametre({ score, beats, sharpe }) {
    if (isMissing(score)) return 'Değişecek sayısal ayarı yok';
    if (beats && !beats.own && sharpe === null) return 'Kendi ayarın çok az işlem yaptı';
    if (beats && !beats.own) return "Kendi ayarın riske göre al-tut'un gerisinde";
    if (beats && 2 * beats.near < beats.of) return `Al-tut'u riske göre yenen komşu ayar: ${beats.near} / ${beats.of}`;
    return `Komşu ayarlarda korunan sonuç: %${score}`;
  },
  capraz: ({ summary }) => (summary.tested ? `${summary.beat} / ${summary.tested} sembolde al-tut'u yendi` : 'Listelerde yeni sembol yok'),
  final: ({ metrics, benchmark }) => `Getiri ${percent(metrics.total_return, true)}, al-tut ${percent(benchmark.total_return, true)}`,
};

function text(key, step, exam) {
  if (step.status === 'calisiyor') return running[key](exam.progress);
  if (step.status === 'bekliyor') return exam.status === 'calisiyor' ? 'Sırada' : 'Koşmadı';
  if (step.status === 'acilmadi') return `Açılmadı: ${step.reason.map((name) => STEPS[name]).join(', ')}`;
  return step.error ? 'Ölçülemedi' : finished[key](step);
}

const pointsText = (part) => (part ? `${part.points} / ${part.max}` : '');

/** Dört adım sırayla: `{key, name, status, text, points, step}`; `points` test bitince dolar. */
export const stepRows = (exam) => Object.entries(STEPS).map(([key, name]) => ({
  key, name, step: exam.steps[key], status: exam.steps[key].status, text: text(key, exam.steps[key], exam),
  points: pointsText(exam.score?.parts.find((part) => part.key === key)),
}));

const CUTS = {
  sans: (raw, limit) => `Toplam ${raw}; şans testini geçemediği için puan en çok ${limit}.`,
  final: (raw, limit) => `Toplam ${raw}; finalden kaldığı için puan en çok ${limit}.`,
  capraz: (raw, limit) => `Toplam ${raw}; çapraz testi geçemediği için puan en çok ${limit}.`,
};

/** Puanın dökümü (G-2022): `{rows: [{name, text, share}], cut}`; `cut`: puan tavanda kaldıysa nedeni, yoksa ''. */
export const scoreRows = ({ raw, cap, parts }) => ({
  rows: parts.map((part) => ({ name: STEPS[part.key] ?? 'Risk ve maliyet', text: pointsText(part), share: part.points / part.max })),
  cut: cap ? CUTS[cap.step](raw, cap.limit) : '',
});

/** Düğme: `action` ask (listeleri sor) | start (sormadan sürdür) | stop | show (kayıtlı sonuç). */
export function buttonState(exam) {
  if (!exam) return { action: 'ask', text: 'Stratejiyi test et' };
  const steps = Object.values(exam.steps);
  if (exam.status === 'calisiyor') {
    const at = steps.findIndex(({ status }) => status === 'calisiyor' || status === 'bekliyor');
    return { action: 'stop', text: `Durdur · ${at < 0 ? steps.length : at + 1} / ${steps.length}` };
  }
  if (exam.status === 'durduruldu') return { action: 'start', text: 'Kaldığı yerden sürdür' };
  if (exam.steps.capraz.error) return { action: 'ask', text: 'Yeniden dene' }; // listesi silinmiş olabilir: yeniden sorulur
  if (exam.status === 'hata' || steps.some(({ error }) => error)) return { action: 'start', text: 'Yeniden dene' };
  if (exam.steps.capraz.status === 'yok') return { action: 'ask', text: 'Çapraz teste liste ekle' }; // 5'ten az sembol: hüküm yok
  return { action: 'show', text: 'Rapora git' };
}

/** Hazır öneri: stratejinin denendiği liste kendisini sınayamaz. `names`: seçilebilen listeler; `kind`: varlık türü. Endeksin ya da
 * dövizin stratejisi hisse listesinde sınanmaz (G-2105): önerisi yoktur. */
export const recommendedLists = (names, own, kind = 'hisse') => (RECOMMENDED[kind] ?? []).filter((name) => name !== own && names.includes(name)).slice(0, RECOMMENDED_COUNT);

/** Komşu ayarların tablosu: en çok iki ayarda `{names, columns, rows: [{value, cells}]}`, fazlasında null (liste çizilir). */
export function neighbourGrid({ params, sharpe, neighbours }) {
  const all = [{ params, sharpe, own: true }, ...neighbours];
  const names = Object.keys(params).filter((name) => neighbours.some((row) => row.params[name] !== params[name]));
  if (!names.length || names.length > 2) return null;
  const [x, y] = names;
  const values = (name) => [...new Set(all.map((row) => row.params[name]))].sort((a, b) => a - b);
  const cell = (column, row) => all.find((item) => item.params[x] === column && (!y || item.params[y] === row)) ?? null;
  return { names, columns: values(x), rows: (y ? values(y) : [null]).map((value) => ({ value, cells: values(x).map((column) => cell(column, value)) })) };
}
