// Tarayıcının hazır koşulları (G-520; ekran G-1992, sade adlar G-2010): seçilen koşullar yan yana kutucuk olur; sayıları
// kutucukta değişir, × ile çıkar. Kutucuklar aralarındaki "ve" / "veya" ile birleşip formül kutusunu doldurur. Elle yazılan formül
// kaybolmaz: tarayınca, satır kapanınca ya da yeni koşul eklenince kendi kutucuğuna geçer. Seçim `vela.tarama`
// anahtarında saklanır. Hazır taramalar, formül ve yazıyla tarif aynı kayan satırda açılır.

import { fetchScanPresets } from './api.js';
import { $, element } from './dom.js';
import { pickPanel, pressButton } from './panel-parts.js';

const STORAGE_KEY = 'vela.tarama';
// İki hazır koşulu birleştiren tarama; kendi kimliği yoktur, iki kutucuk olur.
const COMBINED = {
  id: 'trend_geri_cekilme', group: 'Göstergeler', label: 'Yükselişte ama son günlerde gerilemiş',
  hint: '200 günlük ortalamanın üstünde ve RSI(14) 40\'ın altında', conditions: [['fiyat_sma_ustu', [200]], ['rsi_alti', [14, 40]]],
};

let presets = new Map(); // kimlik → {label, hint, term, formula, params}
let chips = []; // {id, values} ya da {custom: 'formül'}
let join = 'and'; // kutucukları birleştiren bağlaç
let open = ''; // kayan satırda açık olan içerik
let generated = ''; // kutucuklardan en son yazılan formül
let onChange = () => {};
let onRun = () => {};

function save() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ chips, join }));
  } catch { /* saklama kapalı */ }
}

function restore() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null'); } catch { saved = null; }
  if (!saved || !Array.isArray(saved.chips)) return;
  chips = saved.chips.filter((chip) => (typeof chip.custom === 'string' && chip.custom)
    || (presets.has(chip.id) && Array.isArray(chip.values)
      && chip.values.length === presets.get(chip.id).params.length));
  join = saved.join === 'or' ? 'or' : 'and';
  if (chips.length) {
    render();
    write();
  }
}

function formulaOf(chip) {
  if (chip.custom) return chip.custom;
  const preset = presets.get(chip.id);
  return preset.formula.replace(/\{(\d+)\}/g, (_, n) => String(chip.values[Number(n)]));
}

function combined() {
  const parts = chips.map(formulaOf);
  if (parts.length === 1) return parts[0];
  return parts.map((part) => `(${part})`).join(` ${join} `);
}

function write() {
  generated = combined();
  $('tarama-kosulu').value = generated;
  $('tarama-kosullari').classList.remove('elle-degisti');
  save();
  onChange();
}

function valid(spec, text) {
  if (text.trim() === '') return null;
  const number = Number(text);
  return Number.isFinite(number) && number >= spec.min && number <= spec.max ? number : null;
}

function chipElement(chip, index) {
  const box = element('span', 'kosul-kutucugu');
  if (chip.custom) {
    const code = element('code', 'kutucuk-formul', chip.custom);
    code.translate = false;
    box.append(code);
  } else {
    const preset = presets.get(chip.id);
    box.dataset.kosul = chip.id;
    const name = element('span', 'kutucuk-adi');
    const term = element('span', 'kutucuk-param', preset.term); // sayıların neyin sayısı olduğu
    const describe = () => { // sade ad varsayılan sayıları anlatır: sayı değişince yerini teknik ad alır
      const edited = preset.params.some((spec, i) => chip.values[i] !== spec.default);
      name.textContent = edited ? preset.term : preset.label;
      term.hidden = edited || !preset.params.length;
      box.title = formulaOf(chip);
      box.setAttribute('aria-label', name.textContent);
    };
    box.setAttribute('role', 'group');
    describe();
    box.append(name, term);
    preset.params.forEach((spec, i) => {
      box.append(element('span', 'kutucuk-param', spec.name));
      const input = element('input', 'kutucuk-sayi');
      input.type = 'number';
      input.min = spec.min;
      input.max = spec.max;
      input.step = spec.step;
      input.value = String(chip.values[i]);
      input.dataset.param = String(i);
      input.setAttribute('aria-label', spec.name);
      input.addEventListener('input', () => {
        const number = valid(spec, input.value);
        input.setAttribute('aria-invalid', number === null ? 'true' : 'false');
        if (number === null) return; // geçersiz sayı formüle yazılmaz; son geçerli değer kalır
        if (keepTyped()) { write(); return; } // elle yazılan metin önce gelir; bu kutucuk artık yok
        chip.values[i] = number;
        describe();
        write();
      });
      box.append(input);
    });
  }
  const remove = element('button', 'kutucuk-sil', '×');
  remove.type = 'button';
  remove.title = 'Koşulu çıkar';
  remove.setAttribute('aria-label', 'Koşulu çıkar');
  remove.addEventListener('click', () => {
    if (!keepTyped()) {
      chips.splice(chips.indexOf(chip), 1);
      render();
    }
    write();
  });
  box.append(remove);
  box.dataset.sira = String(index);
  return box;
}

