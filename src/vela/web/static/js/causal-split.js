// İlişki istatistiği → bulma / doğrulama ayrım tarihi (G-740, Yağız 13.12).
// Zincir ayrımdan önceki günlerde bulunur, ayrım gününden bugüne hiç değiştirilmeden doğrulanır. Ayar sunucuda
// (`veri/nedensellik/ayarlar.json`) saklanır; bütün zincir testleri, aramalar ve ortak neden kontrolü onu kullanır.

import { fetchCausalSettings, saveCausalSettings } from './api.js';
import { $ } from './dom.js';
import { t, locale } from './i18n.js';

const YEAR_MS = 365.25 * 24 * 3600 * 1000;
const SHORT_YEARS = 3; // doğrulama bundan kısaysa sarı uyarı: olay az, hüküm çoğu zaman "belirsiz"

const dayText = (text, edge) => {
  const [year, month, day] = text.split('-');
  return `${month}-${day}` === edge ? year : `${day}.${month}.${year}`;
};

/** Dönem etiketi: ["2000-01-01", "2024-11-28"] → "2000–28.11.2024"; ["2024-11-29", null] → "29.11.2024–". */
export function periodText(period) {
  const [start, end] = period ?? [];
  return `${start ? dayText(start, '01-01') : ''}–${end ? dayText(end, '12-31') : ''}`;
}

function dayBefore(text) {
  const day = new Date(`${text}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - 1);
  return day.toISOString().slice(0, 10);
}

function show(state) {
  const input = $('nd-ayrim-tarihi');
  input.value = state.split;
  input.min = state.min;
  input.max = state.max;
  const years = (new Date(`${state.today}T00:00:00Z`) - new Date(`${state.split}T00:00:00Z`)) / YEAR_MS;
  const yearText = years.toLocaleString(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  $('nd-ayrim-not').textContent = `${t(`Bulma dönemi ${periodText(['2000-01-01', dayBefore(state.split)])}; doğrulama ${periodText([state.split, null])} (${yearText} yıl).`)} `
    + `${t(`Varsayılan: ${dayText(state.default, '')} (stratejilerin final sınırı).`)}`;
  $('nd-ayrim-uyari').hidden = years >= SHORT_YEARS;
  $('nd-ayrim-varsayilan').disabled = state.split === state.default;
}

async function save(value) {
  try {
    show(await saveCausalSettings({ split: value || null }));
  } catch (error) {
    try { show(await fetchCausalSettings()); } catch { /* sunucu yok: aşağıdaki hata yeter */ }
    $('nd-ayrim-not').textContent = error.message; // reddedilen tarih kutuda kalmaz: kullanılan ayrım görünür
  }
}

export function setupSplit() {
  $('nd-ayrim-tarihi').addEventListener('change', () => save($('nd-ayrim-tarihi').value));
  $('nd-ayrim-varsayilan').addEventListener('click', () => save(null));
  fetchCausalSettings().then(show).catch((error) => { $('nd-ayrim-not').textContent = error.message; });
}
