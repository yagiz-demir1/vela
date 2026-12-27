# G-1804 · Almanya ve Japonya tahvil faizleri

Genel bakışın tahvil sekmesine Almanya (Bundesbank) ve Japonya (Maliye Bakanlığı, MOF) 2, 10 ve 30 yıllık faizleri eklendi. Aynı
seriler gösterge ve formül olarak da kullanılır (`getiri_de_10()`, `getiri_jp_10()`); değer ertesi mumda bilinir.
`2026-12-27-g1800-piyasa-bakisi-bayrak-para.md` notundaki "biçimleri henüz denenmedi" satırı kapandı: iki kaynak canlı denendi.

- Almanya 1997'den (30 yıl 2000'den), Japonya 1974'ten (10 yıl 1986'dan, 30 yıl 1999'dan) başlar.
- Japonya'nın biten ayları ve bu ayı ayrı dosyalardadır; ikisi birlikte okunur.
- Güncelleme öteki günlük serilerle aynı haftalık makro önerisindedir.

## Test sunucusunun portu
Öneride tarayıcı testlerinin bir parçası düştü ("address already in use"): sahte sunucu boş portu sorup bırakıyor, uygulama
kurulurken başka test süreci alıyordu. `tests/tarayici/sunucu.py` artık portu baştan tutar ve açık soketi sunucuya verir.
