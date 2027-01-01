// Nedensellik → "MCP ile incele" (G-1618): ekrandaki blok ya da soru için hazır istek. Kullanıcı kendi yapay zekâsına yapıştırır; bloka
// yazılan not (`save_block_note`) sayfa açıkken kendiliğinden gelir. İstekte sayı yoktur: araçlar ayrılmış dönemin sayılarını vermez.

import { giveAiRequest } from './ai-request.js';
import { fetchAiLink, fetchBlockNotes } from './api.js';
import { currentSection } from './causality-sections.js';
import { $, element, tipMark } from './dom.js';
import { ownText } from './event-parts.js';
import { t } from './i18n.js';
import { openSettings } from './settings.js';

const EVERY = 5_000;
const PATIENCE = 30 * 60_000; // bundan sonra sorulmaz; not yine kaydolur ve hisse yeniden açılınca görünür
const GUIDE = 'Önce rehberin "causes" konusunu oku.';
const EXPLAIN = 'Nedenini kaynağıyla açıkla; gözden kaçan başka bir neden varsa measure_cause ile ölç.';

/** Ekrandaki cümle: seçim kutularının seçili adı, basılı düğmeler ve aradaki yazılar. Hisse kutusu ayrı satırda yazılır. */
const sentence = (id) => [...$(id).childNodes].filter((node) => node.className !== 'nedensel-arama')
  .map((node) => (node.tagName === 'SELECT' ? node.selectedOptions[0].textContent : node.textContent)).join('');
const chosen = (id, selector) => [...$(id).querySelectorAll(selector)].map((node) => (node.tagName === 'SELECT' ? node.selectedOptions[0] : node).textContent);

const QUESTIONS = {
  'nedensel-haber': ({ asset }) => t(asset ? 'Son 5 yılda hangi büyük olaylar etkiledi?'
    : 'Son 5 yılda hangi büyük olaylar etkiledi? Önce borsayı, sonra sektörü, en son yalnız şirketi ilgilendirenler.'),
  'nedensel-soru': () => sentence('nedensel-cumle'),
  'nedensel-birlikte': () => `${sentence('nedensel-varlik')} ${chosen('nedensel-sebepler', '[aria-pressed="true"]').join(', ')}`,
  'nedensel-fiyat': () => [t('{stock} neye bağlı?').replace('{stock}', $('nedensel-fiyat-ara').value),
    ...chosen('nedensel-fiyat-cevap', '.nedensel-veriler [aria-pressed="true"] b')].join(' '),
  'nedensel-zincir': () => chosen('nedensel-halkalar', 'select').join(' → '),
};

function requestText({ symbol, name, sector, block, asset, picked }) {
  const section = currentSection();
  const ask = QUESTIONS[section];
  const wide = sector && section !== 'nedensel-soru'; // Soru sor sektörü değil hisseyi ölçer
  const who = `${t(asset ? 'Sembol' : picked && wide ? 'Sektör' : wide ? 'Hissenin sektörü' : 'Hisse')}: ${name} (${symbol}${wide ? ', sector: true' : ''})`;
  const named = ['nedensel-haber', 'nedensel-fiyat'].includes(section) || (section === 'nedensel-soru' && !$('nedensel-soru-hisse').hidden);
  if (ask) return [t("Velmast'ın MCP araçlarıyla şu soruyu incele:"), ask({ asset }), ...(named ? [who] : []), t(GUIDE), t(EXPLAIN)].join('\n');
  const days = block && (block.start === block.end ? block.start : `${block.start} – ${block.end}`);
  return [t("Velmast'ın MCP araçlarıyla son 5 yılın sert hareketlerini incele."),
    who,
    ...(block ? [`${t('Blok')}: ${days}`] : []),
    t(GUIDE),
    t(block ? 'O günlerin haberlerini kaynağıyla bul, başka neden ara, bulduğunu save_block_note ile bu bloka not olarak yaz.'
      : 'stock_blocks ile blokları al, kaynağı bulunamayanların haberlerini kaynağıyla bul, bulduğunu save_block_note ile ilgili bloka not olarak yaz.'),
  ].join('\n');
}

