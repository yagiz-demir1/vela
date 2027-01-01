# G-1299 · Toplu testte sembolün işlem ölçüleri işlem tablosu kurulmadan hesaplansın

Toplu testin sembol satırındaki işlem ölçüleri (kâr faktörü, isabet oranı, ortalama en kötü / en iyi nokta;
`web/batch_api._trade_measures`) kayıtlı 90 sembollü isteğin %22'siydi (1,75 sn'nin 384 ms'si). Bunun dörtte üçü işlem
tablosuydu: `trade_list` tabloyu kuruyor, `add_excursions` tarihleri tablodan geri okuyup günlerin sırasını arıyordu.
Satırda tablo gösterilmez; yalnız iki ortalaması ve kâr faktörü kullanılır. Üç değişiklik:

- `ui/workshop.excursion_values`: işlemlerin en kötü ve en iyi noktası doğrudan dizilerden, tablo kurulmadan.
- `web/trade_measures.measure_summary`: özet, tablo yerine üç ayrı diziden (`trade_summary` de bunu çağırır).
- `next_open_fill` (ertesi gün açılışında işlem fiyatı; sembol başına iki kez hesaplanır): aynı günlerdeki iki düz
  seride altı seri adımı yerine diziler.

Sonuçlar bit bit aynı (eski ve yeni kod ayrı süreçlerde, 37 iş; liste öneri açıklamasında). Çağrı başına en kısa süre
(6.500 gün): işlem ölçüleri 3,4 → 1,0 ms, ertesi açılışta 4,4 → 1,2 ms; açılış fiyatı 0,29 → 0,03 ms. İstek (eski ve
yeni kod sırayla, dört çift, en kısa süre): 90 sembollü toplu test 1,67 → 1,36 sn (−%18), ertesi açılışta
1,78 → 1,35 sn (−%24). 9 sembollü toplu test ve tek test ölçüm gürültüsü içinde aynı (tek test tabloyu gösterir,
kurmaya devam eder).

## Karar: kısa yolların kuralı dar, kalan her girdi eski adımlarda
- `excursion_values` (`_plain`): işlem kapanışta ya da ertesi açılışta; düz `DataFrame` ve `Series`; kapanış, en düşük
  ve en yüksek float64; pozisyonlar boş değersiz sayı; günler fiyatlarla aynı, artan sırada ve tekrarsız tarihler.
  Kural tutmazsa tablo kurulur ve sütunları okunur: sonuç, hata ve uyarılar aynı kalır. Yarım günlük adımlar
  (`"steps"`), tekrarlı ya da karışık günler, tam sayı fiyat, maskeli sütun, alt sınıflar tablo yolundadır.
- Açılış sütunu kurala girmez: iki yol da onu aynı işlevden (`next_open_fill`) geçirir. "Tarihsiz gün yok" koşulu da
  gereksiz çıktı: artan sırada tarihsiz gün yalnız ilk gün olabilir ve tablo yolu orada aynı günü bulur.
- `next_open_fill`: iki seri de düz float64, boş değil, günleri eşit (`Index.equals`; aynı nesne olması gerekmez).

## Karar: işlem kuralları tek yerde
`trade_list`, `add_excursions` ve `excursion_values` aynı çekirdeği kullanır (`_trades`, `_untraded`, `_extremes`):
işlemin hangi gün açılıp kapandığı ve en kötü / en iyi noktanın hesabı bir kez yazılıdır. Elenen seçenek: kısa yola
kuralların kopyasını yazmak (iki kopya zamanla ayrışırdı; tekrar kod denetimi de aynı gövdeyi yakalar).

## Karar: ortalama pandas ile, sayı uyuşmazlığı tablo ile
- Ortalama `pd.Series(...).mean()` olarak kaldı: boş ölçüleri atlar ve eski sonuçla aynı bitleri verir.
- Net getiri sayısı ile işlem sayısı tutmazsa (`measure_summary`) eski yolun kendisi çalışır: dolu tabloda pandas aynı
  hatayı verir (toplu testte sembolün notunda görünür); boş tabloya uzun sütun yazmak hata vermez, boş ölçülü satır
  ekler (pozisyonların hepsi boşsa ortalama boş sayı çıkar). İkisi de testle sabit.

## Kalan
- İşlem ölçülerinde kalan sürenin en büyük parçası işlem başına net getiridir (`paid_returns`, sembol başına 0,3–0,4 ms).
- Sembol satırının kalanı (iki geçmiş testi ve metrikleri) sembol başına ~1,5 ms; portföy özeti toplu testin ~%14'ü.
  İkisi de ölçüldü, ellenmedi: her biri bir isteğin %10'undan az kazanç verir.
- Hız listesinin ayrılmış numaraları bu işle bitti; sonraki hız işi yeni numara ister.
