// G-771 (13.12): Strateji fikirlerinde seçili aday adlandırılıp kaydedilir; kayıtlı stratejiler sayfanın sol
// tarafında birikir ve oradan Çapraz teste ya da atölyeye gönderilir. Kayıt atölyedeki kayıtlı stratejilerle aynı
// klasördedir (`/api/strategies`). Adayın keşif listesi kodun başına yorum olarak yazılır (sunucu
// `saved_strategies.discovery_of` aynı biçimi okur): çapraz test o sembolleri sayıma katmaz.

//
// G-807 (18.12): her satırda "Takibe al" stratejiyi keşif listesiyle ya da "Takip listesi"nde seçilen listeyle
// kağıt işlem kaydına alır (`POST /api/paper`; kayıt arka planda, paper-background.js). Tablonun altında açık
// takiplerin özeti ve "Durdur". Eski İleri test ekranı geri gelmez; aynı strateji aynı listede iki kez takibe alınmaz.

import {
  fetchSavedStrategies, fetchSavedStrategy, saveStrategy, deleteSavedStrategy, fetchUniverses, fetchPaper, startPaper,
  setPaperActive,
} from './api.js';
import { $, element, confirmFirst, messageRow } from './dom.js';
import { locale } from './i18n.js';
import { formatPrice, percent, tone, withPercent } from './format.js';
import { barLabel } from './bar-line.js';
import { openSavedInCrossTest } from './cross-test.js';
import { keepPaperDetail, togglePaperDetail } from './paper-detail.js';

const HEADER = '# Keşif listesi: ';
const FORMER = '# Keşifteki eski üyeler: '; // G-1032: çapraz testte sayılmaz, takibe girmez
const TRACK_LIST_KEY = 'vela.takip.liste'; // "Takip listesi" seçimi ('' = keşif listesi)

/** Kodun başına keşif satırı (zaten varsa kod olduğu gibi). */
export function withDiscovery(code, session) {
  if (code.startsWith(HEADER) || !session?.universe?.length) return code;
  const name = (session.universe_name ?? '–').replaceAll('|', '/').replaceAll('\n', ' ').trim() || '–';
  const former = session.former?.length ? `${FORMER}${session.former.join(', ')}\n` : '';
  return `${HEADER}${name} | ${session.universe.join(', ')}\n${former}${code}`;
}

let openInWorkshop = () => {};
// Çalışan araştırma 2 sn'de bir sağ paneli yeniden çizer: aynı aday seçiliyken yazılan ad, durum yazısı ve üstüne
// yazma onayı (hangi ad için verildiği) korunur.
const draft = { id: null, name: '', status: '', confirmFor: null };

function listStatus(text) {
  $('kayitli-durum').textContent = text;
}

/** Kayıt günü kullanıcının saatine göre (sunucu UTC yazar). */
function savedDay(text) {
  const date = text ? new Date(text) : null;
  return date && !Number.isNaN(date.getTime())
    ? date.toLocaleDateString(locale(), { day: '2-digit', month: '2-digit', year: 'numeric' }) : '';
}

function smallButton(text, onClick) {
  const button = element('button', 'dugme kucuk-dugme', text);
  button.type = 'button';
  button.addEventListener('click', () => onClick(button));
  return button;
}

/** Sol taraftaki "Kayıtlı stratejiler" tablosu (en yeni üstte). */
export async function loadSavedList() {
  const body = $('kayitli-fikirler').querySelector('tbody');
  let items;
  try {
    items = await fetchSavedStrategies();
  } catch (error) {
    const row = element('tr');
    const cell = element('td', 'soluk-not', error.message);
    cell.colSpan = 4;
    row.append(cell);
    body.replaceChildren(row);
    return;
  }
  if (!items.length) {
    const row = element('tr');
    const cell = element('td', 'soluk-not', 'Henüz kayıtlı strateji yok. Bir aday seçip sağdaki "Kaydet"e bas.');
    cell.colSpan = 4;
    row.append(cell);
    body.replaceChildren(row);
    return;
  }
  body.replaceChildren(...items.map((item) => {
    const row = element('tr');
    row.dataset.kayit = item.file;
    const name = element('td', '', item.name);
    name.translate = false;
    if (item.timeframe && item.timeframe !== '1d') { // G-1774: günlük değilse mumu
      name.replaceChildren(element('span', '', item.name), ' ', element('span', 'soluk-not', barLabel(item.timeframe)));
      name.translate = true;
      name.firstChild.translate = false;
    }
    const list = element('td', '', item.discovery_name ?? '–');
    list.translate = false;
    const actions = element('td', 'kayit-dugmeleri');
    actions.append(
      smallButton('Çapraz test', () => openSavedInCrossTest(item.file)),
      smallButton('Takibe al', () => track(item)),
      smallButton('Atölyede aç', async () => {
        try {
          openInWorkshop((await fetchSavedStrategy(item.file)).code);
        } catch (error) {
          listStatus(error.message);
        }
      }),
      smallButton('Sil', async (button) => {
        if (!confirmFirst(button, 'Emin misin?')) return;
        try {
          await deleteSavedStrategy(item.file);
          listStatus('');
        } catch (error) {
          listStatus(error.message);
        }
        loadSavedList();
        loadTrackings(); // G-1150: silinen stratejinin takibinde uyarı görünsün
      }),
    );
    row.append(name, list, element('td', '', savedDay(item.updated_at)), actions);
    return row;
  }));
}

