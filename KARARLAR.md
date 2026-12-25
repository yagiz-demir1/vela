# Kararlar

Her karar için: tarih, karar, neden, değerlendirilen alternatifler.

Eski kararlar `KARARLAR_ARSIV.md`'de (eskiden yeniye). Her çalışmada okunmaz; gerekince Grep ile ara. Koddaki "KARARLAR <tarih>" atıfları da orada olabilir.

## 23.12: SEC zamanı UTC'dir; yeniden okunan SEC satırının yayın zamanı düzeltilir (G-1053)

- **Kanıt:** kayıttaki 575 SEC satırının 11'i, ilk görüldüğü andan sonraki bir zamanı taşıyordu; ham saatler UTC kabul edilince kapanış sonrasına (21:00) ve açılış öncesine (11–13) yığılıyor.
- **Kural:** `news.RETIMED` (yalnız `sec_edgar`) dışında "eski satır değişmez" kuralı aynen. Başlık ve ilk görülme hiç değişmez.
- **Eski satırlar:** 22.01.2027'ye kadar her okuma 22.11'e döner (`REPAIR_FROM`), böylece 30 günü dolan satırlar da zamanlanmış ilk başarılı okumada düzelir; elle iş akışı gerekmez, yeni istek atılmaz (aynı şirket listesi).

## 23.12: Başka bilgisayardan gelen kod, kullanıcı eklemeden dosyaya yazılmaz (G-982)

- **Kapsam:** kendi göstergeler ve kayıtlı stratejiler. Eski formül kartları (`.json`), sanal takip kayıtları ve kaydedilmemiş kod taslağı eşitlenmez.
- **Neden:** bu kod bilgisayarda çalışır. Hesabı ele geçiren biri kod gönderebilirse her bilgisayarda çalıştırmış olurdu. Kum havuzu ikinci engeldir, tek engel değildir.
- **Kural:** yeni ya da değişmiş kod `esitleme.json`'daki bekleyenler listesinde durur; Ayarlar → Hesap'ta Göster / Ekle / Alma. "Hep kabul et" seçeneği yok (arkadaş denemesinden sonra bakılır). Silme ve kaybolan dosyanın aynı kodla geri gelmesi sorulmaz; ezilen ve silinen kod `esitleme_cakisma.jsonl`'a yazılır.
- **Gönderilmeyen kod:** elle kopyalanmış, adsız ya da izin verilmeyen kod gönderilmez, Hesap ekranında nedeniyle yazar ve "Hesaptakini al" onu silmez.
- **Alma:** buradaki kod kalır, o sürüm bir daha sorulmaz, hesaptaki silinmez. Buradaki kod da değişmişse gönderilir ve öbür bilgisayar sorar.
- **Grafik seçimi:** kodu henüz burada olmayan gösterge seçimden düşmez (seçim eşitlenir; düşseydi öbür bilgisayarın grafiğinden de kalkardı).

## 2026-12-23 · Yanlış ölçekli bilanço dönemleri okurken onarılır (G-1090)
- Karar: `data/statement_scale.py` kayıtları her okumada onarır (diskteki kayıt değişmez): toplam varlık ya da ciro komşu dönemlerin yüzde birinden küçükse ve bin/milyonla çarpılınca komşularına oturuyorsa dönem çarpılır; oturmuyorsa kuruluş bilançosu sayılıp bilanço kalemleri boşaltılır.
- Neden: SEC'te şirketin birim yazım hatası ve birleşmeden önceki kabuk şirketin bilançosu aynı sembolde duruyor; PD/DD, borç oranı ve puanı o dönem için anlamsız yapıyordu.
- Sınır: tek başına küçük kalan kâr, nakit akışı, nakit ve borç dokunulmaz (gerçekten küçük olabilir; GILD 2018 4. çeyrek kârı 3 milyon dolar). Bütün dönemleri aynı katla yanlış olan şirket görülmez.

## 23.12: Testlerde tekrar eden iş azdır; birleştirme kuralı ve küçük liste (G-1120)

Yağız 23.12: testleri birleştir, gereksizleri sil, aynı işlemin sonucunu tek değerlendirmede ölç.

- **Ölçüm:** 4.569 Python testinin programa yaptığı 52.493 çağrı argüman ve sonuç özetiyle kaydedildi. Aynı dosyada aynı çağrıyı aynı sonuçla tekrar eden iş, çağrı süresinin %7'si (873 sn'nin 65 sn'si). Bütün çağrıları başka bir testin içinde olan test 88 tane ve toplam 9 sn. 12.12 ve 13.12 denetimlerinin sonucu (belirgin tekrar yok) yeni kodda da geçerli.
- **Asıl kayıp:** üç dosyada toplu testler hazır BIST30 listesiyle çalışıyordu (her istekte 45 sembol indirme ve depoya yazma). Ölçülen kural listeden bağımsız; dört hisselik liste aynı hatayı yakalar.
- **Kural:** (1) Toplu test, tarama ve portföy testleri, liste üyeliğinin kendisini ölçmüyorsa 3–5 sembollük kendi listesini kullanır. (2) İki test aynı çağrıyı aynı girdiyle yapıp sadece farklı alanlara bakıyorsa tek testte birleşir; ikinci testin adı yorum satırı olarak kalır. (3) Ortak çağrı sadece karşılaştırma tabanıysa ve testler ayrı davranış ölçüyorsa birleştirilmez: kazanç istek başına 0,3–0,6 sn, bedeli düşen testin neyi gösterdiğinin bulanması.
- **Silinenler:** başka dosyada aynı çağrıyı yapıp aynı ya da daha fazlasını denetleyen ikizi olan testler (çoğu `tests/kabul` ile sıradan test çifti) ve Streamlit'in kaldırılmasını (G-107, 01.12) bekleyen dört test.
- **Dokunulmayan:** süreç yaşam döngüsü senaryoları (`test_sandbox.py`), sembol tablosu denetimleri (milisaniye), istatistik testleri. Kalan süre tekrar değil sabit bedel: 547 uygulama kurulumu (her biri 0,15 sn, FastAPI yol kaydı), 252 süreç açma ve `score_history` (G-1080 turunda hızlanacak).
- DERSLER'deki "test dosyasına sadece ekleme yapılır" kuralından Yağız'ın açık isteğiyle ayrılındı; birleşen testlerde assert satırları ve yorumları aynen taşındı.

## 2026-12-23 · Makbuzlu yabancı şirket: pay okurken çevrilir, başka para birimli Yahoo kaydı SEC kaydına karışmaz (G-1093)

- **Karar:** `share_counts.SHARES_PER_RECEIPT` (PDD: 4) pay sayısını okurken makbuz sayısına çevirir; gece işi (`as_published=True`) kaynağın sayısını yazar, böylece hiçbir yerde iki kez bölünmez. SEC kaydı olan şirkete Yahoo başka finansal para birimiyle veriyorsa eklenmez; eskiden karışmış kayıt büyüklükten tanınır (toplam varlık ve özkaynak 800 gün içindeki en büyük SEC kaydının 4,5 katından büyük) ve şirketin bütün Yahoo kayıtları okunmaz. OYAKC'nin 2018-12…2020-03 dönemleri (`MIXED_SCOPE`) boş kalemlerle okunur (silinseydi oranlar 2017 yılına dönerdi). PDD'de (`YAHOO_OTHER_MONEY`) Yahoo kaydı hiç kullanılmaz.
- **Neden:** PDD'nin piyasa değeri 4 kat, özkaynağı 7 kat büyük görünüyordu; düzeltme yalnız ısı haritasındaydı, oranlar ve puan yanlış sayıyı görüyordu. Kayıtta dönem başına para birimi yok; eşik 3 olsaydı hızlı büyüyen NBIS (3,1) ve birleşen VMRK (3,2) de atılırdı.
- **Sınır:** PDD'de yalnız yıllık dönemler kalır (SEC'te çeyrek yok). Yeni bir 1:N makbuz evrene girerse tabloya elle eklenir. Kur 4,5'ten küçük olan para biriminde (ör. İsviçre frangı) eski karışma büyüklükten tanınmaz; yenisi `_load`'da önlenir.

## 23.12: "Şimdi güncelle"de hesap sırayla, Yahoo beklemesi birlikte; dosyaların değişmeyen kısmı yazılmaz (G-1081)

