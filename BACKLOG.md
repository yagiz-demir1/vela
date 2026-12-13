# Görev listesi

Görevler yukarıdan aşağıya yapılır. Her görev `GOREV_SABLONU.md`'ye uyar. Yapılan görev `[x]` ile işaretlenir.
Biten görevler `BACKLOG_ARSIV.md`'de (G-001 … G-123 ve 13.12'ye kadar bitenler; 11.12 ve 13.12'de taşındı); bağımlılık satırı ("Önce G-0xx bitmeli") arşivdeki görevi bitmiş sayar.
Bu dosya uzadıkça biten (`[x]`) görevler aynı sırayla arşivin sonuna taşınır; başlıklar ve taslaklar burada kalır.

## Yeni hedef: TradingView benzeri özel site (2026-11-29, Yağız onayı)

Onaylanan ekran taslağında üç ekran var: grafik ve atölye, yapay zeka araştırması, Finansallar. Kararlar ve gerekçeleri `KARARLAR.md`'de (2026-11-29 · Yeni hedef). Sıra:
1. Veri ve web iskeleti (G-073 … G-077).
2. Ekranın parçaları (aşağıdaki taslak).
3. En son giriş, kod yalıtımı ve yayın.

"**Yapan:** Claude" yazan görevleri ajan almaz (bkz. `KARARLAR.md`).

## Durma noktası (2026-12-01, Yağız)

Ajan G-093 ve G-094 bitince durur. Yeni `## [ ]` görevi Yağız onaylamadan eklenmez (Claude dahil).
- **Neden çalışır:** Ajan, model çağırmadan önce sıradaki görevi seçer (`ajan.py --sec`). Bekleyen görev yoksa
  çalışma birkaç saniyede biter: model isteği yok, ücretli Gemini'ye geçilmez, para harcanmaz.
- **Saatlik çalışma:** Sürer ama boşta biter; depo herkese açık olduğu için GitHub Actions ücretsiz.
- **Bölünen görev:** Bir görev bölünürse kalan parçası aynı işin devamıdır ve yapılır; yeni konu açılmaz.
- **Yeniden başlatmak için:** Yağız'ın onayladığı görevler `## [ ]` başlığıyla buraya eklenir.

## Faz 3 öncesi geliştirmeler (2026-12-06, Yağız onayı: "küçük olanları hallet; ikinci haricinde olanları yap; ekrandaki eksikleri ve çalışmayan düğmeleri tamamla; 2'ye geçmeden bekle")

Program gerçek işlem yapmaz; sadece takip, izleme ve strateji testi. Sıra: küçükler (Claude) → faiz dosyalarının kendiliğinden güncellenmesi → kayıtlı stratejilerin bugünkü durumu → hazır stratejiler ve kural kurucu → ekran denetimi. Portföy düzeyinde stratejiler bu turda yok (Yağız bekleyecek). Ajana üç bağımsız saf Python görevi (G-124, G-125, G-126); indirme betiği, iş akışı, API ve ekran Claude'da.

## Genel uygulama turu (2026-12-06, Yağız onayı: "6'yı, 4'ü, 3'ü (şart), 2'yi kesinlikle yapalım")

