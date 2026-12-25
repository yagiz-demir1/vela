# G-1580, G-1581, G-1582 · Altıncı gösterge paketi: 25 gösterge ve osilatör

Seçim ölçütü: yaygın kullanılan, Velmast'ta olmayan ve eldekinin kopyası olmayan. 155 göstergeye 25 eklendi (180);
hepsi `indicators/yapi.py`'de, grafikte, taramada, kural kurucuda, alarmda ve strateji kodunda kullanılır.

- **G-1580 Fiyat yapısı:** IBS, önceki dönem seviyeleri, adil değer boşluğu (FVG), piyasa yapısı (BOS/CHoCH), TD sayımı, ayı mum
  formasyonları, Heikin Ashi.
- **G-1581 Trend ve momentum:** Clenow, R², 12-1 momentum, Minervini trend şablonu, Super Smoother, Chande Kroll, QQE,
  Laguerre RSI, DPO, BOP.
- **G-1582 Oynaklık, hacim, mevsim:** Williams VIX Fix, oynaklık yüzdeliği, kayan Sharpe, mevsimsellik, PVO, NVI, PVI,
  yükseliş/düşüş hacmi.

Doğrulama: BOP, R², DPO (TA-Lib) ve PVO, QQE, Chande Kroll, Heikin Ashi (pandas-ta) yuvarlama düzeyinde aynı; Super Smoother
200'de 0,001 farklı (pandas-ta π ve √2'yi yuvarlar). Ötekiler elle bulunan örnekle ya da düz yazılmış hesapla testte.
26 yıllık günlük veride her biri 1–24 ms.

## Karar: yaygın çizimden bilerek ayrılanlar
- DPO geriye kaydırılmaz; tepe ve dip (piyasa yapısı) onaylandığı mumdan itibaren kullanılır. Yoksa test geleceğe bakardı.
- FVG, fiyat boşluğun **tamamını** geçince kapanır; o zaman daha eski açık boşluk görünür.
- TD sayımı yalnız 1–9 kurulumudur; 13'lük ikinci sayım yok.
- Trend şablonu 7 koşuldur; sekizincisi (göreli güç sırası) bütün piyasayı ister.
- Mevsimsellik aynı aydan en az 5 geçmiş yıl ister ve bu yılın ayını katmaz. Kapanışa bakar ama fiyat kaynağı seçilemez.
- Kayan Sharpe'tan faiz düşülmez.
- Heikin Ashi değerleri işlem fiyatı değildir; yalnız koşulda kullanılır.

## Elenenler
- Relative Vigor (`rvi`), UT Bot (`atr_stop`), Guppy (`ema_serit`), Parkinson ve Garman-Klass (`yang_zhang`): eldekinin aynısı ya da çok yakını.
- ZigZag ve Nadaraya-Watson zarfı: geçmiş değerleri sonradan değişir.
