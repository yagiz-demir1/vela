# G-1830, G-1831, G-1832, G-1833, G-1834 · Ekonomik takvim: veri düzeltmeleri ve yeni ekran

- **G-1830:** BIS 23.12'den beri 503 veriyordu; son dört faiz kararı boş kaldı ve iş akışı yeşildi. Karar sonrası faiz artık
  bankanın kendi kaynağından okunur (Fed: FRED hedef aralığı, ECB: karar metni ve veri API'si, BoE: IUDBEDR, TCMB: 1 Hafta
  Repo tablosu, BoJ: ana sayfa). BIS yedektir.
- **G-1831:** ABD'nin 2027 açıklama günleri `calendar_dates.py`'de elle tutulur; FRED o dönemi yayımlayınca onunki
  geçer. Bir olayın ileri tarihi yoksa ya da değeri 6 gündür boşsa iş akışı kırmızı olur. İş akışı artık hafta sonu da çalışır.
- **G-1832:** 20.11.2025 ABD istihdam satırı Eylül 2025'tir (+119 bin); eski Ekim satırı birleştirmede atılır. Ekim 2026
  ABD enflasyonunda BLS yıllık değer yayımlamadı: ekranda "yıllık yok".
- **G-1833:** Yeni ekran: üstte beş bankanın faizi, solda renkli noktalı ay, sağda yaklaşan/geçmiş listesi; satıra basınca
  geçmişi açılır. "Beklenti" sütunu (hep boştu) ve ülke süzgeci kalktı.
- **G-1834:** Sayfadaki açıklamalar rehbere taşındı.

## Karar: TCMB ve BoJ'da "sabit" hemen yazılmaz
Bu iki sayfa yalnız faiz değişikliklerini gösterir. Karar günü değişiklik görünmüyorsa bu "sabit" de "sayfa henüz
güncellenmedi" de olabilir; TCMB'de 2, BoJ'da 4 gün beklenir. Değişiklik ise görünür görünmez yazılır.

TCMB ve BoE takvimi yeni yıla geçince eski toplantıları sildiği için boş kalan geçmiş kararlar eldeki dosyadan bulunur.

## Karar: Fed dosyada aralığın ortası, ekranda aralık
Eski satırlar ve öteki kullanıcılar bozulmasın diye dosya biçimi değişmedi (4,125); ekran ±0,125 ile "%4–4,25" yazar.

## Karar: 2024 ECB satırları mevduat faizine çevrildi
BIS 18.09.2024'e kadar ana refinansman faizini (4,5) veriyordu. Eski altı satır `CORRECTIONS` ile düzeltilir.

## Kalan
- 2025'in ABD istihdam değerleri ilk açıklanan değil, bugünkü (revize) seridendir; yalnız Eylül 2025 düzeltildi.
- `calendar_dates.py` Aralık 2027'de yenilenmeli (FRED 2028'i yayımlamazsa iş akışı kırmızı olur).
- `vela.data.rates_fetch` aynı BIS kaynağını kullanıyor; bu iş ona dokunmadı.
