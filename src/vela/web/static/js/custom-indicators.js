// Kendi göstergesi editörü (06.12): Python'la gösterge yazılır, denenir, kaydedilir ve grafiğe eklenir.
// Hesap G-132 (`vela.indicators.custom`); kod sunucuda ayrı süreçte çalışır. Kayıtlı göstergeler Göstergeler
// menüsünde ★ ile durur ve yerleşik göstergeler gibi ayarlanır (indicator-panel.js).

import {
  fetchCustomIndicators, fetchCustomIndicator, saveCustomIndicator, deleteCustomIndicator, tryCustomIndicator,
} from './api.js';
import { $, confirmFirst, setBoxStatus } from './dom.js';
import { state } from './state.js';
import { addIndicator, reloadIndicatorDefs, setCustomEditorOpener } from './indicator-panel.js';
import { locale } from './i18n.js';
import { localCode } from './code-notes.js';

const TEMPLATE = `@gosterge(ad="Yumuşak RSI", parametreler={"n": 14, "yumusatma": 3}, panel="alt", seviyeler=[30, 70])
def yumusak_rsi(f, g, p):
    # RSI'ın son p.yumusatma gününün ortalaması
    return g.rsi(p.n).rolling(p.yumusatma).mean()
`;

const editor = { file: null, code: '' }; // code: dosyadan okunan hâli

function setStatus(text, kind) {
  setBoxStatus('gosterge-editor-durum', text, kind);
}

async function fillSaved(selected = '') {
  const select = $('gosterge-editor-kayitli');
  let items = [];
  try {
    items = await fetchCustomIndicators();
  } catch (error) {
    setStatus(error.message, 'hata');
  }
  select.replaceChildren(new Option('Yeni gösterge', ''), ...items.map((item) => new Option(item.name, item.file)));
  select.value = selected;
}

function showFile(file) {
  editor.file = file || null;
  $('gosterge-editor-sil').hidden = !file;
}

async function openSaved(file) {
  if (!file) {
    $('gosterge-kodu').value = localCode(TEMPLATE);
    showFile(null);
    setStatus('');
    return;
  }
  try {
    const item = await fetchCustomIndicator(file);
    $('gosterge-kodu').value = item.code;
    editor.code = $('gosterge-kodu').value;
    showFile(file);
    setStatus('');
  } catch (error) {
    setStatus(error.message, 'hata');
  }
}

function number(value) {
  return value === null || value === undefined ? '–' : value.toLocaleString(locale(), { maximumFractionDigits: 4 });
}

async function tryCode() {
  setStatus(`${state.symbol} üzerinde deneniyor…`, 'calisiyor');
  try {
    const result = await tryCustomIndicator($('gosterge-kodu').value, state.symbol, state.timeframe);
    const values = result.outputs.map((name) => `${name} = ${number(result.last[name])}`).join(', ');
    let text = `Çalıştı: ${result.name} (${result.panel === 'fiyat' ? 'fiyatın üstünde' : 'alt panelde'}). `
      + `${result.date} değeri: ${values}.`;
    if (result.lookahead) {
      text += ` Uyarı: ${result.lookahead} günde geleceğe bakıyor (ilk ${result.lookahead_first}); `
        + 'o günlerin değeri sonraki verilere göre değişiyor.';
    }
    setStatus(text, result.lookahead ? 'hata' : 'tamam');
  } catch (error) {
    setStatus(error.message, 'hata');
  }
}

async function save(button) {
  const code = $('gosterge-kodu').value;
  setStatus('Kaydediliyor…', 'calisiyor');
  try {
    let saved;
    try {
      saved = await saveCustomIndicator(code, false);
    } catch (error) {
      // Aynı adla kayıt var: ikinci basışta üstüne yazılır (iki basışlı onay).
      if (error.status !== 409) throw error;
      if (!confirmFirst(button, 'Üstüne yaz?')) {
        setStatus(`${error.message}. Üstüne yazmak için tekrar bas.`, 'hata');
        return;
      }
      saved = await saveCustomIndicator(code, true);
    }
    showFile(saved.file);
    editor.code = $('gosterge-kodu').value;
    await fillSaved(saved.file);
    await reloadIndicatorDefs();
    await addIndicator(`ozel:${saved.file}`);
    setStatus(`Kaydedildi ve grafiğe eklendi: ${saved.name}. Göstergeler menüsünde ★ ile duruyor.`, 'tamam');
  } catch (error) {
    setStatus(error.message, 'hata');
  }
}

async function remove(button) {
  if (!editor.file || !confirmFirst(button, 'Emin misin?')) return;
  try {
    await deleteCustomIndicator(editor.file);
    await fillSaved('');
    await openSaved('');
    await reloadIndicatorDefs();
    setStatus('Silindi.', 'tamam');
  } catch (error) {
    setStatus(error.message, 'hata');
  }
}

/** G-982: hesaptan gelen `files` değişti; editörde açık olan eski kod yenisinin üstüne yazılmasın. */
export async function refreshEditor(files) {
  await fillSaved(editor.file ?? '');
  if (!files.includes(editor.file)) return;
  if ($('gosterge-kodu').value === editor.code) {
    const { file } = editor;
    await openSaved([...$('gosterge-editor-kayitli').options].some((option) => option.value === file) ? file : '');
  } else {
    setStatus('Bu gösterge başka bilgisayarda değişti. Kaydedersen onun yerine buradaki kod geçer.', 'hata');
  }
}

/** Editörü açar: gösterge menüsünden ve "Kalıplarla backtest"teki "Yeni gösterge yaz"dan (G-1641). */
export async function openIndicatorEditor() {
  await fillSaved(editor.file ?? '');
  if (!$('gosterge-kodu').value) $('gosterge-kodu').value = localCode(TEMPLATE);
  $('gosterge-editoru').showModal();
  $('gosterge-kodu').focus();
}

export function setupCustomIndicatorEditor() {
  setCustomEditorOpener(openIndicatorEditor);
  $('gosterge-editor-kayitli').addEventListener('change', (event) => openSaved(event.target.value));
  $('gosterge-editor-dene').addEventListener('click', tryCode);
  $('gosterge-editor-kapat').addEventListener('click', () => $('gosterge-editoru').close());
  $('gosterge-editor-sil').addEventListener('click', (event) => remove(event.currentTarget));
  $('gosterge-editor-formu').addEventListener('submit', (event) => {
    event.preventDefault();
    save($('gosterge-editor-kaydet'));
  });
  // Kod alanında Tab girinti yapar (odak dışarı kaçmasın).
  $('gosterge-kodu').addEventListener('keydown', (event) => {
    if (event.key !== 'Tab' || event.shiftKey) return;
    event.preventDefault();
    const area = event.target;
    const { selectionStart: start, selectionEnd: end } = area;
    area.setRangeText('    ', start, end, 'end');
  });
}
