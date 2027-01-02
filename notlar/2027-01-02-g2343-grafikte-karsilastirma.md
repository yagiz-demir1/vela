# G-2343 · Grafikte karşılaştırma: sembolün üstüne sembol

Sol çubuktaki düğme sembol penceresini açar; en çok 4 sembol çizgi olarak grafiğin üstüne gelir. Solda her birinin ve ana
sembolün değişimi yazar. Seçim saklanır, açık sembol kendisiyle karşılaştırılmaz.

## İki ölçek
- **Aynı yüzde ölçeği** (varsayılan): hepsi ekrandaki ilk mumda %0'dan başlar, sağdaki eksende yüzde yazar.
- **Yeni fiyat ölçeği**: her sembol kendi fiyatıyla ve kendi ölçeğinde; ölçeği solda kendi renginde, son fiyatı sağ eksende.
  Kütüphanenin sol ekseni kullanılmadı: çizim alanını kaydırıyor, tek sembole yetiyor.

## Karar: kütüphanenin yüzde ekseni kullanılmaz, yalnız eksenin yazısı değişir
Öteki kapanışlar, ekrandaki ilk mumda ana fiyatla aynı noktadan başlayacak oranla çarpılır; kaydırınca başlangıç da kayar.
Elenen: kütüphanenin yüzde ekseni. Orada her çizgi kendi ilk değerine göre kayar; ortalamalar ve çizimler mumlara göre
yanlış yerde görünürdü.

## Karar: eksik günde son kapanış
Tatilleri farklı borsalarda o güne kadarki son kapanış kullanılır (günlükte en çok 10 gün), sonraki günün fiyatı değil.
Her sembol kendi parasındadır; ortak para için Grafik ayarları → para birimi.
