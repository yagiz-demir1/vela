// 07.12: grafikte temettü, bölünme ve bilanço işaretleri; işarete basınca kısa detay açılır.
//
// İşaretler grafiğin ana bölmesinin altında, zaman ekseninin hemen üstünde küçük yuvarlaklardır (T: temettü,
// B: bilanço, ÷: bölünme). Grafiğin üstünde ayrı bir katmanda HTML düğmesidir: basış çizim araçlarına ve
// grafiğe gitmez. Konumlar Lightweight Charts'ın zaman ölçeğinden hesaplanır (timeToCoordinate) ve grafik
// kaydırılınca / boyutu değişince yenilenir. Veri: /api/events (vela/data/corporate_actions.py).
//
// Testler için #olay-katmani üzerinde: data-olay-sayisi (yerleşen olay sayısı), data-gizli.
//
// 11.12'deki şirket bildirimi (H) işaretleri 19.12'de kalktı (G-852); başlıklar Haberler → Başlıklar'da.
//
// G-1603 (26.12): dünya olayları (!) Olaylar listesinden gelir (`static/olaylar.json`; önceden haber arşivinden):
// savaş, kriz ve seçimler, her sembolde aynı. Basınca adı ve kısa açıklaması, oradan Olaylar ekranındaki kaydı açılır.
// Varsayılan kapalı, kendi düğmesiyle açılır, seçim saklanır. Testler için: data-dunya-sayisi.

import { decimal, formatPrice, isMissing, isoDay, percent, tone } from './format.js';
import { fetchEvents, fetchWorldEvents } from './api.js';
import { element, onPricePaneResize } from './dom.js';
import { languageChoice } from './i18n.js';

const HIDDEN_KEY = 'vela.olaylar.gizli';
const WORLD_KEY = 'vela.haberler.arsivIsaretleri'; // '1': açık (varsayılan kapalı); eski ad: açmış olanın seçimi kaybolmasın
const BADGE = 18; // px
const NAMES = { temettu: 'Temettü', bolunme: 'Bölünme', bilanco: 'Bilanço' };

/** "2024-05-10" → UNIX saniyesi (UTC gece yarısı; sunucunun günlük mum zamanlarıyla aynı). */
export function eventTime(date) {
  return Date.parse(`${date}T00:00:00Z`) / 1000;
}

/** Zamanı `time`'dan küçük olmayan ilk mumun sırası (yoksa bars.length). */
function firstBarAtOrAfter(bars, time) {
  let lo = 0;
  let hi = bars.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (bars[mid].time < time) lo = mid + 1; else hi = mid;
  }
  return lo;
}

/**
 * Olayları mumlara yerleştirir: olay gününden sonraki (ya da o günkü) ilk mum. Böylece tatile denk gelen
 * olay sonraki işlem gününe, haftalık/aylık mumda (tarihi dönemin son günü) kendi dönemine, saatlik mumda
 * günün ilk mumuna düşer. İlk mumdan önceki ve son mumdan sonraki olaylar atlanır.
 * Döner: [{time, events}] (mum sırasıyla; aynı mumdaki olaylar tek grupta).
 */
export function placeEvents(events, bars) {
  if (!bars.length) return [];
  const groups = new Map();
  for (const event of events) {
    const time = eventTime(event.date);
    if (Number.isNaN(time) || time < bars[0].time) continue;
    const index = firstBarAtOrAfter(bars, time);
    if (index >= bars.length) continue;
    const barTime = bars[index].time;
    if (!groups.has(barTime)) groups.set(barTime, { time: barTime, events: [] });
    groups.get(barTime).events.push(event);
  }
  return [...groups.values()].sort((a, b) => a.time - b.time);
}

/** İşaretin harfi ve rengi (tone: bilançoda beklenti aşıldıysa "yukari", altında kaldıysa "asagi"). */
export function badgeOf(event) {
  if (event.type === 'dunya') return { letter: '!', tone: event.kind === 'election' ? 'secim' : '' };
  if (event.type === 'temettu') return { letter: 'T', tone: '' };
  if (event.type === 'bolunme') return { letter: '÷', tone: '' };
  const { eps_actual: actual, eps_estimate: estimate } = event;
  const beat = isMissing(actual) || isMissing(estimate) ? null : actual - estimate;
  return { letter: 'B', tone: beat === null ? '' : (beat >= 0 ? 'yukari' : 'asagi') };
}

function money(value, currency) {
  if (isMissing(value)) return '–';
  const text = Math.abs(value) < 0.1 ? formatPrice(value, 4) : decimal(value);
  return currency ? `${text} ${currency}` : text;
}

