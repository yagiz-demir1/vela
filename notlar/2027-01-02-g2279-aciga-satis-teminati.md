# G-2279: Başka paraya çevrilen testte açığa satışın teminatı hissenin parasında durur

Karar (Yağız, 01.01.2027, kart): "Hissenin parasında (boştaki nakit gibi)". G-1038 yalnız faizi kararlaştırmıştı.

- Kural: nakit faizi açık ve sonuç başka paraya çevriliyorsa sonuç = yerel sonuç × kur. Alışta ve nakitte zaten böyleydi; açığa satışta teminat
  kur farkını kazanmıyordu. Rastgele fiyatla 3 yılda sapma: hissede ortalama yüzde 37-39, endeks ve emtiada yüzde 0,8 (taşınan pay kuru bilmiyordu).
- Tek sembol (`run_backtest`, tek sütunlu `run_portfolio`): açığa satış varsa hesap yerel parada yapılır, sermaye kurla çarpılır. Çok sembolde
  teminatın kur kazancı eklenir (`shorting.collateral_gain`). Kur `measured` seçeneklerinde `fx`, portföyde `collateral_fx`.
- İşlem tablosunda açığa satış = (1 + yerel getiri) × kur − 1; en kötü / en iyi nokta, net getiri, isabet, kâr faktörü ve "en iyi 5 işlem olmasaydı"
  da aynı kurala uyar.
- Faiz kapalıyken değişmedi: orada boştaki para da kur farkı kazanmaz. Saatlik test çevrilmez, katmanlı strateji kendi hesabını kullanır.
- Bu düzeltmeden önceki çevrilmiş, faizli, `yon="kisa"` kodlu kayıtlar "eski veri" etiketi alır; rakamları değişmez.

#849'un inceleme notları:
- "Adımlı" sayılmak için `emir(...)` döndürülmeli, katman çağrılmalı; `spot = f.close` ya da kullanılmayan emir etiketi kaldırmaz.
- İşlem zamanı yalnız `@strateji` satırındaki sabit yazıdan okunur.
- Sektörde mumu daha oluşmamış üye tahmin kaydını düşürmez.

Testler: `tests/test_short_currency.py` (yeni), `test_sonuc_etiketi.py`, `test_tahmin_kaydi.py`. `test_trade_currency.py`'de emir döndürülmüyordu,
yani emirli yol denenmiyordu: düzeltildi. İki hız testinin eski hesap kopyası yeni `fx` girdisini tanır, kur verilirse durur.

## Kalan
- Strateji karmasında emirli ve emirsiz kollar birlikteyse nakit ve kur günün ilk adımına, emirsiz sembolün fiyatı kapanışa yazılır: 3 yılda yaklaşık
  binde 1 sapma.
