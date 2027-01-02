// Gösterge arayüz mantığı (G-081): etiketleme ve bölme yerleşimi.
// G-104: ayar penceresi için varsayılanlar, parametre doğrulama ve çizgi stili.

/**
 * Göstergenin adını ve parametrelerini kullanıcı dostu bir etikete dönüştürür.
 */
export function indicatorLabel(def, params) {
  if (!def) return '';
  const title = def.title || def.name.toUpperCase();
  if (!params || !def.params) return title;
  const keys = Object.keys(def.params);
  const values = keys.map((k) => (isDateParam(def.params[k]) ? dateText(params[k]) : params[k])).filter((v) => v !== undefined && v !== '');
  if (values.length === 0) return title;
  return `${title} (${values.join(', ')})`;
}

// --- Tarih parametresi (G-1501): sunucuya YYYYAAGG sayısı gider, pencerede takvimden seçilir; 0 verinin başı ---------

export const isDateParam = (spec) => spec?.format === 'tarih';

/** 20260115 → "2026-01-15" (takvim kutusunun biçimi); 0 → "". */
export function dateInputValue(number) {
  const digits = String(number || '');
  return digits.length === 8 ? `${digits.slice(0, 4)}-${digits.slice(4, 6)}-${digits.slice(6)}` : '';
}

/** 20260115 → "15.01.2026"; 0 → "". */
function dateText(number) {
  return dateInputValue(number).split('-').reverse().join('.');
}

/** Yeni eklenen göstergenin parametreleri: tarih, son mumdan yarım yıl öncesiyle başlar. `lastTime`: saniye. */
export function startParams(def, lastTime) {
  const params = defaultParams(def);
  if (!Number.isFinite(lastTime)) return params;
  const day = Number(new Date((lastTime - 182 * 86400) * 1000).toISOString().slice(0, 10).replaceAll('-', ''));
  for (const [key, spec] of Object.entries(def?.params || {})) if (isDateParam(spec)) params[key] = day;
  return params;
}

/** 08.12 çoklu zaman dilimi: etiketin sonuna eklenen kaynak adı (" · Haftalık"); grafikle aynıysa boş. */
export function sourceSuffix(source, chartTimeframe, isHigher) {
  if (!source || !isHigher(source, chartTimeframe)) return '';
  return source === '1w' ? ' · Haftalık' : source === '1mo' ? ' · Aylık' : '';
}

/**
 * Seçili göstergelerin hangi bölmede (pane) çizileceğini hesaplar.
 */
export function paneLayout(selected) {
  const layout = new Map();
  let panelCount = 0;
  if (Array.isArray(selected)) {
    for (const ind of selected) {
      if (ind.hidden) continue; // G-1436: gizlenen gösterge bölme kaplamaz
      if (ind.def?.display === 'panel') {
        panelCount++;
        layout.set(ind.id, panelCount);
      } else {
        layout.set(ind.id, 0);
      }
    }
  }
  return {
    layout,
    totalPanes: 1 + panelCount,
    panelCount,
  };
}

/**
 * API'nin `series` çıktısını (`[{output, points: [{time, value}]}]`) mumlarla hizalı satırlara çevirir:
 * her mum için `{time, <çıktı>: değer}`; değeri olmayan çıktı (ör. ısınma dönemi) satırda yer almaz.
 * Mum bilgisi artı imlecin mum sırasıyla okur; bu yüzden satırlar mumlarla aynı uzunlukta.
 */
export function alignToBars(series, times) {
  const rows = times.map((time) => ({ time }));
  const position = new Map(times.map((time, i) => [time, i]));
  for (const { output, points } of series || []) {
    for (const { time, value } of points || []) {
      const i = position.get(time);
      if (i !== undefined) rows[i][output] = value;
    }
  }
  return rows;
}

// --- Ayar penceresi (G-104) -------------------------------------------------------------------

