# G-1295 · Portföy hesabının maliyet ve nakitten bağımsız kısmı bir kez yapılsın

Bir adayın değerlendirmesi portföy hesabını (`run_portfolio`) aynı fiyat ve ağırlık tablosuyla birkaç kez çalıştırır:
asıl ölçüm, iki kat maliyet ve atölyede bunların öteki nakit varsayımıyla yinelenmesi (strateji için dört, al-tut için
dört çağrı, bir de "en iyi işlemler olmadan"). Çağrılar arasında değişen yalnız maliyet ve nakittir; ağırlık
kontrolleri, günlük fiyat değişimleri, portföyün günlük getirisi ve ağırlık değişimleri (devir) aynıdır ama her çağrıda
yeniden hesaplanıyordu. Artık `run_portfolio(shared=…)` bu kısmı verilen sözlükte saklar; değerlendirme strateji ve
al-tut için birer sözlük tutar (`engine/portfolio.py`, `research/evaluate.py`). Vadeli sembol yokken sütun adları da
aranmaz. G-1294'ün iki yardımcısı (`once`, `same_inputs`) motor da kullandığı için `engine/shared.py`'ye taşındı.

Sonuçlar bit bit aynı (eski ve yeni kod yan yana, 25 iş, iki tur). Bir adayın değerlendirmesi (6.500 gün, en kısa
süre): 90 sembol 378 → 294 ms, üyelikle 440 → 348 ms, piyasa koşullarıyla 348 → 298 ms, açılışla işlemde 1,66 → 1,48 sn,
karışık para biriminde 467 → 415 ms; 5 sembol 47 → 40 ms; tek sembol 30 → 27 ms. Tek test, toplu test, portföy ve
faktör testi ölçüm gürültüsü içinde aynı (±%6).
İş sayısı: bir adayın değerlendirmesinde portföy hazırlığı 9 → 3 (tek ölçümde 5 → 3, katmanlı stratejide 2 → 1).

## Karar: saklanan kısım maliyet, nakit ve vadeli sembollerden bağımsızdır
Sözlükte yalnız şunlar durur: kontrollerin yapıldığı, günün ağırlıkları, ağırlıkların günlük mutlak değişimi (gün ×
varlık), portföyün günlük getirisi ve tek oranlı maliyet için toplam devir. Maliyet oranı, nakit ve boştaki pay her
çağrıda eski sırayla yeniden hesaplanır; böylece aynı sözlük başka maliyet, başka nakit ve başka vadeli sembol
listesiyle kullanılabilir. Hata veren hesap saklanmaz: bozuk ağırlık tablosu her çağrıda reddedilir. Hazırlık
yeniden hesaplanmadığı için onun uyarısı (ör. sıfır fiyatta bölme) yinelenen çağrıda yeniden verilmez.
Elenen: günlük fiyat değişimlerini strateji ve al-tut arasında da paylaşmak (iki tablo daha tutmak gerekir, kazanç
90 sembolde yaklaşık %2) ve hazırlığı ayrı bir nesneyle önceden kurmak (hata ve uyarı sırası değişirdi: bugün nakit
ve maliyet hataları hesaptan önce verilir).

## Karar: sözlük başına bir tablo çifti
`shared` ilk kullanıldığı `closes` ve `weights` nesnelerine aittir; başka tabloyla ValueError (`same_inputs`,
kimlikle). Sözlük kullanılırken tablolar değiştirilmemelidir: saklanan diziler tabloların belleğine bakar. Bellek:
sözlük başına bir gün × varlık dizisi (500 sembol, 6.500 günde 26 MB), değerlendirme bitince bırakılır.

## Kalan
- `net_trade_returns` asıl ölçümde "en iyi işlemler olmadan" için bir kez daha hesaplanıyor (nakde bağlı).
- `sortino`, `yearly_returns`, `walk_forward_splits` değerlendirme başına birden çok kez çağrılıyor.
- Günlük fiyat değişiminde boş değer doldurma (`nan_to_num`) üç geçiş yapıyor; hazırlığın yaklaşık yarısı.