// --- Sanal portföyde takip (G-807) ------------------------------------------------

async function track(item) {
  const list = $('takip-listesi').value;
  if (!list && !item.discovery_name) {
    listStatus(`${item.name}: keşif listesi yok; "Takip listesi"nden bir liste seç.`);
    return;
  }
  try {
    const result = await startPaper(list ? { strategy: item.file, universe: list } : { strategy: item.file, discovery: true });
    listStatus(`Takibe alındı: ${result.name} (${result.source}, ${result.symbols.length} sembol). İlk gün kapanıştan sonra yazılır.`);
  } catch (error) {
    listStatus(error.message);
  }
  loadTrackings();
}

export async function loadTrackLists() {
  const select = $('takip-listesi');
  const universes = await fetchUniverses().catch(() => []);
  let stored = '';
  try { stored = localStorage.getItem(TRACK_LIST_KEY) ?? ''; } catch { /* saklama kapalı: keşif listesi */ }
  const first = element('option', '', 'Keşif listesi');
  first.value = '';
  select.replaceChildren(first, ...universes.map(({ name, count }) => {
    const option = element('option', '', `${name} (${count})`);
    option.value = name;
    option.translate = false;
    return option;
  }));
  select.value = universes.some(({ name }) => name === stored) ? stored : '';
}

function returnCell(value) {
  const missing = value === null || value === undefined;
  return element('td', `sayi ${missing ? '' : tone(value)}`, missing ? '–' : percent(value, true));
}

/** G-1010: kaydın uzunluğu / kanıt için gereken süre (yıl). */
function neededCell(item, evidence) {
  return element('td', 'sayi', `${formatPrice(item.days / evidence.year_days, 1)} / ${formatPrice(evidence.needed_years, 1)} yıl`);
}

const wholePercent = (share) => withPercent(formatPrice(100 * share, 0));

/** G-1010: tablonun altında gereken sürenin açıklaması; açık takip yoksa boş. */
function renderEvidence(evidence) {
  const lines = evidence ? [`Kanıt için gereken süre yaklaşık ${formatPrice(evidence.needed_years, 1)} yıl: al-tut'u gerçekten geçen iyi `
    + `bir strateji bile bu sürede ${wholePercent(evidence.power)}, 6 ayda ise sadece ${wholePercent(evidence.chance_6m)} olasılıkla kanıtlanır.`,
  '"İyi strateji": al-tut\'a yıllık farkı, bu farkın yıllık oynaklığı kadar olan. Daha zayıf bir stratejide süre daha da uzundur.'] : [];
  if (evidence?.family > 1) {
    lines.push(`${evidence.family} takip denendiği için (durdurulanlar dahil) süre uzadı: çok takipten birinin şansla iyi çıkması daha kolaydır.`);
  }
  $('takip-kanit').replaceChildren(...lines.map((text) => element('p', 'soluk-not', text)));
}

