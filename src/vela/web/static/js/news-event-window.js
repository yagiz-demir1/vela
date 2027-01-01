// Nedensellik → Etkiler (G-1941): basılan kutu yerinden büyür, başlığı aynı geçişle büyür; kapanınca yerine döner.

import { numberText, points, rangeText } from './causality-parts.js';
import { $, element, span } from './dom.js';
import { ownText } from './event-parts.js';
import { calm, EASE, fontSize, placeOver } from './title-motion.js';
import { eventTitle, sourceText } from './causality-blocks.js';
import { languageChoice } from './i18n.js';
import { sign } from './news-chart.js';

const AFTER = [['1 hafta', 5], ['1 ay', 21]]; // işlem günü, olayın ilk gününden

const siteOf = (url) => (URL.canParse(url) ? new URL(url).hostname.replace(/^www\./, '') : '');

function after({ days, close }, event) {
  const row = element('div', 'nedensel-sayilar');
  const i = days.indexOf(event.from ?? event.day);
  const lasted = event.from ? days.indexOf(event.until) - i + 1 : 1;
  for (const [name, length] of [[lasted > 1 ? 'Dönem' : 'İlk gün', 1], ...AFTER.filter(([, length]) => length > lasted)]) {
    const cell = element('div');
    const value = length === 1 ? event.move : (close[i + length - 1] / close[i - 1] - 1) * 100;
    cell.append(element('small', '', name), Number.isFinite(value) ? numberText('b', value) : element('b', 'nedensel-soluk', '–'));
    row.append(cell);
  }
  if (event.usual && !event.beyond) {
    const cell = element('div');
    cell.append(element('small', '', 'Olağanı'), ownText('b', 'nedensel-soluk', `${points(event.usual[0])} … ${points(event.usual[1])}`));
    row.append(cell);
  }
  return row;
}

