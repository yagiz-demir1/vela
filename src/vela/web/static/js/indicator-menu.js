// G-1685…G-1688: büyük gösterge penceresi. Üstte arama ve "Kendin yap", solda simgeli kategori listesi, sağda
// kategorilere bölünmüş liste. Gösterge düğmelerini ve aramayı indicator-panel.js kurar.
import { element, span } from './dom.js';

const SVG = 'http://www.w3.org/2000/svg';

const ICONS = {
  'Kendi göstergelerim': 'M9 2l2 5 5 .5-4 3.5 1.500 5L9 13l-4.500 3 1.500-5-4-3.500L7 7z',
  'Hareketli ortalamalar': 'M2 12c3-7 6 3 9-2s3-5 5-5',
  Trend: 'M2 14l5-5 3 3 6-8M11 4h5v5',
  Momentum: 'M10 2l-6 9h5l-1 7 6-9H9z',
  'Fiyat yapısı': 'M5 3v3M5 14v3M3 6h4v8H3zM13 2v3M13 12v3M11 5h4v7h-4z',
  'Piyasanın geneli': 'M9 2a7 7 0 100 14A7 7 0 009 2zM2 9h14M9 2c3 3 3 11 0 14M9 2c-3 3-3 11 0 14',
  Hacim: 'M3 16V9M7 16V4M11 16v-5M15 16V7',
  'Oynaklık ve kanallar': 'M2 6c4-5 8 4 14-1M2 14c4-5 8 4 14-1',
  'Destek ve direnç': 'M2 4h14M2 14h14M4 11l3-4 3 3 4-4',
  'Topluluk göstergeleri': 'M6 8a3 3 0 100-6 3 3 0 000 6zM1 16c0-6 10-6 10 0M13 8a2.500 2.500 0 100-5M13 11c3 0 4 2 4 5',
  'Faiz ve enflasyon': 'M4 14L14 4M5 6.500a1.500 1.500 0 100-3 1.500 1.500 0 000 3zM13 14.500a1.500 1.500 0 100-3 1.500 1.500 0 000 3z',
  'Tahvil getirisi ve petrol': 'M9 2c3 4 5 6 5 9a5 5 0 01-10 0c0-3 2-5 5-9z',
  'Finansal oranlar': 'M4 2h10v14H4zM7 6h4M7 9h4M7 12h4',
  Makro: 'M2 7l7-4 7 4M4 8v6M9 8v6M14 8v6M2 16h14',
  'Hazır ikililer': 'M7 5a4 4 0 100 8 4 4 0 000-8zM11 5a4 4 0 110 8 4 4 0 010-8z',
  'Diğer': 'M4 9h.01M9 9h.01M14 9h.01',
};

/** Sınıflı öğe, alt öğeleriyle. */
const node = (tag, className, ...children) => {
  const made = element(tag, className);
  made.append(...children);
  return made;
};

function icon(title) {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', '0 0 18 18');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(SVG, 'path');
  path.setAttribute('d', ICONS[title] || ICONS['Diğer']);
  svg.append(path);
  return svg;
}

/** Pencereyi kurar. `sections`: `{ title, buttons }`. Döner: `refresh()` (arama sonrası sol liste ve sayılar). */
export function buildIndicatorWindow(menu, { search, write, sections, empty }) {
  const list = node('div', 'gm-liste');
  const side = node('nav', 'gm-yan');
  let picked = null; // tıklanan kategori: liste sonunda en üste gelemese de işaretli kalır
  let pickedAt = 0;

  const entries = sections.map(({ title, buttons }) => {
    const box = node('div', 'menu-grup',
      node('div', 'menu-grup-basligi', icon(title), span('', title)), ...buttons);
    const count = span('gm-sayi');
    const link = node('button', 'gm-kategori', icon(title), span('gm-ad', title), count);
    link.type = 'button';
    link.title = title;
    const entry = { box, link, count, buttons };
    link.onclick = () => {
      list.scrollTop += box.getBoundingClientRect().top - list.getBoundingClientRect().top;
      picked = entry;
      pickedAt = list.scrollTop;
      mark(entry);
    };
    list.append(box);
    side.append(link);
    return entry;
  });
  list.append(empty);

  function mark(active) {
    for (const entry of entries) entry.link.classList.toggle('active', entry === active);
  }

  function current() {
    if (picked && !picked.box.hidden && Math.abs(list.scrollTop - pickedAt) < 2) return picked;
    picked = null;
    const limit = list.getBoundingClientRect().top + 24;
    const shown = entries.filter((entry) => !entry.box.hidden);
    // Sona gelindiyse kısa son bölüm en üste çıkamaz; o işaretlenir.
    if (list.scrollTop + list.clientHeight >= list.scrollHeight - 1) return shown[shown.length - 1];
    return shown.filter((entry) => entry.box.getBoundingClientRect().top <= limit).pop() || shown[0];
  }

  list.addEventListener('scroll', () => mark(current()));
  menu.replaceChildren(node('div', 'gm-ust', search, write), node('div', 'gm-alt', side, list));

  return function refresh() {
    for (const entry of entries) {
      const found = entry.buttons.filter((button) => !button.hidden).length;
      entry.box.hidden = entry.link.hidden = found === 0;
      entry.count.textContent = String(found);
    }
    picked = null;
    list.scrollTop = 0;
    mark(entries.find((entry) => !entry.box.hidden));
  };
}
