// Bir sonucun iki görünümü (G-1262, G-1821): Sonuç geçmişinde satırın altında açılan özet (düğmeler, altı rakam, eğri) ve
// "Raporu aç"la büyüyen pencere (bütün bölümler). Pencereyi Parametre arama da açar. G-1263: aynı strateji ikisinden de
// Geriye dönük test, Parametre arama ve Çapraz teste gönderilir.
import { fetchHistory } from './api.js';
import { HOURLY_BARS, withBar } from './bar-line.js';
import { sendToCrossTest } from './cross-test.js';
import { decimal, isoDay } from './format.js';
import { element } from './dom.js';
import { originOf, recordKey } from './history-lists.js';
import { sendToParamSearch } from './param-search.js';
import { curveBox } from './report-charts.js';
import { button, figures, originLine, reportBody, subtitle } from './report-content.js';
import { examView, isWorkshop, readSource, runItem } from './report-source.js';
import { closeCount, closeReport, openReport } from './report-window.js';
import { openResearchCandidate, sendToBacktest } from './research.js';
import { readExam, strategyExam } from './strategy-exam.js';

export const KINDS = { tek: 'Tek sembol', toplu: 'Toplu test', tarama: 'Tarama (en iyi)', capraz: 'Çapraz test', atolye: 'Atölye', parametre: 'Parametre arama (en iyi)' };
const isHourly = (item) => HOURLY_BARS.includes(item.assumptions?.timeframe);

/** Kaydın kısa adı: tür, strateji ve hedef (bağlı testlerin listesinde). */
function describe(item) {
  const name = element('strong', '', item.strategy);
  const target = element('span', '', item.target);
  for (const node of [name, target]) node.translate = false;
  return [element('span', 'soluk-not', KINDS[item.kind] ?? item.kind), name, target,
    element('span', '', `Sharpe ${decimal(item.metrics.sharpe)}, al-tut ${decimal(item.benchmark.sharpe)}`)];
}

function sendButtons(item, source, setNote) {
  const sent = {
    origin: originOf(item), label: source.label, code: source.code && withBar(source.code, item.assumptions?.timeframe), assumptions: source.assumptions, risk: source.risk,
    cost: source.cost, start: source.start, symbols: source.symbols, universe: source.universe, period: source.period,
  };
  const cross = button('Çapraz teste gönder', 'gonder-capraz', () => {
    if (!sendToCrossTest({ ...sent, discovery: source.seen, discoveryName: item.target })) {
      setNote('Çapraz test şu an çalışıyor: bitince yeniden gönder.');
    }
  }, 'Aynı strateji başka listelerin sembollerinde de çalışıyor mu?');
  const buttons = [
    button('Geriye dönük teste gönder', 'gonder-test', () => sendToBacktest(sent), 'Aynı kod, semboller ve varsayımlarla atölyede yeniden test et'),
    button('Parametre aramaya gönder', 'gonder-parametre', () => { closeReport(true); sendToParamSearch(sent); }, 'Komşu ayarlar da çalışıyor mu?'),
    cross,
  ];
  for (const node of buttons) node.disabled = !source.code;
  if (isHourly(item)) cross.disabled = true; // G-1774
  return buttons;
}

/** Sayfanın kendi düğmeleri (`tools.actions(kaynak)`; Geriye dönük testin adayı) ya da bütün kayıtlarda aynı olanlar. */
const actions = (item, source, tools) => tools.actions?.(source) ?? actionRow(item, source, tools);

/** Düğme satırı: göndermeler, atölyede ya da editörde açma; altında (gerekirse) neden gönderilemediği. */
function actionRow(item, source, { openCode }) {
  const note = element('p', 'soluk-not', source.code ? '' : 'Bu kayıtta kod saklanmamış: başka teste gönderilemez.');
  if (source.code && isHourly(item)) note.textContent = 'Çapraz test saatlik mumla çalışmaz.';
  note.setAttribute('role', 'status');
  const row = element('div', 'rapor-dugmeleri');
  row.append(...sendButtons(item, source, (text) => { note.textContent = text; }));
  if (isWorkshop(item)) {
    row.append(button('Atölyede aç', 'atolyede-ac', () => openResearchCandidate(item.session_id, item.candidate_id),
      'Kaydet, takibe al ve öteki adaylar orada'));
  } else if (openCode) row.append(button('Kodu aç', 'ac', () => openCode(item)));
  return { row, note };
}

/** "Sil" (yalnız kendi testleri): kutunun ve pencerenin sağ altında. */
function removeRow(item, { remove }) {
  if (isWorkshop(item) || !remove) return [];
  const row = element('div', 'rapor-sil');
  row.append(button('Sil', 'sil', (node) => remove(item, node)));
  return [row];
}

/** Satırın altındaki özet: hemen çizilir, düğmeler ve eğri kayıt okununca gelir.
 *
 * `tools`: { rows(), open(anahtar), openCode(kayıt), remove(kayıt, düğme), fail(hata) }, büyümenin
 * kaynağı `source(kayıt)` ve sayfanın kendi düğmeleri `actions(kaynak)`.
 * Dönen `chart()`: çizilmiş grafik (kaldırılırken `remove()` için) ya da null. */
