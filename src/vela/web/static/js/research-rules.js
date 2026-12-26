// "Kalıplarla backtest"te kendi koşulların (G-1642): kullanıcı hazır ya da kendi yazdığı
// göstergelerden giriş ve çıkış koşulları kurar, 13 kalıptan birinden ya da kendi kaydettiği kalıptan başlar.
// Koşullar sunucuda koda çevrilir ve "kendi" kaynağıyla test edilir: deneme sayımı, şans testi, Sonuç geçmişi ve kilitli
// final dönemi kendi kodundakiyle aynıdır. G-1644: üç seçenek. "Kendi koşulların" basittir: tek koşul listesi, hepsi
// doğruyken pozisyonda, biri bozulunca çıkar. "Gelişmiş"te ve/veya, ayrı çıkış, eski mumlar ve aralık araması vardır.
// "Bütün kalıplar" eski otomatik taramadır. İki formun içeriği ayrı saklanır.

import { fetchStrategyTemplates, postRulesCode } from './api.js';
import { localCode } from './code-notes.js';
import { openIndicatorEditor } from './custom-indicators.js';
import { $, confirmFirst, element } from './dom.js';
import { t } from './i18n.js';
import { sendToParamSearch } from './param-search.js';
import { chosenBar } from './research-bars.js';
import { chosenUniverse, universeRequest } from './research-symbols.js';
import { createRuleForm, isSimple, loadRuleSeries } from './rule-form.js';

const SIMPLE = 'kosul';
const ADVANCED = 'gelismis';
const SCAN = 'tara';
const MODE_KEY = 'vela.arastirma.kalip-kipi';
const FORM_KEY = 'vela.arastirma.kosullar'; // gelişmiş formun son hâli; `tasinan`: basitten geldi, değiştirilmedi
const SIMPLE_KEY = 'vela.arastirma.kosullar-basit'; // basit formun son hâli; `yeni`: gelişmişe henüz taşınmadı
const BACK_KEY = 'vela.arastirma.kosullar-onceki'; // basitten taşınanın yerini aldığı gelişmiş koşullar
const OWN_KEY = 'vela.arastirma.kaliplar'; // kaydedilen kalıplar: [{name, direction, entry, …}]
const READY = 'hazir:';
const OWN = 'benim:';
const RSI = { name: 'rsi', params: { window: 14 } };
const EMPTY = {
  [SIMPLE]: { name: 'Benim kalıbım', entry: [{ left: { name: 'close' }, op: '>', right: { name: 'sma', params: { window: 50 } } }], exit: null },
  [ADVANCED]: { name: 'Benim kalıbım', entry: [{ left: RSI, op: '<', right: 30 }], exit: [{ left: RSI, op: '>', right: 70 }] },
};

const form = createRuleForm('kosul');
let mode = SIMPLE;
let templates = null;
let shown = null; // formda hangi hâlin koşulları duruyor (tarama açıkken de kalır)
let onModeChange = () => {};
const modeButtons = () => [...$('kosul-kip').querySelectorAll('button[data-kip]')];

function stored(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}

function store(key, value) {
  try { localStorage.setItem(key, value); return true; } catch { return false; }
}

const isRules = (item) => Boolean(item?.entry?.length && (item.exit === null || item.exit?.length));

const ownPatterns = () => {
  const items = stored(OWN_KEY, []);
  return Array.isArray(items) ? items.filter((item) => isRules(item) && item.name) : [];
};

/** Kaynak "Kalıplarla backtest" iken kendi koşulları mı seçili (değilse otomatik tarama)? */
export const buildsOwnRules = () => mode !== SCAN;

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
  const move = mode === SIMPLE && !isSimple(rules); // anlamı değişeceği için basite çevrilmez
  if (move) {
    setMode(ADVANCED);
    moveToAdvanced(rules);
  } else form.fill(rules, mode === SIMPLE);
  say(...(move ? ['Bu kalıbın ayrı çıkışı ya da gelişmiş bir koşulu var: gelişmiş hâlde açıldı.'] : []),
    ...(template ? [template.how, `Zayıf yanı: ${template.weak}`] : []));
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
  const key = mode === SIMPLE ? SIMPLE_KEY : FORM_KEY;
  let rules;
  try { rules = form.read(); } catch { return; /* koşul henüz tamam değil */ }
  const { yeni, tasinan, ...before } = stored(key, {});
  if (JSON.stringify(before) !== JSON.stringify(rules)) store(key, JSON.stringify({ ...rules, ...(mode === SIMPLE && { yeni: true }) }));
}

