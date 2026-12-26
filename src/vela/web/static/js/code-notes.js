// G-1359: hazır kodların yorum satırları sayfanın dilinde. Sadece editöre yazılan ya da gösterilen hazır kodun tam
// yorum satırı değişir; kod satırları, sunucudaki şablonlar ve kayıtlı kodlar aynı kalır.
import { languageChoice } from './i18n.js';

// Türkçe yorum (baştaki "# " olmadan) → [English, Deutsch]. tests/test_kod_yorumlari.py eksik satır bırakmaz.
export const NOTES = {
  // vela/strategies/templates.py
  'Hazır strateji: ortalama kesişimi (altın kesişim / ölüm kesişimi).': ['Ready strategy: moving average crossover (golden cross / death cross).', 'Fertige Strategie: Kreuzung der Durchschnitte (Golden Cross / Death Cross).'],
  'Kısa ortalama uzun ortalamanın üstündeyken içeride, altına inince nakitte.': ['In the market while the short average is above the long one, in cash once it falls below.', 'Investiert, solange der kurze Durchschnitt über dem langen liegt, darunter in Bar.'],
  'Hazır strateji: RSI dönüşü (ortalamaya dönüş).': ['Ready strategy: RSI reversal (mean reversion).', 'Fertige Strategie: RSI-Umkehr (Rückkehr zum Mittelwert).'],
  'RSI aşırı satım bölgesine inince pozisyon açılır, aşırı alım bölgesine çıkınca kapanır; arada pozisyon korunur.': ['Opens when RSI drops into the oversold zone and closes when it rises into the overbought zone; held in between.', 'Öffnet, wenn der RSI in den überverkauften Bereich fällt, schließt im überkauften Bereich; dazwischen wird gehalten.'],
  'Hazır strateji: momentum 12-1 (zaman serisi momentumu).': ['Ready strategy: momentum 12-1 (time-series momentum).', 'Fertige Strategie: Momentum 12-1 (Zeitreihen-Momentum).'],
  'Son 252 işlem gününün getirisi, son 21 gün hariç tutularak ölçülür; pozitifse içeride, değilse nakitte.': ['Return over the last 252 trading days, leaving out the last 21; in the market if positive, otherwise in cash.', 'Rendite der letzten 252 Handelstage ohne die letzten 21; investiert, wenn positiv, sonst in Bar.'],
  'Hazır strateji: Bollinger kırılımı (trend başlangıcı).': ['Ready strategy: Bollinger breakout (start of a trend).', 'Fertige Strategie: Bollinger-Ausbruch (Trendbeginn).'],
  'Kapanış üst bandın üstüne çıkınca pozisyon açılır, orta bandın (ortalama) altına inince kapanır.': ['Opens when the close rises above the upper band, closes when it falls below the middle band (average).', 'Öffnet, wenn der Schlusskurs über das obere Band steigt, schließt unter dem mittleren Band (Durchschnitt).'],
  'Hazır strateji: MACD.': ['Ready strategy: MACD.', 'Fertige Strategie: MACD.'],
  'MACD çizgisi sinyal çizgisinin üstündeyken içeride, altına inince nakitte.': ['In the market while the MACD line is above the signal line, in cash once it falls below.', 'Investiert, solange die MACD-Linie über der Signallinie liegt, darunter in Bar.'],
  'Hazır strateji: üstel ortalama kesişimi.': ['Ready strategy: exponential average crossover.', 'Fertige Strategie: Kreuzung der exponentiellen Durchschnitte.'],
  'Kısa üstel ortalama uzunun üstündeyken içeride, altına inince nakitte.': ['In the market while the short exponential average is above the long one, in cash once it falls below.', 'Investiert, solange der kurze exponentielle Durchschnitt über dem langen liegt, darunter in Bar.'],
  'Hazır strateji: Supertrend takibi.': ['Ready strategy: following Supertrend.', 'Fertige Strategie: Supertrend folgen.'],
  'Kapanış Supertrend çizgisinin üstündeyken içeride, altına inince nakitte.': ['In the market while the close is above the Supertrend line, in cash once it falls below.', 'Investiert, solange der Schlusskurs über der Supertrend-Linie liegt, darunter in Bar.'],
  'Hazır strateji: ADX trend filtresi.': ['Ready strategy: ADX trend filter.', 'Fertige Strategie: ADX-Trendfilter.'],
  "ADX eşiğin üstünde (güçlü trend) ve +DI −DI'nin üstündeyse pozisyon açılır; +DI −DI'nin altına inince kapanır.": ['Opens when ADX is above the threshold (strong trend) and +DI is above −DI; closes when +DI falls below −DI.', 'Öffnet, wenn der ADX über der Schwelle liegt (starker Trend) und +DI über −DI; schließt, wenn +DI unter −DI fällt.'],
  'Hazır strateji: Parabolik SAR takibi.': ['Ready strategy: following Parabolic SAR.', 'Fertige Strategie: Parabolic SAR folgen.'],
  "Kapanış SAR'ın üstündeyken içeride, altına inince nakitte.": ['In the market while the close is above SAR, in cash once it falls below.', 'Investiert, solange der Schlusskurs über dem SAR liegt, darunter in Bar.'],
  'Hazır strateji: Bollinger dönüşü (ortalamaya dönüş).': ['Ready strategy: Bollinger reversal (mean reversion).', 'Fertige Strategie: Bollinger-Umkehr (Rückkehr zum Mittelwert).'],
  'Kapanış alt bandın altına inince pozisyon açılır, orta bandın (ortalama) üstüne çıkınca kapanır.': ['Opens when the close falls below the lower band, closes when it rises above the middle band (average).', 'Öffnet, wenn der Schlusskurs unter das untere Band fällt, schließt über dem mittleren Band (Durchschnitt).'],
  'Hazır strateji: Stokastik dönüşü (ortalamaya dönüş).': ['Ready strategy: stochastic reversal (mean reversion).', 'Fertige Strategie: Stochastik-Umkehr (Rückkehr zum Mittelwert).'],
  '%K alt eşiğin altına inince pozisyon açılır, üst eşiğin üstüne çıkınca kapanır; arada pozisyon korunur.': ['Opens when %K falls below the lower threshold, closes when it rises above the upper one; held in between.', 'Öffnet, wenn %K unter die untere Schwelle fällt, schließt über der oberen; dazwischen wird gehalten.'],
  'Hazır strateji: Donchian kırılımı (kanal kırılımı).': ['Ready strategy: Donchian breakout (channel breakout).', 'Fertige Strategie: Donchian-Ausbruch (Kanalausbruch).'],
  'Kapanış önceki 20 günün en yükseğini aşınca pozisyon açılır, önceki 10 günün en düşüğünün altına inince kapanır.': ['Opens when the close exceeds the highest of the previous 20 days, closes below the lowest of the previous 10.', 'Öffnet, wenn der Schlusskurs das Hoch der letzten 20 Tage übertrifft, schließt unter dem Tief der letzten 10.'],
  'shift(1): kanal bugünü içermez, sadece önceki günlerden hesaplanır.': ['shift(1): the channel excludes today and uses only earlier days.', 'shift(1): der Kanal enthält den heutigen Tag nicht, nur frühere Tage.'],
  'Hazır strateji: Keltner kırılımı.': ['Ready strategy: Keltner breakout.', 'Fertige Strategie: Keltner-Ausbruch.'],
  'Kapanış üst kanalın üstüne çıkınca pozisyon açılır, orta çizginin altına inince kapanır. ATR penceresi 10 gün.': ['Opens when the close rises above the upper channel, closes below the middle line. ATR window is 10 days.', 'Öffnet, wenn der Schlusskurs über den oberen Kanal steigt, schließt unter der Mittellinie. ATR-Fenster: 10 Tage.'],
  // own-code-examples.js
  'Her gün açılışta alır, aynı gün kapanışta satar': ['Buys at the open every day, sells at the close the same day', 'Kauft jeden Tag zur Eröffnung und verkauft am selben Tag zum Schluss'],
  'Dünkü kapanıştan en az yüzde kadar aşağı açılırsa açılışta alır, aynı gün kapanışta satar': ["If it opens at least `yuzde` percent below yesterday's close, buys at the open and sells at that day's close", 'Eröffnet es mindestens `yuzde` Prozent unter dem gestrigen Schluss: Kauf zur Eröffnung, Verkauf zum Tagesschluss'],
  'Yükselen trendde aşağı boşlukla açılınca alır; açılış dünkü 5 günlük ortalamanın üstüne çıkınca açılışta satar': ["Buys on a gap down in an uptrend; sells at the open once the open is above yesterday's 5-day average", 'Kauft bei Abwärtslücke im Aufwärtstrend; verkauft zur Eröffnung, sobald sie über dem 5-Tage-Schnitt von gestern liegt'],
  'Yükselen trendde her kapanışta alır, ertesi gün açılışta satar': ['In an uptrend, buys at every close and sells at the next open', 'Kauft im Aufwärtstrend zu jedem Schluss und verkauft zur nächsten Eröffnung'],
  'gun: 0 pazartesi, 1 salı, 2 çarşamba, 3 perşembe, 4 cuma': ['gun (day): 0 Monday, 1 Tuesday, 2 Wednesday, 3 Thursday, 4 Friday', 'gun (Tag): 0 Montag, 1 Dienstag, 2 Mittwoch, 3 Donnerstag, 4 Freitag'],
  'Ayın "al" gününden sonra kapanışta alır, yeni ayın "sat" gününden sonra kapanışta satar': ['Buys at the close from day "al" of the month, sells at the close from day "sat" of the new month', 'Kauft zum Schluss ab Tag „al“ des Monats, verkauft zum Schluss ab Tag „sat“ des neuen Monats'],
  'Fiyat uzun ortalamanın üstündeyken vadeliyle kaldıraçlı alış, altındayken nakit': ['Leveraged long with futures while price is above the long average, cash below it', 'Gehebelt long mit Futures über dem langen Durchschnitt, darunter Bar'],
  'Pozisyon = hedef oynaklık / son oynaklık; en çok tavan kadar kaldıraç, 20 günde bir ayarlanır': ['Position = target volatility / recent volatility; leverage capped at `tavan`, adjusted every 20 days', 'Position = Zielvolatilität / jüngste Volatilität; Hebel höchstens `tavan`, alle 20 Tage angepasst'],
  'Hep içeride; fiyat uzun ortalamanın altına inince pozisyonun bir kısmı kadar vadeli açığa satılır': ['Always invested; below the long average part of the position is hedged by shorting futures', 'Immer investiert; unter dem langen Durchschnitt wird ein Teil mit Futures-Leerverkauf abgesichert'],
  'Hep içeride; oynaklık yüksekken kaybı sınırlayan satım opsiyonu (put) alınır, vade dolunca yenilenir': ['Always invested; when volatility is high a put option limits the loss and is renewed at expiry', 'Immer investiert; bei hoher Volatilität begrenzt eine Verkaufsoption (Put) den Verlust, bei Verfall erneuert'],
  'Kayıp alttan, kazanç üstten sınırlanır; satılan alım opsiyonunun primi korumanın bir kısmını öder': ['Loss is limited below and gain above; the premium of the sold call pays part of the protection', 'Verlust nach unten, Gewinn nach oben begrenzt; die Prämie des verkauften Calls zahlt einen Teil des Schutzes'],
  'Yükselen trendde alır; gün içinde zarar kes ya da kâr al seviyesine gelince çıkar': ['Buys in an uptrend; exits during the day at the stop loss or take profit level', 'Kauft im Aufwärtstrend; steigt im Tagesverlauf am Stop-Loss oder Take-Profit aus'],
  'Son günlerin zirvesi aşılınca alır; stop fiyatla birlikte yükselir, uzaklığı ATR\'nin katıdır': ['Buys when the recent high is broken; the stop rises with the price, at a multiple of ATR', 'Kauft beim Ausbruch über das letzte Hoch; der Stop steigt mit dem Kurs, im Abstand eines ATR-Vielfachen'],
  'RSI düşükken kapanışın biraz altına alış emri bırakır; toparlanınca ya da zarar kesle çıkar': ['When RSI is low, leaves a buy order slightly below the close; exits on recovery or at the stop loss', 'Legt bei niedrigem RSI eine Kauforder etwas unter den Schlusskurs; Ausstieg bei Erholung oder am Stop-Loss'],
  'Dünkü kapanıştan aşağı açılınca alır; stop çalışmazsa aynı gün kapanışta satar': ['Buys when the open is below yesterday\'s close; sells at the same close unless the stop fires', 'Kauft, wenn unter dem gestrigen Schlusskurs eröffnet wird; verkauft zum selben Schluss, falls der Stop nicht greift'],
  'konum(giriş, çıkış) koşulları 1/0 serisine çevirir; pozisyondayken satım opsiyonu da tutulur': ['konum(entry, exit) turns the conditions into a 1/0 series; a put is also held while in the position', 'konum(Einstieg, Ausstieg) macht aus den Bedingungen eine 1/0-Reihe; in der Position wird auch ein Put gehalten'],
  // research.js, custom-indicators.js, rule_code.py
  'Fikrim: fiyat 50 günlük ortalamanın üstündeyken içeride': ['My idea: in the market while price is above its 50-day average', 'Meine Idee: investiert, solange der Kurs über dem 50-Tage-Schnitt liegt'],
  "RSI'ın son p.yumusatma gününün ortalaması": ['average of RSI over the last p.yumusatma days', 'Durchschnitt des RSI über die letzten p.yumusatma Tage'],
  'Çıkış: giriş koşulu bozulunca.': ['Exit: when the entry condition breaks.', 'Ausstieg: sobald die Einstiegsbedingung nicht mehr gilt.'],
  'Kural kurucu ile oluşturuldu (değiştirilebilir).': ['Created with the rule builder (you can edit it).', 'Mit dem Regelbaukasten erstellt (änderbar).'],
};

