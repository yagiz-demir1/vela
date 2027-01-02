# G-2355 · Andrews çatalı, ok, serbest kalem

Üç yeni çizim aracı; "Çizgiler" menüsünün sonunda durur.

- Andrews çatalı: çıkış noktası ve iki uç. Orta çizgi iki ucun ortasından geçer, iki kenar ona paraleldir, hepsi uzar.
- Ok: başlangıç ve gösterdiği yer.
- Serbest kalem: basılı tutarak çizilir. Çizince kalem seçili kalır (yazı birkaç vuruştur), Esc bırakır.
- Kalem noktaları mumun zamanına oturmaz, iki mumun arasında kalabilir. İz kaydedilirken 1 piksel payla sadeleşir;
  en çok 400 nokta (sunucu daha uzununu kabul etmez). Tek tek noktaları tutulmaz, bütün iz taşınır.

Testler: `tests/js/drawings.test.mjs`, `tests/test_drawings.py`, `tests/tarayici/test_cizim_araclari.py`.
