// Göstergelerden koşul kuran form (G-129; ortak parça G-1642): strateji panelindeki "Kural kurucu" penceresi ve
// Strateji atölyesindeki "Kalıplarla backtest" aynı satırları kullanır. Form kuralları okur; kodu sunucu üretir
// (POST /api/strategy/rules-code). Basit hâlde (G-1644) satır yalındır: gösterge, ana ayarı, büyüktür/küçüktür ve
// sayı ya da başka gösterge; ayrı çıkış yoktur (`exit: null`). Kullanıcının kendi göstergeleri (`ozel:<dosya>`, G-1641) listenin başındadır.

import { fetchIndicatorData } from './api.js';
import { $, element } from './dom.js';
import { INDICATOR_GROUPS, reloadIndicatorDefs } from './indicator-panel.js';
import { CHART_ONLY_INDICATORS, outputLabel, paramLabel } from './indicators.js';
import { searchable, singleBox } from './select-search.js';
import { state } from './state.js';
import { SOURCE_TIMEFRAMES } from './timeframes.js';

const OPERATORS = [
  ['crosses_above', 'yukarı keser'],
  ['crosses_below', 'aşağı keser'],
  ['>', 'büyüktür'],
  ['<', 'küçüktür'],
];
const SIMPLE_OPERATORS = new Set(['>', '<']);
const NUMBER = '__sayi__';
const MAX_ROWS = 8; // sunucudaki sınır (builder_api.MAX_RULES)
const MAX_LAG = 250; // sunucudaki sınır (rule_code.MAX_LAG)
const RSI = { name: 'rsi', params: { window: 14 } };
// Yeni koşulun örneği: RSI(14) 30'un altında (giriş) / 70'in üstünde (çıkış); kullanıcı değiştirir.
const NEW_RULE = { giris: { left: RSI, op: '<', right: 30 }, cikis: { left: RSI, op: '>', right: 70 } };
const NEW_SIMPLE = { left: RSI, op: '>', right: 50 };
const OPPOSITE = { '>': '<', '<': '>', crosses_above: 'crosses_below', crosses_below: 'crosses_above' };
const WITH_ENTRY = 'giris'; // çıkış bağlacı kutusunda "giriş koşulu bozulunca": ayrı çıkış koşulu yok

// --- Seçilebilen seriler ---------------------------------------------------------

const CLOSE = { value: 'close', label: 'Kapanış', name: 'close', column: null, params: {}, display: 'fiyat', levels: [] };
const catalog = { defs: null, groups: [], byValue: new Map() };

function seriesOf(indicator) {
  const common = { name: indicator.name, params: indicator.params ?? {}, display: indicator.display, levels: indicator.levels ?? [] };
  // Kendi göstergesinin çıktıları kod çalışmadan bilinmez: tek satırdır, çıktısı seçilince sorulur.
  if (indicator.custom) return [{ ...common, value: indicator.name, label: `★ ${indicator.title}`, column: null, custom: true }];
  const many = indicator.outputs.length > 1;
  return indicator.outputs.map((output) => ({
    ...common,
    value: `${indicator.name}:${output}`,
    label: many ? `${indicator.title} · ${outputLabel(output, indicator.name)}` : indicator.title,
    column: many ? output : null,
  }));
}

/** Kapanış ve her göstergenin her çıktısı (ör. "MACD · signal"), gösterge menüsündeki gruplarla. */
function readCatalog() {
  if (catalog.defs === state.indicatorDefs) return;
  const all = [...state.indicatorDefs.values()].filter((d) => !CHART_ONLY_INDICATORS.has(d.name)); // G-1030: testte yasak
  const placed = new Set(INDICATOR_GROUPS.flatMap(([, names]) => names));
  const groups = [
    ['Kendi göstergelerim', all.filter((d) => d.custom)],
    ...INDICATOR_GROUPS.map(([title, names]) => [title, names.map((name) => all.find((d) => d.name === name)).filter(Boolean)]),
    ['Diğer', all.filter((d) => !d.custom && !placed.has(d.name))],
  ];
  catalog.defs = state.indicatorDefs;
  catalog.groups = groups.map(([title, defs]) => [title, defs.flatMap(seriesOf)]).filter(([, items]) => items.length);
  catalog.byValue = new Map([CLOSE, ...catalog.groups.flatMap(([, items]) => items)].map((item) => [item.value, item]));
}

