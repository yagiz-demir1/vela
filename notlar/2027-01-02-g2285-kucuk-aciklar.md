# G-2285, G-2286, G-2287, G-2288 · Sürümden önceki küçük açıklar

- **G-2285 · #851'in üç notu.** Çevrilen açığa satışta sembol satırı eksi faizle −%100'ün altına inmez. "Eski veri" etiketi: sonradan
  başka değer verilen ad artık emir sayılmaz (koşul ya da döngü içindeki atama emri silmiş sayılmaz); ad araması bir kez yapılır.
- **G-2286 · Kur günün iki ayrı anında yazılıyordu.** Gün içi emirli ölçümde nakit ve emirli sembol kur farkını günün ilk adımında,
  o gün adımı olmayan sembol kapanışta alıyordu. Strateji karmasında ve liste testinin portföy özetinde sonuç yerel sonuç × kurdan
  3 yılda yaklaşık %0,04–0,1 sapıyordu. Artık adımı olmayan sembolün kendi parasındaki fiyatı taşınır (`fill_gaps`); eşitlik 1e-6.
  Yalnız başka para biriminde, faizli ve gün içi emirli testler değişir; fark küçük olduğu için eski kayıtlara etiket konmadı.
- **G-2287 · Kendi göstergesinde saatlik oran yüzdeliği.** `g.fk_yuzdelik()` (PD/DD ve FD/FAVÖK de) saatlik grafikte yalnız 2 yıllık
  saatlik geçmişe bakıyordu; hazır gösterge ise 10 yıllık günlük geçmişe. İkisi artık aynı: önceki günün günlük yüzdeliği. Saatlik
  tarama ve alarmlar da aynı mumları okur. Saatlik strateji testi yalnız kriptodadır, kayıtlı sonuç değişmez.
- **G-2288 · Vadelinin kapanışı gece kesin değildi.** Yahoo, 18:00'de (New York) başlayan yeni oturumun fiyatını gece yarısına kadar
  aynı günlük muma yazar; program 17:30'dan sonra o günü kesin sayıyordu. İleri günlükte (altın, petrol, Brent; 11–12.2026) oturum
  bitince ama gece yarısından önce yazılan 18 kapanışın 16'sı resmi kapanıştan farklı (en çok %3,2); 22 saat ve daha sonra yazılan 15
  kapanışın hepsi aynı.

## Karar: vadelide gün New York gece yarısından 30 dakika sonra kesinleşir
`market_close.is_final` yalnız `=F` sembollerinde değişti; oturumun bittiği an (`has_closed`, `close_time`) aynı. Sonuç: vadelide
alarm, kağıt takip, ileri günlük ve petrolü etken sayan Nedensellik günün kapanışını birkaç saat geç, ama doğru okur. İleri günlüğün erken yazılmış eski satırları
dosyada kalır, hesaba girmez (G-1069'daki kural).

## Kalan
- Gece yarısı ile 22 saat arasında yazılmış kayıt yok; kapanışın tam gece yarısında kesinleştiği ölçülmedi, yalnız öncesinin yanlış
  olduğu görüldü.
- Favorilerin bağımsız hesabından gelen iki aday hata değil: sembol satırı işlem maliyeti hariçtir (fark tam 10 bp × işlem yönü,
  rapor bunu yazar); sepette 2000 öncesinin kullanılmaması 23.12 kararından gelir (G-1033), göstergeleri ısıtması ayrı bir sorudur.
