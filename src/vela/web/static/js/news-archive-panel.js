// Haber arşivinin kayarak açılan satırı (G-1901): olay türü, kaynak ve tarih seçenekleri, tarama sorunları (G-803). Seçenek
// düğmeleri, noktalar ve kayan satır öteki sayfalarda da kullanılır (G-1991).

import { formatMoment } from './clock.js';
import { $, element } from './dom.js';
import { ownText } from './event-parts.js';

const FEED_STATUS = { hata: 'okunamıyor', aksak: 'aksıyor', sessiz: 'sessiz', tasma: 'taşıyor' };

/** Satırın zamanı: "11.12.2026 09:15" (Ayarlar → Saat); bozuk zaman aynen yazılır. */
function newsTime(value) {
  const moment = new Date(value);
  return Number.isNaN(moment.getTime()) ? String(value ?? '') : formatMoment(moment, { dateStyle: 'short', timeStyle: 'short' });
}

export function dot(color) {
  const node = element('i', 'arsiv-nokta');
  node.style.setProperty('--renk', color);
  return node;
}

export function pressButton(pressed, onClick, ...content) {
  const button = element('button');
  button.type = 'button';
  button.setAttribute('aria-pressed', String(pressed));
  button.append(...content);
  button.addEventListener('click', onClick);
  return button;
}

/** Seçenek düğmeleri: `items` [{ code, title, n }], `color(code)` verilirse adın başında noktayla. */
export function optionList(items, { chosen, onPick, numberText, color = null, translate = true }) {
  const box = element('div', 'arsiv-secenekler');
  box.append(...items.map((item) => {
    const name = element('span', '', item.title);
    name.title = item.title;
    name.translate = translate; // kaynak adı veridir
    const button = pressButton(item.code === chosen, () => onPick(item.code === chosen ? '' : item.code),
      ...(color ? [dot(color(item.code))] : []), name, ownText('small', '', numberText(item.n)));
    button.dataset.kod = item.code;
    return button;
  }));
  return box;
}

function dateInput(id, name, value) {
  const input = element('input');
  Object.assign(input, { type: 'date', id, value });
  input.setAttribute('aria-label', name);
  return input;
}

const TYPING = '1900'; // yıl yazılırken alan 0002, 0020, 0202 yıllarını da bildirir

/** `presets` [[ad, başlangıç]]; bitiş boşsa bugüne kadar. `onPick(başlangıç, bitiş, kapat)`. */
export function datePanel({ since, until, presets, onPick }) {
  const box = element('div', 'arsiv-tarihler');
  const group = element('div', 'arsiv-haplar');
  const from = dateInput('haber-arsivi-baslangic', 'Başlangıç tarihi', since);
  const to = dateInput('haber-arsivi-bitis', 'Bitiş tarihi', until);
  const own = new Map([[from, since], [to, until]]); // elle yazılan uçlar: yazılırken geçici ters aralık öteki ucu bozmasın
  group.append(...presets.map(([name, start]) => pressButton(since === start && !until, () => onPick(start, '', true), name)));
  for (const [input, other] of [[from, to], [to, from]]) {
    input.addEventListener('change', () => {
      if (input.value && input.value < TYPING) return;
      own.set(input, input.value);
      other.value = own.get(other);
      if (from.value && to.value && from.value > to.value) other.value = input.value; // ters aralık: öteki uç buna uyar
      group.querySelectorAll('button').forEach((button, i) => button.setAttribute('aria-pressed', String(!to.value && from.value === presets[i][1])));
      onPick(from.value, to.value, false);
    });
  }
  box.append(group, element('span', 'arsiv-ayrac'), from, '–', to);
  return box;
}

function feedItem(feed) {
  const item = element('div');
  item.dataset.durum = feed.status;
  const state = element('span', 'arsiv-uyari', FEED_STATUS[feed.status] ?? feed.status);
  if (feed.error) { // ham hata (ör. "ValueError: …") kullanıcıya bir şey söylemez; konsolda durur (G-1374)
    state.title = 'Kaynağın haber listesi son taramada okunamadı; sonraki taramada yeniden denenir.';
    console.info(`Haber kaynağı ${feed.code}: ${feed.error}`);
  }
  const [bad, total] = String(feed.detail || '').split('/');
  const detail = feed.status === 'aksak' && total ? `${bad}/${total} okuma hatalı`
    : feed.status === 'tasma' && total ? `${bad}/${total} okumada liste tümüyle yenilendi`
      : feed.since ? `${newsTime(feed.since)} tarihinden beri` : '';
  item.append(element('b', '', feed.title || feed.code), // "(İngilizce)" gibi ekler sözlükte
    state, element('span', '', detail));
  return item;
}

function gapItem(gap) {
  const item = element('div');
  item.append(ownText('b', '', `${newsTime(gap.start_utc)} – ${gap.end_utc ? newsTime(gap.end_utc) : '…'}`),
    element('span', 'arsiv-uyari', 'kayıt eksik'), element('span', '', gap.note)); // G-1388: bilinen kesintinin notu sözlükte
  return item;
}

export function problemList({ feeds, gaps }) {
  const box = element('div', 'arsiv-sorunlar');
  box.append(...feeds.map(feedItem), ...gaps.map(gapItem));
  return box;
}

/** `section` sayfasının kayan satırını (`<section>-panel`) `content` ile açar, null ile kapatır; `name` hangi düğmenin açtığıdır. */
export function showPanel(section, name, content) {
  for (const button of document.querySelectorAll(`#${section} [data-panel]`)) {
    button.setAttribute('aria-expanded', String(button.dataset.panel === name));
  }
  const panel = $(`${section}-panel`);
  panel.classList.toggle('acik', Boolean(content));
  if (!content) return; // içerik kapanırken görünür kalsın
  const inside = element('div', 'arsiv-ic');
  inside.append(content);
  panel.firstElementChild.replaceChildren(inside);
}
