# Hedef: Strateji Laboratuvarı

## Ne

Yeni ve bilinen yatırım stratejilerini toplayan, kaynağıyla kaydeden, geçmiş veride maliyetler dahil test eden, birbirleriyle ve al-tut ile karşılaştıran, arayüzü olan ve sürekli genişleyen bir araştırma sistemi.

Uzun vadede tutarlı çıkan stratejiler önce sanal portföyde, sonra küçük gerçek parayla çalıştırılır. Proje aylar ya da yıllar boyunca adım adım büyür; acele yoktur.

## Uzun vadeli hedef

Teknik göstergeleri, piyasalar ve şirketler arasındaki temel neden-sonuç ilişkileriyle birleştiren hibrit bir karar sistemi.

- **Nedensellik örnekleri:** petrol fiyatı → havayolu yakıt maliyeti → THYAO kârlılığı; ECB faizi → banka kârlılığı; USD/TRY → ihracatçı şirketler; altın ↔ reel faizler.
- Her ilişki bir hipotez olarak kaydedilir ve veriyle test edilir. Test edilmemiş bir ilişki karar mekanizmasına girmez.
- Teknik ve nedensel sinyallerin ağırlığı sabit değildir; testlerle belirlenir.
- **Mimari yön: "ajan araştırır, test edilmiş motor karar verir."**
  - **Araştırma ajanı (dil modeli):** haber, rapor ve akademik çalışmaları okur; nedensellik hipotezi çıkarır; deney önerir; sonuçları yorumlar ve raporlar.
  - **Test motoru (sabit kod):** her hipotezi ve sinyali veriyle doğrular; her çalıştırmada aynı sonucu verir.
  - **Karar motoru (sabit kod):** sadece doğrulanmış sinyalleri, testle belirlenmiş ağırlıklarla birleştirir; risk sınırları burada.
  - Ajanın ürettiği bir skor (ör. haberin bir hisse için olumluluk derecesi) karar motoruna ancak diğer sinyaller gibi girer; ağırlığı ileriye dönük testle belirlenir.
  - Bu yön testlerle değişebilir; değişiklik `KARARLAR.md`'ye gerekçesiyle yazılır.
- Faz 1–2 bu hedefin temelidir: veri, backtest ve aşırı uyum korumaları olmadan hiçbir ağırlık ya da ilişki doğrulanamaz. Bu yüzden önce onlar biter.

## Kim kullanacak

Depo sahibi ve davet ettiği birkaç arkadaşı. Hesapla giriş yapılan özel bir site olur; herkese açık değildir (2026-11-29, `KARARLAR.md`). Kodu Python'u temel seviyede bilen biri inceleyecek:

- Kod basit ve açık olmalı; açıklayıcı isimler kullanılmalı.
- Her modülün başında ne yaptığını anlatan kısa bir açıklama olmalı.
- Kod içindeki isimler İngilizce; açıklamalar, raporlar ve arayüz metinleri Türkçe.

## İlkeler

1. Doğruluk hızdan önemlidir. Her hesap, sonucu önceden bilinen bir örnekle testten geçer.
2. Maliyetler (komisyon, spread) her testte dahildir.
3. Aşırı uyuma karşı korumalar çekirdeğin parçasıdır, sonradan eklenen bir süs değildir.
4. Her strateji kaynağıyla kaydedilir: fikir nereden geldi, hipotezi ne.
5. Her sonuç al-tut ile karşılaştırılır.
6. Gerçek parayla emir gönderen kod ajan tarafından yazılmaz (bkz. Faz 7).
7. Korelasyon ya da öngörü gücü (ör. gecikmeli ilişki) nedensellik değildir. Raporlar bu ayrımı açıkça yazar.
8. Dil modeliyle yapılan yorumlar (ör. haber değerlendirmesi) geçmiş veride güvenilir biçimde test edilemez: model, test dönemindeki olayların sonucunu eğitim verisinden biliyor olabilir (gelecek sızıntısı). Bu tür bileşenler sadece ileriye dönük testle değerlendirilir.

## Piyasalar ve veri

- **Kapsam:** Borsa İstanbul, DAX, NASDAQ hisseleri ve endeksleri; altın ve petrol (Brent, WTI). Günlük veri.
  - 2026-11-29'dan beri: BIST 30, DAX 40 ve NASDAQ-100'ün bütün bileşenleri, başka emtialar (gümüş, doğalgaz, bakır, tarım) ve ana dövizler (USD/TRY, EUR/TRY, EUR/USD…).
  - Grafik ve strateji için 1, 2 ve 4 saatlik mumlar da var. Ücretsiz kaynakta saatlik veri son ~2 yılla sınırlı.
