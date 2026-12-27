# G-1970, G-1971, G-1972, G-1973 · Ana ekranın ikinci yerleşimi: Pano

Ayarlar → Arayüz → Ana ekran → Yerleşim: "Klasik" (varsayılan, eskisi gibi) ya da "Pano". Seçim hemen uygulanır ve saklanır (`vela.yerlesim`).

- **G-1970** Yerleşim seçimi. Görünüş `app.css`'te `:root[data-yerlesim="pano"]` altında; `js/pano.js` yalnız birkaç öğeyi (sekmeler, mum
  boyları, Göstergeler, Hazır stratejiler, Kural kurucu) taşır ve klasiğe dönünce eski yerine koyar. Öğeler kopyalanmaz: kimlikler tektir.
- **G-1971** Liste solda, satırlar iki sıra, bir aylık küçük çizgiyle. Veri `/api/quotes?...&spark=1` (son 22 kapanış); klasik ekran bunu istemez.
- **G-1972** Üstte yedi piyasalık şerit; basınca grafiği açılır, beş dakikada bir yenilenir.
- **G-1973** Grafiğin üstünde sembol satırı (büyük fiyat). Grafik açıklaması adı ve değişimi tekrarlamaz; başka bir mumun üstüne gelince
  değişim yazar. Test sonucu yokken kod bütün genişliği alır, altı sonuç sayısı tek satırdadır.

## Karar: ana ekrana eklenen her öğe iki yerleşimde de denenir
`tests/tarayici/test_pano.py` klasik ekranda görünen her düğmenin Pano'da da göründüğünü denetler. Üst çubuğa ya da strateji
paneline yeni düğme eklenince bu test düşerse öğe Pano'da da yerleştirilir. Elenen seçenek: ikinci bir ana ekran sayfası (her
işlev iki kez yazılırdı).

## Kalan
Sembol satırındaki değişim, grafikteki son muma göredir (haftalık grafikte haftalık); listedeki değişim hep günlüktür.
