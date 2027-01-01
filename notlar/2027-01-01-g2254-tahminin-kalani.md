# G-2254, G-2255, G-2256, G-2257 · Nedensellik tahmini kalanı yazar, yalnız ekrandan kaydedilir

- G-2254: "Tam yansımamış" denen bağın tahmini hafta ortasında yazılınca beklenen, geçen haftanın sonuna göre kalıyordu; sonuç ise yazıldığı
  günden ölçülüyordu. Artık o güne kadarki hareket (borsadan fark) beklenenden düşülür.
- G-2255: Tahmin, soran kim olursa olsun kayda giriyordu. Artık yalnız ekran `record=true` gönderir; yapay zekânın ve toplu sorguların
  baktığı cevap aynıdır ama kaydedilmez.
- G-2256: Çapraz test, fikrin daha önce denendiği sembolleri iki yerde kaçırıyordu: ayarı adsız yazılmış kod
  (`@strateji("Ad", {"n": 20})`) ve yalnız portföy testinde denenmiş strateji. İkincisi için kolun kodu ve sembolleri `sleeve_symbols`
  tablosuna yazılır. Başka bir süsleyicinin parametresi artık kuraldan sayılır.
- G-2257: Yalnız dengeleme maliyeti düzelen (G-2249) şablon denemesi, şablon taramasında yeniden denenmez: her ölçüm bir denemedir. Rapor
  aramanın başka ayarına geçince "eski veri" yazısı kalır.

## Karar: kalan küçükse tahmin yazılmaz
Kalan, hissenin o sürede kendiliğinden oynadığı kadardan küçükse ya da ne kadarının olduğu ölçülemiyorsa tahmin yazılmaz (onaylandı,
01.01.2027). Eski satırlar değişmez: kayıt yalnız sona eklenir.

## Kalan
- Bu değişiklikten önceki portföy testlerinin kodu saklanmamıştı; çapraz test onları bilemez.
- Ertesi açılışta işlemde, işlem başına maliyet kaymayı açılıştan açılışa ölçer, sermaye eğrisi kapanışta geri çeker: küçük bir fark kalır.
- Sonuç dosyası okunamıyorsa çapraz test sonuç vermez: keşif sembolleri bilinmeden hüküm yanlış olurdu.
