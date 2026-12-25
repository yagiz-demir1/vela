// Ayarlar → Hesap (G-942): giriş, çıkış, hesabı silme. Bulut adresi olmayan sürümde satır hiç görünmez.
// G-1130: üye olma; yeni hesap onaylanana kadar kodu ve nedeni görünür.
// G-1536: üye olurken doğum tarihi sorulur; tarihi eksik üyeye açılışta bildirim çıkar.
// G-981, G-982: ayarlar, listeler, çizimler ve alarmlar hesapla eşitlenir. Turu bu sayfa ister; sunucuda arka plan işi yoktur.
import { $ } from './dom.js';
import {
  decideCode, deleteAccount, fetchAccount, fetchIncomingCode, fetchMembership, linkAccount, login, logout, register, saveBirthday, syncAccount,
} from './api.js';
import { formatMoment } from './clock.js';
import { locale } from './i18n.js';

const PERIOD = 30_000;

const say = (text) => { $('hesap-durum').textContent = text; };

function askDelete(show) {
  $('hesap-sil-onay').hidden = !show;
  $('hesap-sil').hidden = show;
  $('hesap-sil-sifre').value = '';
}

let approvalOf = null; // onay uyarısı hangi hesabın: hesap başka pencerede değişmiş olabilir
let changes = 0; // geç gelen durum cevabı, bu arada yapılan girişi ya da çıkışı geri almasın

