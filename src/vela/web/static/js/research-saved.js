// G-771 (13.12): Geriye dönük testte açılan aday adlandırılıp kaydedilir; kayıtlı stratejiler "Kayıtlı" sekmesinde
// birikir ve oradan Çapraz teste ya da editöre gönderilir. Kayıt atölyedeki kayıtlı stratejilerle aynı
// klasördedir (`/api/strategies`). Adayın keşif listesi kodun başına yorum olarak yazılır (sunucu
// `saved_strategies.discovery_of` aynı biçimi okur): çapraz test o sembolleri sayıma katmaz.

//
// G-807 (18.12): her satırda "Takibe al" stratejiyi keşif listesiyle ya da "Takip listesi"nde seçilen listeyle
// kağıt işlem kaydına alır (`POST /api/paper`; kayıt arka planda, paper-background.js). "Takipte" sekmesinde açık
// takiplerin özeti ve "Durdur". Eski İleri test ekranı geri gelmez; aynı strateji aynı listede iki kez takibe alınmaz.

import {
  fetchSavedStrategies, fetchSavedStrategy, saveStrategy, deleteSavedStrategy, fetchUniverses, fetchPaper, startPaper,
  setPaperActive,
} from './api.js';
import { $, element, confirmFirst, messageRow, tipMark } from './dom.js';
import { locale } from './i18n.js';
import { formatPrice, percent, tone, withPercent } from './format.js';
import { barLabel } from './bar-line.js';
import { researchSettings } from './assumptions.js';
import { openSavedInCrossTest } from './cross-test.js';
import { button } from './report-content.js';
import { showCount, showTab } from './research-tabs.js';
import { rowSummaries } from './row-summary.js';
import { paperDetail } from './paper-detail.js';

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

let openInEditor = () => {};
// Aynı adayın özeti ve raporu ayrı kutulardır: yazılan ad, durum yazısı ve üstüne yazma onayı (hangi ad için
// verildiği) ikisinde ortaktır.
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

