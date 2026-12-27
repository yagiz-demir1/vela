# G-1947, G-1948: Etkiler'de haber yalnız payı oynatan günde, saati de görüldüğü günde

**İstek (Yağız, 27.12):** "her gün maksimum piyasayı etkileyecek ve önemli olan 1-2 haber çıkar, bazı günler hiç çıkmaz."

## G-1947: hareketsiz günün haberi listede değil

- Gerçek beş yıllık paketle bakınca borsa ve sektör katmanında en çok yazılan haberlerin çoğu bayram, spor ve tanıtımdı.
- Kural: haber ancak kendi katmanının payı (borsa, sektör ya da şirket) o gün önceki 250 günün %5–95 aralığından çıktıysa olaydır.
  Elle yazılan borsa sebepleri ile şirketin bilanço ve bildirimleri bu elemeye girmez.
- Sektör başlığı sektörün hisselerini anmalı (`market_names.names_shares`): "bir çip şirketi ofis açtı" sektör olayı değildir.
- Ölçü (beş yıl, bildirimler hariç): Apple 1.435 → 179 olay, THY 491 → 83, SAP 1.505 → 216.
- **Karar:** G-1938'in "tepkisiz haber de listededir" kuralı bununla kalktı; nedeni yukarıdaki istek.

## G-1948: haberin saati

- Haber siteleri eski sayfanın başlığını sonradan değiştiriyor; kaynak (GDELT) sayfanın ilk saatini veriyor. "ABD temmuzda 114.000 iş ekledi"
  haberi 1 Ağustos'a, Trump'ın kazandığı haberi 5 Kasım'a düşmüştü: ikisi de bir gün erken.
- Paketteki 8.326 borsa/sektör satırının 822'si, 144.194 sembol satırının 7.299'u böyleydi.
- Çözüm okurken: saat, haberin görüldüğü günün başından önce olamaz (`news_pack._timed`). Paket yeniden toplanmadı.
- Kalan sınır: aynı gün içindeki birkaç saatlik kayma düzeltilemez; gün değişmediği için işlem gününü nadiren etkiler.

## Test

`tests/test_news_effects.py`, `tests/test_news_pack.py`, `tests/test_market_names.py`, `tests/test_five_years.py`.
