# G-2122 · Yeni makro dönem, ilk indirildiği günden önce bilinmiş sayılmaz

G-2121 geçmişi resmî günlerle düzeltti; gelecekteki gecikmeleri (ör. ABD'de hükûmet kapanması) hiçbir tahmin bilemez.
Artık dosyaya yeni eklenen dönemin yayın günü = en geç olanı: kuralın verdiği gün ya da ilk indirildiği gün. Yazılan gün sonraki
indirmelerde öne çekilmez. Resmî günü `yayin_gunleri.csv`'ye eklenen dönem o günü kullanır. Serinin ilk dosyasında indirme
günü kullanılmaz (geçmişin hepsi bugüne yazılırdı).

Bedel: iş akışı haftada bir çalıştığı için yeni ayın değeri gerçek açıklamadan birkaç gün sonra görünür.

## Karar: ilk açıklanan DEĞER dondurulmadı (plandan fark)
Planda "ilk değer sonraki indirmede değişmez" de vardı. Endeks serilerinde yanlış sonuç verir: kurum baz yılını değiştirince
(2015=100 → yeni baz) eski aylar eski ölçekte kalır, yeni aylar yeni ölçekte; yıllık enflasyon anlamsızlaşır. Düzeltmesiz değer
isteniyorsa ayrı sütun ya da ilk değerleri saklayan kaynak gerekir; ayrı karar.
