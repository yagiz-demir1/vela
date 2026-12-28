# G-2050, G-2051 · Nedensellik: endeks, emtia ve sektör aranır

Nedensellik yalnız hisse arıyordu. Artık altın, petrol, S&P 500, BIST 100 ya da bir sektör yazınca aynı Etkiler ekranı açılır.

- **G-2050 ölçüm (`causal/assets`).** 9 emtia ve 16 endeks. Emtianın 192 sert dönemi okundu, 146'sı sebep aldı (`static/emtia-sebepleri.json`,
  123'ünde haber hareketi kendisi anlatıyor). Endeks, borsasının sebeplerini kullanır; okunmuş endeks günleri G-2040'tadır.
- **G-2051 arama.** `GET /api/causality/searchable`: 92 sektör, endeksler, emtia. Sektör, haberi en çok üyesininki olan bir hisseyle sorulur;
  ekranda yalnız sektörün adı görünür.
- Endeks ve emtiada bloklar ve "Ne kadarı fiyatlandı" yoktur: ikisi de hissenin sektöre ve borsaya bağından ölçülür.

## Karar: kutunun üç çubuğu varlığa göre değişir
- Emtia: kendine özel, öteki emtia, dolar. Aynı malın öbür kontratı (Brent ile WTI) öteki emtia sayılmaz.
- ABD'nin geniş endeksleri: o gün en çok oynayan üç sektör; toplanmaz, kendi hareketleridir.
- Öteki ülkeler: dünya borsaları ve ülkeye özel. Avrupa'da ABD'nin bir önceki günü de sayılır, çünkü ABD Avrupa'dan sonra kapanır.
- Sektör endeksleri (SOX, BIST Banka): sektör ve borsa.

Paylar önceki 250 günün bağından ölçülür; günün kendisi hesaba girmez.

## Kalan
- Emtianın 26.12.2026 sonrası günleri günlük haber paketinden gelir; başlık paketin dilindedir.
- MCP araçları endeks ve emtianın olaylarını henüz okumaz.
