# G-2040, G-2041 · Etkiler: borsa ve sektör hareketlerinin sebepleri

Etkiler'de borsanın ya da sektörün sert hareketi, günün haber paketinde sebep yoksa "sebep bulunamadı" diyordu. Artık iki kaynak daha var:

- **G-2040 son 5 yıl.** Haberi olmayan 905 sektör ve borsa dönemi ile 98 endeks günü için o günlerin bütün GDELT başlıkları arandı, bulunan
  başlıklar tek tek okundu. 670 sebep (324'ünde başlık hareketi kendisi anlatıyor) `static/alan-sebepleri.json` dosyasındadır (`area_reasons`): üç dilde kısa ad, basının başlığı, bağlantısı,
  saati. `sure`: başlık hareketi kendisi anlatıyor ("Haberlere göre"); değilse aynı günün, aynı yöndeki haberi ("Yapay zekâ yorumu").
- **G-2041 yeni günler.** Her gün toplanan kurum, emtia arzı ve savaş başlıklarından (`kayit/haber-kurum`) yalnız fiyatın yönünü kendisi
  söyleyenler tek küçük dosyaya (`alan-hareketi`) yazılır (`institution_moves`). Program onu indirir; o günkü pay aynı yönde olağan
  aralığından çıktıysa gösterir.

## Karar: sebep dönemin en az yarısını açıklamalı
Hissenin sert dönemi ile sebebin dönemi birebir aynı değildir. Sebep, sektörün o dönemdeki hareketinin en az yarısı kendi günlerine
düşüyorsa ve yönü aynıysa yazılır; birden çoksa en çoğunu açıklayan.

## Karar: kurum başlığı fiyatın adını ve yönünü birlikte yazmalı
En çok yazılan başlığı seçmek 237 sert dönemin yalnız birkaçında doğru haberi buldu. "Oil jumps as OPEC+ mulls cuts" alınır, "OPEC+ meets" alınmaz.

## Kalan
- Sebebi bulunamayan dönemler "sebep bulunamadı" der; çoğu küçük Türk ve Japon sektörleridir.
- GDELT'in 15.06–01.07.2025 günleri yoktur.
- Endeks, emtia ve sektörün kendisini aramak ayrı iştir (G-2050).
