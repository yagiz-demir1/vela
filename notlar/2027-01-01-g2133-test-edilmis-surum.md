# G-2133 · Sürüm yalnız test edilmiş içerikten çıkar

Sürüm işi ile "Testler" aynı anda, birbirinden habersiz çalışıyordu: testler düşse de sürüm yayımlanırdı. Artık
`.github/kontrol/test_edilmis.py` iki yerde bakar: derlemeden önce (içerik hiç denenmemişse ya da testleri düşmüşse hemen durur)
ve yayımlamadan hemen önce (testlerin bitmesini en çok 30 dakika bekler). Sürüme `paketler.txt` eklendi: programın içindeki
kütüphanelerin tam sürümleri.

## Karar: commit değil dosya içeriği karşılaştırılır
Birleştirme yeni commit yapar; dosyalar (git tree) önerideki yeşil çalışmayla aynıysa sonuç geçerlidir. `[skip ci]` ile birleşen
işlerden sonra sürüm elle başlatılacaksa önce ana dalda Testler çalıştırılmalı: betik bunu hata metninde söyler.

Yarıda kalan (iptal edilmiş) çalışma sonuç sayılmaz; düşmüş eski bir çalışma görülürse yeni başlayan çalışma iki dakika beklenir.
Durmuş sürüm işini yeniden çalıştırma: eski kodu en yeni sürüm diye yayımlar. `main` dalında yeni çalışma başlat.
