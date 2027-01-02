# G-2349 · Sekizinci gösterge paketi: 12 gösterge

Resimle seçilen 12 gösterge, hepsi `indicators/donusler.py`'de; grafikte, taramada, alarmda, strateji kodunda ve "Kendi
koşulların"da kullanılır. Hepsinde AL / SAT etiketi ve şeridi vardır (varsayılan kapalı).

- **Fiyat üstünde:** AlphaTrend, PMax, ikiz OTT (TOTT), Trend Magic, SSL kanalı, Range Filter, Gauss kanalı, Coral Trend.
- **Alt panelde:** stokastik OTT (SOTT), ters Fisher RSI, RMI, Waddah Attar Explosion.

## Karar: yaygın tanımdan bilinçli farklar
- VAR ortalaması TOTT ve SOTT'ta ilk fiyattan başlar; yaygın kod sıfırdan başlatır ve uzun pencerede ilk yıllar yanlış olur.
  Birkaç yüz mum sonra iki hesap aynıdır.
- AlphaTrend hacmi olmayan sembolde (endeks, döviz) MFI yerine RSI kullanır.
- Trend Magic işareti kapanışın çizgiyi kesmesidir; renk de ona uyar.
- Waddah Attar'da yukarı ve aşağı hareket iki ayrı çıktıdır (`hist_yukari`, `hist_asagi`), ikisi de artı yazılır.
- SOTT'un 500 mumluk penceresi dolana kadar değer yoktur.