/** Gösterge listesi hazır olunca döner; okunamazsa hata. */
export async function loadRuleSeries() {
  if (!state.indicatorDefs.size) await reloadIndicatorDefs();
  if (!state.indicatorDefs.size) throw new Error('Göstergeler okunamadı: sunucuya ulaşılamadı.');
  readCatalog();
}

function findSeries(part) {
  // Sütunu verilmeyen çok çıktılı gösterge ilk çıktısıyla seçilir (sunucudaki kural da böyle).
  const own = [...catalog.byValue.values()].filter((item) => item.name === part.name);
  return own.find((item) => item.custom || item.column === (part.column ?? null)) ?? own[0];
}

function fillSeries(select) {
  const option = (item) => {
    const node = new Option(item.label, item.value);
    if (item.custom) node.translate = false;
    return node;
  };
  select.replaceChildren(option(CLOSE), ...catalog.groups.map(([title, items]) => {
    const group = element('optgroup');
    group.label = title;
    group.append(...items.map(option));
    return group;
  }));
}

let outputs = new Map(); // kendi göstergesi → çıktı adları (bir kez çalıştırılıp öğrenilir)

function outputsOf(name) {
  if (!outputs.has(name)) {
    const names = fetchIndicatorData(name, state.symbol, '1d').then((data) => data.outputs);
    outputs.set(name, names);
    names.catch(() => outputs.delete(name)); // geçici hata saklanmaz
  }
  return outputs.get(name);
}

// --- Seri seçici -------------------------------------------------------------------

function numberField(text, value, { min, max, step }) {
  const box = element('label', 'param', text);
  const input = element('input', 'kucuk-kontrol sayi');
  Object.assign(input, { type: 'number', step: String(step), value: String(value) });
  if (min !== undefined) input.min = String(min);
  if (max !== undefined) input.max = String(max);
  box.append(input);
  return [box, input];
}

/** Seri seçici: arama kutusu ve gruplu liste + göstergenin ayarları + kaç mum önceki değer. read() → sunucudaki seri.
 * `simple`: tek kutuda aranan liste ve göstergenin ilk ayarı; öteki ayarlar düğmeyle açılır. */
