# G-1595 · Sonuç geçmişinde aramanın bütün denemeleri

Atölye ve yapay zekâ bağlantısı testleri Sonuç geçmişinde zaten vardı (G-1190), ama parametre araması tek satırdır (en iyisi):
"fikir = 1…45" gibi 45 ayrı fikrin 44'ü sekmede okunamıyordu. Artık arama satırının ayrıntısında bütün denemeler tablo olarak durur
(en iyi Sharpe üstte, önce 50 satır, gerisi düğmeyle); her birinden raporu açılır. Eski aramalarda da çalışır.
Ortak parçalar (`search-runs.js`) Parametre arama sekmesiyle paylaşılır.

## Karar: denemeler ana listeye satır olarak eklenmez
Kayıt kopyalanmaz, deneme sayısı ve şans testi değişmez; ana liste de binlerce ayarla dolmaz. Elenen seçenek: her denemeyi
ana listede satır yapmak (5.000 kombinasyonluk aramada liste kullanılamaz olurdu).

## Karar: fikrin adı kodun yorumundan okunur
Tek sayı ayrı fikirleri seçiyorsa değerin yanındaki `# 8 Yılbaşı haftası` yorumu ad olarak gösterilir. En az 5 değer olmalı ve
her değerin liste öğesinin satır sonunda tam bir yorumu bulunmalı; yoksa yalnız `fikir = 8` yazar (yanlış ad göstermemek için).
