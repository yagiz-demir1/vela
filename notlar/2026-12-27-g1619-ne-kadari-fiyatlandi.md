# G-1619: Nedensellik, ne kadarı fiyatlandı

Yeni bölüm: "<hisse> neye bağlı?" Bağlı olduğu veriler düğme olarak çıkar (petrol, gaz, bakır, altın, demir cevheri, 10 ya da 2 yıllık faiz,
kendi kuru, Türkiye'de TCMB faizi). Seçilen verinin son 1, 3, 6 ay ve 1 yıldaki değişiminin ne kadarı hisseye yansımış, grafikle görünür.
"Kendin dene" kaydırıcısı ölçülen bağı başka büyüklükte gösterir. Hisse ve sektör seçimi Etkiler bölümüyle ortaktır.

## Kararlar

- **Yalnız ölçülen bağ seçenektir.** Haftalık, son beş yıl, borsanın etkisi çıkarılmış; sınır |t| > 3. Gerçek hisselerin kalan hareketi
  kaydırılıp veriden koparılınca hisselerin %2–5'inde en az bir yanlış bağ çıkıyor; 2,6 sınırıyla %8–12 idi (hedef en çok %5).
- **Tutarlı / değişken:** önceki iki beş yılın ikisinde de ölçülüyor, aynı yönde ve |t| > 1,65 ise tutarlı.
- **Sektöründen:** hissenin kendi bağı ölçülemiyorsa sektörününki, hissenin sektörü izleme payı (> 0,3) kadar alınır.
- **Logaritmik ölçek:** haftalık yüzdeler toplanınca çok oynayan veri (doğal gaz) yerinde saysa da artmış görünüyordu.
- **"Ayırt edilemiyor" bir sonuçtur:** beklenen etki hissenin olağan oynamasından (%80 aralık) küçükse ya da hissenin kendisi olağandan
  çok oynamamışsa "yansıdı" denmez.
- **Geciken veri:** süre, verinin son haftasında biter ve o hafta yazılır; yoksa gecikme "değişmedi" diye okunurdu.
- **Sert hafta** (%60'tan çok) bağı ölçerken sayılmaz, gerçekleşen harekette kalır.
- Tokyo'da ABD kapanışı ertesi güne yazılır (Etkiler'deki gibi).
- **Ayrılmış dönem okunur:** ekran geçmişi açıklar, kural sınamaz (karar 26.12.2026). Yapay zekâ bağlantısı bu yolu kullanmaz.

## Gerçek veriyle deneme (300 hisse; ABD, Türkiye, Almanya, İngiltere)

En az bir bağ %58 (kendi bağı %35), tutarlı bağ %19. Beklenen yönler çıktı: Exxon petrol +, havayolları petrol −, emlak faiz −, bankalar faiz +,
Newmont altın +. NVIDIA, Apple, Ereğli'de bağ yok. Altı aylık sonuç bağların %80'inde "Ayırt edilemiyor", %20'sinde "Başka nedenler baskın":
tek hissenin oynaması veriden gelen paydan çok büyük.

## Yapılmadı

Beklenti fiyatları (vadeli petrol, bakır, kısa faiz) ayrı iş, G-1793.

Testler: `tests/test_linked.py`, `tests/tarayici/test_nedensellik_fiyat.py`.