export function historySummary(item, tools) {
  const node = element('div', 'gecmis-ozeti');
  const top = element('div', 'ozet-ustu');
  const report = button('Raporu aç', 'rapor', () => showReport(item, tools).catch(tools.fail));
  report.classList.add('birincil');
  top.append(element('div', 'rapor-dugmeleri'), report);
  const curve = element('div', 'egri-yeri');
  const reasons = (item.validity?.reasons ?? []).map((text) => element('span', '', text));
  const corrected = element('p', 'soluk-not duzelen-veri'); // G-2124: hangi düzeltme bu testi etkiler
  corrected.append(...reasons);
  node.append(top, ...(reasons.length ? [corrected] : []), figures(item), curve, ...removeRow(item, tools));
  let chart = null;
  const ready = readSource(item).then((source) => {
    if (!node.isConnected) return; // bu arada kapandı
    const { row, note } = actions(item, source, tools);
    top.replaceChildren(row, report);
    top.after(note);
    if (source.candidate?.error) { // hatalı aday: rakamı ve eğrisi yok
      node.querySelector('.rapor-rakamlari').remove();
      curve.replaceChildren(element('p', 'uyari-kutusu', `Hata: ${source.candidate.error}`));
      return;
    }
    const box = curveBox(source.candidate ? source.candidate.result?.curves : source.record.detail?.curves, item.assumptions?.benchmark_label);
    curve.replaceChildren(box.node);
    chart = box.draw?.() ?? null;
  }).catch((error) => { curve.replaceChildren(element('p', 'uyari-kutusu', error.message)); });
  return { node, ready, chart: () => chart };
}

let asked = 0; // son istenen rapor: geç gelen eski cevap üstüne yazmasın

/** G-2123: raporu üreten veri paketinin günü; damgasız eski kayıtta "bilinmiyor", geçici adayda (kayıt değil) boş. Listede
 * "eski veri" denen kayıtta burada da öyle yazar (G-2250). */
export function dataVersion(item) {
  const day = item.data_version?.split(' ')[0];
  const old = item.validity?.state === 'eski' ? 'eski veri' : '';
  const made = day && day !== 'yok' ? `veri: ${isoDay(day)}` : item.validity && !old ? 'veri sürümü bilinmiyor' : '';
  const node = element('span', 'soluk-not', [made, old].filter(Boolean).join(' · '));
  node.dataset.uc = 'veri';
  node.dataset.sonra = '';
  return node;
}

/** Raporu pencerede açar; pencere açıksa içeriğini o kayda çevirir. */
export async function showReport(item, tools) {
  const turn = ++asked;
  const closings = closeCount();
  const [source, rows, tested] = await Promise.all([readSource(item), tools.rows ? tools.rows() : fetchHistory(), readExam(item)]);
  const view = await examView(item, source, rows);
  if (turn !== asked || closings !== closeCount()) return;
  const inside = {
    describe,
    open: tools.open ?? ((key) => showReport(rows.find((row) => recordKey(row) === key), tools).catch(tools.fail)),
    switchTo: (id) => showReport({ ...runItem(source.data.session, source.data.candidates.find((run) => run.id === id)), // etiket aramanın bütün
      ...(item.validity && { validity: item.validity }) }, tools).catch(tools.fail), // ayarlarında aynıdır (G-2257)
  };
  await openReport({
    title: item.strategy,
    key: item.id,
    source: () => tools.source(item),
    fill(report) {
      const head = element('header', 'rapor-ustu');
      const line = element('div', 'rapor-adi');
      const name = element('h2', '', item.strategy);
      name.dataset.uc = 'ad';
      const about = element('span', 'soluk-not', subtitle(item, source));
      about.translate = false;
      const close = button('✕', 'kapat', () => closeReport(), 'Kapat (Esc)');
      close.className = 'rapor-kapat';
      close.setAttribute('aria-label', 'Raporu kapat');
      line.append(name, about, dataVersion(item), close);
      const { row, note } = actions(item, source, tools);
      const origin = originLine(item, rows, inside);
      const exam = strategyExam(item, view, tested);
      const measures = element('div', 'rapor-olcu-satiri');
      measures.append(figures(item), exam.action);
      for (const part of [about, row, note, ...origin, close, exam.action, exam.place, exam.score]) part.dataset.sonra = '';
      head.append(line, row, note, ...origin, measures, exam.place);
      const body = element('div', 'rapor-govdesi');
      const { nodes, draw } = reportBody(item, source, exam.section, rows, inside);
      for (const part of nodes.slice(1)) part.dataset.sonra = '';
      body.append(exam.score, ...nodes);
      const remove = removeRow(item, tools);
      for (const part of remove) part.dataset.sonra = '';
      report.append(head, body, ...remove);
      const chart = draw?.() ?? null;
      return () => { exam.dispose(); chart?.remove(); };
    },
  });
}