/** "Kayıtlı" sekmesinin tablosu (en yeni üstte). */
export async function loadSavedList() {
  const body = $('kayitli-fikirler').querySelector('tbody');
  let items;
  try {
    items = await fetchSavedStrategies();
  } catch (error) {
    body.replaceChildren(messageRow(error.message, 4));
    return;
  }
  showCount('kayitli', items.length);
  if (!items.length) {
    body.replaceChildren(messageRow('Henüz kayıtlı strateji yok. Bir adayı açıp "Kaydet"e bas.', 4));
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
    const toEditor = smallButton('Editörde aç', async () => {
      try {
        openInEditor((await fetchSavedStrategy(item.file)).code);
      } catch (error) {
        listStatus(error.message);
      }
    });
    toEditor.dataset.islem = 'editorde-ac'; // G-1484: telefonda gizli, editör orada yok
    actions.append(
      smallButton('Çapraz test', () => openSavedInCrossTest(item.file)),
      smallButton('Takibe al', () => track(item)),
      toEditor,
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
    const tested = { strategy: item.file, ...researchSettings() }; // G-2153: takip, bu sayfadaki testin varsayımlarıyla
    const result = await startPaper(list ? { ...tested, universe: list } : { ...tested, discovery: true });
    listStatus(`Takibe alındı: ${result.name} (${result.source}, ${result.symbols.length} sembol). İlk gün kapanıştan sonra yazılır.`);
  } catch (error) {
    listStatus(error.message); // takip eklenmedi: tablo yeniden çizilirse basılmış "Durdur"un onayı kaybolurdu
    return;
  }
  showTab('takip');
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
  const years = item.days / evidence.year_days;
  const cell = element('td', 'sure-hucresi');
  const bar = element('span', 'sure-cubugu');
  const done = element('i');
  done.style.width = `${Math.min(100, 100 * years / evidence.needed_years)}%`;
  bar.append(done);
  cell.append(bar, element('span', '', `${formatPrice(years, 1)} / ${formatPrice(evidence.needed_years, 1)} yıl`));
  return cell;
}

const wholePercent = (share) => withPercent(formatPrice(100 * share, 0));

/** G-1010: "Süre" başlığındaki "?": gereken sürenin açıklaması. */
function renderEvidence(evidence) {
  const lines = ['1–3 aylık sonuç kanıt değildir.'];
  if (evidence) {
    lines.push(`Kanıt için gereken süre yaklaşık ${formatPrice(evidence.needed_years, 1)} yıl: al-tut'u gerçekten geçen iyi `
      + `bir strateji bile bu sürede ${wholePercent(evidence.power)}, 6 ayda ise sadece ${wholePercent(evidence.chance_6m)} olasılıkla kanıtlanır.`,
    '"İyi strateji": al-tut\'a yıllık farkı, bu farkın yıllık oynaklığı kadar olan. Daha zayıf bir stratejide süre daha da uzundur.');
  }
  if (evidence?.family > 1) {
    lines.push(`${evidence.family} takip denendiği için (durdurulanlar dahil) süre uzadı: çok takipten birinin şansla iyi çıkması daha kolaydır.`);
  }
  $('takip-kanit').replaceChildren(tipMark(...lines.map((text) => element('span', '', text))));
}

function trackingRow(item, evidence) {
  const row = element('tr', 'tiklanir');
  row.dataset.takip = String(item.id);
  const name = element('td');
  const open = element('button', 'satir-adi', item.name);
  open.type = 'button';
  open.translate = false;
  open.title = 'Canlı kaydı aynı günlerin geçmiş testiyle karşılaştırır';
  name.append(open);
  if (item.code_note) name.append(element('p', 'takip-uyarisi', item.code_note)); // G-1150: kayıtlı strateji sonradan değişti ya da silindi; takip eski kodla sürer
  row.addEventListener('click', () => details.toggle(row.dataset.takip));
  const list = element('td', '', item.source);
  list.translate = false;
  const started = element('td', '', savedDay(item.created_at));
  const days = element('td', 'sayi', String(item.days));
  const gap = item.paper_return === null || item.bench_return === null ? null : item.paper_return - item.bench_return;
  // Arka plandaki yenileme iki basışın arasına düşerse onay bekleyen düğme yeni satıra taşınır; "Emin misin?" kaybolmaz.
  const waiting = $('acik-takipler').querySelector(`tr[data-takip="${item.id}"] .kayit-dugmeleri button[data-onay]`);
  const stop = waiting ?? smallButton('Durdur', async (button) => {
    if (!confirmFirst(button, 'Emin misin?')) return;
    try {
      await setPaperActive(item.id, false);
      if (details.key() === String(item.id)) details.close();
      listStatus(`Takip durduruldu: ${item.name} (${item.source}). Kayıtlı günler saklanır.`);
    } catch (error) {
      listStatus(error.message);
    }
    loadTrackings();
  });
  const actions = element('td', 'kayit-dugmeleri');
  actions.addEventListener('click', (event) => event.stopPropagation()); // "Durdur" ayrıntıyı açmaz
  actions.append(item.active ? stop : element('span', 'soluk-not', 'Durduruldu'));
  row.classList.toggle('durmus', !item.active);
  row.append(name, list, started, days, returnCell(item.paper_return), returnCell(item.bench_return),
    returnCell(gap), neededCell(item, evidence), actions);
  return row;
}

// G-1150: satıra basınca canlı kayıt ile geçmiş testin karşılaştırması altında açılır.
const details = rowSummaries({
  table: $('acik-takipler'),
  keyOf: (row) => row.dataset.takip,
  build: (id) => {
    const shown = $('acik-takipler').querySelector(`tr[data-takip="${id}"]`).cells[3].textContent;
    return paperDetail(id, (days) => { if (String(days) !== shown) loadTrackings(); }); // arka planda yeni gün yazılmış
  },
});

/** Açık takiplerin özeti (veri okumaz; sadece kayıtlı günlerden). */
export async function loadTrackings() {
  let items;
  let evidence;
  try {
    const answer = await fetchPaper();
    // Gün yazmış durdurulan takip de görünür: gereken süreye sayılır (G-2115)
    items = answer.trackings.filter((item) => item.active || item.days).sort((a, b) => b.active - a.active);
    ({ evidence } = answer);
  } catch (error) {
    renderEvidence(null);
    details.draw([messageRow(error.message, 9)]);
    return;
  }
  const open = items.filter((item) => item.active).length;
  showCount('takip', open);
  details.draw((items.length ? items.map((item) => trackingRow(item, evidence))
    : [messageRow('Açık takip yok. Kayıtlı bir stratejide "Takibe al"a bas.', 9)]));
  renderEvidence(open ? evidence : null);
}

/** Üstüne yazma onayı `name` için bekler (null: beklemez); özetteki ve rapordaki düğme aynı şeyi söyler. */
function askOverwrite(name) {
  draft.confirmFor = name;
  for (const save of document.querySelectorAll('[data-islem="kaydet"]')) save.textContent = name === null ? 'Kaydet' : 'Üstüne yaz?';
}

/** Adayın ad kutusu, "Kaydet" düğmesi ve sonucu; aynı ad varsa ikinci basış üstüne yazar. */
export function saveControls(candidate, session) {
  if (draft.id !== candidate.id) Object.assign(draft, { id: candidate.id, name: candidate.name ?? '', status: '', confirmFor: null });
  const input = element('input', 'aday-kayit-adi');
  input.type = 'text';
  input.maxLength = 80;
  input.value = draft.name;
  input.setAttribute('aria-label', 'Kaydedilecek ad');
  input.translate = false;
  const status = element('p', 'soluk-not', draft.status);
  status.dataset.kayitDurumu = '';
  status.setAttribute('role', 'status');
  const show = (text) => {
    draft.status = text;
    status.textContent = text;
  };
  const save = button(draft.confirmFor === null ? 'Kaydet' : 'Üstüne yaz?', 'kaydet', async () => {
    // Üstüne yazma onayı sadece verildiği ad için geçerli; ad değiştiyse yeniden sorulur.
    const overwrite = draft.confirmFor !== null && draft.confirmFor === input.value.trim();
    askOverwrite(null);
    try {
      const result = await saveStrategy(withDiscovery(candidate.code, session), overwrite, input.value);
      show(`Kaydedildi: ${result.name}`);
      loadSavedList();
      loadTrackings();
    } catch (error) {
      if (error.status === 409) {
        askOverwrite(input.value.trim());
        show(`${error.message}. Üstüne yazmak için tekrar bas.`);
      } else {
        show(error.message);
      }
    }
  });
  save.disabled = !candidate.result;
  input.addEventListener('input', () => {
    draft.name = input.value;
    if (draft.confirmFor !== null) askOverwrite(null);
  });
  return { buttons: [input, save], status };
}

export function setupSavedList(workshop) {
  openInEditor = workshop;
  $('takip-listesi').addEventListener('change', (event) => {
    try { localStorage.setItem(TRACK_LIST_KEY, event.target.value); } catch { /* seçim bu oturumda geçerli */ }
  });
}
