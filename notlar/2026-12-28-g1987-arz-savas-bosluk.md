# G-1987, G-1988 · Emtia arzı ve savaş haberleri, GDELT'in olmayan günleri

G-1986 yalnız kurum adı ya da işi geçen başlığı alıyordu. Kurum anmayan iki açık ölçüldü:

- Olaylar listesinin emtiayı etkileyen 82 büyük olayından 72'si beş yıllık pakette var. Kaçanların çoğu fiyatı görünür oynatmayan savaş haberi.
- 30 orta boy arz haberinden (maden, boru hattı, liman, ihracat yasağı) en çok 18'i pakette var.

G-1987: `institution_names`e iki konu eklendi: `emtia_arzi` (mal ve kesinti sözü birlikte, günde 60 başlık) ve `savas` (günde 40). Tek tek yer ya da
olay adı yazılmadı, her yıl yinelenen türler yazıldı. Kurallar yazıldıktan sonra seçilen ve bakılmamış 20 arz olayında: paket 11, yeni konular 19
(kaçan: Alberta orman yangınları, Mayıs 2023). 30 olaylık ilk listede 28; o liste kurallar yazılırken biliniyordu.

G-1988: GDELT 15.06–01.07.2025 arasını ve 10.11.2022 22:00 – 11.11.2022 18:00 UTC arasını hiçbir dosyasında yayımlamamış (GKG ve olay dosyaları da 404).
O günlere Wikipedia'nın günlük olayları ayrı bir dosyaya yazılır (`bosluk-wikipedia.json.gz`, CC BY-SA 4.0). Sonraki eksik günler 14 gün beklendikten
sonra aynı yolla dolar.

## Karar: boşluk Wikipedia ile, Common Crawl ile değil
Common Crawl'ın haber arşivi binlerce basın başlığı verirdi, ama kullanım şartları devredilemez bir izin veriyor ve başlıkların yeniden yayımına açıkça izin
vermiyor; dalımız herkese açık. Wikipedia günde ortalama 13 olay verir (G-798 ölçümü): büyük olayları kapsar, küçükleri kapsamaz.

## Kalan
- Arz konusunda ilgisiz yerel haber (kaza, dükkân yangını) de girer; en çok yazılanlar öne geldiği için azalır, bitmez.
- Yeni konular için beş yıl bir kez daha okunmalı (`haber-kurum.yml`, `ilk`).
