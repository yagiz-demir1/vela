# G-2289 · #854'ün inceleme notları

Yedisi de küçük; ana sonuç değişmez.

- Öteki nakit varsayımının yan rakamı (`alt`), gün içi emirli ve çevrilen ölçümde asıl ölçümün boşluk doldurmasını kullanıyordu;
  hazırlık artık kurlu ve kursuz ayrı tutulur.
- Saatlik mumda `g.haftalik.fk_yuzdelik()` ve `g.aylik…` grafikteki gibi kendi diliminin geçmişinden hesaplanır.
- Cumanın kuru pazartesi 00:00–00:29 arasında kesin sayılıyordu (`is_final`'daki üç gün kestirmesi dört gün oldu).
- "Eski veri" etiketi: koşullu ifade, iç fonksiyon ve döngünün önceki turundan gelen emir de emir sayılır.
- İleri günlük salı–cumartesi 05:47 UTC'de bir kez daha çalışır: cumanın vadeli satırları pazartesiyi beklemez.
- Geçmişin değişmediğini deneyen rastgele test, oran yüzdeliği ve 12-1 momentumda bir yıldan kısa örnekler çekince değersiz kalıp bazen düşüyordu;
  bu göstergelerde örnek en az 260 gündür.

İlk incelemeden ve GitHub testlerinden sonra (aynı öneri):

- pytest 9.2.0 testler koşarken yayımlandı: boş (None) ölçüyü `rel` ile karşılaştırmayı reddediyor, bir test bu yüzden düştü. Test boş
  ölçüyü artık ayrı ve birebir karşılaştırır; sürüm sabitlenmedi.
- Etiketin emir arayışı: iç fonksiyon, kullanıldığı andaki adı okur; parametresi ve komşu fonksiyonun aynı adlı değişkeni karışmaz;
  `if` gövdesi döngü gibi tekrarlanmaz.
- Hazır yüzdelik sütunu, kodda yazılan bilinmeyen parametreyi sessizce yutmaz (`fk_yuzdelik(window=5)` yine hata verir).
