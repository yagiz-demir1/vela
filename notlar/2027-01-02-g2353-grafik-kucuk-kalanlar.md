# G-2353 · Grafikte küçük kalanlar

G-2340…2352 incelemesinden kalan küçük bulgular.

- Zaman dilimi değişince son mumun sağındaki profilin yeri, yeni aralık geçerli olduktan sonra (bir sonraki karede) açılır.
- "Son değer çizgisi" açılınca boyalı bölge göstergelerinin gizli kenar serileri çizgi almaz.
- Olay göstergesinin satırındaki işaret sayısı her imleç hareketinde yeniden hesaplanmaz.
- Tekrar oynatırken bir çizim seçilirse oynatma çubuğu yukarı kayar, çizim çubuğunun altında kalmaz.

Testler: `tests/tarayici/test_grafik_tekrar.py`, `tests/tarayici/test_gostergeler.py`.

Giriş testi (`test_kapi_sayfasi.py`) GitHub'da bir kez düştü: dili, ayar betiği çalışmadan yazıyordu ve betik yeni kişinin
kutusuna geçerken siliyordu. Betik 1,5 saniye geciktirilince tekrarladı; test artık betiği bekliyor.
- Karşılaştırma açıkken grafik geçmişe kaydırılıp zaman dilimi değişince grafik boş kalabiliyordu: yükleme sırasında gelen imleç olayı, karşılaştırmanın eski başlangıcını daha kısa yeni mumlarda arıyordu. Artık `barsReady` bütün katmanlar yenilenince açılır ve imleç olayı ondan önce işlenmez (`app.js`, `chart-compare.js`). Test: `test_grafik_karsilastirma.py`.
