// Risk yönetimi penceresi: zarar kes, işlem başına risk ve oynaklık hedefi (pozisyon boyutu), azami düşüş sınırı.
// Hesap sunucuda (engine/risk.py); burada seçim, saklama ve sonuçtaki kısa özet var. "Test et" ve
// "Toplu test et" aynı seçimi kullanır. G-1412: gün içinde gerçekleşen emirler (engine/orders.py) de buradan seçilir.
// Hepsi boşsa stratejinin pozisyonları aynen kullanılır.

import { $, statRow } from './dom.js';
import { percent, decimal, tone, isoDay, withPercent } from './format.js';

const KEY = 'vela.risk';
const LIMITS = { risk_pct: 100, stop_pct: 99, stop_atr: 50, max_drawdown_pct: 99, vol_target_pct: 200,
  take_pct: 1000, trail_pct: 99, limit_pct: 50, limit_days: 60 };
const ORDER_FIELDS = ['take_pct', 'trail_pct', 'limit_pct'];

let current = {};

function clean(value) {
  if (!value || typeof value !== 'object') return {};
  const out = {};
  for (const [key, limit] of Object.entries(LIMITS)) {
    const number = value[key];
    if (Number.isFinite(number) && number > 0 && number <= limit) out[key] = number;
  }
  if (out.stop_pct !== undefined && out.stop_atr !== undefined) delete out.stop_atr;
  if (out.risk_pct !== undefined && out.stop_pct === undefined && out.stop_atr === undefined) delete out.risk_pct;
  if (out.limit_pct === undefined) delete out.limit_days;
  if (value.stop_fill === 'intraday' && (out.stop_pct || out.stop_atr)) out.stop_fill = 'intraday';
  return out;
}

/** Gün içinde gerçekleşen emir seçili mi? Biri seçilince zarar kes de gün içinde çalışır (sunucudaki `RiskSettings`). */
const intraday = (value) => value?.stop_fill === 'intraday' || ORDER_FIELDS.some((key) => value?.[key]);

/** Şu anki risk kuralları (API'ye aynen gönderilir; boş nesne = kapalı). */
export function getRisk() {
  return { ...current };
}

/** Kısa açıklama: "risk %1 · zarar kes 2 ATR · düşüş sınırı %20"; kural yoksa boş. */
export function riskLabel(value = current) {
  if (!value) return '';
  const parts = [];
  if (value.risk_pct) parts.push(`risk %${value.risk_pct}`);
  const inside = intraday(value);
  if (value.stop_pct) parts.push(inside ? `gün içi zarar kes %${value.stop_pct}` : `zarar kes %${value.stop_pct}`);
  if (value.stop_atr) parts.push(inside ? `gün içi zarar kes ${value.stop_atr} ATR` : `zarar kes ${value.stop_atr} ATR`);
  if (value.take_pct) parts.push(`kâr al %${value.take_pct}`);
  if (value.trail_pct) parts.push(`takip eden stop %${value.trail_pct}`);
  if (value.limit_pct) parts.push(`limitli giriş %${value.limit_pct}`);
  if (value.vol_target_pct) parts.push(`oynaklık hedefi %${value.vol_target_pct}`);
  if (value.max_drawdown_pct) parts.push(`düşüş sınırı %${value.max_drawdown_pct}`);
  return parts.join(' · ');
}

/** Sonuç kartlarının altındaki satır: işlem, zarar kes, ortalama boyut, kurallar olmadan getiri. */
export function riskRow(risk) {
  const items = [];
  const stop = risk.settings && (risk.settings.stop_pct || risk.settings.stop_atr);
  // G-333: sadece oynaklık hedefi seçiliyse zarar kes satırı yok (hep 0 görünürdü).
  if (!intraday(risk.settings) && (stop || !risk.settings?.vol_target_pct)) items.push(['Zarar kesle çıkış', `${risk.stops}${risk.trades ? ` / ${risk.trades}` : ''}`]);
  items.push(['Ort. boyut', risk.avg_size === null ? '–' : withPercent(Math.round(risk.avg_size * 100))]);
  if (risk.rebalances !== null && risk.rebalances !== undefined) items.push(['Boyut güncelleme', String(risk.rebalances)]);
  if (risk.halted) items.push(['İşlem durdu', isoDay(risk.halted), 'asagi']);
  if (risk.without) {
    items.push(['Kurallarsız getiri', percent(risk.without.total_return, true), tone(risk.without.total_return)]);
    items.push(['Kurallarsız düşüş', percent(risk.without.max_drawdown), risk.without.max_drawdown < 0 ? 'asagi' : '']);
    items.push(['Kurallarsız Sharpe', decimal(risk.without.sharpe)]);
  }
  const row = statRow(items);
  row.classList.add('risk-satiri');
  return row;
}

