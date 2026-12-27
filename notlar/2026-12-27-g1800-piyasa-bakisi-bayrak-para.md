# G-1800, G-1801, G-1802, G-1803 · Genel bakış: bayraklar, para seçimi, emtia adları, yeni faiz satırları

- G-1800: Endeks ve tahvil adının önünde ülke bayrağı. Windows bayrak emojisi göstermediği için küçük SVG resimler
  (`vendor/bayrak`, country-flag-icons 1.6.20, MIT). Ülke, sembolün saat diliminden bulunur; STOXX endeksleri Avrupa bayrağı alır.
- G-1801: Döviz sekmesinde para düğmeleri (Dolar, TL, Euro…); seçilen paranın geçtiği pariteler kalır, seçim saklanır.
  Yalnız bir paritesi olan paranın düğmesi yoktur, o satır "Hepsi"ndedir.
- G-1802: Emtia adlarında "(vadeli)" yazmaz; bilgi satırın ipucunda ve rehberdedir. WTI ve Brent'in spot fiyatı ayrı satır (EIA).
- G-1803: Tahvil sekmesine ABD 2 yıllık (Fed) ve Euro bölgesi 2, 10, 30 yıllık (ECB) eklendi.

## Karar: ek yalnız bu sayfada kalkar
`veri/semboller.csv`'deki ad değişmez: grafik, arama ve testte sembolün vadeli olduğu görünmelidir (vade geçişi getiriyi bozar).

## Karar: resmî seriler sembol değildir
Satırları grafik açmaz, en çok artan/düşen listesine girmez. Değerler `veri/makro/gunluk` dosyalarındandır; haftalık makro
önerisi birleşince ilerler, satır kendi tarihini yazar.

## Kalan
- Altın, gümüş, bakır ve tarım için ücretsiz ve yeniden kullanımı açıkça serbest günlük spot kaynağı bulunamadı.
- Almanya (Bundesbank) ve Japonya (Maliye Bakanlığı) faizleri: şartları uygun görünüyor, canlı biçimleri henüz denenmedi.
- Kanada: gösterge getirileri özel bir şirketin malıdır, yeniden dağıtımı yasak; eklenmedi.
