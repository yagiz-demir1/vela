# G-1947, G-1948: Etkiler'de haber yalnız payı oynatan günde, saati görüldüğü dakika

**İstek (Yağız, 27.12):** "her gün maksimum piyasayı etkileyecek ve önemli olan 1-2 haber çıkar, bazı günler hiç çıkmaz."

## G-1947: hareketsiz günün haberi listede değil

- Gerçek beş yıllık paketle bakınca borsa ve sektör katmanında en çok yazılan haberlerin çoğu bayram, spor ve tanıtımdı.
- Kural: haber ancak kendi katmanının payı (borsa, sektör ya da şirket) o gün önceki 250 günün %5–95 aralığından çıktıysa olaydır.
  Elle yazılan borsa sebepleri ile şirketin bilanço ve bildirimleri bu elemeye girmez.
- Borsa sakin, şirket oynadıysa aynı haber şirket katmanına yazılır. Payın oynayıp oynamadığı 20 ölçülü günden sonra bilinir.
- Sektör başlığı sektörün fiyat hareketini anlatmalı (`market_names.tells_move`): 4.552 sektör satırından 182'si kalır. Türkçe sektör
  başlıklarında neredeyse hiç kalmaz (TR/Banka: 96 satırdan en çok 2): basın hareketi değil şirketi yazıyor. Haberi okuyup karar vermek ayrı iş (G-1949).
- Ölçü (beş yıl, bildirimler hariç): Apple 1.435 → 179 olay, THY 491 → 83, SAP 1.505 → 216.
- **Karar:** G-1938'in "tepkisiz haber de listededir" kuralı bununla kalktı; nedeni yukarıdaki istek.

## G-1948: haberin saati

- Haber siteleri eski sayfanın başlığını sonradan değiştiriyor; kaynak (GDELT) sayfanın ilk saatini veriyor. "ABD temmuzda 114.000 iş ekledi"
  haberi 1 Ağustos'a, Trump'ın kazandığı haberi 5 Kasım'a düşmüştü: ikisi de bir gün erken.
- Paketteki 8.326 borsa/sektör satırının 822'sinde, 144.194 sembol satırının 7.299'unda saat, haberin görüldüğü günden önceki gündü.
- Ölçü, saati bilinen dört olay: başlık kaynağın dosyasında gerçek saatten en çok 17 dakika sonra görünüyor (19:00 → 19:16, 12:30 → 12:46);
  satırdaki "date" ise aynı olaylarda 6–31 saat erken.
- Çözüm: haberin saati, başlığın dosyada görüldüğü dakikadır (`gdelt_titles._read`). Denenip bırakılan: eski paketi okurken saati günün başına
  çekmek; gece yarısından sonra görülen ama gerçekten önceki akşam çıkan haberi (31 Ocak 2024 Fed kararı) bir gün geç yazıyordu.
- **Gereken adım:** birleşince beş yıllık paket yeniden toplanmalı (`haber-paketi.yml`, `ilk` = 2021-12-27, yaklaşık 3 saat). O zamana kadar
  ekranda satırların yaklaşık yirmide biri bir gün erken görünür.

## Test

`tests/test_news_effects.py`, `tests/test_news_day.py`, `tests/test_market_names.py`, `tests/test_five_years.py`.

## Son incelemede düzeltilenler

- ABD bilançosunun günü: takvim ile SEC bildirimi bir gün ayrıysa şirketin kendisinin daha çok oynadığı gün; geç gelen bildirim saati bilinmeyen
  bilançonun ertesi gün denetimini kapatmaz. Gerçek takvimle ölçülemedi: Yahoo'nun takvimi buluttan okunamıyor.
- Olay penceresi açıkken geri tuşuna basınca ekran kilitleniyordu. Haber dosyalarından biri inmeyince ötekiler artık durur.
- "Hisseleri değer kazandı" sözü sektör hareketi sayılır.