/** Çizgi renkleri: çıktının sırasına göre. Histogram gri çizilir. */
export const PALETTE = ['#2962ff', '#ff6d00', '#9c27b0', '#00897b', '#e91e63', '#795548'];
export const HISTOGRAM_COLOR = '#787b86';
export const LINE_WIDTHS = [1, 1.5, 2, 3, 4];
const DEFAULT_WIDTH = 1.5;
const HEX = /^#[0-9a-f]{6}$/i;

/** Çubuk olarak çizilen çıktılar. */
export const isHistogram = (output) => /^hist(ogram|_|$)/.test(output);

const PARAM_LABELS = {
  window: 'Uzunluk', fast: 'Hızlı', slow: 'Yavaş', signal: 'Sinyal', k: 'Çarpan',
  d: 'D uzunluğu', atr_window: 'ATR uzunluğu', mult: 'Çarpan',
  period: 'Dönem (0 gün, 1 hafta, 2 ay, 3 yıl)', annual: 'Yıldaki mum sayısı', // 11.12 (G-200)
  short: 'Kısa', mid: 'Orta', long: 'Uzun', offset: 'Kaydırma (0–1)', sigma: 'Sigma', // 11.12 (G-230)
  percent: 'Yüzde', hl: 'En yüksek/düşük uzunluğu', vfactor: 'Hacim çarpanı', // 12.12 (G-600)
  kaynak: 'Kaynak (0 kapanış, 1 (Y+D+2K)/4)', // G-601
  pivot: 'Tepe/dip doğrulama mumu', lag: 'Gecikme (mum)', // G-602
  slowing: 'Yavaşlatma', smooth: 'İlk düzeltme', double: 'İkinci düzeltme', // G-603
  first: 'İlk düzeltme', second: 'İkinci düzeltme',
  jaw: 'Çene uzunluğu', teeth: 'Diş uzunluğu', lips: 'Dudak uzunluğu', // G-1440
  n1: '1. ortalama', n2: '2. ortalama', n3: '3. ortalama', n4: '4. ortalama', n5: '5. ortalama',
  gamma: 'Gamma (0–0,95)', // G-1581
  lookback: 'İki nokta arası en çok mum', speed: 'Hız uzunluğu (CMO)', // G-1690, G-1691
};
const INDEX_LABEL = 'Endeks (0 kendi piyasası, 1 BIST 100, 2 S&P 500, 3 NASDAQ-100, 4 DAX, 5 FTSE 100, 6 Nikkei 225)';
// Aynı anahtar göstergeye göre farklı anlam taşıyabilir (Stokastik'te k bir uzunluktur).
const PARAM_LABELS_BY_INDICATOR = {
  stochastic: { k: 'K uzunluğu' },
  squeeze: { k: 'Bollinger çarpanı', mult: 'Keltner çarpanı' },
  coppock: { long: 'Uzun ROC', short: 'Kısa ROC', window: 'WMA uzunluğu' }, // 11.12 (G-230)
  wavetrend: { window: 'Kanal uzunluğu', long: 'Ortalama uzunluğu' }, // G-1440
  dusus: { window: 'Uzunluk (0 bütün geçmiş)' },
  crsi: { window: 'RSI uzunluğu', streak: 'Seri RSI uzunluğu', rank: 'Sıra penceresi' },
  // 11.12 (G-231): endeks sayı koduyla seçilir
  goreli_guc: { endeks: INDEX_LABEL,
    window: 'Ortalama uzunluğu' },
  endeks_fark: { endeks: INDEX_LABEL },
  // G-1500…1502
  genislik: { endeks: INDEX_LABEL, window: 'Ortalama uzunluğu' },
  yukselen_dusen: { endeks: INDEX_LABEL },
  mcclellan: { endeks: INDEX_LABEL },
  yeni_zirve_dip: { endeks: INDEX_LABEL },
  endeks_beta: { endeks: INDEX_LABEL },
  endeks_korelasyon: { endeks: INDEX_LABEL },
  vwap_gun: { baslangic: 'Başlangıç günü (YYYYAAGG)' },
  // G-1580…1582
  momentum_12_1: { long: 'Başlangıç (mum önce, 0: 12 ay)', short: 'Atlanan son mum (0: 1 ay)' },
  chande_kroll: { window: 'ATR uzunluğu', smooth: 'Stop uzunluğu' },
  qqe: { window: 'RSI uzunluğu', smooth: 'Düzeltme' },
  wvf: { smooth: 'Bant uzunluğu', mult: 'Bant çarpanı' },
  oynaklik_yuzdelik: { rank: 'Sıra penceresi' },
  mevsimsellik: { window: 'En çok yıl (en az 5)' },
  // G-1690…1692
  rsi_uyumsuzluk: { window: 'RSI uzunluğu' },
  kdj: { smooth: 'Düzeltme' },
  mama: { fast: 'Hızlı sınır', slow: 'Yavaş sınır' },
  elder_impulse: { window: 'Ortalama uzunluğu' },
  ortalama_uzaklik: { window: 'Ortalama uzunluğu' },
  kredi_istahi: { window: 'Ortalama uzunluğu' },
  tott: { band: 'Bant (%)' }, // G-2349
  trend_magic: { window: 'CCI uzunluğu' },
  coral: { vfactor: 'Yumuşatma (0–1)' },
  sott: { window: 'Stokastik uzunluğu', smooth: 'Düzeltme' },
  ters_fisher_rsi: { window: 'RSI uzunluğu', smooth: 'Düzeltme' },
  rmi: { lag: 'Momentum (mum)' },
  waddah: { window: 'Bollinger uzunluğu', mult: 'Duyarlılık' },
  bakir_altin: { window: 'Ortalama uzunluğu' },
};