- **Faz 1'deki çekirdek evren:** her piyasadan 5 büyük hisse, 3 endeks (XU100, DAX, NASDAQ-100) ve 3 emtia (altın, WTI, Brent). Tam endeks bileşenleri (BIST 30, DAX 40, NASDAQ-100) Faz 2'de eklenir.
- **Veri kaynağı:** araştırma için yfinance (kişisel kullanım). Veri erişimi tek bir modülde toplanır, böylece kaynak sonradan değiştirilebilir.
- **Önbellek:** indirilen veri yerelde saklanır; aynı veri tekrar indirilmez.
- **Testler internete çıkmaz;** `tests/fixtures/` altındaki örnek verilerle çalışır.
- **Bilinen sınırlar** (raporlar bunları not eder):
  - Bugünkü endeks bileşenlerini geçmişe uygulamak hayatta kalma yanlılığı yaratır; ileride tarihsel bileşen listesi eklenir.
  - Emtialar sürekli vadeli kontratlarla izlenir (ör. `GC=F`, `CL=F`, `BZ=F`); kontrat devirlerinde fiyatta yapay sıçramalar olabilir.
  - Varlıklar farklı para birimlerinde (TRY, EUR, USD). Faz 1'de her strateji kendi varlığının al-tut'uyla karşılaştırılır; piyasalar arası karşılaştırma için döviz çevirimi Faz 2'de eklenir.
  - Piyasaların işlem günleri farklı; çok varlıklı testlerde tarihler hizalanır.

## Arayüz hedefi (2026-11-29)

TradingView benzeri tek ekran. Yağız taslağı onayladı; ayrıntılar `KARARLAR.md`'de.

- **Grafik:** mum grafiği; zaman dilimleri 1s, 2s, 4s, 1G, 1H, 1A; sol üstte mum bilgisi yazıyla, sağda boydan boya fiyat ölçeği.
- **Çizim araçları:** solda trend çizgisi, yatay çizgi, Fibonacci oranları, ölçüm ve diğerleri.
- **İzleme listesi:** sağda, düzenlenebilir.
- **Strateji:** grafiğin altında Python editörü ve strateji testi.
- **Diğer sayfalar:** göstergeler, tarayıcı, Finansallar sekmesi (gerçek finansal tablolar, eksik kalem "–"), yapay zeka araştırma sayfası.
- **Kapsam dışı:** al/sat düğmesi ve grafikte al/sat işaretleri, ana ekranda yapay zeka asistanı.
- **Tema:** siyah ve gri.
- **Erişim:** hesapla giriş yapılan özel site.

## Fazlar

Fazlar sırayla yapılır. Bir fazın bitme şartı sağlanmadan sonrakine geçilmez.

### Faz 1 – Çekirdek (ilk sürüm)

- **Veri katmanı:** indirme, önbellek, temizlik (eksik günler, bölünme ve temettü düzeltmesi).
- **Gösterge kütüphanesi:** SMA, EMA, RSI, MACD, Bollinger bantları, ATR.
- **Backtest motoru:** günlük; sinyal → pozisyon → getiri; komisyon ve spread. Önce tek varlık, sonra çok varlık.
- **Metrikler:** toplam ve yıllık getiri, volatilite, Sharpe oranı, en büyük düşüş, işlem sayısı, isabet oranı, al-tut farkı.
- **Klasik stratejiler (5 adet):** hareketli ortalama kesişimi, RSI ortalamaya dönüş, 12-1 momentum, Bollinger kırılımı, MACD sinyali.
- **Rapor:** her test için Markdown rapor.
- **Arayüz:** Streamlit ile tek sayfa: strateji ve varlık seç, testi çalıştır, sonucu gör.

**Bitme şartı:** 5 strateji çekirdek evrendeki bütün varlıklarda test edilebiliyor, sonuçlar raporlanıyor, arayüzden görülebiliyor ve bütün testler yeşil.

### Faz 2 – Kayıt ve karşılaştırma

