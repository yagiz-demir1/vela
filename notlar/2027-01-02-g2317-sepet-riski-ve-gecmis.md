# G-2316, G-2317, G-2318, G-2319 · Sepet sayfasında risk, Geçmiş sayfası, ikinci hesap

- `web/baskets_api.py`: `POST /api/baskets/risk` ve `/history`. Payı 0 olan varlık hesaba girmez (dönemi kısaltmaz).
- Sepet sayfası: beklenen oynaklık, para ve risk çubukları, birlikte hareket tablosu; kaydedilmemiş paylarla da hesaplanır.
- Geçmiş sayfası: birikim ve zirveden uzaklık grafikleri, eşit pay ve dünya fonuyla karşılaştırma, aylık getiri, düşüşler.
  Yalnız kayıtlı sepet denenir. Para birimi, başlangıç ve aylık para bilgisayarda hatırlanır.

## Karar: karşılaştırılan dünya fonu EUNL (iShares Core MSCI World)
Listedeki dünya fonlarından güvenilir verisi en eski olan (04.07.2013). Sepet daha eskiden başlıyorsa karşılaştırma gösterilmez,
hangi günden sonra seçileceği yazılır; eksik dönem başka fonla doldurulmaz.
Ödemeler aynı günlerde yapılır (aynı para, aynı gün); fonun borsası o gün kapalıysa son kapanışından alınır. Fiyatı 10 günden
çok geride kalan fon karşılaştırılmaz.

## Karar: bu sayfa bugüne kadar gösterir
Strateji testlerinin kapalı final dönemi değişmedi; yalnız Uzun Vade'nin Geçmiş sayfası bugüne kadar okur (karar 02.01.2027).

## İkinci hesap (G-2319)
`tests/test_uzun_vade_ikinci_hesap.py` motorun hiçbir yardımcısını kullanmaz: adetle ve kesirli sayıyla yürür, risk payını payı
oynatarak bulur. 40 rastgele sepette aynı sonuç. Gerçek fiyatla (EUNL %60, EUNH %25, 4GLD %15; 10.000 + ayda 250 avro;
02.01.2014 – 30.12.2026): iki yoldan da 108.985,21 avro ve 115,36 avro maliyet, günlük fark en çok yarım sent.
Para ağırlıklı yıllık %9,8, zaman ağırlıklı %9,7, en derin düşüş −%21,7.

## Kalan
Telefonda karşılaştırma tablosu yana kaydırılır. Şirketler, Takip, Gelecek ve öteki ağırlık yöntemleri sonraki adımda.
