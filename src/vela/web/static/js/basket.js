// Uzun Vade → Sepet (G-2312): kayıtlı sepetler, varlıklar ve payları. Kurallar sunucuda (`vela/ui/baskets.py`).

import { deleteBasket, fetchBaskets, saveBasket } from './api.js';
import { $, confirmFirst, element, resetConfirm, setBoxStatus } from './dom.js';
import { bindPageButton } from './pages.js';
import { attachSuggestions } from './symbol-suggest.js';

const KINDS = { hisse: 'Hisse', fon: 'Fon' };
const TOLERANCE = 0.05; // sunucudakiyle aynı

let baskets = [];
let draft = emptyDraft();
let symbolTable = () => new Map();
let saving = false; // aynı anda tek kayıt: geç varan eski istek yenisinin üstüne yazmasın
let version = 0; // her kayıt ve silmede artar; ondan önce istenmiş liste kullanılmaz

function emptyDraft() {
  return { oldName: null, name: '', method: 'kendi', assets: [], changed: false, edits: 0 };
}

const fromSaved = (basket) => ({
  oldName: basket.ad, name: basket.ad, method: basket.yontem, assets: basket.varliklar.map((row) => ({ ...row })), changed: false, edits: 0,
});

const shareText = (value) => value.toLocaleString('tr-TR', { maximumFractionDigits: 2 });
const equalShare = () => 100 / draft.assets.length;
const total = () => draft.assets.reduce((sum, row) => sum + (draft.method === 'esit' ? equalShare() : row.pay), 0);

function renderList() {
  const buttons = baskets.map((basket) => {
    const button = element('button', 'secenek', basket.ad);
    button.translate = false;
    button.setAttribute('aria-pressed', String(basket.ad === draft.oldName));
    button.addEventListener('click', () => open(fromSaved(basket)));
    return button;
  });
  const fresh = element('button', 'secenek', '+ Yeni sepet');
  fresh.id = 'sepet-yeni';
  fresh.setAttribute('aria-pressed', String(draft.oldName === null));
  fresh.addEventListener('click', () => { open(emptyDraft()); $('sepet-adi').focus(); });
  $('sepet-listesi').replaceChildren(...buttons, fresh);
  for (const button of $('sepet-listesi').children) button.type = 'button';
}

function assetRow(asset) {
  const info = symbolTable().get(asset.sembol);
  const row = element('tr');
  row.dataset.sembol = asset.sembol;
  const name = element('td', 'sepet-varlik');
  const title = element('span', 'satir-adi', info?.name ?? asset.sembol);
  title.title = info?.name ?? asset.sembol;
  name.append(title, element('small', '', asset.sembol));
  const share = element('td');
  if (draft.method === 'esit') {
    share.textContent = shareText(equalShare());
  } else {
    const input = element('input', 'kucuk-kontrol sayi');
    Object.assign(input, { type: 'number', min: '0', max: '100', step: 'any', value: String(asset.pay) });
    input.setAttribute('aria-label', `${asset.sembol} payı`);
    input.addEventListener('input', () => { asset.pay = Number(input.value) || 0; touched(); });
    share.append(input);
  }
  const remove = element('button', 'secenek', '×');
  remove.type = 'button';
  remove.setAttribute('aria-label', `${asset.sembol} sepetten çıkar`);
  remove.addEventListener('click', () => {
    draft.assets = draft.assets.filter((other) => other !== asset);
    touched();
    renderAssets();
  });
  const last = element('td');
  last.append(remove);
  row.append(name, element('td', 'soluk', KINDS[info?.asset_class] ?? ''), element('td', 'soluk', info?.currency ?? ''), share, last);
  return row;
}

function renderAssets() {
  $('sepet-tablosu').tBodies[0].replaceChildren(...draft.assets.map(assetRow));
  $('sepet-tablosu').hidden = draft.assets.length === 0;
  renderTotal();
}

function renderTotal() {
  const sum = total();
  const right = Math.abs(sum - 100) <= TOLERANCE;
  $('sepet-toplam').textContent = shareText(right ? 100 : sum);
  $('sepet-toplam').classList.toggle('hatali', !right);
  $('sepet-kaydet').disabled = saving || !draft.changed || !draft.assets.length || !right || !draft.name.trim();
}

function render() {
  renderList();
  $('sepet-adi').value = draft.name;
  for (const button of $('sepet-yontemi').querySelectorAll('button')) {
    button.setAttribute('aria-pressed', String(button.dataset.yontem === draft.method));
  }
  $('sepet-sil').hidden = draft.oldName === null;
  renderAssets();
}

function open(next) {
  draft = next;
  resetConfirm($('sepet-sil')); // "Silinsin mi?" önceki sepet içindi
  setBoxStatus('sepet-durum', '');
  render();
}

