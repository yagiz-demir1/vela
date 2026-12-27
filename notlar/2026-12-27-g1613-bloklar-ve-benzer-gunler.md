# G-1613 · Bloklar ve benzer geçmiş günler (blok ekranının hesabı, 2. iş)

`vela.causal.blocks`: hisseyi en çok oynatan günler blok blok, yılda en çok 10. Her blokta tarih, hareket, payların toplamı, kaynağı
(şirket, sektör ya da sektörün tersine), varsa adıyla neden ve önceki fiyata kaç günde dönüldüğü. `vela.causal.similar_days`: aynı
yönde, aynı kaynaktan ve benzer boydaki geçmiş günler, sonrasındaki 1, 5, 20 ve 60 gün, şans olasılığı. Ekranda henüz görünmez.

- Neden, yalnız sektörden gelen blokta, bağı bloktan önce ölçülebiliyorsa ve payı sektörün kendi payından küçük değilse adıyla
  yazılır (430 sektör blokunun 179'unda); yoksa boş kalır.
- 8'den az benzer günde aralık verilmez, günler listelenir. Sonrasına bakan sayılar ayrılmış döneme girmez.
- Şans: bütün örnek günler takvimde birlikte kaydırılır (olay türü tablosuyla aynı yöntem). Rastgele yürüyüşte %5'in altına düşen
  sayı %10'u aşmıyor (testi var).

Ölçüm (26 ABD hissesi, 2007–2026, sert günler): "şirkete özel" günlerin %23,4'ünde resmî şirket bildirimi var, sektörden
gelenlerin %7,8'inde. Oran 3,0 kat; şart 2 kattı. 2022'den beri 1.185 blok: 717 şirket, 430 sektör, 38 sektörün tersine; hepsinde en
az 8 benzer gün var. Hisse başına en çok 0,6 sn.

## Kalan
`tests/test_olu_kod.py`'deki izin satırları, ekran (G-1615) hesabı kullanmaya başlayınca kalkar.
