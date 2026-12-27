# G-1617: Nedensellik → Sebepler birlikte ve Zincir

- **Sebepler birlikte:** bir varlığın haftalık oynamasını en çok 4 sebep ne kadar açıklıyor: pay şeridi, her sebebin tek başına etkisi (%90
  aralık), dönemler arası tutarlılık, kaç sebep aynı hafta tersken ne olduğu, seçilen haftanın sebeplere bölünmesi.
- **Zincir:** 2–5 halka; her bağın aktardığı miktar, gücü ve sonuç; yanında ilk halkadan sonuca doğrudan ölçüm. Dört hazır zincir.
- `causal/together.py` (iki hesap), `web/questions_api.py`: `/api/questions/together`, `/api/questions/chain`. Ekran: `together.js`, `chain.js`,
  ortak parçalar `series.js` (seri adları, birimler, cevap kutusu; Soru sor da bunu kullanır).

## Kararlar
- **Pay:** sebepler birbirine bağlı olduğu için pay, sebebin bütün sıralamalarda getirdiği ek açıklamanın ortalamasıdır (Shapley).
  Açıklanan oran sebep sayısına göre düzeltilir: ilgisiz 2 sebep son dönemde ortalama binde 6 pay alıyor, düzeltmesiz yaklaşık %2 alırdı.
- **%90 aralık:** 8 haftalık bloklar yeniden çekilir. Az blokta çekiliş belirsizliği küçük gösteriyordu (son dönemde ilgisiz sebeplerin %14,5'i
  "belirgin" çıktı); uçlar t dağılımı kadar açıldı, %8,2'ye indi (2005–2017'de %11,5, 2018–2024'te %8,8; 300'er deneme).
- Hepsi **aynı haftanın** ölçümüdür, geçmişi açıklar; son dönem yalnız "Son dönem" seçilince okunur. Zincir hep 2018 – Kasım 2024'ü ölçer.
- Her sebebin rengi yerine bağlıdır: başka sebep çıkınca kalanların rengi değişmez.
- Riskli tahvil serisi ABD 5 yıllık faiziyle hesaplanır; bu ikisi birbirini açıklayan çift olarak ölçülmez.
- "Tahmin için kullanılmaz" cümlesi ekranda satır değil, "?" ipucundadır.

## Gerçek fiyatla
ABD emlak 2018–2024: S&P 500, 10 yıllık faiz, riskli tahvil ve dolar oynamanın dörtte üçünü açıklıyor. TCMB → banka → GYO zincirinin ilk bağı
"Kopuk": karar haftasında bankaların yönü şanstan ayırt edilemiyor.

## Testler
`tests/test_together.py`, `tests/tarayici/test_nedensellik_birlikte.py`.
