// G-2021: "Stratejiyi test et": raporun başındaki tek düğme, başlamadan sorulan çapraz test listeleri ve "Sınavlar"
// bölümündeki dört adım (Şans → Parametre → Çapraz → Final). Adımlar sunucuda koşar: rapor kapansa da sürer, yeniden
// açılınca kaldığı yer görünür. Yazılar ve düğmenin hâli exam-steps.js'te.
import { fetchStrategyExam, fetchUniverses, startStrategyExam, stopStrategyExam, strategyExamOf } from './api.js';
import { localCode } from './code-notes.js';
import { VERDICTS } from './cross-verdicts.js';
import { element, tipMark } from './dom.js';
import { examComment } from './exam-comment.js';
import { MAX_LISTS, STEPS, buttonState, neighbourGrid, recommendedLists, scoreRows, stepRows } from './exam-steps.js';
import { decimal, isMissing, isoDay, percent } from './format.js';
import { examSummary, exams, otherExams } from './history-exams.js';
import { originOf } from './history-lists.js';
import { paramsText } from './param-map.js';
import { button } from './report-content.js';
import { section, table } from './research-report.js';
import { state } from './state.js';

const POLL_MS = 700;
const MARKS = {
  gecti: ['✓', 'Geçti'], kaldi: ['✗', 'Kaldı'], orta: ['!', 'Sınırda'], yok: ['–', 'Ölçülmedi'],
  bekliyor: ['–', 'Ölçülmedi'], acilmadi: ['–', 'Açılmadı'], calisiyor: ['', 'Çalışıyor'],
};

/** Kaydın testi: `{exam, refused}`. Okunamazsa düğme yine durur; basınca asıl hata görünür. */
export const readExam = (item) => strategyExamOf(originOf(item)).catch(() => ({ exam: null, refused: null }));

function mark(status) {
  const [sign, word] = MARKS[status];
  const node = element('span', status === 'calisiyor' ? 'isaret doner' : 'isaret', sign);
  node.setAttribute('role', 'img');
  node.setAttribute('aria-label', word);
  return node;
}

const line = (text, className = '') => element('p', className, text);

/** Tablo satırı: ilk hücre ad, ötekiler sayı. */
function row(name, ...cells) {
  const node = element('tr');
  const head = element('th', '', name);
  node.append(head, ...cells.map((text) => element('td', '', text)));
  return node;
}

const settingText = (params) => paramsText(params).replaceAll('=', ' = ');

function neighbourTable(step) {
  const grid = neighbourGrid(step);
  const own = (cell, node) => { if (cell?.own) node.dataset.kendi = ''; return node; };
  if (!grid) {
    const rows = [{ params: step.params, sharpe: step.sharpe, own: true }, ...step.neighbours].map((item) => {
      const node = row(settingText(item.params), decimal(item.sharpe));
      node.firstChild.translate = false;
      own(item, node.lastChild);
      return node;
    });
    return table(['Ayar', 'Sharpe'], rows, 'komsu-tablosu');
  }
  const [x, y] = grid.names;
  const box = element('table', 'komsu-tablosu');
  const head = element('tr');
  head.append(element('th', '', y ? `${y} ↓  ${x} →` : x), ...grid.columns.map((value) => element('th', '', String(value))));
  box.append(head, ...grid.rows.map(({ value, cells }) => {
    const node = element('tr');
    node.append(element('th', '', y ? String(value) : 'Sharpe'), ...cells.map((cell) => own(cell, element('td', '', decimal(cell?.sharpe)))));
    return node;
  }));
  const frame = element('div', 'rapor-tablo-cercevesi');
  frame.append(box);
  return frame;
}