/** Formül kutusu elle değiştirildiyse yazılan metin eski kutucukların yerini alır (metin onları zaten içerir; yan yana
 * konsa koşullar iki kez yazılırdı). Değiştiyse true. */
function keepTyped() {
  const typed = $('tarama-kosulu').value.trim();
  if (!typed || typed === generated) return false;
  chips = [{ custom: typed }];
  render();
  return true;
}

/** Elle yazılan formül kutucuğa geçer ve saklanır; kutu boşaltıldıysa kutucuklar da kalkar. */
export function commitFormula() {
  if ($('tarama-kosulu').value.trim() === generated) return;
  if (!keepTyped()) {
    chips = [];
    render();
  }
  write();
}

function joinButton() {
  const button = element('button', 'kosul-baglaci', join === 'and' ? 've' : 'veya');
  button.type = 'button';
  button.title = 'Koşulların hepsi mi sağlansın (ve), biri yeter mi (veya)';
  button.addEventListener('click', () => {
    join = join === 'and' ? 'or' : 'and';
    keepTyped();
    render();
    write();
    $('tarama-kosullari').querySelector('.kosul-baglaci')?.focus();
  });
  return button;
}

function render() {
  $('tarama-kosullari').replaceChildren(...chips.flatMap((chip, index) => [...(index ? [joinButton()] : []), chipElement(chip, index)]));
}

function add(list) {
  keepTyped();
  // Birleşik tarama "veya" ile bağlı koşulların yanında dağılmasın: iki parçası tek kutucuk olur.
  if (list.length > 1 && join === 'or') chips.push({ custom: list.map(([id, values]) => `(${formulaOf({ id, values })})`).join(' and ') });
  else chips.push(...list.map(([id, values]) => ({ id, values: [...values] })));
  render();
  write();
}

/** `list` [[koşul kimliği, sayılar]] eski kutucukların yerini alır. */
function setConditions(list) {
  chips = list.map(([id, values]) => ({ id, values: [...values] }));
  join = 'and';
  render();
  write();
}

export const hasConditions = () => chips.length > 0;

/** Kayan satırda `name` içeriğini açar; açıksa ya da boşsa kapatır. "hazir" ve "ekle" aynı listeyi gösterir: birinde
 * basılan tarama hemen çalışır, ötekinde koşul olarak eklenir. */
export function openScanPanel(name) {
  commitFormula();
  open = open === name ? '' : name;
  if (open === 'hazir' || open === 'ekle') {
    $('tarama-hazir').dataset.icerik = open;
    $('tarama-hazir-not').hidden = open === 'hazir';
  }
  pickPanel('tarayici', open);
}

function showGroup(name) {
  for (const button of $('tarama-kosul-gruplari').children) button.setAttribute('aria-pressed', String(button.dataset.grup === name));
  for (const list of $('tarama-kosul-menusu').children) list.hidden = list.dataset.grup !== name;
}

const defaults = (id) => [id, presets.get(id).params.map((spec) => spec.default)];

