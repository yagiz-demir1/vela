// G-1420, G-1460: Sortino, kâr faktörü ve en kötü / en iyi noktanın adı, yazısı ve açıklaması; bütün tablolar aynısını gösterir.

import { decimal, isMissing, percent } from './format.js';

export const SORTINO_HINT = 'Sharpe gibi, ama yalnızca kayıplı günlerin oynaklığına bölünür: yukarı sıçramalar cezalandırılmaz.';
export const PROFIT_FACTOR_HINT = 'Kazandıran işlemlerin net getiri toplamı / kaybettirenlerin net getiri toplamı. 1\'in altı zarar demektir. '
  + 'Maliyet ve pozisyon büyüklüğü dahil, boştaki paranın faizi hariç; her işlem eşit sayılır, açık işlem son fiyatla girer.';

export const WORST_BEST_LABEL = 'Ort. en kötü / en iyi';
export const WORST_BEST_HINT = 'İşlem sürerken görülen en büyük kayıp ve en büyük kazancın (MAE / MFE) işlem başına ortalaması; giriş fiyatına göre, maliyetsiz.';
const HINTS = { sortino: SORTINO_HINT, 'kar-faktoru': PROFIT_FACTOR_HINT, 'en-kotu-iyi': WORST_BEST_HINT };

/** index.html'deki tabloların `data-olcu` başlıklarına açıklamalarını yazar. */
export function showMeasureHints() {
  for (const head of document.querySelectorAll('th[data-olcu]')) head.title = HINTS[head.dataset.olcu];
}

/** "-%3,1 / +%6,4"; ölçülmemişse (eski kayıt, işlem yok) "–". */
export const worstBestText = ({ avg_worst: worst, avg_best: best }) => (
  isMissing(worst) || isMissing(best) ? '–' : `${percent(worst, true)} / ${percent(best, true)}`);

/** Kâr faktörü; kaybettiren işlem yoksa oran hesaplanamaz, bunu yazıyla söyler. */
export function profitFactorText(value, winRate) {
  return isMissing(value) && winRate > 0 ? 'zararlı işlem yok' : decimal(value);
}
