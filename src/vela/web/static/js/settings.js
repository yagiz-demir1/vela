// Ayarlar (10.12): üst çubuğun sağındaki dişli düğmesi bu pencereyi açar.
// Çıkış: sadece masaüstü uygulamasında (Vela.exe penceresi, pywebview) görünür; tarayıcıda program kapatılamaz.
import { $ } from './dom.js';
import { isoDay } from './format.js';
import {
  checkForUpdate, clearErrorLog, createBackup, deleteGeminiKey, fetchBackups, fetchAiLink, fetchAiPrograms, fetchDataRefresh, fetchErrorLog, fetchErrorText, fetchGeminiKey, fetchVersion,
  openBackupFolder, openErrorFolder, restoreBackup, saveGeminiKey, saveProblemReport, startDataRefresh, switchAiLink, switchAiProgram, uploadBackup,
} from './api.js';
import { ZONES, clockSettings, formatMoment, setClockSettings } from './clock.js';
import { THEMES, setTheme, themeChoice, LINE_COLORS, lineColorChoice, setLineColor } from './theme.js';
import { openAccountSection, refreshAccount, setupAccount } from './account.js';
import { setupStartScreenSettings } from './start-screen.js';
import { LANGUAGES, languageChoice, setLanguage } from './i18n.js';

export function versionText(info) {
  if (!info?.sha) return 'Velmast · sürüm bilinmiyor';
  const date = info.date ? info.date.split('-').reverse().join('.') : '';
  return `Velmast · sürüm ${date} (${info.sha})`.replace(' ()', '');
}

const UPDATE_TEXT = {
  guncel: () => 'Velmast güncel.',
  ulasilamadi: () => 'GitHub\'a ulaşılamadı; internet bağlantısını kontrol et.',
  kaynak: () => 'Kaynak koddan çalışıyor: güncelleme git ile yapılır.',
  yeni: (answer) => `Yeni sürüm var (${answer.surum}). Velmast'ı kapatıp yeniden açınca kendiliğinden kurulur.`,
};

// G-1270: kurulmamış yeni sürüm sorulmadan görünür. Program açılışta kendini günceller; buraya düşen ya kurulamamıştır
// (`neden`) ya da program açıkken çıkmıştır. Kapatılınca sayfa yenilenene kadar geri gelmez.
const UPDATE_EVERY = 6 * 3600 * 1000;
function showWaitingUpdate() {
  checkForUpdate().then((answer) => {
    if (answer.durum !== 'yeni') return;
    $('surum-bandi-metin').textContent = answer.neden
      ? `Yeni sürüm kurulamadı: ${answer.neden}. Programı kapat, yeni sürümü indirip aç.` : UPDATE_TEXT.yeni(answer);
    $('surum-bandi-indir').hidden = !answer.neden;
    if (answer.indir) $('surum-bandi-indir').href = answer.indir; // adres sayfaya yazılmaz (G-1338)
    $('surum-bandi').hidden = false;
  }).catch(() => {}); // internet yok: Ayarlar → Hakkında'daki düğme söyler
}

export function setupWaitingUpdate() {
  const timer = setInterval(showWaitingUpdate, UPDATE_EVERY);
  $('surum-bandi-kapat').addEventListener('click', () => { clearInterval(timer); $('surum-bandi').hidden = true; });
  showWaitingUpdate();
}

function exitAvailable() {
  return typeof window.pywebview?.api?.cikis === 'function';
}

function showExit() {
  $('ayarlar-cikis').hidden = !exitAvailable();
  $('ayarlar-kaldirma').hidden = typeof window.pywebview?.api?.kaldir !== 'function'; // G-1275: sadece kurulu programda
}

async function runUpdateCheck() {
  const button = $('ayarlar-guncelleme');
  const status = $('ayarlar-guncelleme-durum');
  button.disabled = true;
  status.textContent = 'Denetleniyor…';
  try {
    const answer = await checkForUpdate();
    status.textContent = (UPDATE_TEXT[answer.durum] || UPDATE_TEXT.ulasilamadi)(answer);
  } catch {
    status.textContent = UPDATE_TEXT.ulasilamadi();
  } finally {
    button.disabled = false;
  }
}

