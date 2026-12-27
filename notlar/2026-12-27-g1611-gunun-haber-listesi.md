# G-1611 · Günün kısa haber listesi, bağlı yapay zekâ okur

Günde yaklaşık 1.500 başlık geliyor. Yeni MCP aracı `news_today` bunlardan yalnız okumaya değer birkaç olayı verir
(`GET /api/news/candidates`, `vela.causal.daily_candidates`). Elemeyi kod yapar; içeriği kullanıcının kendi yapay zekâsı okur.

1. Sunucudaki tarama başlığı önemli saymış olmalı.
2. Aynı olayı en az 3 ayrı kuruluş yazmış olmalı.
3. İlgili hisse, endeks ya da emtia iki kapanış içinde son 60 günlük normalinin en az 2 katı oynamış olmalı.
4. Savaş, faiz kararı, darbe, temerrüt, banka batışı ve hükümet değişikliği fiyat oynamasa da kalır.

İlgili hisse, başlıkta adı geçen şirkettir (`vela.data.company_names`); şirket adı yoksa olay türünün emtiası ve bölgenin endeksi. Savaş,
enerji gibi emtiası olan türlerde şirket adı bulunsa da emtia ve endeks ölçülür: ad rastlantı olabilir ("USS Gerald R. Ford").
Şirketle ilgili magazin haberi ayrıca elenmez: önemli sayıldıysa öbür haberlerle aynı kurallardan geçer.

Ölçüm (16–24.12.2026, 9 gün, gerçek fiyat): önemli ve ≥3 kuruluş 199 olay, listede kalan 61 (günde 1–16, ortalama 6–7). 53'ü
4. kuraldan (40'ı silahlı çatışma), 8'i fiyat hareketinden. Haber olmasa da yaklaşık her 9 piyasadan biri 2 katı aşıyor; bu
yüzden cevap "hareketi bu haber yaptı" demez ve bunu yazar.

## Karar: sınır 3 kuruluş, 5 değil
5 kuruluş aynı günlerde 40 olay bırakıyor ama Avrupa Merkez Bankası'nın faiz
artırımını ve hissesi 3,9 kat oynayan Nissan birleşmesini atıyor.

## Karar: en çok 14 gün geriye, fiyat ve yön yok
Günler ayrılmış dönemdedir. Araç yalnız "normalin kaç katı" der; yön ve fiyat vermez, 14 günden eskiye gitmez. Böylece bu yoldan
geçmişe bakıp kural aranamaz.

## Kalan
Silahlı çatışma türü küçük olayları da alıyor; tür yanlışı da var (çip ihracatı yasası çatışma sayılmış). Tür kuralı değişmedi.
