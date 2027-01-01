# G-2258, G-2259, G-2270, G-2271, G-2272, G-2273 · Alarm ve işlem tablosunun parası, haftalık 12 ay, eski sonuç etiketi

- G-2258: Grafik TL, USD ya da EUR'ya çevrilmişken kurulan fiyat alarmı, seviyeyi sembolün kendi parasındaki kapanışla karşılaştırıyordu
  ve sessizce hiç çalmıyordu. Artık alarm grafiğin parasını saklar (`currency`, yalnız farklıysa), form ve metin onu yazar. Kurun o günkü
  kapanışı kesinleşmeden gün kontrol edilmiş sayılmaz; kur dört günden eskiyse kontrol hata verir.
- G-2259: Başka parada ölçülen testte işlem tablosunun "Getiri", "En kötü", "En iyi" sütunları ve "Bugün" satırı yerel paradaydı, net getiri
  ölçüm parasında. Artık hepsi ölçüm parasında; giriş ve çıkış fiyatı grafikteki gibi yerel kalır. Başlıklar ve CSV parayı yazar.
- G-2270: `momentum_12_1` ve `trend_sablonu` 252 mum sayıyordu; haftalıkta bu 4,8 yıldı. Uzunluk 0 (yeni varsayılan) her mumda 12 ay ve
  1 aydır: haftalıkta 52 ve 4, aylıkta 12 ve 1, saatlikte gün × günlük mum sayısı. Trend şablonu haftalıkta 10, 30, 40 ve 52 hafta
  kullanır. Günlük değerler değişmedi; elle yazılan uzunluk yine mum sayısıdır.
- G-2271: "Eski veri" etiketi üç hesap düzeltmesini daha tanır: çapraz testte ilk haftada batan sembol, katmanlı işlemin eşitleme maliyeti
  (ikisi G-2241, G-2242) ve G-2270.
- G-2272: Strateji testi her zaman final sınırına kadar ölçer. Başlatıldığı kayıt daha önce bitiyorsa rapor iki günü de yazar.
- G-2273: Portföy testinde geliştirme döneminde verisi olmayan sembol artık "denendi" sayılmaz. Hisse ile borsanın son kapanış günleri
  farklıysa Nedensellik tahmini kaydedilmez.

## Karar: giriş ve çıkış fiyatı yerel kalır
Tablo grafikle karşılaştırılabilsin diye fiyatlar hissenin parasında kalıyor; var olan test de bunu istiyor.

## Kalan
- Grafiğe daha önce 252 ve 21 yazılı eklenmiş 12-1 momentum o sayılarla kalır; 12 ay için silip yeniden eklemek ya da 0 yazmak gerekir.
- Çapraz testte sembolün ilk haftada mı sonra mı battığı eski kayıttan anlaşılmaz: batan sembolü olan her eski çapraz test etiketlenir.
- Eski kayıtların işlem listesindeki "en kötü" yerel paradadır; getiriler doğru olduğu için etiketlenmedi.
- Strateji testinin kaydın bitiş gününde durması bir kural değişikliği olurdu; yapılmadı.

Değişen eski test: `test_usd_measures_a_lira_asset_in_dollars_but_signals_stay_local` getirinin yerel kalmasını bekliyordu (G-2259 hatasının kendisi). Artık tarih ve fiyatların yerel kaldığını, getirinin de yerel getiri × kur değişimi olduğunu ölçer.

İnceleme notlarından düzelenler (#847):
- Azami kayıp sınırı testi durdurunca silinen işlemin takip eden stop kaydı da silinir; önceden işlem tablosu hata verebiliyordu.
- Yeni paranın mumları yüklenirken açılan alarm formu eski paranın fiyatını yazmaz.
- İlk iki mumun arası çok uzunsa geçerli `momentum_12_1` ayarı artık hata vermez; iki uzunluğu da kodda yazan eski sonuç "eski veri" sayılmaz.
- Eksik açılış, çevrilen tabloda da o günün kuruyla önceki kapanıştır (yükleyici eksik açılışı zaten düzelttiği için ekranda görülmedi).