const DATE_TIME = { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' };
const moment = (ms) => formatMoment(new Date(ms), DATE_TIME);
let dataTimer = null;

// G-621: veri paketinin durumu (tarih, sembol, boyut; anahtar yoksa ya da indirilemediyse nedeni).
function packText(info) {
  if (!info) return '';
  if (!info.tarih && info.anahtar_yeri === 'site') return 'Veri paketi sunucuda okunamıyor; veriler canlı kaynaklardan geliyor. Programı yöneten kişiye haber ver.';
  if (!info.tarih) return info.anahtar ? `Veri paketi henüz inmedi${info.hata ? `: ${info.hata}` : ''}` : 'Veri paketi kapalı: giriş yapılmadı';
  const size = (info.bayt / 1e6).toFixed(0);
  const text = `Veri paketi: ${isoDay(info.tarih)} · ${info.sembol} sembol · ${size} MB`;
  return info.hata ? `${text} · ${info.hata}` : text;
}

function showDataState(state) {
  $('ayarlar-veri-durum').textContent = state.son_guncelleme
    ? `Son güncelleme: ${moment(state.son_guncelleme)} · ${state.sembol_sayisi} sembol kayıtlı`
    : 'Henüz kayıtlı fiyat verisi yok.';
  $('ayarlar-paket-durum').textContent = packText(state.paket);
  showDataAccess(state.paket);
  const job = state.is;
  const errors = Object.keys(job.hatalar || {});
  const errorText = errors.length ? `, ${errors.length} hata (${errors.slice(0, 5).join(', ')}${errors.length > 5 ? '…' : ''})` : '';
  if (job.calisiyor && job.bekleme) $('ayarlar-veri-is').textContent = `Yahoo istek sınırı doldu; ${job.bekleme} saniye sonra kendiliğinden sürecek (${job.biten}/${job.toplam}).`;
  else if (job.calisiyor) $('ayarlar-veri-is').textContent = `Güncelleniyor: ${job.biten}/${job.toplam}`;
  else if (job.bitti) $('ayarlar-veri-is').textContent = `Bitti: ${job.biten}/${job.toplam} sembol${errorText}.`;
  else $('ayarlar-veri-is').textContent = '';
  $('ayarlar-veri-guncelle').disabled = job.calisiyor;
  clearTimeout(dataTimer);
  if (job.calisiyor && $('ayarlar-penceresi').open) dataTimer = setTimeout(refreshDataState, 1000);
}

// G-983: veri paketi hesapla iner; giriş yoksa (ve eskiden kaydedilmiş anahtar da yoksa) uyarı.
function showDataAccess(info) {
  $('ayarlar-paket-hesap').hidden = info?.anahtar_yeri !== 'hesap' || info.onay;
  $('ayarlar-paket-uyari').hidden = !info || info.anahtar || info.onay || info.anahtar_yeri === 'site';
  $('ayarlar-paket-onay').hidden = !info?.onay;
}

// G-920: Gemini anahtarı. Araştırma sayfası açıksa 'vela:gemini-anahtari' olayıyla kilidini yeniler.
function showGeminiState(state) {
  $('ayarlar-gemini-sil').hidden = state.yer !== 'dosya';
  // Ortam değişkeni dosyadan önce okunur: buraya yazılan anahtar kullanılmazdı.
  const fixed = state.yer === 'ortam';
  $('ayarlar-gemini-anahtari').disabled = fixed;
  $('ayarlar-gemini-kaydet').disabled = fixed;
  if (fixed) $('ayarlar-gemini-durum').textContent = 'Anahtar bu bilgisayarın GEMINI_API_KEY ortam değişkeninden okunuyor; buradan değiştirilemez.';
  $('ayarlar-gemini-anahtari').placeholder = state.var ? 'Anahtar kayıtlı (değiştirmek için yenisini yapıştır)' : 'AIza…';
}

let geminiRequest = 0; // kaydetme ya da silme başlayınca önceki okumanın cevabı atılır
function refreshGeminiState() {
  const mine = ++geminiRequest;
  return fetchGeminiKey().then((state) => { if (mine === geminiRequest) showGeminiState(state); })
    .catch(() => {}); // okunamazsa alan son haliyle kalır
}

function setupGeminiKey() {
  const status = $('ayarlar-gemini-durum');
  const busy = (on) => { for (const id of ['ayarlar-gemini-kaydet', 'ayarlar-gemini-sil']) $(id).disabled = on; };
  const change = (request, done, failed) => {
    ++geminiRequest;
    busy(true);
    return request.then((state) => {
      busy(false);
      $('ayarlar-gemini-anahtari').value = '';
      status.textContent = done;
      showGeminiState(state);
      document.dispatchEvent(new CustomEvent('vela:gemini-anahtari'));
    }).catch((error) => { busy(false); status.textContent = `${failed}: ${error.message}`; });
  };
  $('ayarlar-gemini-kaydet').addEventListener('click', () => {
    const value = $('ayarlar-gemini-anahtari').value.trim();
    if (!value) { status.textContent = 'Önce anahtarı yapıştır.'; return; }
    status.textContent = 'Anahtar denetleniyor…';
    change(saveGeminiKey(value), 'Anahtar kaydedildi; "Yapay zekayla" kullanılabilir.', 'Kaydedilemedi');
  });
  $('ayarlar-gemini-sil').addEventListener('click', () => change(deleteGeminiKey(), 'Anahtar silindi.', 'Silinemedi'));
}

// G-1550, G-1780: yapay zeka bağlantısı. Site kipinde yolu yoktur; alanı da gizlidir.
const aiLink = { picking: false, link: { acik: false, kurulum: [], son: null }, programs: [], byHand: false };
const PROGRAM_TEXT = { bagli: 'Bağlı', eski: 'Adres değişti; yeniden bağla.', var: 'Bu bilgisayarda bulundu', yok: 'Bu bilgisayarda yok' };

function aiRow(name, note, actions, { on = false, translate = false } = {}) {
  const row = document.createElement('div');
  row.className = 'yz-satir';
  const label = document.createElement('div');
  const title = document.createElement('div');
  title.className = on ? 'yz-ad acik' : 'yz-ad';
  title.textContent = name;
  title.translate = translate;
  const detail = document.createElement('div');
  detail.className = 'soluk-not';
  detail.textContent = note;
  label.append(title, detail);
  row.append(label, ...actions.map(([text, run]) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'dugme';
    button.textContent = text;
    button.addEventListener('click', run);
    return button;
  }));
  return row;
}

