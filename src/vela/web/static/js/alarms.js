// Alarmlar (06.12): fiyat seviyesi, formül koşulu ya da kayıtlı stratejinin sinyal değişimi.
// 10.12: ayrı sayfa değil; grafiğin altındaki panelde açılır.
// 19.12 (G-852): açan düğme grafiğin sol araç çubuğunda, "H" düğmesinin eski yerinde; rozet düğmede.
// Kayıt ve tetiklenme sunucuda (vela.ui.alarms, G-133). Veri gün sonu: alarm kapanışa bakar.
// Program açıkken açılışta ve 10 dakikada bir kontrol edilir; okunmamış tetiklenme sayısı sekmede görünür.

import {
  fetchAlarms, addAlarm, checkAlarms, setAlarmActive, deleteAlarm, fetchAlarmEvents, markAlarmEventsSeen,
  fetchSavedStrategies,
} from './api.js';
import { $, element, confirmFirst, setBoxStatus, messageRow, showFieldsOf } from './dom.js';
import { state } from './state.js';
import { t } from './i18n.js';
import { isoDay } from './format.js';

const CHECK_EVERY_MS = 10 * 60 * 1000;
const REPEAT = { her_sefer: 'Her seferinde', bir_kez: 'Bir kez' };

function setStatus(text, kind) {
  setBoxStatus('alarm-durum', text, kind);
  // G-1193: hata panelin görünmeyen alt kısmına yazılıyordu; "Alarm kur" hiçbir şey yapmamış gibi görünüyordu.
  if (kind === 'hata' && text) $('alarm-durum').scrollIntoView?.({ block: 'nearest' });
}

function showBadge(unseen) {
  const badge = $('alarm-sayisi');
  badge.hidden = !unseen;
  badge.textContent = unseen ? String(unseen) : '';
}

function renderAlarms(alarms) {
  const body = $('alarm-tablosu').querySelector('tbody');
  if (alarms.length === 0) {
    body.replaceChildren(messageRow('Henüz alarm yok. Soldan kurabilirsin.', 6));
    return;
  }
  body.replaceChildren(...alarms.map((alarm) => {
    const row = element('tr');
    row.dataset.id = String(alarm.id);
    const toggle = element('input');
    toggle.type = 'checkbox';
    toggle.checked = Boolean(alarm.active);
    toggle.dataset.islem = 'ac-kapa';
    toggle.setAttribute('aria-label', `${alarm.text} alarmı açık`);
    toggle.addEventListener('change', async () => {
      try {
        await setAlarmActive(alarm.id, toggle.checked);
        await loadPage();
      } catch (error) {
        setStatus(error.message, 'hata');
      }
    });
    const remove = element('button', 'dugme', 'Sil');
    remove.type = 'button';
    remove.dataset.islem = 'sil';
    remove.addEventListener('click', () => {
      if (!confirmFirst(remove, 'Emin misin?')) return;
      deleteAlarm(alarm.id).then(loadPage).catch((error) => setStatus(error.message, 'hata'));
    });
    const cells = [alarm.text, alarm.note || '–', REPEAT[alarm.repeat] ?? alarm.repeat, isoDay(alarm.last_checked) || '–']
      .map((text) => element('td', '', text));
    const toggleCell = element('td');
    toggleCell.append(toggle);
    const removeCell = element('td');
    removeCell.append(remove);
    row.append(...cells, toggleCell, removeCell);
    return row;
  }));
}

function renderEvents(events) {
  const body = $('alarm-olaylari').querySelector('tbody');
  if (events.length === 0) {
    body.replaceChildren(messageRow('Henüz tetiklenme yok.', 3));
    return;
  }
  body.replaceChildren(...events.map((event) => {
    const row = element('tr', event.seen ? '' : 'yeni');
    row.append(element('td', '', isoDay(event.date)), element('td', '', event.symbol), element('td', '', event.text));
    return row;
  }));
}

async function loadPage() {
  const [list, events] = await Promise.all([fetchAlarms(), fetchAlarmEvents()]);
  renderAlarms(list.alarms);
  renderEvents(events);
  showBadge(list.unseen);
  return list;
}

async function fillStrategies() {
  const select = $('alarm-strateji');
  try {
    const saved = await fetchSavedStrategies();
    select.replaceChildren(...saved.map((item) => new Option(item.name, item.file)));
    if (saved.length === 0) select.replaceChildren(new Option('Kayıtlı strateji yok', ''));
  } catch {
    select.replaceChildren(new Option('Stratejiler okunamadı', ''));
  }
}

function showFields() {
  showFieldsOf('alarm-formu', 'alarm-tur');
}

function readForm() {
  const kind = $('alarm-tur').value;
  const spec = {
    symbol: $('alarm-sembol').value.trim().toUpperCase(),
    kind,
    note: $('alarm-not').value.trim(),
    repeat: $('alarm-bir-kez').checked ? 'bir_kez' : 'her_sefer',
  };
  if (!spec.symbol) throw new Error('Sembol yaz.');
  if (kind === 'fiyat') {
    const level = Number($('alarm-seviye').value);
    if (!(level > 0)) throw new Error('Seviye 0\'dan büyük bir sayı olmalı.');
    Object.assign(spec, { op: $('alarm-yon').value, level });
    if (levelCurrency) spec.currency = levelCurrency;
  } else if (kind === 'kosul') {
    spec.formula = $('alarm-formul').value.trim();
    if (!spec.formula) throw new Error('Koşulu yaz (ör. rsi(close, 14) < 30).');
  } else {
    spec.strategy = $('alarm-strateji').value;
    if (!spec.strategy) throw new Error('Önce strateji panelinde bir strateji kaydet.');
  }
  return spec;
}

