// Sayı ve fiyat biçimleri (G-075). Arayüzde sayılar Türkçe yazılır: 1.234,50 ve %0,41.
import { locale, t } from './i18n.js';

const formatters = new Map();

function numberFormat(decimals) {
  if (!formatters.has(decimals)) {
    formatters.set(decimals, new Intl.NumberFormat(locale(), {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
      signDisplay: 'negative', // yuvarlanınca sıfır olan eksi değer "-0" yazılmaz (G-1499)
    }));
  }
  return formatters.get(decimals);
}

function isNumber(value) {
  return typeof value === 'number' && Number.isFinite(value);
}

/** Strateji al-tut'u yendi mi, yoksa eşit mi: hesap artığı kadar fark eşitliktir (G-1366; sunucuda `cross_symbol.beats`). */
export function tied(ours, hold) {
  return isNumber(ours) && isNumber(hold) && Math.abs(ours - hold) <= 1e-9 * Math.max(1, Math.abs(ours), Math.abs(hold));
}

export function beats(ours, hold) {
  return isNumber(ours) && isNumber(hold) && ours > hold && !tied(ours, hold);
}

/** Kayan pencere özeti: "al-tut'tan iyi 8 / 22 pencere (10 eşit)"; eşit yıl kazanılmış sayılmaz. */
export function windowsSummary(windows) {
  const even = windows.filter((window) => tied(window.strategy, window.benchmark)).length;
  return `Kayan pencere: al-tut'tan iyi ${windows.filter((window) => window.beat).length} / ${windows.length} pencere`
    + (even ? ` (${even} eşit)` : '');
}

/** Dövizde 4, diğer varlıklarda 2 ondalık hane. */
export function priceDecimals(assetClass) {
  return assetClass === 'doviz' ? 4 : 2;
}

/** G-340: çevrilen fiyat küçük olabilir (ör. 2 TL'lik hisse ≈ 0,05 $): daha çok ondalık. `currency` boşsa çevrilmemiştir. */
export function convertedDecimals(decimals, currency, close = 100) {
  const last = Math.abs(close);
  return currency ? Math.max(decimals, last >= 100 ? 2 : last >= 1 ? 3 : last >= 0.01 ? 4 : 6) : decimals;
}

/** 1234.5 → "1.234,50". Sayı değilse "–". */
export function formatPrice(value, decimals = 2) {
  return isNumber(value) ? numberFormat(decimals).format(value) : '–';
}

/** Önceki kapanıştan bu kapanışa değişim: "+1,20 (+%0,41)". Hesaplanamıyorsa boş metin. */
export function formatChange(prevClose, close, decimals = 2) {
  if (!isNumber(prevClose) || !isNumber(close) || prevClose === 0) return '';
  const diff = close - prevClose;
  const sign = diff < 0 ? '-' : '+';
  const pct = Math.abs(diff / prevClose) * 100;
  return `${sign}${formatPrice(Math.abs(diff), decimals)} (${sign}${withPercent(formatPrice(pct, 2))})`;
}

/** Yüzde işareti dilin yerinde: "12,3" → "%12,3" (Türkçe), "12.3" → "12.3%" (İngilizce), "12,3 %" (Almanca). */
export function withPercent(value) {
  const text = String(value); // sayı da verilebilir (ör. ortalama boyut)
  if (locale() === 'tr-TR') return text.startsWith('-') ? `-%${text.slice(1)}` : `%${text}`; // G-1499: hep "-%5,0"
  return locale() === 'de-DE' ? `${text} %` : `${text}%`;
}

const VOLUME_UNITS = {
  'tr-TR': [[1e9, 'Mr'], [1e6, 'Mn'], [1e3, 'B']],
  'en-US': [[1e9, 'B'], [1e6, 'M'], [1e3, 'K']],
  'de-DE': [[1e9, 'Mrd.'], [1e6, 'Mio.'], [1e3, 'Tsd.']],
};

/** Hacim kısa yazılır: 12.400 → "12,4 B", 12.400.000 → "12,4 Mn", 3,2 milyar → "3,2 Mr". */
export function formatVolume(value, decimals = 1) {
  if (!isNumber(value)) return '–';
  const units = VOLUME_UNITS[locale()] ?? VOLUME_UNITS['en-US'];
  for (const [size, unit] of units) {
    if (Math.abs(value) >= size) return `${numberFormat(decimals).format(value / size)} ${unit}`;
  }
  return numberFormat(0).format(value);
}

/**
 * Sol üstteki mum bilgisi için metinler.
 * Değişim önceki kapanışa göredir; önceki mum yoksa (ilk mum) açılışa göre.
 */
