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
G-886 (makro revizyon payı) karneden sonra değerlendirilir.

## Arayüz isteği listesi: izleme listesi, strateji paneli, ayarlar, Geriye dönük test, Parametre arama (Yağız 20.12; sırayla, her biri ayrı öneri)

Yağız 20.12 ekran görüntüleriyle istedi. Bölümler: A) izleme listesi (G-890 … G-895), B) strateji paneli (G-896 … G-898), C) Grafik ayarları ve Finansallar (G-899, G-900), D) Geriye dönük test (G-901 … G-903), E) Parametre arama (G-906 sınırları yükseltme ve süre tahmini, G-904, G-905). Hepsi arayüz işidir; fiyat verisine ve test motoruna dokunmaz. Yeni her görünür metin `static/i18n/en.json` ve de sözlüğüne de girer (`tests/test_ceviri.py`).

## [ ] G-890: İzleme listesi: satırları sürükleyip sıralama

**Hedef:** Sağ paneldeki listede satırlar sürüklenerek yeniden sıralanır; sıra liste başına saklanır ve yeniden açılınca korunur.

**Bitme şartı (test):**
- `tests/tarayici/test_liste_siralama.py` (yeni): NASDAQ 100 listesinde 3. satır 1. sıraya sürüklenince satır sırası değişir; sayfa yenilenince aynı sıra gelir; başka listenin sırası etkilenmez.
- Sürüklemek sembole tıklayıp grafiği açmayı bozmaz (tek tık hâlâ sembolü açar).
- Sıra `vela.listeSirasi` anahtarında (`{liste: [semboller]}`) saklanır (`kalici.js` otomatik yedekler); listede sonradan eklenen sembol sona gider, listeden kalkan atlanır.

**Dokunulacak dosyalar:** `src/vela/web/static/js/list-panel.js`, `src/vela/web/static/js/lists.js`, `src/vela/web/static/css/*.css` (satır tutamacı), `tests/tarayici/test_liste_siralama.py`

**Kapsam dışı:** sütun sıralama (G-891), liste içeriği, sembol arama, kullanıcı listesi oluşturma.

**Örnek girdi → çıktı:** AAPL'i MSFT'nin üstüne sürükle → sıra `AAPL, MSFT, …`; yenile → aynı.

## [ ] G-891: İzleme listesi: Son ve Günlük sütununa göre sıralama (3. tıkta özgün sıra)

**Hedef:** "Son" ve "Günlük" başlığına tıklayınca liste sıralanır; üçüncü tıkta sıralamadan önceki (elle ya da varsayılan) sıraya döner.

**Bitme şartı (test):**
- `tests/tarayici/test_liste_sutun_siralama.py` (yeni): "Günlük" başlığı 1. tık azalan, 2. tık artan, 3. tık özgün sıra; "Son" için aynısı; başlıkta ▼/▲ işareti, 3. tıkta işaret yok. Verisi olmayan satırlar her zaman sonda.
- Başka sütuna ya da başka listeye geçince sıralama sıfırlanır; sıralama G-890'daki kayıtlı sırayı bozmaz.
- Önce G-890 bitmeli.

**Dokunulacak dosyalar:** `src/vela/web/static/js/list-panel.js`, `tests/tarayici/test_liste_sutun_siralama.py`

**Kapsam dışı:** "Sembol" sütunu sıralaması, sunucu tarafı, sürükleme (G-890).

**Örnek girdi → çıktı:** Günlük'e 3 kez bas → %+2,7 … %-14,7 → %-14,7 … %+2,7 → ilk sıra.

## [ ] G-892: Endeksler listesi: sembollerdeki fazlalık işaretleri ve taşan metin

**Hedef:** Listede `^NDX`, `^GSPC`, `DX-Y.NYB` gibi Yahoo ekleri görünmez; "^STOXX50E" adın üstüne binmez.

**Bitme şartı (test):**
- `tests/tarayici/test_liste_sembol_gorunumu.py` (yeni): Endeksler listesinde hiçbir satırın görünen sembolünde `^` ya da `.NYB` yok (`NDX`, `GSPC`, `DJI`, `RUT`, `VIX`, `GDAXI`, `DXY`…); sembol sütunu satırı bölmez, her satırın sembol kutusu `scrollWidth <= clientWidth` ve ad sütunuyla çakışmaz (1920x940 ve 320 px geniş panel).
- Sadece görünen yazı değişir: grafik, arama, kayıtlı çizim ve liste anahtarları gerçek sembolle (`^NDX`) çalışmaya devam eder; `title` ipucunda gerçek sembol durur.
- `DX-Y.NYB` için görünen ad `DXY`.

