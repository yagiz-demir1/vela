# G-1820, G-1821, G-1822, G-1823, G-1824 · Satır özeti ve büyüyen rapor penceresi

Sonuç geçmişinde satıra basınca altında yalnız özet kayarak açılır: gönderme düğmeleri solda, "Raporu aç" sağ üstte, altı
rakam, eğri, "Sil" sağ altta. Çerçeve yok, yalnız ince çizgiler. "Raporu aç" özeti büyüterek tam ekrana yakın bir rapor
penceresine çevirir; kapanınca (✕, Esc, dışına basma) aynı satıra küçülür. Parametre aramadaki "Raporu aç" da aynı
pencereyi açar. Hareket azaltma ayarı açıksa pencere hareketsiz açılır.

Raporda yeni bölümler: aylara göre getiri, en büyük beş düşüş, işlem listesi (en yeni 200). Yeni testlerde saklanır; eski
kayıtlarda bu bölümler yazılmaz. İşlem listesi sıkıştırılmış eğri kutusunda durur, liste cevaplarına ve yapay zekâ
bağlantısının özetine girmez.

Kod: `report-window.js` (hareket, içeriği bilmez), `report-content.js` (bölümler), `report-charts.js`, `report-source.js`,
`history-detail.js` (özet ve pencerenin üstü); sunucuda `research/report_parts.py`.

## Karar: rapor tek sayfadır, sekme yoktur
Bütün bölümler alt alta, aşağı kayan tek sayfada durur; sekmeli taslak elendi. Sınavlar yalnız rapordadır, satırın özetinde
yazılmaz. "Ayrıntı" düğmesi kalktı: satıra (klavyede stratejinin adına) basmak yeter. Rapor üç sayfada tek bileşendir; yeni
bir sayfa kendi raporunu yazmaz, `openReport`'u çağırır.

## Kalan
Geriye dönük test sayfasının sağdaki rapor kolonu ("⤢ Büyüt") henüz eski görünümde; atölyenin yeni yerleşimiyle birlikte bu
pencereye geçecek.
