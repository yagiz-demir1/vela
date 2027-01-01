# G-2129 · Portföyde payları her gün eşitlemek maliyet öder

Portföy motoru payları her gün hedefte tutar. Fiyat payı kaydırınca geri çekmek için yapılan alım satım bugüne kadar
bedavaydı: maliyet yalnız hedef değişince yazılıyordu. Artık maliyet, kapanışta gerçekten alınıp satılan tutardan hesaplanır.
Örnek: %50/%50, biri +%10 → paylar %52,4 ve %47,6 olur; eşitlemek için sermayenin %4,76'sı işlem görür.

- Hesap `engine/rebalancing.py`; strateji ve al-tut kıyası aynı motordan geçer, ikisi de öder.
- Katmanlı strateji (`research/layered.py`) kendi hesabını tutuyordu, orada da eklendi; yoksa kıyası öder, kendisi ödemezdi.
- Yarım günlük ve saatlik adımlarda dengeleme günde bir kez, son adımda sayılır. Her adımda sayılsaydı aynı pozisyon
  saatlik testte al-tuttan pahalıya gelirdi.
- Kâr faktörü ve "en iyi 5 işlem olmasaydı" ölçümü de aynı maliyeti işlemlere yazar; karmada payların
  kayması stratejinin değil bütün hesabın getirisine göredir.
- Maliyet 0 iken, sermayenin tamamı tek varlıktayken ve tek sembollü testte sonuç değişmedi.

Ölçüm (2013 – 28.11.2024, yıllık getiri, puan; son dönem açılmadı):

| Liste, maliyet | Al-tut kıyası | 50 günlük ortalama üstünde tut | 20/100 ortalama |
|---|---|---|---|
| BIST 30 hisse, 20 bp | 36,67 → 35,77 | 22,41 → 21,99 | 23,15 → 22,61 |
| ABD 30 hisse, 5 bp | 14,80 → 14,68 | 6,46 → 6,41 | 6,34 → 6,27 |

Kıyas hep yatırımda olduğu için stratejiden fazla öder: stratejinin kıyasa göre farkı 0,05–0,46 puan iyileşti.
Hız: 90 sembol, 6.500 günlük değerlendirme 107 → 127 ms.

Sonuç geçmişi: damgasız (G-2123'ten önceki), maliyetli ve birden çok sembollü portföy kayıtları "eski veri" işaretini ve nedenini
taşır. Hazır şablon taraması yalnız bu neden için eski denemeyi yinelemez: fark küçük, her ölçüm yeni bir denemedir.

## Karar: eski hesabı bekleyen testler yeni kurala çevrildi
Hız testlerindeki yalın karşılaştırma kodu (G-1292, G-1296), iki kabul testinin elle hesabı (G-059, G-121) ve "hedef
değişmezse maliyet yok" kuralı (G-2127) bedava dengelemeyi doğru sayıyordu. Aynı sıkılıkla (bit bit, elle hesap) yeni kurala
göre yazıldılar. Bağımsız kanıt: adet ve nakit tutan ayrı bir hesap, 12 rastgele portföyde aynı eğriyi verir.

## Bilinen sınır
- Tek sembolde sabit %50 gibi kesirli pozisyon hâlâ bedava dengelenir; bu iş yalnız portföy içindi.
- Borsası o gün kapalı sembolün payı da o gün eşitlenmiş sayılır.
- Kıyas gerçek bir "al ve dokunma" değil, her gün eşit tutulan listedir; maliyeti bu yüzden görünür.
- Damga ile bu kural aynı sürümde yayımlanmalı: arada sürüm çıksaydı damgalı eski hesap işaretsiz kalırdı.