- **Ölçüm:** Yağız'ın bilgisayarında 1.204 sembol 10 dk 6 sn (503 ms/sembol). Bulutta Yahoo'nun 0,25 sn'lik cevabı taklit edilince ana dal 454–503 ms/sembol verdi (aynı sayı). Bunun 340 ms'si bizim işlememizdi: paketin 27 yıl dosyasını okuma 125, önbellek CSV'sini baştan yazma 77, haftalık/aylık mum 51, depo yazma 30, önbellek okuma 28.
- **Yapılan iş azaltıldı, sonuç aynı:** paketten isteğin yılı okunur (dikiş karşılaştırmasına üç gün yetmezse önceki yıl, o da yetmezse hepsi); önbellek CSV'sinde yalnız değişen son satırlar yerinde yazılır (son ortak satır yeniden biçimlenip dosyadakiyle bayt bayt karşılaştırılır; tutmazsa, 400'den çok satır değiştiyse ya da sütun, tür, saat değiştiyse dosya baştan yazılır); haftalık/aylık dönemler günlerden doğrudan bulunur (toplamalar pandas'ın aynı gruplama işlevleri); önbellek Arrow ile okunur (düz dosya değilse pandas). Her birinin eski hâli `tests/test_hiz_g1081.py`'de referans olarak durur.
- **Hesap sıraya sokuldu:** dört iş parçacığı aynı anda pandas işi yapınca birbirini bekletiyor (yorumlayıcı kilidi): tek başına 88 ms süren iş 231 ms sürüyordu. "Şimdi güncelle" işçisi hesabı bir kilitle sırayla yapar, kilidi yalnız Yahoo beklenirken bırakır (`data/turn.py`); bölünme geçmişi isteği ve meşgul dosya beklemesi de sırayı bırakır. 4 işçiyle 91–96 ms/sembol. İşçi sayısı 4 kaldı: 8 işçi 67 ms veriyor ama Yahoo'ya eşzamanlı isteği ikiye katlar.
- **Yapılmayan:** depo dosyası değişmediyse yazmayı atlamak (okuyup karşılaştırmak yeni gün geldiğinde kayıp; kazanç en çok 9 ms ve dosya zamanına bağlı tazelik kuralı değişirdi). Yahoo'ya toplu sorma: ayrı görev, gerçek Yahoo ile doğrulanmadan yapılmaz.
- **Windows:** hedef dosyayı başka program tutuyorsa yerine koyma 1,55 sn'ye kadar yeniden denenir (`atomic.replace_patiently`); yine olmazsa sembol işin sonunda bir kez daha güncellenir. "Erişim engellendi" (5) hem tutulan hem salt okunur hedefte gelir: yalnız hedef varsa ve salt okunur değilse beklenir. Diğer işletim sistemlerinde ve gerçek izin hatasında beklenmez. İşin sonunda 100'den çok sembol aynı hatayı verdiyse (ör. yazılamayan klasör) hiçbiri yeniden denenmez: Yahoo'ya boşuna ikinci tur yapılmaz (kod incelemesi bulgusu).

## 23.12: Vergi ve fon gideri ana sonucu değiştirmez, yanına yazılır (G-1100)

- **Karar:** Vergi ve yıllık fon gideri motorun sermaye eğrisine girmez; `engine/tax.py` aynı eğriden "sonrası" değerini hesaplar ve sonuçta ayrıca yazılır. Varsayılan kapalı (oranlar 0). Oranlar elle girilir (Almanya: 26,375; hisse fonunda muaf pay 30).
- **Neden:** Vergi kişiye ve ülkeye göre değişir; ana metrikler, şans testi ve kayıtlı eski sonuçlar herkes için aynı ve birbiriyle karşılaştırılabilir kalmalı. Vergi asıl olarak al-tut ile farkı değiştirir (al-tut vergiyi sona erteler), bu yüzden ikisi yan yana yazılır ve dönem sonunda ikisi de satılmış sayılır.
- **Kural:** Almanya'daki banka kesintisi: kazanç satışta vergilenir, yıl içinde zarar mahsup edilir (fazla kesilen geri gelir), yıl zararı sonraki yıllara taşınır; nakit faizi tam vergilenir. Fon gideri yalnız alım pozisyonunda, takvim gününe göre.
- **Sınır:** Yıllık vergisiz tutar (hesap büyüklüğü yok) ve biriktiren fonların ön vergisi (Vorabpauschale) yok; pozisyondayken boşta kalan payın faizi satışa kadar ertelenmiş sayılır; sonuç başka para biriminde ölçülüyorsa nakitteyken oluşan kur farkı faiz gibi vergilenir. Açılışla işlem yapan stratejide her satış ayrı görülür (yarım günlük adımlar); "ertesi gün açılışı"nda satış, işlemin yapıldığı güne yazılır. Toplu test, portföy ve araştırma oturumu G-1101'de.

## 23.12: BIST tavan/taban eşiği tarihe göre; 2015 öncesi eski yaklaşım kalır (G-1102)

- **Sorun:** Kural her yıl için %9,5 eşiğini kullanıyordu. Günlük sınır 30.11.2015'te (tek seans, BISTECH) %20 oldu, 13.03.2020'de (duyuru 2020/20) %10'a indi. Aradaki yıllarda %10'luk hareketler yanlışlıkla kilit sayılıyordu (hata kötümser yönde).
- **Karar:** `market_rules.LIMIT_CHANGES`: 30.11.2015'ten itibaren eşik %19, 13.03.2020'den itibaren %9,5. Eşik işlemin yapıldığı güne göre seçilir.
- **2015 öncesi:** Sınır seans başına %10'du ve baz fiyat önceki seansın ağırlıklı ortalamasıydı; günlük veriden kilit tam bilinemez (ikinci seansta kilitlenen hisse günlükte ~%10 görünebilir). Eski yaklaşım (%9,5 ve günün ucunda kapanış) bırakıldı; gün içi veri olmadan daha iyisi ölçülemez.
- **Etki (gerçek veri, 82 hisse, 2015–2020):** kilitli sayılan gün 136 → 87; 20/10 kırılım +0,15, sert yükseliş takibi +0,14 puan/yıl; 80 hissenin 7'sinde 1 puandan fazla. Kayıtlı eski sonuçlar yeniden hesaplanmaz.
- **Sınır:** Eşik yalnız tarihe bağlıdır; o yıllarda daha dar marjla işlem görmüş olabilecek pazarlar (ör. Yakın İzleme) ayrı tutulmaz. Verimizde (82 hisse, 2015–2020) artık kilit sayılmayan 49 günün hareketi %9,5–%18,8 arasına dağılıyor, %10'da yığılma yok: bu hisselerde %10 sınırı izine rastlanmadı.
- Yeni bir sınır değişikliği olursa tabloya bir satır eklenir.

## 2026-12-23 · ABD net kârı adi pay sahiplerine düşen kâr etiketinden de okunur (G-1094)

- **Karar:** `NetIncomeLoss` (ve azınlık payı ayrılabilen `ProfitLoss`) yoksa ya da daha geç verildiyse net kâr `NetIncomeLossAvailableToCommonStockholdersBasic` etiketinden alınır. `RECORDS_VERSION` 8: SEC kayıtları bir kez yeniden indirilir.
- **Neden:** 23.12'de SEC verisine bakıldı: TGT 2013–2017, TMO 2014–2023, EW 2010–2021, PAYX 2017–2023 gelir tablosunda yalnız bu etiketi vermiş. 73 şirkette 594 çeyrekte F/K, marj ve ROE boştu; şirketler o günlerde faktör testinden ve taramadan düşüyordu.
- **Sınır:** bu tutar imtiyazlı pay temettüsü düşülmüş kârdır; imtiyazlı payı olan şirkette (PCG) net kârdan yaklaşık %1 küçüktür. WAT 2010–2013 ve HPQ 2008 hâlâ boş (başka etiket).

## 2026-12-23 · Yedek kaynağın eski endeks listesi yeni değişiklikleri geri almaz (G-1210)

- **Neden:** 21.12.2026'da NASDAQ-100'ün yıllık değişikliğinde Nasdaq listesi zaman aşımına uğradı, stockanalysis değişiklikten önceki listeyi verdi. Bot beş giriş ve beş çıkışı görmedi, hata da vermedi. Değişiklik elle yazıldıktan sonra aynı durum tekrarlansaydı bot eski listeyi geri önerirdi.
- **Karar:** (1) Yedek kullanıldıysa birinci kaynak, bütün listeler okunduktan sonra bir kez daha denenir. (2) Yedek, son 30 günde kaydedilmiş bir girişi ya da çıkışı geri alamaz (`recent_events`); öneride yazar. (3) Birinci kaynak okunamadıysa ve iki bağımsız yedek aynı listeyi vermiyorsa liste "doğrulanamadı" yazar; üç ayrı çalışma günü üst üste olursa iş akışı en sonda kırmızı olur. Gün sayacı iş önbelleğindedir, depoya yazılmaz. (4) NASDAQ-100'e giren ya da çıkan S&P hissesinin grubu (NASDAQ / NYSE) kendiliğinden taşınır.
- **Ölçüm:** Nasdaq 18.12.2026'dan beri iş akışının her çalışmasında zaman aşımına uğruyor (17.12'ye kadar çalışıyordu); bu yüzden NASDAQ-100'e üçüncü kaynak olarak Wikipedia eklendi.
- **Bilinen sınır:** Yedek eskiyken gerçek bir değişiklik ilk iki gün görülmeyebilir; üçüncü gün kırmızı olur. Tek kaynağı olan listelerde (MDAX, S&P 100, S&P 500) bu denetim yoktur.

## 2026-12-23 · Yahoo'nun geçici boş verdiği gün kendiliğinden dolar (G-1197)

