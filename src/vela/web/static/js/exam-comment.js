// G-2024: raporun altındaki yapay zekâ yorumu. Velmast yapay zekâ çağırmaz: düğme hazır isteği kopyalar, bağlı program sonucu MCP
// ile okuyup yorumunu yazar; sunucu raporda olmayan sayıyı ve al/sat tavsiyesini reddeder (`research.exam_comment`).
import { giveAiRequest } from './ai-request.js';
import { fetchStrategyExam } from './api.js';
import { element } from './dom.js';
import { isoDay } from './format.js';
import { t } from './i18n.js';
import { button } from './report-content.js';

const EVERY = 5_000;
const PATIENCE = 30 * 60_000; // bundan sonra sorulmaz; yorum yine kaydolur, rapor yeniden açılınca görünür
const TITLES = { logic: 'Mantığı', periods: 'Ne zaman kazandı, ne zaman kaybetti', steps: 'Adımların yorumu', risks: 'Riskler' };

const requestText = (id) => [
  t("Velmast'ın MCP araçlarıyla strateji testimin raporunu ayrıntılı yaz."),
  t('1. Rehberin "exam" konusunu oku.'),
  `${t('2. Sonucu strategy_exam aracıyla oku:')} id: ${id}`,
  t('3. Mantığını, ne zaman kazanıp kaybettiğini, adımların yorumunu ve risklerini Türkçe yaz.'),
  t('4. Yalnız sonuçtaki sayıları kullan, al ya da sat tavsiyesi verme.'),
  t('5. save_exam_comment aracıyla kaydet; reddedilen bölümü düzeltip yeniden gönder.'),
].join('\n');

function written({ date, parts }) {
  const box = element('div', 'yz-yorumu');
  box.append(element('p', 'soluk-not', `Yapay zekânın yorumu · ${isoDay(date)} · puanı değiştirmez`));
  for (const [key, title] of Object.entries(TITLES)) {
    const text = element('p', '', parts[key]);
    text.translate = false;
    box.append(element('h4', '', title), text);
  }
  return box;
}

/** Yorum ve düğmesi: `{node, draw(exam), dispose}`. İstek kopyalanınca yeni yorum gelene kadar sorulur, gelince kendiliğinden görünür. */
export function examComment() {
  const place = element('div');
  const state = element('p', 'soluk-not');
  state.setAttribute('role', 'status');
  state.hidden = true;
  const ask = button('', 'yorum-yazdir', press);
  const request = element('div', 'yalniz-masaustu');
  request.append(ask, state);
  const node = element('div', 'yz-bolumu');
  node.append(place, request);
  let exam = null;
  let timer = null;

  function draw(next) {
    if (exam && exam.id !== next.id) state.hidden = true;
    exam = next;
    place.replaceChildren(...(exam.comment ? [written(exam.comment)] : []));
    ask.textContent = exam.comment ? 'Yeniden yazdır' : 'Yapay zekayla ayrıntılı yazdır';
  }

  function wait() {
    const until = Date.now() + PATIENCE;
    const before = JSON.stringify(exam.comment);
    const look = async () => {
      const mine = timer;
      const next = document.hidden ? null : await fetchStrategyExam(exam.id).catch(() => null);
      if (mine !== timer) return; // bu arada kapandı ya da yeniden istendi
      if (next?.comment && JSON.stringify(next.comment) !== before) {
        state.hidden = true;
        draw({ ...exam, comment: next.comment });
      } else if (Date.now() < until) timer = setTimeout(look, EVERY);
    };
    clearTimeout(timer);
    timer = setTimeout(look, EVERY);
  }

  async function press() {
    const asked = exam;
    if (await giveAiRequest(state, requestText(exam.id), 'Metin kopyalandı. Bağlı yapay zekâ programına yapıştır; yazdığı yorum burada görünür.')
      && node.isConnected && asked === exam) wait();
  }

  return { node, draw, dispose() { clearTimeout(timer); timer = null; } };
}