/** `member` null: bilinmiyor, hiçbir şey sorulmaz. */
function showBirthday(member) {
  const missing = Boolean(member) && !member.dogum;
  $('hesap-dogum-eksik').hidden = !missing;
  $('hesap-dogum-satiri').hidden = !member?.dogum;
  if (member?.dogum) {
    $('hesap-dogum-yazili').textContent = new Intl.DateTimeFormat(locale(), { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(member.dogum));
  }
  if (!missing) {
    $('dogum-bildirimi').hidden = true;
    $('hesap-dogum-yeni').value = ''; // sonraki hesabın formunda bu kişinin tarihi durmasın
  }
}

function show(state) {
  const signedIn = Boolean(state.eposta);
  $('hesap-satiri').hidden = !state.acik;
  $('ayarlar-deger-hesap').textContent = signedIn ? state.eposta : 'Giriş yapılmadı';
  $('hesap-giris-alani').hidden = signedIn;
  $('hesap-acik-alani').hidden = !signedIn;
  $('hesap-kim').textContent = state.eposta ?? '';
  $('hesap-gecici').hidden = state.kalici;
  if (state.eposta !== approvalOf) {
    $('hesap-onay').hidden = true;
    showBirthday(null);
  }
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

const KINDS = { ayar: 'Ayar', liste: 'Liste', cizim: 'Çizimler', alarm: 'Alarm', gosterge: 'Gösterge', strateji: 'Strateji' };
const REASONS = { kayitlar_deger: 'çok büyük (en çok 128 KB)', kayitlar_toplam: 'hesabın 2 MB sınırı doldu',
  kod: 'kodda izin verilmeyen bir işlem var ya da adı okunamıyor' };
const named = (kind, key) => `${KINDS[kind] ?? kind}: ${key}`;
const counts = (group) => `${group.ayar ?? 0} ayar, ${group.liste ?? 0} liste, ${group.cizim ?? 0} sembolde çizim, ${group.alarm ?? 0} alarm, ${group.gosterge ?? 0} gösterge, ${group.strateji ?? 0} strateji`;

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
  showIncoming(state.onay ?? []);
}

// --- Başka bilgisayardan gelen kod (G-982): eklenmeden çalışmaz ---

let shownCode = ''; // listedeki kodlar değişmediyse yeniden çizilmez: açık kod metni kapanmasın
let announced = new Set(); // bildirimi bir kez gösterilenler

const CODE_KINDS = { gosterge: ['yeni gösterge', 'değişmiş gösterge'], strateji: ['yeni strateji', 'değişmiş strateji'] };

const codeId = (item) => `${item.tur}/${item.anahtar}/${item.surum}`;

function button(text, title, action) {
  const made = document.createElement('button');
  made.type = 'button';
  made.className = 'dugme';
  made.textContent = text;
  if (title) made.title = title;
  made.addEventListener('click', action);
  return made;
}

function codeText(title, code) {
  const box = document.createElement('div');
  const head = document.createElement('p');
  head.className = 'soluk-not';
  head.textContent = title;
  const text = document.createElement('pre');
  text.className = 'gelen-kod';
  text.translate = false;
  text.textContent = code;
  box.append(head, text);
  return box;
}

function incomingRow(item) {
  const row = document.createElement('li');
  const name = document.createElement('strong');
  name.translate = false;
  name.textContent = `${item.ad} (${item.anahtar}.py)`; // dosya adı da: koddaki ad başka bir dosyanınki olabilir
  const kind = document.createElement('span');
  kind.className = 'soluk-not';
  kind.textContent = CODE_KINDS[item.tur][item.degisti ? 1 : 0];
  const buttons = document.createElement('div');
  buttons.className = 'ayar-dugmeler';
  const body = document.createElement('div');
  body.hidden = true;
  const toggle = button('Göster', '', async () => {
    if (body.hidden) {
      try {
        const { kod, simdiki } = await fetchIncomingCode(item.tur, item.anahtar);
        body.replaceChildren(codeText('Gelen kod', kod), ...(simdiki === null ? [] : [codeText('Bu bilgisayardaki kod', simdiki)]));
      } catch (error) {
        say(error.message);
        return;
      }
    }
    body.hidden = !body.hidden;
    toggle.textContent = body.hidden ? 'Göster' : 'Gizle';
  });
  const decide = async (ekle) => {
    if (buttons.dataset.mesgul) return;
    buttons.dataset.mesgul = '1';
    await syncing;
    await syncWith((last) => decideCode({ tur: item.tur, anahtar: item.anahtar, surum: item.surum, ekle }, last));
    delete buttons.dataset.mesgul;
  };
  buttons.append(toggle,
    button('Ekle', item.degisti ? 'Buradakinin yerine geçer; eskisi esitleme_cakisma.jsonl dosyasında saklanır' : '', () => decide(true)),
    button('Alma', 'Bu bilgisayara eklenmez, hesabından silinmez', () => decide(false)));
  row.append(name, ' ', kind, buttons, body);
  return row;
}

function showIncoming(items) {
  $('hesap-gelen').hidden = !items.length;
  const ids = items.map(codeId);
  if (!items.length) $('gelen-kod-bildirimi').hidden = true;
  else if (ids.some((id) => !announced.has(id))) $('gelen-kod-bildirimi').hidden = false;
  announced = new Set(ids);
  const now = JSON.stringify(items);
  if (now === shownCode) return;
  shownCode = now;
  $('hesap-gelen-liste').replaceChildren(...items.map(incomingRow));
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
  refreshAccount().then(() => {
    syncNow();
    return checkMember();
  }).then(() => { $('dogum-bildirimi').hidden = $('hesap-dogum-eksik').hidden || $('ayarlar-penceresi').open; });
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

/** Hesap onay bekliyor mu, doğum tarihi eksik mi? Okunamazsa ekrandaki kalır. */
function checkMember() {
  if (!signedInNow) return undefined;
  const before = changes;
  return fetchMembership().then((member) => {
    if (before !== changes || member.onayli === null) return;
    $('hesap-kod').textContent = member.kod;
    $('hesap-onay').hidden = member.onayli;
    showBirthday(member);
  }).catch(() => {});
}

/** Giriş alanı iki iş görür: giriş yapmak ya da üye olmak. */
function askRegister(on) {
  $('hesap-uyelik-notu').hidden = !on;
  $('hesap-sifre-tekrar').hidden = !on;
  $('hesap-dogum-alani').hidden = !on;
  $('hesap-kaydol').hidden = !on;
  $('hesap-giris').hidden = on;
  $('hesap-uye-ol').textContent = on ? 'Zaten hesabım var' : 'Üye ol';
  $('hesap-sifre-tekrar').value = '';
  $('hesap-dogum').value = '';
}

const registering = () => !$('hesap-kaydol').hidden;

function signUp() {
  return run($('hesap-kaydol'), 'Hesap açılıyor…', async () => {
    if ($('hesap-sifre').value !== $('hesap-sifre-tekrar').value) throw new Error('İki şifre aynı değil.');
    const state = await register($('hesap-eposta').value, $('hesap-sifre').value, $('hesap-dogum').value);
    $('hesap-sifre').value = '';
    askRegister(false);
    return state;
  }, 'Hesabın açıldı.').then(checkMember).then(() => syncing).then(syncNow);
}

function signIn() {
  return run($('hesap-giris'), 'Giriş yapılıyor…', async () => {
    const state = await login($('hesap-eposta').value, $('hesap-sifre').value);
    $('hesap-sifre').value = '';
    return state;
  }, 'Giriş yapıldı.').then(checkMember).then(() => syncing).then(syncNow); // çıkıştan önce başlamış tur eski hesabındır
}

const addBirthday = () => run($('hesap-dogum-kaydet'), 'Kaydediliyor…', () => saveBirthday($('hesap-dogum-yeni').value),
  'Doğum tarihin kaydedildi.').then(checkMember);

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
  return refreshAccount().then(checkMember);
}

export function setupAccount() {
  $('gelen-kod-kapat').addEventListener('click', () => { $('gelen-kod-bildirimi').hidden = true; });
  $('hesap-esitle').addEventListener('click', () => { $('hesap-esitleme').textContent = 'Eşitleniyor…'; syncNow(); checkMember(); });
  $('hesap-birlestir').addEventListener('click', () => answer('birlestir'));
  $('hesap-hesaptaki').addEventListener('click', () => answer('hesaptaki'));
  $('hesap-giris').addEventListener('click', signIn);
  onEnter('hesap-eposta', () => $('hesap-sifre').focus());
  onEnter('hesap-sifre', () => (registering() ? $('hesap-sifre-tekrar').focus() : signIn()));
  onEnter('hesap-sifre-tekrar', signUp);
  onEnter('hesap-dogum', signUp);
  $('hesap-dogum-kaydet').addEventListener('click', addBirthday);
  onEnter('hesap-dogum-yeni', addBirthday);
  $('dogum-bildirimi-sonra').addEventListener('click', () => { $('dogum-bildirimi').hidden = true; });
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
