import { element } from './dom.js';

/** Ülke bayrağı (G-1800). Windows bayrak emojisi göstermediği için resimdir; ülke adda yazdığından süs sayılır. */
export function flag(country) {
  const image = element('img', 'bayrak');
  image.src = `/static/vendor/bayrak/${country}.svg`;
  image.alt = '';
  return image;
}