function shares(count) {
  return `${Number.isInteger(count) ? count : decimal(count)} hisse`;
}

/** Detay kutusunun başlığı, satırları ([etiket, değer]) ve dünya olayında açıklaması (kaydın kendi dilinde). */
export function detailLines(event, currency, language = languageChoice()) {
  if (event.type === 'dunya') {
    return { title: `${event.title[language]} · ${isoDay(event.date)}`, text: event.text[language], rows: [] };
  }
  const title = `${NAMES[event.type] ?? event.type} · ${isoDay(event.date)}`;
  if (event.type === 'temettu') {
    const yieldText = isMissing(event.yield_pct) ? '–' : percent(event.yield_pct / 100);
    const rows = [['Hisse başı', money(event.amount, currency)], ['Verim', yieldText]];
    if (event.suspect) rows.push(['Not', 'Kaynak verisi şüpheli']);
    return { title, rows };
  }
  if (event.type === 'bolunme') {
    const [after, before] = String(event.text).split(':').map(Number);
    return { title, rows: [['Oran', event.text], ['Anlamı', `${shares(before)} → ${shares(after)}`]] };
  }
  const surprise = isMissing(event.surprise_pct) ? '–' : percent(event.surprise_pct / 100, true);
  return {
    title,
    rows: [
      // Hisse başı kârın para birimi fiyatınkinden farklı olabilir (ör. HSBA.L: fiyat peni, kâr dolar): birim yazılmaz.
      ['Hisse başı kâr', money(event.eps_actual)],
      ['Beklenti', money(event.eps_estimate)],
      ['Sürpriz', surprise],
    ],
  };
}

// --- Ekran --------------------------------------------------------------------

/**
 * Katmanı kurar. chart: Lightweight Charts grafiği; host: grafiğin kabı (.grafik-alani); toggle: aç/kapa düğmesi.
 * worldToggle: dünya olayları düğmesi; onWorldMissing(): düğmeyle açıldı ama liste okunamadı; openWorldEvent(id): kaydı açar.
 * Döner: { load(symbol, bars) } — her yeni mum verisinden sonra çağrılır.
 */