function drawAiLink() {
  const { picking, link, programs, byHand } = aiLink;
  const linked = link.acik ? programs.filter((item) => ['bagli', 'eski'].includes(item.durum)) : [];
  const list = picking ? programs : linked;
  const rows = list.length + (byHand ? 1 : 0);
  const lastUse = link.son ? `Son kullanım: ${moment(link.son.an)} (${link.son.arac})` : '';
  // Bağlantı hangi programın kullandığını bilmez: tek kayıt varsa son kullanım onundur.
  const linkedNote = (state) => (state === 'bagli' && lastUse && linked.length + (byHand ? 1 : 0) === 1 ? lastUse : PROGRAM_TEXT[state]);
  const drawn = list.map(({ ad, durum }) => {
    const connected = linked.some((item) => item.ad === ad);
    const actions = [];
    if (durum === 'var' || durum === 'eski') actions.push([durum === 'eski' ? 'Yeniden bağla' : 'Bağla', () => connectProgram(ad)]);
    if (connected) actions.push(['Bağlantıyı kes', () => disconnectProgram(ad)]);
    return aiRow(ad, linkedNote(durum), actions, { on: durum === 'bagli' });
  });
  if (byHand) {
    const note = lastUse && !linked.length ? lastUse : 'Metni kopyalayıp kendin eklersin';
    drawn.push(aiRow('Başka bir program', note, [
      ['Metni göster', showSetupText],
      [linked.length ? 'Tüm bağlantıları kes' : 'Bağlantıyı kes', closeAiLink],
    ], { translate: true }));
  } else if (picking) {
    drawn.push(aiRow('Başka bir program', 'Metni kopyalayıp kendin eklersin', [['Metni göster', showSetupText]], { translate: true }));
  }
  $('ayarlar-baglanti-programlar').replaceChildren(...drawn);
  $('ayarlar-baglanti-ac').hidden = picking || rows > 0;
  $('ayarlar-baglanti-ekle').hidden = picking || rows === 0;
  if (!link.acik) hideSetupText();
}

