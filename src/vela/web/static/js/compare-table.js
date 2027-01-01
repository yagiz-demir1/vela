// Tek sembol karşılaştırma tablosu (07.12): POST /api/strategy/compare yanıtından tablo satırları. DOM'a dokunmaz
// (tests/js'de node ile denenir). Al-tut, Sharpe sırasında yerine girer: üstündekiler geçti, altındakiler elendi.

import { decimal, percent } from './format.js';
import { WORST_BEST_LABEL, profitFactorText, worstBestText } from './trade-measures.js';

// Sonuç ikinci sütunda: dar pencerede de görünsün (tablo yatay kayar).
export const COLUMNS = ['Strateji', 'Sonuç', 'Getiri', 'Sharpe', 'Sortino', 'Kâr faktörü', 'Düşüş', WORST_BEST_LABEL, 'İşlem', 'Reel', 'p', 'Şans olasılığı'];

export const VERDICT_TEXT = {
  gecti: '✓ Geçti',
  elendi: '✗ Elendi',
  gecersiz: 'Geçersiz: geleceğe bakıyor',
  belirsiz: 'Belirsiz',
  hata: 'Hata',
};

/** "Ad (a=1, b=2)": aynı adlı iki strateji parametreleriyle ayırt edilir. */
export function strategyLabel(row) {
  const params = Object.entries(row.params ?? {}).map(([key, value]) => `${key}=${value}`).join(', ');
  return params ? `${row.name} (${params})` : row.name;
}

function metricCells(values, trades) {
  return [percent(values.total_return, true), decimal(values.sharpe), decimal(values.sortino),
    profitFactorText(values.profit_factor, values.hit_rate), percent(values.max_drawdown, true), worstBestText(values), trades,
    percent(values.real_total_return, true)];
}

function strategyRow(row) {
  if (row.error) {
    return { kind: 'hata', verdict: 'hata', title: row.error,
      cells: [strategyLabel(row), VERDICT_TEXT.hata, ...COLUMNS.slice(2).map(() => '–')] };
  }
  const trades = row.metrics.trades ?? null;
  return {
    kind: 'strateji', bar: row.timeframe, verdict: row.verdict, tone: row.metrics.total_return,
    cells: [strategyLabel(row), VERDICT_TEXT[row.verdict] ?? row.verdict,
      ...metricCells(row.metrics, trades === null ? '–' : String(trades)), decimal(row.sharpe_test?.p_value ?? null),
      percent(row.verdict === 'gecersiz' ? null : row.chance?.p)],
  };
}

/** {columns, rows}: her satır {kind: 'strateji' | 'altut' | 'hata', verdict, cells, title?, tone?}. */
export function comparisonTable(result) {
  const benchmark = { kind: 'altut', verdict: 'olcut', tone: result.benchmark.total_return,
    cells: ['Al-tut', 'Ölçüt', ...metricCells(result.benchmark, '–'), '–', '–'] };
  const rows = result.rows.map(strategyRow);
  // Sunucu satırları Sharpe'a göre sıraladı; al-tut, geçen son satırın hemen altına girer.
  const lastPassed = rows.reduce((index, row, at) => (row.verdict === 'gecti' ? at : index), -1);
  rows.splice(lastPassed + 1, 0, benchmark);
  return { columns: COLUMNS, rows };
}
