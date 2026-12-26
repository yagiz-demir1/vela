# G-1603 · Grafikteki "!" işaretleri Olaylar listesinden

Grafikteki "!" düğmesi artık haber arşivinin önemli başlıklarını değil, Olaylar ekranındaki 71 kaydı (savaş, kriz, seçim)
gösterir. İşarete basınca kaydın adı, tarihi ve kısa açıklaması çıkar; "Olaylar'da aç" aynı kaydı Olaylar ekranında açar.
Düğme varsayılan kapalıdır. Aynı muma düşen olaylar üst üste dizilir ve tek kutuda listelenir.

Neden: arşiv 13.12.2026'da başladığı için işaretler son iki haftaya yığılıyordu, neredeyse her güne düşüyordu.

## Karar: işaretler her sembolde aynı
Arşivde başka ülkenin iç haberi atılıyordu. Listede yalnız dünya çapındaki olaylar ve büyük ülke seçimleri var; süzgeç
gerekmez. Seçimler mor ve köşeli işaretle ayrılır (Olaylar ekranındaki gibi).

## Karar: kaldırılanlar
- `GET /api/news/archive/marks`, `news_api.symbol_regions` ve "arşiv için giriş yap" uyarısı: liste programla gelir, giriş
  gerekmez. Bunların testleri de kalktı; yerlerine `tests/tarayici/test_grafik_olaylari.py` (10) geldi.
- Günlük önemli haberler Haberler → Haber arşivi'nde duruyor.

Düğmenin eski kayıt adı (`vela.haberler.arsivIsaretleri`) bilerek kaldı: açmış olanın seçimi kaybolmaz.
