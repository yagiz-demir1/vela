// Uzun Vade → Sepet: beklenen oynaklık, risk payı ve birlikte hareket (G-2317). Hesap sunucuda (`engine/long_term.py`).
import { fetchBasketRisk } from './api.js';
import { basketCurrency } from './basket-money.js';
import { $, bigFigure, element, setBoxStatus } from './dom.js';
import { decimal, isoDay, percent } from './format.js';
import { paintCorrelation } from './strategy-portfolio.js';

const WAIT_MS = 500; // pay yazılırken her tuşta hesaplanmasın
let timer = null;
let asked = 0;
let shownCurrency = null;
let shares = new Map(); // sembol → {pay, risk}; tablo yeniden çizilince kaybolmasın

/** Varlığın "Para ve risk" ve "Risk payı" hücreleri; hesap gelince `fill` doldurur. */
export function riskCells() {
  const bars = element('td', 'sepet-cubuklar');
  const cell = element('td', 'sepet-risk-payi');
  return [bars, cell];
}

function bar(value, kind) {
  const track = element('span', `sepet-cubuk ${kind}`);
  const fill = element('i');
  fill.style.width = `${Math.min(100, Math.max(0, value * 100))}%`;
  track.append(fill);
  return track;
}

export function fillRisk() {
  for (const row of $('sepet-tablosu').tBodies[0].rows) {
    const found = shares.get(row.dataset.sembol);
    row.querySelector('.sepet-cubuklar').replaceChildren(...(found ? [bar(found.pay, 'para'), bar(found.risk, 'risk')] : []));
    row.querySelector('.sepet-risk-payi').textContent = found ? percent(found.risk) : '';
  }
}

/** Ekrandaki sayılar başka sepetin ya da para biriminin olunca: yenisi gelene kadar görünmez. */
export function clearRisk() {
  shares = new Map();
  fillRisk();
  for (const id of ['sepet-risk-ozeti', 'sepet-birlikte']) $(id).hidden = true;
}

function renderTogether(rows, matrix, nameOf) {
  const head = element('tr');
  const label = (row, tag) => {
    const cell = element('th', tag, row.sembol.replace(/\.[A-Z]+$/, ''));
    cell.title = nameOf(row.sembol);
    cell.translate = false;
    return cell;
  };
  head.append(element('th'), ...rows.map((row) => label(row, '')));
  const top = element('thead');
  top.append(head);
  const body = element('tbody');
  body.append(...rows.map((row, i) => {
    const line = element('tr');
    line.append(label(row, 'sol'), ...matrix[i].map((value, j) => {
      const cell = element('td', '', i === j ? '–' : decimal(value));
      if (i !== j) paintCorrelation(cell, value);
      return cell;
    }));
    return line;
  }));
  $('sepet-birlikte-tablosu').replaceChildren(top, body);
  $('sepet-birlikte').hidden = rows.length < 2;
}

function render(answer, nameOf) {
  const { risk } = answer;
  if (!risk) {
    clearRisk();
    setBoxStatus('sepet-risk-durum', `Risk payı için ortak geçmiş kısa: en az 52 hafta gerekir. ${answer.en_genc.sembol} ${isoDay(answer.en_genc.gun)} gününde başlıyor.`);
    return;
  }
  setBoxStatus('sepet-risk-durum', '');
  shares = new Map(risk.varliklar.map((row) => [row.sembol, row]));
  fillRisk();
  const largest = risk.varliklar.reduce((best, row) => (row.risk > best.risk ? row : best));
  const name = element('small', '', nameOf(largest.sembol));
  $('sepet-risk-ozeti').replaceChildren(
    bigFigure('Beklenen oynaklık', percent(risk.oynaklik), ['yıllık'], ['Kabaca üç yıldan ikisinde getiri, ortalamanın bu kadar altı ile üstü arasında kalır. Son üç yıldan hesaplanır; gelecekte farklı olabilir.']),
    bigFigure('En büyük risk kaynağı', percent(largest.risk), [name, `payı ${percent(largest.pay)}`]),
    bigFigure('Ölçülen dönem', `${risk.hafta} hafta`, [`${isoDay(risk.ilk)} – ${isoDay(answer.son)}`]),
  );
  $('sepet-risk-ozeti').hidden = false;
  renderTogether(risk.varliklar, risk.birlikte, nameOf);
}

/** Sepet değişince: payları tamam olan sepetin riski yeniden hesaplanır; değilse eski sayılar kalkar. */
export function refreshRisk(basket, nameOf) {
  clearTimeout(timer);
  asked += 1;
  const mine = asked;
  if (!basket) {
    clearRisk();
    setBoxStatus('sepet-risk-durum', '');
    return;
  }
  if (shownCurrency !== basketCurrency()) clearRisk();
  shownCurrency = basketCurrency();
  timer = setTimeout(async () => {
    setBoxStatus('sepet-risk-durum', 'Risk hesaplanıyor…', 'calisiyor');
    try {
      const answer = await fetchBasketRisk({ ...basket, para: basketCurrency() });
      if (mine === asked) render(answer, nameOf);
    } catch (error) {
      if (mine !== asked) return;
      clearRisk();
      setBoxStatus('sepet-risk-durum', error.message, 'hata');
    }
  }, WAIT_MS);
}