/** Gün içi emirlerin satırı (G-1410): hangi emir kaç kez çalıştı, sırası bilinmeyen gün ve o günler lehte olsaydı getiri.
 * Tek test, toplu test ve atölye raporu aynı satırı kullanır. */
export function ordersRow(orders) {
  const items = [];
  const exits = [['Zarar kesle çıkış', orders.stops], ['Kâr alla çıkış', orders.takes], ['Takip eden stopla çıkış', orders.trails]];
  for (const [label, count] of exits) if (count) items.push([label, `${count} / ${orders.trades}`]);
  if (orders.placed) items.push(['Dolan limit emri', `${orders.filled} / ${orders.placed}`]);
  if (!items.length) items.push(['Emirle çıkış', `0 / ${orders.trades}`]);
  if (orders.gaps) items.push(['Stopun ötesinde açılış', String(orders.gaps)]);
  items.push(['Sırası bilinmeyen gün', String(orders.unclear)]);
  if (orders.best_return !== null && orders.best_return !== undefined) {
    items.push(['Lehte olsaydı getiri', percent(orders.best_return, true), tone(orders.best_return)]);
  }
  const row = statRow(items);
  row.classList.add('emir-satiri');
  return row;
}

function renderButton() {
  // Kısa: araç çubuğu dar; seçilen kurallar ipucunda ve sonucun başlığında.
  const label = riskLabel();
  const button = $('risk-ayarlari');
  button.textContent = label ? '🛡 Risk ✓' : '🛡 Risk';
  button.title = label ? `Risk kuralları: ${label}` : 'Risk yönetimi: zarar kes, kâr al, limitli giriş, pozisyon boyutu (işlem başına risk, oynaklık hedefi), azami düşüş sınırı';
  button.classList.toggle('acik', Boolean(label));
  // Strateji panelinden uzak sayfalar (G-1430: strateji karması) aynı kuralları gösterir.
  for (const summary of document.querySelectorAll('[data-risk-ozeti]')) summary.textContent = label || 'risk kuralı yok';
}

function number(id) {
  const text = $(id).value.trim().replace(',', '.');
  return text === '' ? undefined : Number(text);
}

function fillForm() {
  $('risk-yuzde').value = current.risk_pct ?? '';
  $('risk-zarar-turu').value = current.stop_atr ? 'atr' : (current.stop_pct ? 'pct' : 'none');
  $('risk-zarar-deger').value = current.stop_atr ?? current.stop_pct ?? '';
  $('risk-zarar-zamani').value = current.stop_fill ?? 'close';
  $('risk-kar').value = current.take_pct ?? '';
  $('risk-takip').value = current.trail_pct ?? '';
  $('risk-limit').value = current.limit_pct ?? '';
  $('risk-limit-gun').value = current.limit_days ?? '';
  $('risk-dusus').value = current.max_drawdown_pct ?? '';
  $('risk-oynaklik').value = current.vol_target_pct ?? '';
  $('risk-hata').textContent = '';
  syncStopField();
}

function syncStopField() {
  const kind = $('risk-zarar-turu').value;
  $('risk-zarar-deger').disabled = kind === 'none';
  $('risk-zarar-deger').placeholder = kind === 'atr' ? 'ATR(14) katı, ör. 2' : (kind === 'pct' ? 'yüzde, ör. 5' : '');
  // Kâr al, takip eden stop ya da limit yazılınca zarar kes de gün içinde çalışır: seçim onu gösterir ve kilitlenir.
  const orders = ['risk-kar', 'risk-takip', 'risk-limit'].some((id) => $(id).value.trim() !== '');
  if (orders && kind !== 'none') $('risk-zarar-zamani').value = 'intraday';
  $('risk-zarar-zamani').disabled = orders || kind === 'none';
  $('risk-limit-gun').disabled = $('risk-limit').value.trim() === '';
}

