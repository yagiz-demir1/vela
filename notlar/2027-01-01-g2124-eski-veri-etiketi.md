# G-2124 · Sonradan düzeltilen veriyle üretilmiş sonuç etiketlenir

Veri düzelince eski kayıtlar yerinde kalıyordu ve yenilerden ayırt edilemiyordu. Artık Sonuç geçmişinde "eski veri" yazar;
nedeni satırın özetindedir. Kayıt silinmez, rakamı ve deneme sayısı değişmez; etiket okunurken hesaplanır, dosyaya yazılmaz.

Kurallar (`results/validity.py`), yalnız sürüm damgası (G-2123) olmayan kayıtta:
1. Kur çifti ya da başka para birimine çevrilen test, 01.01.2027 03:16 UTC'den (kur düzeltmesinin paketi) önce.
2. BIST sembolü, dönemi 08.02.2023'ü içeriyor (G-2120).
3. Kodu, yayın günü düzelen bir makro göstergeyi kullanıyor (G-2121). Türkiye enflasyonu değişmedi, sayılmaz.
4. Hiçbiri değilse "bilinmiyor": listede işaret yok, raporda "veri sürümü bilinmiyor". Yeni kayıtta raporda veri günü yazar.

"eski veri" sonuç yanlış demek değildir: düzeltme o testi etkileyebilir, ne kadar etkilediği ancak yeniden testle görülür.

## Karar: yeniden çalıştırma düğmesi eklenmedi
Her çalıştırma bir denemedir ve final kaydında final dönemini yeniden açardı. Var olan "Geriye dönük teste gönder" yeter.

## Bilinen sınır
Listesi sonradan silinmiş toplu testte ve üçten çok sembollü listesiz atölye denemesinde semboller eksik bilinir; 1. ve 2. kural
kaçırabilir. Damganın anlamlı olması için G-2120 ve G-2121, G-2123'ten önce ya da onunla birlikte yayımlanmalı.
