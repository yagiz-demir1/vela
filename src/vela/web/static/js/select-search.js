// Uzun listelerde yazarak arama (G-473, 12.12): <select> yerinde kalır, önüne küçük bir arama kutusu gelir.
// Yazdıkça eşleşmeyen seçenekler gizlenir ve ilk eşleşen seçilir; kutu boşalınca bütün liste döner. Liste kutusunu
// okuyan kod değişmez (değer yine <select>'tedir, seçim değişince "change" olayı çıkar).

import { element } from './dom.js';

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
