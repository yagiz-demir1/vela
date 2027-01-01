# G-1791: Nedensellik ekranı

Strateji atölyesinin son sekmesi: bir hisseyi son beş yılda ne oynattı. Solda hisse arama ve blok türleri, sağda fiyat grafiği (nokta = blok,
yer varsa yanında olayın adı), beş yılın payları ve yıl yıl blok kartları. "Sektörün blokları" aynı ekranı hissenin sektörüyle açar.

- `causality-blocks.js`: bloğun türü, başlığı, kaynağının yazısı; `causality-chart.js`: grafik; `causality.js`: sayfa.
- Veri G-1615'in cevabıdır; dünya olaylarının adı `olaylar.json`dan gelir.

## Kararlar
- **Ekranda açıklama satırı yok** (Yağız 27.12): anlatım rehberde, kısa tanımlar "?" ipucunda.
- Başlık yalnız ölçülen nedeni ya da şirketin o günkü haberini söyler; "neden oldu" yazılmaz. Haberi olmayan şirket bloğu "Nedeni belirsiz"dir.
- Kartın kaynağı başlığı tekrar etmez: başlık "Bilanço" ise kaynakta hisse başı kâr ve beklenti yazar.
- Grafikte yalnız herkesin tanıyacağı olay adlandırılır: yönetici değişikliği, satın alma, iflas, siber olay, seçim, dünya olayı, faiz, bilanço.
- İç sekmeler (Soru sor, Zincir…) kendi işleri bitince görünür; blok açılınca ne göstereceği G-1792'dir.

## Testler
`tests/js/causality-blocks.test.mjs`, `tests/tarayici/test_nedensellik_ekrani.py`.