**Dokunulacak dosyalar:** `src/vela/web/static/js/list-panel.js`, `src/vela/web/static/js/format.js`, `src/vela/web/static/css/*.css`, `tests/tarayici/test_liste_sembol_gorunumu.py`

**Kapsam dışı:** Sembol verisi (`symbols.py`), hisse sembolleri (`.IS`, `.DE` ekleri bu görevde değişmez), vadeli sembolleri (G-893).

**Örnek girdi → çıktı:** `^STOXX50E` → görünen `STOXX50E`, tek satırda, ad sütununa binmeden.

## [ ] G-893: İzleme listesi: Vadeli işlemler için ayrı liste

**Hedef:** `ES=F`, `NQ=F`, `YM=F`, `RTY=F` gibi vadeliler Endeksler listesinden çıkar; "Vadeli" adlı ayrı bir liste olur.

**Bitme şartı (test):**
- `tests/tarayici/test_liste_vadeli.py` (yeni): `=F` ile biten hiçbir sembol Endeksler listesinde yok; "Vadeli" listesinde var; Emtia listesinde olan emtia vadelileri (`GC=F` vb.) yerinde kalır, Vadeli'ye kopyalanmaz (ayrım: endeks vadelileri). Satırlarda görünen sembol `=F` olmadan yazılır (`ES`) ve adın yanında "(vadeli)" kalır.
- `tests/tarayici` altındaki liste testleri ve `tests/test_semboller*.py` yeşil kalır.

**Dokunulacak dosyalar:** `src/vela/web/static/js/lists.js`, `src/vela/web/static/js/list-panel.js`, `tests/tarayici/test_liste_vadeli.py`

**Kapsam dışı:** Yeni vadeli sembol eklemek, `symbols.py`, Emtia listesinin içeriği, Strateji fikirleri'ndeki "Vadeliler" grubu.

**Örnek girdi → çıktı:** Endeksler → 15 satır (vadeli yok); Vadeli → ES, NQ, YM, RTY.

## [ ] G-894: Döviz listesine önemli yeni kurlar

**Hedef:** Döviz listesi, önemli ama eksik kurları da içerir (veri kaynağında bulunanlar).

**Bitme şartı (test):**
- Önce `tests/test_doviz_kapsami.py` (yeni): şu aday kurlar için Yahoo'da gerçek günlük veri olduğu `veri/` önbelleğiyle ya da kayıtlı örnekle doğrulanır: `EURUSD=X`, `GBPUSD=X`, `USDJPY=X`, `USDCHF=X`, `AUDUSD=X`, `USDCAD=X`, `USDCNY=X`, `EURTRY=X`, `GBPTRY=X`, `DX-Y.NYB`. Veri olmayan aday listeye girmez; sonuç öneri açıklamasında yazılır.
- Listede en az 10 kur olur, her biri grafikte açılır (mevcut `tests/tarayici/test_ana_ekran.py` yeşil), mevcut kurlar silinmez.

**Dokunulacak dosyalar:** `src/vela/data/symbols.py` (ya da sembol dosyası), `tests/test_doviz_kapsami.py`

**Kapsam dışı:** Kripto, para birimi çevirme mantığı (`chart_currency.py`), veri indirme betikleri.

**Örnek girdi → çıktı:** Döviz listesi → `USDTRY, EURTRY, EURUSD, GBPUSD, USDJPY, …` (veri doğrulananlar).

## [ ] G-895: Listelerin üstte hangi sırayla durduğunu seçme menüsü

**Hedef:** Üst şeritteki liste düğmelerini kullanıcı seçer; varsayılan NASDAQ 100, S&P 500, DAX 40, FTSE 100, Emtia, Tahvil. Diğer listeler "Daha fazla" menüsünde kalır.

