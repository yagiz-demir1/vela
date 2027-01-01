# G-1750, G-1751, G-1752, G-1753 · Denetim 15'in düzeltmeleri

- **G-1750:** Kurda hafta sonu ve tatil öncesi kapanış artık sonraki açılışın kendisidir (`data/fx_close.py`).
- **G-1751:** "Bugün" satırı geleceğe bakan kodda gösterilmez (testi de geçersizdir); hata metni sabittir.
- **G-1752:** Yapay zekâ bağlantısının tarama denetimi yedinci paketin 25 göstergesini tanır. `fibonacci`, `emir_blogu`,
  `halftrend` süresi belli olmayan eski bir fiyatı taşır: `value_when` gibi reddedilir. Dönem seviyeleri (`camarilla`,
  `cpr`, `vwap_bant`, `pivot`, `vwap`) getiri göstergesi sayılır.
- **G-1753:** Zirvesinin %99'unu yitirmiş sermaye bir günde iki katını aştıysa Sortino boştur. NG=F'de toplam −%67, en büyük düşüş −%99,96
  iken 3,47 çıkıyordu: bir günde 0,001 → 0,030 (+%2.479). Motorun hesabı doğru, oran anlamsızdı. Masrafla yavaş eriyen
  hesabın eksi oranı kalır.
- `run_list_test` açıklaması ve `backup.py` metni bugünkü davranışa göre düzeldi.

## Karar: cuma kapanışı aralığa çekilmez (`2026-12-26-g1596-*` notundaki kararın yerine)
Pazartesi aralığın dışında açılınca cuma tam tepede ya da dipte kapanmış görünüyordu; "kapanış = tepe" pazartesiyi önceden
söylüyordu. 31 kur, 2011–28.11.2024, yılda ortalama, maliyetsiz:

| Uçta kapanan cumanın yönünde işlem | Getiri |
|---|---|
| Aralığa çekilmiş kapanış | +%1,26 |
| Sonraki açılış | −%1,03 |

Eksi sonuç sızıntı değil, boşluğun bir kısmının geri kapanmasıdır: Yahoo'nun kapanışı doğru yazdığı 2003–2010'da da açılıştan
sonra aynıdır (işlem başına −%0,068; sonrasında −%0,074).

Elenenler: günün ortası (açılıştan ortaya olan yön pazartesiyi söyler, yılda +%1,8–2,1); günün açılışı ya da günü silmek (kur
bir gün geç görünür). Yahoo cumanın son fiyatını vermiyor.

- Aralıktan %1'den çok taşan açılış ancak ondan sonraki açılış doğrularsa alınır (203 günün 91'i; ötekiler çoğunlukla KRW,
  TWD ve CNY'nin hatalı açılışları, eskisi gibi çekilir). O açılış gelene kadar cuma boş kalır: sanal takip yanlış
  kapanış kaydetmesin.
- Kapalı gün takvimden bilinir (hafta sonu, 25 Aralık, 1 Ocak). Yahoo'da eksik öteki hafta içi gün tatil sayılmaz.
- Mumun ucu yeni kapanışı kapsar; emirler o ucu gün içinde görülmüş saymaz, sonraki açılışta dolar (`engine/orders.py`).
- Gece dosyası eski düzeltmeyi kendi tanır (`fx_close.clipped`) ve kurları bir kez baştan indirir. Programın önbelleği
  `fx_close.RULE` değişince yenilenir (TWD dahil).

## Kalan
- Kayıtlı eski kur testleri kendiliğinden yeniden hesaplanmaz.
- Sharpe aynı durumda (sermaye neredeyse sıfır) hesaplanmaya devam eder; sıralama ve şans testi ona dayanır.
