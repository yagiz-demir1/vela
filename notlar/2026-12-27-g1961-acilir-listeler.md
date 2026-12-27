# G-1961 · Açılır listeler uygulamanın kendi görünümünde

Programdaki bütün `<select>` listeleri sistemin düz listesi yerine temanın renklerinde, yuvarlak köşeli bir menüyle açılır.
Değişiklik yalnız `css/app.css`tedir (`appearance: base-select`): seçim, klavye ve "change" olayı aynı kalır, sayfa kodu değişmedi.

## Karar: yeni liste ayrı stil istemez
Yeni bir `<select>` görünümü kendiliğinden alır; sayfaya özel açılır liste kodu yazılmaz. Elenen seçenek: her liste için
JavaScript'le menü çizmek (56 liste, klavye ve erişilebilirlik yeniden yazılırdı).

Kapalı kutu artık en uzun seçeneğe göre değil seçili ada göre genişler. Eski tarayıcı kuralı atlar, eski liste açılır.
