// Açılış ekranı (G-922, Yağız 20.12): program son kalınan ekranla ya da kullanıcının seçtiği sabit ekranla açılır.
// Ekran = sembol + zaman dilimi + sekme (grafik/finansallar) + açık sayfa. Adres boşken uygulanır (Vela.exe penceresi
// ve adressiz açılan sayfa); adreste sembol varsa ya da sayfa yenilendiyse adres geçerlidir.
// Saklama: `vela.acilis.*` anahtarları, diğer ayarlar gibi dosyaya da yazılır (kalici.js).
import { $ } from './dom.js';
import { state } from './state.js';
import { timeframeByCode } from './timeframes.js';
import { currentPage, isPage } from './pages.js';

const MODE_KEY = 'vela.acilis.tur'; // 'son' (varsayılan) ya da 'sabit'
const LAST_KEY = 'vela.acilis.son';
const FIXED_KEY = 'vela.acilis.sabit';

function read(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function write(key, value) {
  if (read(key) === value) return; // her kayıt dosyaya da gider; değişmeyen yazılmaz
  try { localStorage.setItem(key, value); } catch { /* saklama kapalı: program varsayılan ekranla açılır */ }
}

const startMode = () => (read(MODE_KEY) === 'sabit' ? 'sabit' : 'son');

function currentScreen() {
  return JSON.stringify({ sembol: state.symbol, zaman: state.timeframe, sekme: state.tab, sayfa: currentPage() });
}

/** Kayıtlı ekran; kayıt yoksa, bozuksa ya da sembol artık listede değilse null. */
function savedScreen(key) {
  let saved;
  try { saved = JSON.parse(read(key)); } catch { return null; }
  if (!saved || !state.bySymbol.has(saved.sembol)) return null;
  return {
    symbol: saved.sembol,
    timeframe: timeframeByCode(saved.zaman)?.ready ? saved.zaman : state.timeframe,
    tab: saved.sekme === 'finansallar' ? 'finansallar' : 'grafik',
    page: isPage(saved.sayfa) ? saved.sayfa : null,
  };
}

let applied = false; // açılış ekranı uygulanmadan yazılan adres (açılışta basılan sayfa düğmesi) kaydı ezmesin

/** Ekran her değiştiğinde çağrılır (app.js `writeHash`). Sembol listesi gelmediyse kayıt korunur. */
export function rememberScreen() {
  if (applied && state.bySymbol.has(state.symbol)) write(LAST_KEY, currentScreen());
}

/** Açılışta uygulanacak ekran; kayıt yoksa null. `addressGiven`: sayfa sembollü bir adresle açıldı (adres geçerli). */
export function startScreen(addressGiven) {
  applied = true;
  if (addressGiven) {
    // Finansallar adresinde (#AAPL/finansallar) zaman dilimi yazmaz: yenilemede aynı sembolün son kaydından gelir.
    const last = savedScreen(LAST_KEY);
    if (last?.tab === 'finansallar' && location.hash === `#${encodeURIComponent(last.symbol)}/finansallar`) {
      state.timeframe = last.timeframe;
    }
    return null;
  }
  return (startMode() === 'sabit' && savedScreen(FIXED_KEY)) || savedScreen(LAST_KEY);
}

// --- Ayarlar → Açılış ekranı ---------------------------------------------------

function screenText(screen) {
  if (!screen) return '';
  const view = screen.tab === 'finansallar' ? 'Finansallar' : timeframeByCode(screen.timeframe).title;
  const page = screen.page ? document.getElementById(`sayfa-${screen.page}`)?.textContent : '';
  return [screen.symbol, view, page].filter(Boolean).join(' · ');
}

function render() {
  const fixed = startMode() === 'sabit';
  $('ayarlar-acilis').value = startMode();
  $('ayarlar-acilis-sabit').hidden = !fixed;
  $('ayarlar-acilis-ekran').textContent = fixed ? screenText(savedScreen(FIXED_KEY)) : '';
}

export function setupStartScreenSettings() {
  render();
  $('ayarlar-acilis').addEventListener('change', (event) => {
    write(MODE_KEY, event.target.value);
    if (startMode() === 'sabit' && !savedScreen(FIXED_KEY)) write(FIXED_KEY, currentScreen());
    render();
  });
  $('ayarlar-acilis-kaydet').addEventListener('click', () => {
    write(FIXED_KEY, currentScreen());
    render();
  });
}
