# Görev listesi

Görevler yukarıdan aşağıya yapılır. Her görev `GOREV_SABLONU.md`'ye uyar. Yapılan görev `[x]` ile işaretlenir.
Biten görevler `BACKLOG_ARSIV.md`'de (G-001 … G-123 ve 13.12'ye kadar bitenler; 11.12 ve 13.12'de taşındı); bağımlılık satırı ("Önce G-0xx bitmeli") arşivdeki görevi bitmiş sayar.
Bu dosya uzadıkça biten (`[x]`) görevler aynı sırayla arşivin sonuna taşınır; başlıklar ve taslaklar burada kalır.

## Yeni hedef: TradingView benzeri özel site (2026-11-29, Yağız onayı)

Onaylanan ekran taslağında üç ekran var: grafik ve atölye, yapay zeka araştırması, Finansallar. Kararlar ve gerekçeleri `KARARLAR.md`'de (2026-11-29 · Yeni hedef). Sıra:
1. Veri ve web iskeleti (G-073 … G-077).
2. Ekranın parçaları (aşağıdaki taslak).
3. En son giriş, kod yalıtımı ve yayın.

## Strateji atölyesi: elle yazım, sembol seçimi, parametre arama (Yağız 19.12; açık görevlerin önünde, bu sırayla, her biri ayrı öneri)

Yağız 19.12: "strateji atölyesinde kendimiz stratejimizi yapay zekâ dışında yazabilelim; test edilecek sembol olarak hisseler, vadelilerin kendisini seçebilelim; çapraz test ve strateji fikirleri arasına kurduğumuz stratejinin değerlerini istediğimiz aralıklarla değiştirerek ideal sayıları bulalım."

## Strateji atölyesini ölçülebilir ve ucuz yap (Yağız 18.12; açık görevlerin önünde, bu sırayla, her biri ayrı öneri)

Gerekçe ve bilinen sınırlar `KARARLAR.md`'de (18.12 · Strateji atölyesi). Bu beş görev bitene kadar yeni veri kaynağı ya da yeni ekran önerilmez (Yağız açıkça isterse yapılır).

## İstatistik hazırlığı (Yağız 19.12; açık görevlerin önünde, bu sırayla, her biri ayrı öneri)

Haber işi bitti; sıra "istatistik ve veri işleme", sonra nedensellik ölçümü. Yağız 19.12 kartla 1–3'ü seçti:
G-882 veri karnesi → G-883 Wikipedia kapsam kayması → G-884 şüpheli fiyat günleri. G-885 (tek deneme defteri) ve
G-886 (makro revizyon payı) karneden sonra değerlendirilir. G-885'in strateji kısmı 22.12'de yapıldı (Romano-Wolf);
kalanı G-960. İlişki istatistiği ekranının defteri 25.12 Cuma'dan önce ele alınmaz (Yağız 22.12).

## [ ] G-960: Öteki strateji testleri de aynı şans testine girsin (G-885'in 2. parçası)

**Hedef:** Tek strateji testi, portföy testi, toplu test ve faktör testlerinde (Teknik temel puanlamanın geçmiş testi yazılınca onda da) yapılan denemeler de haftalık getirisiyle kaydedilir ve araştırma adaylarıyla aynı ailede ölçülür; bu ekranlar da şans olasılığını yazar.

**Bitme şartı (test):**
- Bu ekranlarda geliştirme döneminde yapılan test, haftalık kalan getirisini (`vela.validation.luck.timing_returns`) saklar; final testi saklamaz
- Saklanan deneme `research.chance.chances` ailesine girer: 40 bağımsız tek test eklenince araştırma adayının p-değeri artar
- Aynı test ikinci kez yapılınca çıta değişmez
- Tek strateji testinin sonucunda şans olasılığı ve hesaba giren deneme sayısı yazar

**Dokunulacak dosyalar:** `src/vela/results/db.py`, `src/vela/research/chance.py`, `src/vela/web/strategy_test_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/batch_api.py`, `src/vela/web/factor_api.py`, `src/vela/web/static/js/strategy.js`, testler

**Kapsam dışı:** İlişki istatistiği (`src/vela/causal/`); getirisi saklanmamış eski denemeleri yeniden çalıştırmak.

## [ ] G-1034: Yumuşatılmamış güven anketi (G-1030'un devamı)

**Hedef:** Almanya için Avrupa Komisyonu'nun aylık tüketici ve sanayi güveni (süzgeçsiz anket) o gün bilinen değeriyle okunur; strateji testinde ve İlişki istatistiğinde OECD serisinin yerine kullanılır.

**Bitme şartı (test):**
- Yeni seri yayın gününden önce değer vermez; aylık değişimlerinin gecikme-1 özilişkisi .3'ün altındadır (OECD serisinde .70–.92)
- Strateji kodu yeni seriyi kullanabilir, OECD serisini kullanamaz
- `causal/context.py` geçmişe bakarken OECD güven serilerini kullanmaz

**Dokunulacak dosyalar:** `src/vela/data/external.py`, `src/vela/indicators/external_series.py`, `src/vela/causal/context.py`, `veri/makro/`, testler

**Kapsam dışı:** ABD, Birleşik Krallık ve Türkiye anketleri.

## [ ] G-1101: Vergi ve fon gideri öteki test ekranlarında (G-1100'ün 2. parçası)

**Hedef:** Varsayımlardaki vergi ve fon gideri toplu testte, portföy testinde ve araştırma oturumunun aday tablosunda da "sonrası" getirisini yazar.

**Bitme şartı (test):**
- Toplu testte her sembol satırında, portföy testinde sonuçta vergi ve gider sonrası yıllık getiri vardır; oranlar 0 iken yanıtlar eskisiyle aynıdır
- Portföyde her sembolün kazancı ayrı izlenir, zarar ve kazanç aynı yıl içinde mahsup edilir (elle hesaplanan iki sembollü örnek)
- Araştırma adayının kartında vergi sonrası al-tut farkı yazar; şans testi vergisiz kalır

**Dokunulacak dosyalar:** `src/vela/engine/tax.py`, `src/vela/web/tax_settings.py`, `src/vela/web/batch_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/research_api.py`, ilgili `static/js` dosyaları, testler

