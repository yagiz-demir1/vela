// G-2356: birlikte kullanılan göstergeler. Göstergeler penceresinin son bölümü; tek tıkla ikisi birden eklenir.

/** `[ad, ne için, [[gösterge, sabit parametreler?], …]]`. Parametresi yazılmayan gösterge kendi varsayılanıyla gelir. */
export const INDICATOR_PAIRS = [
  ['RSI + MACD', 'Dönüş ve ivme', [['rsi'], ['macd']]],
  ['CMF + MFI', 'Para girişi ve çıkışı', [['cmf'], ['mfi']]],
  ['RSI + MFI', 'Fiyat hızı ve hacimli karşılığı', [['rsi'], ['mfi']]],
  ['MACD + Stokastik', 'Yön ve giriş anı', [['macd'], ['stochastic']]],
  ['MACD + OBV', 'Yönü hacim destekliyor mu', [['macd'], ['obv']]],
  ['Bollinger + RSI', 'Bant kenarında aşırılık', [['bollinger'], ['rsi']]],
  ['Bollinger + Keltner', 'Sıkışma', [['bollinger'], ['keltner']]],
  ['SMA 50 + SMA 200', 'Altın kesişim ve ölüm kesişimi', [['sma', { window: 50 }], ['sma', { window: 200 }]]],
  ['EMA 9 + EMA 21', 'Kısa vadeli kesişim', [['ema', { window: 9 }], ['ema', { window: 21 }]]],
  ['Supertrend + ADX', 'Yön ve trendin gücü', [['supertrend'], ['adx']]],
  ['Parabolik SAR + ADX', 'Takip eden stop ve trendin gücü', [['psar'], ['adx']]],
  ['MOST + RSI', 'Takip eden stop ve dönüş', [['most'], ['rsi']]],
  ['Tillson T3 + MACD', 'Yumuşak ortalama ve ivme', [['t3'], ['macd']]],
  ['Ichimoku + RSI', 'Bulut ve dönüş', [['ichimoku'], ['rsi']]],
  ['Donchian + ATR', 'Kırılım ve oynaklık', [['donchian'], ['atr']]],
  ['VWAP + Göreli hacim', 'Ortalama işlem fiyatı ve ilgi', [['vwap'], ['goreli_hacim']]],
  ['Alligator + Awesome', 'Bill Williams ikilisi', [['alligator'], ['awesome']]],
  ['EMA 13 + Force', 'Alexander Elder ikilisi', [['ema', { window: 13 }], ['force']]],
  ['VIX + S&P 500 genişliği', 'Korku ve katılım', [['vix'], ['genislik', { endeks: 2 }]]],
  ['F/K + PD/DD', 'Şirketin ucuzluğu', [['fk'], ['pddd']]],
  ['Türkiye faizi + enflasyonu', 'Reel faizin iki parçası', [['faiz_try'], ['enflasyon_tr']]],
  ['ABD faizi + enflasyonu', 'Reel faizin iki parçası', [['faiz_usd'], ['enflasyon_us']]],
  ['ABD 2 yıllık + 10 yıllık tahvil', 'Getiri eğrisi', [['getiri_usd_2'], ['getiri_usd_10']]],
];

/**
 * İkilinin grafikte eksik olan parçaları ve gizli duranları. Parametresi sabit olmayan parça, aynı gösterge başka
 * ayarla grafikteyse eksik sayılmaz: kullanıcının RSI 21'inin yanına ikinci bir RSI gelmez.
 * `present`: `[{ name, params, hidden }]`.
 */
export function pairParts(items, present) {
  const found = ([name, fixed]) => present.find((ind) => ind.name === name
    && Object.entries(fixed || {}).every(([key, value]) => ind.params?.[key] === value));
  return {
    missing: items.filter((item) => !found(item)),
    hidden: items.map(found).filter((ind) => ind?.hidden),
  };
}
