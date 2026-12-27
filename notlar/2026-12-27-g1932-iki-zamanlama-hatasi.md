# G-1932 · Yavaş bilgisayarda kaybolan iki tıklama

Öneri testlerinde iki ayrı tarayıcı testi birer kez düştü; ikisinin de sebebi üründeki bir zamanlama hatasıydı.

- Sonuç geçmişi: listeye eklenen kayıt, ayar dosyası yeniden okunana kadar saklanmıyordu. Sayfa o arada kapanırsa son seçim
  kayboluyordu. Artık kapanırken bekleyen seçim de yazılır (`history-favorites.js`).
- Nedensellik: açılan bloktan geri dönünce grafik, genişliği değişmediği hâlde yeniden çiziliyordu. Tam o anda basılan
  nokta yenisiyle değişince tıklama boşa gidiyordu. Artık yalnız genişlik değişince çizilir (`causality.js`).
