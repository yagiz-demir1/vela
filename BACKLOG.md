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

## [ ] G-828: Strateji fikirlerinde "Kendi yazdığım strateji" aday kaynağı (yapay zekâsız)

**Hedef:** Kullanıcı kendi Python stratejisini yazar ya da kayıtlı stratejisini yükler; seçilen sembollerde aynı değerlendirme (geliştirme dönemi, şans düzeltmesi, rapor, kaydet, final, çapraz test) uygulanır.

**Bitme şartı (test):**
- `POST /api/research/start` `source: "kendi"` + `code` → tek adaylı oturum; kod boşsa ya da denetimden geçmiyorsa 400; deneme kaynağı "kendi"
- Sayfada kaynak "Kendi yazdığım strateji" seçilince kod alanı ve "Kayıtlı stratejiden yükle" görünür; başlatınca aday tabloda "Kendi" etiketiyle çıkar

**Dokunulacak dosyalar:** `src/vela/research/own_code.py` (yeni), `src/vela/web/research_api.py`, `src/vela/research/session.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/research.js`, `src/vela/web/static/css/app.css`, testler

**Kapsam dışı:** Kural kurucu ya da formülle yazım (grafik altındaki strateji panelinde zaten var).

## [ ] G-829: Parametre arama motoru: kayıtlı stratejinin parametreleri aralıklarla çok sembolde denenir

**Hedef:** Strateji kodundaki `parametreler={...}` değerleri başlangıç:bitiş:adım aralıklarıyla değiştirilip her kombinasyon araştırma oturumunda bir aday olarak değerlendirilir.

**Bitme şartı (test):**
- `code_params(kod)` sayı parametrelerini okur; `with_params(kod, {"hizli": 20})` sadece o değeri değiştirir (yorumlar korunur)
- `POST /api/research/start` `source: "parametre"`, `code`, `ranges` → kombinasyon sayısı kadar aday (en çok 200; fazlası 400), deneme kaynağı "parametre"
- Bilinmeyen parametre adı ya da adım ≤ 0 → 400

**Dokunulacak dosyalar:** `src/vela/research/param_grid.py` (yeni), `src/vela/web/research_api.py`, `src/vela/research/session.py`, testler

**Kapsam dışı:** Arayüz (G-830).

## [ ] G-830: "Parametre arama" sekmesi (Strateji fikirleri ile Çapraz test arasında)

**Hedef:** Kayıtlı strateji seçilir, her sayı parametresi için başlangıç/bitiş/adım yazılır, semboller seçilir; sonuçlar parametre sütunlarıyla sıralı tabloda görünür, seçili kombinasyonun raporu Strateji fikirlerinde açılır.

