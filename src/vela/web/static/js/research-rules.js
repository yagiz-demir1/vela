// "Kalıplarla backtest"te kendi koşulların (G-1642, Yağız'ın isteği 26.12): kullanıcı hazır ya da kendi yazdığı
// göstergelerden giriş ve çıkış koşulları kurar, 13 kalıptan birinden ya da kendi kaydettiği kalıptan başlar.
// Koşullar sunucuda koda çevrilir ve "kendi" kaynağıyla test edilir: deneme sayımı, şans testi, Sonuç geçmişi ve kilitli
// final dönemi kendi kodundakiyle aynıdır. Eski otomatik tarama "Bütün kalıpları tara" seçeneğidir.

import { fetchStrategyTemplates, postRulesCode } from './api.js';
import { localCode } from './code-notes.js';
import { openIndicatorEditor } from './custom-indicators.js';
import { $, confirmFirst, element } from './dom.js';
import { t } from './i18n.js';
import { sendToParamSearch } from './param-search.js';
import { chosenUniverse, universeRequest } from './research-symbols.js';
import { createRuleForm, loadRuleSeries } from './rule-form.js';

const MODE_KEY = 'vela.arastirma.kalip-kipi'; // "kosul" ya da "tara"
const FORM_KEY = 'vela.arastirma.kosullar'; // formun son hâli
const OWN_KEY = 'vela.arastirma.kaliplar'; // kaydedilen kalıplar: [{name, direction, entry, …}]
const READY = 'hazir:';
const OWN = 'benim:';
const RSI = { name: 'rsi', params: { window: 14 } };
const EMPTY = { name: 'Benim kalıbım', entry: [{ left: RSI, op: '<', right: 30 }], exit: [{ left: RSI, op: '>', right: 70 }] };

const form = createRuleForm('kosul');
let mode = 'kosul';
let templates = null;

function stored(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}

function store(key, value) {
  try { localStorage.setItem(key, value); return true; } catch { return false; }
}

const ownPatterns = () => {
  const items = stored(OWN_KEY, []);
  return Array.isArray(items) ? items.filter((item) => item?.name && item.entry?.length && item.exit?.length) : [];
};

/** Kaynak "Kalıplarla backtest" iken kendi koşulları mı seçili (değilse otomatik tarama)? */
export const buildsOwnRules = () => mode === 'kosul';

// --- Kalıp listesi -------------------------------------------------------------------

function renderPatterns(selected = '') {
  const select = $('kosul-kalip');
  const group = (label, options) => {
    const node = element('optgroup');
    node.label = label;
    node.append(...options);
    return node;
  };
  const own = ownPatterns().map((item) => {
    const option = new Option(item.name, OWN + item.name);
    option.translate = false;
    return option;
  });
  const groups = [...new Set((templates ?? []).map((item) => item.group))].map((title) => group(title,
    templates.filter((item) => item.group === title).map((item) => new Option(item.title, READY + item.key))));
  select.replaceChildren(new Option('Kalıp seç…', ''), ...(own.length ? [group('Kendi kalıplarım', own)] : []), ...groups);
  select.value = selected;
  if (select.selectedIndex < 0) select.value = '';
  $('kosul-sil').hidden = !select.value.startsWith(OWN);
}

function say(...texts) { // her cümle kendi öğesinde: ayrı ayrı çevrilir
  $('kosul-durum').replaceChildren(...texts.flatMap((text) => [element('span', '', text), ' ']));
}

function choosePattern() {
  const { value } = $('kosul-kalip');
  say();
  $('kosul-sil').hidden = !value.startsWith(OWN);
  const template = value.startsWith(READY) && templates.find((item) => READY + item.key === value);
  const rules = template ? { name: t(template.title), ...template.rules } : ownPatterns().find((item) => OWN + item.name === value);
  if (!rules) return;
  form.fill(rules);
  if (template) say(template.how, `Zayıf yanı: ${template.weak}`);
  keepForm();
}

