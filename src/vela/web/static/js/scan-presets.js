// Tarayıcının hazır koşulları (G-520; ekran G-1992): seçilen koşullar yan yana kutucuk olur; sayıları kutucukta
// değişir, × ile çıkar. Kutucuklar aralarındaki "ve" / "veya" ile birleşip formül kutusunu doldurur. Elle yazılan formül
// kaybolmaz: tarayınca, satır kapanınca ya da yeni koşul eklenince kendi kutucuğuna geçer. Seçim `vela.tarama`
// anahtarında saklanır. Koşul listesi, örnekler, formül ve yazıyla tarif aynı kayan satırda açılır.

import { fetchScanPresets } from './api.js';
import { $, element } from './dom.js';
import { pickPanel, pressButton } from './panel-parts.js';

const STORAGE_KEY = 'vela.tarama';

let presets = new Map(); // kimlik → {label, formula, params}
let chips = []; // {id, values} ya da {custom: 'formül'}
let join = 'and'; // kutucukları birleştiren bağlaç
let open = ''; // kayan satırda açık olan içerik
let generated = ''; // kutucuklardan en son yazılan formül
let onChange = () => {};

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
    box.title = formulaOf(chip);
    box.append(element('span', 'kutucuk-adi', preset.label));
    preset.params.forEach((spec, i) => {
      box.append(element('span', 'kutucuk-param', spec.name));
      const input = element('input', 'kutucuk-sayi');
      input.type = 'number';
      input.min = spec.min;
      input.max = spec.max;
      input.step = spec.step;
      input.value = String(chip.values[i]);
      input.dataset.param = String(i);
      input.setAttribute('aria-label', `${preset.label}: ${spec.name}`);
      input.addEventListener('input', () => {
        const number = valid(spec, input.value);
        input.setAttribute('aria-invalid', number === null ? 'true' : 'false');
        if (number === null) return; // geçersiz sayı formüle yazılmaz; son geçerli değer kalır
        if (keepTyped()) { write(); return; } // elle yazılan metin önce gelir; bu kutucuk artık yok
        chip.values[i] = number;
        box.title = formulaOf(chip);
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

function add(id) {
  const preset = presets.get(id);
  keepTyped();
  chips.push({ id, values: preset.params.map((spec) => spec.default) });
  render();
  write();
}

/** `list` [[koşul kimliği, sayılar]] eski kutucukların yerini alır; koşullar henüz gelmediyse false. */
export function setConditions(list) {
  if (!list.every(([id]) => presets.has(id))) return false;
  chips = list.map(([id, values]) => ({ id, values: [...values] }));
  join = 'and';
  render();
  write();
  return true;
}

/** Koşulların formülü; örneğin ipucunda görünür. */
export const conditionText = (list) => list.map(([id, values]) => formulaOf({ id, values })).join(' and ');

export const hasConditions = () => chips.length > 0;

/** Kayan satırda `name` içeriğini açar; açıksa ya da boşsa kapatır. */
export function openScanPanel(name) {
  commitFormula();
  open = open === name ? '' : name;
  pickPanel('tarayici', open);
}

function showGroup(name) {
  for (const button of $('tarama-kosul-gruplari').children) button.setAttribute('aria-pressed', String(button.dataset.grup === name));
  for (const list of $('tarama-kosul-menusu').children) list.hidden = list.dataset.grup !== name;
}

function buildMenu(groups) {
  $('tarama-kosul-gruplari').replaceChildren(...groups.map((group) => {
    const button = pressButton(false, () => showGroup(group.name), element('span', '', group.name), element('small', '', String(group.items.length)));
    button.dataset.grup = group.name;
    return button;
  }));
  $('tarama-kosul-menusu').replaceChildren(...groups.map((group) => {
    const list = element('div', 'arsiv-secenekler');
    list.dataset.grup = group.name;
    list.append(...group.items.map((item) => {
      const button = element('button');
      button.type = 'button';
      button.dataset.kosul = item.id;
      button.title = item.note || item.label; // G-600: topluluk taramalarında kaynak dosya ve yazar
      button.append(element('span', '', item.label));
      button.addEventListener('click', () => {
        openScanPanel('');
        add(item.id);
        $('tarama-kosul-ekle').focus();
      });
      return button;
    }));
    return list;
  }));
  if (groups.length) showGroup(groups[0].name);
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

export function setupScanPresets({ onConditionChange } = {}) {
  onChange = onConditionChange ?? (() => {});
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
