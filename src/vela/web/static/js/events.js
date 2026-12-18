// 07.12 (Yağız): grafikte temettü, bölünme ve bilanço işaretleri; işarete basınca kısa detay açılır.
//
// İşaretler grafiğin ana bölmesinin altında, zaman ekseninin hemen üstünde küçük yuvarlaklardır (T: temettü,
// B: bilanço, ÷: bölünme). Grafiğin üstünde ayrı bir katmanda HTML düğmesidir: basış çizim araçlarına ve
// grafiğe gitmez. Konumlar Lightweight Charts'ın zaman ölçeğinden hesaplanır (timeToCoordinate) ve grafik
// kaydırılınca / boyutu değişince yenilenir. Veri: /api/events (vela/data/corporate_actions.py).
//
// Testler için #olay-katmani üzerinde: data-olay-sayisi (yerleşen olay sayısı), data-gizli.
//
// 11.12 (Yağız): şirket bildirimleri (KAP, SEC, NSM) de işaret olabilir (H: o günün başlıkları; basınca bağlantılı
// liste). Varsayılan kapalı, kendi düğmesiyle açılır, seçim saklanır. Veri: /api/news?symbol= (Haberler → Başlıklar).
// Testler için: data-haber-sayisi (yerleşen haber günü sayısı).
//
// 18.12 (Yağız): haber arşivinin önemli olayları da işaret olabilir (!: o günün önemli olayları; basınca bağlantılı
// liste, aynı olay tek satır). Sembolün piyasasına göre başka ülkenin iç haberi gelmez. Varsayılan kapalı, kendi
// düğmesiyle açılır, seçim saklanır. Veri: /api/news/archive/marks?symbol=. Testler için: data-arsiv-sayisi.

import { decimal, formatPrice, isMissing, isoDay, percent, tone } from './format.js';
import { fetchEvents, fetchNews, fetchArchiveMarks } from './api.js';

const HIDDEN_KEY = 'vela.olaylar.gizli';
const NEWS_KEY = 'vela.haberler.isaretler'; // '1': açık (varsayılan kapalı)
const ARCHIVE_KEY = 'vela.haberler.arsivIsaretleri'; // '1': açık (varsayılan kapalı)
const NEWS_LIMIT = 2000;
const BADGE = 18; // px
const NAMES = { temettu: 'Temettü', bolunme: 'Bölünme', bilanco: 'Bilanço', haber: 'Şirket bildirimi', arsiv: 'Önemli olaylar' };

/** Başlıklar → gün başına bir haber olayı ({type: 'haber', date, items}); gün UTC yayın günüdür. */
export function newsEvents(rows) {
  const days = new Map();
  for (const row of rows ?? []) {
    const date = String(row.time ?? '').slice(0, 10);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) continue;
    if (!days.has(date)) days.set(date, { type: 'haber', date, items: [] });
    days.get(date).items.push(row);
  }
  return [...days.values()].sort((a, b) => a.date.localeCompare(b.date));
}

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
  if (event.type === 'haber') return { letter: 'H', tone: '' };
  if (event.type === 'arsiv') return { letter: '!', tone: '' };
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

