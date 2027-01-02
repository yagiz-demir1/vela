# G-2279'un inceleme notları: çevrilen açığa satışta ikincil hesaplar

#850'nin inceleme notları; kural aynı (sonuç = yerel sonuç × kur), yalnız ana hesabın yanındaki rakamlar düzeldi.

- Faiz dosyası okunamazsa teminatın kuru da verilmez (`collateral_fx`): tek sembolde hata veriyor, çok sembolde faizsiz kur kazancı yazıyordu.
- Payların kayması (işlem başına maliyet, strateji karmasının ortak kâr faktörü) teminatın kur kazancını da sayar: yalnız kur oynayınca
  dengeleme maliyeti çıkmaz.
- Sembol tablosunda batma yerel fiyatla anlaşılır: yarım açığa satışta boştaki para, teminat bitmiş gibi görünse de silinmez.
- "En iyi 5 işlem olmasaydı": ertesi açılışta işlemde nakit de fiyat ve kurla aynı aralıktadır (`filled_cash`); saatlik testte de.
- "Eski veri": yönü sırayla yazan kod (`@strateji("A", {}, "kisa")`) bulunur; `emir` ve katmanların başka adla kullanımı izlenir.

Karar: 9c754a2 (#850) `_STAMPED`'e eklenmedi. Ana sonuç (getiri, Sharpe, düşüş) aynı; yalnız işlem başına
maliyet ve sembol satırları biraz farklı, kayda etiket gerektirmez.

Testler: `tests/test_short_currency.py`, `tests/test_sonuc_etiketi.py` (düzeltmeden önce 8'i düştü).
