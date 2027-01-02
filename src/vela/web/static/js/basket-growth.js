// Uzun Vade → Sepet: sepetin büyümesi (G-2327). 10.000 bir kez yatırılır; hesap Geçmiş sayfasınınkiyle aynıdır
// (`/api/baskets/history`), aylık para yoktur. Kaydedilmemiş paylarla da çizilir.
import { fetchBasketHistory } from './api.js';
import { basketCurrency, money, savedChoices } from './basket-money.js';
import { $, bigFigure, element, setBoxStatus, tipMark } from './dom.js';
import { linesChart } from './equity-chart.js';
import { isoDay, percent } from './format.js';

const WAIT_MS = 500; // pay yazılırken her tuşta hesaplanmasın
const START = 10000;
export const HISTORY_KEY = 'vela.uzun.gecmis';
const HINDSIGHT = 'Bugün büyük olduğu bilinen hisseyi geçmişte denemek sonucu olduğundan iyi gösterir: o gün hangi hissenin kazanacağı belli değildi.';
const FITTED = 'Paylar bu geçmişe bakılarak seçildi, aynı geçmişte iyi görünmesi beklenir. Adil karşılaştırma Sepet sayfasında Hesapla bölümündedir.';

const state = { computed: null, timer: null, asked: 0, key: undefined, answer: null, chart: null };

export const seconds = (days) => days.map((day) => Date.parse(`${day}T00:00:00Z`) / 1000);

/** Hesabın dönemi ve sınırları; `symbols`: sembol → bilgisi (Map); `computed`: paylar Hesapla'dan geldiyse {yontem, gun}. */
export function periodNotes(answer, symbols, computed) {
  const notes = [`${isoDay(answer.ilk)} – ${isoDay(answer.son)}`, 'temettüler dahil', 'vergi hesaba katılmadı'].map((text) => element('span', '', text));
  const youngest = symbols.get(answer.en_genc.sembol)?.name ?? answer.en_genc.sembol;
  if (answer.en_genc.gun === answer.ilk) notes.push(element('span', '', `en genç varlık: ${youngest}`));
  if (answer.bitti) notes.push(element('span', 'uyari', `${answer.bitti} artık işlem görmüyor: hesap onun son gününde bitiyor`));
  if (answer.varliklar.some((row) => symbols.get(row.sembol)?.asset_class === 'hisse')) {
    const warning = element('span', 'uyari', 'Hisseler bugün bilinerek seçildi');
    warning.append(tipMark(HINDSIGHT));
    notes.push(warning);
  }
  if (computed) {
    const fitted = element('span', 'uyari', `Paylar ${isoDay(computed.gun)} gününe kadarki fiyatlarla hesaplandı`);
    fitted.append(tipMark(FITTED));
    notes.push(fitted);
  }
  return notes;
}

function clear() {
  state.answer = null;
  state.chart?.remove();
  state.chart = null;
  $('sepet-buyume-rakamlar').replaceChildren();
  $('sepet-buyume-not').replaceChildren();
}

function render(answer, symbols) {
  clear();
  state.answer = answer;
  const { sepet } = answer.ozet;
  const asMoney = (value) => money(value, answer.para);
  const value = bigFigure(`${asMoney(START)} ile başlasaydın`, asMoney(sepet.final), []);
  $('sepet-buyume-rakamlar').replaceChildren(value,
    bigFigure('Sepetin getirisi', sepet.time_weighted === null ? '–' : percent(sepet.time_weighted, true), [sepet.time_weighted === null ? 'bir yıldan kısa: yıllık yazılmaz' : 'yıllık']),
    bigFigure('En büyük düşüş', percent(sepet.max_drawdown), ['zirveden dibe']));
  $('sepet-buyume-not').replaceChildren(...periodNotes(answer, symbols, state.computed));
  const times = seconds(answer.gunler);
  const points = times.map((time, i) => ({ time, value: answer.degerler.sepet[i] }));
  state.chart = linesChart($('sepet-buyume-grafik'), [{ points, color: '--yukari', width: 2, area: true }], { format: asMoney, clear: true });
  // imleç grafikteyken büyük sayı o günün değeridir
  const day = value.appendChild(element('small', '', isoDay(answer.son)));
  const byTime = new Map(times.map((time, i) => [time, i]));
  state.chart.subscribeCrosshairMove(({ time }) => {
    const at = byTime.get(time) ?? times.length - 1;
    value.querySelector('strong').textContent = asMoney(points[at].value);
    day.textContent = isoDay(answer.gunler[at]);
  });
}

/** Sepet, para birimi ya da dengeleme değişince yeniden hesaplanır; payları tamam değilse (`null`) eski eğri kalkar. */
export function refreshGrowth(basket, symbols) {
  const { dengeleme = 'ceyrek' } = savedChoices(HISTORY_KEY);
  const request = basket && { ...basket, para: basketCurrency(), baslangic: START, aylik: 0, dengeleme, bas: null };
  const key = basket && `${new Date().toDateString()} ${JSON.stringify(request)}`; // ertesi gün yeni kapanış gelir
  if (key === state.key) return; // yalnız ad değişti
  state.key = key;
  state.computed = basket?.hesap ?? null;
  clearTimeout(state.timer);
  state.asked += 1;
  const mine = state.asked;
  clear();
  setBoxStatus('sepet-buyume-durum', basket ? 'Hesaplanıyor…' : 'Payların toplamı %100 olunca sepetin büyümesi burada görünür.', basket ? 'calisiyor' : 'bos');
  if (!basket) return;
  state.timer = setTimeout(async () => {
    try {
      const answer = await fetchBasketHistory(request);
      if (mine !== state.asked) return;
      setBoxStatus('sepet-buyume-durum', '');
      render(answer, symbols());
    } catch (error) {
      if (mine !== state.asked) return;
      state.key = undefined; // aynı sepet yeniden denenebilsin
      setBoxStatus('sepet-buyume-durum', error.message, 'hata');
    }
  }, WAIT_MS);
}

/** Sembol listesi hesaptan sonra geldiyse adlar ve hisse uyarısı yazılır. */
export function growthSymbolsArrived(symbols) {
  if (state.answer) $('sepet-buyume-not').replaceChildren(...periodNotes(state.answer, symbols, state.computed));
}