function seriesPicker(initial, label, simple) {
  const wrap = element('span', 'seri-secici');
  const select = element('select', 'kucuk-kontrol seri');
  select.setAttribute('aria-label', label);
  // 08.12 çoklu zaman dilimi: seri haftalık/aylık mumlardan da alınabilir (ör. "haftalık kapanış > haftalık SMA").
  const timeframe = element('select', 'kucuk-kontrol zaman-dilimi');
  timeframe.setAttribute('aria-label', `${label} zaman dilimi`);
  timeframe.title = 'Haftalık/aylık değer, hafta (ay) bittikten sonraki ilk günden itibaren kullanılır.';
  timeframe.append(...SOURCE_TIMEFRAMES.map((item) => new Option(item.code ? item.label : 'Grafik', item.code)));
  timeframe.value = initial.timeframe ?? '';
  const output = element('select', 'kucuk-kontrol cikti');
  output.setAttribute('aria-label', `${label} çıktısı`);
  output.translate = false;
  const params = element('span', 'parametreler');
  const [lagBox, lag] = numberField('Kaç mum önce', initial.lag ?? 0, { min: 0, max: MAX_LAG, step: 1 }); // G-1640
  lagBox.title = '0: o günün değeri. 1: önceki mumun değeri. Göstergeyi kendi eski değeriyle karşılaştırmak ya da bugünü saymayan kanal için.';
  lag.classList.add('gecikme');
  const more = element('button', 'dugme kucuk-dugme', 'Diğer ayarlar');
  more.type = 'button';
  more.hidden = true;
  let column = initial.column ?? null; // kendi göstergesinin çıktısı

  const current = () => catalog.byValue.get(select.value);
  const showLimits = () => {
    // Haftalık/aylık değerde "kaç mum önce" yok; kendi göstergesi yalnız grafiğin mumlarında hesaplanır.
    if (current()?.custom) timeframe.value = '';
    timeframe.disabled = Boolean(current()?.custom);
    timeframe.hidden = simple;
    lagBox.hidden = simple || Boolean(timeframe.value);
  };
  const showOutputs = async () => {
    const item = current();
    output.hidden = true;
    if (!item?.custom) return;
    const names = await outputsOf(item.name).catch(() => null);
    if (current() !== item || !names) return; // okunamadı: seçim olduğu gibi kalır
    if (!names.includes(column)) column = null; // gösterge değişmiş, o çıktı artık yok: ilk çıktısı
    if (names.length < 2) return;
    output.replaceChildren(...names.map((name) => new Option(name, name)));
    if (column) output.value = column;
    column = output.value;
    output.hidden = false;
  };
  const showParams = (values = {}) => {
    params.replaceChildren(...Object.entries(current()?.params ?? {}).map(([key, spec]) => {
      const step = spec.step ?? (spec.type === 'int' ? 1 : 0.1);
      const [box, input] = numberField(paramLabel(key, current().name), values[key] ?? spec.default, { ...spec, step }); // "window" değil "Uzunluk" (08.12)
      input.dataset.param = key;
      input.dataset.tip = spec.type;
      return box;
    }));
    const rest = simple ? [...params.children].slice(1) : [];
    const changed = Object.entries(current()?.params ?? {}).slice(1).some(([key, spec]) => (values[key] ?? spec.default) !== spec.default);
    for (const box of rest) box.hidden = !changed; // değiştirilmiş ayar gizli kalmaz
    more.hidden = !rest.length || changed;
  };
  const choose = (part) => {
    fillSeries(select);
    const item = findSeries(part);
    if (item) select.value = item.value;
    else { // silinmiş gösterge: sessizce başkasıyla değişmez, test edilirken sorulur
      select.append(new Option(`${part.name} (silinmiş)`, part.name));
      select.value = part.name;
    }
    showParams(part.params);
    showLimits();
    showOutputs();
  };
  const readParams = (strict) => Object.fromEntries([...params.querySelectorAll('input[data-param]')].map((input) => {
    const number = Number(input.value);
    if (strict && (input.value.trim() === '' || !Number.isFinite(number))) {
      throw new Error(`${current().label}: "${paramLabel(input.dataset.param, current().name)}" sayı olmalı.`);
    }
    return [input.dataset.param, input.dataset.tip === 'int' ? Math.round(number) : number];
  }));

  wrap.append(timeframe, select, output, params, more, lagBox);
  choose(initial);
  (simple ? singleBox : searchable)(select);
  more.addEventListener('click', () => {
    for (const box of params.children) box.hidden = false;
    more.hidden = true;
  });
  select.addEventListener('change', () => { column = null; showParams(); showLimits(); showOutputs(); });
  output.addEventListener('change', () => { column = output.value; });
  timeframe.addEventListener('change', showLimits);
  return {
    node: wrap,
    select,
    current,
    choose,
    isPlainClose: () => select.value === 'close' && !timeframe.value && !Number(lag.value),
    refresh: () => choose({ name: current()?.name ?? select.value, column: current()?.custom ? column : current()?.column, params: readParams(false) }),
    read() {
      const item = current();
      if (!item) throw new Error(`Gösterge silinmiş: ${select.value}. Listeden başka bir gösterge seç.`);
      const back = lagBox.hidden ? 0 : Number(lag.value);
      if (!Number.isInteger(back) || back < 0 || back > MAX_LAG) throw new Error(`"Kaç mum önce" 0 ile ${MAX_LAG} arasında tam sayı olmalı.`);
      return {
        name: item.name, params: readParams(true), column: item.custom ? column : item.column, lag: back,
        ...(timeframe.value ? { timeframe: timeframe.value } : {}),
      };
    },
  };
}

