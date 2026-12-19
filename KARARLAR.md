# Kararlar

Her karar için: tarih, karar, neden, değerlendirilen alternatifler.

Eski kararlar `KARARLAR_ARSIV.md`'de (eskiden yeniye). Her çalışmada okunmaz; gerekince Grep ile ara. Koddaki "KARARLAR <tarih>" atıfları da orada olabilir.

## 2026-12-12 · Jeopolitik risk endeksi zincirde neden olabilir, olayı gazete gününe kayar (G-480)

- **Karar (Claude, denetim bulgusu):** GPR serileri (jeopolitik:gpr, _eylem, _tehdit) Zincir, Arama ve Derin aramada neden olarak seçilebilir. Zincir motorunda (`chain._cause_event`, arama da onu kullanır) GPR olayı bir iş günü sonraya kaydırılır. Adım ya da hedef olamaz.
- **Neden:** Tabloda GPR'nin D günü ertesi günün gazetesidir (G-427: olay günü hizası). Zincirde neden "o gün bilinen değer" olmalı; kaydırılmazsa sonuç penceresi endeks yayımlanmadan başlar. Olay kütüphanesinde (Soru, bölümler) kayma yoktur: orada pencere olaydan önceki kapanıştan başlar ve tepki ölçülür. Adım ya da hedef olarak geleceğe bakardı (adımın olayı D'de, değeri D+1'de bilinir).
- **Sınırlar:** (1) Kayma yüzünden olay gününün kendi tepkisi zincirde görünmez; aynı gün tepkisi Soru bölümündeki olay ölçümünde. (2) GPR vekil ölçüdür (gazete haberlerinin payı); grup başlığında yazar. (3) Gerçek veride G-427 ölçümü: GPR sıçramaları 1/5/20 günde yön olasılığını belirgin değiştirmedi; zincirde de belirgin sonuç beklemek için güçlü bir neden yok.

## 2026-12-12 · Veri paketi ham fiyatla yıl yıl, düzeltme ayrı dosyada (G-620)

- **Karar (Claude, Yağız seçimi P1+P2+P3):** Programın ve ileride sunucunun indireceği fiyat paketi düzeltilmemiş fiyatla yıl dosyalarına bölünür; temettü ve bölünme düzeltmesi sembol başına çarpan adımları olarak ayrı küçük dosyadadır; `icerik.json` sha256 ile neyin değiştiğini söyler.
- **Neden:** Düzeltilmiş fiyat her temettüde bütün geçmişe doğru değişir: tek dosya (bugünkü `fiyatlar.parquet`, 207 MB) her gece baştan inmek zorunda kalırdı. Ham fiyatla kapanmış yıllar değişmez; günlük iniş bu yılın dosyası + düzeltme (birkaç MB). Aynı dosyalar sunucuda da aynı içerik listesiyle sunulabilir; programda sadece adres değişir.
- **Sınırlar:** (1) Hacim kaynaktaki gibi bölünmeye göre düzeltilmiş: bölünmede o sembolün yılları bir kez değişir. (2) Geri kurulan düzeltilmiş fiyat çarpan adımlarındaki toleransla (1e-5) ve float32 ile ≤ 2e-5 göreli hata taşır. (3) Ham kapanışı okunamayan gün komşu günün çarpanını alır.

## 12.12: Formül dilinde hesapta doğru = 1, yanlış = 0 (G-600)

Matriks/MetaStock taramaları "COLA+COLB+…>3" gibi koşul sayar. Önceden `(a > b) + (c > d)` numpy'da mantıksal "veya" veriyordu (yanlış sonuç, hata yok). Artık hesapta doğru 1, yanlış 0 sayılır. İstisna (kayıtlı formüller bozulmasın): iki mantıksal değerin `*`'ı "ve", `+`'sı "veya" olarak kalır ve sonuç mantıksaldır. Sayım yazarken çıkarma ile başla ya da `iff(koşul, 1, 0)` kullan (ör. `a - b + c`).

## 12.12: Topluluk taramalarında Ichimoku bulutu 26 mum kaydırılmış (G-600)

Vela'nın `ichimoku` göstergesi bulutu kaydırmadan verir. Matriks taramaları "fiyat bulutun üstünde" derken o güne çizilmiş bulutu (26 mum önce hesaplanan) kullanır; bu yüzden hazır taramalarda `shift(ichimoku(column="senkou_a"), 26)` yazıldı. Geleceğe bakmaz. OTT çizgisi de yaygın tanımdaki gibi 2 mum geriden gelir.

## 2026-12-12 · Siyasi ve dünya haberleri RSS taramasına eklendi; akış başına başlık sınırı (G-481)

- **Karar (Yağız):** Büyük siyasi haberler de taranır. **Karar (Claude):** 9 akış: AA Güncel ve Dünya, TRT Haber Gündem ve Dünya, BBC World, Al Jazeera, The Guardian World, NYT World, DW. Reuters yok: 2020'den beri herkese açık RSS yayımlamıyor (Google News üzerinden kurulan akış Reuters'ın kendi akışı değil, bağlantıları news.google.com'a gider).
- **Akış başına 15 başlık, toplam 120:** dünya akışları günde 30–60 başlık verir; sınır olmadan en yeni başlıklar sıralamasında ekonomi akışlarını modelden iterdi. 120 başlık ücretsiz anahtarın istem boyuna sığar (~12.000 karakter).
- **Akışlar birlikte okunur:** 19 akış sırayla okunsa zaman aşımına düşen her akış 30 sn bekletirdi.
- **Sınırlar:** (1) Siyasi başlıklar çoğu kez olay listesinde karşılık bulmaz: jeopolitik türlere (GPR vekil ölçüsü) ya da "listede yok"a düşer; geçmiş etkisi ölçülemez. Siyasi olayların geçmişi GDELT görevinde. (2) AA Dünya ve TRT adresleri akış listesi sitelerinden ya da adres kalıbından alındı; bulut ortamından denenemedi, okunamayan kaynak tarama satırında adıyla görünür. (3) NYT ve bazı siteler ücret duvarlıdır: sayfa okunamazsa başlık kullanılır.

## 2026-12-12 · Siyasi olay geçmişi GDELT olay kayıtlarından: bölge × tür payı (G-428)
- **Karar:** GDELT 2.0 olay dosyaları (İngilizce + çeviri akışı) GitHub makinesinde indirilir, depoya sadece günlük sayılar girer (`veri/jeopolitik/gdelt.csv`, 4.297 gün, 2015-02-19..2026-12-11). Olay türü = sınıfın (protesto, tehdit, yaptırım, çatışma, gerilimi azaltma) Türkiye / Orta Doğu / Rusya–Ukrayna'daki payının kendi son bir yılının en uç %2'lik günlük sıçraması; `jeopolitik:yaptirim` dünya geneli yaptırım payıdır. Dünya geneli çatışma, tehdit ve yatışma GPR'de kalır.
- **Neden:** (1) Yağız'ın seçimi (12.12: "tamam bu ikisini de yapalım"): siyasi olaylar haber taramasında görünüyor ama geçmişi yoktu. (2) Pay (sınıf / dünyadaki bütün kök olaylar): GDELT'in kaynak sayısı yıllar içinde değişir ve bazı günlerde dosya eksiktir; ham sayı bunu olay sanırdı. (3) Çeviri akışı şart: deneme gününde Türkiye'deki kök olayların %82'si çeviri akışındaydı. (4) Kod (DATEADDED) "o gün bilinen" haberdir; olayın kendi tarihi geçmişe yazılabilir. (5) Hafta sonu pazartesiye toplanır: 7 Ekim 2023 ve 13 Nisan 2024 cumartesileri pazartesi olayı olarak yakalandı.
- **Denetim (gerçek veri):** bilinen olayların kendi gününde yakalanması: 15 Temmuz 2016 (pazartesi satırı), Süleymani 3 Ocak 2020, 7 Ekim 2023, İran'ın 13 Nisan 2024 saldırısı, 13 Haziran 2025, Rusya'nın 24 Şubat 2022 işgali, Rusya yaptırımları (25 Şubat 2022), İmamoğlu protestoları (19, 20, 24 Mart 2025). 6 Şubat 2023 depremi çatışma sayılmadı (kontrol). 2015 olayları (Suruç, Ankara) olamaz: eşik için bir yıl geçmiş gerekir. Tür başına 58–78 olay. GPR eylem sıçramasıyla ±1 gün örtüşme düşük: Türkiye 7/58, Orta Doğu 12/75, Rusya–Ukrayna 12/70; GPR dünya gazetelerinin toplam gündemini, GDELT bölgesel kayıtları ölçer.
- **İlk etki ölçümü (6 tür × 5 hedef):** tek belirgin sonuç Orta Doğu'da ateşkes/gerilimi azaltma sıçraması → S&P 500 5 gün yükseliş %80 (taban %58, n=50, pencere düzeltmeli p=0,009). 30 kombinasyon denendiği için bu da şans olabilir (kabaca %25); ürün içi ölçüm hepsini tek BH ailesinde düzeltir.
- **Sınırlar:** makine kodlamasıdır (vekil ölçü, `GDELT_NOTE`). Kaynak 15 Haziran – 1 Temmuz 2025 arasında hiç dosya yayımlamamış (İsrail–İran savaşının ortası), 9 Ekim – 17 Kasım 2020 arasında bir akış eksik: 37 gün kullanılmaz. Türkiye'de yaptırım kaydı çok seyrektir. İlk doldurma 12 GitHub makinesinde yıl başına 1–2 saat sürdü (~75 GB); haftalık güncelleme birkaç dakikadır.

## 12.12: TREND()/DataTrend/LASTVALUE kullanan Matriks taramaları yaklaşık ve geleceğe bakmadan (G-602)

