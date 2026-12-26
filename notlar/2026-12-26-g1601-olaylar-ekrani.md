# G-1601 · Olaylar ekranı

Haberler → Olaylar (`js/world-events.js`): solda tarih cetveli, yanında 71 kayıt (dünya olayları, büyük ülke seçimleri),
en yenisi üstte. Başlığa basınca başlık büyüyerek üste çıkar; altında açıklama, süre, sonraki 1 gün, 1 hafta ve 1 aylık
piyasa hareketi, çizgi ve kaynak açılır. Esc ya da "‹ Olaylar" listeye, aynı yere döner. Türkçe, İngilizce, Almanca.
Liste G-1599'dan, piyasa hareketi G-1600'den (`/api/world-events/effects`) gelir; ekran hesap yapmaz, yalnız süreyi yazar.

## Karar: ekran neden söylemez
Başlık "Sonrasında piyasalar"; "?" ipucu bunun nedeni kanıtlamadığını yazar. İlk haftada olağan dışı oynamayan piyasa
listede hiç yazılmaz, açılan olayda "Belirgin etki yok" yazar. Aynı gün başlayan iki olayda (Hürmüz ve İran savaşı)
"sayılar ayrılamaz" notu ve öbür olayın bağlantısı çıkar.

## Karar: süre metin değil, hesap
İki uç gün de sayılır; 60 günden uzunu takvim ayına yuvarlanır, altında tam tarihler durur. Kaynağın bir gün az saydığı
kayıtta (`days`) kaynağın sayısı yazılır. Görevi başlamamış seçimde başlangıç günü görünür.

## Karar: Haberler yine takvimle açılır
Olaylar şeritte en solda, ama ilk açılan alt sayfa değişmedi; program son açılan alt sayfayı zaten hatırlar.

Cetvelde satır aralığı geçen zamanla büyür (56–130 piksel); tam orantı 26 yılı ya üst üste bindirir ya da çok uzatırdı.
Fiyat alınamazsa liste yine çalışır, "Yeniden dene" çıkar. Sistem az hareket istiyorsa animasyon yoktur.

Testler: `tests/js/world-events.test.mjs`, `tests/tarayici/test_olaylar_ekrani.py`. `svgNode` haber arşivinden `dom.js`e
taşındı. `test_olu_kod.py`deki geçici istisna silindi.

## Kalan
Yeni olay önerisi (G-1602) ve en son eski nedensellik kodunun silinmesi.
