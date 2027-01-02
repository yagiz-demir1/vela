# G-2314, G-2315 · Uzun Vade hesap motoru

`engine/long_term.py`: başlangıç parası, aylık para, dönemli dengeleme, maliyet, para ve zaman ağırlıklı getiri, risk payı.
`research/basket_history.py`: varlıkları TL, euro ya da dolara çevirir, ortak dönemi bulur. Ekranı: g2317 notu.

## Karar: mevcut dengeleme motoru genişletilmedi
`factor.run_rebalanced` faktör testinin yayımlanmış sonuçlarını üretiyor; para girişi oraya eklenmedi. Aylık para 0 iken iki
motorun günlük değeri aynı çıkıyor (test: 4,5 yıl, ay/çeyrek/yıl, maliyetli).

## Karar: hesap kuralları
- Başlangıç parası ilk gün, aylık para sonraki ayların ilk ortak açık gününde; o ay ortak gün yoksa ayın ilk günü (para atlanmaz).
- Dengeleme gününde para ve dengeleme netleşir; başka günde yalnız yeni para hedef paylarla alınır.
- Düşüş ve oynaklık zaman ağırlıklı eğriden: yeni para düşüşü saklamaz.
- Oynaklık, risk payı ve birlikte hareket haftalık getiriden: ABD ve Avrupa farklı saatte kapandığı için günlük korelasyon küçük çıkar.
- Bir yıldan kısa dönemde yıllık getiri yazılmaz; risk payı en az 52 hafta ister, son üç yılı kullanır.
- Borsadan çıkan varlıkta hesap onun son gününde biter.

## Kalan
Vergi yok (ekranda yazacak). Küsuratlı pay alınabildiği varsayılır.
