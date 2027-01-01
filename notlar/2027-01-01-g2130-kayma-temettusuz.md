# G-2130 · Hacme göre kayma temettüden arındı

Kayma tahmini işlem tutarına bakar; tutar temettüye göre düzeltilmiş kapanışla hesaplanıyordu. Sonradan dağıtılan her temettü
eski günlerin tutarını küçültüp kaymasını büyütüyordu. Artık tutarın fiyatı `assumptions.traded_close`: ham kapanışın yalnız
bölünmelere göre düzeltilmişi. Oynaklık eskisi gibi düzeltilmiş kapanıştan. Yalnız "hacme göre" maliyet seçeneği değişir; eski
hesap temkinli yöndeydi (maliyeti fazla gösteriyordu).

Gerçek tutarla karşılaştırma (İş Yatırım; 47 BIST hissesi; Ocak 2013, 2016, 2020): hesaplanan tutar /
gerçek tutar ortancası eskiden 0,90 / 0,94 / 0,95, şimdi 1,00 / 1,00 / 0,98. Sekiz BIST hissesinde ortalama kayma 2005–11'de
28,6 → 21,1, 2020–24'te 15,4 → 14,1 baz puan; ABD ve Almanya'da değişiklik en çok 1,2 baz puan.

## Karar: bölünmeler bugüne uzanan tablodan okunur
Hacim, test döneminden sonraki bölünmelere göre de düzeltilmiştir. Kesilmiş tabloda bu kat bilinemez; tahmin edilince aynı günün
kayması dönemin bittiği yere göre değişiyordu. Yalnız bölünme katı kullanılır, sonraki fiyat hiçbir hesaba girmez.
%15'ten küçük bedelsiz (ENKAI'de dokuz tane) yuvarlak ya da küçük sayılı oranından tanınır (1,125; 8/7).

## Karar: onarılan temettü hacme dokunmaz (`old_prices.fix_close`)
Yahoo'nun işlemediği temettü onarılırken hacim de ters yönde ölçekleniyordu; oysa hacim temettüden etkilenmez. Artık yalnız bölünme
büyüklüğündeki (%15 üstü) basamak hacmi ölçekler. Gerçek tutara oran 2013'te ADEL 1,43 → 1,00, ENKAI 1,11 → 1,01, BRSAN 0,89 →
1,00. Bu hisselerin paketteki eski hacimleri bir sonraki gece işinde bir kez değişir; fiyatları değişmez.

## Karar: BIST'in 2012 öncesinde ikinci düzeltme yapılmaz
O günler İş Yatırım'dan gelir ve hacmi de temettüye göre düzeltilmiştir: çarpım zaten sabit ölçektedir, birleşme günündeki kat
kullanılır. Denetimdeki "2005–12'de doğru kayma 20,2 bp" ölçümü bunu hesaba katmamıştı, fazla düzeltiyordu.

## Kalan
Bölünme fiyattaki basamaktan okunur: düzensiz oranlı küçük bedelsiz ve bedelli temettü, %15'ten büyük nakit temettü bölünme
sayılır. Ölçülen 47 hissede tutar en çok %33 fazla çıktı (HDFGS 2016); kaymaya etkisi küp kökle, %9.
