# G-1850, G-1851, G-1852, G-1853, G-1854 · Strateji atölyesi bölümlerinin yeni görünümü

Beş bölüm onaylanan taslağa göre aynı düzene geçti: ayarlar üstte iki satır, altında ince çizgi, sonuçlar tam genişlikte; büyük
rakamlar, renkli noktalar, çerçevesiz düğmeler. Açıklamalar "?" ipuçlarında. Hiçbir işlev kaldırılmadı. Nedensellik değişmedi.

- **Sonuç geçmişi (G-1850):** tür süzgeci; basılan satır yalnız özetle açılır (düğmeler, altı rakam, eğri), gerisi raporda.
- **Geriye dönük test (G-1851):** "Kendi stratejini yaz" ile "İndikatörlerle" sekmeleri, adaylar/kayıtlı/takipte sekmeleri. Sağdaki
  rapor sütunu kalktı, ortak rapor penceresi (`js/report-window.js`) kullanılır.
- **Parametre arama (G-1852):** beş büyük rakam, Sharpe haritası; haritadan hücre açılır.
- **Çapraz test (G-1853):** liste başına rakam ve nokta şeridi (her nokta bir sembol), liste sekmeleri.
- **Strateji karması (G-1854):** stratejinin rengi üstte, eğride, tabloda ve benzerlikte aynı; Stratejiler, Benzerlik, Notlar sekmeleri.

Bu arada düzelen hatalar: reddedilen "Takibe al" tabloyu yeniden çizip "Durdur"un bekleyen onayını siliyordu; rapora giden kodda mum
satırı eksikti; mum değişince "Önceki test" etiketi çıkmıyordu.

## Karar: ortak parçalar
Satır altında açılan özet `js/row-summary.js`, eğri kutusu `linesBox` (`js/report-charts.js`), büyük rakam `bigFigure` (`js/dom.js`).
Yeni atölye bölümü bunları kullanır, kendi kopyasını yazmaz. Sonucu geçersiz kılan uyarılar (geleceğe bakış, çok benzer
stratejiler) "?" ya da sekme arkasına konmaz, görünür kalır.
