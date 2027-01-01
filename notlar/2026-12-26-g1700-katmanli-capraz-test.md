# G-1700, G-1701 · Çapraz ve toplu test katmanlı stratejiyi ölçer; ölçülemeyen baştan söylenir

**Sorun:** `[spot(...)]` döndüren bir strateji Çapraz testte her liste için ayrı ayrı reddediliyordu: ret ancak listenin
bütün verisi okunduktan sonra geliyor, sayfa kalan listelere devam ediyor ve boş tablolar gösteriyordu.

- **G-1701:** `/api/strategy/batch` (çapraz ve toplu) katmanları kabul eder. Her sembol tek sembol testinin hesabıyla
  (`account_for`, `LayeredBook`) ölçülür; `tests/test_layers_batch.py` ikisinin aynı sayıyı verdiğini denetler.
- **G-1700:** `web/strategy_support.py` bölümün bir kodu ölçüp ölçemeyeceğini kod çalıştırmadan söyler
  (`POST /api/strategy/support`). Çapraz test seçim anında (Sonuç geçmişinden gelirken de) sorar: tek mesaj, pasif düğme,
  gizli tablo. Toplu test, karma ve bugünkü durum aynı denetimi veri indirmeden önce yapar; "Karşılaştır" hiçbirini
  çalıştırmadan söyler.

## Karar: eksik oynaklık ya da faiz tahminle doldurulmaz
Opsiyonda oynaklık endeksi, vadelide politika faizi olmayan sembol "ölçülemedi" diye sayılır ve deneme sayılmaz. Kodda
`oynaklik=g.hv(30)` verilirse her sembol ölçülür.

## Karar: işlem zamanı katmanlıda kapanıştır
Tek sembol testindeki gibi: "ertesi gün açılışı" seçiliyse ertesi günün kapanışı kullanılır, boştaki para hep faiz kazanır.

## Kalan
Açılışta, gün içinde ya da gecelik işlem yapan strateji (`zaman=...`) hâlâ çapraz ve toplu testte ölçülemez. Karma ve
bugünkü durum katmanlıyı ölçemez.
