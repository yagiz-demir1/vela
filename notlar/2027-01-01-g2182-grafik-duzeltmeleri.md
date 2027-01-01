# G-2182, G-2183, G-2184, G-2185, G-2186, G-2187, G-2188 · Fiyat grafiğinde yedi düzeltme

- G-2182: Fiyat ekseni elle kaydırıldıktan sonra açılan sembolde mumlar ekran dışında kalıyordu; her yüklemede otomatik
  ölçek açılır.
- G-2183: RSI, MACD gibi alt bölme göstergelerinin adı ve değeri kendi bölmesinin sol üstünde durur.
- G-2184: Tek çizgili ikinci ortalama, başka bir çizginin rengindeyse boş bir palet rengi alır.
- G-2185: Çizim çubuğu altta ortada; günün fiyat bilgisini örtmez.
- G-2186: Hacim profilinin etiketi gösterge satırına denk gelirse profilin altına geçer, grafiğin dışına taşmaz.
- G-2187: Log ölçek seçimi saklanır (`vela.logOlcek`).
- G-2188: Bölme ayırıcısı temanın kenar renginde.

## Karar: otomatik renk yalnız rengi seçilmemiş göstergeye verilir
Ayar penceresinden kaydedilen ya da "hep bu ayarlarla ekle" ile gelen renk değişmez: kullanıcının bilerek seçtiği rengi değiştirmek, aynı rengin iki kez görünmesinden kötüdür. Her göstergeyi yeniden boyama seçeneği bu yüzden elendi.

## Test altyapısı: İngilizce/Almanca sayfada erken tıklama
`sayfa.py` yalnız Türkçe "Yükleniyor…" yazısını tanıyordu; öteki dillerde sayfa kurulmadan "hazır" sayılıyor, ilk tıklama
boşa gidiyordu (`test_english_window_finds_both_names` bir kez düştü; sembol isteği 2,5 sn geciktirilince her seferinde düşer).
Yükleme ve hacim yazılarının üç dildeki hali tanınır, `test_ready_wait_knows_the_page_language` bunu korur.

`test_old_tab_does_not_leave_its_settings_to_the_next_person` GitHub'da bir kez düştü. Sayfa doğru yenileniyordu; test, yenilenen
sayfanın bütünüyle yüklenmesini bekliyordu ve bu aşırı yükte 7–15 saniye sürüyor (40 denemede ölçüldü). Artık yenilenmenin başlaması beklenir.
