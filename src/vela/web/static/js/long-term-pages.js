// Uzun Vade sayfalarının (Sepet, Geçmiş, Takip) kurulumu ve haberleri; app.js sadece burayı çağırır.
import { reloadBaskets, setupBasketPage, symbolsArrived } from './basket.js';
import { historySymbolsArrived, setupBasketHistoryPage } from './basket-history.js';
import { holdingsArrived, holdingsSymbolsArrived, setupHoldingsPage } from './holdings.js';

/** `getSymbols`: sembol koduna göre sembol haritasını verir. */
export function setupLongTermPages(getSymbols) {
  setupBasketPage({ getSymbols });
  setupHoldingsPage({ getSymbols });
  setupBasketHistoryPage({ getSymbols });
}

/** Sembol listesi geldi. */
export function longTermSymbolsArrived() {
  symbolsArrived();
  historySymbolsArrived();
  holdingsSymbolsArrived();
}

/** Hesaptan gelen kayıtlar: `[[tür, anahtar], …]`. */
export function longTermArrived(items) {
  const has = (...kinds) => items.some(([kind]) => kinds.includes(kind));
  if (has('sepet')) reloadBaskets();
  if (has('alim', 'sepet')) holdingsArrived();
}
