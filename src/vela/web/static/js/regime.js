// 07.12: piyasa rejimi bölgeleri. Grafiğin arkasında yükseliş (yeşil), düşüş (kırmızı) ve yatay (gri)
// dönemler soluk renkli şeritlerle gösterilir; sağ üstte renklerin anlamı ve bugünkü rejim yazar.
//
// Rejim sunucuda günlük kapanışlardan hesaplanır (vela/metrics/regime.py, /api/regime): kapanış 200 günlük
// ortalamanın üstünde ve ortalama 20 günde en az %1 yükselmişse yükseliş, tersi düşüş, diğer günler yatay;
// rejim yenisi 5 gün sürünce değişir. Her mum, kendi zamanındaki (ya da ondan önceki son) günün rejimini alır:
// saatlik mumlar günün rejimini, haftalık/aylık mumlar (tarihi dönemin son günü) dönem sonunun rejimini.
//
// Şeritler ayrı bir HTML katmanıdır (basışlar grafiğe ve çizim araçlarına gider). Testler için #rejim-katmani
// üzerinde: data-bolge-sayisi (mumlara yerleşen bölge sayısı), data-gizli, data-simdi (son rejim).

import { onPricePaneResize } from './dom.js';
import { fetchRegime } from './api.js';

const HIDDEN_KEY = 'vela.rejim.gizli';
export const REGIME_NAMES = { yukselis: 'Yükseliş', dusus: 'Düşüş', yatay: 'Yatay' };
const DAY = 86400;

/** "2024-05-10" → UNIX saniyesi (UTC gece yarısı; sunucunun günlük mum zamanlarıyla aynı). */
function dayTime(date) {
  return Date.parse(`${date}T00:00:00Z`) / 1000;
}

/**
 * Bölgeleri mumlara yerleştirir. segments: [{regime, start, end}] (günler, sıralı ve art arda); bars: [{time}].
 * Her mum, kendi gününe (UTC) kadar başlamış son bölgenin rejimini alır; ilk bölgeden önceki mumlar rejimsizdir.
 * (Rejim ilk geçerli günden sonra hiç boşalmaz; bölgeler arasındaki hafta sonu ve tatiller öncekinde kalır.)
 * Döner: [{regime, from, to}] — from/to mum sıraları (ikisi dahil), art arda aynı rejimdeki mumlar tek parça.
 */
export function placeRegimes(segments, bars) {
  const spans = segments
    .map((s) => ({ regime: s.regime, start: dayTime(s.start) }))
    .filter((s) => !Number.isNaN(s.start))
    .sort((a, b) => a.start - b.start);
  const runs = [];
  let k = -1;
  bars.forEach((bar, index) => {
    const day = Math.floor(bar.time / DAY) * DAY;
    while (k + 1 < spans.length && spans[k + 1].start <= day) k += 1;
    if (k < 0) return;
    const { regime } = spans[k];
    const last = runs.at(-1);
    if (last && last.regime === regime && last.to === index - 1) last.to = index;
    else runs.push({ regime, from: index, to: index });
  });
  return runs;
}

/** Katmanı kurar. Döner: { load(symbol, bars) } — her yeni mum verisinden sonra çağrılır. */
export function setupRegimes({ chart, host, toggle }) {
  const layer = document.createElement('div');
  layer.id = 'rejim-katmani';
  layer.className = 'rejim-katmani';
  layer.dataset.bolgeSayisi = '0';
  const legend = document.createElement('div');
  legend.id = 'rejim-aciklama';
  legend.className = 'rejim-aciklama';
  host.append(layer, legend);

  // 08.12: varsayılan kapalı; sadece düğmeyle açan kullanıcıda ('0' kayıtlıysa) açık gelir.
  let hidden = localStorage.getItem(HIDDEN_KEY) !== '0';
  let runs = [];
  let data = null;
  let request = 0;
  let lastSymbol = null;

  const renderLegend = () => {
    legend.replaceChildren();
    legend.hidden = hidden || !data;
    if (legend.hidden) return;
    legend.style.right = `${chart.priceScale('right').width() + 8}px`;
    for (const [code, name] of Object.entries(REGIME_NAMES)) {
      const item = document.createElement('span');
      item.className = `rejim-oge ${code}`;
      item.textContent = name;
      legend.append(item);
    }
    const now = document.createElement('span');
    now.className = 'rejim-simdi';
    now.textContent = data.current ? `Şimdi: ${REGIME_NAMES[data.current]}` : 'Rejim için veri yetersiz';
    legend.append(now);
    legend.title = `Piyasa rejimi. ${data.method}`;
  };

  const render = () => {
    layer.replaceChildren();
    layer.dataset.gizli = String(hidden);
    renderLegend();
    if (hidden || !runs.length) return;
    const scale = chart.timeScale();
    const paneHeight = chart.panes()[0]?.getHeight() ?? host.clientHeight;
    const plotWidth = host.clientWidth - chart.priceScale('right').width();
    const half = scale.options().barSpacing / 2; // mum ortasından yarım aralık (kesirli sıra koordinat vermiyor)
    for (const run of runs) {
      const first = scale.logicalToCoordinate(run.from);
      const last = scale.logicalToCoordinate(run.to);
      if (first === null || last === null) continue;
      const left = first - half;
      const right = last + half;
      if (right < 0 || left > plotWidth) continue;
      const x1 = Math.max(0, left);
      const x2 = Math.min(plotWidth, right);
      if (x2 <= x1) continue;
      const band = document.createElement('div');
      band.className = `rejim-bolge ${run.regime}`;
      band.style.left = `${x1}px`;
      band.style.width = `${x2 - x1}px`;
      band.style.height = `${paneHeight}px`;
      layer.append(band);
    }
  };

  const update = (bars) => {
    runs = data ? placeRegimes(data.segments ?? [], bars) : [];
    layer.dataset.bolgeSayisi = String(runs.length);
    layer.dataset.simdi = data?.current ?? '';
    render();
  };

  const setHidden = (value) => {
    hidden = value;
    localStorage.setItem(HIDDEN_KEY, value ? '1' : '0');
    toggle?.setAttribute('aria-pressed', String(!hidden));
    render();
  };
  toggle?.setAttribute('aria-pressed', String(!hidden));
  toggle?.addEventListener('click', () => setHidden(!hidden));

  chart.timeScale().subscribeVisibleLogicalRangeChange(render);
  chart.timeScale().subscribeSizeChange(render);
  new ResizeObserver(render).observe(host);
  onPricePaneResize(chart, render);

  return {
    async load(symbol, bars) {
      const mine = ++request;
      if (symbol !== lastSymbol) {
        data = null;
        update(bars);
        lastSymbol = symbol;
        try {
          const result = await fetchRegime(symbol);
          if (mine !== request) return;
          data = result;
        } catch {
          if (mine !== request) return;
          data = null; // bölgeler olmadan grafik çalışmaya devam eder
        }
      }
      update(bars);
    },
  };
}