/** Parametre anahtarının Türkçe adı; bilinmeyen anahtar aynen döner. */
export function paramLabel(key, indicatorName = '') {
  return PARAM_LABELS_BY_INDICATOR[indicatorName]?.[key] ?? PARAM_LABELS[key] ?? key;
}

/** Tanımdaki varsayılan parametreler: `{anahtar: varsayılan}`. */
export function defaultParams(def) {
  return Object.fromEntries(Object.entries(def?.params || {}).map(([key, spec]) => [key, spec.default]));
}

/**
 * Pencereden gelen değerleri (metin ya da sayı) tanıma göre doğrular.
 * Hata yoksa `{params: sayılar, errors: []}`; varsa `{params: null, errors: [mesajlar]}`.
 */
export function validateParams(def, values) {
  const params = {};
  const errors = [];
  for (const [key, spec] of Object.entries(def?.params || {})) {
    const label = paramLabel(key, def.name);
    const raw = values?.[key];
    const value = isDateParam(spec) && typeof raw === 'string' ? Number(raw.replaceAll('-', '')) // boş gün: 0
      : typeof raw === 'string' ? (raw.trim() === '' ? NaN : Number(raw)) : Number(raw ?? NaN);
    if (!Number.isFinite(value)) {
      errors.push(`${label} bir sayı olmalı.`);
    } else if (spec.type === 'int' && !Number.isInteger(value)) {
      errors.push(`${label} tam sayı olmalı.`);
    } else if ((spec.min !== undefined && value < spec.min) || (spec.max !== undefined && value > spec.max)) {
      errors.push(`${label} ${spec.min} ile ${spec.max} arasında olmalı.`);
    } else {
      params[key] = value;
    }
  }
  return errors.length ? { params: null, errors } : { params, errors };
}

/** G-2184: `used` içinde olmayan ilk palet rengi; hepsi kullanılıyorsa null. */
export const freeColor = (used) => PALETTE.find((color) => !used.includes(color)) ?? null;

/** Çıktının çizgi rengi ve kalınlığı: geçerli stil varsa o, yoksa varsayılan. */
export function outputStyle(def, style, output, index) {
  const fallback = { color: isHistogram(output) ? HISTOGRAM_COLOR : PALETTE[index % PALETTE.length], lineWidth: DEFAULT_WIDTH };
  const own = style && typeof style === 'object' ? style[output] : null;
  if (!own || typeof own !== 'object') return fallback;
  return {
    color: HEX.test(own.color ?? '') ? own.color.toLowerCase() : fallback.color,
    lineWidth: LINE_WIDTHS.includes(own.lineWidth) ? own.lineWidth : fallback.lineWidth,
  };
}

