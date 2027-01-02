# G-2189 · Göstergelerin son değer çizgisi kapalı gelir

Grafik ayarları → "Göstergelerin son değer çizgisi" artık varsayılan olarak kapalıdır. Fiyat eksenindeki değer etiketleri ve
fiyatın kendi çizgisi değişmez.

## Karar: eski kayıttaki `lastLines` okunmaz
Önceki sürüm, kullanıcı renk ya da para birimi değiştirince bütün ayarları, yani `lastLines: true` değerini de yazıyordu. Bu
değer bilinçli seçimden ayırt edilemez ve çizgiler açık kalırdı. Seçim yeni `lastLinesChosen` alanında saklanır. Bedeli: 0.1'de
çizgiyi kapatıp yeniden açmış biri bir kez daha açar.
