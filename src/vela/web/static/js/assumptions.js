// Test varsayımları penceresi (G-111): strateji testinin geçmişte varsaydığı alım satımın nasıl hesaplanacağı.
// Gerçek emir gönderilmez; bunlar sadece hesap seçenekleridir. Seçim tarayıcıda saklanır; "Test et" ve
// "Toplu test et" aynı seçimi kullanır.

import { $ } from './dom.js';
import { isoDay } from './format.js';

const KEY = 'vela.varsayimlar';
// Ekranın varsayılanı aynı gün kapanışı (06.12): eski BIST verisinde açılış fiyatı çoğu gün eksik.
// Ertesi gün açılışı daha gerçekçidir (sinyal kapanışta görülür) ve seçilebilir.
// Boştaki nakit faiz kazanır ve Sharpe faize göre ölçülür (G-122): faiz yüksekken (TRY) faizsiz hesap yanıltır.
// Piyasaya göre maliyet ve açığa satış kısıtı (07.12, güvenilirlik denetimi): komisyon + kayma sembolün piyasasından,
// BIST hisselerinde kısa pozisyon yok. "Sabit" seçilince kutudaki bps her sembolde kullanılır.
// Tavan/taban (G-169, 11.12): BIST hissesinde kilitli günde alım/satım ertesi güne kalır.
const DEFAULTS = { execution: 'close', borrow_bps: 0, currency: 'local', cash: 'rate', costs: 'market', shorts: 'market',
  limits: 'market', benchmark: 'hold', tax_pct: 0, exempt_pct: 0, fund_cost_pct: 0 };
// G-341 (11.12): sonuç TL ve EUR olarak da ölçülür; karşılaştırma al-tut, piyasa endeksi ya da mevduat faizi.
const CURRENCIES = ['local', 'USD', 'TRY', 'EUR'];
const BENCHMARKS = { hold: 'al-tut', index: 'endekse karşı', cash: 'faize karşı' };
const CASH = ['rate', 'none'];
const COSTS = ['market', 'liquidity', 'fixed']; // liquidity (G-310): hissede kayma hacme göre
const SHORTS = ['market', 'allow'];
const LIMITS = ['market', 'none'];
const EXECUTIONS = { next_open: 'ertesi gün açılışı', close: 'aynı gün kapanışı' };
const SHORT_EXECUTIONS = { next_open: 'açılış', close: 'kapanış' };
const MAX_BORROW = 5000;
// G-1100: vergi ve yıllık fon gideri (yüzde; 0: kapalı). Ayrı `tax` alanıyla sadece tek strateji testine gider.
const TAX_FIELDS = { tax_pct: ['varsayim-vergi', 60, 'Vergi oranı'], exempt_pct: ['varsayim-muaf', 100, 'Muaf pay'],
  fund_cost_pct: ['varsayim-fon', 5, 'Fon gideri'] };

let current = { ...DEFAULTS };

function valid(value) {
  return value && typeof value === 'object'
    && Object.hasOwn(EXECUTIONS, value.execution)
    && CURRENCIES.includes(value.currency)
    && (value.benchmark === undefined || Object.hasOwn(BENCHMARKS, value.benchmark))
    && (value.cash === undefined || CASH.includes(value.cash)) // eski kayıtta yok: varsayılan
    && (value.costs === undefined || COSTS.includes(value.costs))
    && (value.shorts === undefined || SHORTS.includes(value.shorts))
    && (value.limits === undefined || LIMITS.includes(value.limits))
    && Number.isFinite(value.borrow_bps) && value.borrow_bps >= 0 && value.borrow_bps <= MAX_BORROW;
}

function taxValue(value, key) { // eski kayıtta yok ya da bozuk: 0 (kapalı)
  const number = value?.[key];
  return Number.isFinite(number) && number >= 0 && number <= TAX_FIELDS[key][1] ? number : 0;
}

/** G-1100: tek testin `tax` alanı; vergi de fon gideri de 0 ise null (istek eskisiyle aynı kalır). */
export function getTax() {
  const { tax_pct, exempt_pct, fund_cost_pct } = current;
  return tax_pct > 0 || fund_cost_pct > 0 ? { tax_pct, exempt_pct, fund_cost_pct } : null;
}

function taxParts(tax) {
  const text = (number) => String(number).replace('.', ',');
  const parts = [];
  if (tax?.tax_pct > 0) parts.push(`vergi %${text(tax.tax_pct)}`);
  if (tax?.fund_cost_pct > 0) parts.push(`fon gideri %${text(tax.fund_cost_pct)}`);
  return parts;
}

