# G-1783 · Entegrasyon: bağlı yapay zekâ programı büyük görünür

Ayarlar → Entegrasyon bütün programları hemen gösterir; "Yapay zekânı bağla" ve "Başka yapay zeka ekle" ara düğmeleri kalktı.
Bağlı programlar büyük satırda ve üstte durur; hiçbiri bağlı değilse bütün satırlar aynı büyüklüktedir. Kurulu olmayan programda
"İndir" programın resmî kurulum sayfasını açar.

## Karar: büyüklük programa değil bağlantıya bağlı
Claude Code'u sabit büyük göstermek elendi. "Başka bir program" yalnız bağlantıyı gerçekten kullandıysa büyür: metni göstermek
tek başına bağlandığı anlamına gelmez. Adresi eskiyen kayıt da büyük kalır (yeşil noktasız), çünkü "Yeniden bağla" bekler.
