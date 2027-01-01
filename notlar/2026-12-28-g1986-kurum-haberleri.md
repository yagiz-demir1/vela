# G-1986 · Belirleyici kurumların haberleri, fiyat şartı olmadan

Beş yıllık haber paketi (`news_pack`) emtia haberini ancak başlık fiyat hareketini de anlatıyorsa alıyor; "IEA rekor fazla bekliyor"
bu yüzden dışarıda kalıyordu. Ölçüm: 2022–2026'nın bilinen 123 kurum açıklamasından 82'si (%67) pakette bulunuyordu (Dünya Altın Konseyi
1/10, USDA 0/4, EIA 3/7, IEA 12/21). Aynı 123 günün ham GDELT dosyasında kurum her seferinde anılıyor.

Yeni katman, 31 kurumu ya da işini anan her basın başlığını saklar (`vela.data.institution_names`, `vela.causal.institution_news`): saat (başlığın
dosyada ilk görüldüğü dakika), bağlantı, dil, yazan site sayısı. `haber-kurum.yml` her gün 03:40 UTC'de yeni günü ekler; ilk doldurma elle
başlatılır (`ilk`). Sonuç herkese açık `kayit/haber-kurum` dalında; yalnız GDELT kaynaklıdır, kurumların sitesi okunmaz.

Yeni kuralla 123 açıklamanın 123'ünde o gün kurumun başlığı bulundu. Kurallar aynı günlere bakılarak yazıldı: bu, görülmemiş günlerdeki
başarı değildir.

## Karar: site sayısı eşiği yok, kurum başına günde en çok 30 başlık
Altın Konseyi ve EIA haberlerinin çoğu GDELT'te tek sitede görünüyor; eşik koymak tam eksik olanı atardı. Büyük günlerde (Fed: 1.700 başlık)
en çok yazılan 30'u kalır, `titles` toplam sayıyı söyler: kesilen gün görünür.

## Karar: kısaltma tek başına yetmez
EIA, WGC, BOE, SNB, USDA, LME başka anlamlara da geliyor; yalnız konu sözü de geçerse sayılır. Açık ad tek başına yeter. "Tariffs", "US inflation", "yıllık enflasyon"
gibi kurumun işini anlatan başlıklar kurumun adı geçmese de alınır.

## Karar: yıl başına bir dosya
Beş yıl ~40 MB (117 günlük örnekten). Günlük iş yalnız içinde bulunulan yılı yeniden yazar ve gönderir; eski yıllar dalda aynı kalır.

## Kalan
- Program bu dalı henüz okumuyor; ekrana ve MCP'ye bağlamak ayrı iş.
- 15.06–01.07.2025 GDELT'te yok, doldurulamaz. Reuters ve Bloomberg'in kendi siteleri GDELT'te 2023'ten beri çok azaldı.
- Az sayıda yanlış eşleşme kalır (ör. başlıkta "Fed" fiil olarak).
