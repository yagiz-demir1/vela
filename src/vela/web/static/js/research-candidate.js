// Geriye dönük testin adayında yapılanlar (G-1851): kaydet, başka sembollerde test et, final dönemi bir kez aç, editöre
// al. Aynı düğmeler satırın özetinde ve rapor penceresinde durur (`history-detail.js`in `tools.actions`ı).
import { runFinalTest } from './api.js';
import { HOURLY_BARS, withBar } from './bar-line.js';
import { localCode } from './code-notes.js';
import { openCrossTest } from './cross-test.js';
import { confirmFirst, element } from './dom.js';
import { decimal, isoDay, percent } from './format.js';
import { button } from './report-content.js';
import { saveControls } from './research-saved.js';

const FINAL_ONCE = 'Final dönem her aday için bir kez açılır; sonuca bakıp stratejiyi değiştirmek aşırı uyuma yol açar.';

function finalText(final) {
  return `Final dönem (${isoDay(final.first_date)} – ${isoDay(final.last_date)}): getiri ${percent(final.metrics.total_return, true)}, `
    + `al-tut ${percent(final.benchmark.total_return, true)}, Sharpe ${decimal(final.metrics.sharpe)}`;
}

/** `openInEditor(kod)`; `onFinal(aday kimliği)`: final sonucu kaydedildi, görünümler yenilensin. */
export function candidateActions({ candidate, data: { session } }, { openInEditor, onFinal }) {
  const own = { ...candidate, code: withBar(candidate.code, session.timeframe) }; // G-1774: gittiği her yerde aynı mumda çalışır
  const hourly = HOURLY_BARS.includes(session.timeframe); // saatlikte çapraz test yok, final dönemi hiç açılmaz
  const save = saveControls(own, session);
  const said = element('p', 'soluk-not', candidate.final ? finalText(candidate.final) : '');
  if (hourly) said.textContent = 'Saatlik strateji takibe, alarma ve çapraz teste alınamaz: orada yalnız günlük ve haftalık mum var.';
  said.setAttribute('role', 'status');

  // G-540: fikir tek evrene şansla uymuş olabilir; aynı kodu başka listelerde dene (Çapraz test sekmesi).
  const cross = button('Başka sembollerde test et', 'capraz', () => openCrossTest(candidate, session));
  cross.disabled = !candidate.result || hourly;
  const final = button('Final dönemde bir kez test et', 'final', async () => {
    if (!confirmFirst(final, 'Emin misin? Tekrar bas: final dönemi bir kez açılır')) return;
    final.disabled = true;
    final.textContent = 'Final testi çalışıyor…';
    try {
      await runFinalTest(candidate.id);
    } catch (error) {
      said.textContent = error.message;
      final.disabled = false;
      final.textContent = 'Final dönemde bir kez test et';
      return;
    }
    onFinal(candidate.id);
  }, FINAL_ONCE);
  final.disabled = Boolean(candidate.final) || !candidate.result || candidate.decision === 'geleceğe bakıyor';

  const row = element('div', 'rapor-dugmeleri');
  row.append(...save.buttons, cross, ...(hourly ? [] : [final]),
    button('Editörde aç', 'editorde-ac', () => openInEditor(localCode(own.code)), 'Kodu grafiğin altındaki strateji editörüne al'));
  const note = element('div', 'aday-notlari');
  note.append(save.status, said);
  return { row, note };
}
