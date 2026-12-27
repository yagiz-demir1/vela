# G-1960 · Olaylar ekranına ayrıntılı liste

İstek: "Tümü" kalsın, hemen yanına çok daha uzun bir "Detaylı" listesi gelsin; küçük ama önemli olaylar ve çok konuşulan haberler olsun, haberlerin hepsi olmasın.

## Ne yapıldı
- `static/olaylar-detay.json`: 2005–2026 arası 1.160 olay. Alanlar: `id`, `kind` ("detail"), `topic`, `date`, `title`, `text`, `sources`; varsa `markets`, `trade_day`, `sectors`.
- Olaylar → Detaylı: büyük 71 olay kalın, küçükler ince, aynı cetvelde. Konu, yıl ve sözcükle süzülür.
- `GET /api/world-events/details/effects`: her olay yalnız kendi piyasasında ölçülür.
- Ekranda piyasa adları için `event-parts.js` genişledi; rehbere iki satır eklendi.

## Kararlar
- **Seçim elle, yazılı ölçütle.** Yalnız kodla süzme denendi: önceden seçilen 101 olayın 63'ünü buldu, rastgele 100 kaydın yaklaşık 25'i listeye değerdi. Ölçüt: olayın yalnız başlangıcı ve şunlardan biri: piyasa kuralı, batış ya da şok; iktidar değişimi ya da antlaşma; yeni cephe ya da ilk kez görülen saldırı; büyük afet; günlerce dünya gündeminde kalan haber.
- **Her olayın kaynağı var:** Wikipedia'nın o günkü olay sayfası, konu sayfası ya da haber. Kaynağı bulunamayan satır listeye girmedi.
- **Beş dünya piyasası burada ölçülmez.** Küçük olayda beşinden biri şansla da çok oynar; olayın kendi piyasası yazılmışsa o ölçülür, yazılmamışsa kutu çıkmaz.
- **`trade_day`:** olay hafta sonu ya da kapanıştan sonra olduysa tepkinin ilk işlem günü. Taban o günden önceki kapanıştır.
- **`known`:** haberin duyulduğu yaklaşık saat (UTC); o saatten önce kapanan piyasada o günün kapanışı "önce"dir. Yaklaşık 120 akşam olayında elle yazıldı. Güney Kore sıkıyönetimi örneği testte.
- Tahvil getirisinin değişimi yüzde değil puan yazılır (`points`).
- Kimlikler sonradan değişmez: Nedensellik aynı listeyi okuyacak.

## Sınırlar
- `known` saatleri kaynaktan tek tek okunmadı, bilinen saate göre yazıldı; yazılmamış bir akşam olayında 1 günlük sayı haberden önceki seansı gösterebilir.
- Liste elle durur; yeni olaylar kendiliğinden eklenmez.
- Gerçek fiyatla bir kez ölçüldü: piyasası yazılan 728 olayın 193'ünde (%27) hareket olağan dışı. Rastgele günlerde beş dünya piyasasından en az biri için oran %22 ölçülmüştü; bu sayı neden göstermez.
- Halka arz günlerinde ve bir yıllık fiyat geçmişi olmayan sembollerde satır boş kalır.

Testler: `tests/test_ayrintili_olay_listesi.py`, `tests/test_olay_etkisi.py`, `tests/tarayici/test_ayrintili_olaylar.py`.