// --- Koşul satırı --------------------------------------------------------------------

/** Bir koşul satırı: sol seri, işlem, sağ taraf (sayı ya da seri), sil düğmesi. */
function ruleRow(initial, container, showError, simple) {
  const row = element('div', 'kural-satiri');
  const left = seriesPicker(initial.left, simple ? 'Gösterge' : 'Sol taraf', simple);
  const op = element('select', 'kucuk-kontrol islem');
  op.setAttribute('aria-label', 'Karşılaştırma');
  op.append(...OPERATORS.filter(([value]) => !simple || SIMPLE_OPERATORS.has(value)).map(([value, text]) => new Option(text, value)));
  op.value = initial.op;
  const kind = element('select', 'kucuk-kontrol sag-tur');
  kind.setAttribute('aria-label', 'Sağ taraf türü');
  kind.append(new Option('bir sayıyla', NUMBER), new Option('başka göstergeyle', 'seri'));
  const numeric = typeof initial.right === 'number';
  kind.value = numeric ? NUMBER : 'seri';
  const threshold = element('input', 'kucuk-kontrol esik');
  threshold.type = 'number';
  threshold.step = 'any';
  threshold.setAttribute('aria-label', 'Eşik');
  threshold.value = numeric ? String(initial.right) : '50';
  const right = seriesPicker(numeric ? { name: 'close' } : initial.right, simple ? 'Karşılaştırılan gösterge' : 'Sağ taraf', simple);
  const showRight = () => {
    threshold.hidden = kind.value !== NUMBER;
    right.node.hidden = kind.value === NUMBER;
  };
  kind.addEventListener('change', showRight);
  showRight();
  // Sol gösterge değişince eşik onun ölçeğine uyar: seviyesi olan (RSI 30/70) seviyesiyle, olmayan 0 ile başlar;
  // fiyat ölçekli gösterge (ortalama, bant) sayıyla değil kapanışla, kapanış da bir ortalamayla karşılaştırılır.
  left.select.addEventListener('change', () => {
    const item = left.current();
    const onPrice = item.display === 'fiyat';
    if (kind.value === NUMBER && onPrice) {
      kind.value = 'seri';
      if (right.current()?.display !== 'fiyat' || (item.name === 'close') === (right.current().name === 'close')) {
        right.choose(item.name === 'close' ? { name: 'sma', params: { window: 50 } } : { name: 'close' });
      }
      showRight();
    } else if (kind.value !== NUMBER && left.isPlainClose() && right.isPlainClose()) {
      right.choose({ name: 'sma', params: { window: 50 } }); // kapanış kendisiyle karşılaştırılmaz
    } else if (kind.value === NUMBER || (!onPrice && right.current()?.display === 'fiyat')) {
      kind.value = NUMBER;
      const below = op.value === '<' || op.value === 'crosses_below';
      threshold.value = String((below ? item.levels[0] : item.levels.at(-1)) ?? 0);
      if (!item.levels.length && op.value === '<') op.value = '>'; // formasyon ve kırılım: 0'dan büyükse görüldü
      showRight();
    }
  });
  const remove = element('button', 'dugme kucuk-dugme kural-sil', '✕');
  remove.type = 'button';
  remove.title = 'Koşulu sil';
  remove.setAttribute('aria-label', 'Koşulu sil');
  remove.addEventListener('click', () => {
    if (container.children.length > 1) row.remove();
    else showError(simple ? 'En az bir koşul olmalı.' : 'Girişte ve çıkışta en az bir koşul olmalı.');
  });
  row.append(left.node, op, kind, threshold, right.node, remove);
  row.refresh = () => { left.refresh(); right.refresh(); };
  row.read = () => {
    let value;
    if (kind.value === NUMBER) {
      value = Number(threshold.value);
      if (threshold.value.trim() === '' || !Number.isFinite(value)) throw new Error('Eşik bir sayı olmalı.');
    } else {
      value = right.read();
    }
    return { left: left.read(), op: op.value, right: value };
  };
  return row;
}

