# G-1296 · İşlem kazançlarının nakde bağlı olmayan kısmı bir kez hesaplansın

Bir adayın değerlendirmesi işlem kazançlarını (`vela/metrics/trades.py`) aynı fiyat, ağırlık ve maliyetle iki kez
hesaplıyordu: kâr faktörü için (nakitsiz) ve "en iyi 5 işlem olmasaydı" ölçümü için (boştaki paranın faiziyle). İkisi
arasında değişen yalnız nakittir. Artık `net_trade_returns(shared=…)` ve `without_best_trades(shared=…)` ortak kısmı
(gün × varlık işlem maliyeti, günlük fiyat katkısı, taşınan ağırlıklar, işlemlerin ilk ve son günleri) verilen sözlükte
saklar; değerlendirme ikisine aynı sözlüğü ve aynı maliyet nesnesini verir (`research/evaluate.py`). Nakit ve ödünç
maliyeti olmayan çağrının kazançları da saklanır: faizsiz ölçümde ikinci hesap hiç yapılmaz.

Sonuçlar bit bit aynı (eski ve yeni kod yan yana, 25 iş, iki tur). Bir adayın değerlendirmesi (6.500 gün, en kısa
süre; eski ve yeni kod kısa aralıklarla sırayla, altı çift): 90 sembol 306 → 271 ms, üyelikle 368 → 338 ms, piyasa
koşullarıyla 309 → 248 ms, karışık para biriminde faizsiz 332 → 291 ms; 5 sembol 44 → 41 ms; tek sembol 28 → 27 ms.
Makine bu saatlerde turdan tura ±%30 oynadı; küçük listelerdeki fark gürültünün içinde.
İş sayısı: aday başına ortak kısım ve işlem günleri 2 → 1; kazanç hesabı faizli ölçümde 2 (ikincisi yalnız nakde
bağlı kısım), faizsiz ölçümde 2 → 1.

## Karar: ortak kısım maliyeti içerir, nakdi ve ödüncü içermez
Saklananlar `closes`, `weights` ve `cost_rate` nesnelerine aittir (`same_inputs`, kimlikle): başka tabloyla ya da başka
maliyet nesnesiyle ValueError. Bu yüzden değerlendirme maliyet oranını bir kez kurar (`trade_cost`) ve iki hesaba aynı
nesneyi verir; aynı değerde ayrı bir sayı da reddedilir. Nakit, ödünç maliyeti ve vadeli semboller her çağrıda eski
sırayla uygulanır; saklanan diziler değiştirilmez (yeni dizi üretilir). Hata ve uyarı sırası eskisiyle aynıdır;
hazırlık yeniden hesaplanmadığı için onun uyarısı (ör. sıfır fiyatta bölme) yinelenen çağrıda yeniden verilmez.
Bellek: sözlükte iki gün × varlık dizisi (500 sembol, 6.500 günde 52 MB), değerlendirme bitince bırakılır.
Elenen: maliyetten bağımsız daha küçük bir ortak kısım (maliyet çarpımları her çağrıda yinelenirdi, değerlendirmede
maliyet zaten tektir) ve kazanç hesabını daha az geçici diziyle yazmak (ölçüldü: çağrı başına 0,4–1,7 ms, kodun
okunurluğuna değmedi).

## Karar: işlem kazançlarının sözlüğü portföy hesabınınkinden ayrıdır
`evaluate_candidate` üç sözlük tutar: strateji portföyü, al-tut portföyü (G-1295) ve işlem kazançları. Portföy hesabı
da günlük fiyat değişimini ve ağırlık değişimini hesaplar ama iki modülün saklananlarını birbirine bağlamak kazanca
değmedi (90 sembolde yaklaşık %2) ve birinin değişmesi ötekini sessizce bozabilirdi.

## Kalan
- Sembol dökümü (`symbol_breakdown`) 90 sembolde sürenin beşte biri: sembol başına tablo işlemleri ve isabet oranı.
- Faiz dosyaları her değerlendirmede diskten okunuyor (tek sembolde sürenin %17'si).
- `sortino`, `yearly_returns`, `walk_forward_splits` değerlendirme başına birden çok kez çağrılıyor.
