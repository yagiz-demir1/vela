// Nedensellik (G-1791): bir bloğun türü, başlığı ve kaynağının yazısı. Sayılar `/api/causality/{sembol}`den gelir.
// Başlık yalnız ölçülen nedeni ya da aynı gün açıklanan şirket haberini söyler; "neden oldu" yazılmaz.

import { decimal, isMissing } from './format.js';
import { languageChoice, t } from './i18n.js';

export const CAUSES = ['market', 'rate', 'oil', 'gold', 'currency'];

// Süzgeçteki türler: önce şirketin kendisinden, sonra dışarıdan gelenler. "world" ayrıca sayılır: aynı günlerdeki olay.
const TYPES = {
  earnings: ['company', 'Bilanço'], filing: ['company', 'Şirket duyurusu'], news: ['company', 'Haber'], unknown: ['company', 'Nedeni belirsiz'],
  sector: ['outside', 'Sektörün kendisi'], against: ['outside', 'Sektörden ayrıştı'], market: ['outside', 'Borsa'], rate: ['outside', 'ABD faizi'], oil: ['outside', 'Petrol'],
  gold: ['outside', 'Altın'], currency: ['outside', 'Kur'], world: ['same', 'Olay ve seçim'],
};

export const groupOf = (type) => TYPES[type][0];
export const typeName = (type, { sector }) => (type === 'against' && !sector ? 'Borsadan ayrıştı' : TYPES[type][1]);

// SEC 8-K maddelerinin kısa adı (madde listesi: `causal/block_sources.py`).
const ITEMS = {
  1.01: 'Önemli sözleşme', 1.02: 'Önemli sözleşmenin sonu', 1.03: 'İflas ya da kayyum', 1.05: 'Siber olay', 2.01: 'Satın alma ya da satış',
  2.02: 'Bilanço', 2.04: 'Borcun erken istenmesi', 2.05: 'Yeniden yapılanma', 2.06: 'Değer düşüklüğü', 3.01: 'Borsa kotu bildirimi',
  4.02: 'Eski mali tablolar geçersiz', 5.01: 'Kontrol değişikliği', 5.02: 'Yönetici değişikliği', 7.01: 'Yatırımcı açıklaması', 8.01: 'Şirket duyurusu',
};
const ON_CHART = new Set(['1.03', '1.05', '2.01', '4.02', '5.01', '5.02']); // grafikte adı yazılan şirket olayları
const BANKS = { fed_faiz: 'Fed', tcmb_faiz: 'TCMB', ecb_faiz: 'ECB', boe_faiz: 'İngiltere', boj_faiz: 'Japonya' };
const FILED_WITH = { us: 'SEC', tr: 'KAP', uk: 'NSM' };

const MOVED = {
  market: ['Borsa yükseldi', 'Borsa düştü'], rate: ['ABD faizi yükseldi', 'ABD faizi düştü'], oil: ['Petrol yükseldi', 'Petrol düştü'],
  gold: ['Altın yükseldi', 'Altın düştü'],
};
// Kur serisi (Yahoo) ülkeye göre değişir: dolar endeksi, dolar/TL, euro/dolar, sterlin/dolar, dolar/yen.
const CURRENCY = {
  us: ['Dolardan', 'Dolar güçlendi', 'Dolar zayıfladı'], tr: ['Dolar/TL’den', 'Dolar/TL yükseldi', 'Dolar/TL düştü'],
  de: ['Eurodan', 'Euro güçlendi', 'Euro zayıfladı'], uk: ['Sterlinden', 'Sterlin güçlendi', 'Sterlin zayıfladı'],
  jp: ['Yenden', 'Yen zayıfladı', 'Yen güçlendi'],
};
const PARTS = { market: 'Borsadan', rate: 'Faizden', oil: 'Petrolden', gold: 'Altından', other: 'Diğer nedenler', rest: 'Sektörün kendisi', own: 'Şirkete özel' };

export const partName = (name, country) => (name === 'currency' ? CURRENCY[country][0] : PARTS[name]);

/** Blok sektöre göre ölçüldüyse sektör; o gün sektör ortalaması yoksa sunucu borsaya göre ölçer: null. */
export const measuredBy = (block, { sector }) => (block.by_sector === false ? null : sector);

const outside = (block) => [...CAUSES, 'rest'].reduce((sum, name) => sum + block.shares[name], 0);

/** Şirkete özel bloğun türünü veren kaynak: şirketin kendi haberi (bilanço, bildirim, haber); kaynaklar önem sırasındadır. */
const companyNews = (block) => block.sources.find(({ kind }) => ['earnings', 'filing', 'news'].includes(kind));

export function typeOf(block, answer) {
  if (block.kind === 'against') return 'against';
  if (block.kind !== 'company') return block.cause ?? (measuredBy(block, answer) ? 'sector' : 'market');
  const found = companyNews(block);
  return found?.code === '2.02' ? 'earnings' : found?.kind ?? 'unknown';
}

