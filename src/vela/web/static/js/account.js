// Ayarlar → Hesap (G-942): giriş, çıkış, hesabı silme. Bulut adresi olmayan sürümde satır hiç görünmez.
// G-1130: üye olma; yeni hesap onaylanana kadar kodu ve nedeni görünür.
// G-981, G-982: ayarlar, listeler, çizimler ve alarmlar hesapla eşitlenir. Turu bu sayfa ister; sunucuda arka plan işi yoktur.
import { $ } from './dom.js';
import { deleteAccount, fetchAccount, fetchMembership, linkAccount, login, logout, register, syncAccount } from './api.js';
import { formatMoment } from './clock.js';

const PERIOD = 30_000;

const say = (text) => { $('hesap-durum').textContent = text; };

function askDelete(show) {
  $('hesap-sil-onay').hidden = !show;
  $('hesap-sil').hidden = show;
  $('hesap-sil-sifre').value = '';
}

let approvalOf = null; // onay uyarısı hangi hesabın: hesap başka pencerede değişmiş olabilir
let changes = 0; // geç gelen durum cevabı, bu arada yapılan girişi ya da çıkışı geri almasın

function show(state) {
  const signedIn = Boolean(state.eposta);
  $('hesap-satiri').hidden = !state.acik;
  $('ayarlar-deger-hesap').textContent = signedIn ? state.eposta : 'Giriş yapılmadı';
  $('hesap-giris-alani').hidden = signedIn;
  $('hesap-acik-alani').hidden = !signedIn;
  $('hesap-kim').textContent = state.eposta ?? '';
  $('hesap-gecici').hidden = state.kalici;
  if (state.eposta !== approvalOf) $('hesap-onay').hidden = true;
  approvalOf = state.eposta;
  if (!signedIn) {
    askDelete(false);
    showSync({}); // eski hesabın sorusu ve durumu sonraki girişte görünmesin
  }
  signedInNow = signedIn;
}

// --- Eşitleme (G-981) -----------------------------------------------------------------------------

let signedInNow = false;
let seen = null; // sunucunun `sira`sı: bu pencerenin işlediği son gelen kayıt
let syncing = null;
let arrived = () => {};

const KINDS = { ayar: 'Ayar', liste: 'Liste', cizim: 'Çizimler', alarm: 'Alarm' };
const REASONS = { kayitlar_deger: 'çok büyük (en çok 128 KB)', kayitlar_toplam: 'hesabın 2 MB sınırı doldu' };
const named = (kind, key) => `${KINDS[kind] ?? kind}: ${key}`;
const counts = (group) => `${group.ayar ?? 0} ayar, ${group.liste ?? 0} liste, ${group.cizim ?? 0} sembolde çizim, ${group.alarm ?? 0} alarm`;

let question = null;

function showSync(state) {
  const asked = state.durum === 'soru';
  question = asked ? state.soru : null;
  $('hesap-soru').hidden = !asked;
  $('hesap-esitle').hidden = asked;
  if (asked) {
    $('hesap-soru-baska').hidden = !state.soru.baska_hesap;
    $('hesap-soru-burada').textContent = `Bu bilgisayarda: ${counts(state.soru.buradaki)}`;
    $('hesap-soru-hesapta').textContent = `Hesabında: ${counts(state.soru.hesaptaki)}`;
  }
  let text = '';
  if (state.hata) text = state.hata;
  else if (state.son && !asked) text = `Son eşitleme: ${formatMoment(new Date(state.son), { hour: '2-digit', minute: '2-digit' })}`;
  $('hesap-esitleme').textContent = text;
  const problems = [
    ...(state.reddedilen ?? []).map(([kind, key, why]) => `${named(kind, key)} · gönderilemedi: ${REASONS[why] ?? 'geçersiz karakter ya da ad'}`),
    ...(state.cakisan ?? []).map(([kind, key]) => `${named(kind, key)} · iki yerde de değişmişti; kullanılmayan değer esitleme_cakisma.jsonl dosyasında`),
  ];
  $('hesap-sorunlar').hidden = !problems.length;
  $('hesap-sorunlar').replaceChildren(...problems.map((problem) => {
    const item = document.createElement('li');
    item.textContent = problem;
    return item;
  }));
}

function syncWith(request) {
  syncing = request(seen).then((state) => {
    seen = state.sira;
    if (state.gelen.length) arrived(state.gelen);
    if (state.durum === 'kapali') return refreshAccount(); // oturum bitti ya da başka pencerede çıkış yapıldı
    if (signedInNow) showSync(state);
    return undefined;
  }).catch(() => {}) // kendi sunucumuz kapanmış: sonraki turda
    .finally(() => { syncing = null; });
  return syncing;
}