/** Kaynaklar: başlığı çevrilmiş olayda basının kendi başlığı bağlantıda yazar. */
function links(event) {
  const row = element('p', 'nedensel-haber-kaynak');
  for (const url of new Set([event.url, event.why_url])) {
    if (!/^https?:\/\//.test(url ?? '')) continue;
    const headline = url === event.url && !('sure' in event) ? event.headline : null;
    const link = ownText('a', '', `${headline ? `${headline} · ` : ''}${siteOf(url)} ↗`);
    Object.assign(link, { href: url, target: '_blank', rel: 'noopener' });
    row.append(link);
  }
  return row;
}

/** Basının cümlesi tırnak içindedir; elle yazılan sebep alıntı değildir, "Haberlere göre", yapay zekânın okuyup yazdığı "Yapay zekâ yorumu" diye verilir. Bilançoda kâr ve beklenti yazar.
    Sert hareketin okunmuş sebebinde (`sure`) başlık çevrilidir, basının kendi başlığı altında tırnak içindedir. */
function reason(event, answer) {
  const { kind, why, read, sure, headline } = event;
  if (kind === 'unknown' || kind === 'wide') return [];
  if (sure !== undefined) return [element('small', 'nedensel-soluk', sure ? 'Haberlere göre' : 'Yapay zekâ yorumu'), ownText('blockquote', '', headline)];
  if (kind === 'earnings') return [element('p', 'nedensel-gerekce', sourceText(event, answer).text)];
  if (kind) return [element('p', 'nedensel-soluk', 'Resmî bildirim')];
  if (!why) return [element('p', 'nedensel-soluk', 'Haberlerde sebep yazmıyor')];
  if (typeof why === 'string') return [ownText('blockquote', '', why)];
  return [element('small', 'nedensel-soluk', read ? 'Yapay zekâ yorumu' : 'Haberlere göre'), ownText('p', 'nedensel-gerekce', why[languageChoice()])];
}

/** Aynı günün öbür haberi: başlığı, varsa sebebi ve kaynağı. */
function other(event, answer) {
  const box = element('section', 'nedensel-ayni-gun');
  box.append(ownText('h3', '', eventTitle(event)), ...(event.why ? reason(event, answer) : []), links(event));
  return box;
}

/** Kutunun yerinden pencerenin yerine kırpma: içerik ezilmeden büyür. */
const clip = (from, to) => `inset(${from.top - to.top}px ${to.right - from.right}px ${to.bottom - from.bottom}px ${from.left - to.left}px round 12px)`;

function play(dialog, card, backwards) {
  const from = card?.isConnected ? card.getBoundingClientRect() : null;
  if (calm() || !from || from.bottom < 0 || from.top > innerHeight) return null;
  const heading = dialog.querySelector('h2');
  const small = card.querySelector('h3 button');
  const [to, big, start] = [dialog.getBoundingClientRect(), heading.getBoundingClientRect(), small.getBoundingClientRect()];
  const scale = fontSize(small) / fontSize(heading);
  const options = { duration: backwards ? 300 : 420, easing: EASE, direction: backwards ? 'reverse' : 'normal', fill: 'both' };
  heading.animate([{ transform: placeOver(start, big, scale), width: `${start.width / scale}px` }, { transform: 'none', width: `${big.width}px` }], options);
  for (const part of dialog.querySelectorAll('.nedensel-olay-ust, .nedensel-olay-ic')) {
    part.animate([{ opacity: 0 }, { opacity: 0, offset: 0.45 }, { opacity: 1 }], { ...options, easing: 'linear' });
  }
  return dialog.animate([{ clipPath: clip(from, to) }, { clipPath: `inset(0 0 0 0 round 16px)` }], options);
}

let finishOpen = () => {};

/** Sayfa değişince açık pencere hemen kapanır: yoksa görünmeden ekranı kilitler. */
export const leaveNewsEvent = () => finishOpen();

/** `context`: {answer, layerName, shares}; `card()`: olayın listedeki kutusu (süzgeç gizlemişse yok); `closed()`: kapandı. */
export function openNewsEvent(event, { answer, layerName, shares, card, closed }) {
  const dialog = $('nedensel-olay');
  const top = element('div', 'nedensel-olay-ust');
  const shut = element('button', 'nedensel-kapat', '×');
  shut.type = 'button';
  shut.setAttribute('aria-label', 'Kapat');
  top.append(sign(event.layer), layerName, ownText('span', 'nedensel-soluk', rangeText('full', event.from ?? event.day, event.until ?? event.day)),
    ...(event.sites ? [span('nedensel-soluk', `${event.sites} sitede`)] : []), shut);
  const body = element('div', 'nedensel-olay-ic');
  body.append(...reason(event, answer), shares, after(answer, event), links(event), ...(event.more ?? []).map((row) => other(row, answer)));
  const heading = ownText('h2', '', eventTitle(event));
  heading.id = 'nedensel-olay-adi';
  dialog.setAttribute('aria-labelledby', heading.id);
  dialog.replaceChildren(top, heading, body);
  dialog.showModal();
  const source = card();
  if (source) source.style.visibility = 'hidden';
  play(dialog, source, false);

  const finish = () => {
    if (finishOpen !== finish) return; // bu arada sayfa değişti
    finishOpen = () => {};
    if (source) source.style.visibility = '';
    dialog.getAnimations({ subtree: true }).forEach((animation) => animation.cancel());
    dialog.classList.remove('kapaniyor');
    dialog.close();
    closed();
  };
  finishOpen = finish;
  const close = () => {
    if (dialog.classList.contains('kapaniyor')) return;
    dialog.classList.add('kapaniyor');
    const motion = play(dialog, card(), true);
    if (motion) motion.finished.then(finish, finish); else finish();
  };
  shut.addEventListener('click', close);
  dialog.oncancel = (cancel) => { cancel.preventDefault(); close(); };
  dialog.onclick = ({ target }) => { if (target === dialog) close(); }; // perdeye basınca
}
