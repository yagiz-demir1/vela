# G-2265, G-2266 · Finansal oranlar saatlik grafikte de dolu

Saatlik grafikte F/K "bu sembolde veri yok" diyordu. Neden: piyasa değeri düzeltilmemiş (ham) kapanıştan kurulur, saatlik
mumlarda bu sütun yok. Piyasa değeri isteyen altı oran her hissede boştu: `fk`, `pddd`, `fd_favok`, `fcf_verim`, `peg`, `altman_z`.

- **G-2265:** ham kapanış ve dönem sonu fiyatı günlük tablodan, oranın fiyatı mumun kendi kapanışından gelir. Kendi
  göstergelerinde `g.fk()` da saatlikte çalışır. Oran istenmedikçe saatlik grafik günlük veriyi ve bilançoyu okumaz.
- **G-2266:** geçmiş yüzdeliği (`fk_yuzdelik`…) saatlikte 2 yıllık geçmişle hesaplanıyordu, günlükten farklı çıkardı. Artık günlük
  mumların 10 yıllık geçmişinden gelir.

Gerçek veri (01.01.2027, Yahoo ve gece paketi), son mumda saatlik = günlük: AAPL 37,12, SAP.DE 28,06, 7203.T 9,91.

## Karar: saatlik mum kendi gününün kapanışını ve kurunu görmez
Yüzdelik önceki günün değeridir. Tablosu başka para biriminde olan şirkette önceki günün kuru kullanılır; bu yüzden SHEL.L
saatlikte 8,71, günlükte 8,69.

## Kalan
Kendi gösterge kodunda `g.fk_yuzdelik()` saatlikte hâlâ yalnız saatlik geçmişle (yaklaşık 2 yıl) hesaplanır.