export function legendParts(bar, prevClose, decimals = 2) {
  const reference = isNumber(prevClose) ? prevClose : bar.open;
  return {
    open: formatPrice(bar.open, decimals),
    high: formatPrice(bar.high, decimals),
    low: formatPrice(bar.low, decimals),
    close: formatPrice(bar.close, decimals),
    change: formatChange(reference, bar.close, decimals),
    up: bar.close >= reference,
    volume: formatVolume(bar.volume),
  };
}

// --- Sayfa modüllerinin ortak biçimleri (G-110): strateji testi ve toplu test aynı fonksiyonları kullanır ---

const percentFormat = new Intl.NumberFormat(locale(), { style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1, signDisplay: 'negative' });
const decimalFormat = new Intl.NumberFormat(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: 'negative' });
const dayFormat = new Intl.DateTimeFormat(locale(), { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC' });

/** Değer yok mu: null, undefined ya da NaN (0 eksik değildir). */
export function isMissing(value) {
  return value === null || value === undefined || Number.isNaN(value);
}

/** 0.123 → "%12,3"; signed ise artı değer "+%12,3". Eksik değer "–". */
export function percent(value, signed = false) {
  if (isMissing(value)) return '–';
  const text = percentFormat.format(value);
  return signed && value > 0 ? `+${text}` : text;
}

/** 1.234 → "1,23"; signed ise artı değer "+1,23". Eksik değer "–". */
export function decimal(value, signed = false) {
  if (isMissing(value)) return '–';
  const text = decimalFormat.format(value);
  return signed && value > 0 ? `+${text}` : text;
}

const FED_HALF_RANGE = 0.125; // Fed faizi dosyada hedef aralığın ortasıdır; ekranda aralık yazılır
const upToThree = (value) => value.toLocaleString(locale(), { maximumFractionDigits: 3 });
/** 4.125 → "%4–4,25". */
export const fedRange = (middle) => withPercent(`${upToThree(middle - FED_HALF_RANGE)}–${upToThree(middle + FED_HALF_RANGE)}`);

/** Politika faizi: 4,125 gibi sekizlik adımlar yuvarlanmaz (G-1196: "%4,13" yazıyordu); en az 2, en çok 3 ondalık. */
export function rateText(value) {
  return Number(value).toLocaleString(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 3 });
}

/** Dönem değişimi: oran ise "+%1,2"; puan ise (tahvil getirisi) "+0,12". Eksik değer "–". */
export function changeText(value, unit = 'oran') {
  return unit === 'puan' ? decimal(value, true) : percent(value, true);
}

/**
 * Listedeki günlük değişim yazısı: kapanış ve önceki kapanışa göre oran verilir. Tahvil getirisinde oran yerine
 * puan farkı yazılır (önceki kapanış = kapanış / (1 + oran)). Değişim yoksa boş metin.
 */
export function quoteChangeText(close, change, assetClass) {
  const value = quoteChangeValue(close, change, assetClass);
  if (value === null) return '';
  return assetClass === 'tahvil' ? decimal(value, true) : percent(value, true);
}

/** Yazının sayısı (sütuna göre sıralama, G-891): oran, tahvilde puan farkı; değişim yoksa null. */
export function quoteChangeValue(close, change, assetClass) {
  if (isMissing(change)) return null;
  return assetClass === 'tahvil' ? close - close / (1 + change) : change;
}

/** Renk sınıfı: artı "yukari", eksi "asagi", sıfır ve eksik değer boş. */
export function tone(value) {
  if (isMissing(value) || value === 0) return '';
  return value > 0 ? 'yukari' : 'asagi';
}

/** "2024-11-29" → "29.11.2024"; saatlik testte "2024-11-29 14:00" → "29.11.2024 14:00" (G-1472); boş metin boş döner. */
export function isoDay(text) {
  return text ? dayFormat.format(new Date(`${text.slice(0, 10)}T00:00:00Z`)) + text.slice(10) : '';
}

// G-1388: SEC başlığını program yazar ("CHD 8-K: Yönetici değişikliği (5.02); …"): etiketleri sözlükten çevrilir.
// Diğer kaynakların başlığı kaynağın kendi metnidir, çevrilmez.
export function headlineText(row, translate = t) {
  const found = row.source === 'sec_edgar' && /^(\S+ \S+: )(.+)$/.exec(row.title);
  if (!found) return row.title;
  return found[1] + found[2].split('; ').map((part) => {
    const [, label, code = ''] = /^(.*?)( \([\d.]+\))?$/.exec(part);
    return translate(label) + code;
  }).join('; ');
}