let levelCurrency = ''; // G-2258: seviye grafikte görünen paradadır ('' = sembolün kendi parası)

/** Seviyenin yanında grafiğin parası; para değiştiyse eski paradaki seviye silinir ve true döner. */
function followCurrency() {
  if (state.currency === levelCurrency) return false;
  $('alarm-seviye').value = '';
  levelCurrency = state.currency;
  $('alarm-para').textContent = levelCurrency ? `(${levelCurrency})` : '';
  return true;
}

let prefilled = null; // forma grafikten yazılan sembol: kullanıcı elle başkasını yazdıysa dokunulmaz

function prefill() {
  $('alarm-sembol').value = state.symbol;
  prefilled = state.symbol;
  followCurrency();
  const last = state.bars.at(-1);
  if (last && !$('alarm-seviye').value) $('alarm-seviye').value = last.close.toFixed(state.decimals ?? 2);
}

/** G-1194: alarm sekmesi açıkken grafikte başka sembole geçilince form da o sembole geçer (seviye: yeni son kapanış).
 * Eskiden form ilk sembolde kalıyor, alarm yanlış sembole kurulabiliyordu. Elle yazılmış sembol değişmez. */
export function followChartSymbol() {
  const changed = followCurrency();
  if (prefilled === null || $('alarm-sembol').value.trim().toUpperCase() !== prefilled) return;
  if (state.symbol !== prefilled) { // sembol değişti: mumlar gelmeden (ya da hiç gelmese de) form eski sembolde kalmaz
    $('alarm-sembol').value = state.symbol;
    prefilled = state.symbol;
    $('alarm-seviye').value = '';
    return;
  }
  if (changed) return; // mumlar daha eski parada
  const last = state.bars.at(-1); // yeni sembolün mumları geldi: seviye son kapanış
  if (last && !$('alarm-seviye').value) $('alarm-seviye').value = last.close.toFixed(state.decimals ?? 2);
}

function notify(count) {
  if (!count || typeof Notification === 'undefined' || Notification.permission !== 'granted') return;
  try {
    new Notification(t('Velmast alarmı'), { body: t(`${count} yeni tetiklenme var.`) }); // bildirim sayfa çevirisinin dışındadır
  } catch {
    // bazı pencerelerde (ör. masaüstü uygulaması) bildirim desteklenmez; sayı düğmede görünür
  }
}

async function runCheck(manual = false) {
  if (manual) setStatus('Kontrol ediliyor…', 'calisiyor');
  try {
    const result = await checkAlarms();
    showBadge(result.unseen);
    const failed = Object.entries(result.errors ?? {});
    if (manual) {
      const parts = [`${result.checked} alarm kontrol edildi, ${result.new_events} yeni tetiklenme.`];
      if (failed.length) parts.push(`Hata: ${failed.map(([symbol, text]) => `${symbol} (${text})`).join(', ')}`);
      setStatus(parts.join(' '), failed.length ? 'hata' : 'tamam');
    }
    if (!manual) notify(result.new_events);
    if (tabOpen()) {
      await loadPage();
      await markAlarmEventsSeen().then((seen) => showBadge(seen.unseen));
    }
  } catch (error) {
    if (manual) setStatus(error.message, 'hata');
  }
}

/** Alarm sekmesi ekranda mı: panelde seçili ve panel görünür (başka sayfa ya da Finansallar açık değil). */
function tabOpen() {
  const tab = $('alt-alarm');
  return !tab.hidden && tab.offsetParent !== null;
}

/** G-982: hesaptan alarm geldi ya da silindi; açık sekme yenilenir. */
export function reloadAlarms() {
  if (tabOpen()) loadPage().catch((error) => setStatus(error.message, 'hata'));
}

async function openTab() {
  // Büyütülmüş grafikte strateji paneli gizli: alarm paneli görünsün diye büyütme kapanır.
  if (document.body.classList.contains('grafik-buyuk')) $('grafik-buyut').click();
  prefill();
  setStatus('');
  fillStrategies();
  try {
    const list = await loadPage();
    if (list.unseen) await markAlarmEventsSeen().then((seen) => showBadge(seen.unseen));
  } catch (error) {
    setStatus(error.message, 'hata');
  }
}

export function setupAlarmsPage() {
  showFields();
  $('alarm-tur').addEventListener('change', showFields);
  $('sekme-alarm').addEventListener('click', openTab); // sekme geçişini strategy.js yapar; burada açılış işi
  $('alarm-kontrol').addEventListener('click', () => runCheck(true));
  $('alarm-formu').addEventListener('submit', async (event) => {
    event.preventDefault();
    let spec;
    try {
      spec = readForm();
    } catch (error) {
      setStatus(error.message, 'hata');
      return;
    }
    try {
      const alarm = await addAlarm(spec);
      setStatus(`Alarm kuruldu: ${alarm.text}`, 'tamam');
      $('alarm-not').value = '';
      await loadPage();
      if (typeof Notification !== 'undefined' && Notification.permission === 'default') {
        Notification.requestPermission().catch(() => {});
      }
    } catch (error) {
      setStatus(error.message, 'hata');
    }
  });
  // Açılışta sayı ve ilk kontrol; sonra düzenli kontrol (sayfa kapalıyken de).
  fetchAlarms().then((list) => {
    showBadge(list.unseen);
    if (list.alarms.some((alarm) => alarm.active)) runCheck();
  }).catch(() => {});
  setInterval(() => runCheck(), CHECK_EVERY_MS);
}
