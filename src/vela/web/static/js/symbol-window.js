// G-1840…G-1842: "Sembol ara" kutusuna basınca açılan pencere. Solda bölümler, sağda seçilen bölümün sembolleri; yazınca
// bütün bölümlerde arar. Üst çubuktaki kutu pencerenin başına taşınır (CSS), yani yazılan kutu hep aynıdır.
import { $, element, setStatus, span, svgNode } from './dom.js';
import { flag } from './flags.js';
import { readyText, t } from './i18n.js';
import { displayCode } from './lists.js';
import { countriesOf, headingOf, MARKETS, marketOf, PARTS, sectionGroups } from './symbol-groups.js';
import { containsText, matchSymbols } from './symbol-suggest.js';

const PER_PART = 8; // aramada bölüm başına satır; soldan bölüm seçilince ALONE kadar
const ALONE = 100;
const FUTURES_SUFFIX = / \(vadeli\)$/;
const ALL = ['', 'Tümü'];
const ICONS = {
  '': 'M3 4h12M3 9h12M3 14h12',
  sektor: 'M9 2v7h7A7 7 0 109 2z',
  hisse: 'M3 16V9M7 16V4M11 16v-5M15 16V7',
  endeks: 'M2 14l5-5 3 3 6-8M11 4h5v5',
  emtia: 'M9 2c3 4 5 6 5 9a5 5 0 01-10 0c0-3 2-5 5-9z',
  doviz: 'M3 6h11M11 3l3 3-3 3M15 12H4M7 9l-3 3 3 3',
  tahvil: 'M4 14L14 4M5 6.500a1.500 1.500 0 100-3 1.500 1.500 0 000 3zM13 14.500a1.500 1.500 0 100-3 1.500 1.500 0 000 3z',
  kripto: 'M6 3v12M6 3h5a3 3 0 010 6H6M6 9h6a3 3 0 010 6H6M8 1v2M8 15v2',
  fon: 'M9 2a7 7 0 100 14A7 7 0 009 2zM9 2v7l5 5',
};

function icon(part) {
  const svg = svgNode('svg', { viewBox: '0 0 18 18', 'aria-hidden': 'true' });
  svg.append(svgNode('path', { d: ICONS[part] }));
  return svg;
}

function pressButton(className, pressed, onClick, ...children) {
  const button = element('button', className);
  button.type = 'button';
  button.tabIndex = -1; // odak hep arama kutusunda kalır; bölümlere ve satırlara oklarla gidilir
  button.setAttribute('aria-pressed', String(pressed));
  button.append(...children);
  button.addEventListener('click', onClick);
  return button;
}

/** Pencerede görünen ad seçili dildedir; Türkçe adla da aranır. */
function shownItem(item) {
  const name = item.asset_class === 'emtia' ? item.name.replace(FUTURES_SUFFIX, '') : item.name;
  return { ...item, name: item.asset_class === 'hisse' ? readyText(name) : t(name), alias: name };
}

/**
 * `symbols()`: /api/symbols satırları, her açılışta sorulur; dizi değiştiyse pencere yenilenir. `onPick(sembol, satır)`: seçim. Kutunun kimlikleri `<name>-arama`, `<name>-ara`, `<name>-penceresi`dir.
 * `top()`: pencerenin üst kenarı (px); `onClose()`: seçmeden kapandı. Döner: `open()`, pencereyi açar.
 */
