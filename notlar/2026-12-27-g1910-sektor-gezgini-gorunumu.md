# G-1910 · Sektör gezgininin yeni görünümü

Sayfa onaylanan taslağa göre Ekonomik takvimin ve Strateji atölyesinin diline geçti: üstte ülkeler ve endeksler, altında ince
çizgilerle sektörler; sol sütunlar, çerçeveler ve tablo kalktı. Hiçbir işlev kaldırılmadı.

- Her şirket sektör satırında bir noktadır. Rengi, içinde olduğu en dar endekstir (BIST 30, BIST 100'den önce gelir).
- Sektöre basınca şirketleri altında kayarak açılır (`slide`, `js/row-summary.js`). "Şirketler" ve arama düz listeyi gösterir.
- "Hepsi" satırları yok: seçili endekse ya da sektöre yeniden basmak süzgeci kaldırır.
- Arama artık seçili sektörle değil, yalnız ülke ve endeksle sınırlıdır (düz listede sektör sütunu var).
- Saklanan seçime (`vela.gezgin`) görünüm eklendi; eski kayıtlar açılmaya devam eder.

Öneride düşen `test_waiting_for_the_ai_stops_when_the_user_moves_on` bu sayfayla ilgisizdi: tablonun yazısını, açık özetin ayrı
istekle gelen düğmeleri yüklenmeden alıyordu. Cevap 1,5 saniye geciktirilince aynı hata çıktı; test artık özeti bekler.
