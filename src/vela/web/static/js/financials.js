/**
 * Finansal tablolar için sayı ve birim biçimlendirme yardımcıları (G-089).
 */
import { locale } from './i18n.js';
import { withPercent } from './format.js';

const CURRENCY_SYMBOLS = {
  TRY: '₺',
  USD: '$',
  EUR: '€'
};

/**
 * Tutarı büyüklüğüne göre kısaltarak ve para simgesiyle biçimlendirir.
 * Örnek: 404e9 -> "404 mr ₺"
 */
export function formatAmount(value, currency) {
  if (value == null || isNaN(value)) return '–';
  
  const abs = Math.abs(value);
  let magnitude = '';
  let divisor = 1;

  if (abs >= 1e12) {
    magnitude = 'tn';
    divisor = 1e12;
  } else if (abs >= 1e9) {
    magnitude = 'mr';
    divisor = 1e9;
  } else if (abs >= 1e6) {
    magnitude = 'mn';
    divisor = 1e6;
  } else if (abs >= 1e3) {
    magnitude = 'bin';
    divisor = 1e3;
  }

  const num = value / divisor;
  // En fazla 3 anlamlı basamak, gereksiz sıfırlar atılır.
  const precision = Number(num.toPrecision(3));
  // Yuvarlama bir üst birime taştıysa (999,95 mr → 1000 mr) bir üst birimle yaz: "1 tn".
  if (Math.abs(precision) >= 1000 && divisor < 1e12) {
    return formatAmount(Math.sign(value) * 1000 * divisor, currency);
  }
  const formatted = precision.toLocaleString(locale());
  
  const symbol = CURRENCY_SYMBOLS[currency] || currency;
  const suffix = magnitude ? ` ${magnitude}` : '';
  return `${formatted}${suffix} ${symbol}`;
}

/**
 * Oranları yüzde veya kat olarak biçimlendirir.
 */
export function formatRatio(value, kind) {
  if (value == null || isNaN(value)) return '–';
  
  if (kind === 'yuzde') {
    const num = value * 100;
    // Tek ondalık basamak (ör. %14,2)
    const formatted = num.toLocaleString(locale(), {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1
    });
    return withPercent(formatted);
  }
  
  if (kind === 'kat') {
    // En fazla 2 ondalık basamak, sondaki sıfırlar yazılmaz.
    const formatted = value.toLocaleString(locale(), {
      minimumFractionDigits: 0,
      maximumFractionDigits: 2
    });
    return formatted;
  }
  
  return '–';
}

/**
 * Tablo satırları için ortak birim ve bölen belirler.
 * 'eps' satırı hesaplamaya katılmaz.
 */
export function tableUnit(rows, currency, largest = Infinity) {
  let maxAbs = 0;
  for (const row of rows) {
    if (row.key === 'eps') continue;
    if (!row.values) continue;
    for (const val of row.values) {
      if (val != null && !isNaN(val)) {
        maxAbs = Math.max(maxAbs, Math.abs(val));
      }
    }
  }

  const symbol = CURRENCY_SYMBOLS[currency] || currency;
  
  if (maxAbs >= 1e12 && largest >= 1e12) return { label: `trilyon ${symbol}`, divisor: 1e12 };
  if (maxAbs >= 1e9) return { label: `milyar ${symbol}`, divisor: 1e9 };
  if (maxAbs >= 1e6) return { label: `milyon ${symbol}`, divisor: 1e6 };
  if (maxAbs >= 1e3) return { label: `bin ${symbol}`, divisor: 1e3 };
  
  return { label: symbol, divisor: 1 };
}

/**
 * Bir değeri belirli bir bölene göre binlik ayırıcılı ve kısıtlı ondalıklı biçimlendirir.
 */
export function formatInUnit(value, divisor) {
  if (value == null || isNaN(value) || divisor === 0) return '–';
  
  const num = value / divisor;
  // Binlik nokta, en fazla 1 ondalık basamak, sondaki sıfırlar yazılmaz.
  return num.toLocaleString(locale(), {
    minimumFractionDigits: 0,
    maximumFractionDigits: 1
  });
}
