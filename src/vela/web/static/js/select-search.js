// Uzun listelerde yazarak arama (G-473, 12.12): <select> yerinde kalır, önüne küçük bir arama kutusu gelir.
// Yazdıkça eşleşmeyen seçenekler gizlenir ve ilk eşleşen seçilir; kutu boşalınca bütün liste döner. Liste kutusunu
// okuyan kod değişmez (değer yine <select>'tedir, seçim değişince "change" olayı çıkar).

import { element } from './dom.js';
import { t } from './i18n.js';

/** Karşılaştırma biçimi: küçük harf, Türkçe harfler sadeleşir ("ENERJİ" = "enerji", "ı" = "i", "ş" = "s"). */
export const fold = (text) => String(text).toLocaleLowerCase('tr').replaceAll('ı', 'i').normalize('NFD').replace(/[\u0300-\u036f]/g, '');

function apply(select, input) {
  const words = fold(input.value).split(/\s+/).filter(Boolean);
  let first = null;
  let byCode = null; // kodu aramayla başlayan seçenek öne alınır ("thy" → THYAO)
  for (const option of select.options) {
    const text = fold(`${option.textContent} ${option.value}`);
    const match = words.every((word) => text.includes(word));
    option.hidden = !match;
    if (!match || !words.length || !option.value) continue;
    first ??= option;
    if (!byCode && fold(option.value.split(':').pop()).startsWith(words[0])) byCode = option;
  }
  for (const group of select.querySelectorAll('optgroup')) group.hidden = [...group.children].every((option) => option.hidden);
  const pick = byCode ?? first;
  input.classList.toggle('bos', words.length > 0 && !pick); // eşleşme yok: seçim değişmez
  if (pick && select.value !== pick.value) {
    select.value = pick.value;
    select.dispatchEvent(new Event('change', { bubbles: true }));
  }
}

/** Liste kutusunun önüne arama kutusu ekler (ikinci çağrı yenisini eklemez). Liste yeniden doldurulunca arama silinir. */
export function searchable(select) {
  if (select.previousElementSibling?.classList.contains('secim-ara')) return;
  const input = element('input', 'kucuk-kontrol secim-ara');
  input.type = 'search';
  input.placeholder = 'ara…';
  input.title = 'Yazdıkça liste daralır ve ilk eşleşen seçilir: kod ya da ad ile aranır. Boş bırakınca bütün liste döner.';
  input.setAttribute('aria-label', 'Listede ara');
  if (select.id) input.id = `${select.id}-ara`;
  input.disabled = select.disabled;
  input.addEventListener('input', () => apply(select, input));
  input.addEventListener('keydown', (event) => {
    if (event.key !== 'ArrowDown' && event.key !== 'Enter') return;
    event.preventDefault(); // seçim yapıldı: klavye listeye geçer
    select.focus();
  });
  // Seçim başka yerden değiştiyse (örnek soru, "Zincire aktar") seçili seri gizli kalmış olabilir: listeye gelince
  // eski arama silinir ve bütün liste döner. Eşleşmesi olmayan aramadan sonra da boş liste yerine hepsi açılır.
  const stale = () => {
    if (!select.selectedOptions[0]?.hidden) return;
    input.value = '';
    apply(select, input);
  };
  select.addEventListener('mousedown', stale);
  select.addEventListener('focus', stale);
  new MutationObserver((changes) => {
    input.disabled = select.disabled;
    if (changes.some((change) => change.type === 'childList')) { input.value = ''; input.classList.remove('bos'); }
  }).observe(select, { childList: true, attributes: true, attributeFilter: ['disabled'] });
  select.before(input);
}

let boxes = 0;

/** Liste kutusunun yerine tek kutu (G-1644): seçili olanı gösterir, tıklayınca gruplu liste açılır, yazdıkça daralır.
 * Değer yine (gizlenen) <select>'tedir; seçilince "change" olayı çıkar. */