function hideSetupText() {
  $('ayarlar-baglanti-kurulum').hidden = true;
  $('ayarlar-baglanti-metin').textContent = '';
}

function openSetupText(name) {
  const { kurulum } = aiLink.link;
  const choice = $('ayarlar-baglanti-program');
  choice.replaceChildren(...kurulum.map((item) => new Option(item.ad)));
  const show = () => showAiSetup(kurulum.find((item) => item.ad === choice.value) ?? { metin: '' });
  choice.onchange = show;
  choice.value = name;
  show();
  $('ayarlar-baglanti-kurulum').hidden = false;
}

function showAiSetup(item) {
  $('ayarlar-baglanti-metin').textContent = item.metin;
  let step = "1. Metni kopyala. 2. Bir terminale (PowerShell) yapıştır ve Enter'a bas. 3. Yapay zeka programında yeni bir oturum aç. Velmast açıkken çalışır.";
  if (item.dosya) step = `1. Metni kopyala. 2. ${item.dosya} dosyasına ekle (dosya yoksa oluştur). 3. Programı yeniden başlat. Velmast açıkken çalışır.`;
  else if (!item.kaldir) step = '1. Metni kopyala. 2. Aşağıdaki adresi yapay zeka programının MCP ayarlarına ekle. 3. Programı yeniden başlat. Velmast açıkken çalışır.';
  $('ayarlar-baglanti-adim').textContent = step;
}

let aiRequest = 0; // değişiklik başlayınca önceki okumanın cevabı atılır
async function readAiLink() {
  const mine = ++aiRequest;
  const [link, state] = await Promise.all([fetchAiLink(), fetchAiPrograms()]);
  if (mine !== aiRequest) return;
  Object.assign(aiLink, { link, programs: state.programlar, byHand: state.elle });
  drawAiLink();
}

const aiStatus = (text) => { $('ayarlar-baglanti-durum').textContent = text; };

function refreshAiLink() {
  if (onSite()) return;
  aiLink.picking = false;
  aiStatus('');
  hideSetupText();
  readAiLink().catch((error) => aiStatus(error.message));
}

/** `request` bitince alan yeniden okunur; o sırada düğmeler basılmaz. Döner: başarılı mı. */
async function changeAiLink(request, done = '') {
  for (const button of $('ayarlar-baglanti-programlar').querySelectorAll('button')) button.disabled = true;
  aiStatus('');
  let failure = '';
  try {
    await request();
    hideSetupText();
  } catch (error) {
    failure = error.message;
  }
  await readAiLink().catch((error) => { failure ||= error.message; drawAiLink(); });
  aiStatus(failure || done);
  return !failure;
}

async function connectProgram(name) {
  const done = await changeAiLink(async () => {
    await switchAiProgram(name, true);
    aiLink.picking = false;
  }, `${name} bağlandı. Orada yeni bir oturum aç; Velmast açıkken çalışır.`);
  if (done || !aiLink.programs.some((item) => item.ad === name && item.durum !== 'yok')) return;
  const reason = $('ayarlar-baglanti-durum').textContent; // dosyaya yazılamadı: metin elle eklenir
  if (await changeAiLink(() => switchAiLink(true, false), reason)) openSetupText(name);
}

const disconnectProgram = (name) => changeAiLink(() => switchAiProgram(name, false), `${name} bağlantısı kesildi.`);
const closeAiLink = () => changeAiLink(() => switchAiLink(false), 'Bağlantı kapalı.');

async function showSetupText() {
  if (await changeAiLink(() => switchAiLink(true))) openSetupText('MCP');
}

function setupAiLink() {
  for (const id of ['ayarlar-baglanti-ac', 'ayarlar-baglanti-ekle']) {
    $(id).addEventListener('click', () => { aiLink.picking = true; aiStatus(''); drawAiLink(); });
  }
  $('ayarlar-baglanti-kopyala').addEventListener('click', () => copyText('ayarlar-baglanti-metin', 'ayarlar-baglanti-durum', 'Metin panoya kopyalandı.'));
  if (onSite()) $('ayarlar-gemini-bolum').open = true; // sitede tek yol anahtar
}

function refreshDataState() {
  return fetchDataRefresh().then(showDataState)
    .catch(() => { $('ayarlar-veri-durum').textContent = 'Veri durumu okunamadı.'; });
}

