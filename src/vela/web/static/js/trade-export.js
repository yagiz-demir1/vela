// G-1421: tek testin işlem listesi CSV olarak. Excel dosyayı çift tıklamayla doğru açsın diye ayraç ve ondalık işareti
// sayfanın dilindeki gibidir: Türkçe ve Almancada ";" ile "1,5", İngilizcede "," ile "1.5". Yüzdeler 100 ile çarpılmıştır.

const number = (key, scale = 1) => (trade) => (Number.isFinite(trade[key]) ? Number((trade[key] * scale).toFixed(6)) : '');

// [başlık, işlem → değer]; başlıklar sözlükten çevrilir
const COLUMNS = [
  ['Giriş tarihi', (trade) => trade.giris_tarihi],
  ['Giriş fiyatı', number('giris_fiyati')],
  ['Çıkış tarihi', (trade) => trade.cikis_tarihi ?? ''], // açık işlemde boş
  ['Çıkış fiyatı', number('cikis_fiyati')],
  ['Getiri (%)', number('getiri', 100)],
  ['Net getiri (%)', number('net_getiri', 100)],
  ['En kötü nokta (%)', number('en_kotu', 100)],
  ['En iyi nokta (%)', number('en_iyi', 100)],
  ['Gün', number('gun')],
];
// G-1410: gün içi emir varsa işlemin neden kapandığı (`engine/orders.py`)
const EXIT_REASONS = {
  sinyal: 'Sinyal', 'zarar kes': 'Zarar kes', 'kâr al': 'Kâr al', 'takip eden stop': 'Takip eden stop',
  'gün sonu': 'Gün sonu', 'düşüş sınırı': 'Düşüş sınırı',
};
export const exitReason = (trade) => EXIT_REASONS[trade.neden] ?? '';

/** `side(trade)`: yönün yazısı; `translate`: metni sayfanın diline çeviren işlev; `language`: "tr", "en" ya da "de". `currency`: fiyatların
 * ve getirilerin parası farklıysa ikisi ({price, result}), başlığa yazılır (G-2259). */
export function tradesCsv(trades, side, translate, language, currency = null) {
  const english = language === 'en';
  const separator = english ? ',' : ';';
  const cell = (value) => {
    const text = typeof value === 'number' && !english ? String(value).replace('.', ',') : String(value);
    return /[",;\n]/.test(text) && typeof value !== 'number' ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const base = trades.some((trade) => 'saat' in trade) ? [...COLUMNS.slice(0, -1), ['Süre (saat)', number('saat')]] : COLUMNS; // G-1472
  const columns = trades.some((trade) => 'neden' in trade)
    ? [...base, ['Çıkış nedeni', (trade) => translate(exitReason(trade))]] : base;
  const money = (label) => (!currency ? '' : / fiyatı$/.test(label) ? ` ${currency.price}` : label.endsWith('(%)') ? ` ${currency.result}` : '');
  const rows = [['#', translate('Yön'), ...columns.map(([label]) => translate(label) + money(label))],
    ...trades.map((trade, index) => [index + 1, translate(side(trade)), ...columns.map(([, value]) => value(trade))])];
  return `\ufeff${rows.map((row) => row.map(cell).join(separator)).join('\r\n')}\r\n`; // BOM: Excel Türkçe harfleri tanısın
}
