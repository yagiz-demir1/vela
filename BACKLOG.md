# Görev listesi

Görevler yukarıdan aşağıya yapılır. Her görev `GOREV_SABLONU.md`'ye uyar. Yapılan görev `[x]` ile işaretlenir.
Biten görevler `BACKLOG_ARSIV.md`'de (G-001 … G-123 ve 13.12'ye kadar bitenler; 11.12 ve 13.12'de taşındı); bağımlılık satırı ("Önce G-0xx bitmeli") arşivdeki görevi bitmiş sayar.
Bu dosya uzadıkça biten (`[x]`) görevler aynı sırayla arşivin sonuna taşınır; başlıklar ve taslaklar burada kalır.

## Yeni hedef: TradingView benzeri özel site (2026-11-29, Yağız onayı)

Onaylanan ekran taslağında üç ekran var: grafik ve atölye, yapay zeka araştırması, Finansallar. Kararlar ve gerekçeleri `KARARLAR.md`'de (2026-11-29 · Yeni hedef). Sıra:
1. Veri ve web iskeleti (G-073 … G-077).
2. Ekranın parçaları (aşağıdaki taslak).
3. En son giriş, kod yalıtımı ve yayın.

## Strateji atölyesini ölçülebilir ve ucuz yap (Yağız 18.12; açık görevlerin önünde, bu sırayla, her biri ayrı öneri)

Gerekçe ve bilinen sınırlar `KARARLAR.md`'de (18.12 · Strateji atölyesi). Bu beş görev bitene kadar yeni veri kaynağı ya da yeni ekran önerilmez (Yağız açıkça isterse yapılır).

## [ ] G-812: Gerçek oturumda istek azaltmanın maliyetini ve kalitesini ölç

**Hedef:** G-811'in gerçek etkisi (maliyet ve hatalı aday oranı) Yağız'ın anahtarıyla iki gerçek oturumda ölçülüp yazılır. Önce G-808 ve G-811 bitmeli.

**Bitme şartı (test):**
- Aynı istek, liste ve 40 bütçeyle iki oturum: "İstek başına" 5 (eski) ve 10 (yeni); her birinin durum satırındaki model isteği, tahmini maliyet ve hatalı aday sayısı `ILERLEME.md`'ye yazılır
- `tests/test_istek_azaltma.py` yeşil kalır (40 aday ≤ 4 istek)

**Dokunulacak dosyalar:** `ILERLEME.md` (gerekirse `KARARLAR.md`: varsayılan 10 kalsın mı)

**Kapsam dışı:** Kod değişikliği (sonuç kötüyse ayrı görev).

**Örnek girdi → çıktı:** 5/istek → "Model istekleri 8 · ≈ X ¢ · hatalı 3/43"; 10/istek → "4 · ≈ Y ¢ · hatalı k/m"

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

Yağız'ın sırası (gerekçe ve bilinen sınırlar `KARARLAR.md`, 19.12): A) Wikipedia doldurmasından önce bitecekler: G-813 (ayrı anahtar ve harcama defteri; bitti), G-814, G-815, G-816, G-817, G-818, G-819. B) Doldurma bir görev değil, çalıştırmadır: Yağız yeni projenin harcama sınırını koyunca önce bekleyen başlıklar sınıflanır, sonra Wikipedia kaydı 2005'ten doldurulur (batch). C) Sonra sırayla G-799, G-804, G-803, G-782. D) G-820 bağımsızdır. Her görev ayrı öneri; birleştirme Yağız'ın onayıyla. Yağız'ın 2. ve 4. maddesi görev boyu kuralı yüzünden ikişer göreve bölündü (G-814 + G-815, G-817 + G-818).

## [ ] G-814: Haber taraması Flex katmanında çalışır

**Hedef:** 4 saatlik haber taramasının istekleri Gemini'nin Flex katmanında gider (Yağız'ın notu: yarı fiyat, cevap dakikalar içinde; `service_tier`). Alanın doğru değeri ve destekleyen modeller işe başlarken resmi belgeden doğrulanır. Önce G-813 bitmeli.

