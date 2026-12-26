# G-1715 · Düğme üzerine gelince ortadan dolar

Düğmelerin içi, üst menü çizgisi gibi ortadan iki yana 220 ms'de renkle dolar; imleç gidince ortaya kapanır.
Kapsam: `.dugme`, düğme grupları, grafik araç çubuğu (`.arac`), simge düğmesi. Üst menü düğmeleri, alt sekmeler ve
açılır menü satırları değişmedi. Yalnız `css/app.css` sonuna ek.

Seçili düğme (mum aralığı, çizim aracı, grafik ayarı, açık risk kuralı) "Test et" gibi dolu: `--vurgu` zemin.

## Karar: dolgu rengi çizgi renginden gelir
`--cizgi` %22 saydam (Ayarlar → Tema → Çizgi rengi); dolu (ana, seçili) düğmede yazı renginin %18'i, tehlikeli
düğmede `--hata-zemin`. Düğmeye `background:` kısaltmasıyla zemin veren kurallar dolguyu silmesin diye `!important`.
