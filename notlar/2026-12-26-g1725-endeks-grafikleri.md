# G-1725, G-1726, G-1727, G-1728, G-1729 · Endeks sayfasına oynaklık ve genel görünüm

"Bileşenler" sekmesine eklendi (onaylanan taslağa göre):

- **G-1725 Oynaklık grafiği:** son 30 işlem gününün hareketi, yıllığa çevrilmiş; kesik çizgi 5 yılın ortalaması.
- **G-1726 Zirveden uzaklık grafiği:** kapanışın, o günden geriye 5 yılın en yüksek kapanışına uzaklığı.
- **G-1727 "1 yıl / 5 yıl" seçimi:** iki grafiğe birden uygulanır, saklanır. Üye listesi olmayan endekste de grafikler var.
- **G-1728 "Son gün" satırı:** yükselen ve düşen hisse sayısı, endeksi en çok oynatan üç hisse (puan).
- **G-1729 Kartlar:** 1 ay ve 5 yıl getirisi eklendi; bileşen sayısı ve ilk 10'un payı "Genel bilgiler" kutusuna taşındı.

Kod: `vela/data/index_stats.py`, `GET /api/index/stats`, `js/index-overview.js`.
Ölçüm (gerçek veri, DAX, 23.12.2026): 40 hissenin ağırlık × değişim toplamı %1,414, endeksin kendisi %1,410.

## Karar: zirve kayan 5 yıldan alınır
Grafiğin ilk günü zirve sayılsaydı düşüş her seferinde sıfırdan başlar, 1 ve 5 yılda aynı gün için farklı sayı çıkardı.

## Karar: katkı yalnız aynı günün verisiyle
Hisselerin çoğunun son günü endeksinkinden farklıysa puan yazılmaz; son günü farklı olan hisse sayılmaz (işlemi durmuş olabilir).
Oynaklık ölçülerinde (VIX gibi) grafik, para sepetinde (DXY) "Son gün" satırı yoktur: anlamlı değildir.

## Kalan
Katkı açıklanan son ağırlıkla hesaplanır; ağırlık günü ile son gün arasında birkaç gün fark olabilir.