/** Şu anki varsayımlar (API'ye aynen gönderilir). Karşılaştırma ayrı alan (G-341): sadece tek testte gider. */
export function getAssumptions() {
  const { benchmark, tax_pct, exempt_pct, fund_cost_pct, ...rest } = current;
  return rest;
}

/** Geriye dönük test sayfasının maliyeti ve varsayımları: arama ve "Takibe al" (G-2153) aynısını gönderir. */
export function researchSettings() {
  const cost = Number.parseFloat($('arastirma-maliyet').value);
  return { cost_bps: Number.isFinite(cost) && cost >= 0 ? cost : 10, assumptions: getAssumptions() };
}

/** G-341: tek testin karşılaştırması: 'hold' (al-tut), 'index' (piyasanın endeksi) ya da 'cash' (politika faizi). */
export function getBenchmark() {
  return current.benchmark;
}

/** Özet başlığında görünen açıklama: "ertesi gün açılışı · USD · ödünç 250 bps · nakit faizli". */
export function assumptionsLabel(value = current) {
  const parts = [value.execution_label ?? EXECUTIONS[value.execution]]; // G-1365: gerçekte kullanılan zaman seçimden farklıysa
  if (value.currency !== 'local') parts.push(value.currency === 'TRY' ? 'TL' : value.currency);
  if (value.borrow_bps > 0) parts.push(`ödünç ${value.borrow_bps} bps`);
  if (value.cash === 'rate') parts.push('nakit faizli'); // eski kayıtlarda alan yok: faizsiz hesaplanmıştı
  if (value.costs === 'market') parts.push('piyasa maliyeti'); // eski kayıtlarda alan yok: sabit maliyet
  if (value.costs === 'liquidity') parts.push('piyasa + hacim maliyeti');
  if (value.shorts === 'market') parts.push('BIST açığa satış yok');
  if (value.limits === 'market') parts.push('tavan/taban'); // eski kayıtlarda alan yok: sınır yok sayılmıştı
  // Geçmiş kaydı (inceleme 11.12): al-tut dışında neye karşı test edildiği; ekrandaki seçimde bu alan yok.
  if (value.benchmark_label) parts.push(`karşılaştırma: ${value.benchmark_label}`);
  if (value.final_boundary) parts.push(`final sınırı: ${isoDay(value.final_boundary)}`); // G-395
  parts.push(...taxParts(value.tax)); // G-1100: sonuç ve geçmiş kaydı
  return parts.join(' · ');
}

function renderButton() {
  const money = { local: 'yerel', TRY: 'TL' }[current.currency] ?? current.currency;
  const parts = [SHORT_EXECUTIONS[current.execution], money];
  if (current.benchmark !== 'hold') parts.push(BENCHMARKS[current.benchmark]);
  if (current.borrow_bps > 0) parts.push(`ödünç ${current.borrow_bps}`);
  if (current.cash === 'none') parts.push('faizsiz'); // varsayılan (faizli) yazılmaz: araç çubuğu dar
  if (current.costs === 'fixed') parts.push('sabit maliyet'); // varsayılan (piyasaya göre) yazılmaz
  if (current.costs === 'liquidity') parts.push('hacme göre kayma');
  if (current.shorts === 'allow') parts.push('açığa satış serbest');
  if (current.limits === 'none') parts.push('tavan/taban yok');
  if (current.tax_pct > 0) parts.push('vergi'); // G-1100; oranlar sonucun başlığında
  if (current.fund_cost_pct > 0) parts.push('fon gideri');
  $('varsayimlar').textContent = `⚙ ${parts.join(' · ')}`; // kısa: araç çubuğu dar; tam ad düğmenin ipucunda
  // Piyasaya göre maliyette bps kutuları kullanılmaz: kapalı görünür (sabit maliyet seçilince açılır).
  for (const id of ['strateji-maliyet', 'arastirma-maliyet', 'karma-maliyet', 'parametre-maliyet', 'capraz-maliyet']) {
    const input = document.getElementById(id);
    if (!input) continue;
    input.disabled = current.costs !== 'fixed';
    const label = input.closest('label'); // kullanılmayan sayı yazmaz (G-2108: "10 bps" görünüyor, 20 bps kesiliyordu)
    const used = label.querySelector('.piyasa-maliyeti');
    used.textContent = current.costs === 'liquidity' ? 'piyasaya ve hacme göre' : 'piyasaya göre';
    for (const node of [input, label.querySelector('.maliyet-birimi')]) node.hidden = input.disabled;
    used.hidden = !input.disabled;
    input.title = current.costs === 'liquidity'
      ? 'Maliyet piyasaya ve hacme göre (Varsayımlar): az işlem gören hissede kayma artar, en çok 300 bps'
      : input.disabled ? 'Maliyet piyasaya göre (Varsayımlar): BIST 20, ABD 5, Almanya/Japonya 10, Londra 35 bps'
        : 'Her alım ve satımda işlem tutarının baz puanı';
    used.title = input.title;
  }
  // Başka sayfalardaki özetler (ör. araştırma ayarları, G-123): seçimin tam adı.
  for (const summary of document.querySelectorAll('[data-varsayim-ozeti]')) summary.textContent = assumptionsLabel();
}

