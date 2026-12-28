# G-1946 · Ne kadarı fiyatlandı: süre 1 ay açılır; 3 ve 6 ay yalnız etkinin o kadar sürdüğü veride

- **Neden:** 6 ay varsayılandı; Yağız: etki uzun sürmüyorsa çok uzun. Artık 1 hafta ve 1 ay her bağda var, 1 yıl kalktı.
- **3 ve 6 ay** ancak verinin 13 / 26 haftalık değişimi hissenin aynı haftalarındaki hareketiyle, bağın yönünde ve |t| > 3 ile
  ilişkiliyse sunucudan gelir (`linked.lasts`; son beş yıl, borsa çıkarılmış). 3 ayda sürmeyen 6 ayda sorulmaz.
- Toplamlar üst üste biner: belirsizlik Newey-West ile büyütülür, yoksa rastgele iki seri bağlı görünür.
- Bağ sektörden alındıysa süre de sektörden ölçülür. Süre görünmüyorsa "etki yok" değil, "sürdüğü ölçülemiyor" demektir.
- **Grafik** kısa sürede son 6 ayı, 3 ayda 1 yılı, 6 ayda 2 yılı gösterir ve sıfırdan başlar. Seçilen süre öteki veride yoksa 1 ay açılır.

## Ölçüm (18.12.2026'ya kadar)
"Ayırt edilemiyor" oranı, bağı olan aynı 402 hissenin en güçlü bağında, son 3 yılın 30 ayrı gününün ortalaması:
1 hafta %83, 1 ay %82, 3 ay %82, 6 ay %83. **Kısa süre daha iyi ayırt etmiyor**; kazanç yalnız güncelliktir. Nedeni: beklenen etki de
hissenin kendi oynaması da süreyle aynı hızda büyür. Sektörde de %77–79 (31 sektör); rehberdeki "sektör daha az gürültülü" sözü kalktı.

Etkinin süresi (|t| > 3, aynı hisseler): 1 ay %58, 3 ay %35, 6 ay %23. Hissenin kalan hareketi kaydırılıp veriden koparılınca
yanlışlıkla sürüyor görünen: 1 ay %1, 3 ay %2, 6 ay %4 (5.156 deneme).

Son kodla 500 hisse: 253'ünde bağ var; en güçlü bağda 3 ay %33, 6 ay %18 oranında gösterilir. Exxon–petrol 3 ay, THY–petrol yalnız 1 ay.

Testler: `tests/test_linked.py`, `tests/tarayici/test_nedensellik_fiyat.py`.