/**
 * `subject()`: ekrandaki {symbol, name, sector (doğru/yanlış), asset (endeks ya da emtia), picked (aranan sektör), block, notes}; `onNotes(notes)`: aynı hissenin notları değişti.
 * Döner: `close()`, paneli kapatır (ekrandaki konu değişince eski istek kalmasın).
 */
export function setupLook(subject, onNotes) {
  const button = $('nedensel-mcp');
  const box = $('nedensel-mcp-kutu');
  let turn = 0; // geç gelen bağlantı cevabı, kapanmış ya da yenilenmiş paneli değiştirmesin
  let wait = 0; // yalnız son isteğin notu beklenir

  const close = () => {
    turn += 1;
    box.hidden = true;
    button.setAttribute('aria-expanded', 'false');
  };

  const same = (now, asked) => now.symbol === asked.symbol && now.sector === asked.sector && now.notes !== null; // null: bloklar yükleniyor

  /** Notları aralıkla sorar; başka hisseye bakılırken bekler, dönünce sürer. Yeni istek eskisinin yerine geçer. */
  function waitForNotes(asked) {
    const mine = ++wait;
    const until = Date.now() + PATIENCE;
    const look = async () => {
      if (mine !== wait || Date.now() > until) return;
      if (!document.hidden && same(subject(), asked)) {
        const notes = await fetchBlockNotes(asked.symbol, asked.sector).catch(() => null);
        if (mine !== wait) return;
        const now = subject(); // cevap beklenirken hisse ya da sektör değişmiş olabilir
        if (notes && same(now, asked) && JSON.stringify(notes) !== JSON.stringify(now.notes)) onNotes(notes);
      }
      setTimeout(look, EVERY);
    };
    setTimeout(look, EVERY);
  }

  async function open() {
    const mine = ++turn;
    button.setAttribute('aria-expanded', 'true');
    let link;
    try {
      link = await fetchAiLink();
    } catch (error) {
      link = { error: error.message };
    }
    if (mine !== turn) return;
    box.hidden = false;
    if (link.error) {
      box.replaceChildren(element('p', '', link.error));
      return;
    }
    const act = element('button', 'dugme birincil', link.acik ? 'Soruyu kopyala' : 'Yapay zekânı bağla');
    act.type = 'button';
    const heading = element('h2', '', link.acik ? 'Soruyu yapay zekâna yapıştır' : 'Yapay zekân henüz bağlı değil');
    if (!link.acik) {
      act.addEventListener('click', () => { close(); openSettings('yapay'); });
      box.replaceChildren(heading, act);
      return;
    }
    heading.append(tipMark('Program senin yapay zekânı kendisi başlatamaz, bu yüzden soruyu sen yapıştırırsın.'));
    const asked = subject();
    const text = requestText(asked);
    const state = element('p');
    state.setAttribute('role', 'status');
    act.addEventListener('click', async () => {
      if (!await giveAiRequest(state, text, 'Soru kopyalandı.') || mine !== turn || QUESTIONS[currentSection()]) return;
      const waiting = element('span', 'nedensel-bekliyor', 'Cevap bekleniyor');
      waiting.append(tipMark('Not gelince blokta görünür. Sayfayı kapatabilirsin, not kaybolmaz.'));
      state.append(' ', waiting);
      waitForNotes(asked);
    });
    box.replaceChildren(heading, ownText('p', 'nedensel-istek', text), act, state);
  }

  button.addEventListener('click', () => (box.hidden ? open() : close()));
  for (const type of ['click', 'change']) $('nedensel-kaydirma').addEventListener(type, close); // soru değişince eski istek kalmasın
  $('nedensellik').addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || box.hidden) return;
    close();
    button.focus();
  });
  return { close };
}
