# Görev listesi

Yalnız açık görevler; yukarıdan aşağıya yapılır, her biri `GOREV_SABLONU.md`'ye uyar. Biten görevin bölümü buradan silinir ve
metni iş notuna taşınır (`notlar/README.md`); buraya `[x]` yazılmaz. Sohbetten gelen iş buraya yazılmaz, yalnız iş notu olur.
Bağımlılıkta ("Önce G-0xx bitmeli") burada olmayan görev bitmiş sayılır. 25.12'ye kadar bitenler `arsiv/BACKLOG.md`'de.

## [ ] G-960: Öteki strateji testleri de aynı şans testine girsin (G-885'in 2. parçası)

**Durum:** Beklemede; proje sahibi isteyene kadar başlama.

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

**Durum:** Proje sahibinin cevabı bekleniyor; gelmeden başlama.

**Hedef:** Varsayımlardaki vergi ve fon gideri toplu testte, portföy testinde ve araştırma oturumunun aday tablosunda da "sonrası" getirisini yazar.

**Bitme şartı (test):**
- Toplu testte her sembol satırında, portföy testinde sonuçta vergi ve gider sonrası yıllık getiri vardır; oranlar 0 iken yanıtlar eskisiyle aynıdır
- Portföyde her sembolün kazancı ayrı izlenir, zarar ve kazanç aynı yıl içinde mahsup edilir (elle hesaplanan iki sembollü örnek)
- Araştırma adayının kartında vergi sonrası al-tut farkı yazar; şans testi vergisiz kalır

**Dokunulacak dosyalar:** `src/vela/engine/tax.py`, `src/vela/web/tax_settings.py`, `src/vela/web/batch_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/research_api.py`, ilgili `static/js` dosyaları, testler

**Kapsam dışı:** Faktör testi ve strateji karşılaştırması; ülkeye göre hazır oranlar; yıllık vergisiz tutar ve Vorabpauschale.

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
- `tests/test_readme_dil.py` (yeni): `README.md` içinde `### Language` başlığı var, `## Usage` ile `---` arasında duruyor; bölüm "Settings", "Language", "Türkçe", "English", "Deutsch", "browser" sözcüklerini ve Türkçe arayüzdeki etiketleri ("Ayarlar" ve "Dil") içeriyor; bölüm 8 satırı geçmiyor.
- Önce test yazılıp başarısız görülür. `bash araclar/hizli_test.sh tests/test_readme_dil.py tests/test_depo_duzeni.py` yeşil.

**Dokunulacak dosyalar:** `README.md`, `tests/test_readme_dil.py`

**Kapsam dışı:** README'nin başka bölümleri, `docs/`, uygulama kodu. README İngilizce yazılıdır; bölüm de İngilizce olur. Doğruluk için `src/vela/web/static/js/i18n.js` başlığındaki açıklama okunur (seçim bu tarayıcıda saklanır, değişince sayfa yeniden yüklenir, İngilizce varsayılandır).

**Örnek girdi → çıktı:** `### Language` altında: "Open Settings → Language (in the Turkish interface: Ayarlar → Dil) and choose Türkçe, English or Deutsch. The choice is saved in this browser and the page reloads. English is the default." gibi 3–6 satır; `### Backtest` başlığından önce, `### Interface (web)` bölümünden sonra yer alır.

## Açık fikirler (taslak; istenirse şablona çevrilir)

25.12'de kodda karşılığı bulunmayanlar. Ayrıntılı eski metinler `arsiv/BACKLOG.md`'nin sonundadır.

- İzleme listesinde bölüm başlıkları.
- Kaynak tarama: arXiv q-fin özetinden nedensellik kartı taslağı; insan onaylar.
- Teknik ve nedensel sinyalleri birleştiren karar sistemi (`HEDEF.md` Faz 5).
