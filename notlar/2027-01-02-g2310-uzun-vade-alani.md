# G-2310, G-2311, G-2312 · Uzun Vade: çalışma alanı, sepet kaydı ve Sepet sayfası

- Üst çubukta "Strateji | Uzun Vade" seçimi var. Uzun Vade açıkken yalnız onun sekmeleri durur; Strateji, o alanda son açık
  sayfaya döner. Boş "Uzun Vade" sayfası kalktı.
- Sepet: ad, hisse ve fonlar, paylar ("Kendi payım" ya da "Eşit pay"). `veri/sepetler.json`; hesapla eşitlenir, yedeğe girer.

## Karar: sepete ne girer
Yalnız hisse ve fon. Endeks alınamaz; vadeli seride vade geçişi getiri gibi görünür. Payların toplamı %100 olmadan
kayıt yoktur; yeni sepet aynı adlı eskisinin üstüne yazılmaz.

## Kalan
Uzun Vade planının öteki parçaları: avroyla işlem gören fonlar, hesap motoru (aylık para, dengeleme), risk payı, Geçmiş sayfası.
