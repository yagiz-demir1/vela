# G-2135 · Üç Alman bilançosunun yanlış yılları çıkar

Kaynak sayfa üç şirkette yanlış yıl veriyordu: P911.DE 2018 öncesi Porsche SE'nin rakamları, DHL.DE 1997–1998 bin kat
küçük, MLP.DE 2009–2010 cirosu küçük bir alt kalem. `fundamentals_pit.without_wrong_years` bu yılları atar, MLP'de yalnız
ciroyu boşaltır. Gece işi paketi sonraki çalışmasında düzeltir (sayfa yeniden okunmaz); bilgisayarda kalmış eski kayıt
okurken düzelir. 01.01 paketinde denendi: 14 yıl silindi, 2 ciro boşaldı, öteki 422 şirketin kaydı aynı.

## Karar: genel kural değil, elle yazılmış liste
"Cirosu önceki ve sonraki yıldan 20 kat küçük" gibi genel bir kural ileride doğru bir yılı da silebilir. Sayfa okuma
sürümü (`german_history.VERSION`) artırılmadı: bütün şirketler yeniden okunur, doğru kayıtlar da değişebilirdi.

## Kalan
Birleştikten sonraki gece işinin paketinde üç şirket elle okunur.