**Bitme şartı (test):**
- `tests/tarayici/test_liste_sekmeleri.py` (yeni): ilk açılışta üstte tam bu 6 düğme bu sırayla; menüden (ör. "Listeleri düzenle") işaret koyup kaldırarak düğme eklenir/çıkarılır, sıra sürüklenerek değişir; seçim `vela.listeSekmeleri` anahtarında saklanır ve yenilemede korunur; seçilen liste üstte değilse yine "Daha fazla"dan açılır; seçili (aktif) liste hiç gizlenmez.
- Kullanıcının kendi listeleri (`kullanici:`) menüde seçilebilir.
- Önce G-893 bitmeli (Vadeli listesi seçenekler arasında olsun).

**Dokunulacak dosyalar:** `src/vela/web/static/js/list-panel.js`, `src/vela/web/static/js/lists.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/*.css`, `src/vela/web/static/i18n/en.json`, `tests/tarayici/test_liste_sekmeleri.py`

**Kapsam dışı:** Liste içeriği, sürükleyerek satır sıralama (G-890), Ayarlar penceresi.

**Örnek girdi → çıktı:** Yeni kurulum → `NASDAQ 100 · S&P 500 · DAX 40 · FTSE 100 · Emtia · Tahvil · ⋯`.

## [ ] G-896: Strateji paneli: grafiğe daha çok yer (panel aşağı, tam ekran değil)

**Hedef:** Kod / Sonuç / Kayıtlılar çubuğu ve paneli daha alçak açılır; grafik, panel açıkken de belirgin büyük görünür.

**Bitme şartı (test):**
- `tests/tarayici/test_alt_panel_yuksekligi.py` (yeni): 1920x940 pencerede Kod sekmesi açıkken grafik alanı yüksekliği pencerenin en az %55'i (şimdi görüntüde yaklaşık %40); panel yüksekliği en çok %35; panel, ayırıcı çubuğuyla sürüklenerek büyür/küçülür ve seçim `vela.altPanelYuksekligi`'nde saklanır; panel içindeki tablo ve kod alanı kaydırılabilir (`tests/tarayici/test_kaydirma.py` yeşil).
- Grafiği büyüt düğmesi (G-640) davranışı değişmez (`test_grafik_buyutme.py` yeşil).

**Dokunulacak dosyalar:** `src/vela/web/static/css/*.css`, `src/vela/web/static/js/strategy.js`, `tests/tarayici/test_alt_panel_yuksekligi.py`

**Kapsam dışı:** Sekmelerin içeriği, Diğer menüsü (G-897), grafiği gizleme (G-898).

**Örnek girdi → çıktı:** 940 px yükseklik → grafik ≥ 517 px, panel ≤ 329 px.

## [ ] G-897: Strateji paneli: "Diğer" düğmesi kalksın, 3 sekme doğrudan görünsün

**Hedef:** "Diğer ▾" menüsündeki Toplu test, Strateji karması ve Karşılaştırma sekmeleri Durum'un yanında doğrudan görünür.

