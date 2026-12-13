# Görev listesi

Görevler yukarıdan aşağıya yapılır. Her görev `GOREV_SABLONU.md`'ye uyar. Yapılan görev `[x]` ile işaretlenir.
Biten görevler `BACKLOG_ARSIV.md`'de (G-001 … G-123 ve 11.12'ye kadar bitenler; 11.12'de taşındı); bağımlılık satırı ("Önce G-0xx bitmeli") arşivdeki görevi bitmiş sayar.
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

## [x] G-650: Tarayıcı: taramayı yazıyla tarif et, yapay zeka formüle çevirsin (Yağız 12.12: "tarayıcıda taramak istediğimiz şeyi koda dönüştürücek bi yapay zeka"; "strateji fikirleri ile aynı key i kullansın")
- **Hedef:** Tarayıcı'da "hacmi artan, RSI 30 altı bankalar" gibi bir yazı, denetlenmiş ve düzenlenebilir bir tarama formülüne (+ isteğe bağlı sektör ve evren) çevrilir.
- **Yapılan:** `scan/natural.py`: istem (formül dili, 122 gösterge, hazır koşullar, sektörler, evrenler), Gemini JSON cevabı, `check_formula`
  (ayrıştırma + mantıksal kök + fiyat göstergeliyse sahte tabloda hesap); geçersizse hata modele bir kez gösterilir, yine geçersizse 400.
  `POST /api/scan/natural`, `GET /api/scan/sectors`, `/api/scan?sector=`. Arayüzde "Formüle çevir" satırı ve "Bütün sektörler" süzgeci.
- **Dokunulacak dosyalar:** `src/vela/scan/natural.py` (yeni), `src/vela/web/scan_api.py`, `src/vela/web/app.py`, `static/index.html`, `static/js/scan-natural.js` (yeni), `static/js/scanner.js`, `static/js/api.js`, `static/i18n/en.json`, `de.json`, `tests/test_tarama_yapay_zeka.py` (yeni), `tests/tarayici/sunucu.py`, `tests/tarayici/test_tarayici.py`.
- **Bitme şartı:** `tests/test_tarama_yapay_zeka.py` (geçerli cevap, düzeltme turu, iki kez geçersiz → red, bilinmeyen sektör/evren atılır, API, sektör süzgeci), `tests/tarayici/test_tarayici.py` (yazı → formül → sektörle tarama; geçersiz formül kutuyu bozmaz).
- **Kapsam dışı:** formülde sektör fonksiyonu, birden çok sektör, otomatik tarama başlatma, gerçek Gemini ile kalite ölçümü.

## [x] G-670: Ölçülen yavaş noktalar: haftalık mum, finansal oran, tarama puanı (Yağız 12.12: "büyük bi optimizasyon ... daha hızlı ve daha az kodlu")
- **Hedef:** 25 yıllık veride arayüzün yaptığı bütün istekler ölçüldü; en yavaş dört nokta sonuç değişmeden hızlanır.
- **Yapılan:** (1) Haftalık/aylık mumlarda finansal oran sütunları (`last_row`) dönem dönem Python çağrısı yerine topluca alınır
  (`store.resample_agg`): 200 → 13 ms; finansal verisi önbellekte olan hissede haftalık kurallı strateji testi 8,8 → 1,0 sn.
  (2) `fundamentals_pit.on_bars` oranları sayı dizisine yazar, tabloyu sonda kurar; `_quarter_number` hatırlanır: 81 → 13 ms
  (her mum okumasında). (3) Puan sistemi koşulları numpy dizileriyle, Aroon bütün pencerelerle tek seferde: puan 46 → 23 ms
  (taramada sembol başına). (4) Tarama, ucuzluk analizi ve veri sağlığı depoyu tazelerken kullanılmayan tabloyu kurmaz
  (`read_or_download(read=False)`). Uçtan uca (BIST30, sahte 25 yıl): tarama 1,8 → 1,0 sn, ucuzluk analizi 5,4 → 2,3 sn.
- **Dokunulacak dosyalar:** `src/vela/data/store.py`, `src/vela/indicators/timeframe.py`, `src/vela/data/fundamentals_pit.py`, `src/vela/indicators/puan.py`, `src/vela/indicators/extra.py`, `src/vela/web/app.py`, `tests/test_hiz_g670.py` (yeni).
- **Bitme şartı:** `tests/test_hiz_g670.py`: sonuçlar eski hesapla aynı (dönemin son satırı boş olsa da, saat dilimli, sırasız tarih; Aroon boşluk ve eşit tepelerle; oranlar açıklama günlerinde değişir) ve iş sayısı sınırlı (Python çağrısı sayısı: finansal sütunlar dönem başına iş eklemez, `on_bars` dönem başına < 600, puan < 55.000, Aroon < 2.000; tarama oranları boşuna hesaplamaz, ucuzluk analizi şirket başına bir kez).
- **Kapsam dışı:** strateji testinin kendi süresi (~0,4 sn; ayrı süreç + rejim testi), açılış hızı, pyarrow'u bırakmak.

## [x] G-620: Veri paketi, 1. parça: gece ham fiyatlı yıl dosyaları ve içerik listesi (Yağız 12.12: "grafik bilgilerini hep çekmektense indirme tarafına geçelim, server işine geçince oradan çekilebilsin")
- **Yapılan:** `data/pack.py`: gece fiyatlarından `paket/` klasörü: `fiyat-<yıl>.parquet` (bütün semboller, düzeltilmemiş OHLC float32 + hacim),
  `duzeltme.parquet` (sembol başına çarpan adımları: düzeltilmiş = ham × çarpan), `icerik.json` (dosya başına sha256, bayt, satır, içerik özeti).
  İçeriği değişmeyen dosya yazılmaz; temettüde sadece bu yılın ve düzeltme dosyası değişir. `nightly` ham kapanışı (`raw_close`) saklar;
  eski dosyada ham kapanış yoksa sembol bir kez baştan iner. vela-veri `gece-veri.yml` değişen dosyaları `veri-paketi` sürümüne yükler.
- **Dokunulacak dosyalar:** `src/vela/data/pack.py` (yeni), `src/vela/data/nightly.py`, `tests/test_pack.py` (yeni), `tests/test_nightly.py`; vela-veri `.github/workflows/gece-veri.yml`.
- **Bitme şartı:** `tests/test_pack.py` (geri kurma ≤ 2e-5, temettüde eski yıllar bayt bayt aynı, değişmeyen içerik yazılmaz, sha256 doğru), `tests/test_nightly.py` (G-620 testleri).
- **Kapsam dışı:** programın paketi okuması (G-621), finansallar (G-622), sunucu.

## [x] G-621: Veri paketi, 2. parça: program paketi indirir ve fiyatı önce oradan okur
- **Yapılan:** `data/pack_sync.py`: `sync` en çok 12 saatte bir (hata olursa 60 dk sonra) `veri-paketi` sürümünün içerik listesini
  indirir, sadece sha256'sı değişen dosyaları alır ve denetler (tutmazsa eski dosya kalır); anahtar `VELA_VERI_ANAHTARI`.
  `pack_first`: `load_prices` gerçek kaynakta önce paketten okur; paketin son gününden sonraki günler Yahoo'dan (son gün
  kapanışı 1e-4'ten fazla farklıysa hepsi Yahoo'dan), Yahoo okunamazsa paketteki günler. Paket `<depo>/paket` altında.
  Ayarlar → Veri: paket satırı (tarih, sembol, MB ya da "anahtar yok"); "Şimdi güncelle" paketi de hemen denetler.
- **Dokunulacak dosyalar:** `src/vela/data/pack_sync.py` (yeni), `src/vela/data/loader.py`, `src/vela/web/data_refresh_api.py`,
  `static/index.html`, `static/js/settings.js`, `static/i18n/en.json`, `static/i18n/de.json`, testler.
- **Bitme şartı:** `tests/test_pack_sync.py` (13 test), `tests/test_veri_guncelleme_api.py::test_status_includes_the_data_pack`,
  `tests/tarayici/test_ayarlar.py::test_data_section_shows_the_data_pack_state`.
- **Kapsam dışı:** finansallar (G-622), sunucu adresi.

## [x] G-622: Veri paketi, 3. parça: ABD ve diğer piyasaların finansalları gece indirilir
- **Yapılan:** `finansal_gece --piyasa abd|diger` (BIST aynı): kaynak programdakiyle aynı (`fundamentals_pit._default_source`:
  ABD SEC, okunamazsa Yahoo; diğerleri Yahoo + açıklama günleri), 7 günden yeni kayıt atlanır, süre sınırı, okunamayanın
  eski kaydı kalır. Çıktı `finansal-<piyasa>.json.gz` (aynı içerik aynı bayt) + `finansal-<piyasa>-icerik.json` (sha256).
  vela-veri `bist-finansal.yml`'ye `piyasalar` işi (abd, diger) eklendi: önceki dosyayı `veri-paketi` sürümünden alır, yükler.
  `pack_sync.sync` sürümdeki her `*-icerik.json`'u da eşitler; `fundamentals_pit.load` BIST dışında önce bu kaydı okur.
- **Dokunulacak dosyalar:** `src/vela/data/finansal_gece.py`, `src/vela/data/fundamentals_pit.py`, `src/vela/data/pack_sync.py`, `src/vela/data/pack.py`, `tests/test_finansal_paket.py` (yeni); vela-veri `.github/workflows/bist-finansal.yml`.
- **Bitme şartı:** `tests/test_finansal_paket.py` (8 test).
- **Kapsam dışı:** Finansallar sekmesinin tabloları (`fundamentals.get_financials`, 7 günlük önbellekle canlı kalır); BIST'in `kayit/finansallar` yolu.

## [x] G-570: Strateji fikirleri tek ya da birkaç hissede (Yağız 12.12: "strateji fikirleri hisseler içinde yapılabilsin")
- **Yapılan:** "Test edilecek semboller" kutusu Ayarlar'dan çıkıp her zaman görünür; listelerin yanında "Kendi seçimim":
  aramalı listeden hisse eklenir (en çok 50, tekrar yok, × ile çıkar). Seçim ve evren `vela.arastirma.*` ile saklanır.
  `POST /api/research/start` `symbols` alır (bilinmeyen sembol 400); oturum adı "THYAO.IS" ya da "A, B, C +2".
- **Dokunulacak dosyalar:** `web/research_api.py`, `static/index.html`, `static/js/research.js`, `static/js/research-symbols.js` (yeni), `static/css/app.css`, `static/i18n/en.json`, `static/i18n/de.json`, testler.
- **Bitme şartı:** `tests/test_research_api.py` (G-570 testleri), `tests/tarayici/test_arastirma.py::test_research_runs_on_picked_stocks_and_remembers_them`.
- **Kapsam dışı:** Çapraz test sayfası (zaten oturumun sembollerini keşif evreni sayar).

## [x] G-413: Görünen ad Adiutorius, 1. parça: uygulamanın içi (Yağız 12.12)
- **Neden:** "Vela" ABD'de finans yazılımında tescilli (Exegy, 5 USPTO kaydı). Yağız Adiutorius'u seçti: .com, .app ve GitHub adı boş.
- **Yapılan:** sayfa başlığı, üst çubuk, açılış ekranı, pencere başlığı, rehber, sürüm/güncelleme yazıları, alarm bildirimi,
  bağlantı mesajı, rapor başlığı, yedek hata mesajları, İngilizce çeviri ve README. Logo aynı.
- **Değişmeyen:** depo, Python paketi `vela`, ayar anahtarları `vela.`, `X-Vela-Dil` başlığı, yedekteki uygulama kimliği "Vela"
  (eski yedekler açılsın).
- **Dokunulacak dosyalar:** `static/index.html`, `static/js/*.js`, `static/i18n/en.json`, `web/masaustu.py`, `web/masaustu_guncelle.py`, `web/backup.py`, `README.md`, testler.
- **Bitme şartı:** `tests/test_adiutorius_adi.py` (sayfa, betikler ve çeviride görünen "Vela" yok; pencere, açılış, yedek mesajı yeni ad).

## [x] G-414: Görünen ad Adiutorius, 2. parça: Windows programı, kısayol ve klasörler

**Hedef:** Windows'ta program, kısayol ve klasörler Adiutorius adını taşır; kurulu eski Vela.exe kendiliğinden yeni ada geçer, veri kaybolmaz.

**Bitme şartı (test):**
- `exe_olustur.py` çıktısı `Adiutorius.exe`, simge aynı; `windows-exe.yml` sürüme geçiş için `Vela.exe` kopyasını da koyar (eski güncelleyici `Vela.exe` arar).
- Kurulu `Programs\Vela\Vela.exe` açılınca kendini `Programs\Adiutorius\Adiutorius.exe`'ye kurar, `Adiutorius.lnk` ekler, `Vela.lnk`'i siler.
- Veri klasörü `%LOCALAPPDATA%\Vela` → `Adiutorius` taşınır (varsa hiçbir şeye dokunulmaz); yedek klasörü "Adiutorius yedekleri".
- `kur.ps1`, `baslat.ps1`, `kisayol_olustur.ps1`, `kaldir.py`, `windows_benioku.txt` yeni ad; kaldırıcı eski adları da bilir.