const showBack = () => { $('kosul-geri').hidden = !isRules(stored(BACK_KEY, null)); };

/** Basitten gelen koşulları gelişmiş forma yazar; oradaki kullanıcının kendi koşulları geri alınabilsin diye saklanır. */
function moveToAdvanced(rules) {
  const { tasinan, ...last } = stored(FORM_KEY, {});
  form.fill(rules);
  shown = ADVANCED;
  let moved = { ...rules, tasinan: true };
  try { moved = { ...form.read(), tasinan: true }; } catch { /* silinmiş gösterge: test edilirken sorulur */ }
  if (isRules(last) && !tasinan && JSON.stringify({ ...last, tasinan: true }) !== JSON.stringify(moved)) store(BACK_KEY, JSON.stringify(last));
  store(FORM_KEY, JSON.stringify(moved));
  const { yeni, ...basic } = stored(SIMPLE_KEY, {});
  store(SIMPLE_KEY, JSON.stringify(basic)); // aynı koşullar ikinci kez taşınmaz
  showBack();
}

function goBack() {
  form.fill(stored(BACK_KEY, null));
  localStorage.removeItem(BACK_KEY);
  $('kosul-kalip').value = '';
  $('kosul-sil').hidden = true;
  showBack();
  say();
  keepForm();
}

/** Seçili formu son hâliyle doldurur. Basitte değişen koşullar gelişmişe geçince oraya taşınır; tersi yapılmaz. */
function fillForm() {
  const simple = mode === SIMPLE;
  const { yeni, ...basic } = stored(SIMPLE_KEY, {});
  if (!simple && yeni && isRules(basic)) {
    moveToAdvanced(basic);
    say('Koşulların buraya taşındı.');
    return;
  }
  const last = simple ? basic : stored(FORM_KEY, null);
  form.fill(isRules(last) && (!simple || isSimple(last)) ? last : { ...EMPTY[mode], name: t(EMPTY[mode].name) }, simple);
  shown = mode;
  if (!simple || yeni) return;
  // Açılan hâl saklanır ki yalnız tıklamak "değişti" sayılmasın.
  try { store(SIMPLE_KEY, JSON.stringify(form.read())); } catch { /* silinmiş gösterge */ }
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
  if (mode !== SCAN && shown !== mode) fillForm();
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
    if (chosenBar() !== '1d') throw new Error('Parametre arama günlük mumla çalışır: önce Mum seçimini Günlük yap.');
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

function setMode(next) {
  mode = next;
  store(MODE_KEY, mode);
  showMode();
  onModeChange();
}

function showMode() {
  for (const button of modeButtons()) button.setAttribute('aria-pressed', String(button.dataset.kip === mode));
  $('kosul-formu').hidden = mode === SCAN;
  $('kosul-formu').dataset.kip = mode;
}

/** onMode(): seçenek değişince sayfanın geri kalanı (düğme, notlar) yenilenir. */
export function setupRules(onMode) {
  onModeChange = onMode;
  form.setup();
  $('kosul-formu').inert = true; // göstergeler okunup saklanan koşullar yazılana dek (openRules)
  try {
    const saved = localStorage.getItem(MODE_KEY);
    if ([ADVANCED, SCAN].includes(saved)) mode = saved;
  } catch { /* varsayılan: basit */ }
  showMode();
  for (const button of modeButtons()) {
    button.addEventListener('click', () => {
      const next = button.dataset.kip;
      if (next === mode) return;
      if (mode !== SCAN && !form.isEmpty()) {
        form.showError('');
        try { form.read(); } catch (error) { // yarım satır saklanamaz: form değişirse kaybolurdu
          form.showError(error.message);
          return;
        }
        keepForm();
      }
      setMode(next);
      // Taramadan aynı forma dönüşte form olduğu gibi durur; göstergeler henüz okunmadıysa openRules doldurur.
      if (next === SCAN || next === shown || $('kosul-formu').inert) return;
      $('kosul-kalip').value = '';
      $('kosul-sil').hidden = true;
      say();
      fillForm();
    });
  }
  for (const event of ['input', 'change', 'click']) $('kosul-formu').addEventListener(event, keepForm);
  $('kosul-kalip').addEventListener('change', choosePattern);
  $('kosul-kaydet').addEventListener('click', (event) => savePattern(event.currentTarget));
  $('kosul-sil').addEventListener('click', (event) => deletePattern(event.currentTarget));
  $('kosul-geri').addEventListener('click', goBack);
  showBack();
  $('kosul-gosterge').addEventListener('click', openIndicatorEditor);
  $('kosul-aralik').addEventListener('click', sendToRanges);
}
