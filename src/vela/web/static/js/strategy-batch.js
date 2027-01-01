// Toplu test sekmesi (G-108): editördeki Python stratejisi seçilen listenin her sembolünde ayrı ayrı test edilir.
// Sonuç: özet kartları (kaç sembolde al-tut'tan iyi, medyan Sharpe, eşit ağırlıklı portföy) ve sembol tablosu.
// Sadece geliştirme dönemi (final testi tek sembolde yapılır); her sembol bir deneme sayılır.

import { fetchUniverses, postStrategyBatch } from './api.js';
import { chanceNote } from './chance-note.js';
import { percent, decimal, tone, isoDay } from './format.js';
import { $, element, card, statRow, setBoxStatus, fillUniverses, resultNote } from './dom.js';
import { getAssumptions, assumptionsLabel } from './assumptions.js';
import { barLabel } from './bar-line.js';
import { profitFactorText, worstBestText } from './trade-measures.js';
import { getRisk, riskLabel, riskRow, ordersRow } from './risk.js';

const UNIVERSE_KEY = 'vela.toplu.evren';
const DEFAULT_UNIVERSE = 'BIST30';


const batch = { getCode: () => '', getCost: () => 10, onOpenSymbol: () => {}, universesLoaded: false, running: false };

function setStatus(text, kind) {
  setBoxStatus('toplu-durum', text, kind);
}

/** Sekme açılınca çağrılır: liste seçenekleri bir kez yüklenir (hata olursa sonraki açılışta yeniden denenir). */
export async function showBatchTab() {
  if (batch.universesLoaded) return;
  const select = $('toplu-evren');
  let universes;
  try {
    universes = await fetchUniverses();
  } catch (error) {
    setStatus(`Listeler okunamadı: ${error.message}`, 'hata');
    return;
  }
  fillUniverses(select, universes, UNIVERSE_KEY, DEFAULT_UNIVERSE);
  batch.universesLoaded = true;
}

function renderSummary(result, costBps) {
  const { summary } = result;
  $('toplu-baslik').textContent = `${result.name} · ${result.universe} · Geliştirme dönemi `
    + `${isoDay(result.start)} – ${isoDay(result.end)} · ${['market', 'liquidity'].includes(result.assumptions?.costs) ? '' : `${costBps} bps · `}${assumptionsLabel(result.assumptions)} · ${barLabel(result.timeframe)}`
    + (result.risk ? ` · ${riskLabel(result.risk.settings)}` : '');
  const beatTone = summary.beat * 2 > summary.tested ? 'yukari' : (summary.beat * 2 < summary.tested ? 'asagi' : '');
  $('toplu-ozet').replaceChildren(
    card("Al-tut'tan iyi", `${summary.beat} / ${summary.tested}`, beatTone),
    card('Medyan Sharpe', decimal(summary.median_sharpe)),
    card('Al-tut medyanı', decimal(summary.median_bench_sharpe)),
    card('Portföy getirisi', percent(summary.portfolio.total_return, true), tone(summary.portfolio.total_return)),
    card('Portföy Sharpe', decimal(summary.portfolio.sharpe)),
    card('Portföy Sortino', decimal(summary.portfolio.sortino)), // G-1460
    card('Portföy kâr faktörü', profitFactorText(summary.portfolio.profit_factor, summary.portfolio.hit_rate)),
    card('Al-tut portföyü', percent(summary.benchmark.total_return, true), tone(summary.benchmark.total_return)),
  );
  if (result.real) { // G-122: portföyün enflasyondan arındırılmış sonucu (veri varsa)
    const real = summary.portfolio.real_total_return;
    const benchReal = summary.benchmark.real_total_return;
    $('toplu-ozet').append(statRow([
      ['Reel portföy', percent(real, true), tone(real)], // kısa etiketler: bu sütun dar
      ['Reel al-tut', percent(benchReal, true), tone(benchReal)],
      ['Enflasyon', percent(result.real.inflation, true)],
    ]));
  }
  if (result.risk) $('toplu-ozet').append(riskRow(result.risk)); // kurallarsız değerler portföy özetidir
  if (result.orders) $('toplu-ozet').append(ordersRow(result.orders)); // bütün sembollerin toplamı (G-1412)
}

