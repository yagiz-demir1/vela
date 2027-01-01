# G-1880 · Kaydırma testi Genel bakış'ın dolmasını bekler

`test_every_full_page_table_scrolls_to_its_last_row` GitHub'da ara sıra 10 saniyelik beklemeyi aşıp düşüyordu. Neden test
ortamı: sunucunun deposu boş başlar, Genel bakış açılınca yaklaşık 95 sembolün verisi üretilip dosyaya yazılır (dört istek
birlikte, yerelde 4–5,5 sn; GitHub'da dört test süreci aynı makineyi paylaşır). Test artık sayfanın "tamam" işaretini en çok
60 sn bekler; `test_genel_bakis.py` de aynı işareti kullanıyordu.

## Karar: programın kendisi değişmedi
Ölçüm: depo doluyken yeni açılan programda, 26 yıllık veriyle dört grubun toplamı 1,2 sn (endeksler 0,65), sonraki
istekler 0,1 sn'nin altında. Süre sembol başına temizlik ve dosya okumadır; tek bir yavaş nokta yok.
