// Olaylar sayfasının iki ekranının (olay ve tür tablosu) ortak parçaları.

import { element, span } from './dom.js';
import { decimal, percent, tone } from './format.js';

const MARKETS = {
  '^GSPC': 'S&P 500', '^GDAXI': 'DAX', '^N225': 'Nikkei 225', 'BZ=F': 'Brent petrol', 'CL=F': 'WTI petrol', 'GC=F': 'Altın',
  '^FTSE': 'FTSE 100', '^FCHI': 'CAC 40', '^BSESN': 'Sensex', '000001.SS': 'Şangay Bileşik', '^VIX': 'VIX',
  // Detaylı listenin öbür piyasaları (G-1960)
  '^NDX': 'NASDAQ-100', '^SOX': 'SOX', '^TNX': 'ABD 10 yıllık faizi', 'XU100.IS': 'BIST 100', 'XBANK.IS': 'BIST Banka', '^HSI': 'Hang Seng',
  '^KS11': 'KOSPI', '^TWII': 'TAIEX', '^NSEI': 'Nifty 50', '^IBEX': 'IBEX 35', 'FTSEMIB.MI': 'FTSE MIB', '^AEX': 'AEX', '^OMX': 'OMX Stockholm 30',
  '^BVSP': 'Bovespa', '^MXX': 'IPC Meksika', EIS: 'İsrail hisseleri', GREK: 'Yunan hisseleri', ARGT: 'Arjantin hisseleri', THD: 'Tayland hisseleri',
  EEM: 'Gelişen ülke hisseleri', KWEB: 'Çin internet hisseleri', XLF: 'ABD finans hisseleri', KRE: 'ABD bölgesel bankaları',
  'USDTRY=X': 'USD/TRY', 'EURUSD=X': 'EUR/USD', 'GBPUSD=X': 'GBP/USD', 'JPY=X': 'USD/JPY', 'USDCAD=X': 'USD/CAD', 'USDCNY=X': 'USD/CNY',
  'MXN=X': 'USD/MXN', 'EURCHF=X': 'EUR/CHF', 'KRW=X': 'USD/KRW', 'PLN=X': 'USD/PLN', 'BRL=X': 'USD/BRL', 'INR=X': 'USD/INR',
  'SI=F': 'Gümüş', 'HG=F': 'Bakır', 'PL=F': 'Platin', 'NG=F': 'Doğal gaz', 'ZW=F': 'Buğday', BTCUSDT: 'Bitcoin', ETHUSDT: 'Ethereum', BNBUSDT: 'BNB',
  META: 'Meta', TSLA: 'Tesla', AAPL: 'Apple', NVDA: 'NVIDIA', BA: 'Boeing', MSFT: 'Microsoft', GM: 'General Motors', GOOGL: 'Alphabet', F: 'Ford',
  JPM: 'JPMorgan', NFLX: 'Netflix', BAC: 'Bank of America', AMZN: 'Amazon', GME: 'GameStop', COIN: 'Coinbase', WMT: 'Walmart', GS: 'Goldman Sachs',
  AIG: 'AIG', C: 'Citigroup', ORCL: 'Oracle', AAL: 'American Airlines', EIX: 'Edison International', UNH: 'UnitedHealth', CRWD: 'CrowdStrike',
  ALK: 'Alaska Air', NSC: 'Norfolk Southern', LUV: 'Southwest Airlines', TGT: 'Target', MS: 'Morgan Stanley', XOM: 'ExxonMobil', UBER: 'Uber',
  INTC: 'Intel', DIS: 'Disney', EFX: 'Equifax', KR: 'Kroger', UAL: 'United Airlines', CCL: 'Carnival', EBAY: 'eBay', '7203.T': 'Toyota',
  'THYAO.IS': 'THY', 'ASELS.IS': 'Aselsan', 'HALKB.IS': 'Halkbank', 'TRALT.IS': 'Türk Altın', 'RHM.DE': 'Rheinmetall', 'VOW3.DE': 'Volkswagen',
  'RWE.DE': 'RWE', 'LHA.DE': 'Lufthansa', 'CBK.DE': 'Commerzbank', 'BMW.DE': 'BMW', 'DBK.DE': 'Deutsche Bank', 'EOAN.DE': 'E.ON', 'AIR.DE': 'Airbus',
  'GLEN.L': 'Glencore', 'BP.L': 'BP',
};

export const marketName = (symbol) => MARKETS[symbol] ?? symbol;

/** Kaydın kendi metni (seçili dilde); sözlükten geçmez. */
export function ownText(tag, className, text) {
  const node = element(tag, className, text);
  node.translate = false;
  return node;
}

/** Değişimin yazısı: oran yüzde, tahvil getirisi (`points`) puan. */
export const changeText = (value, points) => (points ? decimal(value, true) : percent(value, true));

export function change(value, points = false) {
  const node = span(`olaylar-oran ${tone(value)}`.trim(), changeText(value, points));
  node.translate = false;
  return node;
}

/** Başka bir kaydı açan düğme. */
export function jumpButton(record, text, direction) {
  const button = ownText('button', '', text);
  button.type = 'button';
  button.dataset.git = record.id;
  if (direction) button.dataset.yon = direction;
  return button;
}