function savePattern(button) {
  form.showError('');
  let rules;
  try {
    rules = form.read();
  } catch (error) {
    form.showError(error.message);
    return;
  }
  const others = ownPatterns().filter((item) => item.name !== rules.name);
  // Açık olan kalıbın üstüne sorulmadan yazılır; aynı adlı başka kalıpta ikinci basış istenir.
  const taken = others.length < ownPatterns().length && $('kosul-kalip').value !== OWN + rules.name;
  if (taken && !confirmFirst(button, 'Üstüne yaz?')) {
    say('Bu adla kayıtlı bir kalıbın var. Üstüne yazmak için tekrar bas ya da adı değiştir.');
    return;
  }
  if (!store(OWN_KEY, JSON.stringify([...others, rules].sort((a, b) => a.name.localeCompare(b.name, 'tr'))))) {
    form.showError('Kalıp kaydedilemedi: tarayıcının saklama alanı kapalı ya da dolu.');
    return;
  }
  renderPatterns(OWN + rules.name);
  say('Kalıp kaydedildi: "Kalıptan başla" listesinde, "Kendi kalıplarım" altında.');
}

function deletePattern(button) {
  const { value } = $('kosul-kalip');
  if (!confirmFirst(button, 'Emin misin?')) return;
  store(OWN_KEY, JSON.stringify(ownPatterns().filter((item) => OWN + item.name !== value)));
  renderPatterns();
  say('Kalıp silindi; koşullar formda duruyor.');
}

// --- Form ve test --------------------------------------------------------------------------

/** Formun son hâli saklanır; yarım kalmış satır (boş sayı) varken eski kayıt kalır. */
function keepForm() {
  if (form.isEmpty()) return;
  try { store(FORM_KEY, JSON.stringify(form.read())); } catch { /* koşul henüz tamam değil */ }
}

/** Sayfa açılınca: göstergeler ve kalıplar okunur, form ilk kez son hâliyle dolar. */
export async function openRules() {
  try {
    [templates] = await Promise.all([templates ?? fetchStrategyTemplates(), loadRuleSeries()]);
  } catch (error) {
    form.showError(error.message);
    return;
  }
  $('kosul-formu').inert = false;
  renderPatterns($('kosul-kalip').value);
  if (!form.isEmpty()) return;
  const last = stored(FORM_KEY, null);
  form.fill(last?.entry?.length && last.exit?.length ? last : { ...EMPTY, name: t(EMPTY.name) });
}

/** Kurulan kuralın kodu ve adı; eksik koşulda Error. */
export async function rulesTest() {
  form.showError('');
  if (form.isEmpty()) throw new Error('Koşullar henüz yüklenmedi: biraz bekleyip yeniden dene.');
  const rules = form.read();
  const { code } = await postRulesCode(rules);
  return { name: rules.name, code: localCode(code) };
}

async function sendToRanges() {
  try {
    if (universeRequest().symbols?.length === 0) throw new Error('Önce test edilecek en az bir hisse ekle.');
    const { name, code } = await rulesTest();
    sendToParamSearch({
      label: name, code, cost: $('arastirma-maliyet').value, start: $('arastirma-baslangic').value,
      ...chosenUniverse(),
    });
  } catch (error) {
    form.showError(error.message);
  }
}

/** onMode(): seçenek değişince sayfanın geri kalanı (düğme, notlar) yenilenir. */
export function setupRules(onMode) {
  form.setup();
  $('kosul-formu').inert = true; // göstergeler okunup saklanan koşullar yazılana dek (openRules)
  const buttons = [...$('kosul-kip').querySelectorAll('button[data-kip]')];
  const showMode = () => {
    for (const button of buttons) button.setAttribute('aria-pressed', String(button.dataset.kip === mode));
    $('kosul-formu').hidden = mode !== 'kosul';
  };
  try { if (localStorage.getItem(MODE_KEY) === 'tara') mode = 'tara'; } catch { /* varsayılan: kendi koşulların */ }
  showMode();
  for (const button of buttons) {
    button.addEventListener('click', () => {
      mode = button.dataset.kip;
      store(MODE_KEY, mode);
      showMode();
      onMode();
    });
  }
  for (const event of ['input', 'change', 'click']) $('kosul-formu').addEventListener(event, keepForm);
  $('kosul-kalip').addEventListener('change', choosePattern);
  $('kosul-kaydet').addEventListener('click', (event) => savePattern(event.currentTarget));
  $('kosul-sil').addEventListener('click', (event) => deletePattern(event.currentTarget));
  $('kosul-gosterge').addEventListener('click', openIndicatorEditor);
  $('kosul-aralik').addEventListener('click', sendToRanges);
}
