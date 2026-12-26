// Sunucuya istekler (G-074 API'si). Hata durumunda sunucunun Türkçe mesajıyla Error atılır.

import { finalAnswer } from './late-answer.js';

// 11.12: sunucuya hiç ulaşılamazsa (kapandı ya da yeniden başlıyor) tarayıcı sadece "Failed to fetch" der. Onun
// yerine bu mesaj gösterilir; masaüstü penceresi kapanan sunucuyu fark edip kendininkini başlatır (masaustu.py bekçi).
export const CONNECTION_LOST = "Velmast'ın yerel sunucusuna ulaşılamadı (kapandı ya da yeniden başlıyor). "
  + 'Birkaç saniye bekleyip yeniden deneyin; düzelmezse Velmast\'ı kapatıp yeniden açın.';

async function request(url, options) {
  const startedAt = performance.now();
  try {
    return await finalAnswer(await fetch(url, options), startedAt); // G-1345: sitede uzun işin cevabı sonradan gelir
  } catch (error) {
    if (error?.name === 'AbortError') throw error;
    const lost = new Error(CONNECTION_LOST);
    lost.connectionLost = true;
    lost.cause = error;
    throw lost;
  }
}

async function getJson(url) {
  const response = await request(url);
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    throw new Error(body?.detail ?? `Sunucu hatası (${response.status})`);
  }
  return body;
}

export function fetchSymbols() {
  return getJson('/api/symbols');
}

export function fetchCandles(symbol, timeframe, currency = '') {
  const query = new URLSearchParams({ symbol, timeframe });
  if (currency) query.set('currency', currency); // G-340: TL / USD / EUR (boş: sembolün kendi parası)
  return getJson(`/api/candles?${query}`);
}

export function fetchIndicators() {
  return getJson('/api/indicators');
}

export function fetchIndicatorData(name, symbol, timeframe, params = {}, sourceTimeframe = '', currency = '',
  priceSource = '') {
  // API her parametreyi ayrı sorgu alanı olarak bekler (G-078): ?name=rsi&window=14
  const query = new URLSearchParams({ symbol, timeframe, name });
  // 08.12: göstergeyi haftalık/aylık mumlarda hesaplat (en son biten haftanın değeri her güne yazılır).
  if (sourceTimeframe) query.set('source_timeframe', sourceTimeframe);
  if (currency) query.set('currency', currency); // G-340
  if (priceSource) query.set('price_source', priceSource); // G-1437
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null) query.set(key, String(value));
  }
  return getJson(`/api/indicator?${query}`);
}

export function fetchFinancials(symbol, period = 'annual', full = false) {
  const query = new URLSearchParams({ symbol, period });
  if (full) query.set('tum', 'true'); // G-287: bütün dönemler
  return getJson(`/api/financials?${query}`);
}

export function fetchFinancialHistory(symbol) {
  // G-923: F/K, PEG gibi oranların gün gün geçmişi.
  return getJson(`/api/financials/history?${new URLSearchParams({ symbol })}`);
}

export function fetchFinancialPeers(symbol, period = 'annual', extra = []) {
  // G-204: aynı pazar ve sektördeki şirketlerle oran karşılaştırması.
  const query = new URLSearchParams({ symbol, period, extra: extra.join(',') });
  return getJson(`/api/financials/peers?${query}`);
}

export function fetchEvents(symbol) {
  // 07.12: temettü, bölünme ve bilanço tarihleri (grafikteki işaretler).
  return getJson(`/api/events?${new URLSearchParams({ symbol })}`);
}

export function fetchRegime(symbol) {
  // 07.12: piyasa rejimi bölgeleri (yükseliş / düşüş / yatay; grafikteki şeritler).
  return getJson(`/api/regime?${new URLSearchParams({ symbol })}`);
}

function errorMessage(body, status) {
  // FastAPI doğrulama hataları (422) liste döndürür; diğerleri metin.
  const detail = body?.detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg ?? String(item)).join('; ');
  return detail ?? `Sunucu hatası (${status})`;
}

