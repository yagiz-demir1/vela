// G-771 (Yağız 13.12): Strateji fikirlerinde seçili aday adlandırılıp kaydedilir; kayıtlı stratejiler sayfanın sol
// tarafında birikir ve oradan Çapraz teste ya da atölyeye gönderilir. Kayıt atölyedeki kayıtlı stratejilerle aynı
// klasördedir (`/api/strategies`). Adayın keşif listesi kodun başına yorum olarak yazılır (sunucu
// `saved_strategies.discovery_of` aynı biçimi okur): çapraz test o sembolleri sayıma katmaz.
// G-810 (Yağız 18.12): her satırda "Takibe al" stratejiyi keşif listesiyle ya da seçilen listeyle kağıt işlem kaydına
// sokar (`/api/paper`, forward/paper.py); altta açık takiplerin kısa özeti ve "Durdur". Kağıt işlem ekranı geri gelmez.

import {
  fetchSavedStrategies, fetchSavedStrategy, saveStrategy, deleteSavedStrategy, fetchPaper, startPaper, setPaperActive,
  fetchUniverses,
} from './api.js';
import { $, element, confirmFirst, messageRow } from './dom.js';
import { locale } from './i18n.js';
import { percent, tone } from './format.js';
import { openSavedInCrossTest } from './cross-test.js';

const HEADER = '# Keşif listesi: ';

/** Kodun başına keşif satırı (zaten varsa kod olduğu gibi). */
export function withDiscovery(code, session) {
  if (code.startsWith(HEADER) || !session?.universe?.length) return code;
  const name = (session.universe_name ?? '–').replaceAll('|', '/').replaceAll('\n', ' ').trim() || '–';
  return `${HEADER}${name} | ${session.universe.join(', ')}\n${code}`;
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
    const list = element('td', '', item.discovery_name ?? '–');
    list.translate = false;
    const actions = element('td', 'kayit-dugmeleri');
    actions.append(
      smallButton('Takibe al', () => pickTrackingList(item, actions)),
      smallButton('Çapraz test', () => openSavedInCrossTest(item.file)),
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
      }),
    );
    row.append(name, list, element('td', '', savedDay(item.updated_at)), actions);
    return row;
  }));
}

const DISCOVERY = '__kesif';

/** "Takibe al": satırın düğmeleri yerine liste seçimi (keşif listesi önce), "Başlat" ve "Vazgeç". */
async function pickTrackingList(item, cell) {
  const buttons = [...cell.childNodes];
  const restore = () => cell.replaceChildren(...buttons);
  const select = element('select', 'kucuk-kontrol takip-listesi');
  select.setAttribute('aria-label', 'Takip edilecek liste');
  if (item.discovery?.length) {
    const option = new Option(`Keşif listesi: ${item.discovery_name ?? '–'}`, DISCOVERY);
    option.translate = false;
    select.append(option);
  }
  try {
    for (const universe of await fetchUniverses()) {
      if (universe.count > 0) select.append(new Option(`${universe.name} (${universe.count})`, universe.name));
    }
  } catch (error) {
    trackingStatus(error.message);
  }
  const start = smallButton('Başlat', async () => {
    const body = select.value === DISCOVERY
      ? { strategy: item.file, discovery: true } : { strategy: item.file, universe: select.value };
    try {
      const tracking = await startPaper(body);
      trackingStatus(`Takip başladı: ${tracking.name} · ${tracking.source}`);
      restore();
      loadTrackings();
    } catch (error) {
      trackingStatus(error.message);
    }
  });
  start.disabled = !select.options.length;
  const wrapper = element('span', 'takip-secimi');
  wrapper.append(select, start, smallButton('Vazgeç', restore));
  cell.replaceChildren(wrapper);
}

function trackingStatus(text) {
  $('takip-durum').textContent = text;
}

/** Değer hücresi: yüzde, renkli; eksikse "–". */
function returnCell(value) {
  return element('td', `sayi ${tone(value)}`.trim(), percent(value, true));
}

/** "Açık takipler": başlangıç, gün, strateji ve al-tut getirisi, fark; her satırda "Durdur". */
export async function loadTrackings() {
  const body = $('acik-takipler').querySelector('tbody');
  let items;
  try {
    items = (await fetchPaper()).trackings.filter((item) => item.active);
  } catch (error) {
    body.replaceChildren(messageRow(error.message, 8));
    return;
  }
  if (!items.length) {
    body.replaceChildren(messageRow('Açık takip yok. Kayıtlı bir stratejide "Takibe al"a bas.', 8));
    return;
  }
  body.replaceChildren(...items.map((item) => {
    const row = element('tr');
    row.dataset.takip = String(item.id);
    const name = element('td', '', item.name);
    name.translate = false;
    const list = element('td', '', item.source);
    list.translate = false;
    const difference = item.paper_return == null || item.bench_return == null
      ? null : item.paper_return - item.bench_return;
    const stop = smallButton('Durdur', async (button) => {
      if (!confirmFirst(button, 'Emin misin?')) return;
      try {
        await setPaperActive(item.id, false);
        trackingStatus('');
      } catch (error) {
        trackingStatus(error.message);
      }
      loadTrackings();
    });
    const actions = element('td', 'kayit-dugmeleri');
    actions.append(stop);
    row.append(name, list, element('td', '', savedDay(item.created_at)), element('td', 'sayi', String(item.days)),
      returnCell(item.paper_return), returnCell(item.bench_return), returnCell(difference), actions);
    return row;
  }));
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
}