export function titleOf(block, answer) {
  const { kind, cause, shares } = block;
  const { country } = answer;
  const sector = measuredBy(block, answer);
  if (kind === 'company') {
    const type = typeOf(block, answer);
    if (type === 'filing') return ITEMS[companyNews(block).code] ?? 'Şirket duyurusu';
    return type === 'earnings' ? 'Bilanço' : shares.own > 0 ? 'Şirkete özel yükseliş' : 'Şirkete özel düşüş';
  }
  if (kind === 'against') {
    if (sector) return shares.own > 0 ? 'Sektörden güçlü kaldı' : 'Sektörün gerisinde kaldı';
    return shares.own > 0 ? 'Borsadan güçlü kaldı' : 'Borsanın gerisinde kaldı';
  }
  const down = (cause ? block.cause_move : outside(block)) < 0 ? 1 : 0;
  if (cause === 'currency') return CURRENCY[country][1 + down];
  if (cause || !sector) return MOVED[cause ?? 'market'][down];
  return `${sector.name} sektörü ${down ? 'düştü' : 'yükseldi'}`;
}

const hasWorld = (block) => block.sources.some(({ kind }) => kind === 'world');

/** Süzgeç: `type` yoksa hepsi. */
export const matches = (block, type, answer) => !type || (type === 'world' ? hasWorld(block) : typeOf(block, answer) === type);

/** Tür → {count, median}: median = hareketin büyüklüğü (yön yok). Bloğu olmayan tür yoktur. */
export function counts(blocks, answer) {
  const found = new Map();
  for (const type of Object.keys(TYPES)) {
    const sizes = blocks.filter((block) => matches(block, type, answer)).map((block) => Math.abs(block.move)).sort((a, b) => a - b);
    const middle = sizes.length >> 1;
    if (sizes.length) found.set(type, { count: sizes.length, median: sizes.length % 2 ? sizes[middle] : (sizes[middle - 1] + sizes[middle]) / 2 });
  }
  return found;
}

const rateText = ({ bank, points }) => `${BANKS[bank]} faizi ${points > 0 ? '+' : ''}${points} baz puan`;
const recordTitle = (id, records) => records.get(id)?.title[languageChoice()];

function siteName(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return '';
  }
}

/** Kaynağın yazısı. `own`: metin kaynağın ya da kaydın kendi sözüdür, sözlükten geçmez. `title`: bloğun başlığı, tekrar yazılmaz. */
export function sourceText(source, { country }, records, title) {
  const said = (text, by = '', own = false) => ({ text, own, by });
  if (source.kind === 'earnings') {
    const known = !isMissing(source.eps_actual) && !isMissing(source.eps_estimate);
    return said(known ? `Hisse başı kâr ${decimal(source.eps_actual)}, beklenti ${decimal(source.eps_estimate)}` : 'Bilanço günü');
  }
  if (source.kind === 'filing') {
    const by = FILED_WITH[country] ?? '';
    const name = ITEMS[source.code];
    return name ? said(name === title ? 'Resmî bildirim' : name, by) : said(source.title, by, true);
  }
  if (source.kind === 'rate') return said(rateText(source));
  if (source.kind === 'world') return said(recordTitle(source.id, records) ?? 'Dünya olayı', '', Boolean(recordTitle(source.id, records)));
  return said(source.title, siteName(source.url), true);
}

const WIDE = { market: ['Borsa geneli yükseliş', 'Borsa geneli düşüş'], sector: ['Sektör geneli yükseliş', 'Sektör geneli düşüş'] };

/** Etkiler'deki olayın adı, sayfanın dilinde: basının başlığı, elle yazılan ad ya da şirketin bilançosu ve bildirimi. */
export function eventTitle({ kind, code, title, layer, up, eps_actual: actual, eps_estimate: estimate }) {
  if (kind === 'unknown') return t(layer === 'company' ? 'Şirkete özel sebep bulunamadı' : 'Sebep bulunamadı');
  if (kind === 'wide') return t(WIDE[layer][up ? 0 : 1]);
  if (kind === 'earnings') {
    if (isMissing(actual) || isMissing(estimate) || actual === estimate) return t('Bilanço açıklandı');
    return t(actual > estimate ? 'Bilanço beklentiyi aştı' : 'Bilanço beklentinin altında');
  }
  if (code === '2.02') return t('Ara rakamlar açıklandı'); // bilançonun kendisi `earnings`tir
  if (code) return t(ITEMS[code] ?? 'Şirket duyurusu');
  return typeof title === 'object' ? title[languageChoice()] : title;
}

/** Kartın son satırı: ilk kaynak ve kaç tane daha olduğu; kaynak yoksa null. */
export function sourceLine(block, answer, records) {
  const [first, ...others] = block.sources;
  return first ? { ...sourceText(first, answer, records, titleOf(block, answer)), more: others.length } : null;
}

/** Grafikte noktanın yanına yazılan ad ve önceliği; yalnız herkesin tanıyacağı olaylar. Yoksa null: yalnız nokta. */
export function chartLabel(block, records) {
  const filing = block.sources.find(({ kind, code }) => kind === 'filing' && ON_CHART.has(code));
  if (filing) return { text: ITEMS[filing.code], own: false, rank: 5 };
  const world = block.sources.find(({ kind }) => kind === 'world');
  const title = world && recordTitle(world.id, records);
  if (title) return { text: title, own: true, rank: records.get(world.id).kind === 'election' ? 4.5 : 4 };
  const rate = block.sources.find(({ kind }) => kind === 'rate');
  if (rate) return { text: rateText(rate), own: false, rank: 3 };
  const report = block.sources.some(({ kind, code }) => kind === 'earnings' || code === '2.02');
  return report ? { text: 'Bilanço', own: false, rank: 2 } : null;
}
