# G-2022 · Strateji testi: 0–100 puan

Test bitince raporun başında puan, dökümü ve "Puan geçmişi ölçer, geleceği garanti etmez." notu görünür; dört adımın
satırında da aldığı puan yazar. "Sonucu göster" düğmesi puana iner. Yarım kalan testte puan yoktur.

## Kurallar (sabit kod: `src/vela/research/exam_score.py`)
- Şans 30: olasılık en çok %1 ise 30, %5 ise 24, %20 ise 8, üstü 0. Geleceğe bakan kod 0.
- Çapraz 25: yayılıyorsa yendiği pay %50'den %75'e çıkarken 15'ten 25'e; karışık 5; geride 0.
- Parametre 15: sağlam 15, orta 8, kırılgan 0. Sayı ayarı olmayan stratejide 0 (en çok 85 alır).
- Final 20: geçti 20, sınırda 10, kaldı ya da açılmadı 0.
- Risk ve maliyet 10: iki kat maliyette de al-tut'tan iyi 4, en büyük düşüşü daha küçük 3, en iyi 5 işlem olmadan kârlı 3.
- Şans testini geçemeyen en çok 40, çapraz testi geçemeyen en çok 60 alır; ikisini de geçemeyen 40'ta kalır.
- Hatayla ölçülemeyen adım ya da az sembollü çapraz test 0 sayılır; yeniden ölçülebildiği için "Geçici puan" yazar.

## Karar: puan saklanmaz, kayıttan hesaplanır
- Girdisi testin kayıtlı adımları ve adayın kayıtlı sonucudur; ikisi de test bitince değişmez. Aynı sonuç hep aynı puanı
  verir, sonraki denemeler eski testin puanını değiştirmez.
- Çapraz testin 60 tavanı bugünkü kurallarla puanı hiç indirmez: o testi geçemeyen final açamaz, toplamı zaten en çok 60'tır.
  Tavan, kurallar ileride değişirse de geçerli kalsın diye kodda durur.

## Kalan
- Programın yazdığı rapor G-2023'te bu bölüme eklenir; puan kurallarının rehber anlatımı G-2025'te.
