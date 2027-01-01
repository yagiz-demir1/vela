// G-1263: Sonuç geçmişinden başka test sayfasına gönderilen strateji. Sayfanın üstünde nereden geldiği görünür;
// test, o sonucun kendi varsayımlarıyla yapılır (kullanıcının ⚙ seçimi değişmez) ve kaynağıyla birlikte kaydedilir.
// Geriye dönük testte kurulan koşullar da böyle gönderilir (G-1642); onların kaynak kaydı (`origin`) yoktur.
// Gönderilen: `{origin, label, code, assumptions, risk, cost, start, symbols, universe, discovery, discoveryName}`.
import { assumptionsLabel } from './assumptions.js';
import { $, element, tipMark } from './dom.js';
import { riskLabel } from './risk.js';

// Sunucudaki `Assumptions` modelinin alanları; kayıttaki öteki alanlar (risk, vergi, karşılaştırma) istekte reddedilir.
const FIELDS = ['execution', 'borrow_bps', 'currency', 'cash', 'costs', 'shorts', 'limits'];
const shown = new Map(); // sayfa öneki → { sent, restore }

/** Test isteğine eklenecek alanlar; `sent` yoksa boş (sayfanın kendi seçimi geçerli). */
export function sentFields(sent) {
  return sent?.origin ? { origin: sent.origin, assumptions: carried(sent) } : {}; // eski oturumda kayıt yok: eski hesap
}

const carried = ({ assumptions }) => Object.fromEntries(Object.entries(assumptions ?? {}).filter(([key]) => FIELDS.includes(key)));
/** Kayıtta olup öteki testlerde bulunmayan ayarlar: karşılaştırma, vergi, final sınırı. */
const LEFT_OUT = { benchmark_label: 'karşılaştırma seçimi', tax: 'vergi ve fon gideri', final_boundary: 'final sınırı' };

/** Kutuya değer yazar; dönen işlev eskisini geri koyar. `undefined`: kutuya dokunulmaz. */
function fillInput(id, value) {
  const input = $(id);
  if (!input || value === undefined) return () => {};
  const before = input.value;
  input.value = value ?? '';
  return () => { input.value = before; };
}

function banner(sent, notes, warnings, onCancel) {
  const title = element('div', 'gonderilen-baslik');
  const name = element('strong', '', sent.label);
  name.translate = false;
  const cancel = element('button', 'dugme kucuk-dugme', 'Vazgeç');
  cancel.type = 'button';
  cancel.dataset.islem = 'vazgec';
  cancel.title = 'Gönderilen stratejiyi bırak, sayfanın önceki seçimine dön';
  cancel.addEventListener('click', onCancel);
  const about = notes.map((text) => element('span', '', text));
  if (sent.origin) { // G-1642: kurulan koşullarda varsayımlar zaten kullanıcının seçimidir
    const rules = element('span', '', 'Test o sonucun varsayımlarıyla yapılır; kendi seçimin değişmez: ');
    rules.append(element('span', '', sent.assumptions ? assumptionsLabel({ ...carried(sent), execution_label: sent.assumptions.execution_label })
      : 'eski hesap (kapanışta işlem, nakit faizsiz)'));
    about.unshift(rules);
  }
  title.append(element('span', '', sent.origin ? 'Sonuç geçmişinden:' : 'Kendi koşullarından:'), name, ...(about.length ? [tipMark(...about)] : []), cancel);
  return [title, ...warnings.map((text) => element('p', '', text))];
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
  const warnings = []; // kullanıcının yapması gereken: yazı olarak durur, ötekiler "?"te
  const left = Object.keys(LEFT_OUT).filter((key) => sent.assumptions?.[key]).map((key) => LEFT_OUT[key]);
  if (left.length) notes.push(`Taşınmayan ayarlar: ${left.join(' · ')}`);
  if (sent.period) notes.push(sent.period);
  if (filled === false) warnings.push('O sonucun sembolleri burada seçilemedi: test edilecek sembolleri kendin seç.');
  if (sent.risk && !riskSupported) notes.push(`Risk kuralları bu sayfada uygulanmaz: ${riskLabel(sent.risk)}`);
  if (sent.start && !$(`${prefix}-baslangic`)) notes.push('Seçilen başlangıç günü çapraz testte uygulanmaz.');
  box.replaceChildren(...banner(sent, notes, warnings, onCancel));
  shown.set(prefix, { sent, restore: () => { for (const undo of [...inputs, filled || (() => {})]) undo(); } });
}
