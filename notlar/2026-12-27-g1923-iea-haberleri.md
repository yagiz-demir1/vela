# G-1923, G-1924 · IEA haberleri ve emtiayı belirleyen kurumlar

Uluslararası Enerji Ajansı (IEA) akış yayımlamıyor; `vela.data.iea` haber listesinin ilk sayfasını çalışma başına tek istekle okur
(robots.txt izin veriyor, metinler CC BY 4.0: satır kurumun adını ve haberin tam adresini taşır). Yalnız `/news/`, yorum yazıları değil.
Sayfa saat vermez, yalnız gün bilinir (`news.DAY_ONLY`). Okuyucu sayfanın metin sırasına göre yazıldı; ham HTML görülmedi,
GitHub makinesinden denenmedi. Biçim tutmazsa tarama sağlığında "akışta okunabilen başlık yok" görünür.

## Karar: IEA, EIA, OPEC ve Dünya Altın Konseyi haberi önemsiz denince de saklanır (G-1924)
Arz fazlası ve talep tahmini petrolü oynatır, ama model tahmine "yorum:beklenti, önemsiz" der ve G-1656'dan beri önemsiz başlık
saklanmıyordu. IEA ile EIA'nın kendi başlıkları ve adında bu kurumlar geçen basın başlıkları artık `important` "0" ile saklanır.
Ölçüm (13–26.12): 12 günde 32 başlık, günde ~3. Elenen seçenek: istemi değiştirmek (tür doğruluğu yeniden ücretli ölçülürdü).

## Kalan
Nedensellik ekranı haberi bugün yalnız başlıkta şirket adı geçerse gösteriyor (`block_sources.headlines`): petrol ve sektör
bloklarına bu haberleri bağlamak ayrı iş. IEA'nın aylık Petrol Piyasası Raporu'nun metni CC BY dışındadır; rapor haberi basından gelir.
