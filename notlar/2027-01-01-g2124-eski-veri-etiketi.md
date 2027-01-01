# G-2124 · Sonradan düzeltilen veriyle üretilmiş sonuç etiketlenir

Veri düzelince eski kayıtlar yerinde kalıyordu ve yenilerden ayırt edilemiyordu. Artık Sonuç geçmişinde "eski veri" yazar;
nedeni satırın özetindedir. Kayıt silinmez, rakamı ve deneme sayısı değişmez; etiket okunurken hesaplanır, dosyaya yazılmaz.

Kurallar (`results/validity.py`), sürüm damgası (G-2123) olmayan kayıtta:
1. Kur çifti ya da başka para birimine çevrilen test, 01.01.2027 03:16 UTC'den (kur düzeltmesinin paketi) önce.
2. BIST sembolü, dönemi 08.02.2023'ü içeriyor (G-2120).
3. Kodu, yayın günü düzelen bir makro göstergeyi kullanıyor (G-2121). Türkiye enflasyonu değişmedi, sayılmaz.
4. Hiçbiri değilse "bilinmiyor": listede işaret yok, raporda "veri sürümü bilinmiyor". Yeni kayıtta raporda veri günü yazar.

Damgalı kayıtta yalnız 1. kural: yeni program, 01.01.2027'den önceki bir fiyat paketiyle çalıştıysa kurlar yine eskidir.
Atölye denemesinde semboller oturumdan okunur (görünen ad "Kur (12 sembol)" olabilir).
Hazır şablon taraması, düzeltmenin dokunduğu eski denemeyi "denenmiş" saymaz; aynı fikir düzeltilmiş veriyle yeniden ölçülür.
Kurlu denemede bunun için düzeltilmiş paketin inmiş olması gerekir; yoksa aynı yanlış kur yeniden ölçülürdü.

"eski veri" sonuç yanlış demek değildir: düzeltme o testi etkileyebilir, ne kadar etkilediği ancak yeniden testle görülür.

## Karar: yeniden çalıştırma düğmesi eklenmedi
Her çalıştırma bir denemedir ve final kaydında final dönemini yeniden açardı. Var olan "Geriye dönük teste gönder" yeter.

## Bilinen sınır
Ölçtüğü sembolleri saklamayan eski toplu kayıtta listenin bugünkü hali kullanılır; liste silindiyse 1. ve 2. kural kaçırabilir.
Fiyat paketi olmadan yapılan kurlu test "bilinmiyor" kalır: diskteki eski kur dosyası okunmuş olabilir. Damganın anlamlı olması için G-2120 ve G-2121, G-2123'ten önce ya da onunla birlikte yayımlanmalı.
