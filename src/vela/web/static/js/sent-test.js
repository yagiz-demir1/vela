// G-1263: Sonuç geçmişinden başka test sayfasına gönderilen strateji. Sayfanın üstünde nereden geldiği görünür;
// test, o sonucun kendi varsayımlarıyla yapılır (kullanıcının ⚙ seçimi değişmez) ve kaynağıyla birlikte kaydedilir.
// Gönderilen: `{origin, label, code, assumptions, risk, cost, start, symbols, universe, discovery, discoveryName}`.
import { assumptionsLabel } from './assumptions.js';
import { $, element } from './dom.js';
import { riskLabel } from './risk.js';

// Sunucudaki `Assumptions` modelinin alanları; kayıttaki öteki alanlar (risk, vergi, karşılaştırma) istekte reddedilir.
const FIELDS = ['execution', 'borrow_bps', 'currency', 'cash', 'costs', 'shorts', 'limits'];
const shown = new Map(); // sayfa öneki → { sent, restore }

/** Test isteğine eklenecek alanlar; `sent` yoksa boş (sayfanın kendi seçimi geçerli). */
export function sentFields(sent) {
  if (!sent) return {};
  const stored = Object.entries(sent.assumptions ?? {}).filter(([key]) => FIELDS.includes(key));
  return { origin: sent.origin, assumptions: Object.fromEntries(stored) }; // eski oturumda kayıt yok: eski hesap
}

/** Kutuya değer yazar; dönen işlev eskisini geri koyar. `undefined`: kutuya dokunulmaz. */
function fillInput(id, value) {
  const input = $(id);
  if (!input || value === undefined) return () => {};
  const before = input.value;
  input.value = value ?? '';
  return () => { input.value = before; };
}

function banner(sent, notes, onCancel) {
  const title = element('div', 'gonderilen-baslik');
  const name = element('strong', '', sent.label);
  name.translate = false;
  const cancel = element('button', 'dugme kucuk-dugme', 'Vazgeç');
  cancel.type = 'button';
  cancel.dataset.islem = 'vazgec';
  cancel.title = 'Gönderilen stratejiyi bırak, sayfanın önceki seçimine dön';
  cancel.addEventListener('click', onCancel);
  title.append(element('span', '', 'Sonuç geçmişinden:'), name, cancel);
  const label = sent.assumptions ? assumptionsLabel(sent.assumptions) : 'eski hesap (kapanışta işlem, nakit faizsiz)';
  const rules = element('p', '', 'Test o sonucun varsayımlarıyla yapılır; ⚙ seçimin değişmez: ');
  rules.append(element('span', '', label));
  return [title, rules, ...notes.map((text) => element('p', '', text))];
}

/** Sayfanın gönderilen stratejisini gösterir (`null`: bırakır, kutular eski haline döner). Aynı strateji yeniden
 * verilirse dokunmaz: bu arada kullanıcının değiştirdiği kutular kalır. `fill`: sayfanın kendi alanlarını doldurup
 * geri alma işlevi döndürür; `false` dönerse semboller seçilememiştir. */
export function showSent(prefix, sent, { onCancel, fill = () => () => {}, riskSupported = false } = {}) {
  const before = shown.get(prefix);
  if ((before?.sent ?? null) === (sent ?? null)) return;
  before?.restore();
  shown.delete(prefix);
  const box = $(`${prefix}-gonderilen`);
  box.hidden = !sent;
  if (!sent) return;
  const inputs = [fillInput(`${prefix}-maliyet`, sent.cost), fillInput(`${prefix}-baslangic`, sent.start)];
  const filled = fill(sent);
  const notes = [];
  if (filled === false) notes.push('O sonucun sembolleri burada seçilemedi: test edilecek sembolleri kendin seç.');
  if (sent.risk && !riskSupported) notes.push(`Risk kuralları bu sayfada uygulanmaz: ${riskLabel(sent.risk)}`);
  if (sent.start && !$(`${prefix}-baslangic`)) notes.push('Seçilen başlangıç günü çapraz testte uygulanmaz.');
  box.replaceChildren(...banner(sent, notes, onCancel));
  shown.set(prefix, { sent, restore: () => { for (const undo of [...inputs, filled || (() => {})]) undo(); } });
}
