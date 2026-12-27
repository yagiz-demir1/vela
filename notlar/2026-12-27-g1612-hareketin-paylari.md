# G-1612 · Hisse hareketinin payları (blok ekranının hesabı, 1. iş)

Yeni modül `vela.causal.influence`: hissenin her günlük hareketini borsa, ABD 10 yıllık faizi, petrol, altın, kur, sektörün kendi
payı ve şirketin kendi payı olarak böler. Ekranda henüz görünmez; bloklar (G-1613) ve ekran bunun üstüne kurulur.

- Yalnız o günden önceki 250 gün kullanılır; ileriki fiyat değişince eski günlerin payı değişmez (testi var).
- Pay, nedenlerin her sıralamasının ortalamasıdır (Shapley); nedenlerin sırası sonucu değiştirmez.
- Sektör: aynı ülkedeki en az 6 benzer şirket, hissenin kendisi hariç. Almanya ve İngiltere'de yetmezse ikisinin ortak sepeti; o da
  yoksa hisse borsayla ölçülür. Karar gün gün, yalnız önceki günlerden verilir (`by_sector`); sonraki veri eskiyi değiştirmez.
  1.366 hissenin 1.322'sinde sektör ölçülebiliyor.
- Kapanışı olmayan gün "hareket etmedi" sayılmaz, tabloda yoktur; duraklamada hissenin de sektörün de bütün
  hareketi açılış gününe yazılır.
- Bağı şanstan ayrılmayan neden işaretlidir (`<neden>_known`); ekran onu adıyla yazmayacak.

Ölçüm: payları bilinen yapay veride hata 0,15 puanın altında. Gerçek fiyatla 5 yıl, hisse başına yaklaşık 0,13 sn. Örnek: Prologis
10.04.2024 −%4,5 (sektörden −4,1), 17.04.2024 bilanço günü −%7,2 (şirketten −7,3).

## Karar: gün eşlemesi ölçüme göre
Faiz, petrol ve altın Japonya'da bir gün kaydırılır, Türkiye ve Avrupa'da kaydırılmaz. Avrupa borsası ABD'den önce kapansa da aynı
gün daha iyi açıklıyor: İngiliz enerji hisselerinde açıklanan pay aynı günle %51, bir gün kaydırınca %27. Japon bankalarında tersi:
%38'e karşı %42. Dolar/yen kaydırılmaz (Japon otomotivinde %57'ye karşı %55).

## Karar: çöküş günü bağı belirlemez
Hissenin sektöre duyarlılığı ölçülürken tek günün hareketi ±%20'de (sektör ±%10,
nedenler kendi sınırlarında) sınırlanır; günün kendi hareketi tam gösterilir.

## Kalan
`tests/test_olu_kod.py`'deki iki izin satırı, ekran (G-1615) hesabı kullanmaya başlayınca kalkar.