function startRefresh() {
  $('ayarlar-veri-guncelle').disabled = true;
  startDataRefresh().then(showDataState).catch((error) => {
    $('ayarlar-veri-is').textContent = `Başlatılamadı: ${error.message}`;
    $('ayarlar-veri-guncelle').disabled = false;
  });
}

// G-185: Ayarlar → Hata kaydı (bu bilgisayardaki kayıt; dışarı gönderilmez).
export function errorCountText(total) {
  return total ? `${total} kayıt` : 'Kayıt yok';
}

async function refreshErrors() {
  const status = $('ayarlar-hata-durum');
  const text = $('ayarlar-hata-metin');
  try {
    const [answer, body] = await Promise.all([fetchErrorLog(), fetchErrorText()]);
    status.textContent = answer.toplam
      ? `${errorCountText(answer.toplam)} · en yeni üstte. Dosya: ${answer.dosya}`
      : 'Hata kaydı boş: beklenmeyen bir hata olmadı.';
    text.textContent = body;
    text.hidden = !answer.toplam;
    $('ayarlar-hata-kopyala').disabled = !answer.toplam;
    $('ayarlar-hata-temizle').disabled = !answer.toplam;
  } catch (error) {
    status.textContent = `Hata kaydı okunamadı: ${error.message}`;
  }
}

async function copyText(sourceId, statusId, done) {
  try {
    await navigator.clipboard.writeText($(sourceId).textContent);
    $(statusId).textContent = done;
  } catch {
    // Pano izni yoksa metni seçili bırak: Ctrl+C ile kopyalanır.
    const range = document.createRange();
    range.selectNodeContents($(sourceId));
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    $(statusId).textContent = 'Panoya yazılamadı; metin seçildi, Ctrl+C ile kopyala.';
  }
}

function setupErrorLog() {
  $('ayarlar-hata-kopyala').addEventListener('click', () => copyText('ayarlar-hata-metin', 'ayarlar-hata-durum', 'Kayıt panoya kopyalandı.'));
  $('ayarlar-hata-rapor').addEventListener('click', () => {
    saveProblemReport().then((answer) => { $('ayarlar-hata-durum').textContent = `Rapor kaydedildi: ${answer.dosya}`; })
      .catch((error) => { $('ayarlar-hata-durum').textContent = error.message; });
  });
  $('ayarlar-hata-klasor').addEventListener('click', () => {
    openErrorFolder().then((answer) => { $('ayarlar-hata-durum').textContent = `Klasör açıldı: ${answer.klasor}`; })
      .catch((error) => { $('ayarlar-hata-durum').textContent = error.message; });
  });
  $('ayarlar-hata-temizle').addEventListener('click', () => {
    clearErrorLog().then(refreshErrors)
      .catch((error) => { $('ayarlar-hata-durum').textContent = `Temizlenemedi: ${error.message}`; });
  });
}

// G-186: Ayarlar → Yedekleme. Arayüz ayarları (tarayıcıda saklanan vela.* değerleri) yedeğe sayfadan gider,
// geri yüklemede sayfaya yazılır ve sayfa yenilenir.
export function savedSettings(storage = localStorage) {
  const values = {};
  for (let i = 0; i < storage.length; i += 1) {
    const key = storage.key(i);
    if (key?.startsWith('vela.')) values[key] = storage.getItem(key);
  }
  return values;
}

export function applySettings(values, storage = localStorage) {
  const old = [];
  for (let i = 0; i < storage.length; i += 1) {
    const key = storage.key(i);
    if (key?.startsWith('vela.')) old.push(key);
  }
  for (const key of old) storage.removeItem(key);
  for (const [key, value] of Object.entries(values || {})) {
    if (key.startsWith('vela.') && typeof value === 'string') storage.setItem(key, value);
  }
}

export function backupLabel(item) {
  const size = item.boyut >= 1_048_576 ? `${(item.boyut / 1_048_576).toFixed(1)} MB` : `${Math.max(1, Math.round(item.boyut / 1024))} KB`;
  return `${item.ad} · ${moment(item.zaman)} · ${size}`;
}

function confirmRestore(show) {
  $('ayarlar-yedek-onay').hidden = !show;
  $('ayarlar-yedek-uyari').hidden = !show;
  $('ayarlar-yedek-geri').hidden = show;
}