Nedensellik (Faz 3) öncesi uygulamaya yeni işlevler. Onaylanan: (2) alarmlar, (3) kendi göstergesini Python'la yazmak, (4) karşılaştırmalı grafik ve dış seriler (faiz, enflasyon, reel faiz) alt panelde, (6) piyasa özeti sayfası. (1) haber ve duyuru arşivi düşünülecek; (5) olay işaretleri, (7) portföy takibi, (8) fikir defteri, (9) çoklu grafik onaylanmadı.
Tasarım kuralı: yeni her kayıt (alarm, gösterge, …) baştan `user` alanı taşır (varsayılan "ben"); hesaplar gelince taşıma gerekmez.
İş bölümü: saf Python hesapları ajanda (G-132 … G-135, birbirinden bağımsız). Claude'da (sonraki adımlar, ajan almaz):
- Kendi göstergesi: kodu ayrı süreçte çalıştırma (`sandbox.py`), kayıt klasörü (`veri/gostergeler/`), API, editör ekranı, grafikte çizim; kayıtlı göstergeler strateji kodunda (`g.<ad>`), kural kurucuda ve tarayıcıda da kullanılabilsin.
- Alarmlar: API (ekle, listele, aç/kapat, sil, kontrol), "Alarmlar" sayfası, grafikten hızlı alarm, açık sayfada periyodik kontrol ve tarayıcı bildirimi; Telegram isteğe bağlı (anahtar Yağız'da).
- Karşılaştırmalı grafik: ikinci sembolü yüzde olarak üst üste, oran grafiği; dış seriler alt panelde (`data/external.py`).
- Piyasa özeti sayfası: endeksler, kurlar, emtialar, faiz ve enflasyon, listede en çok yükselen/düşen, ısı haritası.

## [x] G-671: Temizlik: kalan kopyalar, kullanılmayan adlar, biten görevler arşive (Yağız 12.12: "gereksiz kodları silme ... daha az kodlu")
- **Hedef:** Dördüncü temizlik turunda ölçümle bulunan gereksiz kod ve okuma yükü kalkar; davranış değişmez.
- **Ölçüm (başlangıç):** `src` 47.000 satır; kopya blok oranı %0,14 (jscpd, 6 blok); hiçbir giriş noktasından ulaşılamayan modül ya da
  kullanılmayan fonksiyon yok (bekçi testleri); 4 kullanılmayan Python adı, 4 kullanılmayan JS içe aktarması.
- **Yapılan:** `BACKLOG.md`'deki 61 biten görev arşive (100 → 15 KB; her çalışmanın başında okunan dosya). Kopyalar tek yerde:
  sonuç kaydı satırı (`history._as_dict`), şemalı model çağrısı ve JSON öğeleri (`propose.call`, `propose.json_items`; 4 kopya),
  evren seçimi (`dom.fillUniverses`), seri grubu seçenekleri (`causal-ask.js` `columnGroup`). Kullanılmayan içe aktarmalar ve bir
  değişken silindi. Ölü kod bekçisinin artık gerekmeyen iki istisnası (`vela.data.pack`) kalktı.
- **Dokunulacak dosyalar:** `BACKLOG.md`, `BACKLOG_ARSIV.md`, `src/vela/results/history.py`, `src/vela/causal/{propose,ask,auto,confound,deep,trials}.py`, `src/vela/scan/valuation.py`, `src/vela/web/masaustu_guncelle.py`, `static/js/{dom,strategy-batch,strategy-status,causal-ask,app,research,strategy,strategy-portfolio}.js`, `tests/test_olu_kod.py`, `tests/test_temizlik_g671.py` (yeni).
- **Bitme şartı:** `tests/test_temizlik_g671.py` (şemalı/şemasız model çağrısı, JSON öğeleri, sonuç kaydı listede ve tek kayıtta aynı alanlar, taşınan 61 görev `BACKLOG.md`'de yok, arşivde var); bütün test takımı geçer.
- **Kapsam dışı:** beklemedeki Gemini ajanı (`.github/ajan`, 6.045 satır) ve kaynak koddan kurulum yolu (`kur.bat`, ~2.000 satır): Yağız'ın kararı. Nedensellikte "geliştiriliyor" diye ayrılmış üç fonksiyon.

## [x] G-672: Büyük silme: beklemedeki Gemini kodlama ajanı ve kaynak koddan Windows kurulumu (Yağız 13.12: "İkisini de sil")
- **Hedef:** Kullanılmayan iki büyük blok depodan kalkar; program sadece `Adiutorius.exe` olarak kurulur. Programın davranışı değişmez.
- **Silinen:** Gemini kodlama ajanı (`.github/ajan/`, `ajan.yml`, `model-olcum.yml`, `model-yoklama.yml`, `haftalik-olcum.yml`,
  `OLCUM.md`, `PLANLAYICI.md`, `INCELEME.md`); kaynak koddan kurulum (`kur.bat`, `baslat_web.bat`, `kaldir.bat`,
  `araclar/{kur,baslat,kisayol_olustur}.ps1`, `araclar/{guncelle,kaldir}.py`, `windows-kurulum.yml`, eski paket adı köprüsü `src/stratlab`)
  ve bunların testleri (`tests/test_kaldir.py`, `tests/test_guncelle.py`, `tests/test_launcher.py`'nin başlatıcı testleri).
- **Değişen:** `test.yml` (iş adı `kontrol-testleri`, sadece `.github/kontrol`), `README.md` (kurulum ve kaldırma Adiutorius.exe ile),
  `src/vela/web/version.py` (ZIP kurulum damgası okunmaz), `masaustu_guncelle.py` (eski klasör kendini güncelleyip kurulum betiğini yitirse de tanınır), `settings.js` + `en.json` + `de.json` (kaynak koddan çalışma metni),
  yorumlar, `.claude/skills/vela-calisma/SKILL.md`, `tests/test_{is_akislari,vela_adi,adiutorius_windows,ceviri,olu_kod}.py`.
- **Bitme şartı:** `tests/test_buyuk_silme_g672.py` (silinenler yok, kalan hiçbir dosya silinen bir dosyayı göstermiyor, kontrol
  betiklerinin testleri GitHub'da çalışıyor, README Adiutorius.exe'yi kuruyor, kaynak koddan sürüm sadece Git'ten); bütün test takımı geçer.
- **Kapsam dışı:** Adiutorius.exe'nin eski kaynak kurulumdan veri taşıması (`masaustu_guncelle.migrate_data`; diskteki eski klasörler için
  durur). `HEDEF.md` hâlâ `PLANLAYICI.md`'yi anıyor (ajan o dosyayı değiştiremez; Yağız isterse satır silinir).

## [ ] G-233: Endekse göre göreli güç, 2. parça: strateji testi, formül ve kural kurucu (Yağız 11.12)

**Hedef:** `goreli_guc` strateji testinde (kod, formül, kural kurucu) da değer versin. Şimdi endeks mumları sadece grafik isteğinde okunuyor; strateji kodu ayrı süreçte çalıştığı için değer boş kalıyor, kural kurucuda gizli.

**Bitme şartı (test):**
- Strateji testi isteği endeksin günlük mumlarını da okur ve strateji sürecine verir; `goreli_guc(0, 20) > 0` formülü sahte veride işlem üretir
- Kural kurucuda `goreli_guc` seçilebilir (`CHART_ONLY_INDICATORS`'tan çıkar)
- Geleceğe bakmama testi endeks verisiyle geçer

**Dokunulacak dosyalar:** `src/vela/web/app.py`, `src/vela/strategies/sandbox.py`, `src/vela/indicators/relative.py`, `src/vela/web/static/js/indicators.js`, testler

**Kapsam dışı:** Toplu test ve tarayıcıda göreli güç.

## [ ] G-160: Arayüzü İngilizceye çevirme (Yağız 10.12: diller Türkçe + İngilizce; 11.12 "ayarlardan İngilizce yapalım")

**Hedef:** Ayarlar → Dil'den English seçilince arayüz metinleri İngilizce görünsün; seçim saklansın. Dört parça (G-160a…d); yöntem `KARARLAR.md` (11.12).

**Kapsam dışı:** Üçüncü bir dil; veri kaynaklarından gelen başlıklar (haber, bildirim), şirket adları ve kullanıcının yazdığı kod çevrilmez.

## Gece veri hazırlama (2026-12-08, Yağız onayı: "1. ve 2. adımları atalım"; GitHub'da, veri gizli)

Nedenselliğin (Faz 3–4) ön şartı: her iş günü gece veriler toplanır ve "o gün bilinen" değerlerle hizalanır.
İş akışı ve veri gizli `yagiz-demir1/vela-veri` deposunda; kod bu depoda. Her parça tek öneri, Claude yapar.
Kalan parçalar taslaktır (ajan bunları almaz); sırası gelince şablona çevrilir.

- [x] **1. Bütün sembollerin günlük fiyatı** (`data/nightly.py`): artımlı güncelleme, düzeltilmiş fiyat değişince
  baştan indirme, hata olursa eski satırlar kalır, `ozet.json`'da durum, eskilik ve kalite notları.
- [x] **2. Hizalanmış veri tablosu** (`data/panel.py`, `data/external.py` = G-135): her iş günü için kapanışlar
  (doldurmasız), politika faizi, yayımlanmış yıllık enflasyon, reel faiz, takvim olayları; gece işi `hizali.parquet` yazar.
- [x] **3. Haber başlığı arşivi** (`data/news.py`): TCMB, Fed, ECB, BoE, BoJ, EIA akışlarından başlık, bağlantı,
  yayın ve ilk görülme zamanı; üç saatte bir gizli deponun `kayit/haberler` dalına eklenir. Şirket duyuruları (KAP) yok:
  KAP programla sorgulamayı engelliyor.
- [ ] **4. Program hazır veriyi indirir:** gizli depodan okumak için salt okunur anahtar gerekir (Yağız'la kurulur).
  Başlık arşivi G-167 ile iner (`VELA_VERI_ANAHTARI`); fiyat tablosu henüz inmez.

## Yeni hedef – sonraki görevler (taslak; ajan bunları almaz, sırayla şablona çevrilecek)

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

## Faz 3 – Nedensellik kartları (taslak, 2026-12-05; Yağız onaylayınca göreve çevrilir, ajan bunları almaz)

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

## Faz 2 – Sonraki görevler (taslak, ajan bunları almaz; şablona çevrilecek)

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

## İleride – kullanıcı istekleri (2026-11-28; taslak, ajan bunları almaz)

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

## [x] G-701: Tam test GitHub'da, yerelde hedefli test (Yağız 13.12 kart: "Evet, tam test GitHub'da")

**Hedef:** Oturumlar yerelde sadece dokundukları alanın testlerini ve koruma testlerini çalıştırır; bütün testler öneride GitHub'da çalışır ve yeşil olmadan birleştirme istenmez.

**Bitme şartı (test):**
- `araclar/hizli_test.sh` verilen test dosyalarını ve koruma testlerini çalıştırır; listedeki her koruma testi dosyası yerindedir
- `AGENTS.md` 5. adım ve Claude rehberi bu düzeni anlatır (`tests/test_test_isolation.py::test_full_suite_runs_on_github_and_local_runs_are_targeted`)

**Dokunulacak dosyalar:** `araclar/hizli_test.sh`, `AGENTS.md` (Yağız onayıyla), `.claude/skills/vela-calisma/SKILL.md`, `tests/test_test_isolation.py`

**Kapsam dışı:** Testlerin kendisi; GitHub'daki makine sayısı (7 makine denendi: 10-25 sn kazanç, uygulanmadı).
