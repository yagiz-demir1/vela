# G-1597 · Nedensellikte saatleri hizala: tepki ve öngörü ayrı

Nedensellik tablosunun bir satırında Tokyo kapanışı ile New York kapanışı yan yana durur. Motor S&P 500 düştükten sonraki ilk Tokyo
kapanışını "ertesi gün" sayıyor, haberin Tokyo'ya ulaşmasını öngörü sanıyordu. O hareketle işlem yapılamaz: alınabilecek ilk fiyat onu
zaten içerir.

`causal/clock.py` her (neden, hedef) çifti için olayın bilindiği an ile hedefin kapanışını sıralar. Hedef önce kapanıyorsa öngörü
penceresi bir gün kayar; ilk kapanışa kadarki hareket ayrıca `reaction` (tepki) olarak ölçülür. Zincir, ileri arama, derin arama ve
hedeften geri arama aynı kuralı kullanır.

Ölçüm (28.11.2024'e kadar, bulma 2017 sonuna kadar, doğrulama 2018'den sonra; hedeften geri derin arama):

| Hedef | "Destekleniyor" önce | sonra |
|---|---|---|
| Nikkei 225 | 20 | 0 |
| DAX | 11 | 0 |
| BIST 100 | 0 | 0 |
| NASDAQ-100 | 0 | 0 |

S&P 500 sert düşünce Nikkei'nin yükselme oranı: tepkide %18 (taban %52), öngörüde %55 (taban %52, p 0,36); 2018'den sonra %17 ve %52
(taban %53).

## Karar: saat bilinmiyorsa temkinli say
- Faiz, makro ve saatsiz kararlarda olay günün sonunda bilinir sayılır: öngörü ondan sonraki ilk kapanıştan başlar. Saati belli
  açıklamalar (`RELEASE_TIMES`) kendi saatini kullanır. Yaz saati haftalarında sıra değişirse geç olan alınır.
- Tarifteki `lag` değişmez, "ilk kapanıştan sonraki gün" diye okunur; tablodaki kayma `wait` alanındadır.
- Pencerenin başladığı gün hedef kapalıysa sonuç boştur: eldeki son kapanış olaydan öncedir, tepki öngörüye sızardı.
- Tepki listesi "destekleniyor" hükmü vermez ve deneme sayılmaz. Hedefle yarım saat içinde kapanan seriler listede yoktur; onlar
  olay günü birlikte harekettir.
- Kayıtlara `clock` alanı yazılır. Bu alanı olmayan ve kuralın değiştirdiği eski "destekleniyor" zincirleri "belirsiz" okunur.
  Elenen: eski kayıtları silmek ya da kendiliğinden yeniden ölçmek (deneme sayısı değişirdi).

## Kalan
Bulma ile doğrulama arasında boşluk ve kapalı son dönem kuralı sonraki iştir; varsayılan ayrım hâlâ 29.11.2024'tür.
