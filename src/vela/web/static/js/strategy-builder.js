// Hazır stratejiler ve kural kurucu (G-129): ikisi de editöre Python kodu yazar; kod sonra her kod gibi
// test edilir (Test et, Toplu test; parametreleri atölyedeki Parametre aramada). Kural kurucu kodu sunucuda üretir (POST /api/strategy/rules-code).
// G-200: hazır stratejiler türe göre gruplanır; seçilince editörün üstünde parametre formu açılır. Formdaki sayılar
// sunucuda koda yazılır (POST /api/strategy/template-code): kullanıcı kod yazmadan sayıları değiştirip test eder.

import { fetchIndicators, fetchStrategyTemplates, postRulesCode, postTemplateCode } from './api.js';
import { $, element } from './dom.js';
import { SOURCE_TIMEFRAMES } from './timeframes.js';
import { paramLabel, outputLabel, CHART_ONLY_INDICATORS } from './indicators.js';
import { localCode } from './code-notes.js';

const OPERATORS = [
  ['crosses_above', 'yukarı keser'],
  ['crosses_below', 'aşağı keser'],
  ['>', 'büyüktür'],
  ['<', 'küçüktür'],
];
// Açılıştaki örnek: SMA(20) SMA(50)'yi yukarı keserse al, aşağı keserse sat.
const DEFAULT_ENTRY = { left: { name: 'sma', params: { window: 20 } }, op: 'crosses_above', right: { name: 'sma', params: { window: 50 } } };
const DEFAULT_EXIT = { left: { name: 'sma', params: { window: 20 } }, op: 'crosses_below', right: { name: 'sma', params: { window: 50 } } };
const NUMBER = '__sayi__';

const builder = { writeCode: () => {}, runTest: () => {}, templates: null, series: null, current: null };

// --- Hazır stratejiler -----------------------------------------------------------

function closeTemplateMenu() {
  $('hazir-menusu').style.display = 'none';
  $('hazir-stratejiler').setAttribute('aria-expanded', 'false');
}

async function toggleTemplateMenu(event) {
  event.stopPropagation();
  const menu = $('hazir-menusu');
  if (menu.style.display === 'block') {
    closeTemplateMenu();
    return;
  }
  if (!builder.templates) {
    try {
      builder.templates = await fetchStrategyTemplates();
    } catch (error) {
      menu.replaceChildren(element('p', 'pencere-hata', `Hazır stratejiler okunamadı: ${error.message}`));
      menu.style.display = 'block';
      return;
    }
    menu.replaceChildren(...templateMenuItems(builder.templates));
  }
  menu.style.display = 'block';
  placeMenu(menu, $('hazir-stratejiler'));
  $('hazir-stratejiler').setAttribute('aria-expanded', 'true');
}

/** Menü öğeleri: grup başlığı, altında o gruptaki şablonlar (sunucudaki sırayla). */
function templateMenuItems(templates) {
  const groups = [];
  for (const item of templates) {
    let group = groups.find((g) => g.name === item.group);
    if (!group) groups.push(group = { name: item.group, items: [] });
    group.items.push(item);
  }
  return groups.flatMap((group) => [
    element('div', 'menu-grup-basligi', group.name),
    ...group.items.map((item) => {
      const button = element('button');
      button.type = 'button';
      button.setAttribute('role', 'menuitem');
      button.dataset.hazir = item.key;
      button.append(element('span', '', item.title), element('span', 'menu-aciklama', item.description));
      button.addEventListener('click', () => {
        closeTemplateMenu();
        builder.writeCode(localCode(item.code), `"${item.title}" editöre yazıldı. Sayıları üstteki formdan değiştirebilir, "Test et"e basabilirsin.`);
        openTemplateForm(item);
      });
      return button;
    }),
  ]);
}

// --- Parametre formu (G-200) -------------------------------------------------------

function openTemplateForm(item) {
  builder.current = item;
  $('sablon-basligi').textContent = item.title;
  $('sablon-aciklama').textContent = item.how;
  $('sablon-zayif').textContent = `Zayıf yanı: ${item.weak}`;
  $('sablon-hata').textContent = '';
  $('sablon-parametreleri').replaceChildren(...item.params.map((param) => {
    const label = element('label', 'alan-etiketi', param.label);
    const input = element('input', 'kucuk-kontrol sayi');
    input.type = 'number';
    input.dataset.param = param.key;
    input.min = String(param.min);
    input.max = String(param.max);
    input.step = Number.isInteger(param.default) ? '1' : 'any';
    input.value = String(param.default);
    input.setAttribute('aria-label', param.label);
    label.append(input);
    return label;
  }));
  $('sablon-formu').hidden = false;
}

function closeTemplateForm() {
  $('sablon-formu').hidden = true;
  builder.current = null;
}

