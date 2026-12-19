# Görev listesi

Görevler yukarıdan aşağıya yapılır. Her görev `GOREV_SABLONU.md`'ye uyar. Yapılan görev `[x]` ile işaretlenir.
Biten görevler `BACKLOG_ARSIV.md`'de (G-001 … G-123 ve 13.12'ye kadar bitenler; 11.12 ve 13.12'de taşındı); bağımlılık satırı ("Önce G-0xx bitmeli") arşivdeki görevi bitmiş sayar.
Bu dosya uzadıkça biten (`[x]`) görevler aynı sırayla arşivin sonuna taşınır; başlıklar ve taslaklar burada kalır.

## Yeni hedef: TradingView benzeri özel site (2026-11-29, Yağız onayı)

Onaylanan ekran taslağında üç ekran var: grafik ve atölye, yapay zeka araştırması, Finansallar. Kararlar ve gerekçeleri `KARARLAR.md`'de (2026-11-29 · Yeni hedef). Sıra:
1. Veri ve web iskeleti (G-073 … G-077).
2. Ekranın parçaları (aşağıdaki taslak).
3. En son giriş, kod yalıtımı ve yayın.

## Strateji atölyesini ölçülebilir ve ucuz yap (Yağız, 18.12)

Bu beş görev açık görevlerin önündedir ve bu sırayla yapılır; her biri ayrı öneri. Bitene kadar yeni veri kaynağı ya da
yeni ekran önerilmez (Yağız açıkça isterse yapılır). Gerekçe ve bilinen sınırlar `KARARLAR.md`'de (18.12 · Atölye).

## [x] G-810: Kayıtlı stratejiyi sanal portföyde takibe al

**Hedef:** Strateji fikirleri → Kayıtlı stratejiler tablosundaki bir strateji tek düğmeyle mevcut kağıt işlem kaydına (`forward/paper.py`) girer ve açık takiplerin kısa özeti aynı yerde görünür; ileri test süresi erken başlar.

**Bitme şartı (test):**
- `POST /api/paper` `{"strategy", "discovery": true}` stratejinin keşif listesindeki sembollerle takip başlatır; keşif listesi yoksa 400
- Aynı strateji aynı sembol kümesinde ikinci kez takibe alınamaz (açık takip varken 409); durdurulmuş takip engel değildir
- Özet (`paper.summary`) al-tut getirisini de verir (ilk kayıtlı kapanıştan, sembol ortalaması); sahte günlükte elle hesaplanan değere eşit
- Tarayıcı testi: Kayıtlı stratejiler satırında "Takibe al" → liste seçimi → tablonun altındaki "Açık takipler" özetinde satır (başlangıç, gün, strateji, al-tut, fark); "Durdur" satırı kaldırır
- 12.12'de kaldırılan kağıt işlem ekranı geri gelmez (sadece düğme ve özet)

**Dokunulacak dosyalar:** `src/vela/forward/paper.py`, `src/vela/web/paper_api.py`, `src/vela/web/static/js/research-saved.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/*.json`, testler

**Kapsam dışı:** Kağıt işlem sayfası, takip ayrıntı ekranı, takibin kodunu değiştirme.

## [ ] G-811: Yapay zekâ denemesinin maliyetini ölç

**Hedef:** Bir araştırma oturumunun model istek sayısı, belirteçleri ve tahmini maliyeti ölçülür, oturum kaydına yazılır ve ekranda görünür.

**Bitme şartı (test):**
- `GeminiProposer` her cevabın `usageMetadata`'sından girdi, çıktı ve düşünme belirteçlerini model bazında toplar
- Fiyat tablosu tek yerde (model → 1 milyon belirteç başına USD, kaynak ve tarih yorumda); tabloda olmayan modelin maliyeti `None` ("bilinmiyor"), sıfır değil; ücretsiz anahtarla yapılan istek 0
- Toplamlar oturum kaydına (`research_sessions.usage`) yazılır ve uygulama yeniden açılınca da okunur
- Durum satırında "Model istekleri N · tahmini ≈ X ¢" (bilinmiyorsa "bilinmiyor")

