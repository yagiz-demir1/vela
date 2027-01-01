# G-2230, G-2231, G-2232 · Takvim sözü olay değildir; tahvil ve petrol satırları sürüm beklemez

**G-2230:** 29.12.2026'da bankaların yükselişine sebep olarak dizi takvimi gösterildi. Günün 30 borsa haberinden 5'i "yılbaşında borsa açık
mı" diye soruyordu; "yılbaşı", "ocak" ve "salı" dizi haberinde de geçince program ikisini aynı olay sandı. Artık gün ve ay adları olay sözü
değildir, bayram ve tatil adları da borsanın bütününde değildir. Gerçek haberlerle 28–30 Aralık yeniden hesaplandı: 24 olaydan yalnız bu
çıktı, öbür 23'ü aynı kaldı; 29 Aralık'ta SPK'nın fon kararı başa geçti.

Günlük haber işi, paket eski kuralla yazılmışsa 27 Aralık'tan sonrasını bir kez yeniden seçer. Program paketi kendisi indirir, yeni sürüm gerekmez.

**G-2231:** Piyasa bakışındaki ABD 2 yıllık, Almanya, Euro bölgesi, Japonya tahvil ve spot petrol satırları 22–24 Aralık'ta kalmıştı. Tatil
değil: 1 Ocak'ta Bundesbank 30 Aralık'ı, Japonya 25 Aralık'ı yayımlamıştı. Bu satırlar programla gelen dosyadandı; dosya ancak
haftalık öneri (sonuncusu #812, birleşmeden kapandı) birleşip yeni sürüm çıkınca ilerliyordu. Artık `ekonomik-takvim.yml` günde iki kez son 400 günü
`kayit/takvim` dalındaki `gunluk_seriler.csv`'ye yazar, program 6 saatte bir indirir (`vela.data.daily_recent`).

**G-2232:** ECB, yılın karar sayfasını ilk karardan sonra açar; 1 Ocak'tan beri 404 takvimin ECB satırlarını durduruyor ve işi kırmızı yapıyordu.
Yılın ilk kararına kadar 404 uyarıdır, sonrasında yine hatadır.

## Karar: indirilen günleri yalnız Piyasa bakışı okur
Strateji testleri, göstergeler ve Nedensellik programla gelen dosyada kalır: aynı sürüm her bilgisayarda aynı sonucu vermelidir.

## Kalan
- Programla gelen dosyalar yine haftalık öneriyle ilerler. Son değerden 30 gün sonra getiri göstergeleri boş kalır; öneriler birleştirilmeli.
- Seçim haberin sözlerine bakar, anlamına değil: 30 Aralık'ta DAX için "Die politischen Gewinner und Verlierer 2026" kaldı.
