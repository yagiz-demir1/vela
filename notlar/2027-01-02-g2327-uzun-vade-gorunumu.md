# G-2327 · Uzun Vade'nin kendi görünümü

İstek (Yağız, 02.01.2027): ayrı bir bölümde olduğu hissedilsin ama "boyut atlamasın"; açık sayfa resminin yapısı, koyuya
yakın tema, daha basit yapı. Resim kartla onaylandı ("Evet, kodla").

- Dört sayfa kutulara bölündü; zemin Strateji'den bir ton ayrı. Renkler tema değişkenlerinden türer, yedi temada da çalışır.
- **Sepet:** solda sepetin büyümesi (10.000 bir kez, aylık para yok), sağda paylar ve renkli şerit. Büyüme Geçmiş'in
  hesabını kullanır (`/api/baskets/history`, aynı dengeleme); yeni sunucu kodu yok. İmleç o günün değerini yazar.
- **Kaydet / Geçmişte dene:** yalnız işe yarayanı görünür.
- **Kapalı başlayanlar:** Sepet'te Risk, Geçmiş'te Ayrıntılar (karşılaştırma, zirveden uzaklık, aylar, düşüşler). Hiçbir
  sayı kaldırılmadı; tür ve para birimi varlık adının yanına geçti.
- Kapalı kutuda grafiğin eni sıfır olduğu için "Zirveden uzaklık" kutu açılınca çizilir.

Testler: `tests/tarayici/test_uzun_vade_gorunumu.py`; taşınan alanlar için `test_sepet_gecmisi.py` güncellendi.

CI'da bir kez düşen `test_gecmis_ayrintisi.py` testi de düzeltildi: geçmiş listesi yenilenmeden raporu açıyordu (liste 1,5 sn
geciktirilince aynı hata çıktı; artık yeni kaydı bekliyor). Test zayıflatılmadı.