**Dokunulacak dosyalar:** `araclar/*`, `src/vela/web/masaustu*.py`, `src/vela/web/backup.py`, `.github/workflows/windows-exe.yml`, `.github/workflows/windows-kurulum.yml`, testler.

**Kapsam dışı:** depo ve Python paketi adı; ayar anahtarları.

## [x] G-412: "Yapay zeka araştırması" sekmesinin adı "Strateji fikirleri" (Yağız 12.12)
- **Neden:** Yağız bu sayfanın nedensellik bulduğunu sandı; sayfa aslında yapay zekaya al-sat stratejisi yazdırıp test eder.
- **Yapılan:** sekme, sayfa başlığı, istek alanı ve düğme ("Fikir üret ve test et") yeniden adlandırıldı; istek alanının
  altına ne yaptığını ve neden-sonuç soruları için Nedensellik'i gösteren bir not eklendi. İç kimlikler (`arastirma`) aynı.
- **Dokunulacak dosyalar:** `static/index.html`, `static/js/research.js`, `static/js/guide.js`, `static/i18n/en.json`, testler.
- **Bitme şartı:** `tests/tarayici/test_atolye.py` (yeni ad, not metni, üst bölümde "araştırma" kelimesi yok), `test_dil.py`.

## [x] G-391: "Failed to fetch": ikinci pencere sunucusuz kalmasın (Yağız 11.12)
- **Neden:** Vela zaten açıkken ikinci kez açılınca yeni pencere ilk kopyanın sunucusunu kullanır; ilk kopya kapanınca
  pencerede her istek "Failed to fetch" veriyordu (Yağız'ın günlüğünde 11.12 21:25 iki açılış; 2 kullanıcıda da görüldü).
- **Yapılan:** pencere bekçisi (`masaustu.watch_server`): bağlı olunan portta art arda 2 kez kimse dinlemezse kendi
  sunucusunu boş portta başlatır ve pencereyi ona bağlar. Arayüz "Failed to fetch" yerine açık mesaj gösterir (`api.js`).
- **Dokunulacak dosyalar:** `src/vela/web/masaustu.py`, `src/vela/web/static/js/api.js`, `static/i18n/en.json`, testler.
- **Bitme şartı:** `tests/test_masaustu_bekci.py`, `tests/js/api.test.mjs`.

## [x] G-286: ABD hisseleri için SEC'ten uzun finansal geçmiş

**Yapan:** Claude. **Testler:** `tests/test_sec_financials.py`, `tests/test_fundamentals_pit.py`.

**Hedef:** NYSE/NASDAQ hisselerinde finansal oranlar 2009'dan itibaren, SEC'in gerçek başvuru (filed) tarihiyle hesaplansın.

**Bitme şartı (test):**
- SEC companyfacts → G-284 dönem kayıtları; açıklanma günü = filed + 1; ilk başvurulan rakam kullanılır (sonraki düzeltmeler değil)
- Çeyrek akımları 10-Q üç aylık değerlerden; Ç4 = yıl − 9 ay
- Testler SEC'e gitmez (sahte cevap)

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py`, `src/vela/data/sec_edgar.py`, testler

**Kapsam dışı:** Diğer piyasalar.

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

## [x] G-360: Hayatta kalma uyarısı ölçülen sapmayla ve belirgin (Yağız 11.12)

**Hedef:** Endeks listesiyle toplu test ve strateji karması bugünkü üyeleri geçmişe uyguladığında uyarı ölçülen sapmayı söylesin ve sıradan notlar arasında kaybolmasın.

**Bitme şartı (test):**
- Not S&P 500 ölçümünü (2006–2025, yılda ~5–7 puan, ~0,2 Sharpe, strateji−al-tut ~2 puan) yazar
- Toplu test ve karma cevabında `survivorship` alanı; kullanıcı listesinde yok
- Sayfada uyarı kutusunda bir kez görünür; İngilizce çevirisi var

**Dokunulacak dosyalar:** `src/vela/data/membership.py`, `src/vela/web/batch_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/static/js/strategy-batch.js`, `src/vela/web/static/js/strategy-portfolio.js`, `src/vela/web/static/i18n/en.json`, testler

**Kapsam dışı:** Geçmiş üyelik verisi (G-361, G-362).

## [x] G-361: S&P 500 listesi (Yağız 11.12)

**Hedef:** S&P 500 hazır liste olsun (geçmiş üyelik verisi en iyi bu endekste var).

**Bitme şartı (test):**
- `semboller.csv`'de bugünkü ~503 üye `SP500` etiketiyle, Türkçe sektörle; günlük endeks kontrolü listeyi okur ve akıl kontrolü (500–510)
- Toplu test ve karma sınırı listeyi ve eski üyelerini alır

**Dokunulacak dosyalar:** `veri/semboller.csv`, `.github/kontrol/endeks_guncelle.py`, `src/vela/ui/watchlists.py`, `src/vela/data/membership.py`, `src/vela/web/batch_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/static/js/lists.js`, `src/vela/web/static/i18n/en.json`, testler

**Kapsam dışı:** Nedensellik ve tarama ekranlarının sembol sınırları.

## [x] G-362: S&P 500 ve DAX geçmiş üyeliği (Yağız 11.12)

**Hedef:** S&P 500 (fja05680/sp500, 1996'dan beri) ve DAX 40 (Almanca Wikipedia değişiklik tablosu) giriş/çıkışları `endeks_degisiklikleri.csv`'ye; eski üyeler Yahoo'da verisi varsa katalogda etiketsiz satır.

**Bitme şartı (test):**
- Bu iki listede geçmiş kaydı başladıktan sonraki testte hayatta kalma notu yok; verisi olmayan eski üyeler sayıyla notta
- Sembol başına üyelik maskesi bilinen bir giriş ve çıkışta doğru

**Dokunulacak dosyalar:** `veri/endeks_degisiklikleri.csv`, `veri/semboller.csv`, `veri/semboller_kaynak.md`, `src/vela/data/membership.py`, `src/vela/web/batch_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/static/i18n/en.json`, `araclar/gecmis_uyelik.py` (tek seferlik dönüştürücü), testler

**Kapsam dışı:** FTSE 100, Nikkei 225, BIST, NASDAQ-100, S&P 100 (ücretsiz geçmiş kaynak yok).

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

## [x] G-310: Hacme göre kayma: az işlem gören hissede işlem maliyeti yüksek (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Maliyet piyasa başına sabitti (BIST hissesi 20 bps); küçük hissede gerçek makas çok daha geniş olduğu için sık işlem yapan stratejiler olduğundan iyi görünüyordu. Varsayımlara üçüncü seçenek gelsin; eski seçenekler ve varsayılan değişmesin.

**Bitme şartı (test):** (`tests/test_liquidity_cost.py`)
- Yarım makas tahmini Kyle-Obizhaeva kıyas hissesinde (σ %2, 40 milyon $/gün) 8,21 bps; 8 kat az hacim → 2 kat
- Kayma = max(piyasanın sabit kayması, tahmin), en çok 300 bps; büyük hissede eski değer; geçmiş 20 günden azsa sabit değer
- Geleceğe bakmaz: t gününden sonraki hacim değişince t ve öncesi aynı; hacim kur ile dolara çevrilir (Londra peni)
- `run_backtest` (kapanış ve açılış) ve `run_portfolio` günlük maliyet serisi alır; sabit seri eski sonucu bit bit verir
- `costs="liquidity"`: tek test, tarama, toplu test, portföy ve araştırmada çalışır; küçük hissede getiri düşer, büyük hissede "market" ile aynı; notta ortalama/en az/en çok bps; sonuçtaki `cost_bps` dönem ortalaması (sayı)

**Dokunulacak dosyalar:** `src/vela/engine/{market_rules.py,backtest.py,portfolio.py}`, `src/vela/web/{assumptions.py,app.py,sweep_api.py,batch_api.py,portfolio_api.py,portfolio_measure.py}`, `src/vela/research/evaluate.py`, `src/vela/web/static/{index.html,js/assumptions.js,js/strategy-batch.js,js/strategy-sweep.js,js/strategy-portfolio.js,i18n/en.json}`, `tests/test_liquidity_cost.py`

**Kapsam dışı:** Kendi emrinin fiyatı oynatması (emir büyüklüğü / hacim; Vela'da hesap büyüklüğü yok); varsayılanı değiştirmek; kağıt işlem ve ileri test.

## [x] G-340: Grafik ayarları: para birimi (TL / USD / EUR), grafik türü, renkler (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Soldaki "Grafik ayarları" düğmesi bir panel açsın: grafik TL, USD ya da EUR olarak (her mum kendi gününün kuruyla, bütün geçmiş) gösterilsin; grafik türü ve renkler değişsin; seçimler saklansın.

**Bitme şartı (test):** (`tests/test_grafik_para_birimi.py`, `tests/js/chart-settings.test.mjs`, `tests/tarayici/test_grafik_ayarlari.py`)
- `/api/candles?currency=USD`: her günlük mum o günün kur kapanışıyla; kur başlamadan önceki mumlar yok ve uyarıda yazar; eksik günde son bilinen kur, 4 günden eskiyse uyarı
- EUR, USD üzerinden; USD hisse TL'ye; Londra hissesi peni → sterlin → dolar; haftalık mum çevrilmiş günlüklerden; saatlik mum bir önceki günün kuruyla
- Geleceğe bakmaz: sonraki günlerin kuru değişince geçmiş mumlar aynı kalır; döviz kuru sembolü ve bilinmeyen para 400; parametresiz istek eskisi gibi
- Göstergeler çevrilmiş mumlardan; çizimler para birimine göre ayrı saklanır
- Heikin-Ashi önceki mumlardan; bozuk saklı ayar varsayılana döner; ekranda panel, para birimi, tür, renk, yeniden açılışta korunma, Varsayılana dön

**Dokunulacak dosyalar:** `src/vela/data/chart_currency.py`, `src/vela/web/app.py`, `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/{chart-settings.js,app.js,api.js,drawings.js,indicator-panel.js,state.js}`, testler.

**Kapsam dışı:** Strateji testinin para birimi (Test ayarlarındaki "yerel / USD" aynen), benchmark ve reel getiri (ayrı PR), fiyat alarmlarının çevrilmesi.

## [x] G-341: Strateji testinde TL / EUR ölçümü ve karşılaştırma seçimi (al-tut, endeks, mevduat faizi) (Yağız 11.12)

**Yapan:** Claude. Önce G-340 bitmeli.

**Hedef:** Test sonucu TL ve EUR olarak da ölçülsün (her gün o günün kuruyla); tek testte strateji al-tut yerine piyasanın endeksine ya da politika faizine karşı karşılaştırılabilsin. Reel getiri seçilen paranın enflasyonuyla.

**Bitme şartı (test):** (`tests/test_karsilastirma_olcutu.py`, `tests/tarayici/test_karsilastirma_secimi.py`)
- EUR ölçümü USD üzerinden (fiyat / USDTRY / EURUSD); USD hisse TL'de fiyat × USDTRY; TL hisse TL'de yerel ile aynı
- Karşılaştırma varsayılanı al-tut, varsayımlar sözlüğü değişmez (geçmiş kayıtları aynı); bilinmeyen değer 422
- "index": BIST 100 al-tut aynı maliyetle, ölçüm parasına çevrilmiş; strateji metrikleri değişmez; endeksin kendisinde al-tut kalır ve not
- "cash": politika faizinin bileşik getirisi; faiz verisi yoksa al-tut ve not
- Ekranda Test varsayımlarında para birimi TL/EUR ve Karşılaştırma; kartlar endeksin adıyla; seçim saklanır

**Dokunulacak dosyalar:** `src/vela/web/{assumptions.py,benchmarks.py,app.py,batch_api.py,portfolio_api.py,portfolio_measure.py}`, `src/vela/data/cash.py`, `src/vela/web/static/{index.html,i18n/en.json}`, `src/vela/web/static/js/{assumptions.js,strategy.js}`, testler.

**Kapsam dışı:** Toplu test, tarama ve karmada endeks/faiz karşılaştırması (al-tut kalır); kur riskinden korunma; mevduat stopajı.

## [x] G-360: Finansallar sekmesi hızlı açılsın (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Finansallar sekmesi BIST hissesinde 1 dakikaya varan beklemeden kurtulsun. 11.12 ölçüm (Yağız'ın bilgisayarı): Yahoo tabloları ~2 sn; İş Yatırım isteği ~10,5 sn ya da 40 sn'de cevapsız; BIST'te 7 istek sırayla (~70 sn), çeyreklik düğmesinde bir kez daha.

**Bitme şartı (test):** (`tests/test_fundamentals.py`, `tests/test_web_api.py`)
- İş Yatırım istekleri aynı anda gider: istek başı 0,3 sn bekleyen sahte kaynakla 7 istek 1 sn'den kısa sürer; banka biçiminde doğru grup
- Bir indirme yıllık ve çeyreklik kaydını birlikte yazar (çeyreklik için ikinci indirme yok); aynı şirket aynı anda bir kez indirilir
- Süresi geçmiş kayıt beklemeden `stale` ile döner, yenisi arka planda yazılır
- İş Yatırım zaman aşımında (20 sn) Yahoo'ya geçilir ve 10 dk boyunca denenmez; Yahoo'dan gelen BIST kaydı 1 gün saklanır

**Dokunulacak dosyalar:** `src/vela/data/fundamentals.py`, `src/vela/web/app.py`, `src/vela/web/static/js/financials-view.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Endeks/sektör/şirket tarayıcısı (ayrı thread), nokta-zamanlı veri (`fundamentals_pit.py`) kendi akışı.

## [x] G-380: Sektör gezgini: ülke → endeks/sektör → şirket (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Piyasa bakışı altında bir ülke seçilip endeksleri (alt endeksleriyle) ve sektörleri görülsün; sektör seçilince şirketler listelensin, satırdan grafik açılsın.

**Bitme şartı (test):** (`tests/test_gezgin.py`, `tests/tarayici/test_sektor_gezgini.py`)
- Beş ülke (Türkiye, ABD, Almanya, İngiltere, Japonya); ABD = NASDAQ + NYSE; her hisse tek ülkede
- Endeks üye sayısı ve alt endeks bağı (BIST 30 → BIST 100); üye listesi olmayan ülke endeksi (S&P 500, Dow, Russell) sadece grafik; sektör endeksi (XBANK) sektörün yanında; bilinmeyen yeni endeks etiketi de görünür
- Endeks seçilince sektörler o endeksin şirketleriyle sayılır; sektör seçilince şirketler; arama; seçim saklanır; satır ve "Grafik" düğmesi grafiği açar

**Dokunulacak dosyalar:** `src/vela/data/explorer.py`, `src/vela/web/app.py`, `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/{explorer.js,api.js,app.js,pages.js}`, testler.

**Kapsam dışı:** Sektör getirileri / ısı haritası, yeni sembol ya da endeks eklemek.

## [x] G-370: Nedensellik derin arama altyapısı: geniş aday havuzu, büyük hareket, ayrı şans düzeltmesi (Yağız 11.12)

**Yapan:** Claude. Üç parçalı işin ilki (G-371 sade zincir, G-372 derin arama ekranı).

**Hedef:** Arama sektörlerin dışına (endeks, emtia, döviz, tahvil, faiz, enflasyon, makro) ve 5 adıma kadar çıkabilsin, "büyük hareket" sonucunu ölçebilsin; binlerce aday taransa da elle yazılan zincirlerin hükmü bozulmasın ve şansla bulunan zincir desteklenmesin.

**Bitme şartı (test):** (`tests/test_causal_deep.py`)
- Büyük hareket (`tail`): sonuç serinin kendi geçmişinin en uç diliminde; eşik olay gününden sonraki veriyi okumaz; değişmeyen gün büyük hareket sayılmaz; zincir tarifinde taşınır
- `search.pool`: sektör + endeks + emtia + dış seriler (makro dahil), hisse ve takvim olayı yok
- `search.search(candidates, keep, family, conditional)`: `keep` işi sınırlar; koşullu taramada gerçek iki adımlı zincir ilk sırada, yol olay bitince durur, araya şansla giren halka desteklenmez
- Adlı aile ana aileyi etkilemez (ve tersi); doğrulama p'si ailenin bütün finalistleriyle birlikte düzeltilir; sonradan gelen finalistler eski hükmü düşürür
- Nadir yolda p normal yaklaşımı yerine tam binom

**Dokunulacak dosyalar:** `src/vela/causal/{step.py,chain.py,search.py,trials.py,propose.py}`, `tests/test_causal_deep.py`

**Kapsam dışı:** Arayüz ve API (G-371, G-372); hisse düzeyinde arama; oynaklık kümelenmesini yön bilgisinden ayırmak (G-372'de sonuçta etiket olarak).

## [x] G-371: Sade zincir: neden (ve istenirse hedef) seçilir, gerisini motor ve Gemini seçer (Yağız 11.12)

**Yapan:** Claude. Önce G-370 bitmeli.

**Hedef:** Zincir sekmesinde kullanıcı sadece nedeni (istersen hedefi) seçsin; yön, gecikme ve ara adımları motor bulma döneminde seçsin, Gemini mekanizması olan ara adımları önerip aday sayısını azaltsın. Eski ayrıntılı ayarlar "Gelişmiş" altında kalsın.

**Bitme şartı (test):**
- `POST /api/causal/auto` {cause, target?, gemini?}: en çok 5 zincir döner; hedef verilirse her zincir hedefte biter; taranan her aday ailede sayılır
- Gemini açıkken model sadece seri listesini görür (sonuç görmez), önerdiği seriler dışında aday taranmaz; model hata verirse bütün havuzla devam eder ve notta yazar
- Ekranda tek düğme; "Gelişmiş" kapalıyken adım satırları görünmez; yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/causal/{search.py,propose.py}`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,js/causal.js,css/app.css,i18n/en.json}`, testler.

**Kapsam dışı:** Arka plan işi ve ilerleme göstergesi (G-372).

## [x] G-372: Derin arama: 5 adıma kadar, büyük hareketler, arka planda (Yağız 11.12)

**Yapan:** Claude. Önce G-371 bitmeli.

**Hedef:** Bir nedenden başlayıp hem en güçlü ilişkileri hem nadir ve büyük hareketleri (Yağız'ın seçimi: ikisi birden) arayan, arka planda çalışan ve ilerlemesini gösteren derin arama; sonuçlar "aday" etiketiyle, ileri teste eklenebilir.

**Bitme şartı (test):**
- `POST /api/causal/deep` işi başlatır, `GET` ilerlemeyi (taranan aday, geçen süre) ve bitince sonucu verir; aynı anda tek iş
- Her arama iki geçiş (her hareket, büyük hareket), aile "derin"; sonuçta taranan aday sayısı, finalist sayısı ve hüküm sayıları
- Büyük hareket adımında karşı yön de aynı ölçüde arttıysa "oynaklık (yön bilgisi değil)" etiketi
- Ekranda ilerleme, sonuç tablosu, "İleri teste ekle"; yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/causal/{search.py,deep.py}`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,js/causal.js,css/app.css,i18n/en.json}`, testler.

**Kapsam dışı:** Hisse düzeyinde derin arama; birden çok nedeni sırayla tarayan toplu iş.

## [x] G-390: Faktör testi: listeyi finansal orana göre sırala, en iyi / en kötü N hisse (Yağız 11.12)

**Yapan:** Claude. Önce G-284, G-285 bitmeli.

**Hedef:** Bir listenin (endeks) hisseleri her ay/çeyrek/yıl başında o gün bilinen bir finansal orana (F/K, PD/DD, ROE …) göre sıralansın; en iyi ve en kötü N hisse eşit ağırlıkla tutulup listenin eşit ağırlıklısı ve piyasa endeksiyle karşılaştırılsın.

**Bitme şartı (test):** (`tests/test_factor.py`, `tests/test_factor_api.py`, `tests/tarayici/test_faktor_testi.py`)
- Dengeleme günü dönemin ilk işlem günü; sadece o gün üye ve oranı olan hisseler sıralanır; eşitlikte sembol adı
- Pozisyonlar iki dengeleme arasında kendi fiyatıyla büyür; maliyet sadece dengelemedeki alım-satımdan (sembol başına ve günlük maliyet dahil)
- Oran açıklanmadan test başlamaz (BIST yasal süre); endeks listesinde eski üye sadece üye olduğu günlerde seçilir; üyelik geçmişi yoksa uyarı
- "Düşük olan iyi" seçimi sıralamayı çevirir; USD ölçümü sıralamayı değiştirmez; yetersiz veri, bilinmeyen oran ve liste 400
- Dönemlerin kaçında en iyi N eşit ağırlıklıyı geçti ve yazı-tura olasılığı; ekranda Diğer → Faktör testi, İngilizcede Türkçe metin kalmaz

**Dokunulacak dosyalar:** `src/vela/engine/{factor.py,portfolio.py}`, `src/vela/web/{factor_api.py,app.py}`, `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/{strategy-factor.js,strategy.js,api.js}`, `tests/tarayici/sunucu.py`, testler.

**Kapsam dışı:** Uzun-kısa portföy, birden çok oranın birleşimi (bileşik skor), sektöre göre nötrleme, Piotroski/Altman ve ek oranlar (ayrı thread; `RATIOS`'a eklenince listede kendiliğinden görünür).

## [x] G-395: Strateji testinde tarih aralığını kullanıcı seçer; varsayılan dönemler ayarın altında yazar (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Test ayarlarında başlangıç ve bitiş tarihi seçilsin; altında seçili sembolün varsayılan geliştirme ve final (ayrılmış) dönemleri ve aşırı uyum uyarısı yazsın. Boş bırakılınca eski davranış.

**Bitme şartı (test):** (`tests/test_test_araligi.py`, `tests/tarayici/test_strateji_paneli.py`)
- Tarih verilmezse sonuç eskisiyle aynı; verilirse sonuç tam o günler arasında
- Geliştirmede bitiş sınırdan sonraysa sınırın öncesine, finalde başlangıç sınırdan önceyse sınıra kırpılır ve not yazılır (final sınırı G-045 değişmez)
- Ters aralık ve verisiz aralık 400; `GET /api/strategy/periods` sembolün iki dönemini verir, bilinmeyen sembol 404
- Ekranda not sembolün tarihleriyle görünür, menü ekrana sığar, "Tarihleri temizle" alanları boşaltır; yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/web/app.py`, `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/{strategy.js,api.js}`, testler.

- Yağız 11.12 (kart): "Final başlangıcı" alanı final sınırını taşır; varsayılandan sonraya alınınca sonuçta aşırı uyum uyarısı, geçmiş kaydında "final sınırı"; uyarı alanın hemen altında

**Kapsam dışı:** Toplu test, tarama, karşılaştırma ve portföy sekmelerinde tarih aralığı.

## [x] G-397: Nedensellik: veri tablosu yokken Neden/Hedef listelerinin neden boş olduğu açıkça yazsın (Yağız 12.12)

**Yapan:** Claude.

**Hedef:** Tablo hazırlanmamışken boş ve seçilemeyen listeler yerine büyük bir kutu sebebi (tablo yok; listeler haberden değil seriden gelir) ve "Veriyi hazırla" düğmesini, hazırlanırken ilerlemeyi göstersin.

**Bitme şartı (test):** (`tests/tarayici/test_nedensellik.py`)
- Tablo yokken `#nd-hazir-degil` görünür, "Neden ve Hedef" ve "haber" yazar; Neden, Hedef ve derin arama listeleri kapalı
- Büyük düğme hazırlamayı bir kez başlatır, ilerleme (300/1196) kutuda görünür; tablo bitince kutu kaybolur, listeler dolar ve açılır
- Liste isteği hata verirse durum satırında yazar (sessiz kalmaz); yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/causal.js`, testler.

**Kapsam dışı:** Tablonun otomatik hazırlanması, indirme aşamasında sembol sembol ilerleme.

## [x] G-398: Nedensellik: "En iyi zinciri bul" sonuçsuz bitince bunu açıkça söylesin (Yağız 12.12)

**Yapan:** Claude.

**Hedef:** Zincir çıkmayınca küçük gri not yerine açık kart (bulunamadı, taranan aday, olası sebep, ne denenir) ve hedef seçiliyse tek tuşla hedefsiz arama; iş bitince durum satırı "Bitti" yazsın.

**Bitme şartı (test):** (`tests/tarayici/test_nedensellik.py`)
- Boş sonuçta `.nd-bos` kartı "Zincir bulunamadı", taranan aday sayısı, yön ve Derin arama önerisini yazar; durum satırı "Bitti"
- "Hedefsiz yeniden ara" hedefi boşaltıp aramayı bir kez daha yapar; hedef yokken düğme çıkmaz; yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/web/static/{css/app.css,i18n/en.json}`, `src/vela/web/static/js/causal.js`, testler.

**Kapsam dışı:** Arama motorunun kendisi (eşikler, aday havuzu).

## [x] G-440: Temizlik turu 3: tekrar eden yardımcılar tek yere, ölü stil, açılışta çift fiyat isteği (Yağız 12.12)
- **Neden:** Yağız "programı optimize et ve gereksiz kısımları temizle" dedi. Ölçüm: sık kullanılan yollar zaten hızlı
  (25 yıllık veride grafik 13 ms, strateji testi 193 ms, sayfa açılışı 0,8 sn); kullanılmayan uç nokta, modül, HTML kimliği yok.
  Kalan gereksizlik kopyalanmış küçük yardımcılardı.
- **Yapılan:** 17 sayfadaki 18 aynı durum satırı fonksiyonu, 5 sayfadaki tablo mesaj satırı ve 2 formdaki alan gösterme fonksiyonu
  `static/js/dom.js`'e; `_metrics` (portföy + faktör) `web/portfolio_measure.summary_metrics`'e; `masaustu.bundle_dir`
  yerine `version.bundle_root`. Walk-forward'ın eski pencere listesi stili silindi. İzleme listesi açılışta ilk 10
  sembolün fiyatını iki kez soruyordu; cevabı beklenen sembol yeniden sorulmaz.
- **Dokunulacak dosyalar:** `static/js/*.js` (nedensellik hariç), `static/css/app.css`, `web/factor_api.py`,
  `web/portfolio_api.py`, `web/portfolio_measure.py`, `web/masaustu.py`, `web/version.py`, yeni testler.
- **Kapsam dışı:** `causal/*` ve `causal.js` (olay tabanlı nedensellik çalışması sürüyor), exe adı ve derleme (G-414), `tests/` altındaki mevcut testler.
- **Bitme şartı:** `tests/test_tekrar_kod.py` (aynı gövdeli Python/JS fonksiyonu yok), `tests/test_olu_css.py` (kullanılmayan
  stil sınıfı yok), `tests/tarayici/test_fiyat_istekleri.py` (açılışta her sembolün fiyatı bir kez sorulur).

## Olay tabanlı nedensellik (Yağız 12.12)

Yağız'ın isteği: nedensellik haber ve resmi kararlardan anlaşılan olaylardan kurulsun; tarih/gecikme seçilmesin, sistem bugünkü durumu alıp geçmişteki benzer olaylara ve benzer konjonktüre baksın; "X bundan nasıl etkilenir" sorusu ve hisse görünümü (zincirli + doğrudan) olsun. Karar ve gerekçe `KARARLAR.md`'de (2026-12-12 · Olay tabanlı nedensellik). Sıra: G-420 … G-426, her biri ayrı öneri.

## [x] G-420: Olay kütüphanesi: hizalı tablodan geçmiş olay listesi (Yağız 12.12)

**Yapan:** Claude.

**Hedef:** Faiz kararları, makro açıklamalar, takvim olayları ve sürücü serilerin sert hareketleri tek olay listesinde, tür koduyla ve tür başına geçmiş örnek sayısıyla okunabilsin.

**Bitme şartı (test):** (`tests/test_causal_events.py`)
- Faiz artırım/indirim değişim gününde, "sabit" karar günü olup o gün ve ertesi iş günü değişmeyince çıkar
- Makro olay yayın gününde, önceki yayımlanan değere göre yönle çıkar; `reel:` serileri olay sayılmaz
- Takvim bayrakları `takvim:<kod>` olur; sert hareket sadece sabit sürücü listesinde ve eşik sadece geçmişten
- Geleceğe bakmama: tablonun ilk N satırından çıkan liste, tam listenin o güne kadarki kısmıyla aynı
- Özet tür başına n, ilk/son tarih ve n ≥ 30 işaretini verir; `recent` son günleri yeniden eskiye verir
- `GET /api/causal/events`: tablo yokken 409, varken türler + son olaylar; geçersiz gün sayısı 400

**Dokunulacak dosyalar:** `src/vela/causal/events.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/i18n/en.json`, `tests/test_causal_events.py`.

**Kapsam dışı:** Arayüz, başlık sınıflaması, olay → hisse ölçümü, yeni veri kaynağı (BoE/BoJ faizi, GDELT).

**Örnek girdi → çıktı:** `events.library(panel)` → `date, type="faiz_artis:TRY", group="faiz", size=2.0, title="Politika faizi – Türkiye: artırım"`

## [x] G-421: Güncel durum: haberleri Gemini'nin Google aramasıyla bul, olay türüne çevir (Yağız 12.12)

**Yapan:** Claude. İlk taslak "arşivdeki başlıkları sınıfla" idi; ölçüm planı değiştirdi: 406 başlığın ~35'i faiz kararıyla ilgili, sadece 2'si kararın yönünü söylüyor. Yağız'ın seçimi (12.12 kart): Gemini + Google arama (ücretli anahtar).

**Hedef:** Bir hedef (hisse, endeks) için son günlerin haberleri Gemini'nin Google aramasıyla bulunup G-420'deki sabit tür listesine çevrilsin; her satır "YZ çıkarımı" olarak işaretli, kaynak bağlantılı ve türün geçmiş örnek sayısıyla dönsün; ölçülen (yapılandırılmış) güncel olaylar ayrı listede olsun.

**Bitme şartı (test):** (`tests/test_causal_situation.py`, `tests/test_research_gemini.py`)
- `events.catalog()`: kütüphanedeki her tür aynı kod ve başlıkla; ayrıca şirket, jeopolitik ve GBP/JPY faiz türleri
- Model sadece listedeki kodları ya da `diger`i döndürebilir; başka kod, gelecek ya da pencere dışı tarih, özetsiz satır reddedilir; en çok 8 satır; fazla alan (metin) atılır
- Arama bağlantı döndürmediyse hiçbir satır gösterilmez ("kaynaksız"); model ölçüm sonucu görmez
- Aynı hedef aynı gün bir kez aranır (önbellek), "yenile" yeniden arar; ertesi gün önbellek geçmez
- Aylık arama sayacı yapılan arama sayısı kadar artar; %80'de uyarı; sınır dolunca arama yapılmaz, ölçülen olaylar yine döner; hata veren arama sayılmaz; sınır dosyada saklanır, varsayılan `VELA_ARAMA_LIMIT` ya da 1000
- Gemini isteği: `google_search` aracı, sadece ücretli anahtar; ücretli anahtar yoksa açık hata; şema araçla reddedilirse düz istemle tekrar; sıradan isteklerde araç gönderilmez
- `POST /api/causal/situation`, `GET/POST /api/causal/situation/budget`

**Dokunulacak dosyalar:** `src/vela/causal/{events,situation}.py`, `src/vela/research/gemini.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Arayüz ve Ayarlar'daki sınır kutusu (G-424), olay → hedef ölçümü (G-422), zamanlanmış otomatik arama (yok; her arama kullanıcı isteğiyle).

## [x] G-422: Benzer olay ve benzer durum motoru (Yağız 12.12)

**Yapan:** Claude.

**Hedef:** "E türü olay olunca X ne yaptı" olaydan önceki kapanıştan 1, 5 ve 20 işlem günü sonrasına taban oranla, şans düzeltmesiyle ve n uyarısıyla ölçülsün; bugünkü duruma en çok benzeyen geçmiş günler bulunup sonrası gösterilsin ve bu yöntemin geçmişteki isabeti raporlansın.

**Bitme şartı (test):** (`tests/test_causal_analog.py`)
- Pencere olaydan önceki kapanışta başlar (elle hesap); çakışan pencereler seyreltilir; üç pencere tek ailede (p × 3)
- Gömülü +%3 / −%3 tepki "yukari" / "asagi" bulunur; n < 30 "yetersiz"; etkisiz seride 20 denemede en çok 2 yanlış alarm
- Ortanca getiri raporlanır (düzeltilmiş eski fiyatların uç getirisi sonucu bozmaz); katalogda olup geçmişi olmayan tür boş sonuç, bilinmeyen tür ya da hedef hata
- Benzer gün: komşular arası ≥ 20 iş günü, son 20 gün komşu olamaz, komşu hedefin işlem günü ve sonucu bilinen gündür; gömülü rejim etkisi bulunur; tablonun sonraki satırları sonucu değiştirmez
- Yöntem kontrolü: geçmiş tarihlerde o güne kadarki veriyle yön tahmini, isabet oranı "hep çoğunluk yönü"ne karşı; gürültüde "kanıt yok"; kısa geçmiş hata değil "yetersiz"
- `POST /api/causal/effect`, `POST /api/causal/analog`

**Dokunulacak dosyalar:** `src/vela/causal/analog.py` (yeni), `src/vela/web/causal_api.py`, testler.

**Kapsam dışı:** Arayüz (G-424), deneme kaydı ve hisse görünümü (G-423), ileri test (G-425).

## [x] G-423: Hisse görünümü: bir hisseyi etkileyen her şey tek listede

**Hedef:** Seçilen hisse için doğrudan etkiler (G-422) ve zincirler (deneme kaydında hedefi bu hisse olanlar) tek listede; belirginler önce, etki büyüklüğüne göre.

**Bitme şartı (test):**
- Doğrudan satır: olay türü, yön, olasılık, taban oran, n, hüküm, kalıcılık (`lasts`), "doğrudan" etiketi; zincir satırı: yol, bugünkü hüküm, "zincir" etiketi
- Bütün tür × pencere satırları tek şans düzeltmesi ailesinde (Benjamini-Hochberg); görünüm deneme kaydına hedef + gün başına bir kez, ayrı aileyle ("olay") yazılır, ana aileyi büyütmez
- 30'dan az örneği olan tür ölçülmez, "yetersiz" listesinde durur; hedefin kendi sert hareketi neden sayılmaz
- Görünüm yeni zincir aramaz; belirgin piyasa sürücülerini zincir nedeni olarak önerir (`suggested_causes`)

**Dokunulacak dosyalar:** `src/vela/causal/stock_view.py` (yeni), `src/vela/web/causal_api.py`, testler.

**Kapsam dışı:** Arayüz (G-424). Önce G-422 bitmeli.

## [x] G-424: Tek soru kutusu ve sade arayüz

**Hedef:** Nedensellik sayfası tek kutuyla açılsın: "TCMB faiz artırırsa THYAO ne olur?", "THYAO'yu ne etkiler?" ya da "Şu anki durum GARAN'ı nasıl etkiler?"; tarih, gecikme, zincir seçmek gerekmesin; eski sekmeler "Gelişmiş" altında.

**Bitme şartı (test):**
- Soru → kip (olay / hisse / durum) + hedef + olay türleri. Gemini sadece sınıflar (JSON şeması, katalog kodları dışına çıkamaz); cevap vermezse kural tabanlı çözüm kullanılır ve söylenir. Ekrandaki her sayı motorun ölçümüdür, model cevap metni yazmaz
- Olay kipi: en çok 3 olay türü hedefe karşı ölçülür; geçmişi olmayan ya da 30'dan az örnekli tür ölçülmez, öyle etiketlenir; ölçülen soru deneme kaydına yazılır
- Durum kipi: son 14 günün ölçülen olayları ve (kutu işaretliyse) `situation.run` ile haberden çıkarılanlar, hedefteki geçmiş etkileriyle; YZ çıkarımı satırlar işaretli ve kaynak bağlantılı; benzer günler yöntemi kendi geçmiş sınamasıyla birlikte gösterilir
- Haber araması varsayılan kapalı (ücretli); anahtar yoksa cevap yine gelir, hata cevabın içinde yazar
- Ayarlar'da aylık arama sınırı kutusu ve kullanılan/kalan sayacı; sınıra yaklaşınca uyarı (`/api/causal/situation/budget`)
- Yeni metinler `en.json`'da; tarayıcı testleri

**Dokunulacak dosyalar:** `src/vela/causal/ask.py` (yeni), `src/vela/web/static/**`, `src/vela/web/static/js/api.js`, `src/vela/web/app.py`, `src/vela/web/causal_api.py`, testler.

**Kapsam dışı:** Yeni ölçüm yöntemi. Cevabı Gemini'nin sade dille anlatması (sayı denetimiyle) ayrı görev olabilir.

## [x] G-425: Olay cevaplarını ileri teste otomatik yaz

**Hedef:** Belirgin çıkan her olay → hedef cevabı ileri test kaydına girsin; tahminlerin tutma durumu karnede ve Kayıt bölümünde görünsün.

**Bitme şartı (test):**
- Soru kutusunun belirgin (yukarı / aşağı) cevapları kendiliğinden `olay-ileri.jsonl`'a yazılır (olay kipi, hisse görünümü, güncel durum); "fark yok" ve "yetersiz" yazılmaz
- Başlangıç cevabın verildiği günün ertesi iş günüdür; aynı olay + hedef + pencere ikinci kez yazılmaz (ilk başlangıç kalır)
- Ölçümde sadece başlangıçtan sonraki olaylar sayılır; penceresi kapanmamış olay sayılmaz (`pending`), üst üste binen pencereler seyreltilir
- Durum: `tutuyor` (iddia yönünde tek yönlü tam binom p < 0,05, kayıt anındaki taban orana karşı), `tutmuyor` (en az 30 yeni olay ve fark belirgin değil), `bekliyor` (diğer); ölçülemeyen kayıt `hata`
- Karne `events` altında olay tahminlerini ayrı sayar (zincir kaynaklarına karışmaz); `GET /api/causal/event-forward` satırları verir
- Kayıt bölümünde "Olay tahminleri (ileri test)" tablosu, soru cevabında "izleniyor" notu; yeni metinler `en.json`'da; tarayıcı testleri

**Dokunulacak dosyalar:** `src/vela/causal/forward.py`, `src/vela/causal/scorecard.py`, `src/vela/causal/ask.py`, `src/vela/causal/step.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py`, `src/vela/web/static/**`, `src/vela/web/static/js/api.js`, testler.

**Kapsam dışı:** Yeni arayüz sayfası (mevcut Kayıt bölümüne tablo eklenir). Önce G-424 bitmeli.

## [x] G-426: Geçmiş olay kaynakları 1: BoE ve BoJ faiz geçmişi (Yağız'ın seçimi 12.12)

**Hedef:** Olay kütüphanesine BoE ve BoJ politika faizi geçmişi girsin: `faiz_artis|indirim|sabit:GBP|JPY` türleri ölçülebilsin.

**Bitme şartı (test):**
- `veri/faiz/GBP.csv`, `JPY.csv` BIS `WS_CBPOL` (`D.GB`, `D.JP`) serisinden; `rates_fetch` bunları da günceller (geçmiş 1999'dan istenir)
- Hizalı tabloda `faiz:GBP`, `faiz:JPY` sütunları; seçilebilen dış seri listesi (`external.available`) değişmez
- Olay kütüphanesi BoE / BoJ karar günleriyle (`olay:boe_faiz`, `olay:boj_faiz`) artırım, indirim ve sabit türlerini çıkarır; katalogda her tür bir kez
- LSE ve Tokyo serilerinde yerel faiz "ilgili neden" sayılır (`sharp.RELEVANT`)
- Ağ testlerde kullanılmaz (sahte kaynak)

**Dokunulacak dosyalar:** `veri/faiz/**`, `src/vela/data/rates_fetch.py`, `src/vela/data/external.py`, `src/vela/data/panel.py`, `src/vela/causal/events.py`, `src/vela/causal/sharp.py`, `.github/workflows/makro-veri.yml`, testler.

**Kapsam dışı:** BoE/BoJ faizinin grafik göstergesi olması; jeopolitik olaylar (G-427). Önce G-420 bitmeli.

## [x] G-427: Geçmiş olay kaynakları 2: jeopolitik risk endeksi (GPR) ile jeopolitik olay geçmişi (Yağız'ın seçimi 12.12)

**Hedef:** `jeopolitik:*` türlerinin geçmişi olsun: jeopolitik risk sıçraması günleri (toplam, eylem, tehdit ayrımıyla) olay kütüphanesine girsin.

**Bitme şartı (test):**
- `veri/jeopolitik/gpr.csv` Caldara-Iacoviello günlük GPR dosyasından kurulur (`python -m vela.data.gpr`; bağlantı sayfadan bulunur, bozuk ya da eski kaynak dosyayı yazmaz); kaynak ve atıf `veri/jeopolitik/README.md`'de
- Hizalı tabloda `jeopolitik:gpr`, `jeopolitik:gpr_eylem`, `jeopolitik:gpr_tehdit`: değer olayın olduğu iş gününe yazılır (gazete günü − 1) ve hafta gününe göre düzeltilir; düzeltme sadece geçmişe bakar. "O gün bilinen değer" değildir: seçilebilen sütun listesine girmez
- Olay günü = sütunun kendi son bir yılının en uç %2'lik günlük sıçraması (eşik sadece geçmişten): `jeopolitik:risk`, `jeopolitik:catisma` (eylem endeksi), `jeopolitik:tehdit`
- Gerçek dosyada bilinen şoklar (11 Eylül 2001, 7 Temmuz 2005, 3 Ocak 2020, 24 Şubat 2022, 13 Haziran 2025) kendi gününde olaydır ve hiçbir hafta günü olayların %40'ını taşımaz
- Cevapta bu türlerin geçmişinin vekil ölçü olduğu yazılır (olay kartı ve hisse görünümü; İngilizcesi de)
- Veri klasörü kurulu programla birlikte gelir (`exe_olustur.py`, `masaustu.py`)
- Ağ testlerde kullanılmaz (sahte kaynak)

**Dokunulacak dosyalar:** `veri/jeopolitik/**` (yeni), `src/vela/data/gpr.py` (yeni), `src/vela/data/download.py`, `src/vela/data/panel.py`, `src/vela/causal/events.py`, `src/vela/causal/ask.py`, `src/vela/causal/stock_view.py`, `src/vela/web/masaustu.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, `araclar/exe_olustur.py`, `.github/workflows/makro-veri.yml`, testler.

**Kapsam dışı:** Makale metni; GDELT (G-428). Önce G-426 bitmeli.

## [x] G-428: Geçmiş olay kaynakları 3: GDELT ile çatışma ve yaptırım olay günleri (Yağız'ın seçimi 12.12: GPR'den sonra)

**Hedef:** `jeopolitik:catisma` ve `jeopolitik:yaptirim` türlerinin geçmişi haber yoğunluğu yerine olay kayıtlarından gelsin (ülke ayrımıyla).

**Bitme şartı (test):**
- GDELT olay kayıtları günlük sayıya indirgenir (tür × ülke grubu); ham kayıt depoya girmez, sadece günlük özet dosyası
- Olay günü = günlük sayının kendi son bir yılının uç dilimi (eşik sadece geçmişten); kaynak ve atıf yazılır
- GPR'den gelen `jeopolitik:catisma` ile aynı günlerin örtüşme oranı raporlanır
- Ağ testlerde kullanılmaz (kayıtlı örnek dosya)

**Dokunulacak dosyalar:** `veri/jeopolitik/**`, `src/vela/data/gdelt.py` (yeni), `src/vela/data/panel.py`, `src/vela/causal/events.py`, `src/vela/causal/propose.py` (neden listesinde okunur ad, adım olamaz), `src/vela/web/static/i18n/en.json`, `de.json`, `.github/workflows/gdelt-veri.yml` (yeni), testler.

**Kapsam dışı:** Makale metni; GDELT'in ton / duygu ölçüleri. Önce Yağız'a indirme yolu sorulur (olay dosyaları 2013'ten beri onlarca GB; BigQuery onun Google hesabını ister). Önce G-427 bitmeli.

## [x] G-430: Testler: GitHub'da daha çok makine, testler arası sızıntı, seyrek sembol kontrolü (Yağız isteği 12.12)

**Hedef:** Testler daha kısa sürsün ve ara sıra düşen tarayıcı testleri düşmesin; gerçek kapsam azalmasın.

**Bitme şartı (test):**
- `VELA_TEST_PARCASI="i/n"` her testi tam bir parçaya koyar (`tests/test_test_parcalari.py`)
- Tarayıcı testinin sayfası kapanınca sunucudaki istekler bitmeden sonraki test başlamaz (risk paneli testi yük altında 40/40)
- Bütün testler geçer

**Dokunulacak dosyalar:** `tests/conftest.py`, `tests/helpers.py`, `tests/tarayici/conftest.py`, `tests/tarayici/sunucu.py`, `.github/workflows/test.yml`, `.github/workflows/sembol-kontrol.yml`, `.claude/skills/vela-calisma/SKILL.md`, iki yinelenen test.

**Kapsam dışı:** `src/**` (program kodu), kabul testleri, istatistik testlerinin deneme sayıları.

## [x] G-431: Tema uyumu, Strateji fikirleri kaydırma, rehberde ileri test kartı (Yağız 12.12)

**Hedef:** İki temada (koyu/açık) okunmayan yerler düzelsin; Strateji fikirlerinde uzun aday listesi son satıra kadar kaysın; ilk açılış rehberi ileri testin nasıl çalıştığını anlatsın.

**Bitme şartı (test):**
- İki temada tarama ısı haritası ve Finansallar çubuk grafiklerinde yazı/zemin karşıtlığı ≥ 3 (`test_tema_uyumu.py`)
- Grafik ayarlarındaki boş renk kutuları temanın rengini gösterir
- 20 denemelik araştırmada aday kolonu kayar, son satıra inilir; sağdaki grafik 150 px kalır (`test_arastirma.py`)
- Rehberde "İleri test nasıl çalışır?" kartı: üç kaynak, 63 iş günü, hükümler (TR + EN)

**Dokunulacak dosyalar:** `static/css/app.css`, `static/js/{chart-settings,guide,research}.js`, `static/i18n/en.json`, tarayıcı testleri.

**Kapsam dışı:** Çizim araçlarının kayıtlı renkleri (kullanıcının seçimi).

## [x] G-470: Bulunan haberler kalıcı kayda geçsin, 24 saat içinde yeniden aranmasın, arama zamanı görünsün (Yağız isteği 12.12)

**Hedef:** Haber aramasının bulduğu sonuç tarihle kayda geçsin: aynı hedef yeniden sorulunca arama ve token harcanmasın; cevabın ne kadar güncel olduğu görünsün.

**Bitme şartı (test):**
- Aynı hedef 24 saat içinde yeniden sorulunca arama yapılmaz (takvim günü değişse de); cevap aramanın zamanını taşır (`searched_at`). 24 saat dolunca ya da `refresh` ile yeniden aranır
- Yapılan her arama `haber-kayit.jsonl`'a eklenir (silinmez): aramanın zamanı, hedef, sorgular, kaynaklar; haber başına tür, başlık, tek cümlelik özet, haberin tarihi, kaynak adı. Haber metni saklanmaz. Hata veren ya da sınıra takılan arama yazılmaz
- `GET /api/causal/news-log`: tekilleştirilmiş haberler (ilk bulunma zamanı, kaç aramada bulunduğu), en yeni üstte
- Soru kutusu: cevapta "Arama zamanı" (yerel saat); kayıttan dönen cevapta "Yeniden ara" düğmesi (`/api/causal/ask` `refresh`); haber satırında özet görünür
- Kayıt bölümünde "Haber kaydı" tablosu; yeni metinlerin İngilizcesi
- Önceki sürümün önbellek dosyası o gün için okunmaya devam eder

**Dokunulacak dosyalar:** `src/vela/causal/situation.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py` (sahte arama parametresi), `src/vela/web/static/js/api.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, testler (`tests/tarayici/sunucu.py` dahil).

**Kapsam dışı:** Kayıttaki haberlerin olay kütüphanesine geçmiş olarak girmesi (önce yeterince kayıt birikmeli); soru sınıflamasının (ücretsiz anahtar) önbelleği; haber metni.

## [x] G-471: Olaydan sonra hareketin büyüklüğü de ölçülsün (Yağız seçimi 12.12)

**Hedef:** Olay tabanlı ölçüm yön yanında "olaydan sonra büyük hareket olasılığı"nı da versin: yönü değiştirmeyen ama hedefi oynatan olay (jeopolitik gerilim, faiz kararı, kur şoku) görünür olsun.

**Bitme şartı (test):**
- `analog.big_moves`: pencere hareketinin mutlak değeri, hedefin kendi son bir yılında bitmiş pencerelerinin en büyük %10'u içindeyse "büyük"; eşik geleceği okumaz (tablonun başı tek başına aynı sonucu verir), taban oran yaklaşık %10
- `analog.event_effect` cevabında `magnitude`: pencere başına büyük hareket sıklığı, taban oran, mutlak hareket ortancaları, p, hüküm ("buyuk" / "kucuk" / "fark yok" / "yetersiz"). Rastgele yönde şok "buyuk" bulunur ama yön "fark yok" kalır; oynak dönemde kümelenen olaylar yanlış alarm vermez; az örnek "yetersiz"
- Hisse görünümü: her türde `size` (hüküm, en güçlü pencere, kalıcılık); yön ve büyüklük satırları tek ailede düzeltilir; ilgisiz olaylarda yanlış alarm sınırı korunur
- Soru cevabı: olay kartında büyüklük hükmü ve cümlesi; güncel durum satırında büyüklük; "büyük hareket" tanımı ve oynaklık kümelenmesi uyarısı cevapta yazılı
- İleri test: belirgin büyüklük cevabı ayrı tahmin olarak yazılır (`measure` = "buyukluk"), yeni olaylarda büyük hareket sayılarak sınanır; eski kayıtlar yön sayılır
- Ekran: olay kartı, hisse görünümünde ayrı tablo, Kayıt tablosunda tahmin metni; yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/causal/analog.py`, `src/vela/causal/stock_view.py`, `src/vela/causal/ask.py`, `src/vela/causal/forward.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Olay gününü dışarıda bırakan "sonraki günler" penceresi; büyüklük eşiğinin ayarlanabilir olması; zincir aramasında büyüklük (orada `tail` sonucu zaten var); GDELT (G-428).

## [x] G-472: Olaydan sonraki günler ayrı ölçülsün (Yağız seçimi 12.12)

**Hedef:** Tepki penceresi olay gününü içerdiği için "olay bilindikten sonra ne oldu" sorusunu cevaplamaz. Olay günü ve ertesi gün (ilk tepki) dışarıda bırakılıp sonraki 1, 5 ve 20 işlem gününde yön ve büyük hareket olasılığı ayrı ölçülsün.

**Bitme şartı (test):**
- `analog.window_returns(after=True)`: pencere D+1 kapanışında başlar, `days` işlem günü sürer; eski pencere değişmez. `analog.big_moves(after=True)`: eşik pencerenin başladığı anda bilinir (tablonun başı tek başına aynı sonucu verir), taban oran yaklaşık %10
- `analog.event_effect` cevabında `after` = {windows, magnitude}; altı ölçüm tek aile (Bonferroni × 6). Sadece olay günü şoku sonraki günlerde "fark yok"; D+2…D+4'te süren oynaklık "buyuk"; D+2…D+6 sürüklenmesi "yukari"; gürültüde 20 denemede en çok 2 yanlış alarm
- Hisse görünümü: her türde `after` (hüküm, en güçlü pencere, kalıcılık, `size`); sonraki günler kendi Benjamini-Hochberg ailesinde düzeltilir (`tests_after`), tepki satırlarının hükmü değişmez; `found_after`, `after_note`
- Soru cevabı: olay satırında `after`, güncel durum satırında sonraki günlerin hükmü, cevapta pencerenin tanımı (`after_note`)
- İleri test: belirgin sonraki gün cevabı ayrı tahmin (`measure` = "yon_sonra" / "buyukluk_sonra"), D+1 kapanışından sonraki pencerede sayılır
- Ekran: olay kartında "Sonraki günler" bölümü, hisse görünümünde ayrı tablo, güncel durum tablosunda sütun, Kayıt tablosunda "sonraki N gün"; yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/causal/analog.py`, `src/vela/causal/stock_view.py`, `src/vela/causal/ask.py`, `src/vela/causal/forward.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Hedefin kendi oynaklığına göre düzeltilmiş karşılaştırma (olaysız ama hedefin sert oynadığı günlerle); olayın saatine göre borsa bazında pencere başlangıcı; GDELT (G-428).

## [x] G-473: Seri listelerinde yazarak arama (Yağız isteği 12.12)

**Hedef:** Nedensellik sayfasındaki hedef ve neden listeleri 1.300'den fazla seri içeriyor; Yağız "sadece aşağıya kaydırarak seçmektense arama ve yazarak arama olsun" dedi. Her seri listesinin önünde küçük bir arama kutusu olsun: yazdıkça liste daralsın ve ilk eşleşen seçilsin.

**Bitme şartı (test):**
- Soru kutusundaki hedef listesinin önünde arama kutusu var; "ENERJİ" yazınca tek seçenek kalır ve seçilir (Türkçe harf ve büyük-küçük harf fark etmez); "xu100" kodla bulur; iki kelime birlikte aranır ("bist ban")
- Eşleşme yoksa seçim değişmez ve kutu uyarı rengine döner; kutu boşalınca bütün liste döner
- Arayarak seçilen hedef soruda kullanılır
- Zincir sekmesinde Neden, Hedef ve her adım satırı; Derin arama, Arama ve Sert hareket listeleri de arama kutusu alır
- Yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/web/static/js/select-search.js` (yeni), `src/vela/web/static/js/causal.js`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, `tests/tarayici/test_nedensellik.py`.

**Kapsam dışı:** Başka sayfalardaki listeler (grafik sembol kutusunun zaten kendi araması var); liste kutusunu özel bir açılır menüyle değiştirmek.

## [x] G-474: Haberden zincir kipi: Gemini zinciri kurar, motor her adımı etiketler (Yağız seçimi 12.12)

**Hedef:** Yağız'ın örneği: "Netanyahu'nun oyları zayıflıyor, savaş sakinleşir, petrol düşer". Soru kutusuna yazılan bir gelişmeden (ya da aramayla bulunan haberlerden) Gemini en çok üç neden-sonuç zinciri kursun; her adımın kimin sözü olduğu ve ölçülüp ölçülmediği açıkça yazsın; zincirin bütününe olasılık verilmesin.

**Bitme şartı (test):**
- `news_chain.build`: model tek çağrıda en çok 3 zincir kurar (2–5 adım; adım başına metin, haber numarası, katalogdan olay kodu ya da "yok"; son adım tahmin: seri, yön, 1 / 5 / 20 işlem günü). Biçime uymayan zincir nedeniyle reddedilir; bilinmeyen olay kodu adımı çıkarıma çevirir
- Adım türü: "oncul" (kullanıcının yazdığı), "haber" (aramayla bulundu, kaynağıyla), "cikarim" (YZ çıkarımı). Olay kodu olan adımda o olay türünün tahmin edilen serideki geçmiş etkisi tahminin süresinde ölçülür: destekliyor / ters / fark yok / örnek az / geçmiş yok; kod serinin kendi hareketiyse ölçülmez
- Tahminin yanında taban oran (hiçbir şey bilmeden o yönün sıklığı); cevapta zincir olasılığı alanı yok ve not bunu söyler
- Model ölçüm sonucu görmez; hedef seçiliyse ya da soruda seri anılmışsa zincir sadece orada bitebilir
- Model cevap vermezse ya da geçerli zincir kurmazsa hata döner (zincir uydurulmaz); öncül de haber de yoksa hata
- Haber araması açıksa bulunan haberler numaralı öncül olur; arama yapılamazsa yazılan öncülle devam edilir ve söylenir
- Ölçülen (olay türü, seri) çifti deneme kaydına bir kez yazılır
- Yeni olay türü `jeopolitik:yumusama`: GPR'nin sert günlük düşüşü, sıçramadan sonraki üç iş günü hariç; vekil ölçü notuyla
- Ekran: "Zincir kur" düğmesi, zincir kartları (adım etiketleri, tahmin, taban oran), İngilizce metinler

**Dokunulacak dosyalar:** `src/vela/causal/news_chain.py` (yeni), `src/vela/causal/events.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Tahminin kayda yazılıp ileride denetlenmesi (G-475); ara adımlara olasılık; modelin kendi verdiği olasılıklar; zincirin geçmişe dönük sınanması (model geçmişi bildiği için anlamsız).

## [x] G-475: Zincir tahminleri kayda geçsin ve süresi dolunca kendiliğinden denetlensin (Yağız seçimi 12.12)

**Hedef:** Haberden kurulan zincirlerin işe yarayıp yaramadığı ancak ileriye dönük sayılarak anlaşılır. Her zincirin son tahmini (seri, yön, süre) kurulduğu günle kayda geçsin; süresi dolunca gerçekleşip gerçekleşmediği yazılsın; karne taban oranla karşılaştırsın.

**Bitme şartı (test):**
- Kurulan her zincirin tahmini bir kez kayda yazılır (aynı öncül + seri + yön + süre aynı gün iki kez yazılmaz); başlangıç kayıttan sonraki ilk iş gününün kapanışı
- Süre dolunca tahmin "tuttu" / "tutmadı" olur; dolmadan "bekliyor"; fiyat yoksa "hata"
- Karne: kaç ana tahmin (her cevabın ilk zinciri), kaçı tuttu, taban orana göre beklenen sayı, her tahminin kendi taban oranıyla tek yönlü tam test; aynı seride üst üste binen pencereler bir kez sayılır; 30 tahminden azsa "yetersiz"
- Kıyas, bütün geçmişin ve son beş yılın taban oranından yüksek olanıdır (hep aynı yönü söylemek karneyi geçmesin)
- Kayıt bölümünde tablo ve zincir cevabında "izleniyor" notu; yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/causal/forward.py`, `src/vela/causal/news_chain.py`, `src/vela/causal/scorecard.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/js/api.js`, `src/vela/web/app.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Ara adımların doğrulanması; tahminlere göre alım satım. Önce G-474 bitmeli.

## [x] G-476: Zincir sekmesinde nedenin yönü seriye göre seçilsin; faiz ve makro serilerinde olay günü düzelsin (Yağız sorusu 12.12)

**Hedef:** Zincir sekmesinde Neden'in yanındaki liste her seri için "sert düşüş / sert yükseliş" gösteriyor. Fiyat dışındaki serilerde bu yanlış: değer çoğu gün değişmediği için eşik sıfır çıkıyor ve hemen her gün olay sayılıyor (gerçek tabloda TCMB faizi "sert düşüş": 2.983 günün 2.965'i).

**Bitme şartı (test):**
- Basamaklı serilerde (faiz, makro) neden olayı sadece değerin o yönde gerçekten değiştiği gündür; fiyat serilerinin olay günleri değişmez
- İkinci liste seçilen seriye göre değişir (Zincir, Sektör araması ve Derin arama): faizde indirim / artırım, diğer dış serilerde düştü / yükseldi (yeni değer), takvim olayında tek seçenek (olay günü), fiyatta bugünkü iki seçenek; seçili yön korunur
- Gemini'ye giden istemde neden aynı şekilde anlatılır (faizde "indirimi / artırımı")
- Kayıttaki eski zincirlerden nedeni basamaklı seri olanlar yeniden ölçüldüğünde yeni tanımı kullanır; bu, kararda yazılır
- Yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/causal/step.py`, `src/vela/causal/auto.py`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Ara adımların sonuç tanımı; derin aramanın aday havuzu.
## [x] G-520: Tarayıcıda hazır koşul menüsü ve yan yana koşul kutucukları (Yağız isteği 12.12)

**Hedef:** Yağız "tarayıcının hazır formüllerini geliştirelim, bir menü olsun; ortalamaya, indikatörlere, temel rasyoya göre seçim yapalım ve bunları yan yana ekleyip çıkarabilelim" dedi. "Koşul ekle ▾" menüsü 4 grupta hazır koşullar sunsun; seçilen koşul kutucuk olsun, sayıları kutucukta değişsin, × ile çıksın, kutucuklar "ve"/"veya" ile formül kutusunu doldursun.

**Bitme şartı (test):**
- `tests/test_tarama_hazir.py`: 4 grup (Ortalamalar, Göstergeler, Temel rasyolar, Fiyat ve hacim), her grupta en az 5 koşul; her koşul varsayılan sayılarıyla ayrışır ve mantıksal sonuç verir; aralık dışı sayı reddedilir; temel rasyo koşulları finansal veriyi indirtir; `GET /api/scan/presets`
- `tests/tarayici/test_tarayici.py`: menüden iki koşul eklenince formül `(a) and (b)`; sayı değişince formül değişir; "veya" seçilince `or`; × ile çıkarılır; elle yazılan formül kendi kutucuğuna geçer; geçersiz sayı işaretlenir ve kullanılmaz; kutucuklar sayfa yenilenince geri gelir
- Yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/scan/presets.py` (yeni), `src/vela/web/scan_api.py`, `src/vela/web/static/js/scan-presets.js` (yeni), `src/vela/web/static/js/scanner.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Ucuzluk analizi (sektör ve kendi geçmişine göre, G-521); kutucukların sürükleyerek sıralanması; iç içe ve/veya grupları.

## [x] G-521: Tarayıcıda ucuzluk analizi: oranlar kendi geçmişine ve sektörüne göre (Yağız isteği 12.12)

**Hedef:** Yağız "belirli rasyolara göre, sektöre ve tarihe göre bakarak ucuzluk ve yükseklik durumunu analiz edelim" dedi; sonra "ucuzluğun tersi olarak pahalılık analizini de koy" (sıralama/süzme ve menüde pahalı koşullar). Tarama sonucundaki hisseler için F/K, PD/DD, FD/FAVÖK: kendi 10 yıllık geçmişindeki yüzdeliği (geleceğe bakmadan) ve aynı pazar + sektör ortancasına oranı; ucuz / pahalı / karışık / nötr / veri az sonucu. Formülde `fk_yuzdelik()`, `pddd_yuzdelik()`, `fd_favok_yuzdelik()`; menüde hazır koşul olarak.

**Bitme şartı (test):**
- `tests/test_degerleme.py`: yüzdelik yükselen seride 100, düşende en alt; 1 yıldan kısa geçmişte ve eksi değerde boş; geleceğe bakmaz (kesilmiş seriyle aynı); karar kuralları; formül fonksiyonları finansal veriyi indirtir; menüde geçmiş yüzdeliği koşulları; `POST /api/scan/valuation` geçmişe ve sektöre göre ucuz bulur, bankada FD/FAVÖK boş, hisse olmayan hata listesinde, sembol sınırı
- `tests/tarayici/test_tarayici.py`: tarama sonrası "Ucuzluk / pahalılık analizi" tabloyu gösterir (ucuz önce, renkler, sektörde az şirket "– (n)"); "Önce pahalılar", "Sadece pahalılar", "Sadece ucuzlar"; satıra tıklayınca grafik açılır; gerçek sunucuyla da çalışır
- Haftalık/aylık/saatlik mumda yüzdelik penceresi mum türüne göre (10 yıl, en az 1 yıl); son mumu 14 günden eski şirket sayılmaz; bir istekte en çok 150 şirket
- Yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/scan/valuation.py` (yeni), `src/vela/scan/presets.py`, `src/vela/indicators/fundamental_ratios.py`, `src/vela/data/fundamentals_pit.py` (`mentions` kalıbı), `src/vela/web/scan_api.py`, `src/vela/web/static/js/scan-valuation.js` (yeni), `src/vela/web/static/js/scanner.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Sektöre göre oranın formülde kullanılması (birden çok sembol ister); sektör ortancasının geçmişi; değer etkisinin ölçülmesi (Faktör testi, G-390).
## [x] G-450: Almanca (Deutsch) arayüz dili (Yağız 12.12)
- **Neden:** Yağız "almancada olsun dil olarak" dedi: Ayarlar → Dil'de Türkçe ve English'in yanında Deutsch.
- **Yapılan:** `static/i18n/de.json` (en.json'daki 2.518 metnin hepsi: 1.914 birebir, 583 kalıp, 21 yere bağlı);
  `i18n.js` dili seçili sözlüğü yükler, `de-DE` sayı/tarih biçimi, kalıplardaki Türkçe sayıları Almanca yazar
  ("%44,8" → "44,8 %"); `format.js` hacim birimleri Tsd./Mio./Mrd.; Gemini cevapları Almanca (`GERMAN_RULE`),
  açıklamadaki sayı denetimi "15,9 %" biçimini tanır.
- **Dokunulacak dosyalar:** `static/i18n/de.json` (yeni), `static/js/{i18n,format}.js`, `static/index.html` (ilk betik),
  `research/gemini.py`, `causal/explain.py`, testler.
- **Kapsam dışı:** README'nin Almancası (PR #250 ayrı), sunucunun Türkçe ürettiği uzun rapor dosyaları (.md indirme).
- **Bitme şartı:** `tests/test_ceviri.py` (de.json en.json ile aynı anahtarlar, index.html ve sunucu mesajlarının hepsi,
  Türkçeye özgü harf yok, kalıp yer tutucuları, tutarlı terimler: KGV, Drawdown, Sharpe, Walk-Forward, Kausalität),
  `tests/js/i18n-de.test.mjs` (de-DE sayılar), `tests/test_gemini_dil.py` (Almanca cevap), `tests/tarayici/test_dil.py`
  (Deutsch seçilince sayfa Almanca, Türkçe harf kalmıyor, mum bilgisi E H T S).


## [x] G-531: Nedensellik sekmesinin adı "İlişki istatistiği" olsun; tanıtım nasıl çalıştığını anlatsın (Yağız isteği 12.12)

**Hedef:** Yağız: sekme nedeni kanıtlamıyor, olaydan sonra piyasaların nasıl tepki verdiğinin istatistiğini tutuyor; önce bütün serilerden tek tablo kuruyor. Bunu kimse kendiliğinden tahmin etmez: tanıtımda (ilk açılış rehberi) gösterilsin, sekmenin adı "İlişki istatistiği" olsun.

**Bitme şartı (test):**
- `tests/tarayici/test_atolye.py`: atölye alt başlıkları "Sonuç geçmişi, İleri test, Strateji fikirleri, İlişki istatistiği"; sekmenin düğmesi, başlığı ve `aria-label`'ı "İlişki istatistiği"; düğme ipucunda "nedensellik" yok
- `tests/tarayici/test_ilk_acilis_rehberi.py`: rehber 12 adım; "İlişki istatistiği nasıl çalışır?" kartı Veriyi hazırla ve tek tabloyu (faiz, makro, takvim, jeopolitik risk, 2000'den), 1/5/20 gün, olağan günlerle karşılaştırma, şans testi, 30 olay sınırı, "kanıt değil"i anlatır; "soru ve zincir" kartı Sor, Neden'in yanındaki ikinci kutuyu (en uç %10, artırım/indirim, yükseldi, olay günü), Zincir kur ve "YZ çıkarımı"nı anlatır
- `tests/tarayici/test_dil.py`: yeni kartlar İngilizce, Türkçe harf kalmaz
- İç adlar (`nedensellik`, `causal`, `vela.nedensellik.*` anahtarları, `/api/causal`) değişmez

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/guide.js`, `src/vela/web/static/js/scorecard.js`, `src/vela/web/scorecard_api.py`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Hesaplar; Almanca sözlük (`de.json`, G-450 henüz birleşmedi: hangisi sonra birleşirse yeni metinlerin Almancasını ekler); "nedensellik kanıtı değildir" uyarıları (kavramı anlatır, sekme adı değil).

## [x] G-560: Hacim profilinde satır (çubuk) sayısı ayarlanabilsin (Yağız isteği 12.12)

**Hedef:** Yağız hacim profilinde daha çok çubuk görmek istiyor; sabit 24 satır yerine seçili profilin satır sayısı çizim çubuğundan 10–200 arası girilsin.

**Bitme şartı (test):**
- `tests/test_drawings.py`: `hacim-aralik`/`hacim-capa` isteğe bağlı `rows` (10–200 tam sayı) kaydedilip geri okunur; aralık dışı, ondalık, metin, `True` reddedilir; hacim dışı çizimde `rows` reddedilir
- `tests/tarayici/test_cizim_araclari.py`: profil seçiliyken "Satır" alanı 24 gösterir; 120 girilince kaydedilir ve profil 120 satırla çizilir; 999 → 200'e çekilir; yeni profil son seçilen sayıyla başlar, yeniden yüklenince durur; trend çizgisinde alan gizli

**Dokunulacak dosyalar:** `src/vela/ui/drawings.py`, `src/vela/web/static/js/drawings.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Satır yerine fiyat adımıyla bölme; değer alanı (value area) çizimi.
## [x] G-540: İleri test sekmesi yerine Çapraz test: strateji başka sembollerde de çalışıyor mu? (Yağız 12.12)

**Hedef:** Yağız: Strateji fikirlerinden çıkan strateji tek sembole şansla uymuş olabilir; seçilen fikri ya da kayıtlı stratejiyi başka endeks, hisse ve emtialarda test et. "İleri test" sekmesi bu işe dönüşsün ve Strateji fikirleri'nin hemen sağında dursun (fikir → başka yerde sına). Kart (16:39 UTC): İleri test'teki karne ve kağıt işlem "arayüzden kaldır, veriyi sakla".

**Bitme şartı (test):**
- `tests/test_cross_symbol.py`: tam binom kuyruğu; sembollerin benzerliği etkin sayıyı küçültür (n / (1 + (n − 1)ρ)); aynı oran benzer sembollerde zayıf kanıttır; yenme sayısı, ortanca fark; keşif sembolleri sayılmaz; 5'ten az sembolde hüküm yok; hükümler `yayiliyor` / `karisik` / `geride` / `az`.
- `tests/test_batch_api.py`: `POST /api/strategy/batch` `cross: true` ile çapraz özet döner, istenmezse `null`; `discovery` sembolleri sayılmaz.
- `tests/tarayici/test_capraz_test.py`: sekme Strateji fikirleri'nin sağında, tam sayfa; adayın "Başka sembollerde test et" düğmesi sayfayı o adayla açar, keşif evreni notu; birden çok liste sırayla test edilir, özet ve sembol tablosu, satır grafiği açar; İngilizcede Türkçe kalmaz.
- `tests/tarayici/test_kagit_islem.py`: İleri test sekmesi ve ekranları yok; açık kağıt işlem takibi açılışta arka planda kaydedilmeye devam eder.
- Rehber: iki ileri test kartı yerine çapraz test kartı; yeni metinlerin İngilizcesi ve Almancası.

**Dokunulacak dosyalar:** `src/vela/validation/cross_symbol.py` (yeni), `src/vela/web/batch_api.py`, `src/vela/web/static/js/cross-test.js` (yeni), `js/paper-background.js` (yeni), `js/research.js`, `js/app.js`, `js/pages.js`, `js/api.js`, `js/guide.js`, `index.html`, `css/app.css`, `i18n/en.json`, `i18n/de.json`; silinen: `js/forward.js`, `js/paper.js`, `js/scorecard.js` ve onların tarayıcı testleri; testler.

**Kapsam dışı:** Sunucudaki ileri test, karne ve kağıt işlem kodu ve kayıt dosyaları (`veri/kagit/`, GitHub'daki günlük kayıt) silinmez. Final dönemi çapraz testte açılmaz.

## [x] G-477: Haber kaynağı RSS başlıkları olsun; Gemini ücretsiz anahtarla ön eleme yapsın (Yağız kararı 12.12)

**Hedef:** Yağız genel Google araması yerine iyi haber sitelerinin RSS başlıklarını istedi (CNBC, MarketWatch, Investing.com, Bloomberg HT, AA ekonomi). Başlıklar çekilsin; Gemini tek çağrıda (ücretsiz anahtar) "önemli mi, hangi olay türü" diye tarasın; çıkan olay türleri bugünkü akışa (güncel durum, zincir kipi, haber kaydı) girsin. Google araması isteğe bağlı kalsın.

**Bitme şartı (test):**
- Başlıklar kaynaklardan okunur: son 48 saat, aynı başlık bir kez, en çok 80; bir kaynak okunamazsa diğerleri kullanılır ve okunamayan kaynak adıyla bildirilir; hiçbiri okunamazsa açık hata
- Model tek çağrıda numaralı başlıkları tarar; sadece listedeki olay kodları ve var olan numaralar kabul edilir, en çok 10 satır; başlıklar istemde "veri" olarak işaretlidir
- Sonuç `situation.run` ile aynı biçimdedir (soru kutusu ve zincir kipi değişmeden kullanır); 3 saat içinde yeniden tarama yapılmaz ("Yeniden tara" hariç); her tarama haber kaydına yazılır (başlık, bağlantı, tür, tek cümle özet; haber metni yok)
- `POST /api/causal/ask` `news_source` alır: "rss" (varsayılan) ya da "google"; arayüzde seçim kutusu, tarama satırında taranan başlık sayısı ve okunamayan kaynaklar
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/headlines.py` (yeni), `src/vela/causal/ask.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py`, `src/vela/web/static/js/api.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, `tests/tarayici/sunucu.py`, testler.

**Kapsam dışı:** Başlığın bağlantısını açıp okumak (G-478); üç bölümlü arayüz (G-479); basın başlıklarının saatlik gizli arşive (vela-veri) eklenmesi; zamanlanmış kendiliğinden tarama.

## [x] G-478: Önemli bulunan başlığın bağlantısı okunup özet ve olay türü kesinleşsin (Yağız kararı 12.12)

**Hedef:** Ön elemede önemli bulunan başlıkların (en çok 5) sayfası analiz anında okunur; Gemini sayfa metninden tek cümlelik özeti ve olay türünü kesinleştirir. Metin saklanmaz. Sayfa okunamazsa (ücret duvarı, engel) başlıkla yetinilir ve satırda "sadece başlık" yazar.

**Bitme şartı (test):**
- Okunan sayfadan sadece düz metnin ilk bölümü modele gider; kayda metin yazılmaz
- Okunamayan sayfa akışı durdurmaz; satır "sadece başlık" olarak işaretlenir
- Sadece akışın kendi sitesindeki bağlantı açılır; yönlendirme site dışına çıkamaz
- Model teyit etmezse ya da teyit çağrısı düşerse başlıktaki hali kalır; tarama düşmez
- Sayfa metni istemde "veri" olarak işaretlidir; içindeki talimat uygulanmaz
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/headlines.py`, `src/vela/causal/ask.py`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/causal/situation.py`, `tests/tarayici/sunucu.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py`, `src/vela/web/static/js/api.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Ücret duvarını aşmak; sayfa metnini saklamak; Google ile teyit (ücretli anahtar gelince ayrı görev).

## [x] G-479: Soru bölümü üçe ayrılsın: Sektör, Makro, Hisse (Yağız isteği 12.12)

**Hedef:** Yağız'ın istediği yapı: (1) Sektör: resmi kararlar ve haberlerden sektörlerin nasıl etkilendiği; (2) Makro: yeni haberlerin genel piyasa göstergelerini nasıl etkilediği; (3) Hisse: kullanıcı kendi hissesini sorunca etkiler (bugünkü hisse görünümü). Sektör ve Makro, taranan haberlerin olay türlerini bütün sektörlere / piyasa göstergelerine karşı tek tabloda ölçer (hepsi tek şans düzeltmesi ailesi).

**Bitme şartı (test):**
- Olay türü → bütün sektör serileri tablosu: her satırda oran, taban oran, n, düzeltilmiş hüküm; örnek azsa "örnek az"
- Olay türü → piyasa göstergeleri (BIST 100, dolar/TL, petrol, altın, S&P 500, ABD 10 yıllık, VIX, dolar endeksi) tablosu, aynı kurallarla
- Arayüzde üç düğme; serbest soru kutusu ve zincir kipi yerinde kalır
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/sections.py` (yeni), `src/vela/causal/analog.py`, `src/vela/causal/ask.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py`, `src/vela/web/static/js/api.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Yeni olay türü; sektör tanımlarının değişmesi; sekme adı (G-531 ile "İlişki istatistiği" oldu).

## [x] G-480: İlişki istatistiği denetim bulguları: okunur adlar, GPR neden olarak, "Gelişmiş" etiketi (denetim 12.12)

**Hedef:** Özellik denetiminin (12.12) bu sekmedeki üç bulgusu: (1) Zincir, Arama ve Derin arama neden listelerinde faiz ve takvim serileri ham kodla görünüyor (faiz:TRY, tcmb_faiz); (2) jeopolitik risk endeksi (GPR) bu listelerde neden olarak seçilemiyor; (3) eski bölümleri açan "Gelişmiş ▾" düğmesi Zincir içindeki "Gelişmiş" kurucuyla karışıyor.

**Bitme şartı (test):**
- Neden listelerinde dış seriler ve takvim olayları okunur adla (Politika faizi – Türkiye, TCMB faiz kararı (PPK))
- GPR serileri neden listelerinde ayrı grupta ("vekil ölçü", "sadece neden olabilir"); hedef ve adım olamaz
- GPR nedeninde olay gazetenin çıktığı güne kayar (tabloda D günü ertesi günün gazetesidir); diğer seriler değişmez
- GPR yön listesi motorun ölçtüğünü söyler: yatışma / sıçrama (en sert %10 gün)
- Eski bölümlerin düğmesi "Diğer bölümler ▾"; bu yola işaret eden metinler de
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/propose.py`, `src/vela/causal/chain.py`, `src/vela/causal/search.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/guide.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Olay kütüphanesindeki GPR olayları (tepki penceresi olaydan önceki kapanıştan başlar, kayma gerekmez); `ui/compare.py` ve arayüzün çağırmadığı API uçları (denetimin diğer bulguları).

## [x] G-600: Topluluk taramaları, 1. parça: Matriks dosyalarından 20 tarama + OTT/HOTT/LOTT, T3, MavilimW, RVI, MACD-DEMA (Yağız isteği 12.12)

**Hedef:** Yağız'ın yüklediği Matriks tarama dosyalarından (.mex/.mib/.txt) doğrudan çevrilebilenler Tarayıcı → Koşul ekle menüsünde "Topluluk taramaları" grubunda; kaynak dosya ve yazar ipucunda.

**Bitme şartı (test):**
- OTT, HOTT, LOTT, T3, MavilimW, RVI, MACD-DEMA bağımsız yazılmış hesapla aynı; geleceğe bakmama testinden geçer
- Formül dilinde `bars_since`, `value_when`, `sum`, `iff`, `max`, `min`; hesapta doğru = 1 (iki mantıksalın `*`/`+`'sı eskisi gibi ve/veya)
- 20 tarama varsayılan sayılarla mantıksal sonuç verir; en uzun ikisi yan yana /api/scan'e sığar; KARMA = 6 koşulun hepsi
- Grup adı, başlıklar ve notların İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/indicators/topluluk.py` (yeni), `src/vela/indicators/builtin.py`, `src/vela/indicators/formula.py`, `src/vela/scan/presets.py`, `src/vela/web/scan_api.py`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/js/scan-presets.js`, `src/vela/web/static/js/indicator-panel.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Mum formasyonları, endekse göre ucuz, Ekosistem, Özkan Filiz "41 burda"/"Arif" (G-601); TREND() çizgileri, Oto Trend, uyumsuzluk, puan sistemi (G-602); taramada dosyadaki ek sütunlar.

## [x] G-601: Topluluk taramaları, 2. parça: mum formasyonları, endekse göre ucuz, Ekosistem, Özkan Filiz

**Hedef:** BOĞA MUM FORMASYONLARI (6 formasyon), ENDEKSE GÖRE UCUZ HİSSELER (XU100'e göre getiri farkı), EKOSİSTEM puanı ve ÖZKAN FİLİZ "Arif" (MOST gerekir) taramaları menüde.

**Bitme şartı (test):**
- Her formasyon elle kurulmuş 3–5 mumluk örnekte doğru, bir mum değişince yanlış
- Taramada endeksin kapanışı her sembolün tarihine hizalı; endeks verisi yoksa satır hatası, tarama durmaz
- MOST bağımsız hesapla aynı; Ekosistem'de değişken uzunluklu hacim ortalaması (MOV(V,K1,S)) geleceğe bakmaz
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/indicators/topluluk.py`, `src/vela/indicators/builtin.py`, `src/vela/scan/presets.py`, `src/vela/scan/screener.py`, `src/vela/web/scan_api.py`, i18n, testler.

**Kapsam dışı:** PD(C) (piyasa değeri geçmişi yok); "41 burda" içindeki tanımsız W.

## [x] G-602: Topluluk taramaları, 3. parça (yaklaşık): trend çizgisi kırılımı, üçgen, Oto Trend, pozitif uyumsuzluk

**Hedef:** Matriks'in TREND()/DataTrend/LASTVALUE kullanan taramalarının geleceğe bakmayan yaklaşık karşılıkları; menüde "yaklaşık" notuyla. (Puan sistemi G-603'e ayrıldı.)

**Bitme şartı (test):**
- Trend çizgisi son iki doğrulanmış tepeden/dipten; elle kurulmuş düşen trendde kırılım mumu bulunur
- Oto Trend: son mumda Matriks'teki LASTVALUE kanalıyla aynı (regresyon o mumun penceresiyle)
- Hiçbir gösterge geleceğe bakmaz (test_no_lookahead)

**Dokunulacak dosyalar:** `src/vela/indicators/topluluk.py`, `src/vela/indicators/builtin.py`, `src/vela/scan/presets.py`, i18n, testler.

**Kapsam dışı:** Matriks'in belgelenmemiş TREND() algoritmasıyla birebir aynılık; puan sistemi (G-603).

## [x] G-603: Topluluk taramaları, 4. parça: puan sistemi (70 koşul)

**Hedef:** Puan sistemi dosyasındaki 70 koşullu puan taraması menüde; Vela'da olmayan göstergeler (OSCP, STOSK, TEMV, StochMomentum, PMO, Aroon, DEMA kesişimi) eklenir ya da eksik parça notta yazılır.

**Bitme şartı (test):**
- Her eklenen gösterge bağımsız hesapla aynı; geleceğe bakmaz (test_no_lookahead)
- Puan, ayrı ayrı hesaplanan koşulların toplamına eşit; en yüksek puan notta yazan sayı
- Tarama formülü 5.000 karakter sınırına sığar
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/indicators/topluluk.py`, `src/vela/indicators/builtin.py`, `src/vela/scan/presets.py`, i18n, testler. (Yağız 12.12: puan Tarayıcı sonuç tablosunda en sağda sütun: `scan_api.py`, `scanner.js`, `index.html`.)

**Kapsam dışı:** LASTVALUE'lu Ichimoku koşulları (geleceğe bakar; yerine o güne çizilmiş bulut).

## [x] G-481: Haber taramasına büyük siyasi ve dünya haberleri eklensin (Yağız isteği 12.12)

**Hedef:** RSS taraması (G-477) ekonomi akışlarının yanında siyasi ve dünya akışlarını da okusun: seçim, hükümet değişikliği, savaş, ateşkes, yaptırım gibi büyük gelişmeler önemli başlık sayılsın.

**Bitme şartı (test):**
- Siyasi ve dünya akışları listede (AA Güncel ve Dünya, TRT Haber Gündem ve Dünya, BBC World, Al Jazeera, The Guardian World, NYT World, DW); hepsi https; sayfa okuma sadece kendi sitelerinde
- Bir akış en çok 15 başlık verir; toplam en çok 120 başlık; kalabalık akış diğerlerini itemez
- Akışlar birlikte okunur; eşit zamanlı aynı başlıkta öndeki akışın satırı kalır
- Tarama satırında başlıkların konuya göre sayısı (ekonomi / siyaset ve dünya)
- İstem büyük siyasi gelişmeleri önemli sayar
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/headlines.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Siyasi olayların geçmişi (GDELT, ayrı görev); yeni olay türü; Reuters (2020'den beri RSS yok).

## [x] G-640: Grafiği büyütme (Yağız 12.12: "grafik ekranını büyütme seçeneği")

**Hedef:** Sol araç çubuğundaki düğmeyle grafik pencereyi doldurur (üst çubuk, alt menü çubukları, strateji paneli ve sembol listesi gizlenir); aynı düğme ya da Esc geri döner.

**Bitme şartı (test):**
- Düğmeye basınca `.ust`, `#alt-panel`, `.izleme` görünmez; araç çubuğu ve TradingView atfı görünür; grafik en az 150 px genişler ve uzar, pencereyi (araç çubuğu ve atıf hariç) doldurur
- Düğmeye yeniden basınca her şey ve grafik eski boyutuna döner
- Esc: seçili çizim aracı ya da açık panel varsa önce onları kapatır; sonraki Esc büyütmeden çıkar
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/chart-maximize.js`, `src/vela/web/static/js/app.js`, `src/vela/web/static/css/app.css`, i18n, `tests/tarayici/test_grafik_buyutme.py`.

**Kapsam dışı:** İşletim sisteminin tam ekran kipi (pencere kenarlığı kalır); seçimin saklanması (her açılış normal görünüm).

## [x] G-630: Ucuzlamış, hacmi artan, olağandışı hareketli, sektörüne göre aşırı satılmış hisse taraması

**Hedef:** Tarayıcıda tek hazır tarama ("Fiyat ve hacim" grubunun başında) ve parçaları ayrı koşullar olarak: sektörüne göre RSI farkı, sektörüne göre getiri farkı, hacim artıyor, olağandışı fiyat hareketi. Sektöre göre fark grafikte de gösterge.

**Bitme şartı (test):**
- Sektöre göre fark = hissenin ölçüsü − aynı pazar + sektördeki diğer hisselerin ortancası; 3'ten az şirkette ve okuyucu yokken boş
- Diğer hisselerin sonraki mumları kullanılmaz (geleceğe bakmaz)
- Birleşik tarama dört koşul doğruyken sağlar, hisse pahalıyken ya da sektör verisi yokken sağlamaz; sektörde yeterli şirket varken mumlar okunamazsa hata
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/indicators/sector.py`, `src/vela/indicators/builtin.py`, `src/vela/scan/presets.py`, `src/vela/web/app.py`, `src/vela/web/scan_api.py`, `js/indicators.js`, `js/indicator-panel.js`, i18n, testler.

**Kapsam dışı:** Strateji testinde sektöre göre fark (sandbox'ta diğer hisselerin mumları yok, endeks göstergeleri gibi sadece grafik/tarama); geçmiş mali tablo arşivi (BIST için yok).

## [x] G-700: Testleri sadeleştir: aynı şeyi iki kez ölçen testler ve gereksiz tekrarlar (Yağız 13.12)

**Hedef:** Aynı güvence daha az testle ve daha az işlemle verilir. `src/` değişmez.

**Bitme şartı (test):**
- Kural kurucunun göstergeleri kayıt sisteminden olduğu gibi aldığı tek testle korunur (`test_rule_builder_reads_registry_columns_without_adding_a_calculation`); her göstergenin geleceğe bakmadığı bir kez ölçülür
- Bütün testler geçer; satır kapsamı (coverage) değişiklikten önceki değerin altına düşmez

**Dokunulacak dosyalar:** `tests/test_no_lookahead.py`, `tests/test_vectorized_equivalence.py`, `tests/test_membership.py`, `tests/tarayici/test_arastirma.py`, `tests/test_factor_api.py`, `tests/test_regime_api.py`, `tests/test_research_assumptions.py`, `tests/test_karsilastirma_olcutu.py`

**Kapsam dışı:** `src/` kodu; kabul testleri (`tests/kabul`); koruma testleri (`test_olu_kod.py`, `test_tekrar_kod.py`); istatistik testlerinde tekrar sayısını düşürmek; tarayıcı testlerini tek sayfada birleştirmek.