function openDialog() {
  fillForm(); // her açılışta kayıtlı seçim: iptal edilen değişiklik geri alınmış olur
  $('varsayim-penceresi').showModal();
}

function fillForm() {
  $('varsayim-islem').value = current.execution;
  $('varsayim-para').value = current.currency;
  $('varsayim-karsilastirma').value = current.benchmark;
  $('varsayim-odunc').value = String(current.borrow_bps);
  $('varsayim-nakit').value = current.cash;
  $('varsayim-maliyet').value = current.costs;
  $('varsayim-aciga').value = current.shorts;
  $('varsayim-tavan').value = current.limits;
  for (const [key, [id]] of Object.entries(TAX_FIELDS)) $(id).value = String(current[key]);
  $('varsayim-hata').textContent = '';
}

function apply() {
  const borrow = Number($('varsayim-odunc').value.trim() === '' ? NaN : $('varsayim-odunc').value);
  if (!Number.isFinite(borrow) || borrow < 0 || borrow > MAX_BORROW) {
    $('varsayim-hata').textContent = `Ödünç maliyeti 0 ile ${MAX_BORROW} arasında olmalı.`;
    return;
  }
  const tax = {};
  for (const [key, [id, max, name]] of Object.entries(TAX_FIELDS)) {
    tax[key] = Number($(id).value.trim() === '' ? 0 : $(id).value);
    // Sayı kutusu okuyamadığı yazıyı (ör. İngilizce tarayıcıda "26,375") boş verir: 0 sayılıp vergi sessizce kapanmasın.
    if ($(id).validity.badInput || !Number.isFinite(tax[key]) || tax[key] < 0 || tax[key] > max) {
      $('varsayim-hata').textContent = `${name} 0 ile ${max} arasında olmalı.`;
      return;
    }
  }
  current = { ...tax, execution: $('varsayim-islem').value, borrow_bps: borrow, currency: $('varsayim-para').value,
    cash: $('varsayim-nakit').value, costs: $('varsayim-maliyet').value, shorts: $('varsayim-aciga').value,
    limits: $('varsayim-tavan').value, benchmark: $('varsayim-karsilastirma').value };
  try { localStorage.setItem(KEY, JSON.stringify(current)); } catch { /* saklama kapalı: seçim bu oturumda geçerli */ }
  renderButton();
  $('varsayim-penceresi').close();
}

export function setupAssumptions() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY));
    if (valid(saved)) {
      current = { execution: saved.execution, borrow_bps: saved.borrow_bps, currency: saved.currency,
        cash: saved.cash ?? DEFAULTS.cash, costs: saved.costs ?? DEFAULTS.costs, shorts: saved.shorts ?? DEFAULTS.shorts,
        limits: saved.limits ?? DEFAULTS.limits, benchmark: saved.benchmark ?? DEFAULTS.benchmark,
        tax_pct: taxValue(saved, 'tax_pct'), exempt_pct: taxValue(saved, 'exempt_pct'),
        fund_cost_pct: taxValue(saved, 'fund_cost_pct') };
    }
  } catch { /* bozuk kayıt: varsayılanlar */ }
  renderButton();
  $('varsayimlar').addEventListener('click', openDialog);
  // Aynı pencereyi açan başka düğmeler (araştırma sayfasındaki "Varsayımlar", G-123).
  for (const button of document.querySelectorAll('[data-varsayim-ac]')) button.addEventListener('click', openDialog);
  $('varsayim-formu').addEventListener('submit', (event) => {
    event.preventDefault();
    apply();
  });
  $('varsayim-iptal').addEventListener('click', () => $('varsayim-penceresi').close());
}