function renderNotes(result) {
  const notes = [];
  if (result.lookahead) {
    notes.push(element('p', 'uyari-kutusu ciddi', 'Uyarı: strateji gelecekteki veriye bakıyor (ör. shift(-1)); bu sonuçlar geçersizdir.'));
  }
  const errors = Object.entries(result.errors);
  if (errors.length) {
    notes.push(element('p', 'uyari-kutusu', `Hata veren semboller: ${errors.map(([symbol, text]) => `${symbol} (${text})`).join('; ')}`));
  }
  // G-360: hayatta kalma uyarısı (bugünkü üyeler geçmişe uygulandı) belirgin kutuda.
  if (result.survivorship) notes.push(element('p', 'uyari-kutusu hayatta-kalma', result.survivorship));
  for (const text of result.notes ?? []) if (text !== result.survivorship) notes.push(resultNote(text)); // G-111: varsayım notları
  if (result.real) {
    notes.push(element('p', 'not', `Reel getiri: ${result.real.title} ile enflasyondan arındırıldı `
      + `(veri ${isoDay(result.real.last_period)} dönemine kadar).`));
  }
  if (result.assumptions?.cash === 'rate') {
    notes.push(element('p', 'not', 'Nakit faizli: pozisyonda olmayan para faiz kazanır; Sharpe oranları faizin üstündeki getiriyle ölçüldü.'));
  }
  const dataWarnings = Object.entries(result.data_warnings || {});
  if (dataWarnings.length) {
    // Veri temizliğinin notları (birim kırılması düzeltildi, şüpheli günler …): sonuçları yorumlarken önemli.
    notes.push(element('p', 'uyari-kutusu', `Veri uyarısı (${dataWarnings.length} sembol): `
      + dataWarnings.map(([symbol, texts]) => `${symbol}: ${texts.join(' ')}`).join(' · ')));
  }
  if (result.failed.length) {
    const reasons = result.failed_reasons || {};
    const listed = result.failed.map((symbol) => (reasons[symbol] ? `${symbol} (${reasons[symbol]})` : symbol));
    notes.push(element('p', 'not', `Test edilemeyen semboller: ${listed.join('; ')}`));
  }
  const chance = chanceNote(result.chance, result.lookahead); // G-960: listenin portföyü tek deneme
  if (chance) notes.push(element('p', chance.warning ? 'uyari-kutusu' : 'not', chance.text));
  notes.push(
    element('p', 'not', '"Al-tut\'tan iyi": Sharpe, alıp tutmaktan yüksek. Portföy: sembollere eşit pay, '
      + 'pozisyonda olmayan pay nakitte; al-tut: eşit pay.'),
    element('p', 'not', `Final dönemi (${isoDay(result.cutoff)} ve sonrası) bu testte kullanılmadı. Ekrandan yapılan `
      + `geliştirme denemesi: ${result.trials ?? '?'}. Deneme arttıkça şans eseri iyi sonuç bulma olasılığı artar.`),
  );
  $('toplu-notlar').replaceChildren(...notes);
}

function renderTable(result) {
  const rows = result.rows.map((row) => {
    const tr = element('tr');
    tr.dataset.sembol = row.symbol;
    tr.dataset.sharpe = String(row.sharpe ?? '');
    tr.title = `${row.symbol} grafiğini aç`;
    tr.append(
      element('td', '', row.symbol),
      element('td', '', row.name),
      element('td', tone(row.total_return), percent(row.total_return, true)),
      element('td', tone(row.real_total_return), percent(row.real_total_return, true)),
      element('td', tone(row.bench_total_return), percent(row.bench_total_return, true)),
      element('td', row.beat ? 'iyi' : '', decimal(row.sharpe)),
      element('td', '', decimal(row.bench_sharpe)),
      element('td', '', decimal(row.sortino)),
      element('td', '', profitFactorText(row.profit_factor, row.hit_rate)),
      element('td', row.max_drawdown < 0 ? 'asagi' : '', percent(row.max_drawdown)),
      element('td', '', worstBestText(row)),
      element('td', '', String(row.trades)),
    );
    tr.addEventListener('click', () => batch.onOpenSymbol(row.symbol));
    return tr;
  });
  $('toplu-tablosu').querySelector('tbody').replaceChildren(...rows);
}

function clearResult(message) {
  $('toplu-baslik').textContent = '';
  $('toplu-ozet').replaceChildren();
  $('toplu-notlar').replaceChildren();
  const cell = element('td', 'soluk-not', message);
  cell.colSpan = 12;
  const row = element('tr');
  row.append(cell);
  $('toplu-tablosu').querySelector('tbody').replaceChildren(row);
}

async function run() {
  if (batch.running) return;
  const universe = $('toplu-evren').value;
  if (!universe) {
    setStatus('Önce bir liste seç.', 'hata');
    return;
  }
  const costBps = batch.getCost();
  const button = $('toplu-test-et');
  $('karsilastirma-matrisi').hidden = true; // G-131: karşılaştırma tablosu yerine yine sembol tablosu
  $('toplu-tablosu').hidden = false;
  batch.running = true;
  button.disabled = true;
  setStatus('Toplu test çalışıyor… (ilk seferde listedeki sembollerin verisi indirilir)', 'calisiyor');
  try {
    const result = await postStrategyBatch(batch.getCode(), universe, costBps, getAssumptions(), getRisk());
    try { localStorage.setItem(UNIVERSE_KEY, universe); } catch { /* saklama kapalı */ }
    renderSummary(result, costBps);
    renderNotes(result);
    renderTable(result);
    setStatus('', 'tamam');
  } catch (error) {
    clearResult('Toplu test yapılamadı.');
    setStatus(error.message, 'hata');
  } finally {
    batch.running = false;
    button.disabled = false;
  }
}

/** getCode(): editördeki kod; getCost(): işlem maliyeti (bps); onOpenSymbol(sembol): satıra tıklanınca. */
export function setupBatchTest({ getCode, getCost, onOpenSymbol }) {
  Object.assign(batch, { getCode, getCost, onOpenSymbol: onOpenSymbol ?? (() => {}) });
  $('toplu-test-et').addEventListener('click', run);
}
