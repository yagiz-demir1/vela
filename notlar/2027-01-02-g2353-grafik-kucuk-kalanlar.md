# G-2353 · Grafikte küçük kalanlar

G-2340…2352 incelemesinden kalan küçük bulgular.

- Zaman dilimi değişince son mumun sağındaki profilin yeri, yeni aralık geçerli olduktan sonra (bir sonraki karede) açılır.
- "Son değer çizgisi" açılınca boyalı bölge göstergelerinin gizli kenar serileri çizgi almaz.
- Olay göstergesinin satırındaki işaret sayısı her imleç hareketinde yeniden hesaplanmaz.
- Tekrar oynatırken bir çizim seçilirse oynatma çubuğu yukarı kayar, çizim çubuğunun altında kalmaz.

Testler: `tests/tarayici/test_grafik_tekrar.py`, `tests/tarayici/test_gostergeler.py`.
