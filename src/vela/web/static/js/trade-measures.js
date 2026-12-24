// G-1420: Sortino ve kâr faktörünün adı, yazısı ve açıklaması; tek strateji testi ile aday raporu aynısını gösterir.

import { decimal, isMissing } from './format.js';

export const SORTINO_HINT = 'Sharpe gibi, ama yalnızca kayıplı günlerin oynaklığına bölünür: yukarı sıçramalar cezalandırılmaz.';
export const PROFIT_FACTOR_HINT = 'Kazandıran işlemlerin net getiri toplamı / kaybettirenlerin net getiri toplamı. 1\'in altı zarar demektir. '
  + 'Maliyet ve pozisyon büyüklüğü dahil, boştaki paranın faizi hariç; her işlem eşit sayılır, açık işlem son fiyatla girer.';

/** Kâr faktörü; kaybettiren işlem yoksa oran hesaplanamaz, bunu yazıyla söyler. */
export function profitFactorText(value, winRate) {
  return isMissing(value) && winRate > 0 ? 'zararlı işlem yok' : decimal(value);
}
