# G-2120 · İptal edilen BIST seansı fiyatlardan çıkar

Borsa İstanbul 08.02.2023'teki bütün pay işlemlerini iptal etti; kaynak o günü hisselerde normal gün gibi veriyordu
(ortalama −%6,5). O kapanışta alıp 15.02'de satan kural, yapılamayacak işlemden ~%18 kazanıyordu. Gün artık BIST hisse ve
endekslerinde yok (`loader.CANCELLED_DAYS`).

Ölçüm (paket, 263 hisse ve endeks): 15.02 getirisi %10 sınırını aşan 224 → 0. 08.02.2023'ü içeren eski BIST testleri bir kez
yeniden çalıştırılınca değişir.

## Karar: gün okurken çıkar, ayrı takvim kütüphanesi yok
`own_days` içinde: kaynaktan inen veri, programın önbelleği ve gece dosyası aynı yerden geçer. Eski sürümün yazdığı günlük
depo dosyası (`store.read_prices`) okunurken süzülür. İkinci kaynaktan gelen geçmiş
gece işinde ayrıca süzülür. Tek gün için takvim kütüphanesi eklenmedi.

Üç test dosyasının uydurma BIST takviminde bu gün vardı; takvim gerçeğe uyduruldu (`INDEX…drop`), beklenen değerler aynı hesapla.

## Kalan
`vela.indicators.timeframe` tek başına ilk yüklenince daire oluşuyor (main'de de var): `tests/test_hiz_g1081.py` tek dosya
olarak çalıştırılamıyor.
