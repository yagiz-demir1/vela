# G-2180, G-2181 · Son değer çizgisi kapanır, hacim profili sağa yaslanır

- G-2180: Grafik ayarları → "Göstergelerin son değer çizgisi". Kapalıyken göstergenin son değerinden geçen yatay noktalı
  çizgi çizilmez; değer fiyat ekseninde yazmaya devam eder. Bütün göstergelere uygulanır, fiyatın kendi çizgisine değil.
- G-2181: Hacim profili seçilince çıkan çubukta sola / sağa yasla düğmeleri. Seçim çizimle saklanır (`side`), yeni profil
  son seçilen kenarla başlar. Çapalı profilde sağ kenar son mumdur.

## Karar: varsayılanlar değişmez
Çizgi açık, profil sola yaslı gelir; eski çizimlerde `side` yoktur ve sol sayılır. Sol kenar dosyaya yazılmaz: `side`
alanını tanımayan eski sürüm, kullanılmadıkça çizimi reddetmez.