function trackingRow(item, evidence) {
  const row = element('tr');
  row.dataset.takip = String(item.id);
  const name = element('td', '', item.name);
  name.translate = false;
  if (item.code_note) { // G-1150: kayıtlı strateji sonradan değişti ya da silindi; takip eski kodla sürer
    name.replaceChildren(element('span', '', item.name));
    name.translate = true;
    name.firstChild.translate = false;
    name.append(element('p', 'takip-uyarisi', item.code_note));
  }
  const list = element('td', '', item.source);
  list.translate = false;
  const started = element('td', '', savedDay(item.created_at));
  const days = element('td', 'sayi', String(item.days));
  const gap = item.paper_return === null || item.bench_return === null ? null : item.paper_return - item.bench_return;
  const stop = smallButton('Durdur', async (button) => {
    if (!confirmFirst(button, 'Emin misin?')) return;
    try {
      await setPaperActive(item.id, false);
      listStatus(`Takip durduruldu: ${item.name} (${item.source}). Kayıtlı günler saklanır.`);
    } catch (error) {
      listStatus(error.message);
    }
    loadTrackings();
  });
  const actions = element('td', 'kayit-dugmeleri');
  const detail = smallButton('Ayrıntı', async () => {
    const recorded = await togglePaperDetail(item.id);
    if (recorded !== null && recorded !== item.days) loadTrackings(); // arka planda yeni gün yazılmış: tablo da yenilensin
  });
  detail.dataset.ayrinti = String(item.id);
  detail.title = 'Canlı kaydı aynı günlerin geçmiş testiyle karşılaştırır';
  detail.setAttribute('aria-controls', 'takip-ayrinti');
  actions.append(detail, stop);
  row.append(name, list, started, days, returnCell(item.paper_return), returnCell(item.bench_return),
    returnCell(gap), neededCell(item, evidence), actions);
  return row;
}

/** Açık takiplerin özeti (veri okumaz; sadece kayıtlı günlerden). */
export async function loadTrackings() {
  const body = $('acik-takipler').querySelector('tbody');
  let items;
  let evidence;
  try {
    const answer = await fetchPaper();
    items = answer.trackings.filter((item) => item.active);
    ({ evidence } = answer);
  } catch (error) {
    renderEvidence(null);
    body.replaceChildren(messageRow(error.message, 9));
    return;
  }
  body.replaceChildren(...(items.length ? items.map((item) => trackingRow(item, evidence))
    : [messageRow('Açık takip yok. Kayıtlı bir stratejide "Takibe al"a bas.', 9)]));
  renderEvidence(items.length ? evidence : null);
  keepPaperDetail(items.map((item) => item.id));
}

/** Seçili adayın ad kutusu ve "Kaydet" düğmesi; aynı ad varsa ikinci basış üstüne yazar. */
export function saveRow(candidate, session) {
  if (draft.id !== candidate.id) Object.assign(draft, { id: candidate.id, name: candidate.name ?? '', status: '', confirmFor: null });
  const hadFocus = document.activeElement?.id === 'aday-kayit-adi';
  const wrapper = element('div', 'aday-kayit');
  const input = element('input', 'istek-alani aday-kayit-adi');
  input.id = 'aday-kayit-adi';
  input.maxLength = 80;
  input.value = draft.name;
  input.setAttribute('aria-label', 'Kaydedilecek ad');
  input.translate = false;
  const status = element('span', 'soluk-not', draft.status);
  status.id = 'aday-kayit-durum';
  const show = (text) => {
    draft.status = text;
    status.textContent = text;
  };
  const button = smallButton(draft.confirmFor === null ? 'Kaydet' : 'Üstüne yaz?', async () => {
    // Üstüne yazma onayı sadece verildiği ad için geçerli; ad değiştiyse yeniden sorulur.
    const overwrite = draft.confirmFor !== null && draft.confirmFor === input.value.trim();
    draft.confirmFor = null;
    button.textContent = 'Kaydet';
    try {
      const result = await saveStrategy(withDiscovery(candidate.code, session), overwrite, input.value);
      show(`Kaydedildi: ${result.name}`);
      loadSavedList();
      loadTrackings();
    } catch (error) {
      if (error.status === 409) {
        draft.confirmFor = input.value.trim();
        button.textContent = 'Üstüne yaz?';
        show(`${error.message}. Üstüne yazmak için tekrar bas.`);
      } else {
        show(error.message);
      }
    }
  });
  button.id = 'aday-kaydet';
  button.disabled = !candidate.result;
  input.addEventListener('input', () => {
    draft.name = input.value;
    if (draft.confirmFor !== null) {
      draft.confirmFor = null;
      button.textContent = 'Kaydet';
    }
  });
  wrapper.append(element('span', 'alan-etiketi', 'Ad'), input, button, status);
  if (hadFocus) requestAnimationFrame(() => input.focus());
  return wrapper;
}

export function setupSavedList(workshop) {
  openInWorkshop = workshop;
  $('takip-listesi').addEventListener('change', (event) => {
    try { localStorage.setItem(TRACK_LIST_KEY, event.target.value); } catch { /* seçim bu oturumda geçerli */ }
  });
}