const OUTPUT_LABELS = {
  mid: 'Orta', middle: 'Orta', upper: 'Üst', lower: 'Alt', signal: 'Sinyal', hist: 'Histogram', histogram: 'Histogram',
  k: '%K', d: '%D', williams_r: 'Williams %R', plus_di: '+DI', minus_di: '−DI',
  tenkan: 'Tenkan', kijun: 'Kijun', senkou_a: 'Senkou A', senkou_b: 'Senkou B',
};
const DIVERGENCE_LABELS = { boga: 'Boğa', ayi: 'Ayı', gizli_boga: 'Gizli boğa', gizli_ayi: 'Gizli ayı' }; // G-1690
// 11.12 (G-200): kısa çıktı adları sadece kendi göstergesinde Türkçeleşir (kendi göstergelerindeki `p` aynen kalır).
const OUTPUT_LABELS_BY_INDICATOR = {
  pivot: { p: 'Pivot', r1: 'R1', r2: 'R2', s1: 'S1', s2: 'S2' },
  chandelier: { long: 'Uzun stop', short: 'Kısa stop' },
  bollinger_b: { b: '%B' },
  bollinger_width: { genislik: 'Genişlik' },
  squeeze: { sikisma: 'Sıkışma (1/0)' },
  zscore: { zscore: 'Z-skor' },
  hv: { hv: 'Oynaklık %' },
  ad: { ad: 'A/D' },
  // 11.12 (G-230): üçüncü paket
  vortex: { vi_plus: 'VI+', vi_minus: 'VI−' },
  chaikin_osc: { chaikin_osc: 'Chaikin' },
  force: { force: 'Force' },
  chop: { chop: 'Choppiness' },
  ulcer: { ulcer: 'Ulcer' },
  coppock: { coppock: 'Coppock' },
  fisher: { fisher: 'Fisher', trigger: 'Tetik' },
  elder: { bull: 'Boğa gücü', bear: 'Ayı gücü' },
  crsi: { crsi: 'Connors RSI' },
  ultimate: { ultimate: 'Ultimate' },
  mcginley: { mcginley: 'McGinley' },
  goreli_guc: { goreli_guc: 'Göreli güç %' }, // 11.12 (G-231)
  // 12.12 (G-601): topluluk göstergeleri
  most: { most: 'MOST', exmov: 'Üssel ortalama' },
  boga_mum: { toplam: 'Toplam', sabah_yildizi: 'Sabah yıldızı', cekic: 'Çekiç', harami: 'Harami',
    harami_doji: 'Harami doji', beyaz_asker: 'Beyaz asker', yutan_boga: 'Yutan boğa' },
  ekosistem: { toplam: 'Toplam', ortalama: 'Ortalamalar', hacim: 'Hacim', macd_mom: 'MACD ve momentum', rsi: 'RSI',
    bollinger: 'Bollinger' },
  endeks_fark: { endeks_fark: 'Fark %' },
  sektor_rsi_fark: { sektor_rsi_fark: 'RSI farkı' }, // G-630
  sektor_getiri_fark: { sektor_getiri_fark: 'Fark %' },
  // 12.12 (G-602): yaklaşık topluluk göstergeleri
  trend_cizgisi: { dusen: 'Düşen', yukselen: 'Yükselen' },
  trend_kirilimi: { dusen_kirdi: 'Düşeni kırdı', yukselen_kirdi: 'Yükseleni kırdı' },
  oto_trend: { ust: 'Üst', orta: 'Orta', alt: 'Alt' },
  oto_trend_kirilimi: { yukari_kirdi: 'Yukarı kırdı', asagi_kirdi: 'Aşağı kırdı' },
  pozitif_uyumsuzluk: { toplam: 'Toplam', di: 'DI farkı', karma: 'Karma', ult: 'Ultimate', mo: 'Momentum' },
  // 12.12 (G-603): puan sistemi ve eksik göstergeleri
  oscp: { oscp: 'OSCP' },
  stoch_yavas: { k: '%K', d: '%D' },
  smi: { smi: 'SMI' },
  pmo: { pmo: 'PMO', sinyal: 'Sinyal' },
  puan_sistemi: { puan: 'Puan', osilator: 'Osilatörler', ortalama: 'Ortalamalar', ichimoku: 'Ichimoku',
    hacim: 'Hacim', mum: 'Mum formasyonları' },
  // G-1440: dördüncü paket
  alligator: { cene: 'Çene', dis: 'Diş', dudak: 'Dudak' },
  ema_serit: { e1: '1. ortalama', e2: '2. ortalama', e3: '3. ortalama', e4: '4. ortalama', e5: '5. ortalama' },
  atr_stop: { atr_stop: 'Stop' },
  fraktal: { ust: 'Son tepe', alt: 'Son dip' },
  verimlilik: { verimlilik: 'Verimlilik' },
  goreli_hacim: { goreli_hacim: 'Göreli hacim' },
  klinger: { klinger: 'Klinger' },
  atr_yuzde: { atr_yuzde: 'ATR %' },
  yang_zhang: { yang_zhang: 'Oynaklık %' },
  mass: { mass: 'Mass' },
  dusus: { dusus: 'Düşüş %' },
  // G-1500…1502: beşinci paket
  genislik: { genislik: 'Ortalama üstünde %' },
  yukselen_dusen: { yukselen_dusen: 'A/D çizgisi' },
  mcclellan: { mcclellan: 'McClellan' },
  yeni_zirve_dip: { yeni_zirve_dip: 'Zirve − dip %' },
  vwap_gun: { vwap_gun: 'VWAP' },
  vwap_zirve_dip: { zirve: 'Zirveden', dip: 'Dipten' },
  endeks_beta: { endeks_beta: 'Beta' },
  endeks_korelasyon: { endeks_korelasyon: 'Korelasyon' },
  getiri_egrisi: { getiri_egrisi: '10 yıl − 3 ay' },
  // G-1580…1582: altıncı paket
  onceki_donem: { yuksek: 'En yüksek', dusuk: 'En düşük', kapanis: 'Kapanış' },
  deger_boslugu: { boga_ust: 'Boğa üst', boga_alt: 'Boğa alt', ayi_ust: 'Ayı üst', ayi_alt: 'Ayı alt' },
  piyasa_yapisi: { yapi: 'Yapı (1/−1)', kirilim: 'Kırılım (±1 devam, ±2 dönüş)' },
  td_sayim: { yukselis: 'Yükseliş sayımı', dusus: 'Düşüş sayımı' },
  ayi_mum: { toplam: 'Toplam', yutan_ayi: 'Yutan ayı', kayan_yildiz: 'Kayan yıldız', aksam_yildizi: 'Akşam yıldızı',
    harami_ayi: 'Ayı harami', uc_karga: 'Üç kara karga' },
  heikin_ashi: { kapanis: 'Kapanış', acilis: 'Açılış' },
  clenow: { clenow: 'Clenow' },
  r_kare: { r_kare: 'R²' },
  momentum_12_1: { momentum_12_1: '12-1 %' },
  trend_sablonu: { trend_sablonu: 'Koşul sayısı' },
  super_smoother: { super_smoother: 'Super Smoother' },
  chande_kroll: { long: 'Uzun stop', short: 'Kısa stop' },
  qqe: { stop: 'Stop' },
  laguerre_rsi: { laguerre_rsi: 'Laguerre RSI' },
  wvf: { bant: 'Bant' },
  oynaklik_yuzdelik: { oynaklik_yuzdelik: 'Yüzdelik' },
  sharpe_kayan: { sharpe_kayan: 'Sharpe' },
  mevsimsellik: { mevsimsellik: 'Ay ortalaması %' },
  hacim_orani: { hacim_orani: 'Hacim oranı' },
  // G-1690…1692: yedinci paket
  rsi_uyumsuzluk: DIVERGENCE_LABELS,
  macd_uyumsuzluk: DIVERGENCE_LABELS,
  hacim_seviyeleri: { poc: 'POC', ust: 'Değer alanı üstü', alt: 'Değer alanı altı' },
  fibonacci: { s236: '%23,6', s382: '%38,2', s500: '%50', s618: '%61,8', s786: '%78,6' },
  cpr: { ust: 'Üst', pivot: 'Pivot', alt: 'Alt' },
  likidite_avi: { boga: 'Boğa', ayi: 'Ayı' },
  emir_blogu: { boga_ust: 'Boğa üst', boga_alt: 'Boğa alt', ayi_ust: 'Ayı üst', ayi_alt: 'Ayı alt' },
  bosluk: { bosluk: 'Boşluk %' },
  dar_mum: { nr7: 'NR7', ic_mum: 'İç mum', dis_mum: 'Dış mum' },
  halftrend: { halftrend: 'HalfTrend' },
  // G-2349: sekizinci paket
  alphatrend: { alphatrend: 'AlphaTrend', onceki: '2 mum önceki' },
  pmax: { pmax: 'PMax', ortalama: 'Ortalama' },
  tott: { ust: 'Üst OTT', alt: 'Alt OTT', ortalama: 'Ortalama' },
  trend_magic: { trend_magic: 'Trend Magic' },
  ssl: { yukari: 'Yukarı', asagi: 'Aşağı' },
  range_filter: { filtre: 'Filtre', ust: 'Üst', alt: 'Alt' },
  gauss_kanali: { orta: 'Orta', ust: 'Üst', alt: 'Alt' },
  coral: { coral: 'Coral' },
  ters_fisher_rsi: { ters_fisher_rsi: 'Ters Fisher' },
  waddah: { hist_yukari: 'Yukarı', hist_asagi: 'Aşağı', patlama: 'Patlama çizgisi', olu_bolge: 'Ölü bölge' },
  elder_impulse: { elder_impulse: 'Yön (1/0/−1)' },
  ortalama_uzaklik: { ortalama_uzaklik: 'Uzaklık %' },
  seri: { seri: 'Mum sayısı' },
  islem_tutari: { islem_tutari: 'Milyon' },
  takvim: { gun: 'Haftanın günü (1 pazartesi)', ay: 'Ay (1–12)', ay_gunu: 'Ayın kaçıncı işlem günü', kalan: 'Ayda kalan hafta içi gün' },
  vix_vade: { vix_vade: 'VIX / VIX3M' },
  move_endeksi: { move_endeksi: 'MOVE' },
  kredi_istahi: { kredi_istahi: 'Fark %' },
  bakir_altin: { bakir_altin: 'Fark %' },
  dolar_endeksi: { dolar_endeksi: 'DXY' },
};