export function singleBox(select) {
  const box = element('span', 'tek-kutu');
  const input = element('input', 'kucuk-kontrol');
  const list = element('div', 'tek-kutu-listesi');
  list.id = `tek-kutu-${boxes += 1}`;
  list.setAttribute('role', 'listbox');
  input.type = 'text';
  input.autocomplete = 'off';
  input.spellcheck = false;
  input.title = 'Yazarak ara ya da listeden seç.';
  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-label', select.getAttribute('aria-label'));
  input.setAttribute('aria-controls', list.id);
  const text = (option) => (option.translate ? t(option.textContent) : option.textContent);
  const showChosen = () => { input.value = select.selectedOptions[0] ? text(select.selectedOptions[0]) : ''; };
  const choices = () => [...list.querySelectorAll('button')];
  const mark = (button) => {
    for (const item of choices()) item.setAttribute('aria-selected', String(item === button));
    if (button) input.setAttribute('aria-activedescendant', button.id);
    else input.removeAttribute('aria-activedescendant');
    button?.scrollIntoView({ block: 'nearest' });
  };
  const close = () => {
    list.hidden = true;
    list.replaceChildren();
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
    showChosen();
  };
  const pick = (value) => {
    const changed = select.value !== value;
    select.value = value;
    close();
    if (changed) select.dispatchEvent(new Event('change', { bubbles: true }));
  };
  const row = (option) => {
    const button = element('button', '', option.textContent);
    button.type = 'button';
    button.tabIndex = -1;
    button.id = `${list.id}-${option.index}`;
    button.dataset.deger = option.value;
    if (!option.translate) button.translate = false;
    button.setAttribute('role', 'option');
    button.addEventListener('click', () => pick(option.value));
    return button;
  };
  const show = (query) => {
    const words = fold(query).split(/\s+/).filter(Boolean);
    const wanted = (option) => words.every((word) => fold(`${text(option)} ${option.value}`).includes(word));
    const parts = [...select.children].flatMap((node) => {
      const options = (node.tagName === 'OPTGROUP' ? [...node.children] : [node]).filter(wanted).map(row);
      return options.length && node.tagName === 'OPTGROUP' ? [element('span', 'kucuk-baslik', node.label), ...options] : options;
    });
    list.replaceChildren(...(parts.length ? parts : [element('span', 'soluk-not', 'Eşleşen gösterge yok.')]));
    list.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    // Yazınca adı ya da kodu yazıyla başlayan öne çıkar ("sma" → SMA); açılışta seçili olan.
    const starts = (button) => button.dataset.deger.startsWith(words[0]) || fold(button.textContent).startsWith(words[0]);
    mark(words.length ? choices().find(starts) ?? choices()[0] : choices().find((button) => button.dataset.deger === select.value));
  };
  const open = () => {
    if (!list.hidden) return;
    show('');
    input.select(); // yazınca eski ad silinir
  };
  input.addEventListener('focus', open);
  input.addEventListener('click', open);
  input.addEventListener('input', (event) => {
    event.stopPropagation(); // yarım yazı koşulun değişmesi değildir
    show(input.value);
  });
  input.addEventListener('blur', close);
  list.addEventListener('mousedown', (event) => event.preventDefault()); // tıklarken kutu odağı bırakmasın
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Tab') return;
    if (list.hidden) {
      if (event.key === 'ArrowDown') { event.preventDefault(); open(); }
      return;
    }
    const buttons = choices();
    const at = buttons.findIndex((button) => button.getAttribute('aria-selected') === 'true');
    if ((event.key === 'ArrowDown' || event.key === 'ArrowUp') && buttons.length) {
      event.preventDefault();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      mark(buttons[at < 0 ? 0 : (at + step + buttons.length) % buttons.length]);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      if (at >= 0) pick(buttons[at].dataset.deger);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      close();
    }
  });
  select.addEventListener('change', showChosen);
  new MutationObserver(showChosen).observe(select, { childList: true });
  select.hidden = true;
  select.before(box);
  box.append(input, list, select);
  close();
}