/** Formdaki sayıları koda yazar; hata olursa formda gösterir ve false döndürür. */
async function applyTemplateForm(thenTest) {
  const item = builder.current;
  if (!item) return false;
  const error = $('sablon-hata');
  error.textContent = '';
  const params = {};
  for (const input of $('sablon-parametreleri').querySelectorAll('input[data-param]')) {
    const number = Number(input.value);
    const spec = item.params.find((p) => p.key === input.dataset.param);
    const label = spec?.label ?? input.dataset.param;
    // Sınırlar sunucuda da denetlenir; burada sormadan önce Türkçe mesajla durdurulur.
    let problem = '';
    if (input.value.trim() === '' || !Number.isFinite(number)) problem = `"${label}" sayı olmalı.`;
    else if (spec && number < spec.min) problem = `"${label}" en az ${spec.min} olmalı.`;
    else if (spec && number > spec.max) problem = `"${label}" en çok ${spec.max} olmalı.`;
    if (problem) {
      error.textContent = problem;
      input.focus();
      return false;
    }
    params[input.dataset.param] = number;
  }
  try {
    const { code } = await postTemplateCode(item.key, params);
    builder.writeCode(localCode(code), `"${item.title}" yeni sayılarla editöre yazıldı.`);
  } catch (failure) {
    error.textContent = failure.message;
    return false;
  }
  if (thenTest) builder.runTest();
  return true;
}

/** Menü sabit konumda açılır: alt panel taşanı kestiği için altta yer yoksa düğmenin üstüne açılır. */
function placeMenu(menu, button) {
  const box = button.getBoundingClientRect();
  menu.style.position = 'fixed';
  menu.style.left = `${box.left}px`;
  const below = window.innerHeight - box.bottom - 8;
  if (menu.offsetHeight <= below) {
    menu.style.top = `${box.bottom + 4}px`;
    menu.style.bottom = 'auto';
  } else {
    menu.style.top = 'auto';
    menu.style.bottom = `${window.innerHeight - box.top + 4}px`;
  }
}

// --- Kural kurucu ----------------------------------------------------------------

/** Seçilebilen seriler: kapanış ve her göstergenin her çıktısı (ör. "MACD · signal"). */
async function loadSeries() {
  if (builder.series) return builder.series;
  const indicators = await fetchIndicators();
  const series = [{ value: 'close', label: 'Kapanış', name: 'close', column: null, params: {} }];
  for (const indicator of indicators) {
    if (CHART_ONLY_INDICATORS.has(indicator.name)) continue; // G-1030: strateji testinde yasak
    for (const output of indicator.outputs) {
      const many = indicator.outputs.length > 1;
      series.push({
        value: `${indicator.name}:${output}`,
        label: many ? `${indicator.title} · ${outputLabel(output, indicator.name)}` : indicator.title,
        name: indicator.name,
        column: many ? output : null,
        params: indicator.params ?? {},
      });
    }
  }
  builder.series = series;
  return series;
}

function seriesValue(part) {
  // Sütunu verilmeyen çok çıktılı gösterge ilk çıktısıyla seçilir (sunucudaki kural da böyle).
  const exact = builder.series.find((s) => s.name === part.name && s.column === (part.column ?? null));
  return exact?.value ?? builder.series.find((s) => s.name === part.name)?.value ?? 'close';
}

/** Seri seçici: açılır liste + seçilen göstergenin parametre kutuları. read() → {name, params, column}. */
function seriesPicker(initial, label) {
  const wrap = element('span', 'seri-secici');
  const select = element('select', 'kucuk-kontrol seri');
  select.setAttribute('aria-label', label);
  select.append(...builder.series.map((item) => new Option(item.label, item.value)));
  select.value = seriesValue(initial);
  // 08.12 çoklu zaman dilimi: seri haftalık/aylık mumlardan da alınabilir (ör. "haftalık kapanış > haftalık SMA").
  const timeframe = element('select', 'kucuk-kontrol zaman-dilimi');
  timeframe.setAttribute('aria-label', `${label} zaman dilimi`);
  timeframe.title = 'Haftalık/aylık değer, hafta (ay) bittikten sonraki ilk günden itibaren kullanılır.';
  timeframe.append(...SOURCE_TIMEFRAMES.map((item) => new Option(item.code ? item.label : 'Grafik', item.code)));
  timeframe.value = initial.timeframe ?? '';
  const params = element('span', 'parametreler');
  const renderParams = (values = {}) => {
    const item = builder.series.find((s) => s.value === select.value);
    params.replaceChildren(...Object.entries(item.params).map(([key, spec]) => {
      const box = element('label', 'param', paramLabel(key, item.name)); // "window" değil "Uzunluk" (08.12)
      const input = element('input', 'kucuk-kontrol sayi');
      input.type = 'number';
      input.dataset.param = key;
      input.dataset.tip = spec.type;
      if (spec.min !== undefined) input.min = String(spec.min);
      if (spec.max !== undefined) input.max = String(spec.max);
      input.step = String(spec.step ?? (spec.type === 'int' ? 1 : 0.1));
      input.value = String(values[key] ?? spec.default);
      box.append(input);
      return box;
    }));
  };
  renderParams(initial.params ?? {});
  select.addEventListener('change', () => renderParams());
  wrap.append(timeframe, select, params);
  return {
    node: wrap,
    read() {
      const item = builder.series.find((s) => s.value === select.value);
      const values = {};
      for (const input of params.querySelectorAll('input[data-param]')) {
        const number = Number(input.value);
        if (input.value.trim() === '' || !Number.isFinite(number)) throw new Error(`${item.label}: "${paramLabel(input.dataset.param, item.name)}" sayı olmalı.`);
        values[input.dataset.param] = input.dataset.tip === 'int' ? Math.round(number) : number;
      }
      return { name: item.name, params: values, column: item.column, ...(timeframe.value ? { timeframe: timeframe.value } : {}) };
    },
  };
}