const onSite = () => document.documentElement.dataset.kip === 'web'; // G-1300: orada yedek kapalı

let backupRequest = 0; // sadece en son isteğin cevabı listeyi yazar (önceki yavaş cevap yeni listeyi ezmesin)

async function refreshBackups(select = null) {
  if (onSite()) return;
  const request = ++backupRequest;
  try {
    const answer = await fetchBackups();
    if (request !== backupRequest) return;
    const list = $('ayarlar-yedek-liste');
    list.replaceChildren(...answer.yedekler.map((item) => new Option(backupLabel(item), item.ad)));
    if (select) {
      list.value = select;
      confirmRestore(false); // açık onay başka yedeğe geçmesin
    }
    $('ayarlar-yedek-geri').disabled = !answer.yedekler.length;
    if (!$('ayarlar-yedek-durum').textContent) $('ayarlar-yedek-durum').textContent = `Klasör: ${answer.klasor}`;
  } catch (error) {
    if (request === backupRequest) $('ayarlar-yedek-durum').textContent = `Yedekler okunamadı: ${error.message}`;
  }
}

function setupBackup() {
  const status = (text) => { $('ayarlar-yedek-durum').textContent = text; };
  $('ayarlar-yedek-al').addEventListener('click', async () => {
    $('ayarlar-yedek-al').disabled = true;
    status('Yedek alınıyor…');
    try {
      const answer = await createBackup(savedSettings());
      await refreshBackups(answer.ad); // önce liste: "kaydedildi" yazısı görününce yedek listede de olsun
      status(`Yedek kaydedildi: ${answer.yol}`);
    } catch (error) {
      status(`Yedek alınamadı: ${error.message}`);
    } finally {
      $('ayarlar-yedek-al').disabled = false;
    }
  });
  $('ayarlar-yedek-klasor').addEventListener('click', () => {
    openBackupFolder().then((answer) => status(`Klasör açıldı: ${answer.klasor}`)).catch((error) => status(error.message));
  });
  $('ayarlar-yedek-liste').addEventListener('change', () => confirmRestore(false));
  $('ayarlar-yedek-geri').addEventListener('click', () => {
    if ($('ayarlar-yedek-liste').value) confirmRestore(true);
  });
  $('ayarlar-yedek-onay').addEventListener('click', async () => {
    const name = $('ayarlar-yedek-liste').value;
    $('ayarlar-yedek-onay').disabled = true;
    status('Geri yükleniyor…');
    try {
      const answer = await restoreBackup(name, savedSettings());
      applySettings(answer.ayarlar);
      status(`Geri yüklendi. Önceki durum ${answer.onceki} olarak saklandı. Sayfa yenileniyor…`);
      setTimeout(() => window.location.reload(), 1500);
    } catch (error) {
      status(`Geri yüklenemedi: ${error.message}`);
      confirmRestore(false);
    } finally {
      $('ayarlar-yedek-onay').disabled = false;
    }
  });
  $('ayarlar-yedek-dosya').addEventListener('click', () => $('ayarlar-yedek-dosya-girdi').click());
  $('ayarlar-yedek-dosya-girdi').addEventListener('change', async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    try {
      const answer = await uploadBackup(file);
      await refreshBackups(answer.ad);
      status(`${file.name} listeye eklendi. Geri yüklemek için "Geri yükle"ye bas.`);
    } catch (error) {
      status(`Eklenemedi: ${error.message}`);
    }
  });
}

function setupTheme() {
  const select = $('ayarlar-tema');
  select.replaceChildren(...THEMES.map(([code, name]) => new Option(name, code)));
  select.value = themeChoice();
  select.addEventListener('change', () => setTheme(select.value));
  const line = $('ayarlar-cizgi-rengi');
  line.replaceChildren(...LINE_COLORS.map(([code, name]) => new Option(name, code)));
  line.value = lineColorChoice();
  line.addEventListener('change', () => setLineColor(line.value));
}

// G-160: dil değişince sayfa yeniden yüklenir (bütün yazılar baştan, seçilen dilde).
function setupLanguage() {
  const select = $('ayarlar-dil');
  select.replaceChildren(...LANGUAGES.map(([code, name]) => new Option(name, code)));
  select.value = languageChoice();
  select.addEventListener('change', () => setLanguage(select.value));
}