**Kapsam dışı:** Faktör testi ve strateji karşılaştırması; ülkeye göre hazır oranlar; yıllık vergisiz tutar ve Vorabpauschale.

## Gece veri hazırlama (2026-12-08, Yağız onayı: "1. ve 2. adımları atalım"; GitHub'da, veri gizli)

Nedenselliğin (Faz 3–4) ön şartı: her iş günü gece veriler toplanır ve "o gün bilinen" değerlerle hizalanır.
İş akışı ve veri gizli `yagiz-demir1/vela-veri` deposunda; kod bu depoda. Her parça tek öneri, Claude yapar.
Kalan parçalar taslaktır; sırası gelince şablona çevrilir.

- [x] **1. Bütün sembollerin günlük fiyatı** (`data/nightly.py`): artımlı güncelleme, düzeltilmiş fiyat değişince
  baştan indirme, hata olursa eski satırlar kalır, `ozet.json`'da durum, eskilik ve kalite notları.
- [x] **2. Hizalanmış veri tablosu** (`data/panel.py`, `data/external.py` = G-135): her iş günü için kapanışlar
  (doldurmasız), politika faizi, yayımlanmış yıllık enflasyon, reel faiz, takvim olayları; gece işi `hizali.parquet` yazar.
- [x] **3. Haber başlığı arşivi** (`data/news.py`): TCMB, Fed, ECB, BoE, BoJ, EIA akışlarından başlık, bağlantı,
  yayın ve ilk görülme zamanı; üç saatte bir gizli deponun `kayit/haberler` dalına eklenir. Şirket duyuruları (KAP) yok:
  KAP programla sorgulamayı engelliyor.