/** Detay kutusunun başlığı ve satırları ([etiket, değer]). */
export function detailLines(event, currency) {
  const title = `${NAMES[event.type] ?? event.type} · ${isoDay(event.date)}`;
  if (event.type === 'haber') {
    const count = event.items.length;
    return { title: count > 1 ? `${title} (${count})` : title, rows: [] };
  }
  if (event.type === 'arsiv') {
    const rows = [['Önemli başlık', String(event.count)], ['Farklı olay', String(event.events)]];
    if (event.events > event.items.length) rows.push(['Not', `İlk ${event.items.length} olay gösteriliyor`]);
    return { title, rows };
  }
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
 * Döner: { load(symbol, bars) } — her yeni mum verisinden sonra çağrılır.
 */
export function setupEvents({ chart, host, toggle, newsToggle, archiveToggle }) {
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
  let newsShown = localStorage.getItem(NEWS_KEY) === '1';
  let archiveShown = localStorage.getItem(ARCHIVE_KEY) === '1';
  let archiveDays = [];
  let groups = [];
  let data = null;
  let headlines = [];
  let lastBars = [];
  let request = 0;
  let openTime = null;

  const closePopup = () => {
    popup.hidden = true;
    openTime = null;
  };

  const showPopup = (group, badge) => {
    popup.replaceChildren();
    for (const event of group.events) {
      const { title, rows } = detailLines(event, data?.currency);
      const box = document.createElement('div');
      box.className = 'olay';
      const head = document.createElement('div');
      head.className = 'olay-baslik';
      head.textContent = title;
      box.append(head);
      for (const item of event.items ?? []) { // haber: kaynak ve başlık (bağlantı tarayıcıda açılır)
        const link = document.createElement('a');
        link.className = 'olay-haber';
        if (item.url) link.href = item.url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.setAttribute('translate', 'no'); // haber başlığı veridir, çevrilmez
        link.textContent = item.title;
        link.title = event.type === 'arsiv' ? `${item.type_title} · ${item.region_title} · ${item.source}`
          : item.source_title;
        box.append(link);
      }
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
      const shown = group.events.filter((event) => (
        event.type === 'haber' ? newsShown : event.type === 'arsiv' ? archiveShown : !hidden));
      if (!shown.length) continue;
      const visible = { ...group, events: shown };
      shown.forEach((event, i) => {
        const { letter, tone: badgeTone } = badgeOf(event);
        const badge = document.createElement('button');
        badge.type = 'button';
        badge.className = `olay-isareti ${event.type} ${badgeTone}`.trim();
        badge.textContent = letter;
        badge.title = detailLines(event, data?.currency).title;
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
    const archive = archiveDays.map((day) => ({ type: 'arsiv', ...day }));
    groups = placeEvents([...corporate, ...newsEvents(headlines), ...archive], bars);
    const count = (test) => groups.reduce((n, g) => n + g.events.filter(test).length, 0);
    layer.dataset.olaySayisi = String(count((e) => e.type !== 'haber' && e.type !== 'arsiv'));
    layer.dataset.haberSayisi = String(count((e) => e.type === 'haber'));
    layer.dataset.arsivSayisi = String(count((e) => e.type === 'arsiv'));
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
  newsToggle?.setAttribute('aria-pressed', String(newsShown));
  newsToggle?.addEventListener('click', () => {
    newsShown = !newsShown;
    localStorage.setItem(NEWS_KEY, newsShown ? '1' : '0');
    newsToggle.setAttribute('aria-pressed', String(newsShown));
    closePopup();
    if (newsShown && lastSymbol) loadNews(lastSymbol, request); else render();
  });
  archiveToggle?.setAttribute('aria-pressed', String(archiveShown));
  archiveToggle?.addEventListener('click', () => {
    archiveShown = !archiveShown;
    localStorage.setItem(ARCHIVE_KEY, archiveShown ? '1' : '0');
    archiveToggle.setAttribute('aria-pressed', String(archiveShown));
    closePopup();
    if (archiveShown && lastSymbol) loadArchive(lastSymbol, request); else render();
  });

  chart.timeScale().subscribeVisibleLogicalRangeChange(() => {
    closePopup();
    render();
  });
  chart.timeScale().subscribeSizeChange(render);
  new ResizeObserver(render).observe(host);
  document.addEventListener('click', (e) => {
    if (!popup.hidden && !popup.contains(e.target)) closePopup();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closePopup();
  });

  let lastSymbol = null;
  let newsSymbol = null;
  // Başlıklar sadece işaretler açıkken istenir; sembol değişince yeniden.
  async function loadNews(symbol, mine) {
    if (newsSymbol === symbol) { update(lastBars); return; }
    try {
      const result = await fetchNews({ symbol, limit: NEWS_LIMIT });
      if (mine !== request || symbol !== lastSymbol) return;
      headlines = result.rows ?? [];
      newsSymbol = symbol;
    } catch {
      if (mine !== request) return;
      headlines = [];
    }
    update(lastBars);
  }
  let archiveSymbol = null;
  // Arşiv işaretleri sadece düğme açıkken istenir; sembol değişince yeniden.
  async function loadArchive(symbol, mine) {
    if (archiveSymbol === symbol) { update(lastBars); return; }
    try {
      const result = await fetchArchiveMarks(symbol);
      if (mine !== request || symbol !== lastSymbol) return;
      archiveDays = result.days ?? [];
      archiveSymbol = symbol;
    } catch {
      if (mine !== request) return;
      archiveDays = [];
    }
    update(lastBars);
  }
  return {
    async load(symbol, bars) {
      const mine = ++request;
      if (symbol !== lastSymbol) {
        data = null;
        headlines = [];
        newsSymbol = null;
        archiveDays = [];
        archiveSymbol = null;
        update(bars);
        lastSymbol = symbol;
        try {
          const result = await fetchEvents(symbol);
          if (mine !== request) return;
          data = result;
        } catch {
          if (mine !== request) return;
          data = null; // işaretler olmadan grafik çalışmaya devam eder
        }
      }
      update(bars);
      if (newsShown) await loadNews(symbol, mine);
      if (archiveShown) await loadArchive(symbol, mine);
    },
  };
}
