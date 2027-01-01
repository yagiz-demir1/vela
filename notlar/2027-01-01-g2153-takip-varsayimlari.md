# G-2153 · Sanal takip test edilen varsayımları kullanır

Sanal takip her zaman piyasa maliyetiyle ve faizsiz nakitle hesaplanıyordu; test raporuyla doğrudan kıyaslanamıyordu (matematik denetimi, A-2:
7 ayda 0,8 puan fark). Artık "Takibe al" sayfadaki testin maliyetini ve varsayımlarını gönderir, takip bunları saklar ve sonucu, geçmiş test
karşılaştırmasını ve karneyi onlarla hesaplar: maliyet (piyasa, sabit, hacme göre), nakit faizi, ödünç, açığa satış, tavan/taban.

Kabul ölçüsü `tests/test_takip_varsayim.py`: aynı günlerde aynı varsayımlı tekli testle getiri 9 basamakta aynı (ekran varsayılanı, sabit
25 bps, hacme göre kayma, ödünçle açığa satış).

## Karar: eski takip eski hesabıyla kalır
Başlamış takibin hangi testle başladığı bilinmiyor. Bugünkü varsayımları ona yazmak, kaydı sonradan değiştirmek olurdu. Ayrıntıda hangi hesabın
kullanıldığı yazar; yeni hesap için takip yeniden başlatılır.

## Karar: günün maliyeti kayıt anında yazılır
Hacme göre kayma sonradan düzelen hacimle değişir. Günlüğe `cost_bps` sütunu eklendi; eski satırlarda boştur ve piyasanın maliyeti okunur.

## Kalan
Tekli testin toplam getirisi, ilk günde zaten pozisyon varsa o günün giriş maliyetini saymaz (`metrics.total_return` ilk günün sonundan ölçer);
takip sayar. Fark, seçilen maliyetle tek bir giriştir (piyasa maliyetinde ABD 5, BIST 20 bps) ve sonraki getiriyle çarpılır; testteki kıyas bunu açıkça düşer, tekli teste dokunulmadı.
Takip sinyal işlemini kapanışta ve yerel parada yapar; gün içi stop ve kâr al emirleri kendi fiyatından işlenir. Ertesi açılış ya da başka para birimi seçiliyse takip yine başlar, ayrıntıda uyarı çıkar.
Vergi ve fon gideri takipte yoktur (yalnız tek testin ek hesabı).