- **Strateji kaydı:** her strateji için bir kart: ad, kaynak, hipotez, kurallar, parametreler, eklenme tarihi.
- **Sonuç veritabanı (SQLite):** her çalıştırma saklanır.
- **Karşılaştırma tablosu** ve arayüzde bir sayfası.
- **Aşırı uyum korumaları:**
  - Ayrılmış dönem: son 2 yıl sadece onaylanmış final testinde kullanılır.
  - Kayan pencere testi (walk-forward).
  - Çok sayıda deneme yapıldığında başarı eşiğini yükselten düzeltme (deflated Sharpe).
  - En az işlem sayısı şartı.
- **Parametre taraması.**

### Faz 3 – Fikir ve nedensellik girişi

- Arayüzden elle strateji kartı girişi.
- **Nedensellik kartı:** neden → sonuç, beklenen yön, beklenen gecikme, mekanizma (neden böyle olmalı), kaynak.
- **Kaynak tarama:** akademik çalışma özetleri (ör. arXiv q-fin) → model strateji ya da nedensellik kartı taslağı çıkarır → insan onaylar → görev olarak `BACKLOG.md`'ye eklenir.
- Planlayıcı (`PLANLAYICI.md`) sonuçlara bakarak yeni deneyler önerir.

### Faz 4 – Nedensellik katmanı

- **Veri:** makro seriler (faiz, enflasyon), kurlar (USD/TRY, EUR/USD), emtialar, şirket temel verileri, zaman damgalı haber başlıkları.
- **Test:** her nedensellik kartı veriyle sınanır: olay çalışması (olaydan sonraki getiriler), gecikmeli ilişki, kontrol değişkenleri.
- **Sonuç:** kartın üzerine yazılır: destekleniyor, desteklenmiyor ya da belirsiz.
- Desteklenen ilişkiler sinyale dönüştürülür.

### Faz 5 – Hibrit karar sistemi

- Teknik ve nedensel sinyalleri birleştiren katman.
- Ağırlıklar ayrılmış dönemde ve kayan pencere testinde belirlenir. Basit birleştirmeler (eşit ağırlık, oylama) her zaman karşılaştırma ölçüsüdür.
- Dil modeli tabanlı bileşenler sadece ileriye dönük testle (Faz 6) değerlendirilir.

### Faz 6 – İleriye dönük test (paper trading)

- Seçilen stratejiler her iş günü kapanıştan sonra sanal portföyde çalışır.
- Sonuçlar backtest ile karşılaştırılır. En az 3–6 ay sürer.

### Faz 7 – Gerçek para (ajanın kapsamı dışında)

- Ayrı bir modül; insan tarafından yazılır ve incelenir. Ajan bu faza ait kod yazmaz ve çalıştırmaz.
- **Ön koşullar:** Faz 6 sonuçları backtest ile tutarlı; aracı kurum şartları yazılı olarak alınmış; pozisyon üst sınırı, günlük zarar limiti ve acil durdurma hazır.

## Yapılmayacaklar (şimdilik)

- 1 saatten kısa mumlar ve yüksek frekanslı işlem.
- Gerçek emir gönderen kod (Faz 7 dışında hiçbir zaman, ajan tarafından hiçbir zaman).
- Başkasına sinyal yayınlama ya da satma.
- Herkese açık site, açık kayıt, ödeme sistemi. Davetli arkadaşlar dışında kullanıcı yoktur.
- Ücretli veri ya da servis (karar `KARARLAR.md`'ye yazılmadan).

## Teknik tercihler

- Python 3.12, pandas, numpy, pytest.
- Arayüz:
  - FastAPI arka uç ve derleme adımı olmayan web ön yüzü (HTML, CSS, JavaScript modülleri, Lightweight Charts).
  - Eski Streamlit arayüzü, web uygulaması aynı işleri yapana kadar kalır.
- Klasör yapısı:
  - `src/stratlab/data/` – veri katmanı
  - `src/stratlab/indicators/` – göstergeler
  - `src/stratlab/engine/` – backtest motoru
  - `src/stratlab/metrics/` – metrikler
  - `src/stratlab/strategies/` – stratejiler
  - `src/stratlab/reports/` – raporlar
  - `src/stratlab/ui/` – eski arayüz (Streamlit)
  - `src/stratlab/web/` – web uygulaması (API ve `static/` altında ön yüz)
  - `tests/` – testler, `tests/fixtures/` – örnek veri
- Kurulum: `bash araclar/gelistirme_kurulum.sh`. Testler: `python -m pytest`.