**Bitme şartı (test):**
- Haber taramasının isteğinde katman alanı vardır; strateji fikirlerinin isteklerinde yoktur
- Flex isteği reddedilirse tam fiyatlı istek gönderilmez: kalan başlıklar bekleyen olarak yazılır (G-800) ve neden özete girer
- Özet ve harcama defteri satırı katmanı ve belirteç sayılarını taşır; maliyet katmanın fiyat çarpanıyla hesaplanır (çarpan fiyat tablosunda, kaynağıyla)

**Dokunulacak dosyalar:** `src/vela/research/gemini.py`, `src/vela/research/cost.py`, `src/vela/research/spend.py`, `src/vela/causal/headline_log.py`, ilgili testler

**Kapsam dışı:** Batch (G-815); Wikipedia kaydı.

## [ ] G-815: Wikipedia doldurması ve bekleyen başlıklar Batch API ile sınıflanır

**Hedef:** Wikipedia kaydının doldurması (2005'ten bugüne ≈ 1.160 istek) ve bekleyen ya da eski sürüm başlıkların yeniden sınıflanması Gemini Batch API ile yapılır (Yağız'ın notu: yarı fiyat, sonuç en geç 24 saatte): bir çalışma işi gönderir, sonraki çalışmalar sonucu toplar. Önce G-813 bitmeli.

**Bitme şartı (test):**
- Gönderilen batch işinin kimliği ve kapsadığı günler/satırlar kayda yazılır; sonuç gelmeden yeniden çalışan iş aynı satırları ikinci kez göndermez (parası ödenmiş satır yeniden sorulmaz)
- Sonuç toplanırken mevcut kurallar aynen geçerlidir: özeti tutmayan dosya reddedilir; etiketsiz oranı %10'u geçen gün yazılmaz ve yeniden sorulur
- Yarıda kalan batch işinde (kısmen tamamlanan, süresi dolan, iptal edilen) tamamlanan satırlar yazılır, kalanı yeniden gönderilir
- Harcama defteri satırı katmanı "batch" ve o katmanın fiyat çarpanını taşır

**Dokunulacak dosyalar:** `src/vela/research/` (batch istemcisi), `src/vela/causal/wiki_log.py`, `src/vela/causal/headline_log.py`, `src/vela/research/cost.py`, ilgili testler; vela-veri iş akışları

**Kapsam dışı:** 4 saatlik canlı tarama (G-814); nadir türlere ikinci soru (G-818).

## [ ] G-816: Açıkça ilgisiz başlıklar modele gönderilmez (ön filtre)

**Hedef:** Spor, magazin, hava durumu, yaşam tarzı ve kültür-sanat başlıkları ve maddeleri modele gitmez; kayıtta türsüz ve "elendi (filtre)" işaretiyle durur (silinmez; G-786'daki "her başlık genel kayıtta" kuralı bozulmaz).

**Bitme şartı (test):**
- Elenen başlık genel kayda girer, türü boştur, işareti "elendi (filtre)"dir; modele giden istemde ve önemli kayıtta yoktur
- Wikipedia'da 2010 ve sonrasının maddeleri sayfanın konu başlığıyla, daha eski maddeler ve haber başlıkları tek dosyadaki anahtar kelime listesiyle elenir
- Ölçüm komutu, filtrenin mevcut kayıtta eleyeceği satır oranını ve modelin "önemli" dediklerinden eleyeceği oranı verir; gerçek arşivde ikincisi en fazla %1'dir (ölçülen sayılar `ILERLEME.md`'de)

**Dokunulacak dosyalar:** `src/vela/causal/` (filtre modülü), `veri/` (anahtar kelime listesi, tek dosya), `src/vela/causal/headline_log.py`, `src/vela/causal/wiki_log.py`, ilgili testler

**Kapsam dışı:** İstemin değişmesi (G-817); elenenlerin programda gösterilmesi.

## [ ] G-817: Sabit test setiyle tür doğruluğu ölçülür; bilinen karışıklıklar istemde düzeltilir

**Hedef:** 300 haber başlığı ve 200 Wikipedia maddesinden sabit, etiketli bir test seti vardır (etiket Claude'un; emin olmadıkları Yağız'a sorulur); her istem sürümünün tür doğruluğu bu setle ölçülür ve yeni istem en az eskisi kadar doğru değilse kabul edilmez.

