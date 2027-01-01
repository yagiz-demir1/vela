# G-2121 · Makro değer resmî açıklamadan önce görünmez

Yayın günü her seride tek gecikmeyle hesaplanıyordu ("45 gün hepsi için temkinli"). Resmî günlerle karşılaştırınca yanlış
çıktı: ABD TÜFE'de 657 ayın 371'i açıklanmadan önce görünüyordu (en çok 17 gün), Türkiye işsizliği 2021 öncesi ~34 gün, Türkiye
GSYH 4. çeyrekte ~27 gün, Almanya GSYH 2020 öncesi ~8 gün erken. Enflasyon, işsizlik ya da büyüme kullanan test geleceği
görüyordu.

Şimdi: resmî günü bilinen dönem o günü kullanır (`veri/makro/yayin_gunleri.csv`, 1.320 satır); ötekilerde gecikme denetlenen en geç
güne göre büyüdü, kurumun eskiden daha geç açıkladığı dönemler için ayrı gecikme var (`older_lag`). Değerler değişmedi, yalnız
`published` sütunu.

## Karar: tek büyük gecikme yerine resmî gün
ABD için 60 gün bütün ayları örterdi ama değeri çoğu ay gereksiz iki hafta geciktirirdi. BLS bütün günleri yayımlıyor; kesin gün
hem erken hem geç değil.

## Etki
Reel getiri (`real_returns`) dönem uçlarında bir ay önceki endeksi kullanabilir: küçük fark. Eski kayıtlar yeniden hesaplanmaz,
etiketlenir (G-2124).

## Kalan
- Dosyada hâlâ bugünkü (düzeltilmiş) değerler var, ilk açıklananlar değil.
- Otomatik makro önerisi eski kuralla üretildiyse (#812) bu iş birleşince yeniden üretilmeli.
