// Rapor penceresinin ve satır özetinin okuduğu kayıt (G-1262, G-1821): atölye denemesi oturumundan, öteki testler
// Sonuç geçmişinden okunur; sınavların girdisi (`examView`) burada kurulur. DOM yok.
import { fetchHistoryItem, fetchResearch, fetchResearchCandidate } from './api.js';
import { withBar } from './bar-line.js';
import { candidateLabel } from './cross-test.js';
import { isoDay } from './format.js';
import { originOf, originRow, recordKey } from './history-lists.js';

export const isWorkshop = (item) => item.kind === 'atolye' || item.kind === 'parametre';
export const childrenOf = (item, rows) => rows.filter((row) => originRow(row.origin) === recordKey(item));

async function workshopSource(item) {
  const data = await fetchResearch(item.session_id);
  const found = data.candidates.find((candidate) => candidate.id === item.candidate_id);
  if (!found) throw new Error('Bu denemenin kaydı bulunamadı.');
  const full = found.result ? await fetchResearchCandidate(found.id) : found;
  // Oturumun cevabı kısadır (işlem listesi yok, büyük aramada eğriler de yok): sonucun tamamı ayrıca okunur.
  const candidate = { ...found, result: full.result };
  const { session } = data;
  return {
    candidate, data, code: session.timeframe ? withBar(candidate.code, session.timeframe) : candidate.code,
    label: candidateLabel(candidate),
    assumptions: session.assumptions, cost: session.cost_bps, start: session.start_date ?? '',
    symbols: session.universe, universe: session.universe_name, seen: [...session.universe, ...(session.former ?? [])],
  };
}

async function ownSource(item) {
  const record = await fetchHistoryItem(item.id);
  const single = item.kind === 'tek' || item.kind === 'tarama';
  const final = item.period === 'final'; // o dönem gönderilen testte açılmaz: başlangıcı da taşınmaz
  return {
    record, code: record.code_used, label: item.strategy, assumptions: item.assumptions, risk: item.assumptions?.risk,
    cost: item.cost_bps, symbols: single ? [item.target] : [], universe: item.target, seen: record.seen_symbols,
    start: final ? '' : item.start,
    period: `O sonucun dönemi ${isoDay(item.start)} – ${isoDay(item.end)}. Bitiş günü taşınmaz: gönderilen test geliştirme döneminin sonuna kadar sürer.`,
  };
}

export const readSource = (item) => (isWorkshop(item) ? workshopSource(item) : ownSource(item));

/** Aramanın bir ayarı, Sonuç geçmişi satırı biçiminde. `session`: `/api/research/{id}` cevabındaki oturum. */
export function runItem(session, candidate) {
  const { result } = candidate;
  const kind = session.source === 'parametre' ? 'parametre' : 'atolye';
  return {
    id: `atolye-${candidate.id}`, kind, session_id: session.id, candidate_id: candidate.id, origin: session.origin,
    strategy: candidate.name ?? 'Hatalı aday', target: session.universe_name, period: 'gelistirme', cost_bps: session.cost_bps,
    assumptions: { ...session.assumptions, ...(session.timeframe && { timeframe: session.timeframe }) }, params: candidate.code_params ?? {},
    metrics: result?.metrics ?? {}, benchmark: result?.benchmark ?? {}, start: result?.first_date, end: result?.last_date,
    data_version: session.data_version,
  };
}

/** `history-exams.js`in girdisi. `rows`: bütün kayıtlar (gönderilen arama ve çapraz testler onlardan bulunur). */
export async function examView(item, source, rows) {
  const children = childrenOf(item, rows);
  const search = children.find((row) => row.kind === 'parametre'); // en yeni önce
  const map = source.data?.param_map ?? (search ? (await fetchResearch(search.session_id).catch(() => null))?.param_map : null);
  // Aramanın başka ayarından yapılan çapraz test bu satırdaki ayarın sınavı değildir.
  const crosses = [...(item.cross ? [item] : []), ...children.filter((row) => row.cross && row.origin === originOf(item))];
  const shared = { metrics: item.metrics, benchmark: item.benchmark, neighbour: map ?? null, crosses, period: item.period,
    params: source.candidate?.result?.params ?? item.params, benchmarkLabel: item.assumptions?.benchmark_label };
  if (source.candidate?.result) {
    const { result, decision, chance_p: chance, smoothed, final } = source.candidate;
    return { ...shared, workshop: true, metrics: result.metrics, benchmark: result.benchmark, lookahead: result.lookahead,
      smoothed, decision, chance, trials: source.data.trials, windows: result.windows, cost: result.cost,
      withoutBest: result.without_best, final };
  }
  const { detail, deflated_sharpe: deflated, n_trials: trials } = source.record ?? {};
  return { ...shared, workshop: false, lookahead: detail?.lookahead, deflated, trials, withoutBest: detail?.without_best };
}
