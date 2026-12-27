// Tabloda satırın altında kayarak açılan özet (G-1820, G-1851): aynı anda tek satır açıktır. Sonuç geçmişi, Geriye dönük
// testin adayları ve takipteki stratejiler aynı davranışı kullanır; özetin içini çağıran kurar.
import { element } from './dom.js';
import { calm } from './report-window.js';

/** Özet kutusunun kayması: yüksekliği 0'dan kendi boyuna (`closing`: tersi). */
export function slide(box, closing) {
  const height = `${box.offsetHeight}px`;
  const { paddingTop, paddingBottom } = getComputedStyle(box);
  box.style.overflow = 'hidden';
  return box.animate([{ height: 0, paddingTop: 0, paddingBottom: 0 }, { height, paddingTop, paddingBottom }],
    { duration: closing ? 260 : 340, easing: 'cubic-bezier(.22,.8,.2,1)', direction: closing ? 'reverse' : 'normal' })
    .finished.catch(() => {}).then(() => { box.style.overflow = ''; });
}

/** `keyOf(satır)`: satırın anahtarı (yazı ya da undefined; aynı kaydın iki satırı olabilir). `build(anahtar)`:
 * `{node, chart?()}` ya da null (kayıt yok). Açık satırlar `acik` sınıfını, adları `aria-expanded` alır. */
export function rowSummaries({ table, keyOf, build }) {
  const body = () => table.tBodies[0];
  const rowsOf = (key) => [...body().rows].filter((row) => keyOf(row) === key);
  let open = null; // { key, row, summary }

  function mark(row, on) {
    row.classList.toggle('acik', on);
    row.querySelector('.satir-adi')?.setAttribute('aria-expanded', String(on));
  }

  function close(sliding = true) {
    const old = open;
    if (!old) return;
    open = null;
    for (const row of rowsOf(old.key)) mark(row, false);
    const drop = () => { old.row.remove(); old.summary.chart?.()?.remove(); };
    if (!sliding || calm() || !old.row.isConnected) { drop(); return; }
    old.row.inert = true;
    old.row.classList.add('kapaniyor');
    slide(old.summary.node, true).then(drop);
  }

  function show(key, { sliding = true, scroll = true } = {}) {
    const rows = rowsOf(key);
    const summary = rows.length ? build(key) : null;
    if (!summary) return;
    const cell = element('td', 'ozet-hucresi');
    cell.colSpan = table.tHead.rows[0].cells.length;
    const holder = element('tr', 'ozet-satiri');
    holder.append(cell);
    rows.at(-1).after(holder);
    cell.append(summary.node);
    open = { key, row: holder, summary };
    for (const row of rows) mark(row, true);
    if (sliding && !calm()) slide(summary.node, false);
    if (scroll) rows[0].scrollIntoView({ block: 'nearest' });
  }

  return {
    key: () => open?.key ?? null,
    node: () => open?.summary.node ?? null,
    close,
    show,
    toggle(key) {
      const same = open?.key === key;
      close();
      if (!same) show(key);
    },
    /** Satırları yeniden çizer. Açık özet yerinden çıkarılmaz (içinde yazılan ad ve odak kalır); satırı kalmadıysa kapanır. */
    draw(rows) {
      if (open && !rows.some((row) => keyOf(row) === open.key)) close(false);
      for (const row of rows) if (row.querySelector('.satir-adi')) mark(row, false);
      if (!open) {
        body().replaceChildren(...rows);
        return;
      }
      const own = rows.filter((row) => keyOf(row) === open.key);
      for (const row of own) mark(row, true);
      const next = rows.indexOf(own.at(-1)) + 1;
      for (const row of [...body().rows]) if (row !== open.row) row.remove();
      open.row.before(...rows.slice(0, next));
      open.row.after(...rows.slice(next));
    },
  };
}
