// Risk yönetimi penceresi: zarar kes, işlem başına risk ve oynaklık hedefi (pozisyon boyutu), azami düşüş sınırı.
// Hesap sunucuda (engine/risk.py); burada seçim, saklama ve sonuçtaki kısa özet var. "Test et" ve
// "Toplu test et" aynı seçimi kullanır. Hepsi boşsa stratejinin pozisyonları aynen kullanılır.

import { $, statRow } from './dom.js';
import { percent, decimal, tone, isoDay, withPercent } from './format.js';

const KEY = 'vela.risk';
const LIMITS = { risk_pct: 100, stop_pct: 99, stop_atr: 50, max_drawdown_pct: 99, vol_target_pct: 200 };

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
  return out;
}

/** Şu anki risk kuralları (API'ye aynen gönderilir; boş nesne = kapalı). */
export function getRisk() {
  return { ...current };
}

/** Kısa açıklama: "risk %1 · zarar kes 2 ATR · düşüş sınırı %20"; kural yoksa boş. */
export function riskLabel(value = current) {
  if (!value) return '';
  const parts = [];
  if (value.risk_pct) parts.push(`risk %${value.risk_pct}`);
  if (value.stop_pct) parts.push(`zarar kes %${value.stop_pct}`);
  if (value.stop_atr) parts.push(`zarar kes ${value.stop_atr} ATR`);
  if (value.vol_target_pct) parts.push(`oynaklık hedefi %${value.vol_target_pct}`);
  if (value.max_drawdown_pct) parts.push(`düşüş sınırı %${value.max_drawdown_pct}`);
  return parts.join(' · ');
}

/** Sonuç kartlarının altındaki satır: işlem, zarar kes, ortalama boyut, kurallar olmadan getiri. */
export function riskRow(risk) {
  const items = [];
  const stop = risk.settings && (risk.settings.stop_pct || risk.settings.stop_atr);
  // G-333: sadece oynaklık hedefi seçiliyse zarar kes satırı yok (hep 0 görünürdü).
  if (stop || !risk.settings?.vol_target_pct) items.push(['Zarar kesle çıkış', `${risk.stops}${risk.trades ? ` / ${risk.trades}` : ''}`]);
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

function renderButton() {
  // Kısa: araç çubuğu dar; seçilen kurallar ipucunda ve sonucun başlığında.
  const label = riskLabel();
  const button = $('risk-ayarlari');
  button.textContent = label ? '🛡 Risk ✓' : '🛡 Risk';
  button.title = label ? `Risk kuralları: ${label}` : 'Risk yönetimi: zarar kes, pozisyon boyutu (işlem başına risk, oynaklık hedefi), azami düşüş sınırı';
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
  $('risk-dusus').value = current.max_drawdown_pct ?? '';
  $('risk-oynaklik').value = current.vol_target_pct ?? '';
  $('risk-hata').textContent = '';
  syncStopField();
}

function syncStopField() {
  const kind = $('risk-zarar-turu').value;
  $('risk-zarar-deger').disabled = kind === 'none';
  $('risk-zarar-deger').placeholder = kind === 'atr' ? 'ATR(14) katı, ör. 2' : (kind === 'pct' ? 'yüzde, ör. 5' : '');
}

function apply() {
  const next = {};
  const risk = number('risk-yuzde');
  const kind = $('risk-zarar-turu').value;
  const stop = kind === 'none' ? undefined : number('risk-zarar-deger');
  const drawdown = number('risk-dusus');
  const volTarget = number('risk-oynaklik');
  const bad = (value, limit) => value !== undefined && !(Number.isFinite(value) && value > 0 && value <= limit);
  if (bad(risk, LIMITS.risk_pct)) return fail('İşlem başına risk 0 ile 100 arasında olmalı.');
  if (bad(drawdown, LIMITS.max_drawdown_pct)) return fail('Azami düşüş 0 ile 99 arasında olmalı.');
  if (bad(volTarget, LIMITS.vol_target_pct)) return fail('Oynaklık hedefi 0 ile 200 arasında olmalı.');
  if (kind !== 'none' && (stop === undefined || bad(stop, kind === 'atr' ? LIMITS.stop_atr : LIMITS.stop_pct))) {
    return fail(kind === 'atr' ? 'Zarar kes ATR katı 0 ile 50 arasında olmalı.' : 'Zarar kes yüzdesi 0 ile 99 arasında olmalı.');
  }
  if (risk !== undefined && kind === 'none') return fail('İşlem başına risk için bir zarar kes seç: boyut, zarar kes mesafesinden hesaplanır.');
  if (risk !== undefined) next.risk_pct = risk;
  if (kind === 'pct') next.stop_pct = stop;
  if (kind === 'atr') next.stop_atr = stop;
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
  $('risk-formu').addEventListener('submit', (event) => { event.preventDefault(); apply(); });
  $('risk-iptal').addEventListener('click', () => $('risk-penceresi').close());
  $('risk-temizle').addEventListener('click', () => {
    $('risk-yuzde').value = ''; $('risk-zarar-turu').value = 'none'; $('risk-zarar-deger').value = ''; $('risk-dusus').value = '';
    $('risk-oynaklik').value = '';
    syncStopField();
    apply(); // G-1172: yalnız alanları boşaltıp bırakmaz; "Tamam"a basılmasa kurallar kalıyordu
  });
}
