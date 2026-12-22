// Ayarlar → Hesap (G-942): giriş, çıkış, hesabı silme. Bulut adresi olmayan sürümde satır hiç görünmez.
import { $ } from './dom.js';
import { deleteAccount, fetchAccount, login, logout } from './api.js';

const say = (text) => { $('hesap-durum').textContent = text; };

function askDelete(show) {
  $('hesap-sil-onay').hidden = !show;
  $('hesap-sil').hidden = show;
  $('hesap-sil-sifre').value = '';
}

let changes = 0; // geç gelen durum cevabı, bu arada yapılan girişi ya da çıkışı geri almasın

function show(state) {
  const signedIn = Boolean(state.eposta);
  $('hesap-satiri').hidden = !state.acik;
  $('ayarlar-deger-hesap').textContent = signedIn ? state.eposta : 'Giriş yapılmadı';
  $('hesap-giris-alani').hidden = signedIn;
  $('hesap-acik-alani').hidden = !signedIn;
  $('hesap-kim').textContent = state.eposta ?? '';
  $('hesap-gecici').hidden = state.kalici;
  if (!signedIn) askDelete(false);
}

/** Durumu yeniden okur. Satır görünmeden önce okunur; okunamazsa son bilinen durum kalır. */
export function refreshAccount() {
  const before = ++changes;
  return fetchAccount().then((state) => {
    if (before !== changes) return;
    show(state);
    if (state.sona_erdi) say('Oturum sona erdi. Yeniden giriş yap.');
  }).catch(() => {});
}

async function run(button, busyText, action, doneText) {
  if (button.disabled) return;
  button.disabled = true;
  say(busyText);
  changes += 1;
  try {
    const state = await action();
    changes += 1;
    askDelete(false);
    show(state);
    say(doneText);
  } catch (error) {
    say(error.message);
  } finally {
    button.disabled = false;
  }
}

function signIn() {
  return run($('hesap-giris'), 'Giriş yapılıyor…', async () => {
    const state = await login($('hesap-eposta').value, $('hesap-sifre').value);
    $('hesap-sifre').value = '';
    return state;
  }, 'Giriş yapıldı.');
}

const remove = () => run($('hesap-sil-evet'), 'Hesap siliniyor…', () => deleteAccount($('hesap-sil-sifre').value),
  'Hesap ve buluttaki verisi silindi. Bu bilgisayardaki ayarların duruyor.');

// Pencere tek bir form: Enter "Kapat"a basmasın, yanındaki düğmeyi çalıştırsın.
function onEnter(id, action) {
  $(id).addEventListener('keydown', (event) => {
    if (event.key !== 'Enter') return;
    event.preventDefault();
    action();
  });
}

/** Bölüm açılırken: eski mesaj ve yazılmış şifre kalmasın. */
export function openAccountSection() {
  say('');
  askDelete(false);
  $('hesap-sifre').value = '';
  return refreshAccount();
}

export function setupAccount() {
  $('hesap-giris').addEventListener('click', signIn);
  onEnter('hesap-eposta', () => $('hesap-sifre').focus());
  onEnter('hesap-sifre', signIn);
  $('hesap-cikis').addEventListener('click', () => {
    run($('hesap-cikis'), 'Çıkış yapılıyor…', logout, 'Çıkış yapıldı. Bu bilgisayardaki ayarların duruyor.');
  });
  $('hesap-sil').addEventListener('click', () => { askDelete(true); $('hesap-sil-sifre').focus(); });
  $('hesap-sil-vazgec').addEventListener('click', () => askDelete(false));
  $('hesap-sil-evet').addEventListener('click', remove);
  onEnter('hesap-sil-sifre', remove);
}
