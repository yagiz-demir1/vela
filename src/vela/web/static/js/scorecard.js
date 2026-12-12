// İleri test karnesi (G-171): kağıt işlemler, sabit stratejiler ve nedensellik zincirlerinin gerçek zamanlı sonucu,
// belirsizliğiyle. Hesap sunucuda (forward/scorecard.py); burada sadece tablo.

import { fetchScorecard, fetchScorecardChains } from './api.js';
import { percent, tone } from './format.js';
import { $, element, setBoxStatus, messageRow } from './dom.js';

const VERDICTS = {
  erken: ['Erken', 'erken', 'Hüküm için yeterli gün yok'],
  iyi: ["Al-tut'tan iyi", 'iyi', "Fark aralığının tamamı 0'ın üstünde"],
  'kötü': ["Al-tut'tan kötü", 'kotu', "Fark aralığının tamamı 0'ın altında"],
  belirsiz: ['Belirsiz', 'belirsiz', "Fark aralığı 0'ı içeriyor: şanstan ayırt edilemiyor"],
};

function setStatus(text, kind) {
  setBoxStatus('karne-durum', text, kind);
}

/** "20 / 63" ve 3 aylık hedefe ilerleme çubuğu. */
function daysCell(line, minDays, goalDays) {
  const cell = element('td', '', `${line.days} / ${minDays}`);
  cell.title = `3 ay: %${Math.round(line.progress_3m * 100)} · 6 ay (${goalDays} gün): %${Math.round(line.progress_6m * 100)}`;
  const bar = element('span', `karne-ilerleme${line.progress_3m >= 1 ? ' tamam' : ''}`);
  const fill = element('span');
  fill.style.width = `${Math.round(line.progress_3m * 100)}%`;
  bar.append(fill);
  cell.append(bar);
  return cell;
}

function rangeText(low, high) {
  if (low === null || high === null) return '–';
  return `${percent(low, true)} … ${percent(high, true)}`;
}

function hitText(line) {
  if (line.hit_rate === null) return '–';
  return `${percent(line.hit_rate)} (${percent(line.hit_low)}–${percent(line.hit_high)}, n=${line.hit_days})`;
}

function renderLines(data) {
  const body = $('karne-stratejiler').querySelector('tbody');
  if (data.lines.length === 0) {
    body.replaceChildren(messageRow('Henüz ileri kayıt yok: aşağıdan bir stratejiyi takibe al.', 9));
    return;
  }
  body.replaceChildren(...data.lines.map((line) => {
    const row = element('tr');
    row.dataset.tur = line.kind;
    row.dataset.hukum = line.verdict;
    const [label, className, hint] = VERDICTS[line.verdict] ?? [line.verdict, '', ''];
    const verdict = element('td', `karne-hukum ${className}`, label);
    verdict.title = hint;
    // Erken kayıtta yıllığa çevrilmiş fark çok oynak ve yanıltıcı: gösterilmez.
    const early = line.verdict === 'erken';
    const annual = element('td', early ? 'soluk-not' : tone(line.excess_annual), early || line.excess_annual === null
      ? '–' : `${percent(line.excess_annual, true)} (${rangeText(line.excess_low, line.excess_high)})`);
    if (early) annual.title = `Yıllık fark ${data.min_days} günden sonra gösterilir`;
    const source = line.kind === 'kagit' ? `Kağıt · ${line.source}` : 'GitHub (maliyetsiz)';
    row.append(
      element('td', 'ad', line.name + (line.kind === 'kagit' && !line.active ? ' (durduruldu)' : '')),
      element('td', 'ad', source), daysCell(line, data.min_days, data.goal_days),
      element('td', tone(line.strat_return), percent(line.strat_return, true)),
      element('td', tone(line.bench_return), percent(line.bench_return, true)),
      element('td', tone(line.excess_return), percent(line.excess_return, true)),
      annual, element('td', '', hitText(line)), verdict,
    );
    return row;
  }));
}

const SOURCE_NAMES = { gemini: 'Gemini önerisi', arama: 'Sektör araması', elle: 'Elle' };

function renderChains(data, error) {
  const body = $('karne-zincirler').querySelector('tbody');
  $('karne-zincir-ozet').textContent = '';
  if (error) {
    body.replaceChildren(messageRow(error, 7));
    return;
  }
  if (!data.available) {
    body.replaceChildren(messageRow(data.message, 7));
    return;
  }
  if (data.sources.length === 0) {
    body.replaceChildren(messageRow('İleri kayıtta zincir yok (İlişki istatistiği → Gelişmiş → Gemini önerisi kaydeder).', 7));
    return;
  }
  // G-206: sayılar Nedensellik → Zincir karnesiyle aynı (şans düzeltmeli); özet de oradaki metin.
  $('karne-zincir-ozet').textContent = data.text;
  body.replaceChildren(...data.sources.map((item) => {
    const row = element('tr');
    row.dataset.kaynak = item.source;
    const rate = item.rate === null ? '–' : `${percent(item.rate)} (${percent(item.low)}–${percent(item.high)})`;
    row.append(
      element('td', 'ad', SOURCE_NAMES[item.source] ?? item.source),
      element('td', '', item.hata ? `${item.total} (${item.hata} ölçülemedi)` : String(item.total)),
      element('td', '', String(item.tutuyor)), element('td', '', String(item.zayif)),
      element('td', '', String(item.tutmuyor)), element('td', '', String(item.bekliyor)), element('td', '', rate),
    );
    return row;
  }));
}

let latest = 0; // üst üste çağrıda sadece en son isteğin cevabı çizilir

export async function loadScorecard() {
  if ($('ileri').hidden) return; // sayfa kapalıyken (ör. saatlik kağıt kontrolü) hesaplanmaz
  const call = ++latest;
  setStatus('Karne hesaplanıyor…', 'calisiyor');
  // İki tablo ayrı çizilir: zincir ölçümü (nedensellik tablosu) yavaş olabilir, strateji tablosunu bekletmez.
  const chains = fetchScorecardChains().then((data) => {
    if (call === latest) renderChains(data, null);
  }, (error) => {
    if (call === latest) renderChains(null, error.message);
  });
  try {
    const data = await fetchScorecard();
    if (call !== latest) return;
    renderLines(data);
    $('karne-notlar').replaceChildren(...data.notes.map((note) => element('li', '', note)));
    const verdicts = data.lines.filter((line) => line.verdict !== 'erken').length;
    setStatus(`${data.lines.length} strateji · ${verdicts} hüküm aldı (en az ${data.min_days} gün)`, 'tamam');
  } catch (error) {
    if (call !== latest) return;
    $('karne-stratejiler').querySelector('tbody').replaceChildren(messageRow(error.message, 9));
    setStatus(error.message, 'hata');
  }
  await chains;
}
