# G-1949: Etkiler'de borsa ve sektör haberini yapay zekâ okudu, açıklamayan çıktı

**İstek (Yağız, 27.12):** "kalanları çıkaralım ve ilgili olanları alalım." Önce borsa ve sektör; şirket haberi sonra.

- **Kural:** `static/haber-yorumlari.json` okunmuş 223 haberi (153 borsa, 70 sektör) taşır: alan, gün, başlık, hareketin yönü ve üç dilde kısa sebep.
  `news_verdicts.UNTIL` gününe (26.12.2026) kadar borsa ve sektör katmanında yalnız bunlar kalır; sonraki günler okunmadı, bugünkü kod elemesiyle geçer.
- **Yön:** haber yalnız borsa ya da sektör açıkladığı yönde gittiyse görünür. "Teknoloji hisseleri düştü" haberi yükselen sektörün altına yazılmaz.
- **Ekran:** sebep "Yapay zekâ yorumu" adıyla yazar. "Haberlere göre" değil: başlığı okuyan yapay zekânın yorumudur, basının sözü değil.
- **Nasıl okundu:** borsada payı en çok oynayan 322 günün haberi: 153 açıklıyor, 48 belirsiz, 121 ilgisiz. Sektörde en az %1,5 oynanan günlerin en çok
  yazılan 654 başlığı ile kod elemesinden geçen 125 başlık: 70 açıklıyor. Belirsiz olan gösterilmez. Okuyan Claude'dur; ücretli çağrı yapılmadı.
- **Ölçü** (gerçek paket, bildirimler dahil): Apple 191 → 114 olay (borsa 126 → 52), THY 117 → 97 (borsa 52 → 32). Elle yazılan 62 borsa sebebi yerinde.

## Bilinen

- Borsada elenen başlık şirketin adını da taşıyorsa ve şirketin payı oynadıysa şirket katmanında görünebilir: borsayı açıklamaması şirketi açıklamadığını göstermez.
- Sebep yalnız başlıktan okundu; haberin tamamı okunmadı. İkinci bir okuyucu denetlemedi, yanlış payı ölçülmedi.
- Türkiye'nin sektör katmanı neredeyse boş: 70 sektör haberinin 1'i Türkiye'den (gayrimenkul).
- Şirket katmanı okunmadı: "THY 38 seferini iptal etti" gibi hareketi açıklamayan haber orada kalır.
- 26.12.2026'dan sonraki günler zamanla birikir; yeniden okununca dosyaya eklenir ve `UNTIL` ilerler.
- Paket yeniden toplanınca haberin günü bir gün kayabilir: eşleşme başlık ve ±2 günledir.

**Testler:** `tests/test_news_verdicts.py` (biçim, eleme, yön), `tests/test_five_years.py` (uçtan uca), `tests/tarayici/test_nedensellik_haber.py` (ekrandaki ad).
