// Ayarlar (10.12): üst çubuğun sağındaki dişli düğmesi bu pencereyi açar.
// Çıkış: sadece masaüstü uygulamasında (Vela.exe penceresi, pywebview) görünür; tarayıcıda program kapatılamaz.
import { $ } from './dom.js';
import { isoDay } from './format.js';
import {
  checkForUpdate, clearErrorLog, createBackup, deleteGeminiKey, fetchBackups, fetchAiLink, fetchDataRefresh, fetchErrorLog, fetchErrorText, fetchGeminiKey, fetchSearchBudget, fetchVersion, saveSearchLimit,
  openBackupFolder, openErrorFolder, restoreBackup, saveGeminiKey, saveProblemReport, startDataRefresh, switchAiLink, uploadBackup,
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
  $('ayarlar-deger-yapay').textContent = state.var ? 'Anahtar kayıtlı' : 'Anahtar yok';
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
    .catch(() => { if (mine === geminiRequest) $('ayarlar-deger-yapay').textContent = ''; });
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

// G-1550: yapay zeka bağlantısı. Site kipinde yolu yoktur; bölümü de gizlidir.
function showAiLink(state) {
  $('ayarlar-baglanti-ac').hidden = state.acik;
  $('ayarlar-baglanti-kapat').hidden = !state.acik;
  $('ayarlar-baglanti-kurulum').hidden = !state.acik;
  $('ayarlar-baglanti-durum').textContent = state.acik ? 'Bağlantı açık.' : 'Bağlantı kapalı.';
  $('ayarlar-baglanti-son').textContent = state.son ? `Son kullanım: ${moment(state.son.an)} (${state.son.arac})` : '';
  const choice = $('ayarlar-baglanti-program');
  const before = choice.value;
  choice.replaceChildren(...state.kurulum.map((item) => new Option(item.ad)));
  if (state.kurulum.some((item) => item.ad === before)) choice.value = before;
  const show = () => showAiSetup(state.kurulum.find((item) => item.ad === choice.value) ?? { metin: '' });
  choice.onchange = show;
  show();
}

function showAiSetup(item) {
  $('ayarlar-baglanti-metin').textContent = item.metin;
  $('ayarlar-baglanti-kaldir').textContent = item.kaldir ?? '';
  $('ayarlar-baglanti-kaldir').hidden = !item.kaldir;
  let step = "1. Metni kopyala. 2. Bir terminale (PowerShell) yapıştır ve Enter'a bas. 3. Yapay zeka programında yeni bir oturum aç. Velmast açıkken çalışır.";
  if (item.dosya) step = `1. Metni kopyala. 2. ${item.dosya} dosyasına ekle (dosya yoksa oluştur). 3. Programı yeniden başlat. Velmast açıkken çalışır.`;
  else if (!item.kaldir) step = '1. Metni kopyala. 2. Aşağıdaki adresi yapay zeka programının MCP ayarlarına ekle. 3. Programı yeniden başlat. Velmast açıkken çalışır.';
  $('ayarlar-baglanti-adim').textContent = step;
}

function refreshAiLink() {
  if (document.documentElement.dataset.kip === 'web') return;
  fetchAiLink().then(showAiLink).catch((error) => { $('ayarlar-baglanti-durum').textContent = error.message; });
}

function setupAiLink() {
  const change = (on) => switchAiLink(on).then(showAiLink).catch((error) => { $('ayarlar-baglanti-durum').textContent = error.message; });
  $('ayarlar-baglanti-ac').addEventListener('click', () => change(true));
  $('ayarlar-baglanti-kapat').addEventListener('click', () => change(false));
  $('ayarlar-baglanti-kopyala').addEventListener('click', () => copyText('ayarlar-baglanti-metin', 'ayarlar-baglanti-durum', 'Metin panoya kopyalandı.'));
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

function showErrorCount() {
  fetchErrorLog().then((answer) => { $('ayarlar-deger-hatalar').textContent = errorCountText(answer.toplam); })
    .catch(() => { $('ayarlar-deger-hatalar').textContent = ''; });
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
    $('ayarlar-deger-yedek').textContent = answer.yedekler.length ? `Son: ${moment(answer.yedekler[0].zaman)}` : 'Yedek yok';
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

// G-424: Ayarlar → Haber araması (Nedensellik sorularındaki Google aramasının aylık sınırı ve sayacı).
export function searchBudgetText(state) {
  return `Bu ay ${state.used} / ${state.limit} arama kullanıldı; ${state.left} kaldı.`;
}

function showSearchBudget(state, fillInput = true) {
  $('ayarlar-deger-arama').textContent = `${state.used} / ${state.limit}`;
  if (fillInput) $('ayarlar-arama-sinir').value = state.limit;
  const status = $('ayarlar-arama-durum');
  status.textContent = searchBudgetText(state);
  status.classList.toggle('nd-uyari', Boolean(state.warning));
  if (state.warning) status.textContent += ' Sınıra yaklaşıldı.';
}

function refreshSearchBudget(fillInput = true) {
  return fetchSearchBudget().then((state) => showSearchBudget(state, fillInput))
    .catch(() => { $('ayarlar-deger-arama').textContent = ''; });
}

function setupSearchBudget() {
  $('ayarlar-arama-kaydet').addEventListener('click', () => {
    const text = $('ayarlar-arama-sinir').value.trim();
    const limit = Number(text);
    if (text === '' || !Number.isInteger(limit) || limit < 0 || limit > 100000) { // boş kutu 0 sayılmaz
      $('ayarlar-arama-durum').textContent = 'Sınır 0 ile 100000 arasında tam sayı olmalı.';
      return;
    }
    saveSearchLimit(limit).then((state) => showSearchBudget(state))
      .catch((error) => { $('ayarlar-arama-durum').textContent = `Kaydedilemedi: ${error.message}`; });
  });
}

// Satır değerleri: listede seçili olan görünür (ör. "Tema   Koyu ›").
function showRowValues() {
  const option = (id) => $(id).selectedOptions[0]?.textContent ?? '';
  $('ayarlar-deger-tema').textContent = option('ayarlar-tema');
  $('ayarlar-deger-dil').textContent = option('ayarlar-dil');
  $('ayarlar-deger-acilis').textContent = option('ayarlar-acilis');
  const hours = $('ayarlar-saat-bicimi').value === '12' ? '12 saat' : '24 saat';
  $('ayarlar-deger-saat').textContent = `${option('ayarlar-saat-dilimi')} · ${hours}`;
}

// Listeyle bölüm arasında geçiş; section adı yoksa liste.
function showSection(name) {
  const dialog = $('ayarlar-penceresi');
  const section = name ? dialog.querySelector(`.ayar-icerik[data-bolum="${name}"]`) : null;
  for (const item of dialog.querySelectorAll('.ayar-icerik')) item.hidden = item !== section;
  $('ayarlar-liste').hidden = Boolean(section);
  $('ayarlar-geri').hidden = !section;
  $('ayarlar-baslik').textContent = section ? section.dataset.baslik : 'Ayarlar';
  if (!section) {
    showRowValues();
    showErrorCount();
    refreshBackups();
    refreshSearchBudget(false);
    refreshGeminiState();
    refreshAccount();
  }
  if (name === 'hesap') openAccountSection();
  if (name === 'arama') refreshSearchBudget();
  if (name === 'veri') refreshDataState();
  if (name === 'yapay') { $('ayarlar-gemini-durum').textContent = ''; refreshGeminiState(); refreshAiLink(); }
  if (name === 'hatalar') refreshErrors();
  if (name === 'yedek') {
    confirmRestore(false);
    $('ayarlar-yedek-durum').textContent = '';
    refreshBackups();
  }
  if (name === 'hakkinda') {
    fetchVersion().then((info) => { $('ayarlar-surum').textContent = versionText(info); })
      .catch(() => { $('ayarlar-surum').textContent = 'Velmast · sürüm bilinmiyor'; });
  }
}

/** Ayarlar penceresini açar; `section` verilirse o bölümle (G-914). */
export function openSettings(section = null) {
  showExit();
  showSection(section);
  $('ayarlar-penceresi').showModal();
}

export function setupSettings() {
  setupTheme();
  setupLanguage();
  setupClock();
  setupStartScreenSettings(); // G-922
  setupErrorLog();
  setupBackup();
  setupSearchBudget();
  setupGeminiKey();
  setupAiLink();
  setupAccount(); // G-942
  $('dogum-bildirimi-yaz').addEventListener('click', () => { $('dogum-bildirimi').hidden = true; openSettings('hesap'); }); // G-1536
  $('ayarlar').addEventListener('click', () => openSettings());
  for (const row of document.querySelectorAll('#ayarlar-liste .ayar-oge[data-bolum]')) {
    row.addEventListener('click', () => showSection(row.dataset.bolum));
  }
  $('ayarlar-geri').addEventListener('click', () => showSection(null));
  $('ayarlar-veri-guncelle').addEventListener('click', startRefresh);
  window.addEventListener('pywebviewready', showExit);
  showExit();
  $('ayarlar-cikis').addEventListener('click', () => {
    if (exitAvailable()) window.pywebview.api.cikis();
  });
  $('ayarlar-kaldir').addEventListener('click', () => window.pywebview.api.kaldir());
  $('ayarlar-guncelleme').addEventListener('click', runUpdateCheck);
}