export function setupEvents({ chart, host, toggle, worldToggle, onWorldMissing, openWorldEvent }) {
  const layer = document.createElement('div');
  layer.id = 'olay-katmani';
  layer.className = 'olay-katmani';
  layer.dataset.olaySayisi = '0';
  const popup = document.createElement('div');
  popup.id = 'olay-detayi';
  popup.className = 'olay-detayi';
  popup.setAttribute('role', 'dialog');
  popup.hidden = true;
  host.append(layer, popup);

  let hidden = localStorage.getItem(HIDDEN_KEY) === '1';
  let worldShown = localStorage.getItem(WORLD_KEY) === '1';
  let worldEvents = null;
  let groups = [];
  let data = null;
  let lastBars = [];
  let request = 0;
  let openTime = null;

  const closePopup = () => {
    popup.hidden = true;
    openTime = null;
  };

  /** Dünya olayının açıklaması ve Olaylar ekranına geçiş düğmesi. Metin kaydın kendi dilindedir, sözlükten geçmez. */
  const worldDetail = (event, head, text) => {
    const body = element('div', 'olay-metin', text);
    head.translate = false;
    body.translate = false;
    const open = element('button', 'olay-ac', "Olaylar'da aç");
    open.type = 'button';
    open.dataset.kayit = event.id;
    open.addEventListener('click', () => {
      closePopup();
      openWorldEvent(event.id);
    });
    return [body, open];
  };

  const showPopup = (group, badge) => {
    popup.replaceChildren();
    for (const event of group.events) {
      const { title, text, rows } = detailLines(event, data?.currency);
      const box = document.createElement('div');
      box.className = 'olay';
      const head = document.createElement('div');
      head.className = 'olay-baslik';
      head.textContent = title;
      box.append(head);
      if (event.type === 'dunya') box.append(...worldDetail(event, head, text));
      for (const [label, value] of rows) {
        const row = document.createElement('div');
        row.className = 'olay-satir';
        const left = document.createElement('span');
        left.textContent = label;
        const right = document.createElement('span');
        right.textContent = value;
        const cls = label === 'Sürpriz' ? tone(event.surprise_pct) : '';
        if (cls) right.className = cls;
        row.append(left, right);
        box.append(row);
      }
      popup.append(box);
    }
    popup.hidden = false;
    openTime = group.time;
    const hostBox = host.getBoundingClientRect();
    const badgeBox = badge.getBoundingClientRect();
    const left = Math.min(Math.max(4, badgeBox.left - hostBox.left - 10), host.clientWidth - popup.offsetWidth - 4);
    popup.style.left = `${left}px`;
    popup.style.top = `${Math.max(4, badgeBox.top - hostBox.top - popup.offsetHeight - 6)}px`;
  };

  const render = () => {
    layer.replaceChildren();
    layer.dataset.gizli = String(hidden);
    if (!groups.length) return;
    const paneHeight = chart.panes()[0]?.getHeight() ?? host.clientHeight;
    const plotWidth = host.clientWidth - chart.priceScale('right').width();
    for (const group of groups) {
      const x = chart.timeScale().timeToCoordinate(group.time);
      if (x === null || x < 0 || x > plotWidth) continue;
      const shown = group.events.filter((event) => (event.type === 'dunya' ? worldShown : !hidden));
      if (!shown.length) continue;
      const visible = { ...group, events: shown };
      shown.forEach((event, i) => {
        const { letter, tone: badgeTone } = badgeOf(event);
        const badge = document.createElement('button');
        badge.type = 'button';
        badge.className = `olay-isareti ${event.type} ${badgeTone}`.trim();
        badge.textContent = letter;
        badge.title = detailLines(event, data?.currency).title;
        if (event.type === 'dunya') {
          badge.translate = false;
          badge.dataset.kayit = event.id;
        }
        badge.style.left = `${x - BADGE / 2}px`;
        badge.style.top = `${paneHeight - (BADGE + 4) * (i + 1)}px`;
        badge.addEventListener('click', (e) => {
          e.stopPropagation();
          if (openTime === group.time && !popup.hidden) closePopup(); else showPopup(visible, badge);
        });
        layer.append(badge);
      });
    }
  };

  const update = (bars) => {
    lastBars = bars;
    const corporate = data?.available ? (data.events ?? []) : [];
    groups = placeEvents([...corporate, ...(worldEvents ?? [])], bars);
    const count = (test) => groups.reduce((n, g) => n + g.events.filter(test).length, 0);
    layer.dataset.olaySayisi = String(count((e) => e.type !== 'dunya'));
    layer.dataset.dunyaSayisi = String(count((e) => e.type === 'dunya'));
    closePopup();
    render();
  };

  const setHidden = (value) => {
    hidden = value;
    localStorage.setItem(HIDDEN_KEY, value ? '1' : '0');
    toggle?.setAttribute('aria-pressed', String(!hidden));
    closePopup();
    render();
  };
  toggle?.setAttribute('aria-pressed', String(!hidden));
  toggle?.addEventListener('click', () => setHidden(!hidden));
  worldToggle?.setAttribute('aria-pressed', String(worldShown));
  worldToggle?.addEventListener('click', () => {
    worldShown = !worldShown;
    localStorage.setItem(WORLD_KEY, worldShown ? '1' : '0');
    worldToggle.setAttribute('aria-pressed', String(worldShown));
    closePopup();
    render();
    loadWorldEvents(onWorldMissing);
  });

  chart.timeScale().subscribeVisibleLogicalRangeChange(() => {
    closePopup();
    render();
  });
  chart.timeScale().subscribeSizeChange(render);
  new ResizeObserver(render).observe(host);
  onPricePaneResize(chart, render);
  document.addEventListener('click', (e) => {
    if (!popup.hidden && !popup.contains(e.target)) closePopup();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closePopup();
  });

  let lastSymbol = null;
  // Olay listesi düğme ilk açıldığında bir kez okunur; okunamazsa sonraki açılışta ya da sembolde yeniden
  // istenir. `warn` yalnız düğmeye basılınca verilir: kendiliğinden okuma, grafiğin kendi hata satırını silmesin.
  async function loadWorldEvents(warn) {
    if (!worldShown || worldEvents) return;
    try {
      const { records } = await fetchWorldEvents();
      worldEvents = records.map((record) => ({ ...record, type: 'dunya' }));
    } catch {
      if (worldShown) warn?.();
      return;
    }
    update(lastBars);
  }
  loadWorldEvents();
  return {
    show: update, // G-2351: aynı sembol, başka mumlar
    async load(symbol, bars) {
      const mine = ++request;
      if (symbol !== lastSymbol) data = null;
      update(bars);
      if (symbol !== lastSymbol) {
        lastSymbol = symbol;
        try {
          const result = await fetchEvents(symbol);
          if (mine !== request) return;
          data = result;
        } catch {
          if (mine !== request) return;
          data = null; // işaretler olmadan grafik çalışmaya devam eder
        }
        update(lastBars); // beklerken tekrar oynatma başlamış olabilir
      }
      loadWorldEvents();
    },
  };
}
