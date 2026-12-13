// G-771 (Yağız 13.12): Strateji fikirlerinde seçili aday adlandırılıp kaydedilir; kayıtlı stratejiler sayfanın sol
// tarafında birikir ve oradan Çapraz teste ya da atölyeye gönderilir. Kayıt atölyedeki kayıtlı stratejilerle aynı
// klasördedir (`/api/strategies`). Adayın keşif listesi kodun başına yorum olarak yazılır (sunucu
// `saved_strategies.discovery_of` aynı biçimi okur): çapraz test o sembolleri sayıma katmaz.

import { fetchSavedStrategies, fetchSavedStrategy, saveStrategy, deleteSavedStrategy } from './api.js';
import { $, element, confirmFirst } from './dom.js';
import { locale } from './i18n.js';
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