/** Kural basit forma anlamı değişmeden sığar mı: ayrı çıkış yok, hepsi "ve", yalnız büyüktür/küçüktür, günlük ve o günkü değer. */
export function isSimple({ entry, exit, entry_join: join = 've' }) {
  const today = (part) => typeof part === 'number' || (!part.lag && !part.timeframe);
  return !exit && (join === 've' || entry.length === 1)
    && entry.every((rule) => SIMPLE_OPERATORS.has(rule.op) && today(rule.left) && today(rule.right));
}

// --- Form ------------------------------------------------------------------------------

/** `<önek>-adi`, `-yon`, `-giris-bag`, `-giris-satirlari`, `-giris-ekle` (çıkışta aynısı) ve `-hata` kutularından form. */
export function createRuleForm(prefix) {
  const node = (name) => $(`${prefix}-${name}`);
  const showError = (text) => { node('hata').textContent = text; };
  const rows = (group) => [...node(`${group}-satirlari`).children];
  let simple = false; // G-1644: tek koşul listesi; ayrı çıkış yok
  const ownExit = () => !simple && node('cikis-bag').value !== WITH_ENTRY;

  function add(group, rule) {
    const container = node(`${group}-satirlari`);
    if (container.children.length >= MAX_ROWS) {
      showError(simple ? `En çok ${MAX_ROWS} koşul olabilir.` : `Girişte ve çıkışta en çok ${MAX_ROWS} koşul olabilir.`);
      return;
    }
    container.append(ruleRow(rule, container, showError, simple));
  }

  /** Ayrı çıkış yoksa ("giriş koşulu bozulunca") çıkış satırları görünmez; ilk açılışta girişin tersiyle başlar. */
  function showExit() {
    node('cikis-satirlari').hidden = !ownExit();
    node('cikis-ekle').hidden = !ownExit();
    if (!ownExit() || rows('cikis').length) return;
    try {
      for (const rule of rows('giris').map((row) => row.read())) add('cikis', { ...rule, op: OPPOSITE[rule.op] });
    } catch { // girişte yarım kalmış sayı var
      if (!rows('cikis').length) add('cikis', NEW_RULE.cikis);
    }
  }

  /** Kuralları forma yazar (`rules-code` isteğiyle aynı biçim); verilmeyen alan varsayılanına döner. */
  function fill({ name, direction = 'uzun', entry_join: entryJoin = 've', exit_join: exitJoin = 'veya', entry, exit }, asSimple = false) {
    showError('');
    simple = asSimple;
    node('adi').value = name;
    node('yon').value = direction;
    node('giris-bag').value = entryJoin;
    node('cikis-bag').value = exit ? exitJoin : WITH_ENTRY;
    for (const [group, rules] of [['giris', entry], ['cikis', exit ?? []]]) {
      node(`${group}-satirlari`).replaceChildren();
      for (const rule of rules) add(group, rule);
    }
    showExit();
  }

  function read() {
    return {
      name: node('adi').value.trim() || 'Kural stratejisi',
      direction: node('yon').value,
      entry_join: simple ? 've' : node('giris-bag').value,
      ...(ownExit() && { exit_join: node('cikis-bag').value }),
      entry: rows('giris').map((row) => row.read()),
      exit: ownExit() ? rows('cikis').map((row) => row.read()) : null,
    };
  }

  function setup() {
    for (const group of ['giris', 'cikis']) {
      node(`${group}-ekle`).addEventListener('click', () => { showError(''); add(group, simple ? NEW_SIMPLE : NEW_RULE[group]); });
    }
    node('cikis-bag').addEventListener('change', showExit);
    // Kendi göstergesi kaydedildi ya da silindi: açık satırların listeleri yenilenir, seçimler kalır.
    document.addEventListener('vela:gosterge-listesi', () => {
      outputs = new Map();
      readCatalog();
      for (const row of [...rows('giris'), ...rows('cikis')]) row.refresh();
    });
  }

  return { setup, fill, read, showError, isEmpty: () => !rows('giris').length };
}
