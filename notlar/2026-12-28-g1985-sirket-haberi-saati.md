# G-1985: Tarihi kaymış şirket haberlerinin doğru saati

**İstek (Yağız, 28.12):** "Yine her şeyi baştan arama. Bunlara odaklanıp hedefleyerek arama yap, tersten git."

- **Sorun:** paketin eski satırlarında saat sitenin yazdığıdır ve haberi bir gün erken gösterebilir (G-1948).
- **Aday:** şirketin kendi başına sert oynadığı günde (`company_events.alone`) yazılan, o gün bilançosu ya da önemli bildirimi olmayan haber; şirket ve
  gün başına en çok yazılan 2: 9.440 satır. Almanya, İngiltere ve Japonya'da bildirimler elimizde yok, orada bu eleme yapılamadı.
- **Şüpheli:** saati kendi gününden önce olan 490 satır, 383 gün. Aynı günlerde şirketin payının oynadığı 621 satır daha arandı (ek süre istemedi).
- **Çözüm:** başlık yalnız kendi gününün ve bir önceki günün kaynak dosyalarında arandı; ilk görüldüğü dakika `static/haber-saatleri.json`da,
  `news_times.corrected` paketi okurken onu yazar.
- **Denetimde bulunan hata:** ilk arama yalnız haberin paketteki gününe bakıyordu. Paket haberi, yeterince sitenin yazdığı günde tutar; 1.111 satırın 371'i bir gün
  önce de yazılmıştı ve seans içinde duyulan haber ertesi seansa kayıyordu. `haber-yorumlari.json`daki (G-1949) saatler de böyle düzeldi: 223'ün 18'i.
- **Sonuç:** 1.111 satırın hepsi bulundu. Doğru saatle 490 şüphelinin 224'ü şirketin sert oynadığı güne denk geliyor, 266'sı başka güne. Aday
  listesinin tamamında sert günde kalan 7.206 satır (5.735 şirket ve gün).
- **Karar:** paket baştan toplanmadı (3 saat) ve veri dalı değişmedi.

## Bilinen

- Günlük toplama (G-1948) saati yalnız kendi gününün dosyalarından yazar: bir gün önce seans içinde çıkıp ertesi gün eşiği geçen haber bir seans geç
  görünebilir. Ayrı iş.
- Bu 383 günün dışında kalan yaklaşık 1.200 şüpheli satır aranmadı: şirketin payı oynamış ama kendi başına sert değil ya da sebebi zaten elde.
- Şirket haberleri okunmadı: hareketi açıklayıp açıklamadıkları bilinmiyor.

**Testler:** `tests/test_news_times.py`, `tests/test_five_years.py` (saat API'de olayın gününü değiştirir).