- [ ] **4. Program hazır veriyi indirir:** gizli depodan okumak için salt okunur anahtar gerekir (Yağız'la kurulur).
  Başlık arşivi G-167 ile iner (`VELA_VERI_ANAHTARI`); fiyat tablosu henüz inmez.

## Yeni hedef – sonraki görevler (taslak; sırayla şablona çevrilecek)

Ekranın parçaları:
- Göstergeler (G-078, G-081), saatlik zaman dilimleri (G-082) ve kendi listelerim (G-083, G-084) göreve çevrildi (30.11).
- **Gösterge parametre penceresi** (G-081'den sonra): göstergenin parametreleri düzenlenir, renk seçilir.
- **İzleme listesi 2** (G-084'ten sonra): sürükleyerek sıralama, bölüm başlıkları, son fiyat ve günlük değişim.
- **Çizim araçları 1:** G-096 olarak yapıldı (05.12).
- **Çizim araçları 2:** G-100 olarak yapıldı (05.12).
- **Python strateji arayüzü:** çekirdeği G-085 olarak göreve çevrildi (30.11).
- **Kodu ayrı süreçte çalıştırma ve strateji testi API'si:** G-093, G-094 olarak göreve çevrildi (01.12).
- **Strateji testi paneli:** G-095 olarak yapıldı (05.12).
- **Kayıtlı stratejilerim:** G-103 olarak yapıldı (05.12); bir listenin bütün sembollerinde toplu test G-108 (05.12).
- **Sadeleştirme turu (06.12, Yağız onayı):** G-109 (kullanılmayan kod, arşiv), G-110 (`app.js`'yi bölmek, ortak JS yardımcıları).
- **Çekirdeği ekrana bağlama turu (06.12):** G-111 … G-118 (test varsayımları, parametre taraması, sonuç geçmişi, izleme listesinde fiyat, makro seriler, reel getiri). **Faiz ve reel getiri turu (06.12):** G-119 … G-123. Hepsi bitti, arşivde.
- **Finansallar sekmesi:** API G-087, özet ve tablolar G-089 … G-092 (G-088 bölündü, 01.12); grafikler ve bilgi kutuları G-102 (05.12).
- **Tarayıcı sayfası:** G-101 olarak yapıldı (05.12).
- **Yapay zeka araştırma sayfası:** G-097 … G-099 olarak yapıldı (05.12). Kalan Faz 3: nedensellik kartları, kaynak tarama.
- **Streamlit arayüzünü kaldırmak:** G-107 olarak yapıldı (05.12, Yağız'ın kararı). Web ekranında karşılığı olmayanlar `KARARLAR.md`'de listeli.

Giriş ve yayın (en son):
- **Hesaplar ve giriş:**
  - Davetli kullanıcılar; parola özeti, oturum çerezi.
  - Her kullanıcının kendi listeleri, çizimleri ve stratejileri.
- **Gerçek yalıtım:** kullanıcı kodu ağsız, salt okunur, CPU/bellek/süre sınırlı bir konteynerde çalışır. Site açılmadan önce şart.
- **Barındırma:** seçenekler ve aylık maliyet karşılaştırılır, Yağız seçer. Hesapları Yağız açar.

## Faz 3 – Nedensellik kartları (taslak, 2026-12-05; Yağız onaylayınca göreve çevrilir)

Kaynak: `HEDEF.md` Faz 3. Araştırma ajanı (planlayıcı) G-097 … G-099 ile yapıldı; kalan: nedensellik kartı ve kaynak tarama.
Sınır: Faz 3 kartı sadece **yazar ve saklar**. Kartın veriyle sınanması (olay çalışması, gecikmeli ilişki, kontrol değişkenleri) Faz 4'tür.

Önerilen parçalar (sırayla; her biri tek öneri):

1. **Kart veri modeli ve saklama** (saf Python): `vela/causal/cards.py`.
   - Alanlar: neden, sonuç, beklenen yön (artırır / azaltır), beklenen gecikme (gün aralığı), mekanizma (neden böyle olmalı), kaynak, oluşturan (insan / model), durum (taslak / onaylı), tarih.
   - Neden ve sonuç sembol listesinden seçilir (ör. `CL=F` → `THYAO.IS`); böylece Faz 4'te veriyle sınanabilir. Listede olmayan neden (ör. ECB faizi) serbest metin olarak yazılır ve "verisi yok" diye işaretlenir.
   - Saklama `veri/nedensellik/<ad>.json`; doğrulama, listeleme, kaydetme, silme. Durum "destekleniyor / desteklenmiyor / belirsiz" Faz 4'te eklenir.
2. **API**: `GET/POST/PUT/DELETE /api/causal/cards`; yazan istekler sadece kendi sayfamızdan.
3. **Web sayfası "Nedensellik"** (Tarayıcı ve Yapay zeka araştırması yanında üçüncü sayfa): kart listesi ve kart formu. `HEDEF.md`'deki örnekler (petrol → THYAO, USD/TRY → ihracatçılar, ECB faizi → bankalar, altın ↔ reel faiz) "örnek kart" olarak sunulur; kullanıcı seçip düzenler.
4. **Kaynak tarama** (isteğe bağlı, en son): arXiv q-fin özetleri → Gemini kart taslağı çıkarır (durum: taslak, oluşturan: model) → insan sayfada onaylar ya da siler. Model karar vermez; onaysız kart hiçbir yerde kullanılmaz.

Yağız'ın karar vereceği noktalar:
- 1. ve 2. parçayı ajan mı yazsın (saf Python'da güvenilir; ücretsiz Gemini kotası harcar), Claude mu?
- Kaynak tarama şimdi mi, Faz 4'ün ilk testi yazıldıktan sonra mı? (Öneri: sonra; sınanamayan kart birikmesin.)
- Listede olmayan nedenler (faiz, enflasyon) için makro veri Faz 4'ün işi; Faz 3'te serbest metin yeterli mi?

## Faz 2 – Sonraki görevler (taslak; şablona çevrilecek)

Sıra (2026-11-29, ikinci güncelleme): G-056 … G-061 göreve çevrildi (ertesi gün açılışında işlem, ödünç maliyeti, döviz çevirimi, portföy motoru, parametre taraması, Sharpe farkı testi). Kalanlar:

- ~~Reel getiri: TÜFE verisi ve enflasyona göre reel sonuç~~ → G-118 (veri `veri/makro/` altında, kaynak FRED ve OECD).
- Döviz çevirimini ve portföy motorunu toplu çalıştırmaya ve deney tanımına bağlamak.
- Portföy düzeyindeki stratejiler: varlık sınıfları arasında trend takibi, volatilite hedefleme, kesitsel momentum.
- Tam endeks bileşenleri (BIST 30, DAX 40, NASDAQ-100) ve hayatta kalma yanlılığı notu.
- Sharpe farkı testini karşılaştırma sayfasına eklemek.
- Haber başlığı arşivi (RSS): merkez bankası ve şirket duyurularının başlığı, bağlantısı ve yayın zamanı; sadece sona eklenen, zaman damgalı kayıt (G-054 ile aynı ilke). Metnin tamamı saklanmaz.
- ~~Arayüze nakit getirisi, işlem zamanı ve para birimi seçenekleri~~ → G-111, G-122 ("⚙" test varsayımları).
- Deney geçmişi sayfası (tanım, kod sürümü, deneme sayısı, sonuç).
- Faz 3: strateji ve nedensellik kartı veri modeli ve arayüzden girişi; araştırma ajanı (günlük deney bütçesi, sadece geliştirme dönemi, JSON deney tanımı; final testini insan onaylar).

Not: `HEDEF.md` Faz 2'de yukarıdaki kayan pencere, parametre taraması ve döviz çevirimine ek olarak tam endeks bileşenleri (BIST 30, DAX 40, NASDAQ-100) de var. Faz 2 bunlar bitince biter.

## İleride – kullanıcı istekleri (2026-11-28; taslak)

Sıra (kullanıcı): grafik → gösterge seçimi → çekirdek sistem. Mevcut karşılaştırma sayfası şimdilik bir başlangıç; bu maddelerle geliştirilecek.

**1. TradingView benzeri grafik** → G-036, G-037 olarak göreve çevrildi (Plotly seçildi, bkz. KARARLAR).
- Mum grafiği (açılış, en yüksek, en düşük, kapanış) ve altında hacim; yakınlaştırma ve kaydırma.
- Fiyatın üstünde göstergeler (SMA/EMA, Bollinger); altta ayrı panellerde RSI ve MACD.
- Stratejinin al/sat noktaları grafikte işaretli; altta strateji ve al-tut sermaye eğrisi.
- Kütüphane kararı açık: Plotly (Streamlit'te yerleşik, test etmesi kolay) ya da TradingView'in açık kaynaklı Lightweight Charts kütüphanesi (görünüşü en yakın; Streamlit sarmalayıcıları daha az bakımlı, atıf şartı var). Karar `KARARLAR.md`'ye yazılacak.

**2. Göstergelerin ve parametrelerin değiştirilebilmesi** → G-038 … G-042 olarak göreve çevrildi.
- Arayüzde her stratejinin parametreleri seçilebilir (ör. hızlı/yavaş ortalama uzunluğu, RSI eşikleri); ortalama türü SMA ya da EMA.
- Yeni göstergeler: Stokastik, ADX, CCI, Williams %R, Donchian ve Keltner kanalları, OBV, Ichimoku.
- Basit kural kurucu: "gösterge A [büyüktür / küçüktür / yukarı keser / aşağı keser] gösterge B ya da eşik" → giriş ve çıkış kuralı; kurulan strateji kart olarak kaydedilir (Faz 3: arayüzden strateji kartı girişi).
- Aşırı uyum koruması: arayüzde denenen her parametre ve kural bir deneme olarak kaydedilir ve deflated Sharpe'ın deneme sayısına girer; elle denemeler de sayılır.

**3. Çekirdek sistem (HEDEF uzun vadeli hedef)**
- Nedensellik kartları (Faz 3), nedensellik testleri (Faz 4), hibrit karar sistemi (Faz 5). Sıra ve gerekçe: `KARARLAR.md`'ye yazılacak.

## Olay tabanlı nedensellik (Yağız 12.12)

Yağız'ın isteği: nedensellik haber ve resmi kararlardan anlaşılan olaylardan kurulsun; tarih/gecikme seçilmesin, sistem bugünkü durumu alıp geçmişteki benzer olaylara ve benzer konjonktüre baksın; "X bundan nasıl etkilenir" sorusu ve hisse görünümü (zincirli + doğrudan) olsun. Karar ve gerekçe `KARARLAR.md`'de (2026-12-12 · Olay tabanlı nedensellik). Sıra: G-420 … G-426, her biri ayrı öneri.

### Haber olay kaydı (Yağız 13.12)

Yağız'ın isteği: RSS akışları günde birkaç kez taransın, her başlık bir kez sınıflanıp olay kaydı olarak saklansın; program her seferinde yeniden sınıflamak yerine bu kaydı okusun ve yeterli geçmiş birikince bu olay türleri İlişki istatistiğinde neden olsun. Ek kaynaklar: resmi kurumlar, Türk ekonomi basını, Asya, ABD/Avrupa basını, Orta Doğu ve Rusya.

### Haber sınıflaması ve Gemini harcaması (Yağız 18.12)

Yağız'ın sırası (gerekçe ve bilinen sınırlar `KARARLAR.md`, 19.12): A) Wikipedia doldurmasından önce bitecekler: G-813 (ayrı anahtar ve harcama defteri; bitti), G-814 (tarama Flex katmanında; bitti), G-815 (Wikipedia doldurması Batch API ile; bitti), G-821 (bekleyen başlıklar Batch API ile; bitti), G-816 (ön filtre, haber başlıkları; bitti), G-822 (ön filtre, Wikipedia; bitti), G-817 (test seti ve doğruluk ölçümü; bitti), G-823 (yeni türler ve istem düzeltmeleri; bitti), G-818 (nadir türlere ikinci soru, eşzamanlı yollar; bitti), G-824 (ikinci soru, başlıkların batch yolu; bitti), G-825 (ikinci soru, Wikipedia batch yolu; bitti), G-819 (önem kuralı; bitti). B) Doldurma bir görev değil, çalıştırmadır (19.12'de bitti; sonuçlar `KARARLAR.md`): Yağız yeni projenin harcama sınırını koyunca önce yeni istemin doğruluğu ölçülür (G-817'nin komutu; eskisinden düşükse istem geri alınır), sonra bekleyen başlıklar sınıflanır, sonra Wikipedia kaydı 2005'ten doldurulur (batch). C) Sonra sırayla G-799 (bitti), G-803 (bitti), G-826 (G-819'un devamı: kuruluş sayısı sekmede; bitti), G-782 (bitti), G-804 (bitti; G-782'nin sütunlarında). Sonra G-881 (çatışma, tehdit, yumuşama ve yaptırımın haber geçmişi vekilden ayrı tür; Yağız 19.12; bitti). D) G-820 (tarama gözcüsü ve 6 saat uyarısı; bitti. Dış zamanlayıcı 11.12'den beri kurulu). Her görev ayrı öneri; birleştirme Yağız'ın onayıyla. Yağız'ın 2. ve 4. maddesi görev boyu kuralı yüzünden bölündü (G-814 + G-815 + G-821, G-817 + G-823 + G-818 + G-824 + G-825).


## Gemini yan işleri (Yağız 19.12)

Gemini'ye verilecek işler bu başlığın altına `GOREV_SABLONU.md` biçiminde yazılır; görev adı `[gemini]` ile başlar,
"Dokunulacak dosyalar" izinli alanda kalır (`GEMINI.md`). Görev yoksa Gemini iş almaz.

## [ ] G-887: [gemini] Sayfaya `<meta name="description">` ekle

**Hedef:** `index.html` sayfanın ne olduğunu anlatan bir `description` meta etiketi içerir (arama ve bağlantı önizlemeleri için).

**Bitme şartı (test):**
- `tests/test_meta_aciklama.py` (yeni): `index.html` `<head>` içinde tam bir `<meta name="description" content="...">` var; içerik 40–160 karakter, "Velmast" geçiyor, "Vela" kelimesi geçmiyor.
- Mevcut `tests/test_ceviri.py` ve `tests/test_velmast_adi.py` yeşil kalır (`content` niteliği çeviri sözlüğüne girmez; ayrıca sözlük değişmez).
- Önce test yazılıp başarısız görülür. `bash araclar/hizli_test.sh tests/test_meta_aciklama.py tests/test_ceviri.py tests/test_velmast_adi.py` yeşil.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `tests/test_meta_aciklama.py`

**Kapsam dışı:** CSS, JS, çeviri sözlükleri, `<title>`, `<html lang>`, sayfanın gövdesi.

**Örnek girdi → çıktı:** `<meta name="description" content="Velmast: bir yatırım fikrinin geçmiş veride gerçekten işe yarayıp yaramadığını olasılıklarla ölçer. Alım-satım tavsiyesi vermez.">` (İngilizce yazılabilir; tek cümle, tırnak içinde çift tırnak yok.)

## [ ] G-889: [gemini] README'ye "Language" bölümü ekle

**Hedef:** README'nin Usage kısmı, arayüz dilinin Ayarlar'dan nasıl değiştirileceğini ve seçimin nerede saklandığını anlatır.

**Bitme şartı (test):**
- `tests/test_readme_dil.py` (yeni): `README.md` içinde `### Language` başlığı var, `## Usage` ile `---` arasında duruyor; bölüm "Settings", "Language", "Türkçe", "English", "Deutsch", "browser" sözcüklerini ve varsayılan Türkçe arayüzdeki etiketleri ("Ayarlar" ve "Dil") içeriyor; bölüm 8 satırı geçmiyor.
- Önce test yazılıp başarısız görülür. `bash araclar/hizli_test.sh tests/test_readme_dil.py tests/test_depo_duzeni.py` yeşil.

**Dokunulacak dosyalar:** `README.md`, `tests/test_readme_dil.py`

**Kapsam dışı:** README'nin başka bölümleri, `docs/`, uygulama kodu. README İngilizce yazılıdır; bölüm de İngilizce olur. Doğruluk için `src/vela/web/static/js/i18n.js` başlığındaki açıklama okunur (seçim bu tarayıcıda saklanır, değişince sayfa yeniden yüklenir, Türkçe varsayılandır).

**Örnek girdi → çıktı:** `### Language` altında: "Open Settings → Language (in the default Turkish interface: Ayarlar → Dil) and choose Türkçe, English or Deutsch. The choice is saved in this browser and the page reloads. Turkish is the default." gibi 3–6 satır; `### Backtest` başlığından önce, `### Interface (web)` bölümünden sonra yer alır.

## [x] G-1530…G-1534 · Tam denemedeki beş bulgu (Yağız 25.12, bulgular-13)

- G-1530: VIX, getiri eğrisi ve başka saat dilimindeki endeks haftalık ve aylık mumda bir dönem geriden geliyordu; artık günlük kapanıştan okunur, gecikme bir gündür. Aynı saat diliminde de endeks hisseden bir gün ilerideyse önceki dönem yazılmıyor.
- G-1531: karma ve toplu test 2000 öncesi fiyatları atmaz; ölçüm 2000'de başlar, eski yıllar göstergeleri ısıtır ve notta yazar.
- G-1532: karmada hiçbir sembolü çalışmayan stratejinin nedeni yazar.
- G-1533: karma ve faktör eğrisinin sayıları ve logosu öteki eğrilerle aynı.
- G-1534: ilişki istatistiği kaydında hüküm zincirin yanında, uzun notlar alt satıra geçer.
- Testler: `tests/test_ust_dilim_seriler.py`, `tests/test_karma_eski_yillar.py`, `tests/tarayici/test_tam_deneme_bulgulari.py`.
- Kalan: Strateji fikirleri ve Parametre arama karışık listede 2000 öncesini hâlâ atıyor (kayıtlı denemelerle karşılaştırma bozulmasın diye ayrı karar).

## [x] G-1350, G-1351, G-1352, G-1353 · Kiralık sunucuyu tek komutla kurma, kişi diski, gece bakımı (Yağız 24.12)

**Amaç:** Temiz Ubuntu sunucuda `bulut/site/kur.sh` her şeyi kurar: Docker, güvenlik duvarı, anahtarla SSH, kapı, tünel, kutu açma görevi. Kişinin klasörü 5 GB'ı aşamaz. Sunucu veri paketini kendisi indirir; her gece son sürümü dener, kutuları yedekleyip yeniler.
**Bitme şartı:** `tests/test_sunucu_kurulum.py`, `tests/test_kutu_acma.py`.
**Dokunulacak dosyalar:** `bulut/site/`, `src/vela/data/pack_sync.py` (sunucunun indirme komutu), testler.
**Kapsam dışı:** sunucuyu kiralama, Supabase'de SQL çalıştırma, yedeği başka yere kopyalama, hata olunca haber verme.

## [x] G-1325, G-1326, G-1327 · Site izni, kutuda kalıcı oturum, kutu açma görevi (Yağız 23.12)

**Amaç:** Yönetenin panelde `site` işaretini verdiği kişi girer; kutusu ilk girişte sunucudaki görevle açılır (en çok 8, fazlası "Yer yok" sayfasını görür) ve kendiliğinden aynı hesaba bağlanır; bağ, kutu yeniden başlayınca da sürer.
**Bitme şartı:** `tests/test_bulut_site.py`, `tests/test_site_oturumu.py`, `tests/test_kapi.py`, `tests/test_kutu_acma.py`, `tests/tarayici/test_kapi_sayfasi.py`.
**Dokunulacak dosyalar:** `bulut/003_site.sql`, `bulut/KURULUM.md`, `bulut/site/`, `src/vela/gate/`, `src/vela/sync/account.py`, `src/vela/web/account_api.py`, `web/static/i18n`, testler.
**Kapsam dışı:** kişi klasörünün 5 GB kotası (sunucu kurulumu), kutuyu kendiliğinden silme ya da uyutma, gece güncellemesi, şifre sıfırlama.

## [x] G-1315 · Kapı: siteye hesapla giriş ve kişinin kendi kutusuna iletme (23.12)

**Amaç:** Tek adrese gelen kişi hesabıyla girer ya da üye olur; site izni varsa yalnız kendi kutusuna ulaşır, yoksa onay kodunu görür. Kapı ayrı servistir (`python -m vela.gate`), Docker'a erişmez.
**Bitme şartı:** `tests/test_kapi.py`, `tests/tarayici/test_kapi_sayfasi.py`.
**Dokunulacak dosyalar:** `src/vela/gate/`, `src/vela/sync/account.py`, `web/static/` (index.html, js/kalici.js, i18n), `bulut/site/`, testler.
**Kapsam dışı:** `site` sütunu ve `site_izni` işlevi, kutu açma görevi, kutunun hesaba kendiliğinden bağlanması, şifre sıfırlama.

## [x] G-1500…G-1502 · Piyasa genişliği ve yeni bilgi veren göstergeler (Yağız 24.12)

**Hedef:** Grafikte, formülde ve strateji kodunda 10 yeni gösterge: piyasa genişliği (ortalama üstündeki hisseler, yükselen–düşen çizgisi, McClellan, yeni zirve − yeni dip), seçilen günden ve son zirve/dipten VWAP, endekse göre beta ve korelasyon, VIX, ABD getiri eğrisi.

**Bitme şartı (test):** `tests/test_piyasa_gostergeleri.py`, `tests/js/indicators.test.mjs`, `tests/tarayici/test_gostergeler.py`, `tests/test_no_lookahead.py`.

**Kapsam dışı:** NASDAQ-100, FTSE 100 ve Nikkei 225'in geçmiş üyeleri; bugünün genişliğini gün içinde hesaplamak; VWAP'ı bilanço gününden kendiliğinden başlatmak (BIST'te gerçek açıklanma günü elimizde yok).

## [x] G-1495…G-1499 · Kullanım denemesindeki kalan küçük bulgular (Yağız 24.12)

**Hedef:** İlişki istatistiği kaydında neden, hedef ve satırın kendi ailesi yazar, "yeniden kuruluyor" yazısı bitince kalkar (G-1495); grafikte gösterge yazıları okunur, büyük değerler kısa, boş bölmenin nedeni yazılı, kendi listemin sütunları hizalı (G-1496); BIST PD/DD kartı son bilançodan, boş dönem sütunu yok (G-1497); sıralanmayan hissenin nedeni yazılı, parametre önerisi koddaki değeri dener, işlemsiz kayıt Sharpe sıralamasında sonda, aynı alarm iki kez kurulmaz (G-1498); takvim sırası, tarih ve eksi yüzde yazımı, tablo hizaları ve çeviriler (G-1499).

**Bitme şartı (test):** `tests/tarayici/test_kullanim_bulgulari.py`, `tests/tarayici/test_nedensellik.py`, `tests/test_fundamentals.py`, `tests/test_alarms_api.py`, `tests/js/{calendar,format,history-lists,param-range}.test.mjs`.

**Kapsam dışı:** Çizimde Ctrl+Z (yeni özellik), DOHOL başlığındaki soru işareti (kaynak metni), tarih kutusunun biçimi (tarayıcının dili), ısı haritasının BIST günü (ayrı veri kaynağı).

## [x] G-1510, G-1511, G-1512 · Yeni ülke ve sektör endeksleri (Yağız 24.12)

**Amaç:** TecDAX, SDAX, CAC 40, SMI, SOX ve 14 endeks daha listede, grafikte ve testlerde; paraları dolara, TL'ye ve euroya çevrilir, boştaki para o ülkenin politika faizini kazanır. Eksik olan (Tayvan faizi, bozuk kur yılları) sonuçta yazar.
**Bitme şartı:** `tests/test_yeni_endeksler.py`.
**Dokunulacak dosyalar:** `veri/semboller.csv`, `veri/semboller_kaynak.md`, `veri/faiz/`, `src/vela/data/` (symbols, rates, rates_fetch, history, chart_currency, market_close, nightly, old_prices), `src/vela/web/assumptions.py`, `src/vela/web/layered_measure.py`, `src/vela/web/research_api.py`, `js/research-symbols.js`, `i18n/en.json`, `de.json`, testler.

## [x] G-1474 · FRED yerine resmî kaynaklar (24.12)

**Hedef:** ABD enflasyonu BLS'ten, euro politika faizi ECB'den, ABD politika faizi New York Fed'den gelir; FRED'in şartları içeriği saklamayı yasaklıyor.

**Bitme şartı (test):** `tests/test_macro_update.py`, `tests/test_rates_fetch.py` (FRED'e hiç gidilmez).

**Kapsam dışı:** Ekonomik takvim (`calendar_fetch.py`) ABD TÜFE ve istihdam için hâlâ FRED'i okur: BLS'in takvim sayfası betiklere 403 veriyor.

## [x] G-1490…G-1494 · Kullanım denemesindeki dört önemli hata ve üç küçüğü (Yağız 24.12)

**Hedef:** Sembol ya da zaman dilimi değişince grafik son mumda kalır (G-1490), çizimler haftalık ve aylıkta kendi tarihinde durur (G-1491), uzun sermaye eğrisi bütünüyle görünür (G-1492), kaynak boş dönünce Finansallar kartı silinmez (G-1493), mıknatıs yalnız muma yakın basışı çeker, B/T işaretleri fiyat bölmesinde kalır, uyarılar kendiliğinden kapanır (G-1494).

**Bitme şartı (test):** `tests/tarayici/test_kullanim_bulgulari.py`, `tests/test_fundamentals.py`, `tests/js/drawings.test.mjs`.

**Kapsam dışı:** Dar ekran ve telefon görünümü (G-1480…1489), denemedeki öteki küçük bulgular (sonraki öneri).

## [x] G-1473 · Tahvil getirileri ve petrol (Yağız 24.12)

**Hedef:** ABD ve Euro bölgesi 2, 10, 30 yıllık tahvil getirisi ile WTI ve Brent spot fiyatı grafikte, formülde ve strateji kodunda gösterge olarak kullanılır (`getiri_eur_10()`, `petrol_brent()`).

**Bitme şartı (test):** `tests/test_gunluk_seriler.py`.

**Kapsam dışı:** Nedensellik tablosu ve gece paketi, sembol olarak grafik açmak (euro getirileri eksiye iniyor), FRED'den gelen eski iki seriyi taşımak.

## [x] G-1472 · Saatlik strateji testinin en küçük hâli (Yağız 24.12)

**Hedef:** Grafiğin altındaki "Kendi stratejini yaz" testinde mum boyu seçilir: Günlük (varsayılan) ya da Saatlik (sadece kripto, sadece geliştirme dönemi).

**Bitme şartı (test):** `tests/test_saatlik_test.py` (günde bir karar veren strateji günlük testle aynı sonucu verir, bir saat ileri bakan kod yakalanır), `tests/tarayici/test_strateji_paneli.py`.

**Kapsam dışı:** Risk kuralları, gün içi emirler, katmanlar, vergi, endeks karşılaştırması, parametre arama, toplu test, karma, kâğıt işlem ve alarm; 2/4 saatlik mum; kripto dışı semboller.

## [x] G-1471 · Kripto çiftleri (Yağız 24.12)

**Hedef:** BTC, ETH, BNB, LTC ve XRP (USDT karşılığı) günlük ve 1/2/4 saatlik mumlarla grafikte ve strateji testinde açılır; ayrı "Kripto" listesindedir, varsayılan sekmelerde yoktur.

**Bitme şartı (test):** `tests/test_kripto.py`, `tests/js/lists.test.mjs`.

**Kapsam dışı:** Gece paketi (şart yasaklıyor), canlı fiyat, vadeli kripto ve fonlama gideri, araştırmada hazır kripto sepeti.

## [x] G-1470 · Her gün açık piyasada yıl 365 gün (Yağız 24.12)

**Hedef:** Kripto gibi hafta sonu da işlem gören piyasada yıllık getiri, oynaklık, Sharpe ve Sortino doğru yıla bölünür; öteki piyasaların sonucu değişmez.

**Bitme şartı (test):** `tests/test_yil_gunu.py` (365 gün, her pencerede 252 kalan hafta içi piyasa, karışık eğri, kısa yol, rejim ve katman raporu).

**Kapsam dışı:** Kripto verisi (G-1471), saatlik test (G-1472), göstergelerin yıllıklandırması ve ileri test karnesi (kripto eklenirken).

## [x] G-1435…G-1440 · Göstergeleri özelleştir ve çoğalt (Yağız 24.12)

**Hedef:** Bilinen göstergeler yönünü renkle gösterir (Tillson yükselirken yeşil, düşerken kırmızı), her çizginin görünümü ayarlanır, 20 yeni gösterge eklenir.

**Bitme şartı (test):** `tests/js/indicator-style.test.mjs`, `tests/test_ek_gostergeler_4.py`, `tests/tarayici/test_gostergeler.py`, `tests/test_web_api.py` (fiyat kaynağı), `tests/test_no_lookahead.py`.

**Kapsam dışı:** Strateji kodunda ve kural kurucuda fiyat kaynağı seçimi, kendi göstergelerinde başka zaman dilimi.

## [x] G-1400…G-1407 · Strateji atölyesindeki 8 hata (Yağız 24.12)

**Hedef:** Atölyenin testleri, raporun sembol tablosu ve hata metinleri her para biriminde, her strateji türünde ve her dilde aynı kurala uyar.

**Bitme şartı (test):** `tests/test_mixed_cash.py`, `tests/test_portfolio_api.py` (karma testte sıra sonucu değiştirmez), `tests/test_sandbox.py` (`dizi.mean()` çalışır), `tests/test_layers.py`, `tests/test_layers_api.py`, `tests/test_rapor_detay.py` (sembol satırı portföyle aynı para ve günlerde), `tests/test_sablon_taramasi.py` (koşul değişince yeniden deneme), `tests/test_research_param_grid.py`, `tests/test_ceviri.py`.

**Kapsam dışı:** Bekleyen dört yöntem kararı, final dönemi, arka uç bulguları.

## [x] G-1360 · Temaya uymayan düğme ve kutular (Yağız 24.12)

**Amaç:** Hiçbir düğme ya da kutu tarayıcının gri varsayılan görünümünde kalmaz (ilk görülen: Finansallar karşılaştırma kutusu).
**Bitme şartı:** `tests/tarayici/test_tema_kutulari.py`.
**Dokunulacak dosyalar:** `web/static/index.html`, `css/app.css`, testler.

## [x] G-1345 · Sitede uzun süren test yarıda kesilmesin (Yağız 24.12)

**Amaç:** Sitenin önündeki Cloudflare 125 saniyede cevap gelmeyen isteği keser. 25 saniyede bitmeyen iş kutuda arka planda sürer; sayfa geçen süreyi gösterir ve sonucu sonradan alır. Masaüstü değişmez.
**Bitme şartı:** `tests/test_gec_cevap.py`, `tests/js/late-answer.test.mjs`, `tests/tarayici/test_uzun_is.py`.
**Dokunulacak dosyalar:** `src/vela/web/late_answer.py`, `src/vela/site_mode.py`, `web/static/` (index.html, app.css, js/late-answer.js, js/api.js, i18n), `bulut/site/KURULUM.md`, testler.
**Kapsam dışı:** yüzde olarak ilerleme, işi iptal etme, sayfa kapatılınca sonucu geri getirme (test kaydı Sonuç geçmişi'ne yine yazılır).

## [x] G-1335…G-1337 · Programın adı Velmast (Yağız 23.12)

**Amaç:** Görünen ad her yerde Velmast; kurulu Adiutorius ve Vela kendiliğinden, kayıt kaybetmeden ve ikinci program bırakmadan geçer.

**Bitme şartı:** `tests/test_velmast_windows.py`, `tests/test_velmast_adi.py`; gerçek Windows'ta `.github/kontrol/ad_gecisi.py` (yayımlanmış Adiutorius.exe kendini günceller).

## [x] G-1300 · Site kipi: program bir alan adının arkasında, kişinin kutusunda çalışsın (Yağız 23.12)

**Amaç:** `VELA_WEB_ADRESI` verilince program sitenin adresinden gelen isteği kabul eder, masaüstü işlerini kapatır, veri paketini yalnız okur, arama motorlarına kapalıdır. Ayar yokken davranış değişmez.
**Bitme şartı:** `tests/test_site_kipi.py`, `tests/test_site_kutusu.py`, `tests/tarayici/test_site_kipi_sayfasi.py`.
**Dokunulacak dosyalar:** `src/vela/site_mode.py`, `web/app.py`, `web/__main__.py`, `web/version.py`, `data/pack_sync.py`, `web/static/` (index.html, app.css, app.js, settings.js, guide.js, guide-topics.js, i18n), `bulut/site/`, testler.
**Kapsam dışı:** giriş kapısı, yedeği indirme, hesap oturumunun kalıcılığı, uzun testlerin arka plan işine çevrilmesi.

## [x] G-1520 · Vadeli serilerde sözleşme geçişi uyarısı (24.12)

**Hedef:** Petrol, gaz ve tahıl vadelisinde test yapan ya da grafiğe bakan kişi, Yahoo serisinin getiriyi saptırdığını görür.

**Bitme şartı (test):** `tests/test_vadeli_gecis.py`: uyarı tek test, toplu test, strateji karması, karşılaştırma ve atölyede yalnız CL=F, BZ=F, NG=F, ZC=F, ZW=F için bir kez çıkar; grafik cevabında kısa uyarı vardır. Tarayıcıda uyarı kutusu ve üç dil (`tests/tarayici/test_liste_vadeli.py`).

## [x] G-1310 · Strateji kodu dosyaya erişemez (güvenlik, 23.12)

**Amaç:** Atölyeye yazılan ya da başkasından alınan strateji ve gösterge kodu bilgisayardaki dosyaları okuyamaz, yazamaz; ağa ve programlara erişemez. Hazır örnekler ve kayıtlı stratejiler çalışmaya devam eder.
**Bitme şartı:** `tests/test_sandbox_guard.py` (Windows'ta da koşar), `Velmast.exe --test` bir strateji çalıştırır.
**Dokunulacak dosyalar:** `strategies/guard.py`, `strategies/transfer.py`, `strategies/sandbox.py`, `strategies/python_strategy.py`, `indicators/custom.py`, `web/masaustu.py`, `.github/workflows/windows-exe.yml`, testler.

## [x] G-1275 · Programı kaldırmanın kolay yolu (Yağız 23.12)

**Amaç:** Program Windows'un "Yüklü uygulamalar" listesinde görünür; oradan ya da Ayarlar → Hakkında → "Programı kaldır" ile kaldırılır. Kayıtlar için sorulur, varsayılan kalmasıdır.
**Bitme şartı:** `tests/test_kaldirma.py`, `tests/tarayici/test_ayarlar.py`; gerçek Windows denemesi `windows-exe.yml`'de.
**Dokunulacak dosyalar:** `src/vela/web/masaustu_kaldirma.py`, `src/vela/web/masaustu_kopyalar.py`, `src/vela/web/masaustu.py`, `src/vela/web/static/` (index.html, settings.js, i18n), `.github/workflows/windows-exe.yml`, `araclar/windows_benioku.txt`, testler.

## [x] G-1274 · Güncellemeden sonra tek program kalsın (Yağız 23.12)

**Amaç:** Kurulu program açılınca İndirilenler ve masaüstündeki eski kopyalarını (içeriğinden tanıyarak) Geri Dönüşüm Kutusu'na taşır, kısayollarını kendine bağlar. Daha yeni kopyaya, başka dosyalara ve kullanıcı verisine dokunmaz.
**Bitme şartı:** `tests/test_tek_kopya.py`; gerçek Windows denemesi `windows-exe.yml`'de.
**Dokunulacak dosyalar:** `src/vela/web/masaustu_kopyalar.py`, `src/vela/web/masaustu.py`, `.github/workflows/windows-exe.yml`, `araclar/windows_benioku.txt`, testler.

## [x] G-1270…G-1273 · Program eski sürümde kalmasın, hazır veri gelmiyorsa söylesin (Yağız 23.12)

**Amaç:** Güncellenemeyen program nedenini gösterir ve indirme bağlantısı verir; GitHub API'si cevap vermezse sürüm `surum.json`'dan öğrenilir; eski kopya yeniyi ezmez, yeni program eski kopyanın sayfasını göstermez; eski exe'ler ve geçici klasörler birikmez; ısı haritası ilk veri paketini bekler, erişim yoksa nedenini yazar.
**Bitme şartı:** `tests/test_guncelleme_guvenilir.py`, `tests/tarayici/test_ayarlar.py`, `tests/tarayici/test_isi_haritasi_ekrani.py`.
**Dokunulacak dosyalar:** `src/vela/web/masaustu.py`, `src/vela/web/masaustu_guncelle.py`, `src/vela/web/version.py`, `src/vela/web/app.py`, `src/vela/data/pack_sync.py`, `src/vela/web/static/` (index.html, app.css, app.js, settings.js, heatmap.js, i18n), `.github/workflows/windows-exe.yml`, testler.

## [x] G-1262, G-1263, G-1264 · Sonuç geçmişinde ayrıntı ve başka teste gönderme (Yağız 23.12)

**Amaç:** Satıra basınca ayrıntı sekmeden çıkmadan açılır (eğri, ölçüler, geçtiği ve kaldığı sınavlar, nedeni). Aynı strateji kendi varsayımlarıyla Geriye dönük test, Parametre arama ve Çapraz teste gönderilir; o testler kaynağıyla kaydedilir. Çapraz test kendi türüyle, hükmüyle yazılır; deneme sayacı değişmez.
**Bitme şartı:** `tests/tarayici/test_gecmis_ayrintisi.py`, `tests/js/history-exams.test.mjs`, `tests/test_history_api.py`.
**Dokunulacak dosyalar:** `results/history.py`, `research/store.py`, `web/history_api.py`, `web/batch_api.py`, `web/research_api.py`, `web/strategy_test_api.py`, `web/static/index.html`, `css/app.css`, `js/history*.js`, `js/sent-test.js`, `js/equity-chart.js`, `js/cross-verdicts.js`, `js/cross-test.js`, `js/param-search.js`, `js/research*.js`, `js/guide-topics.js`, `i18n/en.json`, `de.json`, testler.

## [x] G-1260, G-1261 · Sonuç geçmişinde sıralama ve favori listeleri (Yağız 23.12)

**Amaç:** Her sütun başlığa basınca sıralanır (ters yön, sonra özgün sıra); kayıtlar kullanıcının adlandırdığı listelere yıldızla eklenir. Kayıtlar ve deneme sayacı değişmez.
**Bitme şartı:** `tests/tarayici/test_gecmis_listeleri.py`, `tests/js/history-lists.test.mjs`.
**Dokunulacak dosyalar:** `web/static/index.html`, `css/app.css`, `js/history.js`, `js/history-lists.js`, `js/history-favorites.js`, `js/scan-sort.js`, `js/guide-topics.js`, `i18n/en.json`, `de.json`, `web/history_api.py`, `sync/records.py`, testler.

## [x] G-1180 · Üst menü çizgisi, satır şeridi, yüklenme simgesi, çizgi rengi, üye olma formu (Yağız 23.12)

**Amaç:** Üst menüde üzerine gelinen düğmenin çizgisi ortadan açılır, ortaya kapanır; liste ve tablo satırında ince şerit; beklerken dönen simge; renk Ayarlar → Tema → Çizgi rengi'nden (varsayılan beyaz); üye olma penceresi okunur ve hizalı.
**Bitme şartı:** `tests/tarayici/test_gorunum_secimi.py`.
**Dokunulacak dosyalar:** `web/static/index.html`, `css/app.css`, `js/theme.js`, `js/settings.js`, `js/dom.js`, `js/app.js`, `i18n/en.json`, `de.json`, testler.

## [x] G-1140 · Rehberde her pencere (Yağız 23.12)

**Amaç:** Her sayfa, sekme ve pencerenin rehberde ne işe yaradığı ve nasıl çalıştığı anlatılır.
**Bitme şartı:** `tests/test_rehber_kapsam.py`: arayüzdeki her pencerenin anlatımı ve EN/DE çevirisi var.
**Dokunulacak dosyalar:** `web/static/js/guide.js`, `guide-topics.js`, `index.html`, `app.css`, `i18n/en.json`, `de.json`, testler.
