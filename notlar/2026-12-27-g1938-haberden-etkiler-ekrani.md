# G-1938, G-1939, G-1940, G-1941, G-1942, G-1943 · Nedensellik haberden başlar: Etkiler ekranı

Nedensellik artık yalnız bir sembol aramasıyla açılır. Etkiler sekmesi haber paketinin (`kayit/haber-konu`, G-1937) seçtiği olayları
oynanabilen fiyat grafiğinde ve yıl yıl kutularda gösterir; eski blok görünümü "Sert hareketler" sekmesindedir.

- `news_effects` (G-1938): olayın işlem günü, o günkü hareket ve şirket, sektör, borsa payları.
- `news_files` (G-1939): sembolün ve alanlarının dosyasını indirir, 12 saat saklar.
- Grafik ve kutular (G-1940), büyüyen olay penceresi (G-1941), arama kapısı (G-1942).
- `market_reasons` (G-1943): borsayı sarsan 62 kaydın adı ve basının gösterdiği sebep, üç dilde ve kaynağıyla (`static/piyasa-sebepleri.json`).

## Karar: sıra borsa, sektör, şirket
Bir haber en geniş katmanında bir kez yazılır. Böylece her hissede aynı borsa olayının o hisseyi ne kadar oynattığı da görülür.

## Karar: sebep ya basının cümlesidir ya elle yazılır
Günlük haberde sebep yalnız haberin kendi cümlesiyle, tırnak içinde verilir; yoksa "Haberlerde sebep yazmıyor" denir. Büyük borsa günlerinde
haber cümlesi çoğu kez sebebi taşımadığı için bu günler kaynaktan okunup bir kez elle yazıldı. Ekran onları "Haberlere göre" diye verir,
"neden oldu" demez. Yazılan gün, o günün borsa haberlerinin yerine geçer. Program cümle kurmaz, ücretli yapay zekâ kullanılmaz.

Elenen: sebebi o gün en çok yazılan başlıktan çıkarmak. Sınavda 29 günün 7'sinde sebep ilk iki olay arasında değildi.

## Kalan
- Basında açık sebebi bulunmayan büyük günler listede yoktur (ör. BIST 03.10.2022, 17.10.2022, 19.02.2026).
- İngiltere ve Japonya'da yalnız küresel günler yazılıdır.
- Arama yalnız hisseleri ölçer; endeks, emtia ve sektör ayrı iştir. MCP araçları yeni olayları henüz okumaz.
- Paketin kaynağında 15.06–01.07.2025 dosyaları yoktur; o günlerde yalnız elle yazılan olay görünür.
