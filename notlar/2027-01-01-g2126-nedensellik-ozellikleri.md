# G-2126, G-2127 · Geleceğe bakma ve maliyet kuralları rastgele örneklerle denenir

`hypothesis` yalnız test kütüphanesi olarak eklendi (`requirements-test.txt`); programa girmez.

**Geleceğe bakma (G-2126).** Her gösterge ve yerleşik strateji, rastgele fiyat, boşluk, donuk gün, tatil, eksik açılış, kısa
parametre ve kesme günüyle denenir: gelecek kesilince ya da bambaşka olunca geçmiş bit bit aynı kalmalı (günlük, haftalık, aylık).
Kasten geleceğe bakan beş hesap (yarınki kapanış, ortalanmış pencere, bütün serinin ortalaması, geriye doldurma, bitmemiş hafta)
yakalanıyor. 219 gösterge ve 8 stratejide hata çıkmadı; bir kez gösterge başına 100 örnekle de denendi. Depoda 10 örnek kalır:
4 çekirdekte ~17 sn. Tohum sabittir.

Değeri kısa örnekte hiç oluşmayan altı gösterge testte adıyla yazılıdır (`NEVER_FILLED`); yeni bir gösterge hep boş kalırsa test düşer.

**Maliyet (G-2127).** Geçmişi kesmek maliyeti değiştirmez; maliyet artınca sermaye hiçbir gün artmaz; hedef değişmiyorsa maliyet
yoktur; tek varlıklı portföy tek sembol motoruyla aynıdır. Motorlarda hata çıkmadı, kod değişmedi. Motoru dört ayrı yerinden
kasten bozunca her biri en az iki testte yakalandı.

## Kalan
"Hedef değişmiyorsa maliyet yoktur" bugünkü ücretsiz günlük dengelemeyi de anlatır (denetimde B-4). G-2129 onaylanırsa o test
yeni kurala göre yeniden yazılmalı.