/** Çıktının pencerede görünen adı: bilinenler Türkçe, diğerleri büyük harfle (ör. `sma` → "SMA"). */
export function outputLabel(output, indicatorName = '') {
  return OUTPUT_LABELS_BY_INDICATOR[indicatorName]?.[output] ?? OUTPUT_LABELS[output] ?? output.toUpperCase();
}

/** 11.12 (G-200): dönem içinde sabit kalan göstergeler basamaklı çizilir. */
export const STEP_INDICATORS = new Set(['pivot', 'fraktal', 'onceki_donem', 'fibonacci', 'camarilla', 'cpr']);

/** Endeksin bütün üyelerinden hesaplananlar (G-1500): veri paketi ister, hata nedeniyle birlikte gösterilir. */
export const BREADTH_INDICATORS = new Set(['genislik', 'yukselen_dusen', 'mcclellan', 'yeni_zirve_dip']);

/** Sadece grafikte kullanılan göstergeler. Kural kurucuda listelenmez. */
export const CHART_ONLY_INDICATORS = new Set([
  // G-1030: geçmiş değerleri sonradan değişir (`external_series.py` SMOOTHED_SERIES)
  'is_guveni_tr', 'is_guveni_us', 'is_guveni_de', 'is_guveni_uk',
  'tuketici_guveni_tr', 'tuketici_guveni_us', 'tuketici_guveni_de', 'tuketici_guveni_uk',
]);