- **Ölçüm:** 13 günün 295 gerçek veri kontrolü ve ham Yahoo cevabı: biten günün kapanışı borsanın yerel gece yarısı civarında boşalabiliyor (satır var, kapanış boş; yfinance satırı atar). BIST, XETRA, Londra hisselerinde 08–11 UTC arasında doluyor; ABD hisselerinde ve endekslerde ertesi seansta da boştu. Her gece olmuyor.
- **Hata:** boş günden sonraki gün kesinleşince indirme ondan başlıyordu; boş gün Yahoo'da dolsa da bilgisayara hiç gelmiyordu. Sabah borsadan önce açılan sembolün aralığı da "indirildi" sayılıyordu.
- **Karar A:** önbellekteki son günden geriye 30 gün (`GAP_DAYS`) içinde eksik hafta içi gün varsa indirme ilk eksikten önceki günden başlar. İstek sayısı artmaz. Kaynak son kesin günü boş veriyorsa ölçek daha eski bir günle karşılaştırılır; eskiden bütün geçmiş yeniden iner ve saklı gün silinirdi.
- **Eldeki günler değişmez:** istek geriden başlasa da parçadan yalnız son kesin gün ve sonrası ile eksik günler alınır (`_new_rows`). Eksik gün, iki yanındaki günler önbellektekiyle aynıysa alınır: eski günler başka ölçekteki gece paketinden gelebilir. Önbellekten geride biten parça (kaynak kapalı, paket eski) ölçek değişti saydırmaz.
- **Karar B:** son bitmiş hafta içi gün eksikse 6 saat arayla yeniden istenir (`MISSING_RETRY`). Tatil ayırt edilemez: açılan sembol başına günde en çok 3 boş istek. Son günü 7 günden eski sembolde (işlemi durmuş) istenmez.
- **Seçilmeyen yol:** boş kapanışı Yahoo'nun "son fiyat" alanından doldurmak: açılış ve hacim eksik kalır, kapanışla aynı olduğu ölçülmedi.
- **Bilinen sınır:** 30 günden eski delik ancak geçmiş baştan inince (temettü, bölünme) dolar. Kaynağın sonradan sildiği kesin gün önbellekte kalır (gece işi de böyle davranır). Paketin son günü Yahoo'da boşken `pack_first` dikişi denetleyemez (eskiden beri böyle): tam o gün temettü varsa temettü kadar sıçrama kalabilir.

## 2026-12-23 · Sonuç geçmişinde zayıf atölye denemeleri gizlenir, eski eğriler sıkıştırılır (G-1200)

- **Karar:** Atölye denemesi listede "umut veren" sayılır: Sharpe'ı al-tut'unkinden yüksek, en az 3 işlemi var ve geleceğe bakmıyor (`store.promising`). Gerisi "zayıf"tır ve "Zayıfları göster" işaretlenmedikçe listelenmez. Hiçbir kayıt silinmez; işlem listeleri de durur.
- **Neden:** 23.12'de Yağız'ın veritabanında 1.083 sonuçlu deneme vardı; hepsi listelenince işe yarayanlar kayboluyor. Şans testinin kararı bütün denemelerle birlikte hesaplandığı için liste açılışında kullanılamayacak kadar pahalı; bu kural tek satırdan okunur.
- **Sıkıştırma:** G-906'dan önceki adayların eğrileri sonucun içinde sıkıştırılmamış duruyordu (aday başına ~150 KB). `store.compress_old` açılışta arka planda bugünkü biçime geçirir: önce veritabanı kopyası (`sonuclar.sqlite.yedek-g1200`), her aday geri açılıp eskisiyle birebir karşılaştırılır, farklıysa olduğu gibi kalır; yarıda kesilirse sonraki açılışta sürer.
- **Uyarı:** Kayıt dosyası 500 MB'ı geçince Sonuç geçmişi yalnız uyarır.

## 2026-12-23 · Kaldıraç, vadeli ve opsiyon yalnız kodda, katman listesi olarak (G-1220, G-1221, G-1222)

