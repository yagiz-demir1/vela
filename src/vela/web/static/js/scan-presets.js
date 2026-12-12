// Tarayıcının hazır koşul menüsü (G-520): menüden seçilen koşullar yan yana kutucuk olur; sayıları kutucukta
// değişir, × ile çıkar. Kutucuklar "ve" / "veya" ile birleşip formül kutusunu doldurur. Elle yazılan formül
// kaybolmaz: yeni koşul eklenince kendi kutucuğuna geçer. Seçim `vela.tarama` anahtarında saklanır.

import { fetchScanPresets } from './api.js';
import { $, element } from './dom.js';

const STORAGE_KEY = 'vela.tarama';

let presets = new Map(); // kimlik → {label, formula, params}
let chips = []; // {id, values} ya da {custom: 'formül'}
let generated = ''; // kutucuklardan en son yazılan formül
let onChange = () => {};

function save() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ chips, join: $('tarama-baglac').value }));
  } catch { /* saklama kapalı */ }
}

function restore() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null'); } catch { saved = null; }
  if (!saved || !Array.isArray(saved.chips)) return;
  chips = saved.chips.filter((chip) => (typeof chip.custom === 'string' && chip.custom)
    || (presets.has(chip.id) && Array.isArray(chip.values)
      && chip.values.length === presets.get(chip.id).params.length));
  if (saved.join === 'or') $('tarama-baglac').value = 'or';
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
  return parts.map((part) => `(${part})`).join(` ${$('tarama-baglac').value} `);
}

function write() {
  generated = combined();
  $('tarama-kosulu').value = generated;
  $('tarama-kosullari').classList.remove('elle-degisti');
  save();
  onChange();
}

// Formül kutusu elle değiştirildiyse (kutucuklardan gelmiyorsa) o metin tek kutucuk olarak korunur.
function keepTyped() {
  const typed = $('tarama-kosulu').value.trim();
  if (!typed || typed === generated) return;
  chips = [{ custom: typed }];
}

function valid(spec, text) {
  if (text.trim() === '') return null;
  const number = Number(text);
  return Number.isFinite(number) && number >= spec.min && number <= spec.max ? number : null;
}

function chipElement(chip, index) {
  const box = element('span', 'kosul-kutucugu');
  if (chip.custom) {
    box.append(element('span', 'kutucuk-adi', 'Elle yazılan:'));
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
        if (keepTypedBeforeEdit()) { write(); return; } // elle yazılan metin önce gelir; bu kutucuk artık yok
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
    if (!keepTypedBeforeEdit()) {
      chips.splice(chips.indexOf(chip), 1);
      render();
    }
    write();
  });
  box.append(remove);
  box.dataset.sira = String(index);
  return box;
}

// Kutucuk değişmeden önce formül kutusu elle değiştirildiyse: elle yazılan metin eski kutucukların yerini alır
// (metin onları zaten içerir; yan yana konsa koşullar iki kez yazılırdı). Değiştiyse true.
function keepTypedBeforeEdit() {
  const typed = $('tarama-kosulu').value.trim();
  if (!typed || typed === generated) return false;
  chips = [{ custom: typed }];
  render();
  return true;
}

function render() {
  $('tarama-kosullari').replaceChildren(...chips.map(chipElement));
  $('tarama-baglac').hidden = chips.length < 2;
}

function add(id) {
  const preset = presets.get(id);
  keepTyped();
  chips.push({ id, values: preset.params.map((spec) => spec.default) });
  render();
  write();
}

function closeMenu() {
  $('tarama-kosul-menusu').style.display = 'none';
  $('tarama-kosul-ekle').setAttribute('aria-expanded', 'false');
}

function openMenu() {
  $('tarama-kosul-menusu').style.display = 'grid';
  $('tarama-kosul-ekle').setAttribute('aria-expanded', 'true');
}

function buildMenu(groups) {
  const menu = $('tarama-kosul-menusu');
  menu.replaceChildren(...groups.map((group) => {
    const column = element('div', 'kosul-grubu');
    column.append(element('div', 'menu-grup-basligi', group.name));
    for (const item of group.items) {
      const button = element('button', '', item.label);
      button.type = 'button';
      button.setAttribute('role', 'menuitem');
      button.dataset.kosul = item.id;
      if (item.note) button.title = item.note; // G-600: topluluk taramalarında kaynak dosya ve yazar
      button.addEventListener('click', () => {
        closeMenu();
        add(item.id);
      });
      column.append(button);
    }
    return column;
  }));
}

let loading = null;

/** Menüyü sunucudan bir kez yükler ve saklanan kutucukları geri getirir. */
export function loadScanPresets() {
  loading ??= fetchScanPresets().then((data) => {
    presets = new Map(data.groups.flatMap((group) => group.items.map((item) => [item.id, item])));
    buildMenu(data.groups);
    restore();
  }).catch(() => { loading = null; });
  return loading;
}

export function setupScanPresets({ onConditionChange } = {}) {
  onChange = onConditionChange ?? (() => {});
  closeMenu();
  $('tarama-kosul-ekle').addEventListener('click', () => {
    if ($('tarama-kosul-menusu').style.display === 'grid') closeMenu();
    else openMenu();
  });
  document.addEventListener('click', (event) => {
    if (!event.target.closest('#tarama-kosul-menusu') && !event.target.closest('#tarama-kosul-ekle')) closeMenu();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeMenu();
  });
  $('tarama-baglac').addEventListener('change', () => {
    keepTypedBeforeEdit();
    write();
  });
  $('tarama-kosulu').addEventListener('input', () => {
    const edited = chips.length > 0 && $('tarama-kosulu').value.trim() !== generated;
    $('tarama-kosullari').classList.toggle('elle-degisti', edited);
  });
  render();
}