function setupClock() {
  const zone = $('ayarlar-saat-dilimi');
  zone.replaceChildren(...ZONES.map(([code, name]) => new Option(name, code)));
  const show = () => {
    const value = clockSettings();
    zone.value = value.zone;
    $('ayarlar-saat-bicimi').value = value.hour12 ? '12' : '24';
  };
  const save = () => setClockSettings({ zone: zone.value, hour12: $('ayarlar-saat-bicimi').value === '12' });
  zone.addEventListener('change', save);
  $('ayarlar-saat-bicimi').addEventListener('change', save);
  show();
}

// Menüde seçilen grubun bölümleri sağda birlikte açılır (G-1660). `name` grup ya da bölüm adıdır.
function showSection(name) {
  const dialog = $('ayarlar-penceresi');
  const group = dialog.querySelector(`.ayar-icerik[data-bolum="${name}"]`)?.dataset.grup ?? name;
  for (const item of dialog.querySelectorAll('.ayar-icerik')) item.hidden = item.dataset.grup !== group;
  for (const row of dialog.querySelectorAll('.ayar-oge[data-bolum]')) row.toggleAttribute('aria-current', false);
  const row = dialog.querySelector(`.ayar-oge[data-bolum="${group}"]`);
  row.setAttribute('aria-current', 'page');
  $('ayarlar-bolum-baslik').textContent = row.querySelector('.ayar-ad').dataset.baslik;
  dialog.querySelector('.ayar-govde').scrollTop = 0;
  if (group === 'hesap') openAccountSection();
  if (group === 'veri') {
    refreshDataState();
    confirmRestore(false);
    $('ayarlar-yedek-durum').textContent = '';
    refreshBackups();
  }
  if (group === 'entegrasyon') { $('ayarlar-gemini-durum').textContent = ''; refreshGeminiState(); refreshAiLink(); }
  if (group === 'detay') {
    refreshErrors();
    fetchVersion().then((info) => { $('ayarlar-surum').textContent = versionText(info); })
      .catch(() => { $('ayarlar-surum').textContent = 'Velmast · sürüm bilinmiyor'; });
  }
}

/** Ayarlar sayfasını açar; `section` verilirse o bölümle (G-914). */
export function openSettings(section = 'arayuz') {
  showExit();
  if (section !== 'hesap') refreshAccount(); // menüdeki Hesap satırı görünsün
  showSection(section);
  if (section === 'yapay') $('ayarlar-gemini-bolum').open = true; // atölyedeki "Gemini anahtarını gir"
  $('ayarlar-penceresi').showModal();
  document.querySelector('#ayarlar-liste [aria-current]').focus();
}

export function setupSettings() {
  setupTheme();
  setupLanguage();
  setupClock();
  setupStartScreenSettings(); // G-922
  setupErrorLog();
  setupBackup();
  setupGeminiKey();
  setupAiLink();
  setupAccount(); // G-942
  $('dogum-bildirimi-yaz').addEventListener('click', () => { $('dogum-bildirimi').hidden = true; openSettings('hesap'); }); // G-1536
  $('ayarlar').addEventListener('click', () => openSettings());
  for (const row of document.querySelectorAll('#ayarlar-liste .ayar-oge[data-bolum]')) {
    row.addEventListener('click', () => showSection(row.dataset.bolum));
  }
  // Enter kutunun kendi Kaydet'ine basar; yoksa formun tek gönder düğmesi (Kapat) sayfayı kapatırdı.
  $('ayarlar-gemini-anahtari').addEventListener('keydown', (event) => {
    if (event.key !== 'Enter') return;
    event.preventDefault();
    $('ayarlar-gemini-kaydet').click();
  });
  $('ayarlar-veri-guncelle').addEventListener('click', startRefresh);
  window.addEventListener('pywebviewready', showExit);
  showExit();
  $('ayarlar-cikis').addEventListener('click', () => {
    if (exitAvailable()) window.pywebview.api.cikis();
  });
  $('ayarlar-kaldir').addEventListener('click', () => window.pywebview.api.kaldir());
  $('ayarlar-guncelleme').addEventListener('click', runUpdateCheck);
}
