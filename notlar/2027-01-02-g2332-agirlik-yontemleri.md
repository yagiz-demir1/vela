# G-2332, G-2333 · Uzun Vade: Risk Parity, Mean-Variance, Black-Litterman

Sepet sayfasında "Hesapla": yöntem pay önerir, önerisi şimdiki payın yanında durur; "Bu payları kullan" denince paylar "Kendi payım"
olarak kutulara geçer. Hesap `engine/weighting.py` (yalnız numpy), yol `POST /api/baskets/weights`, ekran `js/basket-weights.js`.
Kayıtlı sepette `hesap` alanı (yöntem ve son fiyat günü) durur; pay elle değişince kalkar. 0.1.1 bu alanı görmezden gelir.

Kurallar: kovaryans son üç yılın haftalık getirilerinden, korelasyonlar %10 küçültülür. Beklenen getiri Gelecek sayfasının
kuralıyla (geçmiş ortalama uzun dönem beklentisine çekilir). Mean-Variance'ta tek varlık en çok %40 (iki varlıkta %75, üçte %50).
Black-Litterman eldeki paylardan başlar, güven 0,25 / 0,5 / 0,75; görüş yoksa paylar değişmez.

## Karar: yöntem kendiliğinden yeniden hesaplamaz
Yöntem sepetin kalıcı kuralı değildir: önerir, kullanıcı onaylar. Takip ve Geçmiş sabit hedef payla çalışmayı sürdürür. Paylar
geçmişe bakılarak seçildiği için Sepet, Geçmiş ve Gelecek sayfalarında uyarı yazar; adil karşılaştırma Hesapla'daki tablodadır
(üç ayda bir yeniden hesap, her gün yalnız eski fiyatlar, maliyet içinde, yanında eşit pay). Black-Litterman'ın geçmişi yoktur:
görüş bugünündür.

## Ölçüm (28.11.2024'e kadar, yıllık getiri / en büyük düşüş)
| Sepet | Eşit pay | Risk Parity | Mean-Variance |
|---|---|---|---|
| Hisse, gelişen, tahvil, altın, gayrimenkul (2008'den) | %6,7 / −%39 | %5,4 / −%20 | %5,8 / −%30 |
| 9 ABD sektörü (2002'den) | %9,8 / −%53 | %9,7 / −%50 | %7,5 / −%53 |
| 10 ülke (2011'den) | %3,2 / −%44 | %3,4 / −%41 | %3,9 / −%39 |

Risk Parity üç sepette de düşüşü azalttı; Mean-Variance tutarlı biçimde daha iyi değil. Ekran bu yüzden eşit payı hep yanında yazar.

## Karar: TL'de yalnız Risk Parity
Öteki iki yöntem beklenen getiri kullanır; TL'de bu, enflasyon tahmini ister.

**G-2334 (aynı öneride):** GitHub'da `test_financials_source_note` bir kez düştü. Neden: Finansallar özeti oran geçmişi gelince yeniden çiziliyor, açık "?" ipucu da metni aynıyken atılıp yenileniyordu; kullanıcıda da o anda kapanır. Artık metin değişmediyse ipucu yerinde kalır. Test: `test_source_tip_stays_open_when_the_ratio_history_arrives`.
