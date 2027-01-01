// Sütun başlığına basınca sıralanan tablo (G-1992): ikinci basış yönü çevirir; `reset` geliş sırasına döner.

import { sortScanResults } from './scan-sort.js';

/** `columns`: başlık sırasıyla alan adı ya da satırdan değer okuyan işlev; boşsa sütun sıralanmaz. `ascending`: ilk
 * basışta küçükten büyüğe dizilen sütunların sırası. `onChange` tabloyu yeniden çizer. */
export function sortableTable(table, columns, { ascending = [0], onChange }) {
  const heads = [...table.querySelectorAll('thead th')];
  let [active, descending] = [-1, false];
  const mark = () => heads.forEach((head, index) => {
    if (index === active) head.setAttribute('aria-sort', descending ? 'descending' : 'ascending');
    else head.removeAttribute('aria-sort');
  });
  const pick = (index) => {
    descending = active === index ? !descending : !ascending.includes(index);
    active = index;
    mark();
    onChange();
  };
  heads.forEach((head, index) => {
    if (!columns[index]) return;
    head.classList.add('siralanir');
    head.tabIndex = 0;
    head.addEventListener('click', () => pick(index));
    head.addEventListener('keydown', (event) => { if (event.key === 'Enter') pick(index); });
  });
  return {
    reset() { active = -1; mark(); },
    sort: (rows) => (active < 0 ? rows : sortScanResults(rows, columns[active], descending)),
  };
}
