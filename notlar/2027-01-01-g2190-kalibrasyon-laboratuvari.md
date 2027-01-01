# G-2190 · Şans testinin kalibrasyon laboratuvarı

`tests/kalibrasyon/laboratuvar.py`: avantajı bilinen sentetik dünyalar üretir, şans hesabının bunlarda kaç kez yanlış
"geçti" dediğini ve gömülü avantajı kaç kez bulduğunu sayar. Hızlı testler her öneride çalışır; program kodu değişmedi.

G-885'in hesabı donmuş kopya olarak durur, laboratuvar iki sapmasını yakalar (ilk 300 dünya, hedef en çok %5):
30 kısa (60 hafta) + 30 uzun (900 hafta) denemede %20,7; 520 haftanın yaklaşık 10'unda aktif tek denemede %13,3.
Eşit süreli ailede %6,0 [3,8–9,3], yani hedefle uyumlu.

## Karar: laboratuvar mühürlü çalışır
Hesap sırasında dosya, veritabanı ya da ağ açılırsa test düşer. Böylece kalibrasyon gerçek fiyatı, deneme sayacını ve
final dönemini hiçbir zaman kullanamaz. Tohumlar sabittir, sınır beklenen sayının 4 standart sapma üstüdür: test rastgele
düşmez. Yöntem geliştirme tohumlarıyla seçilir, ayrı doğrulama tohumlarıyla bir kez sınanır.

## Kalan
Programın hesabı bu iki dünyada hâlâ fazla geçirir; düzeltme ve testi G-2140 ile G-2143'tedir. Haftalık geniş ölçüm G-2196.
