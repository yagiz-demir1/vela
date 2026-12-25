# G-1291, G-1292, G-1293 · Değerlendirmenin sabit işleri, motor kontrolleri, ölü kod

Sonuçlar bit bit aynı (eski ve yeni kod yan yana, 21 iş). Atölyede bir adayın değerlendirmesi (6.500 gün): tek sembol
106 → 33 ms, 5 sembol 151 → 51 ms, 90 sembol 568 → 433 ms. Tek test 200 → 180 ms, toplu test 1,95 → 1,80 sn
(makine gürültüsü ±%10).

- **G-1291** (`research/evaluate.py`, `validation/walkforward.py`, `web/real_returns.py`): haftalık eğri tablo
  gruplaması yerine tam sayıyla bulunur; kayan pencerede yıllar bir kez çıkarılır, pencere getirisi günün yerini doğrudan
  sorar; enflasyon cevabı bellekte tutulur.
- **G-1292** (`engine/backtest.py`, `engine/portfolio.py`): pozisyon/ağırlık/fiyat kontrolleri ve sonuç tablosu düz
  ondalık girdide sayı dizileriyle yapılır; takvim günleri ödünç maliyeti yokken hesaplanmaz. Başka türde girdi
  (nesne, float32, boş değerli türler) eski tablo yolundan gider.
- **G-1293**: ölü kod taraması. Kod, dosyalar ve bağımlılıklar temiz çıktı (bekçi testleri tutuyor). Sözlükten kodun
  artık yazamayacağı 41 anahtar (iki dilde) ve 2 kullanılmayan içe aktarma silindi.

Eski kod test dosyalarında `reference_*` adıyla donduruldu; hız testleri süre değil iş sayar.

## Karar: enflasyon belleğinin anahtarı dosya sürümüdür
Anahtar: dönem, seri, makro klasörü, seri dosyasının ve kataloğun sürümü (değişme anı, boyut, dosya numarası).
Dosya değişince ya da klasör değişince cevap yeniden hesaplanır; hata bellekte tutulmaz; dönen sözlük kopyadır.
Elenen: süreli bellek (veri güncellenince eski cevap kalırdı).

## Karar: sınırdaki toplam ağırlıkta karar tablo toplamıyla verilir
Toplamın son bitleri toplama sırasına bağlıdır. Satır toplamı sınırın (1 + 1e-12) birkaç bit çevresindeyse eski tablo
toplamı kullanılır; kabul edilen ve reddedilen tablolar eskisiyle aynı kalır. Bugün iki toplam aynı çıkıyor; kural,
kütüphane sürümü değişirse kararın değişmemesi için.

## Karar: `_period_return` yerinde hızlandı, toplu hesap yazılmadı
`tests/test_research.py` (G-1366) bu işlevi sarıp yuvarlama gürültüsü ekliyor; pencereleri toplu hesaplayan bir yol o
testi devre dışı bırakırdı.

## Karar: sözlükte yalnız kesin ölü anahtar silinir (`tests/test_ceviri_kaynak.py`)
Kural 1: anahtarın en az dört harfli bir sözcüğü kaynakta hiç yok. Kural 2 (yalnız değişkensiz, 5+ sözcüklü anahtar):
art arda üç sözcüğü kaynakta yan yana yok. Geçmişte kodda durup bugün birebir bulunmayan 130 kadar anahtar daha var;
silinmedi, çünkü bir kısmı parçalardan kuruluyor (ör. `${ad} 0 ile ${üst} arasında olmalı.`, "Vadeli alış" +
", en çok {} kat") ve statik taramayla ayırt edilemiyor. Değişkenli kalıplara kural 2 bu yüzden uygulanmaz.

## Karar: kullanılmayan içe aktarma bekçisi (`tests/test_olu_kod.py`)
Ad modülde kullanılmıyorsa ve başka modül ya da test onu o modül üzerinden okumuyorsa hatadır
(`nightly.START`'ı testler okuduğu için kaldı). `# noqa: F401`, `import paket.modül` ve paket kökleri hariç.

## Kalan
- Atölyede bir adayın değerlendirmesinde sıradaki paylar: `portfolio_cash`, `portfolio_weights`, `sortino`,
  `yearly_returns`.
- Sayfa kodunda 8 "kullanılmayan ilk değer" uyarısı (`let x = null; try { x = … }`) biçimsel: dokunulmadı.
