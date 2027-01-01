# G-2191 · Finalin geçme şartı her adayda daha hızlı sertleşir

## Yapılan
Final olasılığı artık finale giren aday sayısıyla (j) değil j(j+1) ile çarpılır (`exam.final_verdict`). Sınır %5 olarak kalır:
ilk adayın tek başına olasılığı en çok %2,5, üçüncünün en çok %0,42 olmalı.

## Karar (kullanıcı onayı, 01.01.2027)
Hüküm her aday girdikçe verildiği için j ile çarpmak toplam hatayı %5'te tutmaz. Ölçüm (109 haftalık yapay veri, 2.000 deneme,
`chance_p_values`; final dönemi açılmadı):

| Finale giren avantajsız aday | En az biri "geçti": eski | Yeni |
|---|---|---|
| 1 | %4,2 | %2,2 |
| 3 | %8,0 | %3,0 |
| 10 | %10,9 | %3,1 |
| 20 | %12,3 | %3,1 |

Bedeli: yılda %10 avantajlı ilk adayın geçme oranı %36'dan %23'e iner.

## Bilinmesi gereken
- Bugüne kadar açılan finaller sayıma girer. Kayıtlı hükümler yeniden hesaplanmaz.
- Eski düğmeyle açılmış aday sonradan sınanınca güncel sayıyla yargılanır; bu kendi sırasından daha sıkıdır, toplam yine %5'i aşmaz.

## Örneklem sayısı
En küçük p 1/10.001 olduğu için sabit örneklemle 22. adaydan sonra kimse geçemezdi. Örneklem artık çarpanla büyür
(`luck.final_p_value`, 10.000'lik parçalarla; bellek aynı). İlk 9 adayda sonuç değişmez.
