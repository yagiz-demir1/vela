// Seçenek düğmeleri, renk noktaları ve kayarak açılan satır (G-1901): Başlıklar, Haber arşivi, Tarayıcı ve Faktör testleri.

import { $, element } from './dom.js';
import { ownText } from './event-parts.js';

export function dot(color) {
  const node = element('i', 'arsiv-nokta');
  node.style.setProperty('--renk', color);
  return node;
}

export function pressButton(pressed, onClick, ...content) {
  const button = element('button');
  button.type = 'button';
  button.setAttribute('aria-pressed', String(pressed));
  button.append(...content);
  button.addEventListener('click', onClick);
  return button;
}

/** Seçenek düğmeleri: `items` [{ code, title, n }], `color(code)` verilirse adın başında noktayla. */
export function optionList(items, { chosen, onPick, numberText, color = null, translate = true }) {
  const box = element('div', 'arsiv-secenekler');
  box.append(...items.map((item) => {
    const name = element('span', '', item.title);
    name.title = item.title;
    name.translate = translate; // kaynak adı veridir
    const button = pressButton(item.code === chosen, () => onPick(item.code === chosen ? '' : item.code),
      ...(color ? [dot(color(item.code))] : []), name, ownText('small', '', numberText(item.n)));
    button.dataset.kod = item.code;
    return button;
  }));
  return box;
}

/** `section` sayfasının kayan satırını (`<section>-panel`) `content` ile açar, null ile kapatır; `name` hangi düğmenin açtığıdır. */
export function showPanel(section, name, content) {
  for (const button of document.querySelectorAll(`#${section} [data-panel]`)) {
    button.setAttribute('aria-expanded', String(button.dataset.panel === name));
  }
  const panel = $(`${section}-panel`);
  panel.classList.toggle('acik', Boolean(content));
  if (!content) return; // içerik kapanırken görünür kalsın
  const inside = element('div', 'arsiv-ic');
  inside.append(content);
  panel.firstElementChild.replaceChildren(inside);
}

/** İçerikleri sayfada hazır duran (`data-icerik`) kayan satır: `name` içeriğini açar, boşsa kapatır. */
export function pickPanel(section, name) {
  for (const button of document.querySelectorAll(`#${section} [data-panel]`)) {
    button.setAttribute('aria-expanded', String(button.dataset.panel === name));
  }
  const panel = $(`${section}-panel`);
  panel.classList.toggle('acik', Boolean(name));
  if (!name) return; // içerik kapanırken görünür kalsın
  for (const part of panel.querySelectorAll('[data-icerik]')) part.hidden = part.dataset.icerik !== name;
}

/** `pickPanel` satırının düğmeleri: basınca içerik açılır, açıkken basınca kapanır. */
export function bindPanel(section) {
  for (const button of document.querySelectorAll(`#${section} [data-panel]`)) {
    button.addEventListener('click', () => pickPanel(section, button.getAttribute('aria-expanded') === 'true' ? '' : button.dataset.panel));
  }
}
