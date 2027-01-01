# G-2130 · Hacme göre kayma temettüden arındı

Kayma tahmini işlem tutarına bakar; tutar temettüye göre düzeltilmiş kapanışla hesaplanıyordu. Sonradan dağıtılan her temettü
eski günlerin tutarını küçültüp kaymasını büyütüyordu. Artık tutarın fiyatı `assumptions.traded_close`: ham kapanışın yalnız
bölünmelere göre düzeltilmişi. Oynaklık eskisi gibi düzeltilmiş kapanıştan. Yalnız "hacme göre" maliyet seçeneği değişir; eski
hesap temkinli yöndeydi (maliyeti fazla gösteriyordu).

Gerçek tutarla karşılaştırma (İş Yatırım; AKBNK, DOAS, EREGL; 2006, 2010, 2013, 2016, 2020, 2023'ten birkaç hafta): hesaplanan
tutar / gerçek tutar eskiden 0,25–0,97, şimdi 0,84–1,02. Sekiz BIST hissesinde ortalama kayma 2005–11'de 28,6 → 21,1, 2020–24'te
15,4 → 14,1 baz puan; ABD ve Almanya'da değişiklik en çok 1,2 baz puan.

## Karar: BIST'in 2012 öncesinde ikinci düzeltme yapılmaz
O günler İş Yatırım'dan gelir ve hacmi de temettüye göre düzeltilmiştir: çarpım zaten sabit ölçektedir, birleşme günündeki kat
kullanılır. Denetimdeki "2005–12'de doğru kayma 20,2 bp" ölçümü bunu hesaba katmamıştı, fazla düzeltiyordu.

## Kalan
Bölünme fiyattaki basamaktan okunur (%15 üstü): daha küçük bedelsiz temettü, daha büyük nakit temettü bölünme sayılır.