/** Bir eşitleme turu; giriş yoksa ya da bir tur sürüyorsa yenisi başlamaz. */
const syncNow = () => (signedInNow && !syncing ? syncWith(syncAccount) : syncing);

async function answer(mode) {
  const buttons = [$('hesap-birlestir'), $('hesap-hesaptaki')];
  if (buttons[0].disabled || !question) return;
  const { kimlik } = question;
  buttons.forEach((button) => { button.disabled = true; });
  $('hesap-esitleme').textContent = 'Eşitleniyor…';
  await syncing;
  await syncWith((last) => linkAccount(mode, kimlik, last));
  buttons.forEach((button) => { button.disabled = false; });
}

/** Açılışta bir kez. `onArrived`: buluttan gelen [tür, anahtar] listesi. */
export function startAccountSync({ onArrived }) {
  arrived = onArrived;
  refreshAccount().then(syncNow);
  setInterval(syncNow, PERIOD);
  // Öne gelince başka bilgisayardaki değişiklik alınır, arkaya geçince ya da kapanırken buradaki gönderilir.
  document.addEventListener('visibilitychange', syncNow);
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

/** Hesap onay bekliyor mu? Okunamazsa ekrandaki kalır. */
function checkApproval() {
  if (!signedInNow) return undefined;
  const before = changes;
  return fetchMembership().then(({ onayli, kod }) => {
    if (before !== changes || onayli === null) return;
    $('hesap-kod').textContent = kod;
    $('hesap-onay').hidden = onayli;
  }).catch(() => {});
}

/** Giriş alanı iki iş görür: giriş yapmak ya da üye olmak. */
function askRegister(on) {
  $('hesap-uyelik-notu').hidden = !on;
  $('hesap-sifre-tekrar').hidden = !on;
  $('hesap-kaydol').hidden = !on;
  $('hesap-giris').hidden = on;
  $('hesap-uye-ol').textContent = on ? 'Zaten hesabım var' : 'Üye ol';
  $('hesap-sifre-tekrar').value = '';
}

const registering = () => !$('hesap-kaydol').hidden;

function signUp() {
  return run($('hesap-kaydol'), 'Hesap açılıyor…', async () => {
    if ($('hesap-sifre').value !== $('hesap-sifre-tekrar').value) throw new Error('İki şifre aynı değil.');
    const state = await register($('hesap-eposta').value, $('hesap-sifre').value);
    $('hesap-sifre').value = '';
    askRegister(false);
    return state;
  }, 'Hesabın açıldı.').then(checkApproval).then(() => syncing).then(syncNow);
}

function signIn() {
  return run($('hesap-giris'), 'Giriş yapılıyor…', async () => {
    const state = await login($('hesap-eposta').value, $('hesap-sifre').value);
    $('hesap-sifre').value = '';
    return state;
  }, 'Giriş yapıldı.').then(checkApproval).then(() => syncing).then(syncNow); // çıkıştan önce başlamış tur eski hesabındır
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
  askRegister(false);
  return refreshAccount().then(checkApproval);
}

export function setupAccount() {
  $('hesap-esitle').addEventListener('click', () => { $('hesap-esitleme').textContent = 'Eşitleniyor…'; syncNow(); checkApproval(); });
  $('hesap-birlestir').addEventListener('click', () => answer('birlestir'));
  $('hesap-hesaptaki').addEventListener('click', () => answer('hesaptaki'));
  $('hesap-giris').addEventListener('click', signIn);
  onEnter('hesap-eposta', () => $('hesap-sifre').focus());
  onEnter('hesap-sifre', () => (registering() ? $('hesap-sifre-tekrar').focus() : signIn()));
  onEnter('hesap-sifre-tekrar', signUp);
  $('hesap-kaydol').addEventListener('click', signUp);
  $('hesap-uye-ol').addEventListener('click', () => { say(''); askRegister(!registering()); $('hesap-eposta').focus(); });
  $('hesap-cikis').addEventListener('click', () => {
    run($('hesap-cikis'), 'Çıkış yapılıyor…', logout, 'Çıkış yapıldı. Bu bilgisayardaki ayarların duruyor.');
  });
  $('hesap-sil').addEventListener('click', () => { askDelete(true); $('hesap-sil-sifre').focus(); });
  $('hesap-sil-vazgec').addEventListener('click', () => askDelete(false));
  $('hesap-sil-evet').addEventListener('click', remove);
  onEnter('hesap-sil-sifre', remove);
}
