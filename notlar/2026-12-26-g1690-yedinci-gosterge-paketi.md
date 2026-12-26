# G-1690, G-1691, G-1692 · Yedinci gösterge paketi: 25 gösterge

Seçim ölçütü: en yaygın kullanılan, Velmast'ta karşılığı olmayan ve eldekinin kopyası olmayan. Hepsi
`indicators/seviyeler.py`'de; grafikte, taramada, alarmda, strateji kodunda ve "Kendi koşulların"da kullanılır.

- **G-1690 Fiyat seviyeleri:** RSI ve MACD uyumsuzluğu (olağan ve gizli), hacim profili seviyeleri (POC, değer alanı), VWAP
  bantları, Fibonacci, Camarilla, CPR, likidite avı, emir bloğu, açılış boşluğu, dar ve iç mum (NR7).
- **G-1691 Trend, momentum, süzgeç:** HalfTrend, KDJ, VIDYA, MAMA/FAMA, Elder Impulse, ortalamaya uzaklık, üst üste mum
  sayısı, ortalama işlem tutarı, takvim (haftanın günü, ay, ayın kaçıncı işlem günü, kalan gün).
- **G-1692 Piyasanın geneli:** VIX vade yapısı (VIX / VIX3M), MOVE, kredi iştahı (HYG/IEF), bakır/altın, dolar endeksi.

Doğrulama: MAMA (TA-Lib), KDJ, Camarilla ve VWAP'ın orta çizgisi (pandas-ta) yuvarlama düzeyinde aynı. VIDYA ve VWAP bant
genişliğinde pandas-ta başka bir tanım kullanır; ikisi testte düz yazılmış hesapla karşılaştırılır, ötekiler de öyle ya da
elle bulunan örnekle. 26 yıllık günlük veride her biri en çok 140 ms.

Yan düzeltme: adında parantez olan gösterge ("Emir bloğu (order block) (5)") İngilizce ve Almancada grafikte Türkçe kalıyordu;
ad ve ayarlar artık ayrı metin parçası.

## Karar: geleceğe bakmamak için
- Tepe ve dip, onaylandığı mumdan itibaren kullanılır (uyumsuzluk, Fibonacci, likidite avı, emir bloğu). İşaret bu yüzden
  dipten `pivot` mum sonra gelir; grafiklerde yaygın olan geriye çizim yoktur.
- MOVE, vadeli bakır ve altın, dolar endeksi New York borsasından sonra kapanır: ABD hissesinde de bir önceki günün değeri
  okunur (`aligned_close(late=True)`). HYG ve IEF borsayla birlikte kapanır, aynı günün değeri kullanılır.
- Takvimde ayda kalan gün hafta içi gün sayısıdır; tatiller bilinmediği için sayılmaz. Verinin ilk ayında işlem günü sırası boştur.

## Karar: oranlar kendi ortalamasına göre
HYG/IEF oranının seviyesi fonların temettü düzeltmesiyle geçmişe dönük kayar; ortalamasına uzaklığı kaymaz. Bakır/altın da öyle.

## Elenenler
- Accelerator (Awesome'ın farkı), Woodie ve Fibonacci pivotları (klasik pivotun çok yakını), regresyon eğimi (`clenow`),
  52 hafta zirvesine uzaklık (`dusus`), STARC (`keltner`), Twiggs (`cmf`).
- Geçmişi sonradan değişenler: ZigZag, geriye çizilen uyumsuzluk çizgileri.