export function fetchStrategyPeriods(symbol) {
  // G-395: sembolün varsayılan geliştirme ve final (ayrılmış) dönemleri
  return getJson(`/api/strategy/periods?${new URLSearchParams({ symbol })}`);
}

export function fetchFinalLooks() {
  // G-912: final dönemine şimdiye kadar kaç kez bakıldığı ve uyarı sınırı
  return getJson('/api/strategy/final-looks');
}

export async function postStrategyTest(payload) {
  // G-095: kod çalıştıran istek JSON olmalı (G-094 güvenlik kuralı); hata mesajı sunucunun Türkçe metnidir.
  const response = await request('/api/strategy/test', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) throw new Error(errorMessage(body, response.status));
  return body;
}

// G-340: çizim anahtarı "SEMBOL" ya da "SEMBOL@USD" (başka para biriminde gösterilen grafiğin çizimleri ayrı).
function drawingQuery(key) {
  const [symbol, currency] = key.split('@');
  return new URLSearchParams(currency ? { symbol, currency } : { symbol });
}

export function fetchDrawings(key) {
  // G-096: sembolün grafikteki çizimleri.
  return getJson(`/api/drawings?${drawingQuery(key)}`);
}

export async function saveDrawings(key, change) {
  // G-980: sadece değişen çizimler ve silinen kimlikler gider: {degisen, silinen} (sunucu biçimi denetler).
  const response = await request(`/api/drawings?${drawingQuery(key)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(change),
  });
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) throw new Error(errorMessage(body, response.status));
  return body;
}

async function sendJson(method, url, payload) {
  // G-099: JSON gövdeli istek; hata mesajı sunucunun Türkçe metnidir.
  const response = await request(url, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const error = new Error(errorMessage(body, response.status));
    error.status = response.status; // ör. 409: aynı adla kayıt var (G-103)
    throw error;
  }
  return body;
}

export const fetchResearchKeys = () => getJson('/api/research/keys');
export const fetchUniverses = () => getJson('/api/research/universes');
export const fetchAssetTypes = () => getJson('/api/research/asset-types');
export const postCodeParams = (code) => sendJson('POST', '/api/research/params', { code }); // G-830
export const fetchResearchSessions = () => getJson('/api/research/sessions');
export const fetchResearch = (id) => getJson(`/api/research/${encodeURIComponent(id)}`);
export const fetchResearchCandidate = (id) => getJson(`/api/research/candidates/${encodeURIComponent(id)}`); // G-906
export const postParamSteps = (ranges) => sendJson('POST', '/api/research/param-steps', { ranges }); // G-904
export const fetchParamLimits = () => getJson('/api/research/param-limits'); // G-906: sınırlar ve süre tahmini
export const fetchActiveResearch = () => getJson('/api/research/active'); // G-906: süren oturumun ilerlemesi
export const startResearch = (payload) => sendJson('POST', '/api/research/start', payload);
export const stopResearch = (id) => sendJson('POST', `/api/research/${encodeURIComponent(id)}/stop`);
export const runFinalTest = (candidateId) => sendJson('POST', `/api/research/candidates/${encodeURIComponent(candidateId)}/final`);


export const fetchScanPresets = () => getJson('/api/scan/presets'); // G-520: hazır koşul menüsü

export const fetchValuation = (symbols) => sendJson('POST', '/api/scan/valuation', { symbols }); // G-521: ucuzluk analizi

export function runScan(condition, universe, sector = '') {
  // G-101: formül koşuluyla evren taraması; G-650: isteğe bağlı sektör süzgeci.
  const params = { condition, universe };
  if (sector) params.sector = sector;
  return getJson(`/api/scan?${new URLSearchParams(params)}`);
}

export const fetchScanSectors = () => getJson('/api/scan/sectors'); // G-650: sektör süzgeci
export const translateScan = (text) => sendJson('POST', '/api/scan/natural', { text }); // G-650: yazıdan formüle

// G-103: kayıtlı Python stratejileri.
export const fetchSavedStrategies = () => getJson('/api/strategies');
export const fetchSavedStrategy = (file) => getJson(`/api/strategies/${encodeURIComponent(file)}`);
// G-771: `name` verilirse sunucu dekoratördeki adı değiştirerek kaydeder (Strateji fikirlerinden adlandırma).
export const saveStrategy = (code, overwrite = false, name = undefined) => sendJson('POST', '/api/strategies', { code, overwrite, name });
export const deleteSavedStrategy = (file) => sendJson('DELETE', `/api/strategies/${encodeURIComponent(file)}`);

// G-105: kullanıcının izleme listeleri (G-083 API'si).
export const fetchWatchlists = () => getJson('/api/watchlists');
// G-980: sadece değişiklik gider: {ekle: [semboller], cikar: [semboller]}; liste yoksa oluşur.
export const changeWatchlist = (name, change) => sendJson('PUT', `/api/watchlists/${encodeURIComponent(name)}`, change);
export const deleteWatchlist = (name) => sendJson('DELETE', `/api/watchlists/${encodeURIComponent(name)}`);

// G-108: Python stratejisini bir listenin bütün sembollerinde test eder.
export const postStrategyBatch = (code, universe, costBps, assumptions, risk = {}) => sendJson('POST', '/api/strategy/batch', {
  code, universe, cost_bps: costBps, assumptions, risk,
});

// G-540: çapraz test (toplu testin `cross: true` hali; keşif sembolleri sayılmaz).
// G-1700: strateji bu bölümde ölçülebilir mi (kod çalıştırılmaz)? Ölçülemiyorsa neden, ölçülüyorsa null.
export const fetchRefusal = async (code, section, risk = {}) =>
  (await sendJson('POST', '/api/strategy/support', { code, section, risk })).refused;
export const postCrossBatch = (payload) => sendJson('POST', '/api/strategy/batch', payload);

// 07.12: seçili sembolde birkaç strateji ve al-tut yan yana (her strateji bir deneme sayılır).
export const postStrategyCompare = (payload) => sendJson('POST', '/api/strategy/compare', payload);
// 07.12: portföy testi (birden çok strateji aynı hesapta) ve stratejilerin korelasyonu.
export const postStrategyPortfolio = (payload) => sendJson('POST', '/api/strategy/portfolio', payload);

// G-390: faktör testi (listeyi finansal orana göre sırala; en iyi / en kötü N hisse).
export const fetchFactorRatios = () => getJson('/api/factor/ratios');
export const postStrategyFactor = (payload) => sendJson('POST', '/api/strategy/factor', payload);
export const postFactorCurrent = (payload) => sendJson('POST', '/api/factor/current', payload); // G-850
export const postFactorScore = (payload) => sendJson('POST', '/api/factor/score', payload); // G-931

// G-129: hazır stratejiler ve kural kurucu (kod üretir, çalıştırmaz).
export const fetchStrategyTemplates = () => getJson('/api/strategy/templates');
// G-200: hazır stratejinin kodu, formdaki parametrelerle.
export const postTemplateCode = (key, params) => sendJson('POST', '/api/strategy/template-code', { key, params });
export const postRulesCode = (body) => sendJson('POST', '/api/strategy/rules-code', body);

// G-130: stratejinin bugünkü durumu (listedeki her sembolde; deneme sayılmaz).
export const postStrategyStatus = (code, universe) => sendJson('POST', '/api/strategy/status', { code, universe });

// G-117: sonuç geçmişi ve karşılaştırma.
export const fetchHistory = () => getJson('/api/history');
export const fetchHistoryStorage = () => getJson('/api/history/storage');
export const fetchHistoryItem = (id) => getJson(`/api/history/${id}`);
export const deleteHistoryItem = (id) => sendJson('DELETE', `/api/history/${id}`);
export const compareHistory = (ids) => sendJson('POST', '/api/history/compare', { ids });

// G-114: izleme listesi için son kapanış ve günlük değişim (gecikmeli günlük veri).
export const fetchQuotes = (symbols) => getJson(`/api/quotes?symbols=${encodeURIComponent(symbols.join(','))}`);


export function fetchVersion() {
  return getJson('/api/surum');
}
export const checkForUpdate = () => getJson('/api/guncelleme'); // 10.12: Ayarlar → Hakkında
export const fetchDataRefresh = () => getJson('/api/veri-guncelleme'); // 10.12: Ayarlar → Veri
export const startDataRefresh = () => sendJson('POST', '/api/veri-guncelleme');
// G-920: Ayarlar → Yapay zeka
export const fetchGeminiKey = () => getJson('/api/gemini-anahtari');
export const saveGeminiKey = (anahtar) => sendJson('POST', '/api/gemini-anahtari', { anahtar });
export const deleteGeminiKey = () => sendJson('DELETE', '/api/gemini-anahtari');
// G-1550: yapay zeka bağlantısı (MCP)
export const fetchAiLink = () => getJson('/api/yapay-zeka-baglantisi');
export const switchAiLink = (acik) => sendJson('POST', '/api/yapay-zeka-baglantisi', { acik });
// G-942: Ayarlar → Hesap
export const fetchAccount = () => getJson('/api/hesap');
export const login = (eposta, sifre) => sendJson('POST', '/api/hesap/giris', { eposta, sifre });
export const register = (eposta, sifre, dogum) => sendJson('POST', '/api/hesap/kayit', { eposta, sifre, dogum });
export const saveBirthday = (dogum) => sendJson('POST', '/api/hesap/dogum', { dogum });
export const fetchMembership = () => getJson('/api/hesap/uyelik');
export const logout = () => sendJson('POST', '/api/hesap/cikis');
export const syncAccount = (gorulen) => sendJson('POST', '/api/hesap/esitle', { gorulen });
export const linkAccount = (secim, kimlik, gorulen) => sendJson('POST', '/api/hesap/bagla', { secim, kimlik, gorulen });
export const fetchIncomingCode = (tur, anahtar) => getJson(`/api/hesap/gelen?${new URLSearchParams({ tur, anahtar })}`);
export const decideCode = (karar, gorulen) => sendJson('POST', '/api/hesap/gelen', { ...karar, gorulen });
export const deleteAccount = (sifre) => sendJson('POST', '/api/hesap/sil', { sifre });
// G-185: Ayarlar → Hata kaydı
export const fetchErrorLog = () => getJson('/api/hatalar?limit=1');
export async function fetchErrorText() {
  const response = await request('/api/hatalar/metin');
  if (!response.ok) throw new Error(`Sunucu hatası (${response.status})`);
  return response.text();
}
export const clearErrorLog = () => sendJson('DELETE', '/api/hatalar');
export const saveProblemReport = () => sendJson('POST', '/api/hatalar/rapor'); // G-919
export const openErrorFolder = () => sendJson('POST', '/api/hatalar/klasor');
// G-186: Ayarlar → Yedekleme
export const fetchBackups = () => getJson('/api/yedek');
export const createBackup = (ayarlar) => sendJson('POST', '/api/yedek', { ayarlar });
export const restoreBackup = (ad, ayarlar) => sendJson('POST', '/api/yedek/geri-yukle', { ad, ayarlar });
export const openBackupFolder = () => sendJson('POST', '/api/yedek/klasor');
export async function uploadBackup(file) {
  const response = await request(`/api/yedek/yukle?${new URLSearchParams({ ad: file.name })}`, {
    method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: file,
  });
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) throw new Error(errorMessage(body, response.status));
  return body;
}

// 06.12: alarmlar (G-133 kaydı; kontrol gün sonu verisiyle).
export const fetchAlarms = () => getJson('/api/alarms');
export const addAlarm = (spec) => sendJson('POST', '/api/alarms', spec);
export const checkAlarms = () => sendJson('POST', '/api/alarms/check');
export const setAlarmActive = (id, active) => sendJson('POST', `/api/alarms/${id}/active`, { active });
export const deleteAlarm = (id) => sendJson('DELETE', `/api/alarms/${id}`);
export const fetchAlarmEvents = () => getJson('/api/alarms/events');
export const markAlarmEventsSeen = () => sendJson('POST', '/api/alarms/events/seen');

// 07.12: kağıt işlem kaydı (kendi stratejilerin gerçek zamanlı sinyali; paper_api.py).
export const fetchPaper = () => getJson('/api/paper');
export const fetchPaperDetail = (id) => getJson(`/api/paper/${id}`); // G-1150: canlı kayıt ve geçmiş test
export const checkPaper = () => sendJson('POST', '/api/paper/check');
// G-807: Kayıtlı stratejiler → "Takibe al" ve açık takiplerde "Durdur".
export const startPaper = (body) => sendJson('POST', '/api/paper', body);
export const setPaperActive = (id, active) => sendJson('POST', `/api/paper/${id}/active`, { active });

// 06.12: kendi göstergeleri (G-132 hesabı; kod sunucuda ayrı süreçte çalışır).
export const fetchCustomIndicators = () => getJson('/api/custom-indicators');
export const fetchCustomIndicator = (file) => getJson(`/api/custom-indicators/${encodeURIComponent(file)}`);
export const saveCustomIndicator = (code, overwrite = false) => sendJson('POST', '/api/custom-indicators', { code, overwrite });
export const deleteCustomIndicator = (file) => sendJson('DELETE', `/api/custom-indicators/${encodeURIComponent(file)}`);
export const tryCustomIndicator = (code, symbol, timeframe) => sendJson('POST', '/api/custom-indicators/try', { code, symbol, timeframe });

// 06.12: piyasa özeti (G-134 hesapları).
export const fetchExplorer = () => getJson('/api/explorer'); // G-380: sektör gezgini
export const fetchHeatmap = (symbols) => getJson(`/api/heatmap?${new URLSearchParams({ symbols: symbols.join(',') })}`); // G-1110
export const fetchIndexPage = (symbol) => getJson(`/api/index?${new URLSearchParams({ symbol })}`); // G-1620
export const fetchIndexWeights = (symbol) => getJson(`/api/index/weights?${new URLSearchParams({ symbol })}`);
export const fetchIndexStats = (symbol) => getJson(`/api/index/stats?${new URLSearchParams({ symbol })}`); // G-1725
export const fetchMarketGroup = (group) => getJson(`/api/market-summary?${new URLSearchParams({ group })}`);
export const fetchMarketRates = () => getJson('/api/market-summary/rates');
// G-136: veri sağlığı (refresh: önce eskimiş verileri indir).
export const fetchDataHealth = (universe, refresh = false) =>
  getJson(`/api/data-health?${new URLSearchParams({ universe, refresh: String(refresh) })}`);

// 06.12: ileri test günlüğü (G-053; GitHub'da her iş günü kaydedilir).
export const fetchCalendar = (refresh = false) => getJson(`/api/calendar?refresh=${refresh}`); // 07.12
export const fetchWorldEvents = () => getJson('/static/olaylar.json'); // Haberler → Olaylar: elle yazılan liste (G-1599)
export const fetchWorldEventEffects = () => getJson('/api/world-events/effects'); // olaylardan sonraki piyasa hareketi (G-1600)

// G-146: Strateji atölyesi → Nedensellik
export const fetchCausalStatus = () => getJson('/api/causal/status');
export const buildCausalTable = () => sendJson('POST', '/api/causal/build');
export const fetchCausalColumns = (stocks = false) => getJson(`/api/causal/columns?stocks=${stocks}`);
export const testCausalChain = (spec, label) => sendJson('POST', '/api/causal/chain', { spec, label });
export const searchCausal = (body) => sendJson('POST', '/api/causal/search', body);
export const startCausalDeep = (body) => sendJson('POST', '/api/causal/deep', body); // G-372: derin arama; G-742: {target}
export const fetchCausalDeep = () => getJson('/api/causal/deep');
export const autoCausalChain = (body) => sendJson('POST', '/api/causal/auto', body); // G-371: sade zincir
export const proposeCausal = (request, count, strong = false) => sendJson('POST', '/api/causal/propose', { request, count, strong });
export const explainCausalResult = (result, strong = false) => sendJson('POST', '/api/causal/explain', { result, strong });
export const runCausalLoopRound = (body) => sendJson('POST', '/api/causal/loop', body);
export const fetchCausalLoop = () => getJson('/api/causal/loop');
export const askCausalQuestion = (question, strong = false) => sendJson('POST', '/api/causal/question', { question, strong });
export const fetchSearchBudget = () => getJson('/api/causal/situation/budget'); // G-424: aylık haber araması sayacı
export const saveSearchLimit = (limit) => sendJson('POST', '/api/causal/situation/budget', { limit });
export const fetchCausalEventForward = () => getJson('/api/causal/event-forward'); // G-425: olay tahminlerinin ileri testi
export const fetchCausalChainPredictions = () => getJson('/api/causal/chain-predictions'); // G-475: zincir tahminlerinin ileri testi
export const askCausal = (body) => sendJson('POST', '/api/causal/ask', body); // G-424: tek soru kutusu
export const fetchCausalSections = () => getJson('/api/causal/sections'); // G-479: Sektör / Makro bölümlerinin seçenekleri
export const runCausalSection = (body) => sendJson('POST', '/api/causal/sections', body);
export const fetchCausalNewsLog = (limit = 50) => getJson(`/api/causal/news-log?limit=${limit}`); // G-470: bulunan haberlerin kaydı
export const fetchCausalTrials = () => getJson('/api/causal/trials');
export const fetchCausalSettings = () => getJson('/api/causal/settings'); // G-740: bulma / doğrulama ayrımı
export const saveCausalSettings = (body) => sendJson('PUT', '/api/causal/settings', body);
export const fetchCausalScorecard = () => getJson('/api/causal/scorecard?forward_counts=false');
export const fetchCausalChainCard = () => getJson('/api/causal/chain-card'); // G-205
export const addCausalForward = (trialId) => sendJson('POST', '/api/causal/forward', { trial_id: trialId }); // G-205
export const explainSharpMoves = (body) => sendJson('POST', '/api/causal/sharp', body);
export const compareCausalRelation = (spec, split) => sendJson('POST', '/api/causal/relation', { spec, split });
export const findContraryMoves = (spec, label) => sendJson('POST', '/api/causal/contrary', { spec, label });
export const checkCausalConfounders = (body) => sendJson('POST', '/api/causal/confound', body); // G-173

// 11.12: Haberler → Başlıklar; grafikte şirket bildirimi işaretleri (aynı arşiv)
export const fetchNews = (params = {}) => getJson(`/api/news?${new URLSearchParams(
  Object.entries(params).filter(([, value]) => value !== '' && value !== undefined && value !== null))}`);
export const refreshNews = () => sendJson('POST', '/api/news/refresh');
export const fetchNewsArchive = (params = {}) => getJson(`/api/news/archive?${new URLSearchParams(
  Object.entries(params).filter(([, value]) => value !== '' && value !== undefined && value !== null && value !== false))}`);
export const refreshNewsArchive = () => sendJson('POST', '/api/news/archive/refresh');
// G-1051: sayfa açılınca; eski arşivde sadece haber dosyaları eşitlenir
export const autoRefreshNewsArchive = () => sendJson('POST', '/api/news/archive/refresh?auto=1');
export const fetchArchiveSummary = (period) => getJson(`/api/news/archive/summary?${new URLSearchParams({ period })}`);
