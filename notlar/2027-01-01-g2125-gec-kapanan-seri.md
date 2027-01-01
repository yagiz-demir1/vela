# G-2125 · Sembolden geç kapanan seri aynı gün okunmaz

Denetimdeki B-8 bulgusu ("ABD hissesinde aynı günün VIX'i okunuyor") **yanlıştı**: VIX'in saat dilimi listede Chicago, ABD
hisselerinin New York; bu yüzden `vix` ve `vix_vade` zaten bir önceki günün değerini veriyordu. Kural değişmedi, teste bağlandı.

Yeni genel test her borsadan bir sembolü, başka seri okuyan göstergelerle (VIX, getiri eğrisi, MOVE, kredi iştahı, bakır/altın,
dolar, endeks kodları) dener: `MARKET_CLOSE` tablosunda sembolden geç kapanan serinin o günkü değeri değişince göstergenin o günkü
değeri değişmemeli. Tek hata bulundu: STOXX 50 ve STOXX 600 (17.30) DAX'ın aynı günkü kapanışını (17.35) görüyordu; artık önceki
günü görür. Başka hiçbir sembolün değeri değişmez.

## Karar: aynı gün kuralı saat dilimine ve kapanış saatine bakar
`relative.same_zone`, seri sembolden geç kapanıyorsa "aynı gün değil" der. Serilere elle verilen `late` işareti kalır: vadeli bir
sembolde de önceki günü okutur. Saatlik mumlarda kapanış saatine bakılmaz: aynı şehrin aynı saatlik
mumları birlikte biter.