function touched() {
  draft.changed = true;
  draft.edits += 1;
  setBoxStatus('sepet-durum', '');
  renderTotal();
}

function addAsset(symbol) {
  $('sepet-ekle').value = '';
  const left = Math.max(0, Math.round((100 - total()) * 100) / 100);
  draft.assets.push({ sembol: symbol, pay: draft.method === 'esit' ? 0 : left });
  touched();
  renderAssets();
}

function chooseMethod(method) {
  if (method === draft.method) return;
  // Eşit paydan dönünce kutular eşit paylarla dolu başlar: boş paylardan başlanmaz.
  // Yuvarlama artığı son varlığa: 18 varlıkta 5,56'ların toplamı 100,08 olur, sepet kaydedilemezdi.
  if (method === 'kendi' && draft.assets.length) {
    const share = Math.round(equalShare() * 100) / 100;
    for (const row of draft.assets) row.pay = share;
    draft.assets.at(-1).pay = Math.round((100 - share * (draft.assets.length - 1)) * 100) / 100;
  }
  draft.method = method;
  touched();
  render();
}

/** Listeyi yeniden okur; okunamazsa eldeki liste `fix` ile düzeltilir (kayıt zaten yapıldı). */
async function refreshList(fix) {
  const asked = version;
  try {
    const found = await fetchBaskets();
    if (asked === version) baskets = found;
  } catch {
    baskets = fix(baskets);
  }
}

async function save() {
  if (saving) return;
  const sent = draft;
  const { edits, oldName } = sent;
  saving = true;
  renderTotal();
  let error = null;
  try {
    const saved = await saveBasket(sent.name.trim(), { yontem: sent.method, varliklar: sent.assets, eski_ad: oldName });
    version += 1;
    sent.oldName = saved.ad; // liste okunamasa da sepet artık bu adla kayıtlı
    sent.changed = sent.edits !== edits; // kaydedilirken yazılan değişiklik kaybolmasın
    await refreshList((rows) => [...rows.filter((row) => row.ad !== oldName && row.ad !== saved.ad), saved]);
    if (draft === sent && sent.edits === edits) draft = fromSaved(saved);
  } catch (problem) { error = problem; }
  saving = false;
  renderList();
  renderTotal();
  if (draft.oldName !== sent.oldName) return; // bu arada başka sepet açıldı
  if (error) setBoxStatus('sepet-durum', error.message, 'hata');
  else if (!draft.changed) { render(); setBoxStatus('sepet-durum', 'Kaydedildi.', 'tamam'); }
  else $('sepet-sil').hidden = false; // yazılan kutu yeniden çizilmez, imleç yerinde kalır
}

async function remove(event) {
  if (!confirmFirst(event.currentTarget, 'Silinsin mi?')) return;
  const sent = draft;
  const { edits, oldName } = sent;
  try {
    await deleteBasket(oldName);
    version += 1;
    await refreshList((rows) => rows.filter((row) => row.ad !== oldName));
    if (draft === sent && sent.edits === edits) { open(baskets.length ? fromSaved(baskets[0]) : emptyDraft()); return; }
    if (draft === sent) { sent.oldName = null; sent.changed = true; } // silinirken düzenlendi: yeni sepet olarak durur
    render();
  } catch (error) {
    setBoxStatus('sepet-durum', error.message, 'hata');
  }
}

/** Sepetleri yeniden okur (sayfa açılınca ve başka bilgisayardan gelince); kaydedilmemiş değişiklik yerinde kalır. */
export async function reloadBaskets() {
  const asked = version;
  let found;
  try {
    found = await fetchBaskets();
  } catch (error) {
    setBoxStatus('sepet-durum', error.message, 'hata');
    return;
  }
  if (asked !== version) return; // bu arada kaydedildi ya da silindi: gelen liste eskidir
  baskets = found;
  if (draft.changed) { renderList(); return; }
  const current = baskets.find((basket) => basket.ad === draft.oldName) ?? baskets[0];
  open(current ? fromSaved(current) : emptyDraft());
}

/** `getSymbols()`: sembol → bilgisi (Map). */
export function setupBasketPage({ getSymbols }) {
  symbolTable = getSymbols;
  bindPageButton('sepet', reloadBaskets);
  $('sepet-adi').addEventListener('input', (event) => { draft.name = event.target.value; touched(); });
  for (const button of $('sepet-yontemi').querySelectorAll('button')) {
    button.addEventListener('click', () => chooseMethod(button.dataset.yontem));
  }
  attachSuggestions($('sepet-ekle'), $('sepet-oneriler'), () => [...symbolTable().values()].filter((item) => (
    item.asset_class in KINDS && !draft.assets.some((row) => row.sembol === item.symbol))), addAsset);
  $('sepet-kaydet').addEventListener('click', save);
  $('sepet-sil').addEventListener('click', remove);
}
