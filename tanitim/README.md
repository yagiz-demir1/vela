# velmast.com tanıtım sayfası

- `python tanitim/build.py`: `tanitim/site/index.html` ve `tanitim/functions/download.js` üretir.
- Yayın elle yapılır (Cloudflare Pages, proje `velmast`): `tanitim/` içinden `wrangler pages deploy site`. Yağız onaylamadan yayınlanmaz.
- Görünüm: ana sayfa `build.py` içinde; 02.01.2027 imza görünümü `signature.css` + `signature.js`.
- Test: `tests/test_tanitim_sitesi.py` (geçici klasöre üretip denetler).
