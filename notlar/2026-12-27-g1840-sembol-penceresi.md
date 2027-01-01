# G-1840, G-1841, G-1842 · Bölümlü sembol penceresi

"Sembol ara"ya basınca gösterge penceresine benzeyen bir pencere açılır: Hisseler, Endeksler, Emtia, Döviz, Faiz, Kripto, Fonlar.

- G-1840: solda bölümler, sağda yalnız seçilen bölüm (1.408 hisse tek listede kaydırılamaz). Hisseler pazara, sonra endekse bölünür.
- G-1841: yazınca bütün bölümlerde arar; en iyi eşleşme seçili gelir, Enter açar (yazım hatası tahmini seçili gelmez). Tam ad öne geçti ("altın" → Altın, Altınay değil).
  Seçili dildeki adla da Türkçe adla da bulunur. Aynı sıralama rakip karşılaştırma ve liste menüsündeki önerilerde de geçerlidir.
- G-1842: oklar, Enter, Esc; `/api/symbols` endeks ve tahvilde `country` de verir.

## Karar: tek arama kutusu
Pencerenin kendi kutusu yok: üst çubuktaki `#sembol-ara` açılınca CSS ile pencerenin başına taşınır. İki kutu olsaydı odak
değişirken ilk harfler kaybolabilirdi. Pencerenin düğmeleri odak almaz.

## Kalan
Faiz bölümünde yalnız ABD'nin 4 getirisi var; resmî kaynaktan gelen öbür faiz serilerinin grafiği yok.