**Dokunulacak dosyalar:** `src/vela/research/gemini.py`, `src/vela/research/cost.py` (yeni), `src/vela/research/session.py`, `src/vela/research/store.py`, `src/vela/web/research_api.py`, `src/vela/web/static/js/research.js`, `src/vela/web/static/i18n/*.json`, testler

**Kapsam dışı:** İstek sayısını azaltmak (G-814), haber taramasının maliyeti.

## [ ] G-812: Yapay zekâsız aday kaynağı: hazır şablon taraması

**Hedef:** Dil modeli çağırmayan bir `Proposer` hazır şablonların parametre varyasyonlarını aday olarak verir; değerlendirme, deneme sayımı ve final kuralı aynı kalır.

**Bitme şartı (test):**
- `research/template_scan.py` her şablonun her parametresi için alt sınır–varsayılan–üst sınır aralığından en çok 3 değer seçer
- Sıra kuralını bozan (ör. kısa ortalama ≥ uzun ortalama) ve tekrar eden kombinasyon üretilmez; daha önce denenmiş kod yeniden verilmez
- Denemeler `source="sablon"` ile sayılır; deflated Sharpe ve final kuralı aynı
- 40 adaylık oturum hiç ağ isteği yapmadan biter (ağ çağrısı testte hata verir)

**Dokunulacak dosyalar:** `src/vela/research/template_scan.py` (yeni), `src/vela/research/session.py`, `src/vela/research/store.py`, testler

**Kapsam dışı:** Formdaki seçim (G-813), yeni şablon eklemek.

## [ ] G-813: Strateji fikirleri formunda aday kaynağı seçimi

**Hedef:** Formda "Yapay zekâ (Gemini)" ya da "Yapay zekâsız: hazır şablonlar (ücretsiz)" seçilir; ikincisinde anahtar istenmez. Önce G-812 bitmeli.

**Bitme şartı (test):**
- `POST /api/research/start` `{"source": "sablon"}` anahtar dosyası yokken de oturum başlatır; Gemini çağrılmaz
- Aday tablosunda her adayın kaynağı etiketle görünür ("Gemini" / "Şablon")
- Seçim saklanır (sayfa yeniden açılınca aynı seçenek)

**Dokunulacak dosyalar:** `src/vela/web/research_api.py`, `src/vela/web/static/js/research.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/*.json`, testler

**Kapsam dışı:** Şablon taramasının mantığı.

## [ ] G-814: Yapay zekâ oturumunda istek sayısını azalt

**Hedef:** 40 adaylık oturum 8 yerine en çok 4 istekle biter; aday kaybolmaz. Önce G-811 bitmeli.

**Bitme şartı (test):**
- İstek başına aday sayısı varsayılan 10, 5–10 arasında ayarlanır
- Önerme isteğinde düşünme düzeyi "low"; reddeden model düzeysiz çalışır
- Cevap çıktı sınırına takılırsa (MAX_TOKENS) grup ikiye bölünüp yeniden sorulur (G-788 yöntemi); sahte modelde 40 aday eksiksiz gelir
- Sahte modelle 40 adaylık oturum en çok 4 istekle biter
- Gerçek bir oturumun öncesi/sonrası maliyeti ve hatalı aday oranı `ILERLEME.md`'de

**Dokunulacak dosyalar:** `src/vela/research/gemini.py`, `src/vela/research/session.py`, `src/vela/web/research_api.py`, `src/vela/web/static/js/research.js`, `src/vela/web/static/index.html`, testler

**Kapsam dışı:** Model değiştirmek, istemi baştan yazmak.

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

## [ ] G-782: Haber olay türleri İlişki istatistiğinde neden olur

**Hedef:** Kayıttaki olay türleri hizalı tabloya `haber:<tür>` sütunu olarak girer (iş günü başına satır sayısı, hafta sonu pazartesiye) ve olay kütüphanesinde neden olarak seçilebilir; en az `step.MIN_SAMPLE` günü olan tür gösterilir.

