# G-1618: Nedensellik → MCP ile incele

- **Düğme:** her bölümün sağ üstünde "MCP ile incele" (telefonda "MCP"). Açılan panel ekrandaki blok ya da soru için hazır metin verir; kullanıcı
  bağladığı yapay zekâya yapıştırır. Bağlı değilse Ayarlar › Entegrasyon'a götürür. Sitede yoktur (orada MCP yok).
- **Not:** yapay zekâ bulduğunu bloka yazar; açık sayfa 5 saniyede bir sorar (en çok 30 dakika) ve notu blokta gösterir. Kaynağı bulunamayan kartta
  "Yapay zekânın notu" ve sitenin adı görünür.
- **MCP araçları** (`ai_link/causes.py`): `stock_blocks` (bloklar ve bilinen kaynak türleri), `save_block_note`, `measure_cause` (Soru sor'un ölçümü);
  rehber konusu `causes`.
- Kayıt `ui/block_notes.py`: `veri/blok_notlari.json`, yedeğe girer. `GET /api/causality/{sembol}/notes`.

## Kararlar
- **Kaynaksız not kaydedilmez:** her kaynak internetteki bir sayfanın adresi olmalı. Program sayfanın içeriğini doğrulamaz; "?" ipucunda yazar.
- **Ayrılmış dönem:** yapay zekâ strateji de arayabildiği için bu dönemin bloklarında yalnız gün ve kaynak türü alır; yön, boy ve pay verilmez.
  `measure_cause` o dönemden önce durur. Hazır metinde de sayı yoktur. Blokun günleri verilir: haber aramak için gerekli, test o döneme zaten giremez.
- Bir blokun tek notu olur, yenisi eskisinin yerine geçer: yanlış not yeniden sorularak düzelir.
- Yazma yolu HTTP'de yoktur, yalnız anahtarlı MCP aracı yazar.
- Araç listesi 17.700'den 19.743 karaktere çıktı (üç yeni araç); `test_answers_stay_small` sınırı 19.800 oldu.

## Yan düzeltme
Telefonda sığmayan Strateji atölyesi sekmeleri bütün sayfayı yana kaydırıyordu; artık yalnız sekme çubuğu kayar.

## Testler
`tests/test_block_notes.py`, `tests/tarayici/test_nedensellik_mcp.py`.
