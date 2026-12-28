# G-960 · Öteki strateji testleri de aynı şans testine girer

Tek, toplu, çapraz, karma ve faktör testlerinin geliştirme dönemi sonucu, haftalık kalan getirisiyle sonuç dosyasındaki
`screen_timings` tablosuna yazılır ve araştırma adaylarıyla aynı Romano-Wolf ailesinde ölçülür (`research.chance.screen_chance`).
Cevaplarda `chance: {p, edge, trials}` vardır; dört ekranın Notlar'ında tek satır yazar, yapay zeka bağlantısı `luck_p` olarak görür.
Aile 6.000 denemeye çıkınca hesap ~0,35 sn sürer (ölçüm: bulut, 1.000 hafta).

## Karar: liste testi tek denemedir
Toplu ve çapraz testte sembol başına değil, eşit paylı portföy tek deneme olarak girer: fikir bir kez denenmiştir. Bedeli:
tablodan tek sembol seçmenin şansı bu sayıya girmez; o sembol ayrıca tek testle denenirse girer. Karmada hesap ve her kol ayrı denemedir.
`trials` sayacı (ekranda yazan deneme sayısı) eskisi gibi sembol başına sayar.

## Karar: tekrar sayılmaz, kıyas hep al-tut'tur
Aynı test (kod, ayar, semboller, aralık, maliyet, varsayımlar) ya da aynı haftalık getiri bir kez durur; fiyat sonradan
düzeltilince (temettü) yenisi eskisinin yerine geçer. Tek testte endeks ya da mevduat karşılaştırması seçilse de şans hesabı
sembolün kendi al-tut'una göredir. Final testi, final sınırı ileri alınmış test ve "bugünkü pozisyon" sorgusu
yazılmaz. Karşılaştırmada ve yapay zekanın çoklu testinde ilk satırlar da son denemeyle yeniden ölçülür (`latest_chances`).

## Kalan
- Saatlik testler (1–4 saat) aileye girmez: dönemleri kısa ve sınırları ayrı.
- G-960'tan önce yapılan ekran testleri aileye girmedi; yeniden çalıştırılınca girer.
- Listede strateji karşılaştırması (matris) olasılığı yazmaz; testleri yine sayılır.
- p-değeri yeni denemelerle değişir: geçmiş kaydında durmaz, "Sınavlar" bölümü G-2020'de bunu canlı okuyacak.

## Görev
Tek strateji testi, portföy testi, toplu test ve faktör testlerinde yapılan denemeler de haftalık getirisiyle kaydedilir ve
araştırma adaylarıyla aynı ailede ölçülür; bu ekranlar da şans olasılığını yazar. Bitme şartı: 40 bağımsız tek test
adayın p-değerini artırır; aynı test ikinci kez çıtayı değiştirmez; final saklanmaz; tek testte olasılık ve deneme sayısı yazar.
Kapsam dışı: getirisi saklanmamış eski denemeleri yeniden çalıştırmak.