Matriks bu fonksiyonlarda çizgiyi bütün veriye bakarak çizer; geçmiş mumlarda geleceği görür ve TREND()'in yöntemi belgeli değil. Vela'da her mumdaki değer sadece o muma kadarki verilerle kurulur: trend çizgisi son iki doğrulanmış (iki yanında 5 mum) tepe/dipten geçer, arada kapanışlar çizginin bir yanında kalmışsa geçerlidir; Oto Trend formülü her mum son mum sayılarak aynen hesaplanır (taramada, yani son mumda, Matriks'le aynı). Notlarda "Yaklaşık" yazar. Kırılım işaretleri (0/1) ayrı panel göstergesi (`trend_kirilimi`, `oto_trend_kirilimi`): fiyat göstergesinde fiyat ölçeğini bozardı.

## 2026-12-12 · Fiyat önce paketten; Yahoo sadece paketten sonraki günler için (G-621)

- **Karar (Claude, Yağız seçimi):** `load_prices` gerçek kaynakta önce veri paketini okur. Paketin son gününden sonraki günler (bugünün mumu) Yahoo'dan istenir; Yahoo'ya paketin son günü de sorulur, kapanışı 1e-4'ten fazla farklıysa (bugün temettü/bölünme) bütün aralık Yahoo'dan gelir.
- **Neden:** Geçmişin tamamı ve toplu taramalar Yahoo'ya gitmeden açılır; canlı son gün korunur. Sunucuya geçişte sadece indirme adresi değişir.
- **Sınırlar:** (1) Anahtar yoksa eski yol aynen çalışır. (2) Paket gece (22:37 UTC sonrası) güncellenir; gün içinde son gün yine Yahoo'dan. (3) Paket önbelleği (`.cache/prices`) ile paket arasındaki ≤ 2e-5 fark önbellek ölçek denetimini tetikleyebilir; o zaman bütün aralık paketten (yerelden) yeniden okunur.

## 2026-12-12 · ABD ve diğer piyasaların mali tabloları da gece; sekme tabloları canlı kalır (G-622)

- **Karar (Claude, Yağız seçimi P3):** Nokta-zamanlı kayıtlar (formüldeki `fk()` vb., tarayıcı, faktör testi) BIST dışında da gece hazırlanır ve veri paketiyle iner. Finansallar sekmesinin tabloları (`get_financials`) bu parçada değişmedi: tek şirket açılınca 7 günlük önbellekle kaynaktan gelir.
- **Neden:** Çok şirketi birden tarayan işler (tarama, faktör testi) canlı çekimin asıl yükü; sekme tek şirket ister. Dosyalar küçük (gzip, birkaç yüz KB) ve kayıt dalına değil sürüm ekine yazılır: git geçmişi şişmez.
- **Sınırlar:** (1) SEC için vela-veri'de `VELA_SEC_KULLANICI` gizli değişkeni gerekir; yoksa ABD de Yahoo'dan (4–5 yıl). (2) Yahoo GitHub makinesinden 8 dakikada ~470 hisse verdi; ilk doldurma (1.063 hisse) bir gece sürer, sonra her gece 7 günü dolanlar. (3) Bölüm aynı iş akışında (`bist-finansal.yml`, 00:23 ve 05:47 UTC) çalışır; tetikleyici zaten izliyor.

## 12.12: Puan sistemi dosyadaki hatalarıyla değil yazarın niyetiyle çevrildi (G-603)

Kıvanç'ın 70 koşullu puan dosyasında: (1) `TEMV()` Matriks'e özel ve belgesiz → sayılmaz, en çok 69 puan. (2) `LASTVALUE` (K44, K54, K56) geleceğe bakar → o günün değeri; Chikou koşulu "kapanış 26 mum önceki kapanıştan büyük". (3) `sum(v>ref(v,-1),n)=-n` Matriks'te doğrunun −1 sayıldığı varsayımıyla "hacim n mumdur art arda arttı". (4) K65/K67'deki orta nokta ifadesi hep doğruydu → ilk gövdenin ortası (G-601 sabah yıldızı gibi); K65'teki `x >= (a AND b)` "x ≥ a ve x ≥ b"; K68 `ref(c-1)` → önceki kapanış. Puan 78 mumdan (Ichimoku bulutu ısınması) önce boş. Koşulların çoğu birbirini tekrarlar (14 Ichimoku, 4 iç içe hacim eşiği): puan bağımsız 69 sinyal değildir; getiriyle ilişkisi strateji testinde ölçülmeli.

## 12.12: Sektöre göre aşırı satım = RSI'ın sektör ortancasından farkı; eşikler (G-630)

"Sektörüne göre çok satılmış" için hissenin RSI(14)'ü − aynı pazar ve sektördeki diğer hisselerin aynı günkü RSI ortancası kullanıldı (ortanca: tek uç şirket sektörü çarpıtmasın). En az 3 diğer şirket gerekir; BIST 100'de 99 hisseden 61'inin sektöründe bu var. Eşikler: ucuz = F/K ya da PD/DD kendi 10 yıllık geçmişinin alt %25'i (G-521'deki "ucuz" sınırı); hacim = 5 günlük ortalama 50 günlüğün 1,5 katı; olağandışı = son 5 günde bir günün değişimi önceki 60 günün oynaklığının 2,5 katı; sektör RSI farkı −10. Sayıların hepsi kutucukta değiştirilebilir. Geçmiş testi (BIST 100 ve ABD 636 hisse, 2010–2024-11-29, ucuzluk kısmı hariç: BIST'in geçmiş mali tablosu yok): sinyal sonrası 5/20/60 günde piyasaya göre ortalama fark 0'dan ayırt edilemedi, 20 gün tutma stratejisi eşit ağırlıklı al-tut'tan düşük getirdi. Tarama bir eleme aracıdır, tek başına al sinyali değildir.

## 13.12: Test sayısı neden büyük ve neye dokunulmadı (G-700)

Ölçüm (13.12, test başına satır kapsamı): 3874 testin 1266'sı parametreli listelerden geliyor (her gösterge, her hazır tarama, her rastgele seri ayrı test sayılır) ve çoğu milisaniye sürer; sürenin %57'si 264 tarayıcı testinde. Gövdesi aynı olan test yok; aynı satırları çalıştıran 389 kardeş testin neredeyse hepsi farklı girdiyle farklı davranışı ölçüyor (ör. alış ve açığa satış zarar kesme), yani gereksiz değil. Silinen ve birleştirilenler: (1) kural kurucu üzerinden ikinci "geleceğe bakmıyor" ölçümü (kural kurucu göstergeyi olduğu gibi alıyor; bu artık tek testle korunuyor), (2) eski döngülü kodla karşılaştırmada 25 rastgele seri → 8, (3) aynı isteği tekrar gönderip farklı alanına bakan 4 API testi, (4) uzun aday listesi için 20 strateji üretmek yerine cevabı çoğaltmak, (5) endeks üye sayısını gün başına yerine sembol başına hesaplamak. Dokunulmadı: kabul testleri, koruma testleri, istatistik testlerinin tekrar sayısı (yanlış alarm oranı ölçüyorlar), tarayıcı testlerini tek sayfada birleştirmek (kazanç en çok ~%3, hata ayıklama zorlaşır ve testler birbirini etkilemeye başlar). Ucuz testleri sırf sayı düşsün diye tek teste toplamak yapılmadı: iş azalmaz, hangi durumun bozulduğu görünmez olur.

## 13.12: Gemini kodlama ajanı ve kaynak koddan kurulum silindi (G-672)

Yağız 13.12'de kartta "İkisini de sil" seçti. Ajan 08.12'den beri beklemedeydi (bkz. 2026-12-08 kararı); bütün işler Claude oturumlarıyla yapılıyor. Kaynak koddan kurulum (`kur.bat`) 06.12'de Adiutorius.exe gelince ikinci yol olarak kalmıştı; tek kullanıcısı Yağız'ın eski `strateji-lab` klasörüydü ve o klasör artık kullanılmıyor (verisi exe'ye taşındı). Bu dosyaların testleri de silindi: silinen özelliğin testi, testi geçirmek için silinen test değildir. Geri almak gerekirse: `git revert` ya da bu commit'ten önceki hâl (`git show <commit>^:.github/ajan/ajan.py`). Bırakılanlar: exe'nin eski kaynak klasöründen veri taşıması (diskte eski klasörü olan biri için), `AGENTS.md`/`GOREV_SABLONU.md` (Claude da kullanıyor), `kayit/kota` dalı (dokunulmadı).

## 13.12: Tam test GitHub'da, yerelde hedefli test (G-701)

Test denetiminin ikinci turunda testlerde silinecek kayda değer bir şey kalmadığı ölçüldü (aynı gövde 0, aynı istek dizisi 17 küçük grup ≈ 12 sn, dosyalar arası benzer 9 çift; tarayıcı testlerinde sürenin %25'i sayfa açılışı, kalanı testlerin kendi adımları). Asıl fark testlerin nerede çalıştığında: aynı 3537 test GitHub'da 5 makinede ~2 dk, bir bulut oturumunda ~5 dk sürüyor ve 4 çekirdeği dolduruyor. Yağız kartta "Evet, tam test GitHub'da" seçti. Yeni düzen: yerelde `araclar/hizli_test.sh` (dokunulan alanın testleri + depo geneli koruma testleri), bütün testler öneride; yeşil olmadan birleştirme kartı gösterilmez. Bedeli: yerelde çalıştırılmayan bir test GitHub'da düşerse bir düzeltme turu (~2 dk) daha gerekir. GitHub'daki makine sayısını 5'ten 7'ye çıkarmak denendi (1 dk 57 sn → 1 dk 47 sn), fark makineler arası oynamanın içinde kaldığı için uygulanmadı.

## 13.12: `create_app` bölündü (G-711)

08.12'de bölünmemişti (paralel işler aynı dosyaya dokunuyordu). 13.12 gecesi paralel iş yokken Yağız'ın sadeleştirme isteğiyle bölündü: strateji testi (`strategy_test_api.py`), göstergeler (`indicator_api.py`), şirket verileri (`company_api.py`), izleme listeleri ve çizimler (`chart_data_api.py`), mum yardımcıları ve sembol/zaman dilimi denetimi (`candles.py`, 8 modüldeki aynı 4 satır tek fonksiyonda). `create_app` 806 → ~370 satır; içinde veri erişimi (kilit, indirme, bellek) ve yolların kaydı kalır. Yollar ve cevaplar aynı. Eski adlar (`clean_candles`, `unix_seconds` …) `vela.web.app`'ten de alınabilir. Strateji testinin kod çalıştırıcısını testlerde değiştirmek için `vela.web.strategy_test_api.run_strategy_code` kullanılır.

## 13.12: Nedensellik ayrım tarihi ayarlanabilir, varsayılan stratejilerin final sınırı (G-740)

Yağız bulma döneminin 2024'e kadar uzamasını ve ayarlanabilmesini istedi. Varsayılan ayrım `config.HOLDOUT_START` (2024-11-29) seçildi, 2025-01-01 değil: iki araç aynı görülmemiş dönemi kullanır, 29.11–31.12.2024 arası biri için bulma, öbürü için final olmaz. Bedeli: doğrulama ~2 yıl (eskiden ~9 yıl); olay sayısı ~4,5 kat azalır, n < 30 olan zincir "belirsiz" kalır ve tek bir piyasa dönemi sonucu belirleyebilir. Ayar 2005-01-01 ile "bugün − 1 yıl" arasında. Kayıt satırı kendi ayrımını saklar (`split`); eski satırlar 2018 ayrımıyla ölçüldü ve öyle gösterilir, yeniden hesaplanmaz: 2018–2024 artık bulma verisidir, aynı zinciri yeniden ölçmek yeni bir denemedir ve FDR ailesine girer. Ayrımı sık değiştirip aynı zinciri denemek doğrulama dönemini tüketir (veri gözetleme). Gemini'nin bilgi kesimi yeni doğrulama dönemine daha az uzanır: öneri "kirlenmesi" azalır.

## 13.12: Zincirde son 6 yılın çerçevesi; etkenler bütün geçmişte ölçülür (G-750)

Yağız zincirlerin son haberlere fazla dayandığını söyledi. Çerçeve 6 yıl (isteği 5–6): faiz döngüsünün bir tam turunu (2021 indirim, 2023–24 artırım, 2025 indirim) ve 2022 enflasyon zirvesini kapsar. Etkenlerin **etkisi** ise sadece 6 yılda değil bütün geçmişte ölçülür: 6 yılda çoğu türün örneği 30'dan az (ör. TCMB kararları), yalnız son dönemle ölçmek çoğu türü ölçülemez bırakırdı. Ölçüm hisse görünümünün ölçümüdür (bütün türler tek BH ailesi, kayda tek satır); yeni istatistik yöntemi eklenmedi. Model çerçeveyi sadece görür, sayı yazmaz; "son yıllarda N kez" bilgisi adımın yanına motor tarafından yazılır.

## 13.12: Eski faiz kararları ayrı dosyada, sadece nedensellik tablosu okur (G-743)

Faiz dosyaları (`veri/faiz/<PARA>.csv`) nakit getirisini de belirler; geçmişe uzatmak eski backtest sonuçlarını değiştirirdi ve elle girilen satırlarla kaynak (BIS / FRED) ayrışabilirdi. Yağız'ın kararı: sadece nedensellik tablosunda uzat. Eski kararlar `veri/faiz/gecmis/` altında durur, yalnız ana dosyanın ilk gününden önceki satırları kullanılır. TRY'de 20.05.2010 öncesi politika faizi gecelik borçlanma faiziydi; o gün bir hafta repoya geçiş (6,50 → 7,00) seride artırım gibi görünür (bilinen sınır, README'de).

## 13.12: Aynı gün tepkisi ayrı ölçülür, zincir denemesi sayılmaz (G-745)

Zincir motorunda sonuç en erken olaydan sonraki günden ölçülür (ileriye bakmamak için); bu kural değişmedi. Habere aynı gün tepki veren hedeflerde (petrol ve savaş haberi) etki bu yüzden hiç görünmüyordu. Olay günü ayrı bir tabloda ölçülür ve "birlikte hareket" olarak adlandırılır: haber sayımı günün sonunda bilinir, fiyat gün içinde oluşur, hangisinin önce geldiği günlük veriden anlaşılmaz. Bu yüzden kayda girmez, "destekleniyor" hükmü vermez, ileri teste eklenemez. Düşünülen ama seçilmeyen: zincirde gecikme 0'a izin vermek (öngörü gibi okunurdu).

## 13.12: Haber başlıkları bir kez sınıflanır ve kayda yazılır (G-780)

- Karar: RSS başlıkları GitHub'da saatte bir okunur; görülmemiş başlık bir kez sınıflanır, önemliler kayda eklenir. Önemsiz başlık kayda yazılmaz, sadece 4 gün "görüldü" sayılır.
- Neden: aynı başlığı her soruda yeniden sınıflamak tutarsız ve kota harcar; geçmiş başlıklar ücretsiz kaynaklardan sonradan alınamaz, kayıt erken başlamalı. Başlık ve bağlantı saklanır, model ve istem sürümü satırda durur: model değişince satırlar yeniden sınıflanabilir. Haber metni saklanmaz (lisans).
- Sayfa okunmaz (G-478 teyidi yok): saatte onlarca sayfa açmak ücret duvarı ve engel riskini artırır; kayıt "sadece başlık"tır.
- 25 ek akış (`headlines.EXTRA_FEEDS`) sadece kayıtta okunur; canlı tarama 19 akışta kalır: 120 başlık sınırında çok yayın yapan yeni akışlar eski Türk ve resmi kaynakları sınır dışına iterdi. Canlı tarama kayda geçince (G-781) bütün kaynaklar ona gelir.
- Devlet medyası (TASS) adında belirtilir; Rusya için bağımsız (Meduza, Moscow Times) ve Ukrayna (Kyiv Independent) kaynaklarıyla dengelenir.

## 13.12: Haber arşivi aylık parquet + içerik listesi, sürüm dosyası olarak (G-783)

- Karar: arşiv aylık dosyalardır (satır ilk görüldüğü aya yazılır), içerik listesi dosya başına sha256 tutar; `veri-paketi` sürümünde barınır ve program onu fiyat paketiyle aynı kodla (`pack_sync`) indirir.
- Neden: tek CSV her çalışmada baştan yazılır ve her seferinde tamamı indirilir; aylık dosyada güncel indirme 0,5 MB'ın altında kalır ve eski aylar hiç değişmez. Dal yerine sürüm: ikili dosyanın her yeniden yazımı depo geçmişini kalıcı büyütür. Ayrı indirme kodu yazılmadı: aynı içerik listesi biçimi, aynı özet denetimi.
- CSV kaydı (`kayit/haber-olaylari` dalı) kaynak olarak kalır; arşiv ondan türetilir (aynı satırlar ikinci kez eklenmez), bu yüzden arşiv bozulursa kayıttan yeniden kurulabilir.

## 13.12: Olay kütüphanesi tek dosya; VIX ortam sütunu ve korku günü denetimi (G-785)

- Karar: geçmiş olaylar ve haber olayları gece tek dosyaya yazılır (`olay-kutuphanesi.parquet`, `veri-paketi` sürümü). Aylık bölünmedi: 27 yılın 9,5 bin olayı 158 KB; her gece tamamını indirmek haber arşivinin bir ayından küçük.
- Haber başlıkları olay olarak iş günü ve tür başına teke iner (başlık sayısı `headlines`): aynı olayın farklı kaynaklardaki başlıkları ayrı olay sayılırsa örnek sayısı şişer ve istatistik yanlış güvenli çıkar. Tabloda zaten olan olay (ör. faiz kararı) haberle ikinci kez eklenmez, teyit sayısı yazılır.
- VIX, olaya **neden olarak değil ortam olarak** yazılır: olay gününden önceki kapanış ve kendi son 5 yılına göre üçte birlik rejim. Sabit eşik (15 / 25) seçilmedi: bütün geçmişe bakarak seçilmiş eşik geleceğe bakmış olur. Aynı gün kapanışı yazılmadı: olayın kendi etkisini içerir.
- Korku günü denetimi (VIX sert yükselmiş, haber ve jeopolitik olay yok) kaçan haberi bulmak içindir; bir ilişki iddiası değildir ve deneme sayılmaz. Ölçüm: jeopolitik vekil ölçüler (GPR, GDELT) VIX sıçramalarıyla rastgele günden daha sık çakışmıyor (2015 sonrası %45'e karşı %49).

## 13.12: Haber kaydı iki katman: genel (hepsi) + önemli (G-786)

- Karar (Yağız): önce bütün başlıklar genel etiketle saklanır; önemli ve belirli konular sonra ayrıca ayrıntılı işlenir. Önceki karar (önemsiz başlık kayda yazılmaz, G-780) kalktı.
- Neden: önemsiz sayılan başlık sonradan önemli çıkabilir ve ücretsiz kaynaklardan geçmişe dönük alınamaz; saklanmayan başlık yeniden sınıflanamaz, doğruluk da ölçülemez (model neyi eledi görülmez).
- Önemli kayıt (`haber-olaylari.csv`) ayrı dosya olarak kaldı: programın güncel durumu ve olay kütüphanesi onu okuyor, biçimi değişmedi. Genel kayıt aylık CSV'dir (yılda tahmini 40–60 MB; tek dosya GitHub'ın 50 MB uyarı sınırına bir yılda dayanırdı).
- Özet sadece önemli başlıkta yazdırılır (cevap uzunluğu ve saklama boyutu); çağrı başına başlık 150'den 100'e indi (her başlığa satır dönen cevap çıktı sınırına takılmasın). Hiç geçerli satır içermeyen cevap hata sayılır: kesilmiş cevap yüzünden başlıklar "görüldü" olup kaybolmasın.

## 13.12: Başlık kaydında düşük düşünme düzeyi ve yüksek çıktı sınırı (G-788)

- Karar: başlık kaydı Gemini'den çıktı sınırını 32768, düşünme düzeyini `low` ister. Diğer kullanımlar (strateji fikri, zincir önerisi, canlı tarama) değişmedi.
- Neden: düşünme belirteçleri çıktı sınırına sayılır (Gemini belgesi; gerçek çalışmada ölçüldü: düşünme 5.865 + cevap 2.312 = 8.192, bitiş nedeni MAX_TOKENS). 100 başlığa satır dönen cevap ~6–7 bin belirteç tutar; varsayılan düşünmeyle 8192'ye sığmaz. Başlığı sabit türe çevirmek derin akıl yürütme istemez; düşük düzey süreyi de kısaltır.
- Güvence: cevap yine kesilirse grup ikiye bölünüp yeniden sorulur (her şeyi tek hatada durdurmamak için); bölünme sayısı özette `split` olarak görünür, sürekli > 0 ise çağrı başına başlık sayısı düşürülmelidir.

## 13.12: Haber olay türleri listesi (21 yeni tür); haberde bölge ayrı alan; eski satırlar kendiliğinden yeniden sınıflanır (G-791)

- Karar (Yağız, kartla onay): haber sınıflamasına 21 tür eklendi. Liste bugünkü 947 gerçek başlıktan çıkarıldı: önemli bulunan 245 başlığın 90'ı "diğer"e düşmüştü (Sırbistan'daki patlama, G20 zirvesi, ticaret anlaşmaları, bütçe ve vergi haberleri).
- Haberde tür bölgesizdir (`events.news_catalog()`); bölge kayıtta ayrı alandır. GDELT'in bölgeli türleri ve endeks sıçraması (`jeopolitik:risk`) vekil ölçüdür, habere sorulmaz: model aynı olayı kimi zaman bölgeli kimi zaman bölgesiz koda yazıyor, `risk`i de torba gibi kullanıyordu (G20 başlıklarının 9'u). Haber türünün bölgeyle GDELT geçmişine bağlanması ayrı iştir.
- Nadir türler (darbe, temerrüt, salgın) günlük haberden 30 örneğe yıllarca ulaşmaz: geçmişleri arşivlerden (UCDP, POLECAT, Wikipedia güncel olaylar) gelecek; o iş bu listenin istatistikte kullanılabilmesinin ön şartıdır.
- İstem ya da liste değişince eski satırlar elle değil, tarama sırasında kendiliğinden yeniden sınıflanır (son 45 gün, çalışma başına en çok 1000 satır = 10 model çağrısı). Neden: tek seferlik elle çalıştırma unutulur ve kayıt iki sürümlü kalır; sınır olmasa bir sürüm değişikliği bütün geçmişi (yılda ~190 bin satır) modele gönderirdi. 45 günden eski satırların yeniden sınıflanması ayrı karar ister.
- Tarihsiz kaynağın ilk listesi kayda girmez: yayın zamanı olmayan listede hangi başlığın yeni olduğu ancak izlemeye başladıktan sonra anlaşılır. Tarihli akışın tek tük tarihsiz başlığı bu kuralın dışındadır (komşuları gibi yenidir).
- Yeniden sınıflamada (kod incelemesi sonrası): modelin satır dönmediği başlık yeniden sorulmaz; eski türü bugünkü listede duruyorsa eski etiketi kalır, kalkmışsa türsüz yazılır (etiket sessizce silinmesin). Hata veren grup sonraki çalışmaya kalır, diğer gruplar sürer; art arda 2 grup hata verirse (kota, bağlantı) kalanı denenmez. Eski sürümlerin tarihsiz ilk listesi ancak genel kaydın tamamı yüklüyken (en çok iki ay dosyası) çıkarılır: kaynağın ilk görülmesi daha eski aylardaysa bilinemez.

## 13.12: Olay etkileri önceden hesaplanır; ham p saklanır, düzeltme okuyan tarafta (G-787)

- Karar: her olay türü × her fiyat serisi ölçümü ayda bir GitHub'da (gizli vela-veri) hesaplanıp `veri-paketi` sürümüne yazılır. Gecelik ya da haftalık değil aylık: tam tablo GitHub makinesinde 30 dk sürdü (13.12 ölçümü: 1.314 seri × 78 tür = 1.125.467 satır), gizli depoda Actions ayda 2000 dakikayla sınırlı ve diğer işler bu sınıra yakın (haftalık ≈ 130 dk/ay, aylık 30 dk/ay); oranlar 10-20 yıllık geçmişten gelir, bir ayda az değişir. Gerekirse elle çalıştırılır.
- Tabloda `p_raw` (ham) durur, şans düzeltmesi (Benjamini–Hochberg) yapılmaz: düzeltme sorulan soruya göre kurulur (tek hissenin bütün türleri, tek türün bütün serileri…). Tablonun tamamından "en iyi" satırları seçen için doğru aile bütün tablodur; bu sayı içerik listesinde `clear` olarak yazılır.
- Taban oran ve taban ortanca ayrı dosyada: yalnızca (hedef, pencere) çiftine bağlıdır, her satırda yinelenmez.
- Sayılar programın tek hedef için hesapladığıyla aynı fonksiyondan gelir (`analog.event_effect`, `permutations=0`): iki ayrı hesap yolu yok. Pakette 5.000 karıştırmalı deneme yok (analitik p); kesin sonuç için hisse görünümü ya da zincir testi yine yerinde çalışır.

## 13.12: Ticaret gerilimi olayın yerine değil iki tarafına göre sayılır; gümrük vergisi ayrılamaz (G-747)

GDELT serileri olayın geçtiği ülkeye göre sayılıyordu; ABD–Çin gerilimi iki başkentte de geçer, bu yüzden ticaret sınıfları olayın iki tarafının ülkesine göre (`Actor1CountryCode` / `Actor2CountryCode`) sayılır. CAMEO'da gümrük vergisinin ayrı kodu yoktur (163 "yaptırım uygulama", 1312 "yaptırımla tehdit" içinde kalır): seri "ekonomik baskı" olarak adlandırıldı, "gümrük" değil. Vergiyi ayırmak GDELT'in tema dosyalarını (GKG, 2015'ten bugüne terabaytlarca) gerektirir; yapılmadı. Tablonun içerik sürümü (`workspace.SCHEMA`) her yeni seri grubunda artırılır: yerel tablo kendiliğinden yeniden kurulur.

## 13.12: Aynı olayın başlıkları gömme modeliyle değil, sınıflama çağrısındaki olay anahtarıyla bağlanır (G-792)

- Yağız önce çok dilli gömme (sentence-transformers) ile kümelemeyi onaylamıştı. GitHub makinesinde 987 gerçek başlıkta ölçüldü (iki model: paraphrase-multilingual-MiniLM-L12-v2 ve mpnet-base-v2): aynı olayın başlıkları arasındaki benzerlik (ortanca 0,47) ile farklı olayların en yakın başlıkları arasındaki benzerlik (ortanca 0,51) ayrışmıyor. Güvenli eşikte (0,65-0,70) Sırbistan patlamasının 43 başlığı 13-19 gruba bölündü; eşik 0,55'e inince ilgisiz 300-650 başlık zincirlenip tek gruba girdi. Ek maliyet: kurulum 16 sn + 1.000 başlıkta 18 sn (tarama başına).
- Karar: model sınıflama çağrısında her başlığa kısa bir olay anahtarı da yazar; istemde son günlerin açık olayları listelenir. Aynı ölçümde 43 başlığın 41'i tek olaya girdi (kalan 2'si gerçekten ayrı konu), bakılan gruplarda yanlış üye yoktu. Ek çağrı ve ek kurulum yok (gizli depoda Actions dakikası sınıra yakın).
- Olay kimliği `YYYYAAGG-anahtar` (olayı açan başlığın haber günü; olayın ilk günü üyelerinden okunur). Başlık bir olaya ancak haber günü olayın günlerine en çok 3 gün (`EVENT_DAYS`) uzaksa ve olay 7 günü (`EVENT_LIFE`) aşmayacaksa katılır; yoksa aynı anahtar yeni olay açar. Kural çalışma anına göre değil başlığın kendi gününe göre işler (kod incelemesi: yeniden sınıflama haftalar öncesinin satırlarını tek çalışmada sorar, aynı anahtar iki ayrı olayı bağlamasın). Neden: model süren hikâyeleri (her gün yeni saldırı, yeni hükümetin ilk işleri) tek anahtar altında toplayabiliyor; ömür sınırı böyle bir anahtarın haftalarca büyümesini keser. Sınırlar ölçümle değil yargıyla seçildi; kayıt biriktikçe gözden geçirilmeli.
- Olay kütüphanesi kimlikli başlıkları olayın ilk gününe ve çoğunluk türüne yazar: olay çalışmasında sayılan şey ilk haber günüdür, ardıl başlıklar yeni olay değildir.
- Bilinen sınır: önem ve tür hâlâ başlık düzeyinde ve çalışmadan çalışmaya oynuyor (aynı 1.000 başlıkta "afet" önemli sayısı 30 → 52, "enerji" 23 → 14). Olay düzeyinde önem (herhangi bir üyesi önemliyse olay önemli) okuyan tarafta kurulabilir.

## 13.12: Haber taramasını da veri tetikleyicisi başlatır (G-796)

- G-795'te tarama tetikleyiciye eklenmemişti (çift çalışma dakika harcar diye; işin kendi yedek zamanlaması vardı). Ölçüm: GitHub zamanlayıcısı işi ilk 5,5 saatte hiç başlatmadı, yani tarama fiilen çalışmıyordu.
- Karar: tetikleyici taramayı son başlangıcından 230 dk sonra başlatır (`sirket-bildirimleri.yml` ile aynı kural). Yedek zamanlama satırındaki "son kayıt 3 saatten yeniyse hemen bit" kontrolü kaldırıldı: erken biten çalışma da tetikleyicinin gözünde "son başlangıç"tır ve gerçek taramayı 230 dk geciktirirdi.
- vela-veri'deki işte tek zamanlama satırı kaldı (günde iki kez, tetikleyici durursa diye). Başlarsa normal taramadır; ek maliyet en çok günde 2 kısa çalışma.

## 13.12: UCDP can kaybı serisi sadece olay kütüphanesinde; seri sonu, seyrek seri ve alt sınır kuralları (G-797)

- UCDP sayıları olay gününe hizalıdır ama o gün bilinmez (aday dosya ~1 ay, kesin dosya 1 yıla kadar geç; sonradan düzeltilir). Karar: seri sadece olay kütüphanesinde kullanılır ("o gün ne oldu, sonrasında fiyatlar ne yaptı"). Zincir aramasında neden adayı değildir (`propose` listelerine eklenmedi) ve "olay günü birlikte hareket" ölçümüne girmez (`sameday.ARCHIVE_PREFIX`): o ölçüm günün haber serileri içindir.
- Gün = olayın olabileceği son gün (`date_end`); haftadan belirsiz tarihli özet kayıtlar alınmaz. Bedeli ölçüldü: kayıtların %3,5'i ama can kaybının %37,2'si günlük seride yok. Alternatif (belirsiz kaydı dönemine eşit yaymak) uydurma günlük değer üretirdi.
- Seri, bir olayın başladığı son günde biter. Neden: ilk gerçek dosyada aylık aday dosyadan taşan 6 olay seriyi 5 neredeyse boş günle uzatmıştı (normal gün ~60 olay); boş günler "sakin dönem" gibi okunurdu.
- Hafta sonu günleri pazartesi satırına toplam değil günlük ortalama olarak girer. Toplam pazartesiyi üç günlük sayıyla şişirir, sıçramaları pazartesiye yığardı; ortalamanın bedeli pazartesilerin daha az seçilmesi (234 olayın 30'u).
- Türkiye serisi tabloya girmez (`ucdp.SPARSE`), GDELT'teki seyrek seri kuralıyla aynı gerekçe: günde 0,25 olay, günlerin %81'i sıfır; uç dilim kuralının seçtiği 189 günün 118'inde can kaybı 10'dan azdı.
- Olay için günlük can kaybı en az 10 olmalı (`ucdp.MIN_DEATHS`). Sayı ölçümden değil yargıdan geliyor: sakin dönemde "son bir yılın en uç %2'si" birkaç can kayıplı günleri de seçiyor (Rusya–Ukrayna 263 olayın 106'sı: 58'i 2014 öncesinde, 48'i 2016 – 2022 başı arasındaki durgun cephe döneminde). 10, bu günleri eler ve bilinen büyük günlere dokunmaz (Orta Doğu'da 257 olaydan 15'i düşer, dünyada hiçbiri).

## 13.12: Wikipedia güncel olayları bir kez sınıflanıp saklanır; önem işareti tek başına süzgeç değildir (G-798)

- Kaynak: İngilizce Wikipedia'nın günlük "Güncel olaylar" sayfaları (gönüllülerin elle derlediği liste). Ölçüm: 2002'den bugüne 8.967 sayfa, 121.020 madde; sayfadaki konu başlıkları (silahlı çatışma, afet, ekonomi…) ancak 2010'dan sonra var (26.030 madde başlıksız) ve adları yıllar içinde değişiyor. Bu yüzden başlıkla değil, haber kaydıyla aynı türlere model sınıflamasıyla bağlanır: iki kaynak aynı tür kodlarını taşır, geçmiş ve bugün birleştirilebilir.
- Her madde bir kez sınıflanır ve **hepsi** saklanır (tür, bölge, önemli mi; cümle, konu başlıkları, makale adları, kaynak adları). Olay kuralları kaydın üstünde kurulur ve yeniden sınıflamadan değiştirilebilir. İstem yalındır: özet istenmez (cümle zaten özettir), olay anahtarı istenmez (sayfanın konu başlıkları aynı hikâyenin maddelerini bağlar); çıktı madde başına yaklaşık 32 token.
- **Önem işareti geriye bakarak verilir:** model olayın sonrasını bilir, eski bir olayı "önemli" sayması sonraki fiyat hareketiyle ilişkili olabilir. İstem "sadece cümlede yazanı kullan" der ama bu sızıntıyı ölçmenin yolu yok. Bu yüzden olay çalışmasında `important` tek başına süzgeç olmaz; tür ve bölge olayın ne olduğunu söyler, sonrasından etkilenmez. Örnekte (62 gün, 885 madde) işaret ilk istemde %42, sıkılaştırılmış istemde %22 çıktı; tür doğruluğu elle okunan 60 satırda yaklaşık %90 (yanlışlar: "olağanüstü hâlin kalkması" darbe, "siber saldırı" kaza sayıldı). İşaret çalışmadan çalışmaya da oynuyor: aynı 276 madde (25.11–11.12.2026) üç ayrı çalışmada 56, 64 ve 44 önemli aldı.
- Kod incelemesi sonrası: cevabında maddelerin %10'undan fazlası etiketsiz kalan çağrı hatalı sayılır ve günleri yeniden sorulur (kesilmiş cevap kalıcı boş satır bırakmasın); tek tük atlanan madde türsüz yazılır (bütün grubu yeniden sormak pahalı). Okuyan taraf özeti tutmayan dosyayı reddeder, yazan taraf listeden ileride kalmış okunabilir yıl dosyasını esas alıp listeyi ondan onarır: yazma ya da yükleme yarıda kesilirse kayıt kilitlenmez ve parası ödenmiş satırlar yeniden sorulmaz.
- Başlangıç 2005: hizalı tablo ve fiyat geçmişinin çoğu 2005'te başlar; 2002–2004 sayfaları seyrek ve biçimi dağınık. Son 2 günün sayfası hâlâ düzenlendiği için beklenir.
- Kayıt gizli depoda (`veri-paketi` sürümü) durur. Metin CC BY-SA 4.0'dır: programda gösterilirse "Wikipedia katkıcıları" ve günün sayfasının bağlantısı yazılır, türetilen metin aynı lisansla paylaşılır. Tür ve bölge etiketleri bizim üretimimizdir. Liste dosyasının adı bilerek `-icerik.json` ile bitmez: program bu kaydı henüz okumuyor, kendiliğinden indirmesin.
- Maliyet (13.12 ölçümü, gemini-3.8-flash, 100 madde başına ≈ 26,7 bin karakter istem ve ≈ 3.150 token çıktı, çağrı ≈ 15 sn): 2005'ten bugüne ≈ 1.160 çağrı ≈ 20 $, 2015'ten ≈ 670 çağrı ≈ 11 $ (liste fiyatı üçüncü taraf sayfalardan; anahtarın ücretli olup olmadığı doğrulanmadı). Sonrası haftada 1–2 çağrı. Kapsam kararı Yağız'ındır.

## 18.12: Model kullanılamıyorken başlıklar bekletilir; geçici hatada eski kural sürer (G-800)

- Olay: Gemini projesinin aylık harcama sınırı 16.12'de doldu. Tarama 2,5 gün boyunca her çalışmada hata verdi ve "model hata verirse hiçbir şey yazılmaz, sonraki çalışma akıştan yeniden dener" kuralı yüzünden o sürede akıştan düşen başlıklar kayboldu. Kural geçici hatalar için doğru (4 saat sonra başlık hâlâ akıştadır), günlerce süren durum için yanlış.
- Karar: iki hata türü ayrılır. **Model kullanılamıyor ya da ona ulaşılamıyor** (`QuotaExhausted`: harcama sınırı, biten kota, kalmayan model; `Unreachable`: art arda 8 denemede cevap yok): yeni başlıklar genel kayda bekleyen olarak yazılır ve model dönünce sınıflanır. **Tek isteğe özgü hata** (kesilmiş ya da okunamayan cevap, engellenen istem, reddedilen istek): eski kural, hiçbir şey yazılmaz ve sonraki çalışma akıştan yeniden dener.
- Neden bütün `ModelError`'lar değil (kod incelemesi): engellenen bir istem de `ModelError` verir. "Model yok" sayılsaydı o grup her çalışmada kalan grupları da durdurur, arkasındaki bekleyenler hiç sınıflanmazdı. Geçersiz anahtar bu yüzden eski kuralda kalır (iş kırmızı olur; anahtar ancak elle değişir).
- Tarama son üç ay dosyasını yükler ve arşivde yeniden kurar (`RECENT_FILES`; önce iki): 45 günlük pencere üç takvim ayına yayılabilir (28.11'de bekleyen başlık 02.01'de üçüncü dosyadadır).
- Bekleyenler için ayrı dosya ya da kuyruk yok: istem sürümü `0` olan genel kayıt satırıdır ve eski sürümleri yeniden sınıflayan yol onları da işler (çalışma başına en çok 1.000 satır, son 45 gün). Model çağrısı sayısı değişmez, sadece gecikir. Bekleyen satır türsüz ve önemsizdir; önemli kayda sınıflanınca girer.
- İş, başlıklar saklansa da kırmızı biter: sorun (sınır, kota) görünür kalmalı. Program özeti geçerli sayar (`error` değil `model_error`).
- Harcama sınırı cevabı kelimeyle tanınır ("spending cap", "spend cap"): cevapta ayrıntı alanı ya da ayrı bir durum kodu yok (18.12 gerçek cevap). Google metni değiştirirse istemci eski davranışa düşer (8 deneme, yaklaşık 10 dk bekleme, `Unreachable`); başlıklar yine bekletilir, sadece çalışma uzar.

## 13.12: Yerel (gömme tabanlı) başlık sınıflayıcı şimdilik kullanılmaz; ölçüm

- Yağız "yerel sınıflayıcı, zor başlıklar için Gemini" fikrini ölçmek koşuluyla onaylamıştı. Ölçüm (13.12, gizli depoda, model çağrısı yok): Gemini'nin etiketlediği 1.146 başlık, çok dilli gömme + lojistik regresyon, 5 katlı çapraz doğrulama. Gemini etiketiyle uyum: tür %68 (MiniLM, 28 sn), %71 (mpnet, 102 sn), %74 (e5-large, 369 sn); bölge %75–85; önem %78–81. Taban oranlar: tür %35, önem %66, bölge %28. mpnet, güveni 0,9 ve üstü olan başlıkların %41'inde %93 uyum verdi.
- Karar: kullanılmaz, bütün başlıklar Gemini'de kalır. Gerekçe: uyum %68–74 iken Gemini'nin kendi tür doğruluğu elle okumada yaklaşık %90; yerel model olay anahtarı ve özet üretemez (aynı olayı birleştirme buna dayanıyor); tasarruf küçük (tarama yılda yaklaşık 1.900 çağrı), gömme ise taramaya 0,5–1 Actions dakikası ekler.
- Yeniden ölçme koşulu: eğitim verisi 50–100 kat büyüyünce (Wikipedia kaydı doldurulunca ≈ 67–116 bin etiketli cümle, ya da başlık kaydı 10 bin satırı geçince).

## 18.12: POLECAT'ten sadece gürültüden ayrışan altı seri kütüphaneye girer; sadece İngilizce, pay ölçüsü (G-801)

- Lisans ve tazelik (13.12): ICEWS (1995–2023) "ticari amaçla kullanılamaz" şartı taşıyor, alınmadı. POLECAT CC0 ama son sürümü 2024-08-16 ve veri 2024-06-29'da bitiyor. Öneri "ekleme" idi; Yağız "yine de ekle (2018–2024)" dedi. Değeri: GDELT'ten bağımsız (başka haber kaynağı, başka kodlayıcı) ikinci ölçü.
- Sadece İngilizce olaylar sayılır. Öteki diller 2020-04-13'te bir günde başlıyor (503.717 olay); sayılsaydı o gün Rusya–Ukrayna ve Latin Amerika payları basamak yapar, "kendi son bir yılına göre sıçrama" kuralı bir yıl boyunca sahte olay üretirdi.
- Ölçü binde paydır (sınıf ve kapsamdaki olay / bütün İngilizce olaylar), hafta sonu pazartesiyle birlikte hesaplanır. Olay toplamı 300'den az olan iş günü satırı boştur (1.695 satırın 38'i). 100 sınırı denendi: 110 olaylı bir günde 2 olay "sıçrama" çıkıyordu.
- **Hangi seriler:** olay kuralı her seriden yılda yaklaşık 5 gün seçer; seride gerçek sıçrama yoksa seçilen günler örnekleme oynamasıdır (günde 770 olayda sınıf başına birkaç olay). Her sıçrama günü için artışın örnekleme hatasına oranı hesaplandı (binom; payın son bir yıllık ortalaması, iki günün olay toplamı). Kural: seri günde en az 2 olay taşımalı (GDELT'teki seyrek seri kuralı) ve sıçrama günlerinin en az 30'u (yeterli örnek sınırı) hatanın 3 katını geçmeli. Geçenler: çatışma dünya 36/37, Orta Doğu 39/40, Rusya–Ukrayna 32/35; protesto dünya 35/36, Orta Doğu 39/40; baskı Rusya–Ukrayna 32/34. Geçemeyenler: tehdit dünya 27/34 ve Orta Doğu 26/40, yaptırım dünya 11/32, baskı dünya 16/38 ve Orta Doğu 16/35, seferberlik dünya 16/39; kalan 12 seri seyrek.
- Bağımsız doğrulama aynı ayrımı veriyor: POLECAT sıçrama gününün ±1 iş günü içinde GDELT'in aynı serisinin de sıçraması (rastlantı beklentisi %7–8): çatışma Orta Doğu %56, Rusya–Ukrayna %40, dünya %34; protesto Orta Doğu %32, dünya %32; ama yaptırım dünya %7 ve tehdit dünya %9. **Yan bulgu:** kütüphanedeki GDELT "yaptırım (dünya)" türünün sıçrama günleri bağımsız kodlayıcıda görünmüyor (günlük pay korelasyonu 0,16); bu tür zayıf bir vekil olarak okunmalı.
- İlk tasarım "sadece GDELT'te olmayan sınıflar (baskı, seferberlik)" idi; ölçüm bu serilerin çoğunun gürültü düzeyinde olduğunu gösterdi ve tasarım değişti. GDELT ile aynı adlı türler ayrı tür olarak durur ("… (POLECAT)"): birleştirmek iki kaynağın farklı dönemlerini (2015–bugün ve 2018–2024) karıştırırdı.
- Seriler olay günü birlikte hareket ölçümüne ve zincir aramasının neden listesine girmez: kayıt donmuş, bugünün haberini ölçemez. Sadece geçmiş örnek verir.

## 18.12: Haber arşivine ayrı yedek kopya yerine küçülme koruması; kesintide geri okuma ve boşluk kaydı (G-802)

- **Karar:** (1) Arşivin GitHub dışında ya da başka depoda ikinci kopyası şimdilik yapılmaz; bunun yerine arşiv ayı, içerik listesindeki satır sayısından fazla küçülecekse yazılmaz ve iş kırmızı biter. (2) Önceki tamamlanan taramadan beri 24 saatten uzun süre geçtiyse tarama "kesinti + 24 saat" geriye okur (en çok 14 gün). (3) 12 saati aşan her ara boşluk kaydına yazılır; 15.12 23:01 – 18.12 12:23 kesintisi elle eklendi. (4) Kaynak durumu dört kuralla işaretlenir: 24 saat kesintisiz okunamayan `hata`, son 30 okumanın en az üçte biri hatalı olan `aksak`, sınırından uzun süredir yeni başlık vermeyen `sessiz` (basın 7 gün, resmi kurum kendi sınırı), dolu listesi iki tarama arasında tümüyle yenilenen `tasma`.
- **Neden yedek yok:** Kaydın kaynağı gizli deponun `kayit/haber-olaylari` dalıdır ve her tarama geri alınabilir bir kayıttır (commit); sürümdeki arşiv bu daldan yeniden kurulur; program arşivi veri paketiyle indirdiği için üçüncü kopya Yağız'ın bilgisayarındadır. `vela-yedek` herkese açık olduğu için gizli veriyi tutamaz; başka depoya yazmak Yağız'dan yeni bir anahtar ister. Geçmişi olmayan tek yer sürüm dosyasıdır (üzerine yazılır): kırpılmış bir kayıt dosyası arşivi sessizce küçültebilirdi, koruma tam bunu durdurur. Dal geçmişi ancak küçülme fark edilirse işe yarar; fark edilmeyi kırmızı iş sağlar.
- **Neden geri okuma:** 18.12 12:23 taraması 61 saatlik kesintiden sonra sabit 48 saatlik pencereyle okudu; akışta hâlâ duran ama 48 saatten eski başlıklar atıldı. Geniş pencerede görülenler dosyası (4 gün) yetmediği için yüklenen genel kayıttaki başlıklar da görülmüş sayılır.
- **Neden bu eşikler:** 13–15.12'de altı akış birer kez düştü (tek hata gürültü); Middle East Eye 21 taramanın 13'ünde düştü ama arada okunduğu için "24 saat kesintisiz" kuralına hiç girmedi, bu yüzden ayrı `aksak` kuralı var. Basın akışlarının hepsi 21 günlük varsayılan sessizlik sınırını taşıyordu; günlük yayın yapan sitede 7 gün yeter (haftalık The Economist yanlış alarm vermesin diye 3 değil 7).
- **Bilinen sınır:** Geri okuma akışta kalan başlığı getirir; listeden düşen geri gelmez (kalabalık akışlar 20–50 başlık tutar). Boşluk kaydındaki dönemlerde olay sayıları eksiktir; istatistik bu günleri ayırmalıdır (G-804). Wikipedia kaydı sadece sürümde duracağı ve yeniden kurması ücretli olduğu için doldurma sırasında ikinci kopyası alınacak.

## 18.12: Strateji atölyesi adaylarıyla ölçülür; yapay zekâ denemesi ucuzlar (G-807 … G-811)

Yağız'ın isteği (18.12): beş iş açık görevlerin önünde, bu sırayla, her biri ayrı öneri: 1) kayıtlı stratejiyi sanal portföyde takibe al, 2) deneme maliyetini ölç, 3) yapay zekâsız şablon taraması, 4) formda kaynak seçimi, 5) istek sayısını azalt. Bu iş bitene kadar yeni veri kaynağı ya da yeni ekran önerilmez.

- Neden: projenin amacı tek bir strateji bulmak değil, strateji üreten bir atölye kurmak. Atölyenin işe yarayıp yaramadığı ancak ürettiği adaylarla ölçülür: final testini ve ileri testi geçen aday var mı? Bulut oturumu Yağız'ın bilgisayarındaki araştırma kayıtlarını göremez; "şimdiye kadar ikisini de geçen aday yok" okuması bu yüzden doğrulanmadı. İleri test ancak takip başlarsa birikir; bu yüzden takip (G-807) önce.
- Maliyet: Yağız'ın gözlemi deneme başına ≈ 40 sent. Bu tahmin; gerçek sayı G-808'in belirteç ölçümüyle çıkar ve G-811'in etkisi onunla ölçülür.
- G-807 kuralları: takip mevcut kağıt işlem kaydına girer (`forward/paper.py`, `POST /api/paper`); eski İleri test ekranı geri gelmez. Liste varsayılan olarak stratejinin keşif listesidir, "Takip listesi"nden başka liste seçilebilir. Aynı strateji (kayıtlı dosya) aynı listede açık takipteyken ikinci kez alınamaz (409); durdurulan takip yerine yenisi açılabilir. Özetteki al-tut aynı kayıtlı günler üzerinden, maliyetsiz hesaplanır; "Durdur" takibi kapatır, kayıtlı günler silinmez.

Bilinen sınırlar:
- Şablon taraması yeni fikir üretmez; bilinen stratejilerin parametre varyasyonlarını üretir.
- Her aday deneme sayıldığı için çok aday denendikçe şans düzeltmesi (deflated Sharpe) sertleşir.
- 1–3 aylık ileri test kısa bir süredir: iyi sonuç kanıt sayılmaz, kötü sonuç erken bir uyarıdır.
- G-808 ölçüm kuralları: cevap gelen her istek sayılır (429 gibi cevapsız denemeler ücretlendirilmez, sayılmaz). Maliyet = girdi × girdi fiyatı + (çıktı + düşünme) × çıktı fiyatı. Fiyatlar tek tabloda (`research/cost.py`, kaynak ve tarih yorumda); gemini-3.7-flash ve gemini-3.5-flash 18.12'de okunan fiyat sayfasında yoktu: ücretli anahtarla kullanılırlarsa toplam "bilinmiyor" görünür. Ücretsiz anahtarla (GEMINI_API_KEY) yapılan istek Yağız'ın kuralıyla 0 sayılır; o anahtarın Google projesinde faturalandırma açıksa gerçek maliyet bundan yüksek olabilir (haber taramasındaki aynı adlı anahtar faturalı çıkmıştı, 18.12).
- G-809 değer seçimi: Yağız'ın isteğinde "alt sınır, varsayılan ve üst sınır arasından en çok 3 değer". Sınırların kendisi yerine alt sınır–varsayılan ortası, varsayılan ve varsayılan–üst sınır ortası seçildi. Neden: sınırlar formdaki güvenlik sınırlarıdır (2 günlük ortalama, RSI eşiği 1 ya da 99); bunlar anlamsız strateji verir ama yine deneme sayılır ve şans düzeltmesini boşuna sertleştirir. Şablon sayısı 13'tür (istekte 14 yazıyordu). Toplam geçerli varyasyon 13 şablonda yüzlerce; sıra şablonlar arasında dönüşümlü olduğu için 40 adaylık bütçe bütün şablonlara yayılır. Oturumun kaynağı `research_sessions.source`'ta ("gemini"/"sablon"); deneme kaydı (geliştirme ve final) "sablon" kaynağıyla yazılır, deflated Sharpe hesabı yine bütün araştırma adaylarıyla yapılır. Aynı evrende (aynı semboller) önceki şablon oturumlarında denenen kodlar yeniden denenmez: aynı sonuç gelir, sadece deneme sayısı artar; liste bitince oturum "denenmemiş şablon varyasyonu kalmadı" der.
- G-811: istek başına 10 aday ve düşünme "low" istek sayısını yarıya indirir (40 aday: 8 → en çok 4) ama iki risk taşır: model çok aday yazarken birbirine benzer ya da hatalı kod verebilir; düşünme düzeyi düşük olunca kod kalitesi düşebilir. Bu yüzden ayar 5–10 arasında açık bırakıldı ve hatalı aday oranı durum satırında gösteriliyor; varsayılanın 10 kalıp kalmayacağı G-812'deki gerçek ölçümle kararlaştırılır. Kesik cevapta ikiye bölünen gruplar aynı geçmişi görür; iki yarı benzer fikir yazabilir (bilinen sınır).

## 19.12: Haber sınıflaması doldurmadan önce son hâline gelir; tarama ayrı Google projesinin anahtarı ve harcama defteriyle çalışır (G-813)

Yağız'ın planı (18.12): önce sınıflama ve harcama düzeltilir (G-813 … G-819), sonra Wikipedia kaydı 2005'ten doldurulur, sonra mevcut haber görevleri (G-799, G-804, G-803, G-782); G-820 bağımsızdır. Her madde ayrı öneri.

- Neden bu sıra: istem değişince eski satırlar yeniden sınıflanır. Doldurma önce yapılırsa 2005'ten bugüne bütün kayıt ikinci kez ücretlenir. Gemini harcaması da düşmeli: 16.12'de proje aylık harcama sınırına takıldı ve tarama 2,5 gün başlık saklamadı.
- Ayrı proje: haber taraması ve Wikipedia kaydı gizli depoda yeni bir gizli anahtar adı okur (`GEMINI_HABER_API_KEY`); eski `GEMINI_API_KEY` orada artık okunmaz. Aynı adın değerini değiştirmek yerine yeni ad seçildi: hangi projenin anahtarının takılı olduğu adından anlaşılır ve eski projenin sınırı yükseltilse bile tarama oradan harcamaz. Strateji fikirleri programdaki `anahtarlar.env`'i okur, değişmedi.
- Anahtar yokken tarama durmaz: akışlar okunur, başlıklar bekleyen olarak saklanır (G-800 yolu), iş kırmızı biter. Eskiden anahtar yoksa hiçbir şey okunmuyordu; yeni anahtar eklenene kadar geçen günlerin başlıkları akıştan düşüp kaybolurdu. Yeni anahtar, sınıflama son hâline gelmeden eklenmemeli: eklenirse bekleyenler eski istemle sınıflanır ve istem değişince yeniden ücretlenir.
- Harcama defteri (`research/spend.py`): çalışma × model satırı (istek, girdi, çıktı, düşünme, tahmini USD). Maliyet G-808'in fiyat tablosundan, ama anahtarın adı ne olursa olsun ücretli sayılarak hesaplanır (istemci `GEMINI_API_KEY` adını "ücretsiz" sayıyor; taramanın anahtarı faturalı). İki defter var ve her iş yalnız kendininkine yazar (haber: kayıt dalı; Wikipedia: sürüm), ötekini okur: iki iş aynı dosyaya yazsaydı itme yarışı olurdu.
- %80 kuralının okunuşu: tahmin sınırın %80'ine ulaşınca iş kırmızı biter ve özete uyarı yazar, ama istek göndermeyi bırakmaz. İstekleri durduran Google'ın kendi sınırıdır (%100'de; başlıklar bekler). %80'de durdurmak sınırı fiilen %80'e indirirdi. Uyarı o aydaki her çalışmada sürer.
- Sınır tutarı depo değişkeninden okunur (`GEMINI_AYLIK_SINIR_USD`); Google'daki sınırla aynı tutmak Yağız'dadır. Değişken yoksa defter tutulur, uyarı çıkmaz. Ay UTC takvim ayıdır.
- Fiyatı tabloda olmayan model sıfır sayılmaz: uyarı çıkar (tahmin eksik). Defter belirteçleri sakladığı için fiyat eklenince eski satırlar da fiyatlanır.

Bilinen sınırlar (Yağız'ın listesi, planın bütünü için):
- Kaynak sayısı kuralı (G-819) çok yayın yapan bölgeleri (Türkiye, ABD) kayırabilir; bölgeye göre ayrı eşik gerekebilir.
- Test seti (G-817) Claude etiketli olduğu için kusursuz değildir, ama sürümleri karşılaştırmak için yeterlidir.
- Anahtar kelime filtresi (G-816) beklenmedik bir olayı kaçırabilir; bu yüzden elenenler silinmez, işaretlenir.
- Batch ve Flex fiyatları (G-814, G-815) Google'ın 2026 belgelerinden alınır; değişirse fiyat tablosu güncellenmelidir.
- Maliyet rakamları tahmindir; gerçek sayıyı çalışma özetlerindeki belirteç sayıları gösterir. Cevapsız denemeler sayılmaz; kesin tutar Google'ın faturasındadır.

## 19.12: Haber taraması Flex katmanında çalışır; reddedilen istek tam fiyata düşmez, taramanın model süresi sınırlıdır (G-814)

Yağız'ın kuralı (18.12): 4 saatlik tarama Flex katmanında çalışsın (yarı fiyat); Flex reddederse tam fiyata düşülmesin, başlıklar G-800'deki gibi beklesin.

- Belgeden doğrulananlar (ai.google.dev/gemini-api/docs/flex-inference, sayfanın 13.10.2026 tarihli kopyası): istek gövdesinde üst düzey `service_tier: "flex"`; Standart fiyatın yarısı; hedef gecikme 1–15 dakika, garanti yok; kapasite yoksa 503 ya da 429 döner ve sunucu isteği Standart'a kendisi düşürmez; sunucu bekleme süresi `X-Server-Timeout` başlığıyla verilir. Destekleyen modeller arasında `gemini-3.8-flash` ve `gemini-3-flash-preview` var; `gemini-3.7-flash` ve `gemini-3.5-flash` listede yok. Flex'te bu yüzden sadece ilk ikisi denenir (ikisinin de fiyatı tabloda).
- Tam fiyata düşmeme: Flex isteği reddedilirse 10 ve 20 saniye arayla en çok 3 kez yine Flex ile denenir, sonra durulur. Süresinde gelmeyen cevap (zaman aşımı, 504) ikinci kez sorulmaz. Katmanı reddeden model atlanır, katmansız istek hiç gönderilmez. Durunca kalan başlıklar bekleyen olarak yazılır, neden özete girer, iş kırmızı biter (G-800 ile aynı; sorun görünür kalsın).
- Model süresi sınırı (benim eklemem, Yağız'ın planında yok): Flex cevabı dakikalar sürebilir, gizli deponun ise ayda 2.000 Actions dakikası var. 14–19.12 çalışmalarından ölçülen: öteki işler ayda ≈ 750–800 dakika kullanıyor; tarama ayda ≈ 180 kez çalışıyor ve model hariç ≈ 65 saniye sürüyor (dakikalar yukarı yuvarlanarak faturalanır). Bir taramada modele 3 dakika ayrılırsa tarama en kötü durumda 5 faturalı dakika tutar: 180 × 5 = 900, toplam ≈ 1.700 ile sınırın altında kalır. 5 dakika ayrılsaydı en kötü durum 180 × 7 = 1.260, toplam ≈ 2.060 ile sınırı aşardı. Süre dolunca kalan başlıklar bekler; sonraki tarama onları da dener. Süre `--butce` ile, gizli depoda `HABER_MODEL_DAKIKA` değişkeniyle değişir.
- Bilinmeyen: Flex'in bu istekteki gerçek gecikmesi. Yeni anahtar eklenmeden ölçülemez. Ölçüm için özet ve tarama günlüğü katmanı ve modelde geçen saniyeyi taşır. Flex sık sık 3 dakikaya sığmazsa seçenekler: bekleyenleri Batch ile sınıflamak (G-815 zaten bunu yapacak), taramayı 6 saatte bire indirmek ya da gizli depoda `HABER_KATMAN` değişkenini `standart` yapıp tam fiyata dönmek (kod değişmeden).
- İstekler sırayla gider, aynı anda değil: aynı olayı birleştiren anahtar (G-792) önceki grubun açtığı olayları sonraki grubun isteminde gösterir; eşzamanlı istek bunu bozardı.
- Fiyat çarpanı `research/cost.py`'de (`TIERS`: standart 1, flex 0,5); harcama defteri satırı katmanını taşır ve maliyet çarpanla hesaplanır. Strateji fikirlerinin istekleri katman alanı taşımaz, değişmedi.

## 19.12: Wikipedia doldurması Batch API ile yapılır; işler küçüktür, toplananlar yüklenmeden yeni iş gönderilmez (G-815)

Yağız'ın kuralı (18.12): Wikipedia doldurması (2005'ten bugüne ≈ 1.160 istek) Batch API ile yapılsın (yarı fiyat, sonuç en geç 24 saatte); mevcut kurallar aynen kalsın; yarıda kalan batch işinde tamamlanan satırlar kaybolmasın.

- Belgeden doğrulananlar (ai.google.dev/gemini-api/docs/batch-api ve .../rate-limits, 19.12): iş `models/{model}:batchGenerateContent` ile gönderilir (istekler gövdede, toplam 20 MB'tan az; her isteğin anahtarı `metadata.key`); durum `batches/<ad>` adresinden okunur; belge cevabı iki biçimde gösteriyor (`state` + `dest` ve `done` + `metadata.state` + `response`), istemci ikisini de okur; fiyat Standart'ın yarısı; hedef süre 24 saat; aynı anda en çok 100 iş. Birinci kademenin kuyruk belirteç sınırı okunamadı (ikinci kademede 3.8 Flash için 400 milyon): sınır aşılırsa gönderim reddedilir, çalışma durur, kalan günler sonraki çalışmaya kalır.
- Süresi dolan iş (48 saatten uzun bekleyen ya da süren) hiç cevap vermez: belge kısmi sonuç olmadığını söylüyor. "Tamamlanan satırlar kaybolmasın" bu yüzden kısmi sonuçla değil küçük işlerle sağlanır: bir işte en çok 50 istek (≈ 5.000 madde) vardır, her iş ayrı toplanır ve ayrı yazılır. Bir iş ölürse kayıp o işle sınırlıdır; gelen cevapları yine yazılır, kalan günleri sayaç artmadan yeniden gönderilir.
- Bekleyen işler kaydın yanındaki `wiki-olaylar-batch.json` dosyasında durur (iş adı, günler, isteğe giren maddelerin özeti). İşte bekleyen günü ne batch ne de eşzamanlı yol yeniden sorar (parası ödenmiş satır yeniden sorulmaz). Dosya okunamazsa çalışma durur: boş sayılırsa aynı günler ikinci kez gönderilirdi.
- Cevap maddelere numarayla bağlanır ve sayfa metni saklanmaz (kayıt küçük kalsın): toplarken sayfalar yeniden okunur, maddelerin özeti gönderimdekiyle aynı değilse (sayfa arada düzenlenmiş) cevap atılır ve gün yeniden gönderilir. İstem sürümü arada değiştiyse de cevap atılır.
- Mevcut kurallar aynı işlevle uygulanır (`_rows`): etiketsiz payı %10'u aşan isteğin günleri yazılmaz ve yeniden gönderilir. Aynı gün batch'te en çok 2 kez sonuçsuz kalabilir; sonrası kendiliğinden gönderilmez (`stuck_days`, iş kırmızı biter): para boşa dönmesin. Sayaç gün başınadır, çünkü istek grupları her çalışmada yeniden kurulur. O günü eşzamanlı yol yine sınıflayabilir.
- İş akışı batch çalışmasını iki adıma böler (`--batch topla`, sonra yükleme, sonra `--batch gonder` ve iş listesinin yüklenmesi). Neden: toplanan iş listeden çıkar; satırlar sürüme girmeden liste yüklenirse parası ödenmiş cevap kaybolurdu. Gönderilen işin adı da hemen yüklenmezse aynı günler ikinci kez gönderilirdi. Harcama deftere iş listeden çıkarken, bir kez girer.
- Başarıyla biten işin cevap yeri okunamıyorsa (beklenmeyen biçim) iş "cevapsız bitti" sayılmaz, listede kalır: parası ödenmiş cevaplar kaybolmasın. Sonuç dosyası silinmişse iş bulunamadı sayılır ve günleri yeniden gönderilir.
- Kırmızı biten durumlar: ölen iş, durumu okunamayan iş, reddedilen gönderim, 2 kez sonuçsuz kalan gün, harcama eşiği. Yeniden gönderilen istek tek başına kırmızı değildir.
- Haftalık zamanlanmış çalışma eşzamanlı kalır (1–2 çağrı; batch'in 24 saatlik beklemesine değmez). Doldurma (Yağız'ın 6. adımı) "batch" işaretiyle elle başlatılır ve birkaç saat arayla yeniden çalıştırılır.
- Görev boyu yüzünden bekleyen ve eski sürüm başlıkların batch ile sınıflanması ayrı göreve ayrıldı (G-821). Nadir türlere ikinci soru (G-818) aynı iş listesini kullanacak.
- Bilinen sınır: batch istemcisi `research/batch.py` şimdilik sadece gizli depodaki iş akışından kullanılıyor; ölü kod bekçisinde izin satırı var, G-821 birleşince kalkar. Fiyat çarpanı `research/cost.py`'de (`TIERS`: batch 0,5; Google'ın 2026 belgesi, değişirse tablo güncellenir).

## 19.12: KARARLAR.md'den her çalışmada son 5 karar tam okunur (önceden 15; Yağız onayı)

- **Karar:** `AGENTS.md` 1. adımda tam okunan son karar sayısı 15 → 5; bütün `## ` başlıkları okunmaya devam eder, işle ilgili eski karar tamamen açılır.
- **Neden:** son 15 karar ~30 KB, son 5 ~13 KB: her oturumda ~16 KB (kabaca 4–6 bin token) az okunur. 15'in 10'u 13.12'deki haber/olay kararlarıydı; o tarafta çalışılmadığı oturumlarda boşa okunuyordu.
- **Bedel:** ayrıntısı başlıktan anlaşılmayan bir karar atlanabilir; haber/olay koduna dokunan görevde ilgili kararları başlıktan bulup açmak gerekir.

## 19.12: Eski kararlar KARARLAR_ARSIV.md'de; BACKLOG'dan sadece üst görev, ILERLEME'den son 10 satır okunur (Yağız onayı)

- **Karar:** 206 eski karar `KARARLAR_ARSIV.md`'ye taşındı (her çalışmada okunmaz, Grep ile aranır); `KARARLAR.md`'de son 40 karar kalır, 60'ı geçince en eskiler arşive taşınır. `AGENTS.md` 1. adım: `BACKLOG.md`'nin ilk açık göreve kadar olan kısmı tam, gerisi başlık; `ILERLEME.md`'nin son 10 satırı (önceden 20).
- **Neden:** her oturumun başında okunan ~85 KB'ın ~40 KB'ı (KARARLAR başlıkları ~16 KB, BACKLOG ~20 KB, ILERLEME ~5 KB) azalır; kabaca 10–12 bin token.
- **Bedel:** arşivdeki bir karar başlığıyla bile görünmez, sadece aranırsa bulunur; koddaki "KARARLAR <tarih>" atıfları arşivde olabilir.

## 19.12: Bekleyen ve eski sürüm başlıklar Batch API ile sınıflanır; yeni başlıklar canlı yolda kalır (G-821)

Yağız'ın kuralı (18.12): bekleyen yeniden sınıflama Batch API ile yapılsın (yarı fiyat, sonuç en geç 24 saatte).

- Kazanç fiyat değil süredir: Flex de yarı fiyattır, ama canlı yol taramanın 3 dakikalık model süresini (G-814) harcar ve çalışma başına en çok 1.000 satır sorar. İstem sürümü değişince son 45 günün bütün satırları (tam akışta ≈ 85.000) yeniden sınıflanır; canlı yolda bu ≈ 2 hafta sürerdi. Batch'te bir tarama en çok 4 iş (20.000 satır) gönderir, cevaplar taramanın dışında hazırlanır.
- Kurallar canlı yolla aynıdır ve aynı işlevlerle uygulanır (`parse`, `_assign`, `_relabel`): görülme zamanı değişmez; modelin satır dönmediği başlık yeniden sorulmaz; olay anahtarı toplama anındaki açık olaylara göre kimliğe çevrilir.
- İşteki satır ne batch'e ne canlı isteğe ikinci kez gider. İş listesi (`haber-batch.json`, kayıt dalında) okunamıyorsa o taramada iş gönderilmez ve toplanmaz; yeni başlıklar yine saklanır. Toplanan iş listeden ancak satırlar dosyaya yazıldıktan sonra çıkar ve harcama o anda bir kez sayılır.
- Batch gönderimi reddedilirse canlı istek gönderilmez (Yağız'ın Flex kuralıyla aynı mantık: sessizce başka yola düşülmez); satırlar bekler, tarama kırmızı biter. Ölen ya da durumu okunamayan iş de kırmızıdır.
- Cevabı kullanılamayan istek (kesilmiş ya da boş cevap) satırlarının sayacını artırır; 2 kez cevapsız kalan satırı canlı yol sorar, çünkü o yol kesilen grubu ikiye bölebilir. Ölen iş ve istem sürümü arada değişen iş sayaç artırmaz: satırın kusuru değildir.
- Bilinen sınır (aynı olayın birleşmesi, G-792): canlı yolda istekler sırayla gider ve her istek öncekilerin açtığı olayları görür. Batch işinin istekleri birbirini göremez; istemdeki olay listesi gönderim anındakidir. Aynı olay, model aynı anahtarı yazarsa toplarken yine birleşir, yazmazsa ayrı kalır. Etkilenen: kesinti sonrası birikenler (o günlerin kayıtta hiç olayı yoktur). İstem sürümü değişiminde etki küçüktür: eski sınıflamanın olayları istemde listelenir. Önem kuralı ölçülürken (G-819) kesinti günleri ayrı bakılacak.
- İş listesi taramayı kilitlememeli (kod incelemesi, 19.12): adı bozulmuş iş (`batch.BadName`) hiçbir zaman okunamayacağı için ölü sayılır, satırları (Wikipedia'da günleri) yeniden gönderilir; geçici okuma hatasında iş listede kalır (parası ödenmiş cevap atılmaz). Batch servisine ulaşılamıyorsa (bağlantı yok, 429) o çalışmada bir kez denenir: kalan işlere bakılmaz, yeni iş gönderilmez. Neden: her deneme 120 saniyelik zaman aşımı kadar bekler; 4 açık işle tarama 8 dakika, Wikipedia'da 24 işle 48 dakika boşa Actions süresi harcardı. Satırları bu arada canlı yolun sınıfladığı istek kusurlu sayılmaz.
- Uygulanmayan öneri: hiçbir satıra tür dönmeyen cevabı "türsüz" yazmak. Canlı yol da böyle bir cevabı kullanılamaz sayar (`_classify` grubu böler); iki yol aynı kuralda kalsın diye değiştirilmedi.
- Kod varsayılanı canlı yoldur (`--bekleyen canli`); gizli depodaki iş akışı batch'i seçer, `HABER_BEKLEYEN` değişkeni "canli" yapılırsa kod değişmeden eski yola dönülür.

## 19.12: Ön filtre dardır: bölüm adı ve az sayıda anahtar kelime; elenen başlık silinmez (G-816)

Yağız'ın kuralı (18.12): spor, magazin, hava durumu, yaşam tarzı ve kültür-sanat başlıkları modele gönderilmesin; elenen başlık silinmesin, genel kayda türsüz ve "elendi (filtre)" işaretiyle girsin; filtre modelin "önemli" dediklerinin en fazla %1'ini elesin.

- **Karar:** Kurallar tek dosyada (`veri/haber/on_filtre.csv`), iki türde: bağlantının yolundaki bölüm adı (`/spor/`, `/arts-culture/`; yayının kendi sınıflaması, en güvenilir işaret) ve başlıkta bütün kelime olarak geçen kalıp ("premier league", "hava durumu"). İşaret kaydın `model` sütununa yazılır; satır bugünkü istem sürümünü taşır (yeniden sorulmaz). Bekleyen ve eski sürüm satırlar da sorulmadan önce süzülür. Filtre gerçek taramada hep açıktır; kural dosyası değişince sonraki tarama yeni kuralı kullanır (gizli depo her çalışmada ana dalı alır).
- **Ölçüm (gerçek arşiv, 19.12, 7.488 satır):** 255 satır elenir (%3,4); modelin önemli dediği 1.752 başlıktan 3'ü (%0,17). Üçü de spor bölümünde yayımlanan aynı şirket haberi (Formula 1 takımının sponsorluk anlaşması). Bölüm adları tek başına 221 satırı, anahtar kelimeler 34 satırı daha eler. Oran düşük çünkü taranan akışlar zaten ekonomi ve dünya akışları; asıl kazanç Wikipedia'da beklenir (G-822: "Sports", "Arts and culture" başlıkları).
- **Neden dar:** şirket, kulüp, ülke ve kişi adları kural olmaz. Fenerbahçe, Galatasaray, Beşiktaş ve Trabzonspor borsada işlem görür; "Ferrari", "Arsenal", "Golf" haber de olur. Sporcu, sanatçı gibi kişi adları da kural değildir: tutuklama ya da yaptırım haberinde geçerler. Tek kelimelik genel kalıplardan ("football", "film", "world cup", "fifa") kaçınıldı: yayın hakkı ve şirket haberlerinde geçiyorlar. Emin olunmayan başlık modele gider; maliyeti başlık başına çok küçüktür, kaçan önemli olayın maliyeti büyüktür.
- **Hava durumu:** "Meteoroloji" uyarıları ve "kar tatili" başlıkları elenir. Model bunların bir kısmına "afet:dogal" diyordu (hiçbiri önemli değil); hava tahmini afet değildir, tür istatistiğini şişirirdi. Gerçekleşmiş afet başlığı (deprem, sel, kasırga) bu kalıplarla eşleşmez.
- **Bilinen sınırlar:** (1) Anahtar kelime beklenmedik bir olayı eleyebilir (spor bölümünde yayımlanan şirket haberi gibi); bu yüzden satır silinmez, işaretlenir: kural düzeltilince istem sürümü değiştiğinde yeniden değerlendirilir. (2) Ölçüm ancak filtreden önce sınıflanmış satırlarda anlamlıdır: elenen satırı model görmez, önemli de diyemez; `--filtre-olc` bu yüzden kural değişikliğinden önce, mevcut kayıtta çalıştırılır. (3) Arşiv 6 günlüktür; oranlar kaba tahmindir. (4) Kural dosyası İngilizce ve Türkçe başlıklara göre yazıldı; başka dilde akış eklenirse bölüm adları yine çalışır, anahtar kelimeler çalışmaz.
- **Yapılmayan:** köşe yazıları (adreste `/opinion/`; arşivde ≈ 160 satır, biri önemli) Yağız'ın saydığı konular arasında olmadığı için elenmedi; istenirse birkaç satırlık kuraldır. Wikipedia maddeleri görev boyu yüzünden G-822'ye ayrıldı.

## 19.12: Wikipedia'da başlığı olan madde sadece başlığına göre elenir; batch'te sorulmayan maddeler iş listesine yazılır (G-822)

Karar (Yağız'ın 18.12 planı, 3. madde): Wikipedia kaydında spor ve kültür-sanat maddeleri modele gitmez; kayda türsüz ve "elendi (filtre)" işaretiyle yazılır. Kurallar haber filtresiyle aynı dosyadadır (`veri/haber/on_filtre.csv`, yeni alan `wiki` = sayfanın konu başlığı, tam eşleşme).

- Başlığı olan madde (2010 ve sonrası) sadece başlığına bakılarak elenir: "Law and crime" altındaki bir madde içinde "tennis" geçse de modele gider. Neden: başlığı Wikipedia editörü koymuştur, cümledeki kelimeden güvenilirdir. Sadece sayılmış başlıklar kuraldır ("Sports", "Sport", "Arts and culture", "Art and culture", "Arts, culture and entertainment" + "Arts and entertainment"); nadir yazımlar modele gider.
- Başlıksız madde (2010 öncesi) cümlesindeki anahtar kelimeyle elenir (haberlerle aynı `baslik` kalıpları), ama sadece spor ve kültür-sanat kalıplarıyla (`wiki_log.KEYWORD_TOPICS`). Hava, yaşam ve magazin kalıpları haber başlığı için yazıldı: Wikipedia cümlesinde "weather forecasters" bir kasırga haberidir (kod incelemesi bulgusu). Böylece 2010 öncesi ve sonrası aynı iki konuyu eler. Bu işaret yine de başlıktan zayıftır: cümle uzundur, "cricket" geçen bir saldırı haberi de elenebilir. Bu yüzden satır silinmez, işaretlenir; kural düzelirse sadece o satırlar yeniden sorulur.
- Batch'te gönderim sırasında elenen maddelerin sırası iş listesine yazılır (`skipped`); toplama filtreyi yeniden uygulamaz. Neden: cevap numarayla gelir; kural dosyası gönderimle toplama arasında değişirse numaralar kayardı. İlk düşünülen yol (özet sadece sorulan maddeler üzerinden, tutmazsa gün yeniden gönderilir) parası ödenmiş cevabı atıyordu; Yağız'ın kuralı "parası ödenmiş satır yeniden sorulmaz". Sayfanın kendisi değiştiyse (özet tutmuyorsa) cevap eskisi gibi yazılmaz.
- Bütün maddeleri elenen gün batch isteği olarak gönderilmez ve gönderme adımında yazılmaz (iş akışı o adımda kayıt yüklemez); haftalık eşzamanlı çalışma model çağırmadan yazar. Böyle günler başka günlerle aynı gruba katıldığı için ancak sıranın en sonunda kalabilir.
- Kural dosyası okunamıyorsa Wikipedia işi hiçbir şey sormadan ve toplamadan kırmızı biter. Haber taramasından farkı (o filtresiz sürer): akıştan düşen başlık geri gelmez, Wikipedia sayfası ise yerinde durur; filtresiz doldurma geri alınamayan harcamadır.
- Etiketsiz payı (%10 kuralı) sadece sorulan maddeler üzerinden hesaplanır.

Bilinen sınırlar: gerçek Wikipedia kaydı henüz yok, bu yüzden "modelin önemli dediklerinin en fazla %1'i" ölçüsü burada ölçülemedi (haber arşivinde ölçüldü, G-816). Beklenen oran başlıklardan %6 civarı (13.12 sayımı: 121.020 maddenin 7.507'si); başlıksız eski maddelerdeki oran ilk doldurma özetinde (`filtered`) görülecek. Hava durumu, yaşam ve magazin için Wikipedia'da ayrı başlık yoktur; bu konular Wikipedia kaydında elenmez.

## 19.12: Strateji fikirlerinde istek başına 10 aday varsayılan kalır (G-812 ölçümü)

- **Karar:** "İstek başına" varsayılanı 10 kalır (Ayarlar'da 5–10 seçilebilir).
- **Neden:** Yağız'ın bilgisayarında aynı istek/liste/bütçe 40 ile: 5'te 10 istek, 78 822 belirteç, hatalı 9/49; 10'da 5 istek, 43 587 belirteç, hatalı 2/42. Ücretli fiyatla maliyet ≈ %36 az (11,4 → 7,3 ¢), süre aynı (~10 dk); hatalı aday artmadı.
- **Bedel / sınır:** her ayardan tek oturum ölçüldü; hatalı oran farkı (18% → 5%) rastlantı olabilir, büyük karar için birkaç oturum daha gerekir. Ölçüm ücretsiz anahtarla yapıldı (uygulamada 0 ¢); ¢ değerleri fiyat tablosundan hesaplanmış tahmindir. Model tek (gemini-3.8-flash).

## 19.12: Tür doğruluğu sabit setle ölçülür; yeni istem eskisinden düşükse komut kırmızı biter (G-817)

Karar (Yağız'ın 18.12 planı, 4. madde): 300 haber başlığı ve 200 Wikipedia maddesinden sabit bir test seti var; her istem sürümünün tür doğruluğu bu setle ölçülür (`python -m vela.causal.accuracy`) ve yeni sürüm en az eskisi kadar doğru olmalıdır. Set gizli depodadır (vela-veri `test-seti/`; başlıklar gizli veridir), etiketleme kuralları setin yanındaki README'dedir.

- İki sayı: tam (`exact`: model beklenen türü verdi) ve doğru (`accepted`: beklenen ya da kabul edilen öteki türlerden biri, `also` sütunu). Sürümler `accepted` ile karşılaştırılır. Neden: seti tek kişi (Claude) etiketledi ve sınırda başlıklar var ("açıklama mı, yorum mu"); kabul edilen öteki tür bu belirsizliği taşır, tam sayı bilgi için durur.
- Kural: ölçülen sürüm, aynı setin aynı etiketlerle ölçülmüş başka sürümlerinin en iyisinden bir satır bile düşükse komut 1 ile biter. Komut kendiliğinden bir şey geri almaz: kırmızı iş "bak" demektir. Model cevabı çalışmadan çalışmaya değişebildiği için bir iki satırlık fark rastlantı olabilir; karar insanındır.
- Karşılaştırılan sürümler iki yerden gelir: setteki `surum<N>` sütunu (o sürümün kayıttaki etiketi; model çağrılmadan her seferinde yeniden hesaplanır) ve sonuç defteri (`tur-dogrulugu.csv`, kayıt dalında; her model ölçümü bir satır). Etiket düzeltilirse etiket özeti değişir ve defterdeki eski satırlarla karşılaştırma biter (yanlış kıyas yapılmasın).
- Başlıklar taramanın kendi yoluyla sorulur (aynı istem, aynı ayrıştırma, 100'lük gruplar, Flex katmanı); açık olay listesi boştur (olay anahtarı ölçülmez). Ön filtre uygulanmaz: her sürüm aynı satırlarla ölçülsün. Ölçümün belirteçleri harcama defterine `dogruluk` adıyla girer (iki set ≈ 5 istek).
- Eski başlık istemi (4. sürüm) kayıttaki etiketlerden ölçüldü: 300'de tam 147, doğru 204 (%68). 96 hatanın 51'i yanlış makro ya da piyasa kodu: model ülkeye özel kodu başka ülkenin ya da başka göstergenin haberine yazıyor (Japonya Tankan'ı → Almanya iş güveni, Çin yavaşlaması → ABD/Almanya büyümesi, ÜFE → TÜFE, Asya borsası → S&P 500, faiz tahmini → faiz kararı). Öteki hatalar: adında "banka" geçen haber → banka batması, şirket temerrüdü → ülke temerrüdü, fırtına nedeniyle olağanüstü hal → darbe. Bu bulgular G-823'te isteme kural ve örnek olarak girer.
- Yağız'ın iki kart kararı (19.12) sete işlendi: siber saldırı ayrı türdür (`afet:siber`; kayıtta kaza türündeki 259 satırın 65'i siber saldırıydı) ve tahmin, beklenti ve yorum başlıkları ayrı türdür (`yorum:beklenti`; Claude'un önerisi "diğer"di, Yağız ayrı tür istedi). İki tür katalogda henüz yok (G-823); komut bunları `unknown` olarak bildirir. 4. sürüm bu iki türü bekleyen 45 satırda tanım gereği yanlıştır (5'i kabul edilen öteki türle doğru sayılıyor); kalan 255 satırda 199 doğru (%78).

Bilinen sınırlar: etiketler Claude'un, kusursuz değil (Yağız'ın planındaki bilinen sınır); sürümleri karşılaştırmaya yeter. Başlıklar üç günden (13–15.12.2026) ve türlere göre katmanlı seçildi (her türden en çok 4, 14 siber saldırı, kalanı rastgele): oran kaydın genel doğruluğu değildir ve o günlerin gündemi ağır basar. Wikipedia isteminin eski ölçümü yok (kayıt henüz yok): ilk ölçüm karşılaştırmasız kalır. Yeni istemlerin gerçek ölçümü anahtar gelince yapılır (doldurmanın ilk adımı).

## 19.12: Siber saldırı ve beklenti/yorum ayrı haber türleridir; tür kuralları iki istemde ortaktır (G-823)

Karar (Yağız, 19.12, iki kartla): haber türleri 21'den 23'e çıktı.

- `afet:siber` (Siber saldırı ya da veri sızıntısı): önceden `afet:kaza`nın içindeydi ("Büyük kaza, patlama ya da siber saldırı"). Neden: kayıttaki 259 kaza satırının 65'i siber saldırıydı; iki olayın piyasaya etkisi aynı sayılamaz. `afet:kaza` artık "Büyük kaza ya da patlama"; saldırı olmayan sistem kesintisi kazada kalır.
- `yorum:beklenti` (Beklenti, tahmin ya da yorum): henüz olmamış bir karar, veri ya da fiyat için tahmin ve beklenti, yetkilinin ileriye dönük sinyali, köşe yazısı ve analiz. Neden: 4. sürüm bu başlıklara konunun kodunu yazıyordu ("BoE'nin faiz artırması bekleniyor" → faiz artırımı); olay istatistiği kararın gününü ölçtüğü için beklenti haberi olayın tarihini bozar. Claude'un önerisi bunları "diğer"e yazmaktı; Yağız ayrı tür istedi (beklenti haberleri ayrı sayılabilsin). Bedeli: beklentinin hangi konuya ait olduğu türden okunamaz (başlıktan okunur).
- Tür kuralları tek yerdedir (`headline_log.TYPE_RULES`) ve başlık ile Wikipedia istemlerine aynen girer: gerçekleşmiş olay / beklenti ayrımı; ülke taşıyan makro kodu sadece o ülkenin o göstergesi içindir (kodu olmayan ülke ya da gösterge "diğer"); sert hareket kodu sadece kodu olan araç içindir; ülke temerrüdü ile şirket iflası, banka batması ile adında banka geçen haber ayrımı; darbe türünün kapsamı (olağanüstü hâlin kalkması darbe değildir; afet nedeniyle olağanüstü hal afet türüdür); siber saldırı kaza değildir; hükümet türü sadece devlet ya da hükümet başkanı, bakan ve kabinedir. Kuralların her biri test setindeki (G-817) bir hata grubundan çıktı; ilk ikisi Yağız'ın planındaki örneklerdir.
- İstem sürümleri: başlık 5, Wikipedia 2. Kayıttaki son 45 günün 4. sürüm başlıkları anahtar gelince mevcut yolla (batch, G-821) bir kez yeniden sınıflanır; Wikipedia kaydı henüz yok, doldurma doğrudan 2. sürümle başlar (Yağız'ın gerekçesi: sınıflama doldurmadan önce son hâline gelsin).
- Kabul koşulu çalıştırmadır: anahtar gelince önce "Tür doğruluğu ölçümü" işi çalışır. Eski sürüm 300 başlıkta 204 doğru (147 tam); yeni sürüm düşükse istem doldurmadan önce geri alınır. İki sayı buraya yazılacak.

Bilinen sınırlar: yorum ile "diğer" arasındaki sınır keskin değil (olgu bildiren açıklama, anket ve veri haberi "diğer"dir; sette sınır başlıklarda iki tür de kabul edilir). Önem işareti kuralı değişmedi (istemde "yorum" önemsiz sayılır): faiz beklentisi haberleri önemli listesinden düşebilir; önem kuralı zaten G-819'da kaynak sayısına bağlanacak. Bu tür, İlişki istatistiğinde (G-782) "neden" olarak zayıf bir adaydır. Yeni türleri bilmeyen eski program sürümü o satırları güncel durumda atlar; başlıkları sonraki sürümle görünür.

## 19.12: Nadir türler hemen ikinci kez sorulur; uyuşmayan cevap "belirsiz" yazılır (G-818)

Karar (Yağız'ın 18.12 planı, 4. madde): model darbe, temerrüt, banka batması ya da hükümet değişikliği (`events.RARE`) dediğinde o satırlar, yalnız onlar, ikinci kez sorulur; ikinci cevap aynı türü vermezse tür `events.UNSURE` ("belirsiz") yazılır.

- Neden bu dört tür: nadirdirler ve piyasaya etkileri büyüktür; yanlış bir "darbe" satırı olay istatistiğini az örnekle bozar. Test setindeki (G-817) eski istem hatalarının bir bölümü tam bu türlerdeydi (adında banka geçen haber, şirket temerrüdü, afet nedeniyle olağanüstü hal).
- "belirsiz" katalogda yoktur: model bu kodu veremez, güncel durum ve olay kütüphanesi satırı o nadir türle olay saymaz. Satır silinmez, güncel istem sürümüyle yazılır (yeniden sorulmaz); bölge, önem ve olay anahtarı ilk cevaptan kalır. Haber arşivinde "Belirsiz (iki cevap uyuşmadı)" adıyla görünür ve süzülebilir. Özetlere `unsure` sayısı yazılır.
- İkinci soru hemen sorulur (aynı çalışmada, sadece o satırlarla; açık olay listesi gönderilmez): nadir ve önemli başlık 4 saat gecikmesin. Ek maliyet küçüktür: istek sadece birkaç başlık taşır, nadir tür yoksa hiç gitmez.
- İkinci soru cevapsız kalırsa (Flex reddi, hata, okunamayan cevap ya da cevapta o satırın bulunmaması; cevap yoksa çelişki de yoktur, "belirsiz" yazılmaz): taramada o başlıklar ve henüz sorulmayanlar G-800'deki gibi bekleyen yazılır, ilk cevabın öteki satırları yazılır (parası ödenmiş cevap atılmaz), iş kırmızı biter. Yeniden sınıflamada satır eski hâlinde kalır. Wikipedia'nın haftalık çalışmasında o grubun günleri yazılmaz ve sonraki çalışmada yeniden sorulur (gün ya tam yazılır ya hiç; haftalık çalışma küçük olduğu için kayıp bir istekle sınırlı).
- Doğruluk ölçümü (G-817) aynı yolu kullanır: ölçülen şey kayda yazılacak türdür. "belirsiz" yazılan satır sette yanlış sayılır; ikinci soru cevapsız kalırsa ölçüm hata verir.
- Görev üçe bölündü (görev boyu kuralı): bu parça eşzamanlı yollar. Batch yolları ayrı görevdir, çünkü orada cevap saatler sonra gelir ve ikinci soru iş listesinde durum tutmayı gerektirir: G-824 (bekleyen başlıklar), G-825 (Wikipedia doldurması; Yağız'ın "aynı batch işinin devamı olsun" şartı orada karşılanır). İkisi de doldurmadan önce biter.

Bilinen sınırlar: iki cevap aynı istemle sorulduğu için model aynı hatayı iki kez yapabilir; ikinci soru sadece kararsız cevapları yakalar, sistematik hatayı test seti yakalar. Modelin ilk cevapta nadir türü hiç vermediği (kaçırdığı) olaylar bu kuralla bulunmaz.

## 19.12: Dış zamanlayıcı taramayı değil tetikleyiciyi başlatır; kesinti açık bir kayıtla bir kez bildirilir (G-820)

Karar (Yağız'ın 8. maddesi: "haber işi GitHub dışındaki ücretsiz bir zamanlayıcıdan da başlatılabilsin; en dar yetkili anahtar; 6 saattir tamamlanmış tarama yoksa bildirim gelsin"):

- Dış zamanlayıcı (cron-job.org) `vela` deposundaki Veri tetikleyicisi işini başlatır (`workflow_dispatch`), taramayı doğrudan değil. Neden: (1) vade kuralı tek yerde kalır. Tetikleyici taramayı son başlangıçtan 230 dakika sonra başlatır; dış saat taramayı doğrudan başlatsaydı iki saat aynı taramayı art arda iki kez başlatırdı (gizli depoda ayda 2.000 dakika sınırı var). Tetikleyicinin çalışmaları sıraya girer (`concurrency`), ikincisi başlatılmış taramayı görür. (2) Dışarıda duran anahtar gizli depoya hiç erişemez: yetkisi yalnız herkese açık `vela` deposunda "Actions: Read and write". Aynı yetki gizli depoda verilseydi Gemini harcayan ve dakika tüketen bütün işleri başlatabilirdi.
- "Sadece bu işi başlatabilen anahtar" tam karşılanamıyor: GitHub ince ayarlı anahtarı depo ve izin türüyle sınırlar, tek iş akışıyla değil (REST belgesi: "Create a workflow dispatch event" için "Actions" repository permissions (write)). Verilebilen en dar yetki budur; anahtar `vela`'da iş akışı başlatabilir, durdurabilir ve günlük okuyabilir, koda ve gizli değişkenlere dokunamaz.
- Gözcü tetikleyiciyle aynı işte çalışır: ek makine yok, herkese açık depoda dakika ücretsiz, iki saat de (GitHub'ın 10 dakikalık zamanlaması ve dış zamanlayıcı) onu çalıştırır.
- Tamamlanan tarama = kayıt dalına yazan "Kaydet" adımı başarıyla biten çalışma (Actions API; gizli veri okunmaz). İşin rengi ölçü değildir: anahtar ya da model yokken iş kırmızı biter ama akışlar okunmuş ve başlıklar kaydedilmiştir; "dene" çalışması yeşil biter ama tarama değildir.
- Sınır 6 saat (Yağız): tarama 230 dakikada bir başlar, tek tarama atlanınca ara yaklaşık 8 saate çıkar ve sınır aşılır.
- "Aynı kesinti için bir kez" durumu `vela` deposunda açık bir kayıt (issue) olarak tutulur: görünür, kesintilerin geçmişi kalır, ek depolama ya da anahtar gerekmez (işin kendi `GITHUB_TOKEN`'ı, `issues: write`). Bildirim önce gönderilir, kayıt sonra açılır: gönderilemeyen bildirim bildirildi sayılmaz ve sonraki tur yeniden dener.
- Depo herkese açık olduğu için yalnız işin kendi açtığı kayıt (yazarı `github-actions[bot]`) kesinti durumu sayılır: aynı başlıkla yabancı biri kayıt açarak uyarıyı susturamaz ya da sahte "düzeldi" bildirimi üretemez. Düzelmede de sıra aynıdır (önce bildirim, sonra kaydın kapanması).
- Tarama deposu yetki hatasıyla (401, 403, 404) okunamıyorsa tetikleyicinin anahtarı (`VELA_VERI_TETIK`) bitmiştir; o zaman taramalar da başlamaz. Bu sessiz kalmasın diye kesinti sayılır ve aynı kuralla bir kez bildirilir. Geçici okuma hatasında (5xx, ağ) karar verilmez, 10 dakika sonraki tur bakar.
- Çalışmanın sonucuna bakılmaz, yalnız "Kaydet" adımına: kayıt yazıldıktan sonraki adımda zaman aşımına düşen ya da durdurulan çalışma da tamamlanmış taramadır.
- Bildirim kanalı e-postadır: Yağız kartla "E-posta (kendi posta hesabın)" seçti (19.12; önerim Telegram'dı, diğer seçenek GitHub'ın kendi bildirim e-postasıydı). Posta, hesabın kendi gönderen sunucusundan uygulama şifresiyle gider (`tarama_gozcu.posta`; gizli değişkenler `POSTA_SUNUCU`, `POSTA_ADRES`, `POSTA_SIFRE`, isteğe bağlı `POSTA_ALICI`); bağlantı her zaman şifrelidir (kapı 465'te baştan, başka kapıda STARTTLS). İlk üç değişken yokken kesintide sadece kayıt açılır (GitHub'ın kendi bildirimi). Bilinen sınır: uygulama şifresi dar yetkili değildir (hesabın postasını okutur ve gönderir); bu yüzden alıcı ayrı yazılabilir (`POSTA_ALICI`): gönderen sadece bu iş için açılmış ayrı bir hesap olabilir. Kanal değişirse yalnız gönderici değişir.

Bilinen sınırlar: GitHub Actions tümüyle durursa gözcü de durur (tek işaret cron-job.org'un başarısız istek e-postası). Dış anahtarın süresi dolar (en çok 1 yıl); dolunca dış saat durur, GitHub'ın zamanlaması sürer. Gözcü adım adına bağlıdır: `vela-veri`'deki iş akışında "Kaydet" adı değişirse yanlış alarm verir. Kayıt açılamazsa (izin hatası) bildirim 10 dakikada bir yinelenir.

## 19.12: Batch yolunda nadir tür alan başlık yazılmadan önce sıradaki işle yeniden sorulur (G-824)

Karar: G-818'in kuralı bekleyen başlıkların batch yolunda (G-821) şöyle uygulanır: cevabı nadir tür olan satır o turda kayda yazılmaz; ilk cevabı iş listesinde saklanır (`haber-batch.json` → `second`: tür, iş adı, istem sürümü) ve satır olağan gönderim akışıyla sıradaki işe girer. İki cevap toplanınca satır aynı kuralla yazılır (aynı tür ya da "belirsiz").

- Neden yazmadan beklenir: kayda bir kez yazılan satır güncel sürüm sayılır ve bir daha sorulmaz; onaylanmamış nadir tür arada kayda, arşive ve önemli listesine girmesin. Bedeli: nadir tür alan başlık bir batch turu (en çok 24 saat) geç yazılır. Bu yol sadece bekleyen ve eski sürüm satırlar içindir; yeni başlıklar canlı yolda hemen iki kez sorulur (G-818).
- Neden ayrı bir "ikinci tur işi" yok: satır zaten eski sürümde kaldığı için mevcut gönderim onu kendiliğinden yeniden sorar; iş listesine yeni bir iş türü eklemek gerekmedi. İkinci istek o satırı öteki bekleyen satırlarla aynı grupta taşıyabilir; ilk cevabı yazılan satırlar yeniden sorulmaz.
- İş adı saklanır, çünkü tarama kayıt yazılmadan kesilirse aynı iş yeniden okunur: aynı işin cevabı ikinci cevap sayılmaz (yoksa tek cevapla "onaylanmış" olurdu).
- İkinci cevapta satır yoksa çelişki sayılmaz: sayaç artar, satır yeniden sorulur; `BATCH_TRIES` dolunca canlı yol devralır ve kendi iki sorusunu sorar (saklanan batch cevabı o noktada bırakılır: canlı yolun sonucu kendi içinde tutarlıdır).
- İstem sürümü değişirse saklanan ilk cevap silinir (eski istemin cevabı yeni istemin cevabıyla karşılaştırılmaz).

Bilinen sınır: canlı yola düşen satırda batch'in verdiği nadir cevap kullanılmadığı için "batch darbe dedi, canlı yol başka tür dedi" durumu "belirsiz" yazılmaz; bu yol iki ardışık kusurlu batch cevabı gerektirir, nadirdir.

## 19.12: Wikipedia batch yolunda nadir tür onaylanana dek "belirsiz" yazılır; ikinci tur yalnız o maddeleri sorar (G-825)

Karar (Yağız'ın şartı: "Wikipedia'da bu ikinci soru aynı batch işinin devamı olsun"): batch cevabı toplanırken gün ilk cevapla kayda yazılır; nadir tür (`events.RARE`) alan maddeler o an "belirsiz" yazılır ve ilk cevaptaki türleri iş listesinde saklanır (`wiki-olaylar-batch.json` → `second`: gün → gündeki sıra → tür). Aynı çalışmanın gönderim adımı bu maddeleri, yalnız onları, ikinci tur işi olarak yollar. Cevabı toplanınca aynı türü alan madde o türle yeniden yazılır; başka tür alan "belirsiz" kalır.

- Neden gün bekletilmez: gün birimdir ve parası ödenmiş cevap yeniden sorulmaz; günü ikinci cevaba kadar yazmamak ya bütün günü yeniden sormayı ya da bütün ilk cevapları iş listesinde taşımayı gerektirirdi.
- Neden ara değer "belirsiz": batch kipi elle başlatılır; ikinci tur toplanmadan kalırsa kayıtta onaylanmamış bir darbe ya da temerrüt durmamalı. Bu yüzden kayıtta "belirsiz" iki şey demektir: iki cevap uyuşmadı ya da ikinci cevap henüz gelmedi; hangisi olduğu iş listesinden okunur (`second` boşsa hepsi kesindir). Özetlerde `second_pending` 0 olmadan doldurma bitmiş sayılmaz.
- Cümleler ikinci turda sayfadan değil kayıttan okunur: sayfa arada değişse de sorulan cümle ilk cevabı alan cümledir; sayfa özeti (`digest`) kontrolü gerekmez, Wikipedia'ya yeni istek gitmez.
- İkinci tur işi `max_jobs` (`--is`) sınırına sayılmaz (küçüktür ve gönderilmiş işin devamıdır); gönderimi reddedilirse o çalışmada başka iş gönderilmez.
- Cevapsız kalan madde çelişmiş sayılmaz: bekler ve yeniden gönderilir; gün başına sayaç (`tries`, "2:" önekiyle) `BATCH_TRIES` olunca gün `stuck_days` sayılır ve iş kırmızı biter (para yakan sonsuz yeniden gönderim olmasın). Ölen iş ve istem sürümü değişikliği sayacı artırmaz.
- Kayıt yazıldıktan sonra kesilen toplama yeniden çalışınca sonuç aynıdır (iş listesi kayıttan sonra yazılır; düzeltme sadece "belirsiz" duran satıra uygulanır).

Bilinen sınırlar: haftalık eşzamanlı çalışma ikinci turu toplamaz (o yolun kendi anlık ikinci sorusu var, G-818); batch'te bekleyen ikinci tur ancak batch kipli çalışmayla toplanır. İstem sürümü ikinci tur beklerken değişirse ikinci cevap yeni istemle alınır ve eski istemin ilk cevabıyla karşılaştırılır.

## 19.12: Önem kuralında N = 3; kuruluş sayısı arşivde ayrı sütundur, modelin işareti olduğu gibi kalır (G-819)

Karar (Yağız'ın 5. maddesi): bir olayı (aynı olay kimliği) en az 3 farklı kuruluş yazdıysa olay önemlidir (`headline_log.IMPORTANT_ORGS`). Aynı kuruluşun akışları tek kuruluştur (`headlines.ORGANISATIONS`: Anadolu Ajansı, TRT Haber, CNBC, Investing.com, Politico, TCMB). Kural kayda yazılmaz; arşive `orgs` sütunu olarak işlenir (satırın olayını yazan kuruluş sayısı). Modelin işareti `important` sütununda değişmeden durur.

Ölçüm (`python -m vela.causal.headline_log --klasor <kayıt> --onem-olc`; gerçek kayıt: 13–15.12.2026'da görülen, sınıflanmış 4.835 başlık, 37 kuruluş, 399 olay; model 1.749 başlığı önemli dedi):

- N = 2: 193 olay, 1.809 başlık; 1.530'unu model de önemli dedi; iki yöntem başlıkların %89,7'sinde aynı şeyi söylüyor; 9 olayda modelin önemli dediği başlık yok.
- N = 3: 138 olay, 1.669 başlık; 1.416'sını model de önemli dedi; uyuşma %87,9; modelin hiç işaretlemediği olay yok.
- N = 4: 92 olay, 1.489 başlık; 1.263'ünü model de önemli dedi; uyuşma %85,3; modelin hiç işaretlemediği olay yok.

Gerekçe:

- Neden 3: N = 2'de tam iki kuruluşun yazdığı 55 olayın 9'unda (%16) model hiçbir başlığı önemli bulmadı (bir ajans haberini tek bir gazetenin aktarması iki kuruluş eder); N = 3'te böyle olay kalmıyor. N = 4 bu açıdan kazanç getirmiyor, ama modelin önemli dediği başlıklardan kurala girenlerin payını %81'den %72'ye düşürüyor (N = 2'de %87,5).
- Uyuşma oranı N büyüdükçe düşer, çünkü kural daralır; tek başına seçim ölçütü değildir.
- İki yöntem farklı şeyi ölçer (model: piyasa için önem; kural: haberin yaygınlığı). N = 3'te yalnız modelin önemli dediği 333 başlığın çoğu tek kuruluşun yazdığı şirket, düzenleme ve çatışma haberi; yalnız kuralın önemli saydığı 253 başlığın 96'sı diplomasi, 36'sı "diğer". Bu yüzden kural modelin işaretinin üstüne yazılmaz, iki alan ayrı durur. Uygulamada hangi süzgecin hangisini kullanacağı ayrı görevdir (G-826) ve Yağız'ın kararıdır; bu görevde okuyan taraf değişmedi.
- Neden sayı saklanır (evet/hayır değil): N değişirse arşiv yeniden yazılmaz; okuyan taraf eşiği kendisi uygular.
- Neden kayıtta değil arşivde: sayı, kayıttaki kaynak ve olay kimliğinden hesaplanan türetilmiş bir değerdir ve olaya yeni başlık katıldıkça eski satırlarda da değişir. Arşivin son ayları her taramada kayıttan yeniden kurulduğu için orada hep günceldir; kayıt dosyalarında tutmak her taramada eski satırları yeniden yazmayı gerektirirdi. Sayı aya bölmeden önce hesaplanır: ay sınırını aşan olay iki dosyada aynı sayıyı alır.
- Arşiv biçimi sadece eklemeyle büyür: eski sürüm program dosyadan bildiği sütunları seçer. Sütundan önce yazılmış ay dosyasında sayı "0" okunur; ay ilk taramada sütunla yeniden yazılır.
- Kuruluş eşlemesi yalnız aynı markanın akışlarını birleştirir; ortak sahiplik (WSJ ve MarketWatch) ve lisanslı ad (CNBC-e) birleştirilmez. Bu kayıtta eşleme 399 olayın 26'sında sayıyı değiştirdi (N = 3'te 140 yerine 138 olay).

Bilinen sınırlar:

- Ölçüm üç günlük kayda dayanır; doldurmadan sonraki yeniden ölçüm hemen aşağıda. N değişirse tek sabit değişir.
- Yeniden ölçüm (19.12 akşam, bekleyen başlıklar istem 5 ile sınıflandıktan sonra; 7.709 başlık, 813 olay, model 2.303 başlığı önemli dedi): N = 2: 298 olay, 2.414 başlık, 1.847'sini model de önemli dedi, uyuşma %86,7, modelin hiç işaretlemediği olay 23; N = 3: 187, 2.155, 1.643, %84,8, 8; N = 4: 131, 1.945, 1.467, %83,0, 3. N = 3 kaldı: modelin işaretlemediği olay artık sıfır değil (187'nin 8'i, %4), ama N = 2'de %8; N = 4'te modelin önemli dediklerinin ancak %64'ü kurala giriyor (N = 3'te %71). Başlık başına olay sayısı arttı (0,105; önce 0,083): batch ile sınıflanan başlıklar birbirinin açtığı olayı göremediği için aynı olay birkaç kimliğe bölünmüş olabilir (doğrulanmadı); o zaman kuruluş sayısı düşük çıkar.
- Bölge yanlılığı (Yağız'ın notu: çok yayın yapan Türkiye ve ABD kayrılabilir): bu örnekte N = 3'te görülmedi (kuralın başlıklarında Türkiye payı %7,0, modelin önemli dediklerinde %7,4; ABD %19,2 ve %17,9). Yalnız Türk kuruluşlarının yazdığı olay N = 2'de 193'ün 34'ü, N = 3'te 138'in 18'i. Bölgeye göre ayrı eşik kapsam dışı.
- Kural olay anahtarının doğruluğuna bağlıdır: model aynı olaya iki ayrı anahtar yazarsa sayı düşük çıkar. Batch ile sınıflanan bekleyen başlıklar aynı işteki öteki başlıkların açtığı yeni olayları göremez (G-821); kesinti günlerinde sayı düşük kalabilir, ölçüm tekrarlanırken o günlere ayrı bakılır.
- Tek kuruluşun yazabileceği önemli haber (resmi kurum duyurusu, şirket açıklaması) kurala giremez; modelin işareti bu yüzden de kalır.
- Wikipedia kaydına uygulanmaz (tek kaynak; orada tür ve bölge kullanılır, G-798).

## 19.12: "Strateji fikirleri" → "Geriye dönük test" (G-842)

- Yağız'ın isteği: "strateji fikirlerinin adını geriye dönük test backtest". Sekme artık yapay zekâ dışında hazır şablon ve kendi kodla da test ediyor; ad bunu karşılıyor. EN/DE "Backtest".
- Sadece görünen metin değişti (G-412 ve G-531'deki gibi): `#arastirma`, `sayfa-arastirma`, `/api/research`, `vela.arastirma.*` aynı, kayıtlı ayarlar bozulmaz. "Fikir üret ve test et" düğmesi yapay zekâ kaynağında hâlâ fikir ürettiği için kaldı.

## 19.12: Grafik altındaki Tarama kalktı, haritası Parametre aramada; 3'ten az işlem en iyi sayılmaz (G-844)

- Yağız'ın isteği: "o zaman grafik kısmındakini kaldıralım". İki araç aynı işi yapıyordu (bütün kombinasyonları deneyip en iyisini bulmak); tek sembollü panel sekmesi kalktı, çok sembollü Parametre arama kaldı.
- Taşınan: sağlamlık haritası (ısı haritası, en iyi çerçeve, sağlam bölge ◆, 0–100 skor, kenar uyarısı). Hesap aynı modül (`validation/robustness.py`); `research/param_map.py` adaylardan tabloyu kurar.
- 3'ten az işlemli kombinasyon (bütün sembollerde toplam) çalışmıyor sayılır: en iyi ve sağlam bölge seçimine girmez, komşu olarak 0 sayılır, tabloda "İşlem yok"/"Çok az işlem (n)" ve en altta. Neden: işlem yokken para nakitte faiz kazanınca Sharpe çok yüksek çıkabiliyor (Yağız'ın ekranında k=3'te 0 işlemle 8,28). Eşik 3 bir varsayım; veriye göre ayarlanmadı.
- Taşınmayan: eski taramanın "eğitim diliminde en iyiyi seç, sonraki dilimde ölç" walk-forward'u (her aday için günlük getiri gerekir; adaylar haftalık eğri saklıyor). Adayların yıllık "Kayan pencere" sütunu duruyor. Sunucudaki `/api/strategy/sweep` ve testleri duruyor (pazar kuralı, nakit faizi, maliyet testleri onu kullanıyor); ekrandan çağrılmıyor.

## 19.12: Doldurma bitti; yeni istemler eskisinden doğru, gerçek maliyet plandaki gibi (Yağız'ın 6. maddesi)

Ne yapıldı (Yağız 19.12 "başlayalım", %25'te kontrol isteğiyle): önce tür doğruluğu ölçüldü, sonra bekleyen başlıklar batch ile yeniden sınıflandı, sonra Wikipedia kaydı 2005-01-01'den bugüne batch ile dolduruldu (deneme partisi, %25 kontrolü, kalan üç parti). Sayılar iş özetlerinden ve gizli depodaki kayıt dosyalarından.

Tür doğruluğu (`tur-dogrulugu.csv`; Flex, gemini-3.8-flash):

- Başlıklar, istem 5: 300 başlıkta tam isabet 217, kabul 262 (%87,3). İstem 4: 147 ve 204 (%68). Şart (yeni en az eskisi kadar) sağlandı. En sık kalan karışıklık: "diğer" beklenen başlığa `yorum:beklenti` (6) ve `politika:duzenleme` (3).
- Wikipedia, istem 2: 200 maddede tam isabet 160, kabul 184 (%92). İlk ölçüm; karşılaştırılacak eski sürüm yok.
- Sınır: ölçüm aracı iki sete tek Flex süresi ayırır (`accuracy.MODEL_MINUTES` = 10 dk). İkinci sorularla başlık seti 7 istek sürdü, Wikipedia setine 91 sn kaldı ve set ölçülemedi. Şimdilik setler ayrı çalıştırılır (`tur=haber`, `tur=wiki`); kod değişmedi.

Wikipedia kaydı (2005-01-01 → 2026-12-17):

- 8.020 günün hepsi, 114.763 madde. Etiketsiz 30 (%0,03); reddedilen grup, ölü iş ve takılan gün yok.
- Ön filtre 7.617 madde eledi (%6,6): 2010 öncesinde anahtar kelime listesi %0,85 (sayfada konu başlığı yok), 2010 ve sonrasında konu başlığı %7,7 (Sport, Arts and culture ve benzerleri).
- Tür payları (elenmeyenler): diğer %24,1, çatışma %12,1, kaza %7,5, salgın %7,0 (çoğu 2020–2021), doğal afet %6,0, terör %5,5, diplomasi %5,0, düzenleme %4,7, seçim %4,6, protesto %4,5. Model maddelerin %19,9'unu önemli dedi.
- Nadir türler (G-825 ikinci tur): 4.749 maddenin 3.101'i (%65) ikinci cevapta aynı türü aldı, 1.648'i "belirsiz" yazıldı (bütün maddelerin %1,4'ü). Örneklere göre belirsizlerin çoğu sınırda haber: aday gösterme, bakan olmayan görevlilerin istifası, hükümet kurma görüşmeleri.

Başlıklar:

- Eski istemle sınıflanmış 7.508 başlık batch ile istem 5'e geçti (77 istek). Nadir tür alan 93 başlığın 20'si doğrulandı, 73'ü "belirsiz" (%78; Wikipedia'da %35). Belirsizlerin çoğu bir hükümet değişikliğinin ardından gelen haberler (atama, yorum, istifa çağrısı). Kural Yağız'ın tarifi gibi çalışıyor; oran canlı taramalarda da yüksek kalırsa bu türlerin istem örnekleri gözden geçirilir.
- Kayıtta ön filtrenin elediği başlık 285 / 8.069 (%3,5; filtre 19.12'den beri yeni satırlara uygulanıyor).

Maliyet (harcama defterleri; plandaki tahmin doldurma için yaklaşık 10 $):

- Wikipedia doldurması 10,32 $ (1.219 istek, ikinci tur dahil); 1.000 madde başına yaklaşık 0,09 $.
- Başlıkların yeniden sınıflanması 1,15 $ (tek seferlik), doğruluk ölçümü 0,08 $, taramalar 0,04 $. Aralık toplamı 11,58 $.

Gözlemler:

- Batch sırası: Google aynı anda 8 işten fazlasını (yaklaşık 3 milyon belirteç) kabul etmedi (429 "quota"). Kalan günler sonraki çalışmada gitti, kayıp olmadı; o çalışmalar tasarım gereği kırmızı bitti.
- Batch beklenenden hızlı: 50 istekli işler 1,5 saatten kısa sürede, ikinci tur işleri dakikalar içinde bitti (sınır 24 saat).
- Flex öğleden sonra ve akşam yavaş: 14:14 ve 18:15 UTC taramalarında 3 dakikalık süre doldu; yeni başlıklar (41 ve 176) bekleyen kaldı, sonraki taramada batch'e gitti, tarama kırmızı bitti. Sürerse `HABER_MODEL_DAKIKA` büyütülür (Actions dakikası harcar).

## 19.12: Wikipedia olayları kütüphanede ayrı kaynaktır; konu başlığının ardışık günleri tek olaydır (G-799)

- Ne: Gece işi Wikipedia olay kaydını (`wiki_log`) okur; `event_pack.wiki_events` tür × bölge × iş günü başına en çok bir olay yazar (`source` = `wikipedia`, `headlines` 0, `size` o günün madde sayısı). Hafta sonu maddesi pazartesiye düşer. O günün bütün maddeleri bir önceki iş günü de aynı tür ve bölgede görülen bir konu başlığının (`topics`) altındaysa gün yeni olay değildir: aynı konunun ardışık günleri tek olaydır, olay ilk gündür. Başlıksız madde (%42) kendi gününde sayılır.
- Neden ayrı satır: tablo ya da haber olayına katılsaydı `headlines` (haber teyidi) ile Wikipedia maddesi karışırdı; ayrı kaynak, istatistikte hangi kaynağın kullanılacağını seçmeyi sağlar. Bedeli: aynı olay birden çok kaynakta ve bölgede görünebilir; gün sayan tüketici kaynak ve bölge üstünden tekilleştirmelidir.
- Neden ömür sınırı yok: gerçek kayıtta konu zincirleri kısa (ortanca 0, %99'u en çok 3 iş günü, en uzunu 14); 7 günlük sınır olay sayısını değiştirmedi.
- Önem bayrağı süzgeç değildir (G-798). `diger`, `belirsiz`, elenmiş ve katalogda olmayan türler girmez.
- Korku günü denetimine (`quiet_fear_days`) girmez: kayıt hemen her gün bir çatışma maddesi taşır; denetim haber kaydının kaçırdığı olayı arar ve ölçülen sayısı değişmesin.
- Kayıt yoksa ya da özeti tutmuyorsa kütüphane bu olaylar olmadan yazılır, neden çıktıya girer. İndirme başarısızsa o gece kütüphane güncellenmez (haber arşivindeki gibi): yoksa 57 bin satır bir gece kaybolup ertesi gece geri gelir.
- Ölçüm (19.12, gerçek kayıt): 114.763 madde, katalog türlü 79.384; tür × bölge × gün 59.036, konu zinciri birleşince 57.154 olay. En sık: çatışma 6.876, kaza 6.228, terör 4.649, diplomasi 4.468. Nadir türler: darbe 321, temerrüt 130, banka batması 63, hükümet değişimi 1.977, seçim 3.331. Kütüphaneye ek ~0,3 MB; okuma ve hesap ~1 sn.
- Bilinen sınırlar: aynı olay farklı bölge etiketleriyle ayrı satır olabilir; bölgeler arasında konu zinciri kurulmaz. Maddelerin metni kütüphaneye girmez (CC BY-SA 4.0; programda gösterme kapsam dışı).

## 19.12: Haber olay türleri İlişki istatistiğinde neden olur; geçmişleri olay kütüphanesinden (Wikipedia + başlıklar) gelir (G-782)

- Ne: Programın kendi kurduğu hizalı tabloya `haber:<tür>` sütunları girer: indirilmiş olay kütüphanesinin `haber` ve `wikipedia` satırlarından iş günü başına olay sayısı. `events.library` sayı sıfırdan büyükse o günü o türün olayı yazar; tür olay listesinde (İlişki istatistiği) neden olarak seçilebilir, `step.MIN_SAMPLE` (30) günden azı "yetersiz" kalır. Cevabın altında not (`events.NEWS_NOTE`): geçmiş model sınıflamasından gelir.
- Neden kütüphaneden (görevin ilk yazımı "kayıttaki türler" diyordu): haber başlığı kaydı 13.12.2026'da başladı, hiçbir tür aylarca 30 güne ulaşmaz. G-799'dan sonra kütüphanede 2005'ten Wikipedia olayları var; gerçek kayıtta neden olabilen 31 türün 27'si 30 günü geçiyor (kaza 3.618 gün, terör 3.220, seçim 2.383, darbe 312, temerrüt 128, banka batması 62).
- Alınmayan türler: verisi tablodan gelen türler (faiz, makro, sert piyasa hareketi) ve vekil ölçülü jeopolitik türler (GPR: risk, çatışma, tehdit, yatışma; GDELT/UCDP/POLECAT; `jeopolitik:yaptirim`). Aynı tür kodunun iki farklı geçmişi karışmasın diye. Bedeli: Wikipedia'nın çatışma (6.876 olay), tehdit (1.918), yatışma (1.161) ve yaptırım (769) geçmişi neden olarak kullanılmıyor; vekilin yerine Wikipedia'yı koymak ayrı karardır (Yağız'a sorulacak). `yorum:beklenti` olay değildir (G-823), girmez.
- Gece işinin tablosuna girmez: olay kütüphanesi o tablodan kurulur; girseydi haber olayları kütüphaneye iki kez yazılırdı. Aylık olay etkileri paketi (G-787) bu yüzden haber türlerini ölçmez.
- Tablo sürümü 6: eski tablo "eski" görünür ve yeniden kurulur. Sütunlar tablo kurulurken yazılır; paket sonra büyürse yeni olaylar tablo yeniden kurulunca gelir.
- Geleceğe bakmama: olay, kütüphanedeki gününe yazılır (başlık görüldüğü günden sonraya düşmez; Wikipedia maddesi olayın günüdür; hafta sonu pazartesiye). GPR ve GDELT gibi olay gününe hizalıdır; zincir değil olay listesi kullanır.

## 19.12: Haber kaydının eksik günlerinde olay yoksa değer boştur, olay varsa sayı kalır (G-804)

- Ne: Programın tablosundaki `haber:<tür>` sütunlarında (G-782), haber taramasının boşluk kaydındaki (arşivin içerik listesi → `status.gaps`, G-802) dönemlerin değdiği iş günleri, o gün o türde olay yoksa 0 değil boş (NaN) yazılır. Tablo bilgisinde ve `/api/causal/status`'ta `news_gap_days`: bu günlerin sayısı. Boşluk kaydı yoksa tablo eskisi gibidir.
- Neden olay olan gün kalır: sütun Wikipedia ve başlık olaylarının toplamıdır; Wikipedia taramadan bağımsızdır. Boşlukta da görülen olay gerçekten olmuştur; bilinmeyen sadece "olay yok" hükmüdür.
- Gün kuralı: boşluğun başladığı UTC gününden bittiği UTC gününe kadar bütün iş günleri (kısmen eksik günler dahil; temkinli taraf). 15–18.12.2026 kesintisi 4 iş günü yapar.
- Aylık olay etkileri paketi (`effect_pack`) değişmedi: gece işinin tablosunda haber sütunu yok (G-782). Olay etkisi ölçümü taban oranı bütün günlerden alır (koşulsuz), yani boşluk günü "olaysız gün" grubuna konmaz; ayrım sadece gün sayan sütunlarda gerekir.

## 19.12: Çatışma, tehdit, yumuşama ve yaptırımın haber geçmişi vekilden ayrı türdür (G-881)

- Yağız 19.12 önerilen seçeneği onayladı: GPR/GDELT vekil türleri (`jeopolitik:catisma`, `tehdit`, `yumusama`, `yaptirim`) olduğu gibi kalır; Wikipedia ve haber başlığı olayları `jeopolitik:<kod>_haber` türüne yazılır (başlık "… (Wikipedia ve haber)").
- Neden: iki ölçü farklı şeyi sayar (vekil: endeks ya da pay sıçraması; haber: sınıflanmış tek tek olay günleri). Aynı türde birleşseler örnek sayısı şişer ve sonuç hangi ölçüden geldiği bilinmeden okunurdu. Ayrı türde ikisi de seçilebilir ve karşılaştırılabilir.
- Haber sınıflaması temel kodu kullanmaya devam eder (`_haber` kodu sınıflama listesinde yok); kütüphanede `events.news_kinds()` temel kodu `_haber` türüne çevirir. Gerçek kayıtta (19.12) bu türlerin haber olayı: çatışma 6.876, tehdit 1.918, yumuşama 1.161, yaptırım 769.
- Tablo sürümü 8: program tabloyu bir kez yeniden kurar.

## 19.12: Veri karnesi boşluğu 10 iş gününden, şüpheli günü fiyat oranından ölçer; uyarısı gece işini kırmızı yapmaz (G-882)

- Yağız 19.12: haberden sonra sıra istatistik ve veri işleme; ilk iş her serinin hazırlık karnesi (sıra G-882 → G-883 → G-884).
- Boşluk eşiği 10 iş günü (`panel.MAX_FILL_DAYS` 5 değil): gerçek tabloda 1.200 kapanışın 223'ünde en uzun boşluk 6 iş günü, neredeyse hepsi Japonya'nın uzun tatilleri ve bayramlar. 5'le 259 sütun uyarı verirdi ve gerçek kesintiler (GBPTRY=X 617, BGEO.L 271, PGSUS.IS 61, PL=F 55 iş günü) gürültüde kaybolurdu. Not: `asof_close` 6 günlük tatilde bir günü boş bırakır.
- Şüpheli gün `quality` ile aynı eşik (tek günde ×3 ya da ÷3), tatil boyunca önceki işlem gününe göre. Tahvil getirisi serileri (^IRX, ^FVX, ^TNX, ^TYX) hariç: sıfıra yakın getiride oran anlamsız (^IRX 69 yanlış alarm veriyordu).
- Karne uyarısı iş akışını kırmızı yapmaz: boş ya da bayat seri veri sorunudur, gece işinin hatası değil; özet ve `veri-karnesi.json` gösterir.
- Gerçek tablo (19.12): 39 uyarı, 9 bilgi (POLECAT 2024'te bitti, UCDP gecikmeli). Öne çıkanlar: LIN.DE 2007'de iki listeleme karışmış (207 şüpheli gün; G-884'te ele alınacak); `enflasyon:cpi_us` ve `reel:USD` 25 iş günü bayat (açık bekleyen otomatik makro önerileri güncellemeyi durdurmuştu; #447 birleşti).

## 19.12: Hatalı kapanış sadece hizalanmış tabloda boşaltılır; kalıcı sıçrama kalır (G-884)

- Gerçek tablo (19.12): 247 şüpheli gün (tek günde ×3 / ÷3). 207'si LIN.DE'de (2007-01 … 2008-07 arası iki listeleme karışmış: 32 → 3 → 41 → …). Kalan 40'ı 31 seride kalıcı tek sıçrama: bir kısmı gerçek (FNMA/FMCC 08.09.2008 kamulaştırma, JAL 9201.T yeniden listeleme), bir kısmı düzeltilmemiş bölünme ya da birim değişimi olabilir (CCOLA.IS 2024, eski BIST 2000–2005).
- Kural: sıçrayıp ertesi işlem günü ters yönde aynı ölçüde dönen kapanış ve 60 işlem günü içinde ≥ 3 sıçrama olan dönem (ilk sıçramadan sonuncusuna) tabloda boş. Kalıcı tek sıçrama gerçek olabildiği için kalır; veri karnesi gösterir.
- Neden sadece tablo: depodaki fiyatlar strateji testinin de verisidir; onları değiştirmek ayrı karar ister. İstatistik (İlişki istatistiği, olay kütüphanesi) tablodan okur.
- Geleceğe bakmama istisnası: hata ancak ertesi gün anlaşılır. ×3 sıçrayıp ertesi gün geri dönen gerçek fiyat neredeyse yoktur; seçim yanlılığı ihmal edilebilir. Tablo belgesinde yazılı.
- Tahvil getirileri (^IRX, ^FVX, ^TNX, ^TYX) hiç boşaltılmaz (oran sıfıra yakın getiride anlamsız; G-882 ile aynı liste, `panel.YIELD_SYMBOLS`).
