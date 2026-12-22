// Satırları sürükleyerek ya da Alt+↑ / Alt+↓ ile sıralama (G-890 izleme listesi, G-895 liste düğmeleri).
// Satırlar `container` içinde yan yana duran, `draggable` işaretli öğelerdir; yeri değişince `onSort` çağrılır.

export function sortableRows(container, { selector, onSort, enabled = () => true }) {
  let dragged = null; // sürüklenen satır
  const target = (event) => (dragged?.isConnected ? event.target.closest(selector) : null);
  const inLowerHalf = (event, row) => {
    const box = row.getBoundingClientRect();
    return event.clientY > box.top + box.height / 2;
  };
  const clearDropMarks = () => {
    for (const row of container.querySelectorAll('.birak-ust, .birak-alt')) row.classList.remove('birak-ust', 'birak-alt');
  };
  container.addEventListener('dragstart', (event) => {
    dragged = event.target.closest?.(selector) ?? null;
    if (!dragged) return;
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('application/x-vela-satir', '1'); // metin değil: metin kutusuna yapışmaz
    dragged.classList.add('suruklenen');
  });
  container.addEventListener('dragover', (event) => {
    const row = target(event);
    if (!row) return;
    event.preventDefault(); // bırakmaya izin ver
    clearDropMarks();
    if (row !== dragged) row.classList.add(inLowerHalf(event, row) ? 'birak-alt' : 'birak-ust');
  });
  container.addEventListener('drop', (event) => {
    const row = target(event);
    if (!row) return;
    event.preventDefault();
    if (row === dragged) return;
    if (inLowerHalf(event, row)) row.after(dragged); else row.before(dragged);
    onSort();
  });
  container.addEventListener('dragend', () => {
    clearDropMarks();
    dragged?.classList.remove('suruklenen');
    dragged = null;
  });
  container.addEventListener('keydown', (event) => {
    if (!event.altKey || !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
    const row = event.target.closest(selector);
    if (!row || !enabled()) return;
    event.preventDefault();
    const focused = event.target;
    const other = event.key === 'ArrowUp' ? row.previousElementSibling : row.nextElementSibling;
    if (!other?.matches(selector)) return;
    if (event.key === 'ArrowUp') other.before(row); else other.after(row);
    focused.focus(); // satır taşınınca odak kaybolur
    onSort();
  });
}