**Bitme şartı (test):**
- Yeterli günü olmayan tür listede yoktur; olan tür vardır.
- Satır sadece yayın gününe ya da sonrasına düşer (geleceğe bakmama testi).

**Dokunulacak dosyalar:** `src/vela/data/panel.py`, `src/vela/causal/events.py`, ilgili testler

**Kapsam dışı:** Eski haberlerin geriye dönük toplanması.

## [ ] G-799: Wikipedia olay kaydı olay kütüphanesine girer

**Hedef:** Gizli depodaki Wikipedia olay kaydı (`causal.wiki_log`, 2005'ten bugüne sınıflanmış maddeler) gece işinde okunur ve haber olay türlerinin geçmişi olarak olay kütüphanesine yazılır: nadir türler (darbe, temerrüt, banka batması, seçim) günlük haberden 30 örneğe yıllarca ulaşmaz, bu kayıt 20 yıllık geçmiş verir.

**Bitme şartı (test):**
- Bir tür × bölge için olay günü, o gün o türde en az bir maddesi olan gündür; aynı konu başlığı altındaki ardışık günler tek olaydır (ilk gün). Hafta sonu maddesi pazartesiye yazılır.
- `important` tek başına süzgeç değildir: kural tür, bölge ve konu başlığıyla kurulur (gerekçe `KARARLAR.md`, G-798).
- Kayıt yoksa ya da özeti tutmuyorsa gece işi durmaz; kütüphane bu türler olmadan yazılır.

**Dokunulacak dosyalar:** `src/vela/causal/event_pack.py`, `src/vela/causal/events.py`, vela-veri `gece-veri.yml`, ilgili testler

**Kapsam dışı:** Maddelerin programda gösterilmesi (CC BY-SA 4.0: kaynak ve gün sayfası bağlantısı gerekir); haber kaydıyla aynı olayın eşleştirilmesi.

## [ ] G-803: Haber arşivi sekmesi tarama durumunu gösterir

**Hedef:** Haberler → "Haber arşivi" sekmesi, arşivin içerik listesindeki tarama durumunu (`haber-olaylari-icerik.json` → `status`, G-802) gösterir: sorunlu kaynaklar (okunamıyor, aksıyor, sessiz, taşıyor; ne zamandan beri) ve kaydın eksik olduğu dönemler. Sorun yoksa hiçbir şey görünmez.

**Bitme şartı (test):**
- `GET /api/news/archive` cevabında `status` vardır (`feeds`, `gaps`); içerik listesinde anahtar yoksa ikisi de boş listedir.
- Sorunlu kaynak ya da boşluk varken sekmede uyarı satırı görünür, yokken görünmez (tarayıcı testi); metinler iki sözlükte de vardır.

**Dokunulacak dosyalar:** `src/vela/web/news_api.py`, `src/vela/web/static/js/news-archive.js`, `src/vela/web/static/index.html`, iki sözlük, ilgili testler

**Kapsam dışı:** Durumun hesaplanması (`causal/scan_health.py`); kaynak adreslerinin düzeltilmesi.

## [ ] G-804: Olay istatistikleri kaydın eksik olduğu günleri ayırır

**Hedef:** Haber olay kaydından gün başına olay sayan her hesap (aylık olay etkileri tablosu, G-782 sütunları) boşluk kaydındaki (`haber-bosluklar.csv`, `scan_health.gaps`) günleri "olay yok" saymaz: o günler boş bırakılır ve çıktıda kaç günün ayrıldığı yazılır.

**Bitme şartı (test):**
- Boşluk aralığına düşen iş günü sayıma 0 olarak değil boş olarak girer; aralık dışındaki günler değişmez.
- Boşluk kaydı yoksa hesap eskisi gibi çalışır.

**Dokunulacak dosyalar:** `src/vela/causal/effect_pack.py`, `src/vela/data/panel.py`, ilgili testler

**Kapsam dışı:** Eksik başlıkların başka kaynaktan tamamlanması.
