# G-2249 · Tek sembolde kısmi pozisyonu dengelemek maliyet öder

Kısmi alım pozisyonu (ör. sermayenin %50'si) her gün hedefte tutulur. Fiyat oynayınca pay hedeften kayar; geri çekmek için yapılan alım
satım tek sembolde maliyetsiz sayılıyordu, portföyde G-2129'dan beri sayılıyor. Artık tek test, çapraz test, tek varlıklı portföy, sanal
takip, emirli yol ve işlem listesinin net getirisi aynı kuralı kullanır (`vela.engine.rebalancing.single_before_trade`).

Örnek: %50 pozisyonda fiyat +%10 → pay %52,4 olur, sermayenin %2,4'ü satılır. Sabit %50 pozisyonun yıllık kaybı (40 rastgele seri, 10 yıl):
%30 oynaklık ve 10 bps'te 0,09 puan, %45 oynaklık ve 20 bps'te 0,28 puan.

Değişmeyenler: tam alım, nakit ve açığa satış (adet sabittir, kaymaz). Yalnız tam alım yapan stratejinin sonucu aynıdır. Katmanlı
stratejiler hedefler arasında adet tuttuğu için zaten doğruydu.

## Karar: dengeleme günün kapanışında yapılır
Hedef değişince işlem seçilen zamanda (kapanış ya da ertesi açılış) yapılır; yalnız kaymanın geri çekilmesi her yolda kapanıştadır. Ertesi
açılış seçilse açılışta dengelemek, aynı testin emirli yolundan (yarım günlük adımlar) farklı sonuç verirdi.

## Karar: eski kayıtlar
Sonuçlar yeniden hesaplanmaz. Oynaklık hedefi ya da işlem başına risk kuralıyla yapılmış maliyetli tek sembol, liste ve çapraz testler "eski veri"
etiketi alır; damga yazan ama bu düzeltmeden önceki programlarınki de. Kodun kendi verdiği kısmi pozisyon kayıttan anlaşılmaz.

## Kalan
İsabet oranı brüttür, değişmedi. Eski hız testlerindeki "eski kod" örneklerine bu kural satır satır hesapla eklendi; karşılaştırma bit bit.
