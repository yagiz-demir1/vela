# G-2128 · Kapanış düzeltmesinin sızdırdığı bilgi sınırlı, düzeltilen günler raporda

Başıboş kapanış düzeltmesi (`quality.fix_stray_close`, G-1067) ertesi günün kapanışına da bakar. Kural aynı kaldı; sınırı teste
bağlandı: düzeltilen değerden ertesi güne kalan hareket, düzeltmenin boyundan hep küçüktür (200 rastgele örnek). Nedeni: kural
`2·|ln(uç/ertesi)| < |ln(kapanış/ertesi)|` ister, buradan `|ln(uç/ertesi)| < |ln(kapanış/uç)|` çıkar. Kuralın katsayısı 2'den
1'e indirilince test düşüyor.

Gece raporu düzeltilen gün ve sembol sayısını yazar (`duzeltilen_kapanis`); sayı birden artarsa kaynakta bir sorun vardır.
