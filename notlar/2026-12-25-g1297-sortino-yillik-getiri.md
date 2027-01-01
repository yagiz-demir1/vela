# G-1297 · Sortino oranı ve yıllık getiriler tablo adımı olmadan hesaplansın

`metrics.sortino` her çağrıda günlük getiri serisi kurup boş günleri atıyor, nakit getirisini günlere etiketle
hizalıyor ve iki ortalama alıyordu (her adım yeni bir pandas serisi). Raporun "yıllara göre getiri" tablosu
(`research/evaluate.py`, `yearly_returns`) iki eğriden bir tablo kurup yıllara göre grupluyordu. Artık kurala uyan
eğride aynı sayılar doğrudan diziden hesaplanır (`_clean_sortino`, `_year_ends`); kurala uymayan her girdi eskisi
gibi tablo adımlarıyla ölçülür.

Sonuçlar bit bit aynı (eski ve yeni kod yan yana, 25 iş, iki tur; ayrıca 6.000 rastgele eğri ve 4.000 eğri çifti).
Çağrı başına en kısa süre (6.500 gün): Sortino 0,70 → 0,07 ms (nakitle 1,18 → 0,10 ms), yıllık getiriler
1,53 → 0,14 ms. Atölyede aday başına dört Sortino ve bir yıllık tablo vardır: değerlendirme başına yaklaşık 4 ms.
Tek sembolde 26,4 → 22,8 ms, 5 sembolde 40,8 → 37,5 ms; 90 sembolde aynı 4 ms ölçüm gürültüsünün (±%15) içinde.
Toplu testte sembol başına iki Sortino hesaplanır (30 sembolde 64 çağrı).

## Karar: kısa yolun kuralı dar, kalan her girdi eski yolda
- Sortino: eğri ondalık sayı (float64) seri ve en az üç gün; nakit varsa o da float64 seri ve eğriyle aynı
  (tekrarsız) günlerde. Getirilerin ya da kayıp karelerinin toplamı sonlu değilse (boş ya da sonsuz değer, sıfıra
  bölme, taşma, nakitte boş gün) sonuç kısa yoldan dönmez: eski yol boş günü atlar, eksik nakdi reddeder, taşmada
  uyarısını verir. Kısa yol hesaplarken uyarı vermez (pandas'ın seri işlemleri gibi).
- Yıllık getiriler: iki eğri de float64, boş değersiz ve aynı sıralı tarih dizininde. Yıl eğrinin kendi saat
  dilimindeki yıldır. Yıllar geri gidiyorsa tablo yolu (aynı yılın günlerini tek satırda toplar).
- Testle gereksiz olduğu görülüp çıkarılan koşullar: nakit için "günler sıralı" (eşit ve tekrarsız günlerde etiketle
  hizalama zaten sıra sırasıdır), yıllık tablo için "günler tekrarsız" (eşit dizinli iki seriden tablo satır satır
  kurulur). İkisi de eski kodla aynı sonucu veriyor (olağan dışı girdi testleri).

## Karar: pencereler ve faiz dosyaları ellenmedi
- `walk_forward_splits` iki nakit varsayımı arasında paylaşılmadı: `tests/test_hiz_g1290_bolumler.py`, dolu
  hazırlık sözlüğüyle yinelenen değerlendirmede de bir kez çağrıldığını sayar. Test değiştirilmez; kazanç 0,8 ms idi.
- Faiz dosyalarını bellekte tutmak ölçüldü ve yapılmadı: atölye isteğinde 2–4 okuma, 5–7 ms, isteğin yaklaşık
  %0,5'i.

## Kalan
- Sembol dökümü (`symbol_breakdown`) 90 sembolde değerlendirmenin beşte biri: sembol başına tablo işlemleri ve
  isabet oranı.
