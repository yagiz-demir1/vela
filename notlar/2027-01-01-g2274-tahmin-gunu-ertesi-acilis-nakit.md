# G-2274, G-2275, G-2276, G-2277, G-2278 · Tahminin yazıldığı gün, araştırmada ertesi açılış, iki kez giren haber, işlem gününün kur farkı

- G-2274: Nedensellik tahmininin sonucu, yazıldığı günün kapanışından başlıyordu. Tahmin seans içinde yazıldıysa o günün hareketi hiç
  ölçülmüyordu. Artık yazılırken bilinen son kapanış kayıtta durur (`seen`) ve ölçüm oradan başlar.
- G-2275: "Ertesi günün açılışı" seçiliyken tek sembollük araştırma ertesi günün kapanışıyla ölçüyor, tek test açılışla ölçüyordu. Artık
  ikisi aynı (36 ayar karşılaştırıldı, fark 0).
- G-2276: Fiyatı oynattığı için arşive giren olay, sonra 5 kurum yazınca ikinci kez giriyordu. Kural vela-veri'de çalıştığı için
  düzeltme birleşince hemen geçerlidir.
- G-2277: 1, 3 ve 6 aylık tahminlerin üçü de yalnız "4 hafta" diye yazılıyordu. Artık hangi dönemin kalanı olduğu da yazar.
- G-2278: Ertesi açılışta işlem yapan, başka paraya çevrilen ve nakit faizi açık testte boştaki paranın kur farkı gün içine yazılıyordu.
  Fiyat aynı farkı gecede aldığı için %10 kur hareketi satış gününde %21, alış gününde %0 oluyordu. Artık nakdin getirisi gecede, eski
  pozisyonladır; her iki günde de %10.
- "Eski veri" etiketi G-2275 ve G-2278'den önceki sonuçları tanır.

## Karar
- Nakdin getirisi geceye yazılır: fiyatın kur farkı da oradadır. Yerel parada yalnız faizli ertesi açılış sonuçları da çok az değişir
  (işlem gününün bir günlük faizi); bu fark için etiket konmadı.
- Eski tahmin kayıtlarında `seen` yok; onlar eski kuralla ölçülmeye devam eder.

## Değişen eski testler
- `test_hiz_g1292.py`: sabitlenmiş eski motor nakdi gün içine yazıyordu (G-2278 hatasının kendisi); referans aynı biçimde düzeltildi.
- `test_tahmin_kaydi.py`: eski kural artık `seen`'siz kayıtla ölçülür.

## #847'nin inceleme notları
- İki uzunluğu da yazılı 12-1 momentum sayılırken yalnız `long` ve `short` sayılır.
- Günlük kodun içindeki `g.haftalik.momentum_12_1()` de "eski veri" sayılır.
- Londra hissesinin işlem tablosundaki fiyat birimi GBp (peni) yazılır, GBP değil.

## Kalan
- Çok sembollü listenin araştırması ertesi günün kapanışıyla ölçmeye devam eder (ekranda yazılı sınır).