/** Bir koşul satırı: sol seri, işlem, sağ taraf (sayı ya da seri), sil düğmesi. */
function ruleRow(initial, container) {
  const row = element('div', 'kural-satiri');
  const left = seriesPicker(initial.left, 'Sol taraf');
  const op = element('select', 'kucuk-kontrol islem');
  op.setAttribute('aria-label', 'Karşılaştırma');
  op.append(...OPERATORS.map(([value, text]) => new Option(text, value)));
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
  const right = seriesPicker(numeric ? { name: 'close' } : initial.right, 'Sağ taraf');
  const showRight = () => {
    threshold.hidden = kind.value !== NUMBER;
    right.node.hidden = kind.value === NUMBER;
  };
  kind.addEventListener('change', showRight);
  showRight();
  const remove = element('button', 'dugme kucuk-dugme kural-sil', '✕');
  remove.type = 'button';
  remove.title = 'Koşulu sil';
  remove.setAttribute('aria-label', 'Koşulu sil');
  remove.addEventListener('click', () => {
    if (container.children.length > 1) row.remove();
    else $('kural-hata').textContent = 'Girişte ve çıkışta en az bir koşul olmalı.';
  });
  row.append(left.node, op, kind, threshold, right.node, remove);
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

function addRule(group, initial) {
  const container = $(`kural-${group}-satirlari`);
  container.append(ruleRow(initial, container));
}

async function openRuleBuilder() {
  const dialog = $('kural-penceresi');
  $('kural-hata').textContent = '';
  try {
    await loadSeries();
  } catch (error) {
    builder.writeCode(null, `Göstergeler okunamadı: ${error.message}`);
    return;
  }
  if (!$('kural-giris-satirlari').children.length) addRule('giris', DEFAULT_ENTRY);
  if (!$('kural-cikis-satirlari').children.length) addRule('cikis', DEFAULT_EXIT);
  dialog.showModal();
}

function readRules() {
  const read = (group) => [...$(`kural-${group}-satirlari`).children].map((row) => row.read());
  return {
    name: $('kural-adi').value.trim() || 'Kural stratejisi',
    direction: $('kural-yon').value,
    entry_join: $('kural-giris-bag').value,
    exit_join: $('kural-cikis-bag').value,
    entry: read('giris'),
    exit: read('cikis'),
  };
}

async function submitRules(event) {
  event.preventDefault();
  const error = $('kural-hata');
  error.textContent = '';
  let body;
  try {
    body = readRules();
  } catch (problem) {
    error.textContent = problem.message;
    return;
  }
  const button = $('kural-tamam');
  button.disabled = true;
  try {
    const { code } = await postRulesCode(body);
    $('kural-penceresi').close();
    builder.writeCode(localCode(code), `"${body.name}" kurallardan koda çevrildi. Test etmek için "Test et"e bas.`);
  } catch (problem) {
    error.textContent = problem.message;
  } finally {
    button.disabled = false;
  }
}

/** writeCode(kod, mesaj): editöre yazar ve Kod sekmesini açar; kod null ise sadece mesaj (hata) gösterilir.
 * runTest(): "Test et" düğmesinin yaptığını yapar (parametre formundaki "Uygula ve test et" için). */
export function setupStrategyBuilder({ writeCode, runTest }) {
  builder.writeCode = writeCode;
  builder.runTest = runTest;
  $('sablon-formu').addEventListener('submit', (event) => { event.preventDefault(); applyTemplateForm(false); });
  $('sablon-test-et').addEventListener('click', () => applyTemplateForm(true));
  $('sablon-kapat').addEventListener('click', closeTemplateForm);
  $('hazir-stratejiler').addEventListener('click', toggleTemplateMenu);
  document.addEventListener('click', (event) => {
    if (!event.target.closest('#hazir-menusu') && !event.target.closest('#hazir-stratejiler')) closeTemplateMenu();
  });
  window.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeTemplateMenu(); });
  $('kural-kurucu').addEventListener('click', openRuleBuilder);
  // Yeni koşulun örneği: RSI(14) 30'un altında (giriş) / 70'in üstünde (çıkış); kullanıcı değiştirir.
  $('kural-giris-ekle').addEventListener('click', () => addRule('giris', { left: { name: 'rsi', params: { window: 14 } }, op: '<', right: 30 }));
  $('kural-cikis-ekle').addEventListener('click', () => addRule('cikis', { left: { name: 'rsi', params: { window: 14 } }, op: '>', right: 70 }));
  $('kural-formu').addEventListener('submit', submitRules);
  $('kural-iptal').addEventListener('click', () => $('kural-penceresi').close());
}
