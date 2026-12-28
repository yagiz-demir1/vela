// Sembol penceresinin bölümleri (G-1840): sembol hangi bölümde, hangi alt başlıkta durur, yanında hangi bayraklar çıkar.
// Sayfaya dokunmaz; pencereyi symbol-window.js çizer.

export const PARTS = [['hisse', 'Hisseler'], ['sektor', 'Sektörler'], ['endeks', 'Endeksler'], ['emtia', 'Emtia'], ['doviz', 'Döviz'], ['tahvil', 'Faiz'],
  ['kripto', 'Kripto'], ['fon', 'Fonlar']];
export const MARKETS = [['BIST', 'tr'], ['ABD', 'us'], ['Almanya', 'de'], ['İngiltere', 'gb'], ['Japonya', 'jp']];

const COUNTRY_NAMES = { tr: 'Türkiye', us: 'ABD', de: 'Almanya', uk: 'İngiltere', jp: 'Japonya' }; // sektörlerin başlıkları, bu sırayla
const MARKET_OF_GROUP = { bist: 'BIST', nasdaq: 'ABD', nyse: 'ABD', dax: 'Almanya', ftse: 'İngiltere', nikkei: 'Japonya' };
const OTHER = 'Diğer';
// Pazarın endeksleri, önce gelen önce: iki endekste de olan hisse ilkinde görünür.
const INDEX_HEADINGS = {
  BIST: [['BIST30', 'BIST 30'], ['BIST100', 'BIST 100 (BIST 30 dışı)']],
  ABD: [['NASDAQ100', 'NASDAQ-100'], ['SP500', 'S&P 500 (NASDAQ-100 dışı)']],
  Almanya: [['DAX40', 'DAX 40'], ['MDAX', 'MDAX']],
  İngiltere: [['FTSE100', 'FTSE 100']],
  Japonya: [['N225', 'Nikkei 225']],
};
const VOLATILITY = new Set(['^VIX', '^VIX3M', '^MOVE', '^OVX', '^GVZ']);
const AMERICAS = new Set(['us', 'ca', 'br', 'mx']);
const ASIA_PACIFIC = new Set(['jp', 'hk', 'cn', 'kr', 'tw', 'in', 'sg', 'au', 'nz']);
const FUTURES = 'Endeks vadelileri';
const ORDER = [...Object.values(COUNTRY_NAMES), ...Object.values(INDEX_HEADINGS).flat().map(([, title]) => title), OTHER,
  'Avrupa', 'Amerika', 'Asya ve Pasifik', 'Oynaklık', FUTURES, 'TL', 'Dolar', 'Euro', 'Diğer çapraz kurlar'];
const COUNTRY_OF_CURRENCY = { EUR: 'eu', USD: 'us', TRY: 'tr', GBP: 'gb', JPY: 'jp', CHF: 'ch', AUD: 'au', CAD: 'ca', CNY: 'cn',
  HKD: 'hk', KRW: 'kr', TWD: 'tw', INR: 'in', BRL: 'br', NZD: 'nz', SEK: 'se', NOK: 'no', DKK: 'dk', MXN: 'mx', SGD: 'sg',
  ZAR: 'za', PLN: 'pl' };

export const marketOf = (item) => (item.asset_class === 'hisse' ? MARKET_OF_GROUP[item.group] ?? '' : '');

function indexHeading(item) {
  if (item.symbol.endsWith('=F')) return FUTURES;
  if (VOLATILITY.has(item.symbol)) return 'Oynaklık';
  if (item.country === 'tr') return 'Türkiye';
  if (AMERICAS.has(item.country)) return 'Amerika';
  return ASIA_PACIFIC.has(item.country) ? 'Asya ve Pasifik' : 'Avrupa';
}

function currencyHeading(item) {
  const codes = item.name.split('/');
  if (codes.includes('TRY')) return 'TL';
  if (codes.includes('USD')) return 'Dolar';
  return codes.includes('EUR') ? 'Euro' : 'Diğer çapraz kurlar';
}

/** Bölümün içindeki alt başlık; başlıksız bölümde (kripto) boş. */
export function headingOf(item) {
  switch (item.asset_class) {
    case 'hisse': return (INDEX_HEADINGS[marketOf(item)] ?? []).find(([tag]) => item.indices?.includes(tag))?.[1] ?? OTHER;
    case 'endeks': return indexHeading(item);
    case 'sektor': return COUNTRY_NAMES[item.country];
    case 'doviz': return currencyHeading(item);
    case 'tahvil': return 'ABD';
    case 'emtia': case 'fon': return item.sector || OTHER;
    default: return '';
  }
}

/** Satırın bayrakları (`vendor/bayrak/<kod>.svg`): dövizde iki paranın, hissede pazarın, endeks ve faizde ülkenin. */
export function countriesOf(item) {
  if (item.asset_class === 'doviz') return item.name.split('/').map((code) => COUNTRY_OF_CURRENCY[code]).filter(Boolean);
  if (item.asset_class === 'hisse') return MARKETS.filter(([name]) => name === marketOf(item)).map(([, country]) => country);
  return item.country ? [item.country === 'uk' ? 'gb' : item.country] : [];
}

/** Bölümün alt başlıkları ve satırları: `[başlık, semboller]`. Hissede yalnız `market` pazarı, ada göre sıralı. */
export function sectionGroups(items, part, market) {
  const groups = new Map();
  for (const item of items) {
    if (item.asset_class !== part || (part === 'hisse' && marketOf(item) !== market)) continue;
    const heading = headingOf(item);
    if (!groups.has(heading)) groups.set(heading, []);
    groups.get(heading).push(item);
  }
  if (part === 'hisse') for (const rows of groups.values()) rows.sort((a, b) => a.name.localeCompare(b.name, 'tr'));
  const place = (heading) => (ORDER.includes(heading) ? ORDER.indexOf(heading) : 0); // emtia ve fon dosya sırasında kalır
  return [...groups].sort(([a], [b]) => place(a) - place(b));
}
