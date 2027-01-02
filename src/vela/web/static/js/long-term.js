// Uzun Vade sayfalarının ortak kurulumu ve haberleri (G-2324); app.js yalnız bunu çağırır.
import { reloadBaskets, setupBasketPage, symbolsArrived } from './basket.js';
import { futureSymbolsArrived, setupBasketFuturePage } from './basket-future.js';
import { historySymbolsArrived, setupBasketHistoryPage } from './basket-history.js';
import { companiesArrived, setupCompaniesPage } from './companies.js';
import { holdingsArrived, holdingsSymbolsArrived, setupHoldingsPage } from './holdings.js';

/** `getSymbols()`: sembol → bilgisi (Map). `onOpenFinancials(sembol)`: Şirketler'de satıra basınca. */
export function setupLongTermPages({ getSymbols, onOpenFinancials }) {
  setupBasketPage({ getSymbols }); // G-2312
  setupBasketHistoryPage({ getSymbols }); // G-2318
  setupBasketFuturePage({ getSymbols }); // G-2331
  setupCompaniesPage({ getSymbols, onOpenFinancials }); // G-2324
  setupHoldingsPage({ getSymbols }); // G-2323
}

/** Sembol listesi geldi: açık sayfa adları yazar. */
export function longTermSymbolsArrived() {
  symbolsArrived();
  historySymbolsArrived();
  futureSymbolsArrived();
  companiesArrived();
  holdingsSymbolsArrived();
}

/** Başka bilgisayardan gelen kayıtlar: [tür, …] satırları. */
export function longTermRecordsArrived(items) {
  const has = (wanted) => items.some(([kind]) => kind === wanted);
  if (has('sepet')) {
    reloadBaskets();
    companiesArrived();
  }
  if (has('alim') || has('sepet')) holdingsArrived();
}