const details = {
  sans: ({ p, trials, lookahead }) => [
    ...(lookahead?.length ? [line('Kod ileriki veriyi kullanıyor: bu sonuç gerçekte elde edilemez.')] : []),
    line(`${trials} deneme birlikte sayıldı. Geçmek için olasılık en çok %5 olmalı.`),
    ...(isMissing(p) ? [] : [line('Olasılık küçüldükçe sonucun yalnız şans olması zorlaşır.', 'soluk-not')]),
  ],
  parametre: (step) => (step.neighbours.length ? [
    line('Tablodaki sayılar Sharpe; senin ayarın çerçeveli. En iyi ayar seçilmez.'), neighbourTable(step),
    ...(step.beats ? [line(`Al-tut'u riske göre yenen komşu ayar: ${step.beats.near} / ${step.beats.of}. Geçmek için senin ayarın ve komşuların en az yarısı yenmeli.`)] : []),
    line(`${step.neighbours.length} komşu ayar deneme sayısına eklendi.`, 'soluk-not'),
  ] : [line('Kodda değiştirilecek sayı yok: bu adım ölçülmez, final için engel de olmaz.')]),
  capraz({ lists, summary }) {
    const pooled = summary.edge !== undefined; // G-2141'den önceki testte ortak fark yoktur
    const gap = (item) => percent(pooled ? item.edge : item.median_excess_return, true);
    const rows = lists.map((item) => {
      const node = row(item.list, `${item.beat} / ${item.tested}`, gap(item));
      node.firstChild.translate = false;
      return node;
    });
    rows.push(row('Birlikte', `${summary.beat} / ${summary.tested}`, gap(summary)));
    return [table(['Liste', 'Yendi', pooled ? 'Yıllık fark' : 'Ortanca fark'], rows, 'capraz-ozeti'), line(VERDICTS[summary.verdict][0]),
      ...(pooled ? [line("Yıllık fark aynı riskteki al-tut'a göredir. Geçmek için şansla çıkma olasılığı en çok %5 olmalı ve sembollerin en az %60'ı artıda kalmalı.", 'soluk-not')] : []),
      ...(isMissing(summary.chance) ? [] : [line(pooled ? `Sembollerin ortak farkının şansla çıkma olasılığı ${percent(summary.chance)}.` : `Benzer semboller tek deneme sayılınca şansla çıkma olasılığı ${percent(summary.chance)}.`, 'soluk-not')])];
  },
  final: ({ metrics, benchmark, adjusted_p: p, edge, finalists, opened_at: opened, first_date: from, last_date: to }) => [
    table(['', 'Strateji', 'Al-tut'], [
      row('Getiri', percent(metrics.total_return, true), percent(benchmark.total_return, true)),
      row('Sharpe', decimal(metrics.sharpe), decimal(benchmark.sharpe)),
      row('En büyük düşüş', percent(metrics.max_drawdown, true), percent(benchmark.max_drawdown, true)),
    ], 'final-ozeti'),
    ...(edge ? [line(`Aynı riskteki al-tut'a göre yıllık fark ${percent(edge.year, true)}; %90 güven aralığı ${percent(edge.low, true)} ile ${percent(edge.high, true)} arası.`)] : []),
    line(`Dönem: ${isoDay(from)} – ${isoDay(to)}`),
    line(`Finale bugüne kadar giren aday: ${finalists}`),
    ...(isMissing(p) ? [] : [line(`Bütün adaylar sayılınca şansla çıkma olasılığı ${percent(p)}; geçmek için en çok %5.`)]),
    line(`${isoDay(opened.slice(0, 10))} günü açıldı. Aynı kod ve liste için yeniden koşmaz.`, 'soluk-not'),
  ],
};

function detail({ key, status, step }) {
  const box = element('div', 'adim-ayrintisi');
  if (step.error) box.append(line(step.error));
  else if (status === 'acilmadi') {
    const failed = step.reason.map((name) => STEPS[name]).join(', ');
    if (step.opened_at) { // finali G-2021'den önceki düğmeyle açılmış aday
      box.append(line(`Bu testte final açılmadı. Geçilemeyen adım: ${failed}.`), line(`Bu adayın finali ${isoDay(step.opened_at.slice(0, 10))} günü açılmıştı.`, 'soluk-not'));
    } else {
      box.append(line(`Final verisi okunmadı. Geçilemeyen adım: ${failed}.`),
        line('Final hakkı harcanmadı, finale giren aday sayısı artmadı.', 'soluk-not'));
    }
  } else box.append(...details[key](step));
  return box;
}

