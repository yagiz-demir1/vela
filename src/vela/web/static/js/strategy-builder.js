// Hazır stratejiler ve kural kurucu (G-129): ikisi de editöre Python kodu yazar; kod sonra her kod gibi
// test edilir (Test et, Toplu test; parametreleri atölyedeki Parametre aramada). Kural kurucu kodu sunucuda üretir (POST /api/strategy/rules-code).
// G-200: hazır stratejiler türe göre gruplanır; seçilince editörün üstünde parametre formu açılır. Formdaki sayılar
// sunucuda koda yazılır (POST /api/strategy/template-code): kullanıcı kod yazmadan sayıları değiştirip test eder.

import { fetchStrategyTemplates, postRulesCode, postTemplateCode } from './api.js';
import { $, element } from './dom.js';
import { withBar } from './bar-line.js';
import { localCode } from './code-notes.js';
import { createRuleForm, loadRuleSeries } from './rule-form.js';

// Açılıştaki örnek: SMA(20) SMA(50)'yi yukarı keserse al, aşağı keserse sat.
const DEFAULT_ENTRY = { left: { name: 'sma', params: { window: 20 } }, op: 'crosses_above', right: { name: 'sma', params: { window: 50 } } };
const DEFAULT_EXIT = { left: { name: 'sma', params: { window: 20 } }, op: 'crosses_below', right: { name: 'sma', params: { window: 50 } } };

const builder = { writeCode: () => {}, runTest: () => {}, templates: null, current: null };
const rules = createRuleForm('kural');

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
    builder.writeCode(withBar(localCode(code), $('strateji-mum').value), `"${item.title}" yeni sayılarla editöre yazıldı.`);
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

async function openRuleBuilder() {
  rules.showError('');
  try {
    await loadRuleSeries();
  } catch (error) {
    builder.writeCode(null, error.message);
    return;
  }
  if (rules.isEmpty()) rules.fill({ name: $('kural-adi').value, entry: [DEFAULT_ENTRY], exit: [DEFAULT_EXIT] });
  $('kural-penceresi').showModal();
}

async function submitRules(event) {
  event.preventDefault();
  rules.showError('');
  let body;
  try {
    body = rules.read();
  } catch (problem) {
    rules.showError(problem.message);
    return;
  }
  const button = $('kural-tamam');
  button.disabled = true;
  try {
    const { code } = await postRulesCode(body);
    $('kural-penceresi').close();
    builder.writeCode(withBar(localCode(code), $('strateji-mum').value), `"${body.name}" kurallardan koda çevrildi. Test etmek için "Test et"e bas.`);
  } catch (problem) {
    rules.showError(problem.message);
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
  rules.setup();
  $('kural-formu').addEventListener('submit', submitRules);
  $('kural-iptal').addEventListener('click', () => $('kural-penceresi').close());
}