- **Karar:** Kod `[spot(..), vadeli(..), opsiyon(..)]` döndürür; hepsi tek hesapta günlük izlenir (`engine/layers.py`). Hazır kalıplara girmez (Yağız 23.12: aylara bölünmüş tablolar istemiyor). Eski stratejilerin yolu ve sonucu değişmedi.
- **Vadeli:** ayrı vade fiyatı yok; günlük kazanç fiyat değişimi eksi faizdir. Üç ayda bir geçiş maliyeti ve günlük kapanışta teminat denetimi vardır; gün içi çağrı görülmez.
- **Opsiyon primi tahmindir:** Black-Scholes, oynaklık endeksi (VIX, VXN; DAX'ta 0,76 · dünkü VIX + 0,33 · 20 günlük oynaklık) ve kullanım fiyatına göre düzeltme. Ücretsiz geçmiş opsiyon fiyatı yok. Günlük motor gerçek endekslerle: PPUT 7,48 / 7,42, BXY 9,43 / 9,55, BXM 6,73 / 5,72, BXN 7,94 / 8,19 (yıllık yüzde); 90 günlük opsiyonlu CLL 8,46 / 6,83, bu yüzden 45 günden uzun vadede uyarı yazar.
- **Boştaki para bu stratejilerde hep faiz kazanır:** vadelinin fiyatında faiz vardır; faizsiz ölçüm kaldıracı bedava gösterirdi.
- **Bilinen sınır:** hangi haftanın vadesinin seçildiği sonucu yılda 1–3 puan oynatabilir. Risk penceresi, vergi, çapraz test ve sanal takip katmanlı stratejide kullanılamaz.

## 23.12: Toplu okuma havuzları kalır, hesap sıraya girer; sıra hiçbir şeyi kilitlemez (G-1082)

- **Ölçüm:** sekiz iş parçacığı aynı anda pandas işi yapınca tek sıradan yavaş (yorumlayıcı kilidi): BIST100 puan sıralaması havuzla 3,7 sn, tek sırayla 1,8 sn. Havuz yine de gerekli: kaydı olmayan şirketin finansalları ve eskimiş sembolün fiyatı ağdan gelir, sembol başına ayrı istek.
- **Karar:** havuzlar ve işçi sayıları kalır; her havuz işini `turn.taking_turns` ile verir: hesap sırayla, bekleme birlikte. Sıra şu noktalarda bırakılır: Yahoo isteği ve istek sınırı (`yahoo_errors.download`), bölünme geçmişi, finansal kaynak (`fundamentals_pit._load`), gece hazırlanan BIST finansal dosyasının indirilmesi (`finansal_gece.prepared`), verilen fiyat kaynağı (`loader.load_prices`, testler ve betikler), meşgul dosya, dolu sembol kilidi ve finansal kayıt kilidi (`turn.acquire_patiently`).
- **Seçilmeyen yollar:** (1) havuzu kaldırıp sırayla okumak: kayıtsız 100 şirkette ya da internet yokken 8 kat yavaş. (2) "Ağ gerekir mi" diye önceden bakıp yalnız gerekenleri havuza vermek: karar kaydın içindeki sürüm alanına bağlı, her kaydı iki kez ayrıştırmak kazancın bir kısmını geri alır.
- **Sıra bir kilit değildir:** bekleme bitince 10 sn içinde geri alınamazsa iş parçacığı sırasız sürer (`RETURN_SECONDS`). Süre olağan kuyruktan uzun olmalı (sekiz işçide sıra yedi hesabın ardından gelir): ilk hâli 1 sn idi, GitHub'ın yüklü makinesinde işçiler sırasız kalıp aynı anda hesap yaptı (test düştü). Gerekçe: sırayı tutan iş parçacığı, bekleyenin tuttuğu başka bir kilidi bekleyebilir (ör. iki sembolün ortak kur serisi indirilirken); sıra şart olsaydı iki taraf sonsuza kadar beklerdi. Böyle bir durumda olay başına en çok 10 sn kaybedilir, sonuç değişmez; bilinen ortak kilitler (sembol kilidi, finansal kayıt kilidi, hazır dosya kilidi) zaten sıra bırakılarak beklenir. Her havuzun sırası ayrıdır: istekler birbirini beklemez.
- **Yeni havuz yazarken:** işi `taking_turns` ile ver; içinde ağ ya da uzun kilit beklemesi varsa o noktayı `out_of_turn` / `acquire_patiently` ile işaretle. İşaretlenmeyen bekleme sonucu bozmaz, yalnız o beklemeyi sıraya sokar (yavaşlatır).

## 2026-12-23 · Çeyreklik amortisman yoksa FAVÖK son yıllık amortismanla tahmin edilir (G-1195)

- **Karar:** Son 12 ayın FAVÖK'ü hesaplanamıyor ama faaliyet kârı biliniyorsa FAVÖK = son 12 ayın faaliyet kârı + son yıllık rapordaki amortisman (yıllık FAVÖK − yıllık faaliyet kârı) (`fundamentals_pit._estimated_ebitda`). Yalnız SEC kayıtlarında yapılır (orada FAVÖK = faaliyet kârı + amortisman; Yahoo'nun FAVÖK'ü faaliyet dışı kalemler de içerir). Yıllık rapor en çok 4 çeyrek eski olabilir; yıllık amortisman da yoksa değer boş kalır. Durum `estimated` ile işaretlenir; Finansallar grafiği tahmini günleri noktalı çizer, yıllık kesin değeri dolu nokta yapar.
- **Neden:** 23.12 SEC verisinde 608 ABD şirketinin 88'inde çeyreklerin %10'undan fazlasında amortisman standart kalemle yok (MSFT, CSCO, LMT); 43'ünde yıllık rapor veriyor. FD/FAVÖK ve FAVÖK marjı yılda 9 ay boş kalıyor, şirket bu oranlarla yapılan tarama ve faktör sıralamalarından düşüyordu.
- **Ölçüm:** Çeyreklik amortismanı bilinen şirketlerde 18.941 dönemde tahmin ile gerçek FAVÖK farkı: ortanca %0,9, %90'ında %6,4'ün altında, %1'inde %38'in üstünde; ortalama sapma −%0,9.
- **Bilinen sınır:** Tahmin tarayıcıya, puana ve faktör testine kesin değer gibi girer (ayrı işaret yok). 45 şirkette (çoğu sigorta ve finans) yıllık amortisman da olmadığından oran boş kalır.

## 23.12: Puanlama kuralı tek yerde, gün anahtarıyla; eski yol testte referans (G-1083)

- **Ölçüm:** puan geçmiş testinde sürenin %90'ı (14,6 sn'nin 13,2 sn'si) her gün ayrı kurulan günlük puan tablosuydu: 167 gün × 8 ölçü × her sektör için ayrı Python çağrısı.
- **Karar:** kural `score._score_rows` içinde tek kez yazılır; satırlar (gün, hisse), sıralama ve sayım "gün", "gün + sektör" ve "gün + ayrı tutulan" anahtarlarıyla tek seferde yapılır. `score_table` (bugünkü sıralama) aynı işlevi tek günle çağırır: kuralın iki kopyası yok, biri değişip öbürü unutulamaz.
- **Sonuç aynı:** eski kodun kopyası `tests/test_hiz_g1083.py` içinde referanstır (`reference_score_table`, `reference_score_history`); yeni yol onunla son basamağa kadar karşılaştırılır. Puanlama kuralı bilerek değiştirilirse referans da aynı kurala göre güncellenir.
- **Seçilmeyen yol:** günlük tabloyu olduğu gibi bırakıp geçmiş için ikinci bir kopya yazmak: bugünkü sıralamanın kodu hiç değişmezdi ama kural iki yerde dururdu.
- **Kalan süre:** isteğin kalan 2,3 sn'si liste okuma (1,5 sn) ve ölçülerin hazırlanması (0,4 sn); bu görevde dokunulmadı.

## 23.12: Gün seçilmeyen test 01.01.1995'te başlar; eski yıllar veride kalır (G-1162)

- **Karar (Yağız, 23.12):** `history.TEST_START = "1995-01-01"`. DAX, NASDAQ-100, S&P 500, FTSE 100 ve Nikkei'nin 1985-1987'den başlayan verisi silinmez: kod bütün geçmişi görür (göstergeler ısınır), ölçüm, al-tut ve şans testi 1995'ten başlar. Bedeli: 1987 çöküşü varsayılan testte görünmez.
- **Nerede:** atölye ve parametre arama (gün oturuma yazılır, ekranda "Başlangıç günü" satırı), tek test, karşılaştırma, toplu ve çapraz test, strateji karması (sonuçta not). Öteki semboller ve kur çevrimli ölçüm zaten 2000'den başladığı için değişmez. Faktör testi finansal oran ister, endekslerde çalışmaz.
- **Elle değiştirme:** atölye ve parametre aramada "Başlangıç günü", tek testte "Başlangıç". Daha eski bir gün yazılınca o günden ölçülür. Bitiş ya da final sınırı 1995'ten önceye alınırsa varsayılan uygulanmaz.
- **Kayıtlı sonuçlar** değişmez: eski oturumun günü boş kalır. Şans testinin yöntemi de değişmez: her deneme kendi haftalarıyla, ortak takvimde ölçülür. Aynı kod 1987'den ve 1995'ten denenirse iki deneme sayılır; birlikte örneklendikleri için çıta az yükselir. Hazır şablonlar bu endekslerde 1995'ten bir kez daha denenir.

## 23.12: Oranlarda tek nakit tanımı, günün kuru, finans şirketinde nakit verimi yok (G-1240…G-1243)

- **Serbest nakit akışı** her kaynakta işletme nakdi + yatırım harcamasıdır. İş Yatırım'ın hazır satırı (4CB) bütün yatırım faaliyetini sayar: THYAO 2025'te 41 yerine 109 milyar TL.
- **Kur:** piyasa değeri her gün o güne kadarki son kurla tablonun parasına çevrilir. Tablonun kalemleri çevrilmez: F/K ve PD/DD oran olduğu için aynı sonucu verir, ama kalem çevirmek dönem ortalama kuru isterdi.
- **Finans şirketinde fcf_verim boştur:** nakit akışı müşteri parasını içerir (LGEN %27, HNR1 %19 ile sıralamanın başındaydı). KCHOL, SAHOL, GSDHO, DOHOL, BRK-B, 6178.T, 4755.T ve 8267.T banka ya da sigorta konsolide ettiği için elle eklendi. Bedeli: CME, SPGI, PYPL, DB1, LSEG de bu oranda sıralanmaz.
- **Düz mumlar** silinmez, uyarı verilir: kapanışla çalışan stratejilerde o yıllar geçerlidir.

## 2026-12-23 · Kodda verilen oynaklık gerçekleşen oynaklık sayılır, 1,15 ile endekse çevrilir (G-1280)

- **Hata:** `opsiyon(..., oynaklik=g.hv(30))` değeri hiç düzeltilmeden prime giriyordu; oynaklık endeksi yolundaki kullanım fiyatı düzeltmesi yoktu. Satım opsiyonu ucuz, satılan alım opsiyonu pahalı çıkıyor, korunma stratejisi yılda 2–7 puan fazla iyi görünüyordu. Oynaklık endeksi olmayan bütün semboller (hisseler, FTSE, Nikkei, BIST, emtia) etkileniyordu.
- **Karar:** kodun verdiği değer 1,15 ile çarpılıp oynaklık endeksi yerine konur; sonra iki yol aynıdır (`strike_vol`). Kod kendi çarpanını yazmaz.
- **Ölçüm (gerçek Cboe endeksleri, yıllık getiri, hesap / gerçek; yalnız `g.hv(30)`):** PPUT 8,04 / 7,42, BXY 8,29 / 9,55 (1990'dan); PPUT 6,01 / 5,86, BXY 6,50 / 6,75 (2000'den); BXM 5,85 / 5,72; BXN 8,35 / 8,19. Düzeltmesiz PPUT 10,97 / 7,42 ve 9,05 / 5,86. S&P 500'de 2000'den beş strateji, oynaklık endeksli hesaptan en çok 0,7 puan farklı (önce 1–6,4).
- **Seçilmeyen yollar:** (1) 1,20–1,25: S&P 500'e yakın ama NASDAQ-100, DAX ve altında satım opsiyonunu 1–3 puan pahalı yapıyor. (2) Kısa ve uzun dönem oynaklığın karışımı: daha karmaşık, 28 denemede daha iyi değil.
- **Bilinen sınır:** hissede gerçek opsiyon fiyatı yok; not bunu yazar. Kanıt dolaylı: ABD hisselerinde başa baş opsiyonun oynaklığı hissenin oynaklığının 1,02 katı, %5–20 aşağıdaki satım opsiyonu 6,4 puan daha oynak fiyatlanıyor (Xing, Zhang, Zhao 2010; 1996–2005). DAX'ta 2000–2004 için VDAX verisi yok, prim o yıllarda olasılıkla düşük.

## 23.12: Site kipi tek ayarla açılır; kişileri program değil kutular ayırır (G-1300)

- **Karar:** Program tek kullanıcılı kalır. Sitede her kişinin kendi kutusu (Docker) vardır; `VELA_WEB_ADRESI` programa hangi adresin arkasında olduğunu söyler. Giriş denetimi kutunun önündeki kapıdadır, kutu giriş sormaz: port açılmaz.
- **Neden:** kayıtlar ve bellekteki önbellekler tek kişiye göre yazılmış; program içinde kullanıcı ayırmak ~25 dosyaya dokunur ve unutulan tek yer başkasının verisini gösterir.
- **Kendi sayfa denetimi** sitede Host ve Origin'i ayardaki adresle karşılaştırır, isteğin şemasına ve `X-Forwarded-*` başlıklarına bakmaz (kapı http ile iletir). Yanlış yazılmış adreste program açılmaz; ayar yokken dış ad dinlenmez.
- **Veri paketini** sunucu indirir, kutular salt okunur görür. İndirme 10001 kullanıcısıyla çalışmalı: dosyalar 0600 yazılır, okunamayan paket hatasız Yahoo'ya düşer.
- **Bilinen sınır:** Cloudflare cevabı en çok 125 sn bekler; 500 hisselik toplu testin ilk çalışması 145 sn sürebilir. Çözümü G-1345.

## 23.12: Kapı hesap jetonu saklamaz; site iznini jetonsuz sorar (G-1315)

- **Karar:** Kapı şifreyi Supabase'e sorar, kimliği öğrenir ve hesap oturumunu hemen kapatır. Tarayıcıya yalnız imzalı kimlik çerezi (30 gün) verilir. Site izni günde bir `site_izni(kisi)` işleviyle sorulur; işlev jeton istemez, yalnız evet ya da hayır döner.
- **Neden:** izni kişinin jetonuyla sormak, jetonu 30 gün bellekte (kapı her yenilendiğinde herkes çıkar) ya da çerezde (çalınan çerez hesabı da verir) tutmayı gerektirirdi. İşlevin bedeli: bir hesap kimliğini bilen, o hesabın site izni olup olmadığını öğrenebilir; kimlikler tahmin edilemez.
- **Kutunun adresi** yalnız çerezdeki kimlikten kurulur (`kutu-<kimlik>`), eşleme tablosu yoktur. Kutuya izinli başlıklar gider; kutunun çerez ve önbellek başlıkları tarayıcıya geçmez, çünkü kutuda kişinin kodu çalışır ve bütün kutular tarayıcıda aynı adrestir.
- **Eski sekme:** sayfa kutusunun işaretini her istekte yollar; uymayan istek 409 alır. İşaretsiz değiştirme isteği de geçmez.
- **Dil (Yağız 24.12, varsayılan her yerde İngilizce):** giriş sayfaları İngilizce açılır, tarayıcının diline bakılmaz; Türkçe ve Almanca sayfadan seçilir.
- **Bilinen sınır:** şifre değişikliği açık site oturumunu kapatmaz; hesap sunucusuna ulaşılamazsa son olumlu izin en çok 3 gün geçerli kalır.

## 2026-12-23 · Strateji kodunun süreci dosyaya, ağa ve işletim sistemine kapalı (G-1310)

- **Sorun:** `check_code` yasak adları kodun metninde arıyordu; pandas bazı işleri ada göre, çalışırken seçtiği için denetim atlatılabiliyordu. Başkasından alınan kodla masaüstünü, birden çok kullanıcıyla siteyi etkiler.
- **Karar:** üç katman, her biri ötekiler atlansa da çalışır: (1) metin denetimi genişledi; (2) kod gerçek modülü değil, izinli adların kopyasını görür (`guard.facade`), metin ifadesi çalıştıran pandas işlevleri alt süreçte kapalıdır; (3) alt süreç dosya, ağ ve program isteklerini reddeder (`guard.arm`, Python denetim kancası). Yalnız Python modülleri, saat dilimleri ve programla gelen herkese açık veri (faiz, makro, sembol listesi) okunabilir. Sonuç ana sürece düz sayı, metin ve bayt olarak döner (`strategies/transfer.py`): ana süreç kilitli değildir, bu yüzden alt süreçten gelen nesneyi kurmaz.
- **Bedeli:** kodda `query`, `style`, çizim, `case Sınıf(...)` deseni, `np.ndarray(...)` kurucusu ve değişkendeki kalıpla `.format` kullanılamaz (f-string serbest).
- **Seçilmeyen yol:** işletim sistemi düzeyinde yalıtım (seccomp, AppContainer): Windows ve macOS'ta ayrı ayrı yazılması gerekir.
- **Bilinen sınır:** aynı süreçteki koruma, Python ya da numpy'nin kendi bellek hatasına karşı kesin değildir. Sitede her kullanıcı ayrıca kendi kutusunda çalışmalıdır; kutuya gizli anahtar konmamalıdır.

## 24.12: Kutu hesaba jetonla bağlanır; kutuyu ayrı, kök yetkili görev açar (G-1325…G-1327)

- **Site izni** `uyeler.site` sütunudur, `onayli`dan ayrı: onay veri paketini açar, her kutu ise sunucuda bellek tutar.
- **Kutuyu hesaba bağlama:** kapı girişte açılan hesap oturumunun jetonunu kutuya verir, şifreyi vermez (kutuda kişinin kodu çalışır). G-1315'teki "jeton saklanmaz" kuralı bu yüzden daraldı: kutu daha açılmadıysa jeton yalnız bellekte, en çok 15 dakika bekler; alınmazsa hesap sunucusunda kapatılır. Teslim bir kez denenir; olmazsa kişi Ayarlar'dan girer.
- **Kutudaki oturum** şifresiz dosyadadır (0600): Linux'ta DPAPI yok, anahtar da aynı kutuda dururdu. Bedeli: sunucu yedeğini okuyan hesabın eşitlenen kayıtlarına ulaşır.
- **Kutu açma görevi** pakete girmez, yalnız standart kütüphaneli tek dosyadır: kök yetkisiyle çalıştığı için küçük ve ayrı incelenebilir. Kapının yazdığı dosyanın yalnız adını okur. Kişinin var olan klasörüne dokunmaz: içine konan bir bağlantı köke başka yerde iş yaptırabilirdi.
- **Yer yok bilgisi** ayrı, köke ait klasörden okunur (kapı salt okunur görür): kök kullanıcı, kapının sahibi olduğu klasöre dosya yazmaz.
- **Seçilmeyen yollar:** kapıya Docker erişimi vermek (internete bakan parça sunucunun tamamını yönetirdi); şifreyi kutuya iletmek; izni kalkan kişinin kutusunu kendiliğinden silmek (yanlış bir tık çalışan testi keserdi; elle komutu KURULUM.md'de).

## 24.12: Sunucu betikle kurulur; kişinin klasörü ayrı disk dosyasıdır (G-1350…G-1353)

- **Kişi sınırı** disk dosyasıdır (5 GB, ext4, yeri baştan ayrılır), dosya sistemi kotası değil: ext4/XFS proje kotasında dosyanın sahibi kendi dosyasının proje numarasını değiştirebilir; sağlayıcının hazır diskinde kota çoğu zaman kapalıdır. Bedeli: boş kişi de 5 GB tutar.
- **Bağlı olmayan disk:** klasör değiştirilemez işaretlidir, Docker oraya bir şey açamaz ve kutu başlamaz. Yoksa kişi boş kayıtlarla açılan bir kutu görürdü.
- **Güncelleme** her gece son sürüm etiketinden yapılır; yeni imaj önce boş klasörle denenir, sonra kutular tek tek yenilenir; kapı ya da ilk iki kutu açılmazsa eski imaja dönülür. Tek bozuk kutu ötekileri durdurmaz. Kök yetkili sunucu dosyaları kendiliğinden güncellenmez: depoya yazabilen biri sunucuda kök olamasın.
- **Anahtarlar** kurulum betiğinde ve depoda yoktur; kurarken sorulur, yalnız kökün açabildiği klasöre yazılır.
- **Seçilmeyen yollar:** Ansible/Terraform (tek sunucu için ek araç); veri paketini kutuların indirmesi (anahtar kutuya girerdi); yedeği kutu çalışırken almak (veritabanı yarım kopyalanabilir).

## 2026-12-24 · Sitede uzun işin cevabı ortak bir katmanda sonraya bırakılır (G-1345)

- **Sorun:** Cloudflare 125 saniyede cevap gelmeyen isteği keser ve bu sınır değiştirilemez (Enterprise dışında). 503 hisselik ilk toplu test 145 sn ölçüldü.
- **Karar:** uçlar tek tek işe çevrilmedi; site kipinde bir ara katman (`web/late_answer.py`) 25 saniyede bitmeyen her `/api` isteğini sürdürür, `api.js` sonucu sonradan alır. Yeni yazılan uçlar da kendiliğinden korunur.
- **Seçilmeyen yol:** toplu test, çapraz test, faktör, karma ve tarama için ayrı iş kaydı ve yüzde ilerleme: beş ekranda ayrı kod ister. Ekranda bu yüzden yüzde değil geçen süre yazar.
- **Bilinen sınır:** iş kutunun belleğindedir; kutu yeniden başlarsa kaybolur ve sayfa bunu söyler. Sayfa yenilenirse ekran sonucu göstermez, bitmiş test Sonuç geçmişi'ndedir.

## 2026-12-24 · Adiutorius'tan Velmast'a geçiş yolu (G-1335)

- **Karar:** Her sürüm aynı programı üç adla taşır (`Velmast.exe`, `Adiutorius.exe`, `Vela.exe`): kurulu eski program yalnız kendi adındaki dosyayı arar. `surum.json` tek kalır, dosyalar bit bit aynıdır. Depo, `vela` paketi, `vela.*` anahtarları, yedekteki uygulama kimliği "Vela" ve sunucudaki `/srv/adiutorius` değişmez.
- **Eski programın bıraktığı iki tuzak:** güncelleyen Adiutorius yeni kopyayı kendi ortamı ve çalışma klasörüyle açar. (1) `VELA_DEPO_DIR` gibi ayarlar taşınmış klasörü gösterir, sonuçlar boş eski klasöre yazılırdı: eski klasörü gösteren ayarlar silinir (`forget_old_folders`). (2) Çalışma klasörü kayıt klasörü olunca Windows onun adını değiştirmez: kurulu kopya program klasöründen açılır ve eski pencerenin kapanmasını 20 saniyeye kadar bekler.
- **Taşınamazsa** o açılış eski klasörle çalışır, sonraki açılışta yeniden denenir; hiçbir şey silinmez (G-414'teki kural).
- **Bedeli:** sürüm başına bir kopya daha (~70 MB). Eski adlı kopyalar, kurulu programların hepsi geçince kaldırılabilir; o zamana kadar silinmemeli.

## 2026-12-24 · Varsayılan dil İngilizce (G-1355…G-1358)
Yağız: "herseyin default hali ingilzce". Hiç `vela.*` ayarı olmayan (yeni) kişi English görür, işletim sisteminin diline bakılmaz (G-918 kalktı). Ayarı olup dil seçmemiş kişi Türkçede kalır (güncellemeyle habersiz dil değişmesin). Aynı kural sayfada (`kalici.js`) ve programın kutularında (`launcher_language.py`). Yapay zekâ cevabı sayfanın dilini izler. Kod içindeki Türkçe kaynak metinler ve `tests` değişmedi.

## 2026-12-24 · Al-tut'la eşit pencere kazanılmış sayılmaz (G-1366)
Strateji bir yıl boyunca hep pozisyondaysa sonucu al-tut'la aynıdır; hesap artığı (1e-16) bu yılı rastgele "iyi" ya da "kötü" gösteriyordu. Fark 1e-9'dan küçükse eşittir ve eşit kazanç değildir (sembol testindeki `beats` kuralı her yerde). Payda değişmez, eşit sayısı ayrıca yazar. Seçilmeyen yol: eşitleri paydadan çıkarmak; az işlem yapan stratejinin sınavını kolaylaştırırdı. Kayıtlı denemeler diskte değişmez, sayım okunurken yapılır; bu yüzden bazı eski denemelerin sınavı değişir.

## 2026-12-24 · Opsiyonda 2'nin altındaki oynaklık hata verir (G-1367)
Birim yüzde. `oynaklik=0.2` (yüzde 20 yerine) primi neredeyse sıfırlıyor ve korumayı bedava gösteriyordu. Bilinen hiçbir endeksin oynaklığı %2'nin altına inmediği için değer kendiliğinden çevrilmez, hata çıkar. Serinin ortancasına bakılır (tek sıçrama günü hatayı gizlemesin). Geleceğe bakma denetiminde bu kural çalışmaz: sakin geçen ilk yıllar sahte bulgu üretirdi. Bilinen sınır: günlerinin yarısından çoğunda oynaklığı %2'nin altında kalan sabitlenmiş kurlarda opsiyon katmanı kullanılamaz.

## 2026-12-24 · Olay günü sayımı sadece Wikipedia kaydından; haber başlıkları ölçüme girmez (G-1380…G-1388)

- **Sorun:** tablodaki `haber:<tür>` 13.12.2026'ya kadar yalnız Wikipedia'dan, sonra Wikipedia + haber başlıklarından doluyordu. Tür başına "olay günü" payı %21–25'ten %71'e çıktı (35 tür, 8 iş günü). İleri test böylece geçmişte ölçülenden başka bir şeyi sınıyordu.
- **Karar:** sütunlar iki dönemde de Wikipedia'dan gelir (tablo sürümü 10). Haber başlığı olayları kütüphanede ayrı kaynak olarak birikir, güncel durum kipi onları kayıttan okumaya devam eder.
- **Son günler boştur:** Wikipedia kaydı haftada bir büyür; son olay gününden sonrası 0 değil NaN yazılır. G-804'ün tarama boşluğu kuralı bu sütunlarda gerekmez oldu.
- **Seçilmeyen yol:** başlık olayına "en az N kuruluş" şartı. N = 5 sıklığı tutturuyor (%22) ama eşik 8 güne göre seçilmiş olurdu ve iki kaynak yine farklı olayları sayar.
- **Bedeli:** olay testleri en yeni olayları en çok yaklaşık 10 gün geç görür.
- **Kaydın yaşı (G-1382):** 6 saate kadar kayıt kullanılır (ölçülen en uzun tarama arası 5,8 saat); canlı tarama önbelleği 3 saat kalır.
- **Eksik sertifika zinciri (G-1383):** yalnız TCMB için ara sertifika, sertifikanın kendi gösterdiği adresten tamamlanır; kök ve sunucu adı denetimi aynen sürer (`data/tls.py`). Nedenin bu olduğu hata iletisinden çıkarıldı, buluttan TCMB'ye bağlanılamadığı için sunucuda denenmedi.
- **Bilerek değiştirilmeyenler:** (1) aynı bağlantının değişen başlığı yeni satır kalır: örneklerde çoğu yeni bilgi taşıyor (ölü sayısı, sonuç). (2) 100 başlıkta en çok 40 önemli sınırı: istem değişirse 45 günlük kayıt yeniden sınıflanır, para harcar; sınıra değen grup 147'de 6–8.

## 2026-12-24 · Farklı para birimli portföyde boştaki para kendi biriminin faizini kazanır (G-1400)
Önceden bütün boş paraya çoğunluğun para biriminin faizi yazılıyordu; eşitlikte listede ilk gelen kazanıyordu. NASDAQ-100 + BIST 100 karması bu yüzden sıraya göre +%535 ya da +%29 veriyordu. Artık her sembolün payı kendi biriminin faizini kazanır ve ölçüm parasına kurla çevrilir; hiç sembol yokken eşit karışım kullanılır. Seçilmeyen yol: hepsine ölçüm parasının faizi (TL hissesi beklerken dolar faizi kazanmış sayılırdı, tek sembol testiyle uyuşmazdı). Tek para birimli testler değişmedi.

## 2026-12-24 · Kâr faktörü yüzde getiriyle ve maliyet dahil ölçülür (G-1420)

Kâr faktörü para toplamıyla değil, işlemlerin sermayeye oranlı net getirileriyle hesaplanır: bileşik büyümede para toplamı son yılların işlemlerine ağırlık verir. Maliyet ve pozisyon büyüklüğü dahildir, boştaki paranın faizi değildir. Kaybettiren işlem yoksa sayı yerine "zararlı işlem yok" yazar. İsabet oranı eskisi gibi maliyetsizdir.
En kötü / en iyi nokta gün içi en düşük ve en yüksekle, sadece pozisyonun bütün gün taşındığı günlerde ölçülür; katmanlı stratejide (vadeli, opsiyon) gün içi prim bilinmediğinden kapanışlarla.

## 2026-12-24 · Strateji karması grafik ekranında değil, Strateji atölyesinde (G-1430)
Yağız grafik ekranından kaldırılmasını istedi; aynı işi yapan başka ekran olmadığı için silinmedi, taşındı (karar kartı). Grafik panelindeki ⚙ menüsü sayfadan görünmediği için maliyet, varsayımlar ve risk sayfaya da kondu.

## 2026-12-24 · Fiyat paketi ya bütün gelir ya hiç; alarm düzeyi bölünmeye uyar (G-1390…G-1397)
- **Sorun:** paketin bir dosyası inmeyince kalanı kullanılıyor, eksik yıl önbellekte kalıcı boşluk oluyordu; yalnız `duzeltme.parquet` inmezse bölünme günü sahte düşüş görünüyordu. Önbellek yalnız son 30 günü tazelediği için kendiliğinden düzelmiyordu.
- **Karar:** paket dosyaları yanda iner, hepsi doğrulanınca birlikte yer değiştirir; o zamana kadar eski paket kullanılır. Eski önbellekler paketle bir kez karşılaştırılır (`pack_checked`), ayrılan yeniden kurulur.
- **Alarm düzeyi:** kayıttaki sayı değişmez (hesapla eşitlenir, eski sürümler yeni alanı reddeder). Bölünme çarpanı her kontrolde `raw_close`/`close` oranının bir günde %15 ve üstü sıçramasından bulunur. Bedeli: %15'ten küçük bedelsizde düzey eskisi gibi kalır, %13'ten büyük temettü bölünme sayılır.
- **Final dönemi:** sonuç dosyası yazılamazsa geliştirme testi notla gösterilir, final sonucu gösterilmez (bakış sayacı eksik kalmasın).
- **Yedek:** boyut sınırı yalnız başka yerden yüklenen dosyada (kendi boyutunun 30 katı, en az 1 GB); klasördeki yedek diske sığıyorsa açılır.
- **Yapılmayan:** çizimlerin ve formülde sabit fiyat yazan koşul alarmlarının düzeyi bölünmeden sonra eski ölçekte kalır.

## 2026-12-24 · Göstergenin rengi sadece görünümdür; fiyat kaynağı grafikte kalır (G-1435…G-1440)
- **Renk:** yön rengi sayfada, çizilen değerden hesaplanır (o mum ve öncesi); göstergenin sayıları, testler ve taramalar değişmez. Eşit değerde önceki renk sürer. Varsayılan olarak açık gelir (Yağız'ın isteği), her çizgide "Tek renk" seçilerek kapanır; SMA ve EMA eskisi gibi tek renktir.
- **Fiyat kaynağı** (açılış, (Y + D + K) / 3 …) yalnız kapanışa bakan göstergelerde ve yalnız grafikte seçilir. Strateji kodunda aynı ad kapanışla hesaplanır: grafikte kaynağı değiştirilen gösterge testteki değerle aynı olmaz.
- **Alligator ve fraktal** yaygın çizimde geleceğe kaydırılır ya da geriye yazılır; burada bilindikleri mumdan itibaren değer alırlar (fraktal 2 mum geç görünür).
- **Doğrulama:** 11 göstergenin formülü pandas-ta ve TA-Lib ile, STC, WaveTrend ve Yang-Zhang düz yazılmış hesapla karşılaştırıldı; kalanlar elle bulunan örnekle testte.

## 2026-12-24 · Gün içi emirler günlük mumla, bilinmeyen yerde kötü olan sayılarak ölçülür (G-1410…G-1412)

- **Yöntem:** emrin çalıştığı gün adımlara bölünür (açılış, limit, gün içi çıkış, kapanış) ve aynı motor çalışır (`engine/orders.py`; G-970'in yolu). Emir çalışmayan günde tek adım vardır, sonuç eski motorla aynıdır.
- **Dolum:** stop fiyat değince, kâr al ve limit fiyat seviyeyi geçince dolar. Fiyat stopun ötesinde açılırsa açılıştan çıkılır; limit ve kâr al daha iyi açılışı alır.
- **Aynı gün iki seviye:** sıra günlük veride yoktur; stop önce sayılır, gün sayısı ve tersi olsaydı getiri sonuçta yazar. Gerçek veride (20 günlük / 50 günlük ortalama, stop %1–5, 60 test) 4.128 işlemde 54 gün.
- **Eksik ya da kopya açılış:** boşluk görülemez; stop seviye ile kapanışın kötüsünden dolar. Ölçüm (102 sembol, %5 stop, 15.217 çıkış): gerçek dolum seviyeden ortalama 0,24 puan kötü, bu kural 0,81 puan kötü. Yani böyle günlerde kayıp yarım puan fazla görünür; notta yazar. Seçilmeyen yol: hep seviyeden (0,24 puan iyimser).
- **Takip eden stop:** dünkü zirveden izlenir. Bugünkü yeni zirve yalnız kapanış stopun altında kaldıysa sayılır (o zaman sıra kesindir).
- **Yeniden giriş:** emirle çıkılınca giriş koşulu yeniden oluşana kadar beklenir; yoksa stop aynı gün geri alınır ve anlamsızlaşırdı.
- **Kilitli kapanış ve durdurma:** azami düşüş sınırı aşıldığında kapanış tavan/taban kilitliyse satış ilk kilitsiz kapanışa kalır. Ertelenen çıkış yapıldığı adımda aynı fiyattan geri alınmaz.
- **Eski davranış kalır:** Risk penceresinde zarar kes, seçilmedikçe eskisi gibi günlük kapanışta denetlenir; kayıtlı sonuçlar değişmez.

## 2026-12-24 · Gün içi emirler karmada, sanal portföyde ve alarmda: bilinebildiği gün yazılır (G-1450…G-1452)

- **Günlük veri sınırı:** stopun, kâr alın ya da limitin çalıştığı ancak o günün mumu kesinleşince bilinir. Seviye ise bir önceki kapanışta bellidir; bu yüzden kapanıştan sonra yazılan dolum geriye bakarak seçilmiş sayılmaz. Alarm canlı uyarı değildir: giriş ve limit alarmı konacak seviyeleri yazar, çalışan emir kapanıştan sonra haber verilir.
- **Sanal portföyün başlangıcı:** emirler takibin (ya da yeniden başlatmanın) ilk gününden yürütülür, aynı günden başlayan geçmiş test gibi. Takipten önce açılmış işlemin stopu devralınmaz. Alarm ise verinin başından yürütülür, uzun geçmiş testteki gibi; ikisi bu yüzden kısa süre farklı durumda olabilir.
- **Düzeltilen veri:** kaynak dünkü mumu sonradan değiştirirse kayıt değişmez; yeni duruma günün kapanışında geçilir ve gün uyuşmazlık listesinde görünür.
- **Karma:** emirli kol varsa hesap günün adımlarında (açılış, limit, çıkış, kapanış) yürür. Adımlı hesap günlük toplama göre yılda 0,02–0,03 puan yüksek çıktı (yapay veri, 4 ilişkili kol, 26 yıl); kabul edildi. Emirli kol yoksa eski hesap aynen çalışır (27 yapay senaryoda sonuç birebir aynı).
- **Tavan/taban:** BIST'te kilitli günde emir çalışmaz; sanal portföyde ve alarmda da aynı.
- **Kapsam:** Risk penceresindeki emirler stratejiyle kaydedilmez; sanal portföy ve alarm yalnız koddaki `emir(...)`i bilir.

## 2026-12-24 · Yeni ölçüler tablolarda tek testle aynı hesaptan gelir (G-1460)
- **Tek hesap:** kâr faktörü ve en kötü / en iyi nokta her tabloda tek testin fonksiyonundan geçer (`web/trade_measures.py`); aynı sembol, dönem ve varsayımda sayı aynıdır.
- **Karma ve liste toplamı:** kâr faktörü sembollerin kâr faktörlerinin ortalaması değildir; bütün işlemler, hesaptaki paylarıyla çarpılıp tek havuzda toplanır. Ortalama yanıltır: zararlı işlemi olmayan tek sembol sonucu sonsuza çeker.
- **Tablodaki en kötü / en iyi nokta** işlemlerin ortalamasıdır; tek tek değerler işlem listesinde. Karma ve faktör tablolarında yoktur: ölçü tek sembolün fiyat yoluna aittir. Faktör testinde kâr faktörü de yoktur, çünkü orada açılıp kapanan işlem değil ağırlık değişimi vardır.
- **Eski kayıtlar** yeniden hesaplanmaz, "–" görünür. Parametre arama ve atölye aday listesi değişmedi.
- **Bedeli:** toplu testte sembol başına yaklaşık 6 ms (900 sembolde 6 sn).

## 2026-12-24 · Yılın gün sayısı sembolden değil eğrinin günlerinden bulunur (G-1470)

- **Sorun:** yıllık getiri, oynaklık, Sharpe ve Sortino her yerde 252 güne göreydi. Kripto yılda 365 gün işlem görür; bir yılda ikiye katlanan eğri %100 yerine %61 görünür, Sharpe da 1,2 kat düşük çıkardı.
- **Kural:** eğride takvim günü başına adım 0,95 ve üstüyse yıl 365. Hafta içi piyasada bu oran en çok 0,73'tür (60 günden kısa pencerede 0,82), orada 252 kalır. Arada kalan eğride (hisse geçmişine sonradan kripto katılmış portföy) yıldaki gerçek adım sayısı kullanılır.
- **Neden sembolden değil:** kripto ile hissenin karıştığı portföyde eğri her gün ilerler, 365 orada da doğrudur; sembole bakan kural böyle portföyde yanlış olurdu ve her çağrıya ayrıca taşınması gerekirdi.
- **Eski sonuçlar:** gerçek veride 1.449 sembolün ve hepsinin birleşik takviminin 5–5.000 günlük bütün denenen pencerelerinde sayı 252; hesap bit bit aynı.

## 2026-12-24 · Kripto Binance arşivinden, her kurulumda ayrı indirilir (G-1471)

- **Kaynak:** `data.binance.vision` (hesapsız, saatlik veri Ağustos 2017'den). Şartı kişisel teste izin verir, dağıtmayı yasaklar: veri pakete, sunucu kopyasına ya da depoya konmaz. Kraken ve Coinbase şartları betikle indirmeyi ya da yeniden dağıtımı kapattığı için seçilmedi.
- **Çiftler:** BTC, ETH, BNB, LTC, XRP. Ölçüt sonradan yükselmiş olmak değil, dolar karşılığının Mayıs 2018'de Binance'te olması. Yine de hayatta kalanlardır; sonuç kriptonun geneline taşınamaz.
- **Karşılaştırma (Yahoo, 28.11.2024'e kadar, 2.401–2.661 gün):** kapanış farkının ortancası %0,11–0,16; yıllık ortalama fark 2017'de %1,3–3,9, 2024'te %0,06–0,08. Dönem sonu getirileri %4 ve altında ayrışıyor. Eksik gün ve bozuk mum yok. En büyük fark 23.12.2017'de %9–12: borsalar o gün gerçekten farklı fiyattaydı ya da ikisinden biri hatalıydı, ayırt edilemedi.
- **Para birimi:** fiyat USDT, listede USD yazar.
- **Açılış fiyatı:** kapanmayan piyasada açılışın dünkü kapanışla aynı olması gerçektir. Kopya süzgeci kriptoda bunu saymaz; yoksa günlerin %35–61'inin açılışı atılıyordu.
- **Maliyet:** 12 baz puan (Binance'in indirimsiz %0,1 komisyonu + 2 kayma). Açığa satışta fonlama ve ödünç gideri ölçülmez, genel ödünç varsayımı geçer.

## 2026-12-24 · Saatlik test: motor saatlik, ölçü günlük (G-1472)

- **Ölçü:** motor saatlik adımla çalışır, yıllık getiri, Sharpe ve düşüş gün sonu (UTC) sermayesinden hesaplanır. Neden: saatlik getiriden yıllıklandırma ayrı bir katsayı isterdi ve günlük testle karşılaştırılamazdı. Bedeli: gün içindeki en derin nokta "en büyük düşüş"te görünmez.
- **İşlem zamanı seçilemez:** hep sonraki saatin açılışı. Aynı kapanıştan işlem saatlikte günlüktekinden çok daha sık iyimserlik üretir.
- **İlk gün:** sermaye ilk günün sonunda 1'dir, ilk karar o günün son saatinde. Böylece günlük testle ve al-tut ile aynı günden başlar.
- **Günlük değerli göstergeler (faiz, makro, endeks, sektör) reddedilir:** günün değeri günün ilk saatinde bilinmez, geleceğe bakma denetimi de bunu göremez.
- **Saklanan dönem kapalı:** 29.11.2024 sonrası saatlikte hiç açılmaz, final başlangıcı ileri alınamaz.
- **Doğrulama:** günde bir karar veren strateji sahte veride (uzun, kısa, faizli, ödünçlü) ve gerçek BTC ile XRP verisinde günlük motorla aynı sermaye eğrisini verdi.

## 2026-12-24 · Yeni endeksler sepete ve ilişki tablosuna girmez (G-1510…G-1512)

- **Kapsam:** Yahoo'daki 19 endeks, hepsi 2000'den (SDAX 2013, STOXX 600 2004, Nifty 2007). Hisse listeleri yok, hisse seçme testi yapılamaz. Yahoo'nun dağıtım yasağı bunlarda da geçerli.
- **Ölçüm (24.12, Yahoo):** çift gün ve uzun boşluk yok. Eksik günlerin çoğu yerel tatil; Nifty ve Sensex'te 2008–2025 arasında tek tek birkaç işlem günü gerçekten eksik. Büyük sıçramalardan 2026'dakiler o ülkenin ABD'de işlem gören fonuyla aynı yönde (SOX, Kore, Brezilya).
- **Açılış fiyatı:** FTSE MIB'de Temmuz 2003'e kadar yalnız kapanış var. SOX'ta 2004'e, IBEX'te 2001'e kadar ve ASX 200'de çoğu yıl açılış dünkü kapanışın kopyası; bilinen kopya süzgeci o çeyreklerde açılışla işlemi durdurur.
- **"Endeksler" sepeti 12 endeks kalır:** eski denemelerle karşılaştırılabilsin; yenilerin çoğu eskilerin benzeri (NASDAQ Composite, STOXX 600, Sensex). Yeniler elle seçilir. İlişki istatistiğinin tablosuna da girmezler: her seri deneme sayısını artırır.
- **Kurlar:** HKD 2003, BRL 2006, TWD Ağustos 2016'dan önce kullanılmaz (aylarca boşluk; TWD günaşırı %3–4 oynuyor, iki gün 30 yerine 1,80 ve 3,67). Çevrilen test o gün başlar ve yazar. KRW 2013'e kadar yılda birkaç gün %3 dolayında sapar; kalır. HKD, KRW, INR ve BRL'de ECB'den %5'ten çok ayrılan gün gece işinde ECB'den alınır; bu dördünün serisi eksik gelirse öteki kurlar etkilenmez (ECB buradan denenemedi).
- **Politika faizi:** CHF, HKD, KRW, INR, CNY, CAD, AUD, BRL BIS'ten. Tayvan için kaynak eklenmedi. Dosyası olmayan parada nakit faizi 0 sayılır ve sonuçta yazar; vadeli ve opsiyon ise ölçülmez, çünkü 0 faiz kaldıracı bedava gösterirdi.
- **Performans endeksleri:** SDAX, TecDAX ve Bovespa temettüyü içerir, ötekiler içermez.
- **Yan etki:** tablosunu bu paralarla açıklayan şirketlerin (ör. yuan) finansal oranları artık kurla çevrilip gösterilir, önce boştu.

## 2026-12-24 · Günlük resmî seriler: tahvil getirileri ve petrol (G-1473)

- **Kaynak:** ECB (euro eğrisi), ABD Merkez Bankası Kurulu H.15, EIA. Üçü de anahtarsız ve yeniden dağıtımı serbest. FRED seçilmedi: şartları içeriği saklamayı ve yazılım geliştirmede kullanmayı yasaklıyor. Eski `cpi_us` ile USD faizi hâlâ FRED'den geliyor; ayrı iş.
- **Sembol değil gösterge:** euro getirileri 2014–2022 arasında eksiye indi, fiyat kodu 0 ve altını reddediyor.
- **Bilinme günü:** günün değeri ertesi günden itibaren görülür. Petrolde EIA dosyayı haftada bir yeniler ama fiyat piyasada her gün görülür; ölçüt fiyatın oluştuğu gündür, dosyanın günü değil.
- **Eski değer:** 30 günden eskisi taşınmaz; kaynak durursa gösterge boşalır.
- **Kaynaktaki boşluklar:** EIA petrolde 1994–2005 arasında birçok günü boş bırakıyor (WTI 2003'te 122 iş günü); o günlerde son bilinen fiyat görünür. ABD 30 yıllık tahvili Şubat 2002 ile Şubat 2006 arasında satılmadı; Fed dosyasındaki o dönem değerleri hesaplanmıştır.
- **İki eğri aynı ölçü değildir:** ECB sıfır kuponlu ve sürekli bileşik, ABD kuponlu tahvil getirisidir. 10 yıllıkta fark küçüktür, ama "ABD eksi euro" farkı bu yüzden tam değildir.
- **Nedensellik tablosuna girmez:** `available()` değişmedi.

## 2026-12-24 · ABD enflasyonu ve politika faizleri FRED'siz (G-1474)

- **Neden:** FRED'in şartları içeriği saklamayı, veri tabanına koymayı ve yazılım geliştirmede kullanmayı yasaklıyor. BLS, ECB ve New York Fed'in kendi verisi kaynak belirtilerek saklanıp dağıtılabiliyor.
- **Karşılaştırma (24.12):** TÜFE 1947'den beri 958 ayın 958'i aynı. ABD faizi 2008'den beri 34 kararın 34'ü, 2000–2008 arası da aynı. Euro faizi 1999'dan beri aynı; tek fark ECB'de 23.12.2026'da başlayan %2,75, dosyaya eklendi.
- **BLS'ten yalnız son 10 yıl istenir:** anahtarsız sürümün sınırı istek başına 10 yıl, günde 25 istek. BLS geçmişte yalnız son 5 yılı düzeltiyor; daha eski satırlar dosyada kalır.
- **Yedek:** ABD için BIS sürüyor. Euro için yedek yok: BIS'in euro serisi 2024'ten önce başka bir faiz.

## 2026-12-24 · Kaynak piyasa değerini vermezse son bilinen değer tarihiyle gösterilir (G-1493)

- **Neden:** Yahoo bazen şirket bilgisini boş döndürüyor; boş cevap iyi kaydın üstüne yazılıp 7 gün taze sayılıyordu.
- **Kural:** önceki kaydın piyasa değeri ve fiyatlı oranları en çok 30 gün kalır, sayfada tarihi yazar. Değeri boş ya da eskiden kalma kayıt 1 saat sonra yeniden denenir; eski sürümün boş yazdığı kartlar da böyle toparlanır.
- **Bilinen sınır:** piyasa değerini hiç vermediği şirkette kaynak, kart açıldıkça saatte en çok bir kez yeniden indirilir.

## 2026-12-24 · Piyasa genişliği o günkü üyelerle, paketten (G-1500…G-1502)

- **Seçim ölçüsü:** sadece fiyatın başka bir formülü olmayan göstergeler eklendi; ötekiler deneme sayısını ve şansa bağlı sonucu artırır.
- **Veri:** üyelerin kapanışları gece paketinden topluca okunur, tek tek indirilmez. Bedeli: genişlik bir gün geriden gelir, paketi olmayan bilgisayarda çalışmaz (nedeni yazar).
- **Üyelik:** her gün o gün endekste olanlar. NASDAQ-100, FTSE 100 ve Nikkei 225'in geçmiş üyeleri bilinmiyor: grafikte uyarıyla açılır, strateji testinde reddedilir.
- **En az %60 kapsam:** günün üyelerinin %60'ının fiyatı yoksa değer boştur. S&P 500'de bu yüzden Eylül 2007'de başlar (eski üyelerin yarısının fiyatı yok); BIST ve DAX 2000'de.
- **Saat:** başka piyasanın sembolü bir önceki günün değerini görür. VIX ve tahvil Chicago saatinde olduğundan ABD hisselerinde de bir gün gecikmelidir. Gecikme mumla değil takvim günüyle sayılır: ABD tatilinde BIST hissesi S&P 500'ün iki gün değil bir gün öncesini görür.
- **Karar verilen yerler (test, sanal portföy, alarm):** genişlik hep bir önceki günündür, çünkü o günün paketi gece gelir. Testte aynı günün değeri kullanılsaydı uygulamada yapılamayacak işlem ölçülürdü.
- **Kod 0, NASDAQ hissesinde S&P 500'dür:** NASDAQ-100 testte reddedildiği için listedeki NASDAQ hisseleri testten sessizce düşerdi.
- **Boş yerine hata:** okunamayan VIX, 5 günden eski paket ve okuyucusu olmayan hazır formül/kural stratejisi açık hata verir. Koşul alarmı da artık başka sembolleri okur (`goreli_guc` dahil; eskiden hiç çalmazdı).
- **Denetim (gerçek paket):** 200 günlük ortalamanın üstündeki S&P 500 hisseleri 09.03.2009'da %1, 23.03.2020'de %3, 15.04.2021'de %96, 30.09.2022'de %12.

## 2026-12-25 · Haftalık ve aylık mumda başka seriler günlük kapanıştan (G-1530), karışık listede ısınma (G-1531)

- **Kural:** VIX, tahvil ve başka piyasanın endeksi haftalık/aylık mumda da bir gün gecikmelidir. Eskiden seri de haftalığa (aylığa) çevrilip bir mum kaydırılıyordu: gecikme bir hafta ya da bir aydı. Geleceğe bakılmaz: mum, tarihinden önceki günün kapanışını görür.
- **Strateji kodu:** `g.haftalik.vix()` pazartesi, biten haftanın cuma kapanışını verir (eskiden bir hafta öncekini). `g.aylik` ayın son gününden bir önceki kapanışı görür.
- **Takip kaydı:** biten dönemin son günü gelmediyse beklenir; yazılan pozisyon sonradan değişmesin.
- **Değişen eski sonuçlar:** (1) üst zaman diliminde `vix`, `getiri_egrisi` ya da başka piyasanın endeksini okuyan kodlar (`goreli_guc`, `endeks_fark`, `endeks_beta`, `endeks_korelasyon`); (2) DAX, NASDAQ-100, S&P 500, FTSE 100 ya da Nikkei'yi, 2000'de başlayan sembolle birlikte ya da başka para biriminde ölçen toplu test, çapraz test ve karma. İkincide fark ilk ayların pozisyonundan gelir. Kayıtlı sonuçlar kendiliğinden değişmez.
- **Değişmeyenler:** günlük mumlar, tek test, faktör testi, hepsi eski endekslerden oluşan karma (DAX + NASDAQ), Strateji fikirleri ve Parametre arama. Son ikisi aynı kısaltmayı hâlâ yapıyor; değişirse eski denemelerle karşılaştırma bozulur, ayrı karar ister.
