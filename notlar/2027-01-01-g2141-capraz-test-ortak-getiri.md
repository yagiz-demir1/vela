# G-2141 · Çapraz test: ortak getiri ve sembollerin en az %60'ı

"Genele yayılıyor" için iki şart: sembollerin aynı riskteki al-tut'un üstünde kalan haftalık getirilerinin ortalaması tek bir şans
testini geçer (en çok %5) ve sembollerin en az %60'ının yıllık farkı artıdadır (`validation/cross_symbol.py`). Çapraz test sayfası,
strateji testi, rapor ve sonuç geçmişi aynı özeti kullanır; "etkin sembol sayısı" kalktı. Eski kayıtlar eski yazısıyla görünür.

## Karar (kullanıcı onayı, 01.01.2027)
Eski ölçü (ham Sharpe'ta yenen sembol payı ve etkin sayı) ortalama benzerlik 0,22'yi aşınca hiçbir stratejiyi geçiremiyordu: 40 sembolün
hepsinde avantajlı strateji bile %0. Yalnız ortak getiri seçeneği elendi: 4 sembolün kazancı 40 sembollük listeyi geçirirdi.

Yapay veride ölçüm (40 sembol, 10 yıl; avantajsızda 400, avantajlıda 200 deneme):

| Durum | Yayılıyor |
|---|---|
| Avantaj yok; yükselen, yatay, düşen piyasa | %2,5 (ayrı girişlerde %1) |
| Ortak girişli, yılda %3 avantaj | %26,5 |
| Ortak girişli, yılda %6 avantaj | %73,5 |
| Avantaj yalnız 4 sembolde | %10,5 |

- Haftada verisi olan sembol azsa o hafta o kadar az ağırlık taşır (toplam, bütün sembollerin sayısına bölünür).
- Al-tut'un aynısı olan sembol 0 farkla sayılır; 52 haftadan kısa geçmiş sayılmaz.

## Kalan
Biten strateji testlerinin çapraz hükmü eski kuralla kalır ve yeniden koşmaz; aynı strateji ancak kodu ya da ayarı değişince yeniden sınanır.

Aynı öneride, 834 incelemesinden iki küçük düzeltme: final p'sinde aşan örneklemler her yöntemde ayrı toplanır (karışık toplam p'yi biraz şişiriyordu); parametre satırı az işlem yapan ayarı "al-tut'un gerisinde" diye göstermez.