**Bitme şartı (test):**
- `tests/tarayici/test_alt_sekmeler.py` (yeni): `#diger-sekmeler` ve menüsü yok; sekme çubuğunda sırayla Kod, Sonuç, Kayıtlılar, Durum, Toplu test, Strateji karması, Karşılaştırma var ve her biri tıklanınca kendi panelini açar; dar pencerede (1100 px) çubuk taşmak yerine yatay kaydırılır.
- Mevcut testlerdeki `#diger-sekmeler` tıklamaları güncellenir (listesi açıklamada yazılır); hiçbir test silinmez ya da zayıflatılmaz.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/strategy.js`, `src/vela/web/static/css/*.css`, `tests/tarayici/*.py` (sadece `diger-sekmeler` geçen satırlar), `tests/tarayici/test_alt_sekmeler.py`

**Kapsam dışı:** Sekme içerikleri, İlişki istatistiği'ndeki "Diğer bölümler" (ayrı özellik).

**Örnek girdi → çıktı:** `Kod · Sonuç · Kayıtlılar · Durum · Toplu test · Strateji karması · Karşılaştırma`.

## [ ] G-898: Strateji paneli: grafiği gizleyip sadece paneli görme

**Hedef:** Panel başlığında bir düğme grafiği gizler; panel tüm yüksekliği kullanır. Tekrar basınca grafik geri gelir.

**Bitme şartı (test):**
- `tests/tarayici/test_alt_panel_tam.py` (yeni): düğmeye basınca grafik alanı gizli (`hidden`/yükseklik 0), panel yüksekliği pencerenin en az %80'i; tekrar basınca eski yükseklik; Esc ya da düğme çıkar; seçim sayfa yenilenince saklanmaz; gizliyken Test et çalışır ve sonuç görünür.
- Önce G-896 ve G-897 bitmeli.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/strategy.js`, `src/vela/web/static/js/chart-maximize.js` (Esc kuralı paylaşılır), `src/vela/web/static/css/*.css`, `tests/tarayici/test_alt_panel_tam.py`

**Kapsam dışı:** Grafiği büyüt düğmesinin kendi davranışı.

**Örnek girdi → çıktı:** "Grafiği gizle" → sadece Kod/Sonuç paneli, 940 px'in ≥ 752 px'i.

## [ ] G-899: Grafik ayarları: para birimi açıklama metnini kaldır

**Hedef:** Grafik ayarları panelinden "Her mum kendi gününün kuruyla çevrilir…" açıklaması (`index.html` satır ~79, `.ga-not`) kalkar.

**Bitme şartı (test):**
- `tests/tarayici/test_grafik_ayarlari.py`'ya test: panelde "Her mum kendi gününün kuruyla" metni yok (tr, en, de).
- Çeviri sözlüklerindeki karşılığı da silinir; `tests/test_ceviri.py` yeşil. Kur kuralları `KARARLAR.md`/rehberde durur; davranış (kur çevirisi) değişmez, `tests/test_grafik_para_birimi*.py` yeşil.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, `tests/tarayici/test_grafik_ayarlari.py`

**Kapsam dışı:** Kur çevirisi kodu, panelin diğer metinleri.

**Örnek girdi → çıktı:** Panel: Para birimi seçimi var, altında açıklama yok.

## [ ] G-900: Finansallar: veri olan her kalemi ayrıntılı tabloda göster

**Hedef:** Finansallar sekmesinde, kaynak veride bulunan ama tabloda olmayan kalemler (gelir tablosu, bilanço, nakit akışı alt kalemleri) bir "Ayrıntılı" görünümünde listelenir.

**Bitme şartı (test):**
- `tests/test_finansal_ayrinti.py` (yeni): SEC (ABD) ve İş Yatırım (BIST) örnek verilerinde (`tests/fixtures`) boş olmayan her kalem "Ayrıntılı" tabloda var; veri olmayan kalem satır olarak çıkmaz; kalem adları Türkçe/İngilizce/Almanca sözlükte.
- `tests/tarayici/test_finansallar.py`: "Ayrıntılı" düğmesi varsayılanı değiştirmez; varsayılan tablo satırları aynı kalır (G-077 kabul testi değişmez; ayrıntı ayrı bir kapta açılır).
- Öneri açıklaması: hangi kalemlerin eklendiği ve kaynak başına kaç kalem olduğu (ölçülü).

**Dokunulacak dosyalar:** `src/vela/web/finansallar_api.py` (ya da ilgili API), `src/vela/web/static/js/financials-view.js`, `src/vela/web/static/js/financials.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/*.json`, `tests/test_finansal_ayrinti.py`, `tests/tarayici/test_finansallar.py`

**Kapsam dışı:** Yeni veri kaynağı, oran hesapları, formüldeki `fin_*` sütunları, veri indirme.

**Örnek girdi → çıktı:** AAPL → "Ayrıntılı": ürün/hizmet geliri, AR-GE, satış-pazarlama… (SEC'te olanlar).

## [ ] G-901: Geriye dönük test: Ayarlar düğmesi açılır menü olarak açılsın

**Hedef:** "Ayarlar" düğmesi sayfaya ekstra satır eklemek yerine düğmenin altında üstte açılan bir menü (pencerecik) gösterir.

**Bitme şartı (test):**
- `tests/tarayici/test_arastirma.py`'ye test: Ayarlar'a basınca ayar alanları düğmenin altında bir kaplama olarak açılır (altındaki sayfa öğelerinin konumu değişmez, `position` mutlak/sabit); dışarı tıklayınca ve Esc'de kapanır; `aria-expanded` doğru; içindeki alanlar (Deneme sayısı, Maliyet, Varsayımlar) kullanılır ve değerleri Fikir üret'te gönderilir.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/research.js`, `src/vela/web/static/css/*.css`, `tests/tarayici/test_arastirma.py`

**Kapsam dışı:** Alanların adları ve hangi kaynakta görüneceği (G-902, G-903), Parametre arama sayfası.

**Örnek girdi → çıktı:** Ayarlar → menü açılır, "Durum" satırı aşağı kaymaz.

## [ ] G-902: Geriye dönük test: "Deneme sayısı" etiketi ve "İstek başına" açıklaması

**Hedef:** "Bütçe [40] deneme" yerine "Deneme sayısı [40]"; "İstek başına [10] aday" anlaşılır ad ve açıklama alır.

**Bitme şartı (test):**
- `tests/tarayici/test_arastirma.py`'ye test: ayar alanında "Bütçe" yazmaz, "Deneme sayısı" yazar (tr/en/de); "İstek başına" yerine "Her model isteğinde kaç aday" (kısa: "Aday / istek") ve ipucu: "Yapay zekadan tek seferde istenen aday sayısı (5–10). Büyük sayı daha az istek ve daha az maliyet demektir; ama hatalı aday oranı artabilir. Toplam deneme sayısı değişmez." Metin yalnız bu anlamı taşır.
- Alan kimlikleri (`arastirma-butce`, `arastirma-istek-basina`) değişmez (kayıtlı ayarlar bozulmaz).
- Önce G-901 bitmeli.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/i18n/*.json`, `tests/tarayici/test_arastirma.py`

**Kapsam dışı:** Alanların gizlenmesi (G-903), sunucu.

**Örnek girdi → çıktı:** `Deneme sayısı [40]   Aday / istek [10] ⓘ   Maliyet [10] bps`.

## [ ] G-903: Geriye dönük test: yapay zekaya özel ayarlar yalnız "Yapay zekayla" kaynağında

**Hedef:** "Kendi stratejini yaz" ve "Kalıplarla backtest" seçiliyken yapay zekaya ait ayarlar, notlar ve model satırları görünmez. (Ekran görüntüsünde Kalıplarla seçiliyken "Yapay zeka senin isteğine göre… yazar" notu, "İstek başına" ve "Model istekleri · tahmini ≈ 0,00 ¢" görünüyor: yanlış.)

**Bitme şartı (test):**
- `tests/tarayici/test_arastirma_kaynak.py`'ye test: kaynak "Kalıplarla backtest" ya da "Kendi stratejini yaz" iken `Aday / istek` alanı, "Yapay zeka senin isteğine göre" notu ve Durum'daki "Model istekleri · tahmini" satırı gizli; "Yapay zekayla" iken görünür. Kaynağa uygun kısa not gösterilir (Kalıplarla: "Hazır strateji kalıplarının parametreleri denenir; model çağrılmaz.", Kendi: "Yazdığın tek strateji test edilir; model çağrılmaz."). "Kendi stratejini yaz" seçiliyken Deneme sayısı da gizli (tek aday).
- Önce kod okunup şu açıklamaya yazılır: `per_request` (`research_api.py` `body.per_request`) kalıp ve kendi kaynağında kullanılıyor mu? Kullanılıyorsa (hatalıysa) istek bu kaynaklarda gönderilmez ve `tests/test_research_api*.py`'ye "kalıp kaynağı per_request'ten bağımsız" testi eklenir; kullanılmıyorsa sadece arayüz gizlenir. Sonuç öneri açıklamasında yazılır.
- Önce G-901 ve G-902 bitmeli.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/research.js`, `src/vela/web/research_api.py` (yalnız `per_request` kullanımı gerekirse), `tests/tarayici/test_arastirma_kaynak.py`, `tests/test_research_api*.py`

**Kapsam dışı:** Yapay zeka kaynağının davranışı, Parametre arama.

**Örnek girdi → çıktı:** Kalıplarla backtest → `Deneme sayısı [40]   Maliyet [10]   ⚙ Varsayımlar`; Durum'da model satırı yok.

## [ ] G-906: Parametre arama: sınırları yükselt, başlamadan süre tahmini ve büyük arama uyarısı

**Hedef:** Şimdiki sınırlar (parametre başına 50 değer, toplam 200 kombinasyon) yükselir (parametre başına 200 değer, toplam 5.000 kombinasyon); başlamadan önce tahmini süre gösterilir; uzun sürecek aramada başlatırken onay istenir ve onaylanan arama sayfa değişse de sürer. Yağız 20.12: "geriye dönük testin amacı zaten bunu yapabilmek"; "sınır üstünde 'çok uzun sürebilir, devam etmek istiyor musunuz' diye sorsun, evet derse sayfa değişse de devam etsin".

**Bitme şartı (test):**
- `tests/test_param_grid.py`'ye test: 200 değerli parametre ve 5.000 kombinasyon kabul edilir; 201 değer ya da 5.001 kombinasyon `ValueError` verir (mesajda sayılar yazar); sınırlar tek yerde sabittir (`MAX_VALUES`, `MAX_COMBOS` (mevcut adlar; `/api/strategy/sweep` testleri kendi 200 sınırında kalır, ayrı sabit gerekirse bölünür)). `tests/test_research_api*.py`'de sunucu sınırı aynı sabiti kullanır.
- Önce kod okunup ölçülür: bir kombinasyonun sembol başına ortalama süresi (örnek: 1 sembol ve 25 sembolde, 20 kombinasyon) `ILERLEME.md`'ye yazılır; tahmin = kombinasyon × sembol × bu ölçüm (ölçüm, çalışırken de güncellenir: tamamlananlardan kalan süre).
- `tests/tarayici/test_parametre_arama.py`'ye test: başlamadan önce "Tahmini süre: yaklaşık N dk" görünür ve aralık değişince güncellenir; 500'ün üstünde kombinasyonda sarı uyarı: "Çok kombinasyon denemek en iyisinin şansla iyi çıkma ihtimalini artırır; deflated Sharpe bütün adaylar için çıtayı yükseltir (araştırmadaki öteki adaylar dahil)." 500 ve altında uyarı yok; arama durdurulabilir ve o ana kadarki sonuçlar korunur (mevcut davranış, testle doğrulanır).
- Onay: tahmini süre 5 dakikayı (sabit `UZUN_ARAMA_DK = 5`) ya da kombinasyon 500'ü aşınca "Aramayı başlat"a basınca sayfa içi onay penceresi (tarayıcı `confirm` değil) çıkar: "Bu arama yaklaşık N dk sürebilir (K kombinasyon × S sembol). Devam etmek istiyor musunuz?" Hayır: arama başlamaz, form korunur. Evet: arama başlar. Eşiğin altında onay sorulmaz.
- Arka planda sürme: arama başladıktan sonra başka sayfaya ya da sekmeye geçilse de sunucuda çalışmayı sürdürür (iş parçacığı sayfaya bağlı değil); Parametre arama sayfasına dönünce Durum (kombinasyon i / N, kalan süre) ve sonuçlar kaldığı yerden görünür (`tests/tarayici/test_parametre_arama.py`: aramayı başlat, "← Grafik"e dön, bitene dek bekle, sayfaya dön: sonuç tamam; arama sayfa yenilenince de sürer). Çalışırken başka sayfada küçük "Parametre araması sürüyor i/N" göstergesi görünür ve tıklayınca sayfaya götürür.
- Mevcut G-829/G-830 testleri (`max 200 combos` sınırına bağlı olanlar) yeni sabitle güncellenir; hiçbiri silinmez ya da zayıflatılmaz.

**Dokunulacak dosyalar:** `src/vela/research/param_grid.py`, `src/vela/web/research_api.py`, `src/vela/web/static/js/param-search.js`, `src/vela/web/static/i18n/*.json`, `tests/test_param_grid.py`, `tests/test_research_api*.py`, `tests/tarayici/test_parametre_arama.py`

**Kapsam dışı:** Deflated Sharpe hesabı, motor hızlandırma, uygulama kapanınca aramanın sürmesi (sunucu kapanırsa durur), sınırı kullanıcıya ayar yapmak, Strateji fikirleri'ndeki aday sınırı.

**Örnek girdi → çıktı:** 25 sembol × 2.000 kombinasyon → "Tahmini süre: yaklaşık 40 dk" ve büyük arama uyarısı.

## [ ] G-904: Parametre arama: aralık sınırı aşılınca açık mesaj ve uygun adım önerisi

**Hedef:** Bir parametrenin değer sayısı ya da toplam kombinasyon G-906'daki sınırı aşınca "Aramayı başlat" sessizce kapanmaz; neden ve uygun adım yazılır, tek tıkla uygulanır.

**Bitme şartı (test):**
- `tests/tarayici/test_parametre_arama.py`'ye test: sınırı aşan aralık girilince (ör. 3 parametre × 400 değer) alanın yanında "hızlı: 400 değer, en çok 200. Adım en az 2 olmalı" ve toplam için "Toplam 64.000.000 kombinasyon, en çok 5.000" mesajı görünür; "Adımı öner" düğmesi sığacak en küçük adımları seçer (parametre başına ve toplam sınır; aralıkları dengeli büyütür) ve buton açılır. Sınır içindeyken mesaj yok. Sınır sayıları testte sabit yazılmaz, G-906'daki sabitten okunur.
- Birim testi (`tests/test_param_grid.py`'ye): `oner_adim(araliklar)` (yeni, saf fonksiyon) sınırı aşmayan en küçük adımları döndürür.
- Önce G-906 bitmeli.

**Dokunulacak dosyalar:** `src/vela/web/static/js/param-search.js`, `src/vela/research/param_grid.py` (yalnız öneri fonksiyonu), `src/vela/web/static/i18n/*.json`, `tests/tarayici/test_parametre_arama.py`, `tests/test_param_grid.py`

**Kapsam dışı:** Sınırların kendisini değiştirmek (G-906), arama motoru.

**Örnek girdi → çıktı:** `hızlı 10–1000 adım 1` → "991 değer; en çok 200. Öneri: adım 5 (199 değer)".

## [ ] G-905: Parametre arama: Durum satırı önceki aramayı gösterirken form başka evreni gösteriyor

**Hedef:** Sayfa açıldığında Durum satırı (örn. "Evren: BIST30, hızlı 10…30") formdaki seçimle (NASDAQ100, hızlı 10–100) çelişiyorsa bunun önceki aramanın sonucu olduğu açıkça yazılır.

**Bitme şartı (test):**
- `tests/tarayici/test_parametre_arama.py`'ye test: önceki oturumu BIST30 olan veritabanında sayfa NASDAQ100 seçiliyken açılınca Durum satırı "Önceki arama" etiketiyle ve soluk görünür; form seçimi/aralığı değişince etiket kalır; yeni arama başlayınca etiket kalkar. Formun ilk açıldığı sembol evreni son aramanınki olur (aynı strateji için), değilse Durum etiketlenir. Hangisinin seçildiği öneri açıklamasında yazılır.

**Dokunulacak dosyalar:** `src/vela/web/static/js/param-search.js`, `src/vela/web/static/i18n/*.json`, `tests/tarayici/test_parametre_arama.py`

**Kapsam dışı:** Oturum saklama, arama motoru, Geriye dönük test sayfası.

**Örnek girdi → çıktı:** `Önceki arama · Durum: bitti · Evren: BIST30 …` (soluk), form: NASDAQ100.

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

Yağız'ın sırası (gerekçe ve bilinen sınırlar `KARARLAR.md`, 19.12): A) Wikipedia doldurmasından önce bitecekler: G-813 (ayrı anahtar ve harcama defteri; bitti), G-814 (tarama Flex katmanında; bitti), G-815 (Wikipedia doldurması Batch API ile; bitti), G-821 (bekleyen başlıklar Batch API ile; bitti), G-816 (ön filtre, haber başlıkları; bitti), G-822 (ön filtre, Wikipedia; bitti), G-817 (test seti ve doğruluk ölçümü; bitti), G-823 (yeni türler ve istem düzeltmeleri; bitti), G-818 (nadir türlere ikinci soru, eşzamanlı yollar; bitti), G-824 (ikinci soru, başlıkların batch yolu; bitti), G-825 (ikinci soru, Wikipedia batch yolu; bitti), G-819 (önem kuralı; bitti). B) Doldurma bir görev değil, çalıştırmadır (19.12'de bitti; sonuçlar `KARARLAR.md`): Yağız yeni projenin harcama sınırını koyunca önce yeni istemin doğruluğu ölçülür (G-817'nin komutu; eskisinden düşükse istem geri alınır), sonra bekleyen başlıklar sınıflanır, sonra Wikipedia kaydı 2005'ten doldurulur (batch). C) Sonra sırayla G-799 (bitti), G-803 (bitti), G-826 (G-819'un devamı: kuruluş sayısı sekmede; bitti), G-782 (bitti), G-804 (bitti; G-782'nin sütunlarında). Sonra G-881 (çatışma, tehdit, yumuşama ve yaptırımın haber geçmişi vekilden ayrı tür; Yağız 19.12; bitti). D) G-820 (tarama gözcüsü ve 6 saat uyarısı; bitti. Dış zamanlayıcı 11.12'den beri kurulu). Her görev ayrı öneri; birleştirme Yağız'ın onayıyla. Yağız'ın 2. ve 4. maddesi görev boyu kuralı yüzünden bölündü (G-814 + G-815 + G-821, G-817 + G-823 + G-818 + G-824 + G-825).


## Gemini yan işleri (Yağız 19.12)

Gemini'ye verilecek işler bu başlığın altına `GOREV_SABLONU.md` biçiminde yazılır; görev adı `[gemini]` ile başlar,
"Dokunulacak dosyalar" izinli alanda kalır (`GEMINI.md`). Görev yoksa Gemini iş almaz.

## [ ] G-887: [gemini] Sayfaya `<meta name="description">` ekle

**Hedef:** `index.html` sayfanın ne olduğunu anlatan bir `description` meta etiketi içerir (arama ve bağlantı önizlemeleri için).

**Bitme şartı (test):**
- `tests/test_meta_aciklama.py` (yeni): `index.html` `<head>` içinde tam bir `<meta name="description" content="...">` var; içerik 40–160 karakter, "Adiutorius" geçiyor, "Vela" kelimesi geçmiyor.
- Mevcut `tests/test_ceviri.py` ve `tests/test_adiutorius_adi.py` yeşil kalır (`content` niteliği çeviri sözlüğüne girmez; ayrıca sözlük değişmez).
- Önce test yazılıp başarısız görülür. `bash araclar/hizli_test.sh tests/test_meta_aciklama.py tests/test_ceviri.py tests/test_adiutorius_adi.py` yeşil.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `tests/test_meta_aciklama.py`

**Kapsam dışı:** CSS, JS, çeviri sözlükleri, `<title>`, `<html lang>`, sayfanın gövdesi.

**Örnek girdi → çıktı:** `<meta name="description" content="Adiutorius: bir yatırım fikrinin geçmiş veride gerçekten işe yarayıp yaramadığını olasılıklarla ölçer. Alım-satım tavsiyesi vermez.">` (İngilizce yazılabilir; tek cümle, tırnak içinde çift tırnak yok.)

## [ ] G-889: [gemini] README'ye "Language" bölümü ekle

**Hedef:** README'nin Usage kısmı, arayüz dilinin Ayarlar'dan nasıl değiştirileceğini ve seçimin nerede saklandığını anlatır.

**Bitme şartı (test):**
- `tests/test_readme_dil.py` (yeni): `README.md` içinde `### Language` başlığı var, `## Usage` ile `---` arasında duruyor; bölüm "Settings", "Language", "Türkçe", "English", "Deutsch", "browser" sözcüklerini ve varsayılan Türkçe arayüzdeki etiketleri ("Ayarlar" ve "Dil") içeriyor; bölüm 8 satırı geçmiyor.
- Önce test yazılıp başarısız görülür. `bash araclar/hizli_test.sh tests/test_readme_dil.py tests/test_depo_duzeni.py` yeşil.

**Dokunulacak dosyalar:** `README.md`, `tests/test_readme_dil.py`

**Kapsam dışı:** README'nin başka bölümleri, `docs/`, uygulama kodu. README İngilizce yazılıdır; bölüm de İngilizce olur. Doğruluk için `src/vela/web/static/js/i18n.js` başlığındaki açıklama okunur (seçim bu tarayıcıda saklanır, değişince sayfa yeniden yüklenir, Türkçe varsayılandır).

**Örnek girdi → çıktı:** `### Language` altında: "Open Settings → Language (in the default Turkish interface: Ayarlar → Dil) and choose Türkçe, English or Deutsch. The choice is saved in this browser and the page reloads. Turkish is the default." gibi 3–6 satır; `### Backtest` başlığından önce, `### Interface (web)` bölümünden sonra yer alır.