const REPORT_TITLES = { ne: 'Ne yapıyor:', sonuc: 'Sonuç:', guclu: 'En güçlü yanı:', zayif: 'En zayıf yanı:', sonraki: 'Sonraki adım:' };

/** Programın yazdığı rapor (G-2023, sunucuda `research.exam_report`): cümle cümle, çevirmen her birini ayrı çevirir. */
function writtenReport(parts) {
  const box = element('div', 'rapor-yazisi');
  box.append(...parts.map(({ key, lines }) => {
    const text = element('p');
    text.append(element('b', '', REPORT_TITLES[key]));
    for (const { text: sentence, own } of lines) {
      const node = element('span', '', own ? localCode(sentence).replace(/^#\s*/, '') : sentence);
      if (own) node.translate = false; // koddaki yorum
      text.append(' ', node, /[.!?]$/.test(sentence) ? '' : '.');
    }
    return text;
  }));
  return box;
}

/** Raporun başındaki puan (G-2022), programın yazdığı rapor ve yapay zekâ yorumu (G-2024): test bitince görünür. */
function scoreSection() {
  const box = element('div', 'puan-kutusu');
  const comment = examComment();
  const frame = element('div', 'strateji-raporu');
  const node = section('Strateji raporu', frame);
  node.classList.add('strateji-puani', 'genis');
  node.firstChild.append(' ', tipMark('Risk ve maliyet: iki kat maliyette de al-tut\'tan iyi 4, düşüşü daha küçük 3, en iyi 5 işlem olmadan kârlı 3 puan.'));
  node.hidden = true;

  function draw(exam = {}) {
    const { score, report } = exam;
    node.hidden = !score;
    if (!score) return;
    const { rows, cut } = scoreRows(score);
    const total = element('p', 'puan-toplami');
    total.append(element('b', '', String(score.total)), element('small', '', ' / 100'),
      ...(exam.steps.final.status === 'acilmadi' ? [' ', element('small', 'final-acilmadi', '· final açılmadı')] : []));
    const list = element('div', 'puan-dokumu');
    list.append(...rows.map(({ name, text, share }) => {
      const item = element('div', 'puan-satiri');
      const bar = element('span', 'puan-cubugu');
      bar.style.setProperty('--pay', String(share));
      item.append(element('span', '', name), bar, element('span', '', text));
      return item;
    }));
    box.replaceChildren(total, list, ...(cut ? [line(cut, 'puan-tavani')] : []),
      ...(score.provisional ? [line('Geçici puan: ölçülemeyen adım 0 sayıldı, ölçülünce değişir.', 'puan-tavani')] : []),
      line('Puan geçmişi ölçer, geleceği garanti etmez.', 'soluk-not'));
    const text = writtenReport(report);
    comment.draw(exam);
    text.append(comment.node);
    frame.replaceChildren(box, text);
  }
  return { node, draw, dispose: comment.dispose };
}

/** "Sınavlar" bölümü: test başladıysa üstte dört adım, altında testin ölçmediği sınavlar; başlamadıysa bütün sınavlar. */
function examSection(view) {
  const summary = line('', 'soluk-not');
  const steps = element('div', 'sinav-adimlari');
  const list = element('ul', 'rapor-sinavlari');
  const node = section('Sınavlar', summary, steps, list);
  const drawn = new Map(); // adım → { text: çizilen hâli, node }: değişmeyen satır yerinde kalır (odak ve açık ayrıntı)
  let open = null;

  function stepNode(item, progress) {
    const { key, name, status, text, points } = item;
    const box = element('div', `sinav-adimi sinav-${status}`);
    box.dataset.adim = key;
    box.dataset.sinav = status;
    const ready = !['bekliyor', 'calisiyor'].includes(status);
    const head = element('button');
    head.type = 'button';
    head.disabled = !ready;
    const said = element('span', 'adim-sonucu', text);
    if (status === 'calisiyor' && progress) {
      const bar = element('progress');
      bar.value = progress.done;
      bar.max = progress.total;
      said.append(bar);
    }
    head.append(mark(status), element('span', 'sinav-adi', name), said, element('span', 'adim-puani', points), element('span', 'adim-oku', ready ? '›' : ''));
    if (ready) head.setAttribute('aria-expanded', String(open === key));
    head.addEventListener('click', () => {
      const before = open;
      open = open === key ? null : key;
      for (const changed of new Set([before, key])) toggle(changed);
    });
    box.append(head);
    if (ready && open === key) box.append(detail(item));
    return box;
  }

  function toggle(key) {
    if (!key || !drawn.has(key)) return;
    const { node: box, item } = drawn.get(key);
    box.querySelector('.adim-ayrintisi')?.remove();
    box.firstChild.setAttribute('aria-expanded', String(open === key));
    if (open === key) box.append(detail(item));
  }

  function draw(exam) {
    const found = exam ? otherExams(view) : exams(view);
    const items = exam ? stepRows(exam) : [];
    const { passed, failed, missing } = examSummary([...items.map(({ status }) => ({ status: MARKS[status][0] === '–' ? 'yok' : status })), ...found]);
    summary.textContent = `${passed} sınavı geçti, ${failed} sınavdan kaldı, ${missing} sınav ölçülmedi.`;
    for (const item of items) {
      const progress = item.status === 'calisiyor' ? exam.progress : null;
      const text = JSON.stringify([item, progress]);
      const old = drawn.get(item.key);
      if (old?.text === text) continue;
      const fresh = stepNode(item, progress);
      const focused = old?.node.contains(document.activeElement);
      if (old) old.node.replaceWith(fresh); else steps.append(fresh);
      if (focused) fresh.firstChild.focus({ preventScroll: true });
      drawn.set(item.key, { text, node: fresh, item });
    }
    if (list.childElementCount === found.length) return; // aynı sınavlar: açık "?" ve odak yerinde kalır
    list.replaceChildren(...found.map(({ name, status, text }) => {
      const box = element('li', `sinav-${status}`);
      box.dataset.sinav = status;
      box.append(mark(status), element('span', 'sinav-adi', name), tipMark(text));
      return box;
    }));
  }
  return { node, draw };
}

/** Başlamadan sorulan tek soru: çapraz testin listeleri. `asked`: önceki seçim, `measured`: ölçülmüş, çıkarılamayan listeler. */
async function question(own, asked, measured, { onStart, onCancel }) {
  const universes = (await fetchUniverses()).filter(({ count }) => count > 0);
  const names = universes.map(({ name }) => name);
  const kind = state.bySymbol.get(own)?.asset_class ?? (universes.find(({ name }) => name === own)?.stocks === false ? 'karma' : 'hisse');
  const recommended = recommendedLists(names, own, kind);
  const before = asked.filter((name) => names.includes(name));
  const box = element('section', 'sinav-sorusu');
  const choices = element('div', 'sinav-listeleri');
  const start = button('Testi başlat', 'testi-baslat', () => onStart(chosen()));
  start.classList.add('birincil');
  const inputs = universes.map(({ name, count }) => {
    const label = element('label');
    const input = element('input');
    input.type = 'checkbox';
    input.value = name;
    input.checked = (before.length ? before : recommended).includes(name);
    input.addEventListener('change', limit);
    const text = element('span', '', name);
    text.translate = false;
    label.append(input, text, element('small', '', recommended.includes(name) ? `${count} · önerilen` : String(count)));
    choices.append(label);
    return input;
  });
  const chosen = () => inputs.filter((input) => input.checked).map((input) => input.value);
  function limit() {
    const names = chosen();
    for (const input of inputs) input.disabled = measured.includes(input.value) || (!input.checked && names.length >= MAX_LISTS);
    start.disabled = !names.length;
  }
  limit();
  const buttons = element('div', 'sinav-baslat');
  buttons.append(start, button('Vazgeç', 'vazgec', onCancel));
  box.append(element('h3', 'rapor-basligi', 'Çapraz test hangi listelerde yapılsın?'), choices,
    ...(recommended.length ? [] : [line('Bu varlığa uygun hazır liste yok; en az 5 benzer sembolden kendi listeni kurabilirsin.')]),
    line('İlk üç adımı geçerse final dönemi de açılır; bu kod ve liste için yalnız bir kez.'), buttons);
  return box;
}

/** Raporun strateji testi: `{action, place, score, section, dispose}`. `action`: rakamların yanındaki düğme; `place`: altındaki
 * soru ve not; `score`: puan ve yazılı rapor; `section`: "Sınavlar". `first`: `readExam`in cevabı. */
export function strategyExam(item, view, first) {
  let { exam } = first;
  let timer = null;
  let gone = false;
  let lost = false; // son ilerleme okunamadı
  let stopping = false; // istendi ama süren çalıştırma bitmedi
  const part = examSection(view);
  const score = scoreSection();
  const place = element('div', 'sinav-yeri');
  const note = line(first.refused ?? '', 'soluk-not');
  note.setAttribute('role', 'status');
  place.append(note);
  const action = button('', 'strateji-testi', () => press());
  action.classList.add('birincil', 'sinav-dugmesi');

  const say = (text) => { note.textContent = text; };
  const showSteps = () => part.node.scrollIntoView({ block: 'nearest' });
  const showResult = () => score.node.scrollIntoView({ block: 'nearest' });
  const goToResult = () => { score.node.tabIndex = -1; score.node.focus({ preventScroll: true }); score.node.scrollIntoView({ block: 'start' }); };
  const closeQuestion = () => place.querySelector('.sinav-sorusu')?.remove();

  function show(next) {
    if (gone) return;
    const ended = exam?.status === 'calisiyor' && next?.status === 'bitti';
    exam = next;
    stopping &&= exam?.status === 'calisiyor';
    action.textContent = stopping ? 'Durduruluyor…' : buttonState(exam).text;
    action.dataset.durum = exam?.status ?? 'yok';
    action.disabled = stopping || (Boolean(first.refused) && !exam);
    part.draw(exam);
    score.draw(exam ?? undefined);
    if (ended) showResult();
    clearTimeout(timer);
    if (exam?.status === 'calisiyor') timer = setTimeout(poll, POLL_MS);
    else if (exam) say(exam.message);
  }

  async function poll() {
    try {
      const next = await fetchStrategyExam(exam.id);
      if (lost && !gone) say('');
      lost = false;
      show(next);
    } catch (error) { // sunucuya ulaşılamadı: test orada sürüyor olabilir
      lost = true;
      say(error.message);
      if (!gone) timer = setTimeout(poll, 5 * POLL_MS);
    }
  }

  /** `again`: sormadan sürdürme; reddedilirse (ör. listesi silinmiş) listeler sorulur. */
  async function start(lists, again = false) {
    action.disabled = true;
    closeQuestion();
    say('');
    try {
      show(await startStrategyExam(originOf(item), lists));
      if (!gone) showSteps();
    } catch (error) {
      say(error.message);
      action.disabled = false;
      if (again && !gone) await ask();
    }
  }

  async function ask() {
    if (place.querySelector('.sinav-sorusu')) {
      closeQuestion();
      return;
    }
    action.disabled = true;
    try {
      const box = await question(item.target, exam?.lists ?? [], exam?.steps.capraz.measured ?? [],
        { onStart: start, onCancel: () => { closeQuestion(); action.focus(); } });
      place.append(box);
      box.querySelector('input:enabled')?.focus({ preventScroll: true });
    } catch (error) {
      say(error.message);
    }
    action.disabled = false;
  }

  async function stop() {
    stopping = true;
    show(exam);
    try {
      await stopStrategyExam(exam.id);
    } catch (error) {
      stopping = false;
      show(exam);
      say(error.message);
    }
  }

  const press = () => ({ ask, stop, show: goToResult, start: () => start(exam.lists, true) })[buttonState(exam).action]();

  show(exam);
  return { action, place, score: score.node, section: part.node, dispose() { gone = true; clearTimeout(timer); score.dispose(); } };
}