export function setupSymbolWindow(symbols, onPick, { name = 'sembol', top = null, onClose = () => {} } = {}) {
  const [slot, input, menu] = [$(`${name}-arama`), $(`${name}-ara`), $(`${name}-penceresi`)];
  if (!slot || !input || !menu) return null;
  let source = null;
  let items = []; // açılışta kurulur: uygulamanın açılışı yavaşlamasın
  let parts = []; // yalnız sembolü olan bölümler
  const side = element('nav', 'gm-yan');
  side.setAttribute('aria-label', 'Bölümler');
  const markets = element('div', 'sp-pazar');
  const list = element('div', 'gm-liste');
  list.id = `${name}-sonuclari`;
  list.setAttribute('role', 'listbox');
  list.setAttribute('aria-label', 'Semboller');
  const right = element('div', 'sp-sag');
  right.append(markets, list);
  const body = element('div', 'gm-alt');
  body.append(side, right);

  let part = 'hisse';
  let market = 'BIST';
  let only = ''; // aramada soldan seçilen bölüm
  let rows = []; // ekrandaki satırlar: { item, button }
  let active = -1;
  const query = () => input.value.trim();
  const isOpen = () => menu.classList.contains('acik');

  function close(picked = false) {
    if (!isOpen()) return;
    menu.classList.remove('acik');
    slot.classList.remove('acik');
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
    if (!picked) onClose();
  }

  function open() {
    const fresh = symbols() !== source;
    if (isOpen() && !fresh) return;
    if (fresh) {
      source = symbols();
      items = source.map(shownItem);
      parts = PARTS.filter(([id]) => items.some((item) => item.asset_class === id));
      menu.replaceChildren(element('div', 'sp-ust'), body);
    }
    if (isOpen()) { draw(); return; }
    menu.style.setProperty('--gm-ust', `${Math.round(top ? top() : slot.getBoundingClientRect().bottom + 4)}px`);
    slot.style.setProperty('--gm-ust', menu.style.getPropertyValue('--gm-ust'));
    menu.classList.add('acik');
    slot.classList.add('acik');
    input.setAttribute('aria-expanded', 'true');
    only = '';
    draw();
  }

  function pick(item) {
    close(true);
    input.blur(); // G-1496
    onPick(item.symbol, item);
  }

  function row(item, wide) {
    const button = element('button', 'sp-satir');
    button.type = 'button';
    button.tabIndex = -1;
    button.id = `${name}-sonucu-${rows.length}`;
    button.dataset.sembol = item.symbol;
    button.title = item.name;
    button.setAttribute('role', 'option');
    button.setAttribute('translate', 'no'); // ad zaten seçili dilde
    if (wide || item.asset_class !== 'hisse') button.append(...countriesOf(item).map(flag));
    button.append(span('sp-ad', item.name));
    if (item.symbol && item.asset_class !== 'doviz') button.append(span('sp-kod', displayCode(item.symbol)));
    if (wide) {
      const place = item.asset_class === 'hisse' ? [marketOf(item), item.sector] : [headingOf(item)];
      button.append(span('sp-yer', place.filter(Boolean).map((text) => t(text)).join(' · ')));
    }
    button.addEventListener('click', () => pick(item));
    rows.push({ item, button });
    return button;
  }

  function mark(index) {
    rows[active]?.button.setAttribute('aria-selected', 'false');
    active = index;
    const button = rows[index]?.button;
    if (!button) { input.removeAttribute('aria-activedescendant'); return; }
    button.setAttribute('aria-selected', 'true');
    input.setAttribute('aria-activedescendant', button.id);
    button.scrollIntoView({ block: 'nearest' });
  }

  function drawSide(pool, searching) {
    const count = (id) => pool.filter((item) => !id || item.asset_class === id).length;
    side.replaceChildren(...(searching ? [ALL, ...parts] : parts).map(([id, title]) => {
      const total = count(id);
      const button = pressButton('gm-kategori', id === (searching ? only : part), () => {
        if (searching && !total) return;
        if (searching) only = id; else part = id;
        draw();
      }, icon(id), span('gm-ad', title), span('gm-sayi', String(total)));
      button.dataset.bolum = id;
      button.title = title;
      button.setAttribute('aria-disabled', String(searching && !total)); // `disabled` değil: o düğmeye basınca kutu odağı yitirir
      return button;
    }));
  }

  function resultNodes(found) {
    const nodes = [];
    for (const id of new Set(found.map((item) => item.asset_class))) {
      if (only && id !== only) continue;
      nodes.push(element('div', 'menu-grup-basligi', PARTS.find(([key]) => key === id)?.[1] ?? id),
        ...found.filter((item) => item.asset_class === id).slice(0, only ? ALONE : PER_PART).map((item) => row(item, true)));
    }
    return nodes.length ? nodes : [element('div', 'menu-bos', 'Sembol bulunamadı')];
  }

  function groupNodes() {
    return sectionGroups(items, part, market).flatMap(([heading, group]) => {
      const grid = element('div', 'sp-izgara');
      grid.append(...group.map((item) => row(item, false)));
      return heading ? [element('div', 'menu-grup-basligi', heading), grid] : [grid];
    });
  }

  function draw() {
    const searching = query() !== '';
    const found = searching ? matchSymbols(items, query()) : items;
    if (!found.some((item) => item.asset_class === only)) only = '';
    rows = [];
    active = -1;
    drawSide(found, searching);
    markets.hidden = searching || part !== 'hisse';
    markets.replaceChildren(...MARKETS.map(([name, country]) => {
      const button = pressButton('', name === market, () => { market = name; draw(); }, flag(country), span('', name));
      button.dataset.pazar = name;
      return button;
    }));
    list.replaceChildren(...(searching ? resultNodes(found) : groupNodes()));
    // En iyi eşleşme seçili gelir: Enter onu açar. Yazım hatası tahmini seçili gelmez; yanlış şirket açılmasın.
    mark(searching && rows.length && containsText(rows[0].item, query()) ? 0 : -1);
    list.scrollTop = 0;
  }

  /** Aramada satır satır; bölüm listesinde yukarı/aşağı bir üst ya da alt sıraya, sağ/sol yandakine gider. */
  function move(key) {
    if (!rows.length) return;
    if (active < 0) { mark(0); return; }
    const sideways = { ArrowLeft: -1, ArrowRight: 1 }[key];
    if (sideways || query()) {
      mark((active + (sideways ?? (key === 'ArrowDown' ? 1 : -1)) + rows.length) % rows.length);
      return;
    }
    const from = rows[active].button.getBoundingClientRect();
    let nearest = -1;
    let least = Infinity;
    rows.forEach(({ button }, index) => {
      const box = button.getBoundingClientRect();
      const height = key === 'ArrowDown' ? box.top - from.top : from.top - box.top;
      const far = height * 10 + Math.abs(box.left - from.left);
      if (height > 4 && far < least) [least, nearest] = [far, index];
    });
    if (nearest >= 0) mark(nearest);
  }

  input.addEventListener('click', open);
  input.addEventListener('input', () => {
    only = '';
    if (isOpen()) draw(); else open();
  });
  input.addEventListener('keydown', (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return; // Alt+sol ok: tarayıcının geri tuşu
    if (event.key === 'Enter') {
      if (query()) open(); // kapalı pencerede kutuda kalan yazı da aranır
      if (isOpen() && rows[active]) pick(rows[active].item);
      else if (query()) setStatus(`Sembol bulunamadı: ${query()}`, true);
    } else if (event.key === 'Tab') {
      close();
    } else if (event.key === 'Escape' && isOpen()) {
      event.preventDefault();
      event.stopPropagation(); // büyütülmüş grafik ya da panel aynı tuşla kapanmasın
      input.value = '';
      close();
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp'
      || (isOpen() && !input.value && active >= 0 && (event.key === 'ArrowLeft' || event.key === 'ArrowRight'))) {
      event.preventDefault();
      if (isOpen()) move(event.key); else open();
    }
  });
  menu.addEventListener('mousedown', (event) => event.preventDefault()); // tıklarken kutu odağı bırakmasın
  document.addEventListener('pointerdown', (event) => { if (!slot.contains(event.target)) close(); });
  slot.addEventListener('focusout', (event) => { if (event.relatedTarget && !slot.contains(event.relatedTarget)) close(); });
  return open;
}
