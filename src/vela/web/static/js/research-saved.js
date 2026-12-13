// G-771 (Yağız 13.12): Strateji fikirlerinde seçili aday adlandırılıp kaydedilir; kayıtlı stratejiler sayfanın sol
// tarafında birikir ve oradan Çapraz teste ya da atölyeye gönderilir. Kayıt atölyedeki kayıtlı stratejilerle aynı
// klasördedir (`/api/strategies`). Adayın keşif listesi kodun başına yorum olarak yazılır (sunucu
// `saved_strategies.discovery_of` aynı biçimi okur): çapraz test o sembolleri sayıma katmaz.

import { fetchSavedStrategies, fetchSavedStrategy, saveStrategy, deleteSavedStrategy } from './api.js';
import { $, element, confirmFirst } from './dom.js';
import { isoDay } from './format.js';
import { openSavedInCrossTest } from './cross-test.js';

const HEADER = '# Keşif listesi: ';

/** Kodun başına keşif satırı (zaten varsa kod olduğu gibi). */
export function withDiscovery(code, session) {
  if (code.startsWith(HEADER) || !session?.universe?.length) return code;
  const name = (session.universe_name ?? '–').replaceAll('|', '/').replaceAll('\n', ' ').trim() || '–';
  return `${HEADER}${name} | ${session.universe.join(', ')}\n${code}`;
}

let openInWorkshop = () => {};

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
      smallButton('Atölyede aç', async () => openInWorkshop((await fetchSavedStrategy(item.file)).code)),
      smallButton('Sil', async (button) => {
        if (!confirmFirst(button, 'Emin misin?')) return;
        await deleteSavedStrategy(item.file).catch(() => null);
        loadSavedList();
      }),
    );
    row.append(name, list, element('td', '', isoDay(item.updated_at?.slice(0, 10))), actions);
    return row;
  }));
}

/** Seçili adayın ad kutusu ve "Kaydet" düğmesi; aynı ad varsa ikinci basış üstüne yazar. */
export function saveRow(candidate, session) {
  const wrapper = element('div', 'aday-kayit');
  const input = element('input', 'istek-alani aday-kayit-adi');
  input.id = 'aday-kayit-adi';
  input.maxLength = 80;
  input.value = candidate.name ?? '';
  input.setAttribute('aria-label', 'Kaydedilecek ad');
  input.translate = false;
  const status = element('span', 'soluk-not');
  status.id = 'aday-kayit-durum';
  const button = smallButton('Kaydet', async () => {
    const overwrite = button.dataset.onay === 'bekliyor';
    if (overwrite) confirmFirst(button);
    try {
      const result = await saveStrategy(withDiscovery(candidate.code, session), overwrite, input.value);
      status.textContent = `Kaydedildi: ${result.name}`;
      loadSavedList();
    } catch (error) {
      if (error.status === 409) {
        confirmFirst(button, 'Üstüne yaz?');
        status.textContent = `${error.message}. Üstüne yazmak için tekrar bas.`;
      } else {
        status.textContent = error.message;
      }
    }
  });
  button.id = 'aday-kaydet';
  button.disabled = !candidate.result;
  wrapper.append(element('span', 'alan-etiketi', 'Ad'), input, button, status);
  return wrapper;
}

export function setupSavedList(workshop) {
  openInWorkshop = workshop;
}
