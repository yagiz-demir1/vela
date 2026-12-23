// G-1012: "en iyi 5 işlem olmasaydı" satırı ve cümlesi; tek strateji testi ile aday raporu aynısını gösterir. Hesap
// sunucuda (`metrics/trades.py` → `best_trades_report`): en çok kazandıran 5 işlemin günleri nakitte geçmiş sayılır.

import { percent } from './format.js';

export const BEST_TRADES_LABEL = 'En iyi 5 işlem olmadan getiri';

/** `{text, warning}`; işlem yoksa ya da eski kayıtta hesap yoksa null. `total`, `hold`: strateji ve karşılaştırma getirisi. */
export function bestTradesNote(part, total, hold) {
  if (!part || !part.trades) return null;
  if (part.total_return === null) {
    return { warning: true, text: `Sadece ${part.trades} işlem var: sonuç birkaç işleme dayanıyor, şanstan ayırt edilemez.` };
  }
  const text = `En iyi 5 işlem olmasaydı toplam getiri ${percent(part.total_return, true)} olurdu `
    + `(asıl sonuç ${percent(total, true)}, işlem sayısı ${part.trades}).`;
  if (total > 0 && part.total_return <= 0) return { warning: true, text: `${text} Kazancın tamamı bu 5 işlemden geliyor.` };
  if (total > hold && part.total_return <= hold) {
    return { warning: true, text: `${text} Karşılaştırmayı (${percent(hold, true)}) geçmesi bu 5 işleme bağlı.` };
  }
  return { warning: false, text };
}