function pick(conditions) {
  if (!open) return; // çift tık: liste kapanırken ikinci basış sayılmaz
  const adding = open === 'ekle';
  if (adding) add(conditions);
  else setConditions(conditions);
  openScanPanel('');
  if (adding) $('tarama-kosul-ekle').focus();
  else {
    document.querySelector('#tarayici [data-panel="hazir"]').focus();
    onRun();
  }
}

function edit(conditions) {
  setConditions(conditions);
  openScanPanel('');
  $('tarama-kosullari').querySelector('input').select();
}

/** Bir tarama: adına basınca çalışır (ya da eklenir), "Düzenle" sayılarını değiştirmek için koşul kutusuna koyar. */
function scanCard({ id, label, hint, note, conditions }) {
  const card = element('div', 'hazir-tarama');
  const button = element('button');
  button.type = 'button';
  button.dataset.kosul = id;
  if (note) button.title = note; // G-600: topluluk taramalarında kaynak dosya ve yazar
  button.append(element('span', '', label), element('small', '', hint));
  button.addEventListener('click', () => pick(conditions));
  card.append(button);
  if (conditions.some(([, values]) => values.length)) {
    const change = element('button', 'hazir-duzenle', 'Düzenle');
    change.type = 'button';
    change.title = 'Sayıları değiştirmek için koşul kutusuna koy; tarama başlamaz.';
    change.addEventListener('click', () => edit(conditions));
    card.append(change);
  }
  return card;
}

const cardsOf = (group) => [
  ...group.items.map((item) => scanCard({ ...item, conditions: [defaults(item.id)] })),
  ...(group.name === COMBINED.group ? [scanCard(COMBINED)] : []),
];

function buildMenu(groups) {
  $('tarama-amaclar').replaceChildren(...groups.filter((group) => !group.advanced).map((group) => {
    const section = element('section');
    section.append(element('h3', '', group.name), ...cardsOf(group));
    return section;
  }));
  const lists = groups.filter((group) => group.advanced).map((group) => {
    const list = element('div', 'hazir-liste');
    list.dataset.grup = group.name;
    list.append(...cardsOf(group));
    return list;
  });
  const sizes = lists.map((list) => list.children.length);
  $('tarama-kosul-menusu').replaceChildren(...lists);
  $('tarama-kosul-gruplari').replaceChildren(...lists.map((list, i) => {
    const name = list.dataset.grup;
    const button = pressButton(false, () => showGroup(name), element('span', '', name), element('small', '', String(sizes[i])));
    button.dataset.grup = name;
    return button;
  }));
  $('tarama-gelismis-ac').querySelector('small').textContent = String(sizes.reduce((sum, size) => sum + size, 0));
  if (lists.length) showGroup(lists[0].dataset.grup);
}

let loading = null;

/** Koşulları sunucudan bir kez yükler ve saklanan kutucukları geri getirir; yüklendiyse true. */
export function loadScanPresets() {
  loading ??= fetchScanPresets().then((data) => {
    presets = new Map(data.groups.flatMap((group) => group.items.map((item) => [item.id, item])));
    buildMenu(data.groups);
    restore();
    return true;
  }).catch(() => { loading = null; return false; });
  return loading;
}

export function setupScanPresets({ onConditionChange, onRunScan } = {}) {
  onChange = onConditionChange ?? (() => {});
  onRun = onRunScan ?? (() => {});
  $('tarama-gelismis-ac').addEventListener('click', () => {
    const box = $('tarama-gelismis');
    box.hidden = !box.hidden;
    $('tarama-gelismis-ac').setAttribute('aria-expanded', String(!box.hidden));
  });
  for (const button of document.querySelectorAll('#tarayici [data-panel]')) button.addEventListener('click', () => openScanPanel(button.dataset.panel));
  $('tarayici').addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || !open) return;
    event.stopPropagation();
    const button = document.querySelector(`#tarayici [data-panel="${open}"]`);
    openScanPanel('');
    button.focus();
  });
  $('tarama-kosulu').addEventListener('input', () => {
    const edited = chips.length > 0 && $('tarama-kosulu').value.trim() !== generated;
    $('tarama-kosullari').classList.toggle('elle-degisti', edited);
  });
}