**Bitme şartı (test):**
- Atölye sekmelerinde sıra: Sonuç geçmişi, Strateji fikirleri, Parametre arama, Çapraz test, İlişki istatistiği
- Strateji seçilince parametre satırları koddan dolar; kombinasyon sayısı yazılır; 200'ü geçince Başlat kapalı
- Başlatınca tablo her kombinasyonu parametre değerleriyle gösterir; satırdaki "Raporu aç" Strateji fikirlerinde o adayı seçer

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/param-search.js` (yeni), `src/vela/web/static/js/research-symbols.js`, `src/vela/web/static/js/research.js`, `src/vela/web/static/js/pages.js`, `src/vela/web/static/js/app.js`, `src/vela/web/static/css/app.css`, rehber/çeviri dosyaları, testler

**Kapsam dışı:** Kayan pencere (walk-forward) ve sağlamlık haritası (grafik altındaki Tarama'da var).

## Strateji atölyesini ölçülebilir ve ucuz yap (Yağız 18.12; açık görevlerin önünde, bu sırayla, her biri ayrı öneri)

Gerekçe ve bilinen sınırlar `KARARLAR.md`'de (18.12 · Strateji atölyesi). Bu beş görev bitene kadar yeni veri kaynağı ya da yeni ekran önerilmez (Yağız açıkça isterse yapılır).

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

### Haber sınıflaması ve Gemini harcaması (Yağız 18.12)

Yağız'ın sırası (gerekçe ve bilinen sınırlar `KARARLAR.md`, 19.12): A) Wikipedia doldurmasından önce bitecekler: G-813 (ayrı anahtar ve harcama defteri; bitti), G-814 (tarama Flex katmanında; bitti), G-815 (Wikipedia doldurması Batch API ile; bitti), G-821 (bekleyen başlıklar Batch API ile; bitti), G-816 (ön filtre, haber başlıkları; bitti), G-822 (ön filtre, Wikipedia; bitti), G-817 (test seti ve doğruluk ölçümü; bitti), G-823 (yeni türler ve istem düzeltmeleri; bitti), G-818 (nadir türlere ikinci soru, eşzamanlı yollar; bitti), G-824 (ikinci soru, başlıkların batch yolu; bitti), G-825 (ikinci soru, Wikipedia batch yolu; bitti), G-819 (önem kuralı; bitti). B) Doldurma bir görev değil, çalıştırmadır: Yağız yeni projenin harcama sınırını koyunca önce yeni istemin doğruluğu ölçülür (G-817'nin komutu; eskisinden düşükse istem geri alınır), sonra bekleyen başlıklar sınıflanır, sonra Wikipedia kaydı 2005'ten doldurulur (batch). C) Sonra sırayla G-799, G-804, G-803, G-826 (G-819'un devamı: kuruluş sayısı sekmede), G-782. D) G-820 (tarama gözcüsü ve 6 saat uyarısı; bitti. Dış zamanlayıcı 11.12'den beri kurulu). Her görev ayrı öneri; birleştirme Yağız'ın onayıyla. Yağız'ın 2. ve 4. maddesi görev boyu kuralı yüzünden bölündü (G-814 + G-815 + G-821, G-817 + G-823 + G-818 + G-824 + G-825).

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

## [ ] G-826: Haber arşivi sekmesi kuruluş sayısını gösterir ve "en az N kuruluş" süzgeci sunar

**Hedef:** Haber arşivi sekmesinde başlığın olayını kaç kuruluşun yazdığı görünür ve liste önem kuralına (`headline_log.IMPORTANT_ORGS`) göre süzülebilir; modelin "önemli" süzgeci ayrı kalır.

**Bitme şartı (test):**
- `/api/news/archive` satırında kuruluş sayısı vardır; `wide=1` sadece olayı en az `IMPORTANT_ORGS` kuruluşun yazdığı başlıkları döner, `important=1` ile birlikte verilince ikisini de sağlayanları
- Sekmede süzgeç kutusu vardır, varsayılan kapalıdır ve seçim saklanır (tarayıcı testi)
- Kuruluş sayısı sütunundan önce yazılmış arşiv dosyasında süzgeç boş liste döner, hata vermez

**Dokunulacak dosyalar:** `src/vela/web/news_api.py`, Haber arşivi sekmesinin sayfa dosyaları, ilgili testler

**Kapsam dışı:** Grafik işaretlerinin, olay paketinin ve canlı haber akışının kurala geçmesi (Yağız'ın kararı gerekir; iki yöntemin ölçümü `KARARLAR.md`, 19.12, G-819).

## [ ] G-804: Olay istatistikleri kaydın eksik olduğu günleri ayırır

**Hedef:** Haber olay kaydından gün başına olay sayan her hesap (aylık olay etkileri tablosu, G-782 sütunları) boşluk kaydındaki (`haber-bosluklar.csv`, `scan_health.gaps`) günleri "olay yok" saymaz: o günler boş bırakılır ve çıktıda kaç günün ayrıldığı yazılır.

**Bitme şartı (test):**
- Boşluk aralığına düşen iş günü sayıma 0 olarak değil boş olarak girer; aralık dışındaki günler değişmez.
- Boşluk kaydı yoksa hesap eskisi gibi çalışır.

**Dokunulacak dosyalar:** `src/vela/causal/effect_pack.py`, `src/vela/data/panel.py`, ilgili testler

**Kapsam dışı:** Eksik başlıkların başka kaynaktan tamamlanması.