function apply() {
  const next = {};
  const risk = number('risk-yuzde');
  const kind = $('risk-zarar-turu').value;
  const stop = kind === 'none' ? undefined : number('risk-zarar-deger');
  const drawdown = number('risk-dusus');
  const volTarget = number('risk-oynaklik');
  const take = number('risk-kar');
  const trail = number('risk-takip');
  const limit = number('risk-limit');
  const days = limit === undefined ? undefined : number('risk-limit-gun');
  const bad = (value, limit) => value !== undefined && !(Number.isFinite(value) && value > 0 && value <= limit);
  if (bad(risk, LIMITS.risk_pct)) return fail('İşlem başına risk 0 ile 100 arasında olmalı.');
  if (bad(drawdown, LIMITS.max_drawdown_pct)) return fail('Azami düşüş 0 ile 99 arasında olmalı.');
  if (bad(volTarget, LIMITS.vol_target_pct)) return fail('Oynaklık hedefi 0 ile 200 arasında olmalı.');
  if (kind !== 'none' && (stop === undefined || bad(stop, kind === 'atr' ? LIMITS.stop_atr : LIMITS.stop_pct))) {
    return fail(kind === 'atr' ? 'Zarar kes ATR katı 0 ile 50 arasında olmalı.' : 'Zarar kes yüzdesi 0 ile 99 arasında olmalı.');
  }
  const low = (value, most) => value !== undefined && !(value >= 0.1 && value <= most);
  if (low(take, LIMITS.take_pct)) return fail('Kâr al yüzdesi 0,1 ile 1000 arasında olmalı.');
  if (low(trail, LIMITS.trail_pct)) return fail('Takip eden stop yüzdesi 0,1 ile 99 arasında olmalı.');
  if (low(limit, LIMITS.limit_pct)) return fail('Limitli giriş yüzdesi 0,1 ile 50 arasında olmalı.');
  if (days !== undefined && !(Number.isInteger(days) && days >= 1 && days <= LIMITS.limit_days)) return fail('Limitli emir 1 ile 60 iş günü arasında bekleyebilir.');
  if (risk !== undefined && kind === 'none') return fail('İşlem başına risk için bir zarar kes seç: boyut, zarar kes mesafesinden hesaplanır.');
  if (risk !== undefined) next.risk_pct = risk;
  if (kind === 'pct') next.stop_pct = stop;
  if (kind === 'atr') next.stop_atr = stop;
  if (kind !== 'none' && $('risk-zarar-zamani').value === 'intraday') next.stop_fill = 'intraday';
  if (take !== undefined) next.take_pct = take;
  if (trail !== undefined) next.trail_pct = trail;
  if (limit !== undefined) next.limit_pct = limit;
  if (days !== undefined) next.limit_days = days;
  if (drawdown !== undefined) next.max_drawdown_pct = drawdown;
  if (volTarget !== undefined) next.vol_target_pct = volTarget;
  current = next;
  try { localStorage.setItem(KEY, JSON.stringify(current)); } catch { /* saklama kapalı: bu oturumda geçerli */ }
  renderButton();
  // Özet hemen yenilensin: pencerenin 'close' olayı sonradan (ayrı görevde) gelir; testler arada okuyabiliyordu.
  document.dispatchEvent(new Event('vela:risk'));
  $('risk-penceresi').close();
  return undefined;
}

function fail(text) {
  $('risk-hata').textContent = text;
}

export function setupRisk() {
  try { current = clean(JSON.parse(localStorage.getItem(KEY))); } catch { current = {}; }
  renderButton();
  for (const button of [$('risk-ayarlari'), ...document.querySelectorAll('[data-risk-ac]')]) {
    button.addEventListener('click', () => { fillForm(); $('risk-penceresi').showModal(); });
  }
  $('risk-zarar-turu').addEventListener('change', syncStopField);
  for (const id of ['risk-kar', 'risk-takip', 'risk-limit']) $(id).addEventListener('input', syncStopField);
  $('risk-formu').addEventListener('submit', (event) => { event.preventDefault(); apply(); });
  $('risk-iptal').addEventListener('click', () => $('risk-penceresi').close());
  $('risk-temizle').addEventListener('click', () => {
    $('risk-yuzde').value = ''; $('risk-zarar-turu').value = 'none'; $('risk-zarar-deger').value = ''; $('risk-dusus').value = '';
    for (const id of ['risk-oynaklik', 'risk-kar', 'risk-takip', 'risk-limit', 'risk-limit-gun']) $(id).value = '';
    $('risk-zarar-zamani').value = 'close';
    syncStopField();
    apply(); // G-1172: yalnız alanları boşaltıp bırakmaz; "Tamam"a basılmasa kurallar kalıyordu
  });
}