**Bitme şartı (test):**
- Ölçüm komutu bir istem sürümü için doğruluğu ve en çok karışan tür çiftlerini verir (sahte modelle test edilir); set gizli depoda durur (başlıklar gizli veridir)
- Bilinen karışıklıklar istemde örnekle düzeltilir: olağanüstü hâlin kalkması darbe değildir, siber saldırı kaza değildir; set bu örnekleri içerir
- Yeni istem sürümünün gerçek ölçümü eskisinden düşük değildir (iki sayı `KARARLAR.md`'de)

**Dokunulacak dosyalar:** `src/vela/causal/` (ölçüm), `src/vela/causal/headline_log.py`, `src/vela/causal/wiki_log.py` (istemler), ilgili testler; vela-veri: test seti ve ölçüm iş akışı

**Kapsam dışı:** Nadir türlere ikinci soru (G-818); tür listesinin değişmesi.

## [ ] G-818: Nadir türler ikinci kez sorulur; cevaplar uyuşmazsa "belirsiz"

**Hedef:** Modelin nadir türlerden birini (darbe, temerrüt, banka batması, hükümet değişikliği) verdiği satırlar, yalnız o satırlar için ikinci kez sorulur; iki cevap uyuşmazsa tür "belirsiz" yazılır. Önce G-815 ve G-817 bitmeli.

**Bitme şartı (test):**
- İkinci istek yalnız nadir tür alan satırları taşır; böyle satır yoksa ek istek gitmez
- İki cevap aynıysa tür kalır; farklıysa "belirsiz" yazılır ve satır o nadir türle olay sayılmaz
- Wikipedia kaydında ikinci soru aynı batch akışının devamıdır (ayrı elle adım yoktur)

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/wiki_log.py`, `src/vela/causal/events.py`, ilgili testler

**Kapsam dışı:** Nadir tür listesinin genişletilmesi.

## [ ] G-819: Önem kuralı: aynı olayı en az N kuruluş yazdıysa olay önemlidir

**Hedef:** Aynı olay anahtarını en az N farklı kuruluş yazdıysa olay önemli sayılır; modelin kendi önem işareti ayrı sütunda kalır ve iki yöntemin uyuşması ölçülür.

**Bitme şartı (test):**
- Aynı kuruluşun farklı akışları (AA Ekonomi, Güncel, Dünya) tek kuruluş sayılır; eşleme tek yerdedir
- Kayıtta iki ayrı alan vardır (modelin işareti, kaynak sayısı kuralı); arşiv biçimi sadece eklemeyle genişler, okuyan taraf (Haber arşivi sekmesi) bozulmaz
- Ölçüm komutu N = 2, 3, 4 için önemli olay sayısını ve modelin işaretiyle uyuşma oranını verir; seçilen N `KARARLAR.md`'de
- Wikipedia kaydına uygulanmaz (orada tür ve bölge kullanılır, G-798)

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/headline_archive.py`, `src/vela/causal/headlines.py`, ilgili testler

**Kapsam dışı:** Bölgeye göre ayrı eşik (bilinen sınır, `KARARLAR.md`).

## [ ] G-820: Haber taraması dış zamanlayıcıdan da başlar; 6 saat tarama yoksa bildirim gelir

**Hedef:** Haber işi GitHub dışındaki ücretsiz bir zamanlayıcıdan (cron-job.org gibi) GitHub API'si üzerinden de başlatılabilir; anahtar yalnız bu işi başlatabilen en dar yetkidedir (kurulum Yağız'la adım adım). 6 saattir tamamlanmış tarama yoksa bildirim gelir (e-posta ya da Telegram; Yağız seçer).

**Bitme şartı (test):**
- Gözcü, son tamamlanan taramanın zamanı 6 saatten eskiyse bildirim gönderir, yeniyse göndermez (sahte göndericiyle); aynı kesinti için yeniden göndermez
- Kurulum adımları ve anahtarın yetkisi belgede yazılıdır; anahtar hiçbir dosyada yoktur

**Dokunulacak dosyalar:** `.github/kontrol/` (gözcü ve testi), ilgili iş akışı, belge; vela-veri iş akışı gerekirse

**Kapsam dışı:** Taramanın sunucuya taşınması.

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
