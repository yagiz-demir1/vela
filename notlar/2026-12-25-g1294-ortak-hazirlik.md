# G-1294 · Atölyede iki nakit varsayımı ortak hazırlığı bir kez yapsın

Atölye her adayı iki kez ölçer: oturumun nakit varsayımıyla ve karşılaştırma (`alt`) için öteki varsayımla. İki ölçümde
fiyatların hizalanması, strateji ve al-tut ağırlıkları, işlem sayısı ve kâr faktörünün işlem getirileri aynıdır (nakde
bağlı değiller) ama ikişer kez hesaplanıyordu; faiz hesabı da sadece günleri öğrenmek için fiyatları üçüncü kez
hizalıyordu. Artık `evaluate_universe` bir `shared` sözlüğü açar; `portfolio_cash(shared=…)` ve iki
`evaluate_candidate(shared=…)` çağrısı hazırlığı oradan paylaşır (`research/evaluate.py`, `web/portfolio_measure.py`).

Sonuçlar bit bit aynı (eski ve yeni kod yan yana, 25 iş, ikişer tur). Bir adayın değerlendirmesi (6.500 gün, en kısa
süre): 90 sembol 464 → 343 ms, üyelikle 502 → 427 ms, piyasa koşullarıyla 499 → 348 ms, açılışla işlemde 1,77 → 1,61 sn,
karışık para biriminde 521 → 452 ms; 5 sembol 47 → 39 ms; tek sembol 31 → 28 ms. İş sayısı: hizalama 3 → 1 (adımlı
ölçümde 5 → 2), ağırlıklar 2 → 1, al-tut ağırlıkları 2 → 1, işlem getirileri 2 → 1. Tek ölçüm yapan işler (tek test,
toplu test, portföy ve faktör testi) hazırlığı paylaşmaz; süreleri ölçüm gürültüsü içinde aynı (±%6).

## Karar: `shared` ilk kullanıldığı girdilere aittir, başka nesneyle kullanılırsa hata verir
`shared` içindeki hazırlık `frames`, `positions`, `cost_bps`, `steps` ve `member`'dan kurulur. Aynı sözlük bunlardan
biri başka bir nesneyken kullanılırsa ValueError: yanlış hazırlık sessizce kullanılmasın. Karşılaştırma kimlikledir
(`is`), eşitlikle değil: tabloları karşılaştırmak hazırlığın kendisinden pahalı olurdu. Sözlük çağrı başına açılır;
adaylar ya da istekler arasında saklanmaz.
Elenen: hazırlığı modül düzeyinde bellekte tutmak (girdiler büyük tablolar; anahtar üretmek pahalı, bellek sınırsız
büyürdü) ve hazırlığı `evaluate_universe`'te önceden hesaplayıp parametreyle vermek (hata sırası değişirdi: bugün işlem
getirileri portföy hesabından sonra, sadece gerekirse hesaplanıyor).

## Karar: paylaşılan yalnız nakde bağlı olmayan hazırlıktır
Portföy hesabı (`run_portfolio`), al-tut sonucu, kayan pencere ve en iyi işlemler nakit getirisine bağlıdır; iki ölçümde
farklıdır ve paylaşılmaz. Karışık para biriminde faizin sembollere paylaştırılması (`slots`) sadece faizli ölçümde
hesaplanır, zaten bir kezdir.

## Kalan
- Bir değerlendirmede `run_portfolio` 9 kez çağrılıyor (90 sembolde sürenin yaklaşık üçte biri); `net_trade_returns`
  asıl ölçümde "en iyi işlemler olmadan" için bir kez daha hesaplanıyor (nakde bağlı, bu işte paylaşılamadı).
- `sortino`, `yearly_returns`, `walk_forward_splits` değerlendirme başına birden çok kez çağrılıyor.