// Kural kurucunun koşul satırları: "# Giriş (ve): SMA 20 büyüktür …"
const RULE_WORDS = [
  [/ yukarı keser /g, ' crosses above ', ' kreuzt nach oben '], [/ aşağı keser /g, ' crosses below ', ' kreuzt nach unten '],
  [/ büyüktür /g, ' is above ', ' größer als '], [/ küçüktür /g, ' is below ', ' kleiner als '],
  [/ (\d+) mum önce/g, ' $1 candles ago', ' $1 Kerzen zurück'],
  [/haftalık/g, 'weekly', 'wöchentlich'], [/aylık/g, 'monthly', 'monatlich'],
];
const RULE_HEAD = /^(Giriş|Çıkış) \((ve|veya)\): /;

export function localCode(code, language = languageChoice()) {
  const i = language === 'en' ? 0 : language === 'de' ? 1 : -1;
  if (i < 0 || typeof code !== 'string') return code;
  return code.replace(/^([ \t]*# )(.*)$/gm, (line, lead, note) => {
    if (Object.hasOwn(NOTES, note)) return lead + NOTES[note][i];
    const head = RULE_HEAD.exec(note);
    if (!head) return line;
    const name = head[1] === 'Giriş' ? ['Entry', 'Einstieg'][i] : ['Exit', 'Ausstieg'][i];
    const join = head[2] === 've' ? ['and', 'und'][i] : ['or', 'oder'][i];
    let rest = note.slice(head[0].length);
    for (const [word, ...to] of RULE_WORDS) rest = rest.replace(word, to[i]);
    return `${lead}${name} (${join}): ${rest}`;
  });
}
