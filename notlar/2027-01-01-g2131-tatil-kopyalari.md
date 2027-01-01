# G-2131 · Tatile yazılmış kopya günler çıkar

Kaynak, borsanın kapalı olduğu bazı günlere önceki kapanışı hacimsiz satır olarak yazmış: BIST 117 gün (2004–2019), Tokyo 124
(2000–2006, 2009, 2017–18), Londra 50 (2000–05, 2011), Xetra 44 (2000–05, 2014–18). Denetim yalnız BIST ve Tokyo'yu bulmuştu. BIST'te bu
satırlar 2009–19 günlerinin %2,7'siydi; oynaklığı %1,4 eksik gösteriyor, 20 günlük ortalama sinyalini günlerin %0,7'sinde
değiştiriyordu. Al-tut getirisi değişmez.

Günler `data/closed_days.py`'de sabit listedir; `loader.real_sessions` çıkarır (G-2120'deki yol: kaynak, önbellek, gece dosyası,
ikinci kaynak, eski paket). 2019'dan sonra böyle gün yok. Paketin eski yıl dosyaları bir sonraki gece işinde bir kez değişir.

## Karar: yalnız hacimsiz satır silinir
Takvim kütüphanesi (`exchange_calendars`) depoya girmedi; liste onunla bir kez üretildi. Listedeki günde hacim varsa satır kalır:
Tokyo'da 03.11.2005 ve 17.07.2006'da yüzden çok hissede hacim yazıyor, hangisinin yanlış olduğu bilinmiyor. Eski sonuçlara "eski veri" etiketi
konmadı, etkisi küçüktür.

## Kalan
Borsanın açık olduğu ama kaynağın bütün hisselerde veriyi atladığı günler (BIST 24.10.2012, 22.01.2016, 11.03.2020) duruyor:
doğru kapanış yok, kopya kapanışla o günün getirisi 0 görünür.
