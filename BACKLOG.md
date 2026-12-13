# Görev listesi

Görevler yukarıdan aşağıya yapılır. Her görev `GOREV_SABLONU.md`'ye uyar. Yapılan görev `[x]` ile işaretlenir.
Biten görevler `BACKLOG_ARSIV.md`'de (G-001 … G-123 ve 13.12'ye kadar bitenler; 11.12 ve 13.12'de taşındı); bağımlılık satırı ("Önce G-0xx bitmeli") arşivdeki görevi bitmiş sayar.
Bu dosya uzadıkça biten (`[x]`) görevler aynı sırayla arşivin sonuna taşınır; başlıklar ve taslaklar burada kalır.

## Yeni hedef: TradingView benzeri özel site (2026-11-29, Yağız onayı)

Onaylanan ekran taslağında üç ekran var: grafik ve atölye, yapay zeka araştırması, Finansallar. Kararlar ve gerekçeleri `KARARLAR.md`'de (2026-11-29 · Yeni hedef). Sıra:
1. Veri ve web iskeleti (G-073 … G-077).
2. Ekranın parçaları (aşağıdaki taslak).
3. En son giriş, kod yalıtımı ve yayın.

## [ ] G-233: Endekse göre göreli güç, 2. parça: strateji testi, formül ve kural kurucu (Yağız 11.12)

**Hedef:** `goreli_guc` strateji testinde (kod, formül, kural kurucu) da değer versin. Şimdi endeks mumları sadece grafik isteğinde okunuyor; strateji kodu ayrı süreçte çalıştığı için değer boş kalıyor, kural kurucuda gizli.

**Bitme şartı (test):**
- Strateji testi isteği endeksin günlük mumlarını da okur ve strateji sürecine verir; `goreli_guc(0, 20) > 0` formülü sahte veride işlem üretir
- Kural kurucuda `goreli_guc` seçilebilir (`CHART_ONLY_INDICATORS`'tan çıkar)
- Geleceğe bakmama testi endeks verisiyle geçer

**Dokunulacak dosyalar:** `src/vela/web/app.py`, `src/vela/strategies/sandbox.py`, `src/vela/indicators/relative.py`, `src/vela/web/static/js/indicators.js`, testler

**Kapsam dışı:** Toplu test ve tarayıcıda göreli güç.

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

## [x] G-780: Haber olay kaydı: zamanlanmış sınıflama ve yeni kaynaklar

**Hedef:** `vela-veri`'de saatte bir RSS başlıkları okunur, yeni başlıklar bir kez Gemini ile olay türüne çevrilir ve önemliler `kayit/haber-olaylari` dalındaki `haber-olaylari.csv`'ye eklenir.

**Bitme şartı (test):**
- Önemli başlıklar zaman, kaynak, bölge, tür, özet, başlık, bağlantı, model ve istem sürümüyle kayda yazılır; haber metni yazılmaz.
- Aynı başlık ikinci çalışmada modele gitmez; görülenler dosyası kaybolsa da kayıttaki başlıklar yeniden eklenmez.
- Model hata verirse hiçbir dosya değişmez.
- 150'den fazla yeni başlık ayrı çağrılarla sınıflanır.
- Akış denemesi (`--dene`) her akışın okunup okunmadığını yazar; anahtar yoksa çıkış kodu 2.

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/headlines.py`, `tests/test_causal_headline_log.py`, `tests/test_causal_headlines.py`

**Kapsam dışı:** Programın kaydı indirmesi (G-781), olay türlerinin İlişki istatistiğinde neden olması (G-782).

## [ ] G-781: Program haber olay kaydını indirir ve güncel durumda kullanır

**Hedef:** "Başlıkları güncelle" `kayit/haber-olaylari` dalından `haber-olaylari.csv`'yi de indirir (aynı salt okunur anahtar); RSS güncel durum kipi kayıtta son 48 saatte satır varsa yeniden sınıflamak yerine onu kullanır.

**Bitme şartı (test):**
- Anahtar varken dosya indirilir ve yerelde saklanır; anahtar yoksa canlı tarama eskisi gibi çalışır.
- Kayıtta son 48 saatte satır varsa güncel durum kipinde model çağrılmaz.

**Dokunulacak dosyalar:** `src/vela/data/news_sync.py`, `src/vela/causal/headlines.py`, ilgili testler

**Kapsam dışı:** Olay türlerinin neden olarak ölçülmesi (G-782).

## [ ] G-782: Haber olay türleri İlişki istatistiğinde neden olur

**Hedef:** Kayıttaki olay türleri hizalı tabloya `haber:<tür>` sütunu olarak girer (iş günü başına satır sayısı, hafta sonu pazartesiye) ve olay kütüphanesinde neden olarak seçilebilir; en az `step.MIN_SAMPLE` günü olan tür gösterilir.

**Bitme şartı (test):**
- Yeterli günü olmayan tür listede yoktur; olan tür vardır.
- Satır sadece yayın gününe ya da sonrasına düşer (geleceğe bakmama testi).

**Dokunulacak dosyalar:** `src/vela/data/panel.py`, `src/vela/causal/events.py`, ilgili testler

**Kapsam dışı:** Eski haberlerin geriye dönük toplanması.
