// G-960: test ekranlarının ortak şans satırı (sunucudaki `screen_chance`). Saf işlev (DOM yok).
import { isMissing, percent } from './format.js';

export const CHANCE_LIMIT = 0.05; // sunucudaki vela.validation.luck.ALPHA

/** `{text, warning}`; final ve saatlik testte ya da geleceğe bakan kodda null (o sonuç zaten geçersiz sayılır). */
export function chanceNote(chance, lookahead) {
  if (!chance || (Array.isArray(lookahead) ? lookahead.length > 0 : lookahead)) return null;
  if (isMissing(chance.p)) {
    return { text: "Şans testi yapılamadı: veri bir yıldan kısa ya da aynı piyasa riskindeki al-tut'tan farkı yok", warning: false };
  }
  return {
    text: `Şansla çıkma olasılığı ${percent(chance.p)} (${chance.trials} deneme hesaba katıldı; en çok ${percent(CHANCE_LIMIT)} olmalı)`,
    warning: chance.p > CHANCE_LIMIT,
  };
}
