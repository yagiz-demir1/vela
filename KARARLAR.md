# Kararlar

Her karar için: tarih, karar, neden, değerlendirilen alternatifler.

Eski kararlar `KARARLAR_ARSIV.md`'de (eskiden yeniye). Her çalışmada okunmaz; gerekince Grep ile ara. Koddaki "KARARLAR <tarih>" atıfları da orada olabilir.

## 22.12: Teknik temel puan 46 temel + 23 teknik; ağırlık sabit, sıra sektör içinde (G-931)

- **Karar:** 69 puanın 46'sı temel (ucuzluk 23, kalite 23), 23'ü teknik (12-1 momentum). Yağız dağılımı Claude'a bıraktı. Üç grup eşit ağırlıklı; ağırlıklar geçmiş getiriye göre ayarlanmaz.
- **Neden:** Ağırlığı geçmişe göre seçmek yeni bir deneme alanı açar ve geçmişe uydurur. RSI, MACD gibi göstergeler eklenmedi: 69 teknik koşulluk eski puan BIST 100 testinde (12.12) al-tutun gerisinde kaldı.
- **Kurallar:** Ölçü, sektörde en az 5 hisse varsa sektör içinde, yoksa bütün listede sıralanır. Zarar eden şirketin F/K'sı (ve eksi FAVÖK'te FD/FAVÖK) en kötü sayılır; verisi olmayan ölçü ortalamaya girmez (özkaynağı eksi şirketin PD/DD ve borç/özkaynağı dahil: geri alımdan da doğar). Ucuzlukta en az 2 ölçü yoksa hisse puanlanmaz.
- **Sınır:** Puan bugünkü sıradır, test değildir; geçmişte işe yarayıp yaramadığı ölçülmedi.

## 22.12: Hesap ve eşitleme: Supabase (Frankfurt), önce yerel dosya, kayıt kayıt eşitleme (G-940)

- Yağız 22.12 kartla Supabase'i seçti (ücretsiz plan, AB'de veri, Postgres olduğu için taşınabilir). HEDEF.md'deki "ücretli servis yok" sürer; kendi sunucu betaya kadar yok.
- Program hep yerel dosyadan okur. Değişiklik kuyruğu tutulmaz: dosyanın şimdiki hâli son eşitlenen özetle karşılaştırılır. Neden: dosyaları yazan kodun eşitlemeyi bilmesi gerekmez, çökme ve internet kesintisinde değişiklik kaybolmaz.
- Çakışmada bu bilgisayardaki değer kalır ve buluta son yazan olur; kayıt burada hiç eşitlenmediyse buluttaki geçerlidir. Kaybeden değer `veri/esitleme_cakisma.jsonl`'da saklanır.
- Silme açıkça bildirilir (`veri/silinenler.json`); bildirilmeden yok olan kayıt buluttan silinmez, geri istenir. Neden: kaybolan tek bir dosya bütün bilgisayarlardaki veriyi silebilirdi.
- Sıradaki şart (5. adım): açık grafik ve liste, eşitlemeyle gelen kaydı kaydetmeden önce yeniden okumalı; yoksa sayfadaki eski liste yeni çizimi ezer. Motor bu olmadan açılmaz.
- Uygulanamayan kayıt (yeni sürümün türü) atılmaz, bekletilir.
- Eşitlenmeyenler: son kalınan ekran, panel yüksekliği, rehber, kod taslakları. Fiyat, test sonucu ve API anahtarı hiçbir zaman gitmez.

## 22.12: Araştırma adaylarında karar Romano-Wolf şans testiyle, aynı piyasa riskindeki al-tut'a göre verilir (G-885)

- Yağız 22.12 "iyi olana geçelim". Eski kapı: deflated Sharpe ≥ 0,95 ve kayan pencerelerin yarısında al-tut'tan iyi. Yeni kapı: şans testi p ≤ 0,05. Kayan pencere ve al-tut'a para farkı ekranda bilgi olarak kalır.
- Neden: 398 kurallı stratejiyle (30 ABD hissesi, 2007–2024) yapılan denemede eski kapı, gömülen gerçek avantajı (yıllık kalan Sharpe 1) hiç bulamadı. İki neden: deflated Sharpe çok katı; ham fark, nakitte duran stratejiyi hep hissede duran al-tut'la kıyaslıyor. Beta ve nakit faizi çıkarılıp Romano-Wolf uygulanınca bulma ~%90.
- Standart hata her örneklemde yeniden hesaplanır (studentized): sabit hatayla avantajsız veride yanlış geçirme %6,3, yeniden hesapla %4,8 (1.000 yapay dünya).
- Zayıf avantaj hâlâ zor bulunur: 60 deneme, ~10 yıl, oynaklık %10 iken yılda %5 avantaj ~%12, %10 ~%47, %15 ~%83 olasılıkla geçer. "Zayıf" kararı "avantaj yok" demek değildir.
- Beta bütün dönemden tek sayıdır; piyasa riskini zamanla değiştirip bundan kazanan strateji becerisi kadar ödüllendirilir, beta değişimi ayrıca ayrıştırılmaz.
- Karar bütün adaylara bağlı olduğu için arama sürerken verilmez. Yeni adaylar eklendikçe eski adayın olasılığı da değişir.
- Karar sadece asıl hesapla verilir; faizli/faizsiz karşılaştırma satırının ayrı kararı kalktı. Motor açığa satışta nakde faiz vermediği için faiz açıkken açığa satan strateji daha düşük ölçülür. (23.12, G-1038: endeks ve emtiada düzeltildi; hissede sürer.)
- Aile şimdilik araştırma adaylarıdır; öteki test ekranları getiri serisi saklamıyor (G-960).

## 22.12: Bulut tablosunda kurallar veritabanında durur (G-941)

- Erişim, sürüm ve boyut kuralları programda değil SQL'dedir (`bulut/001_kayitlar.sql`). Neden: programdaki anahtar herkesçe görülebilir; programı atlayan istek de aynı kurallara takılmalı.
- Yazan, gördüğü son sürümü de gönderir; bulutta daha yenisi varsa yazılmaz. Neden: iki bilgisayardan geç kalan, yeni değeri sessizce ezerdi.
- Buluttaki sürüm, programın gördüğünden eskiyse yazma 'sifirlandi' döner (hesap yeniden açılmış ya da veritabanı yedekten dönmüş). 5. adımda program `veri/esitleme.json`'u hesap kimliğine bağlar ve hem hesap değişince hem bu yanıtta sıfırlar; yoksa kayıt sonsuza dek beklerdi.
- Çalıştırılmış SQL dosyası değiştirilmez, `002_…sql` eklenir.
- 5. adım için: programın kullandığı metin biçimi (`records._text`) gönderilir, yoksa boyut ölçüsü tutmaz; Postgres'in okuyamadığı karakter (`\u0000`) taşıyan kayıt 'reddedildi' döner ve kullanıcıya adıyla gösterilir.

## 22.12: Oturum sadece Windows'ta ve şifreli saklanır (G-942)

- Saklanan tek şey yenileme jetonudur; Windows'un kullanıcıya bağlı şifrelemesiyle (DPAPI) yazılır, yeni kütüphane gerekmez. Mac/Linux'ta (sadece kaynaktan çalışır) dosyaya yazılmaz, her açılışta giriş gerekir. Neden: düz metin jeton, dosyayı okuyan herkese hesabı açar.
- Sunucuya ulaşılamaması çıkış sayılmaz; oturum sadece sunucu jetonu açıkça reddederse biter.
- Hesap silmek şifreyi yeniden ister.

## 22.12: Büyütülmüş BIST yıllığı şirket listesiyle değil, dönem başı nakitle bulunur (G-950)

- İş Yatırım son yılların 12 aylık rakamlarını TÜFE ile bugüne taşıyor, ara dönemleri taşımıyor. Dolar/avro bilançolu şirkette bu, yılı ve 4. çeyreği bozuyordu.
- Elle şirket listesi yerine kural: dönem başı nakit 3, 6 ve 9 ayda aynıysa şirket enflasyon muhasebesi kullanmıyor. Neden: şirket para birimini değiştirince ya da listeye yeni hisse girince kural kendiliğinden doğru kalır.
- Karar her yıl için ayrı verilir; katsayının iki ölçüsü (sonraki raporun nakdi, yıl içi dönem başı) %3'ten fazla ayrışırsa rakama dokunulmaz.
- Katsayı TÜFE dosyasından değil iki raporun nakdinden alınır. Neden: hangi ayın endeksinin kullanıldığını bilmeye gerek kalmaz.
- Ölçüm (22.12, 100 hisse): 9 şirket (BRSAN, BRYAT, ENKAI, EREGL, ISDMR, KORDS, PGSUS, TAVHL, THYAO); THYAO 2025 ve 2024 satışı şirketin açıkladığıyla aynı çıktı.

## 22.12: Eşitlemenin kuralları (G-980)

- Sayfa çizimin ve listenin tamamını değil, sadece değişikliği kaydeder. Neden: sayfa açıkken başka bilgisayardan gelen çizim ya da sembol, sayfa onu bilmediği için silinirdi.
- Aynı kayıt iki yerde değiştiyse son eşitlenen kazanır; kaybeden değer `records.conflicts_path()` dosyasında durur. Alan alan birleştirme yok: kayıtlar küçük, karmaşıklığa değmez.
- Eşitleme durumu hesap kimliğine bağlıdır. Hesap değişince hiçbir şey kendiliğinden gitmez; önce ne yapılacağı sorulur, yedek alınır. Neden: bir kişinin verisi başkasının hesabına karışmasın.
- Buluttaki veri geriye dönmüşse (`sifirlandi` ya da son alınan sürüm artık yoksa) baştan birleştirilir, çakışmada bu bilgisayardaki kalır. Sınır: başka bilgisayarlar bulutu eski sürüm numarasının ötesine taşıdıktan sonra bağlanan bilgisayar bunu fark edemez; veritabanı yedekten döndürülürse bütün bilgisayarlar yeniden bağlanmalı.

## 22.12: Eşitlemeyi açık sayfa ister (G-981)

- Sunucuda arka plan işi yok; sayfa açılışta, 30 saniyede bir, öne gelince ve arkaya geçince bir tur ister. Neden: kapanışta temizlenecek iş parçacığı olmaz, değişiklik zaten dosyada durduğu için kapanışta gitmeyen sonraki açılışta gider.
- Gelen liste ve çizim hemen görünür; gelen ayar için sayfa kendiliğinden yenilenmez, "Yenile" önerilir. Neden: ayarlar açılışta okunur, kendiliğinden yenileme yarım kalan işi siler.
- Publishable anahtar koddadır; gizli değildir, kişileri SQL'deki kurallar ayırır. Secret anahtar ve veritabanı şifresi hiçbir yere yazılmaz (test denetler).

## 22.12: BIST rakamları tek paraya hesap anında çevrilir (G-951)

- Kayıtta rakam kaynaktan geldiği parayla durur, yanına para ayı (`money`) yazılır; çevirme `state_at` ve `_build` içinde yapılır. Neden: ilk görülen kayıt değişmez, sonraki yılın başka parayla gelen raporuyla karışmaz.
- Hedef para, o gün bilinen en yeni dönemin kendi ayıdır. Neden: son dönem açıklandığı gibi kalır, geçmiş test o günkü rakamı görür.
- Enflasyon muhasebesi yapan şirketin büyümesi artık enflasyondan arındırılmıştır; banka ve dolar bilançolu şirketinki nominaldir. İkisi aynı listede doğrudan karşılaştırılamaz (G-952).
- Finansallar sekmesinde eski sütunlar şirketin o gün açıkladığı rakamdan farklıdır (son dönemin parasıyla); sayfada not yazar.
- Katsayı TÜFE serisinden alınır (ölçümde İş Yatırım'ın katsayısıyla aynı). Seri yoksa çevrilmesi gereken kalem boş kalır.
- 2022 yıllığı ilk çevrilmiş dönemdir; 2022 ilk 9 ay nominaldir ve her çeyrek kendi ayından çevrilir (yaklaşık).

## 22.12: Gün içi ve gecelik işlem günü iki adıma bölerek ölçülür; kopya açılışta işlem yapılmaz (G-970)

- İşlem zamanı varsayımlarda değil strateji kodundadır (`zaman=`). Neden: aynı kod başka zamanla başka stratejidir; hazır kalıplar ve yapay zeka adayları değişmez.
- Yeni motor yok: her gün açılış ve kapanış adımına bölünür, `run_backtest` ve `run_portfolio` bu adımlarda çalışır. Sonuç günlüğe indirilir; al-tut, kayan pencere ve deflated Sharpe eskisi gibi hesaplanır.
- Açılışta karar veren kod `f.close`, `f.high`, `g.sma` yazınca hata alır, `f.dun.close` yazması istenir. Neden: geleceğe bakma denetimi örnek günlere bakar; erişimi kapatmak kesindir.
- Bir çeyrekte açılışların %40'ından fazlası o günün ya da dünkü kapanışın aynısıysa o çeyrekte işlem yapılmaz. Ölçüm: BIST hisselerinde 2000–2005 ve 2010–2013'te günlerin %60–96'sı kopya, 2015'ten sonra çoğunlukla sağlam; ^FTSE'de %95'i dünkü kapanış. Süzülmezse "düşük açılışta al" kuralı o günün kapanışını önceden bilir.
- Saatli strateji ("açılıştan 1 saat sonra") eklenmedi: Yahoo saatlik veriyi 730 gün verir, tamamı final sınırından (29.11.2024) sonradır; geliştirme döneminde hiç veri yok.
- Toplu test, çapraz test, takip, durum ve alarm bu stratejileri reddeder: pozisyonu kapanış pozisyonu sanıp sessizce yanlış sonuç verirlerdi.

## 22.12: BIST bankaları listeden çıkarılmaz, ayrı sıralanıp yüzdelikle birleştirilir (G-952)

- Neden: bankalar enflasyon muhasebesi yapmaz, diğer BIST şirketlerinin çoğu yapar; F/K, PD/DD ve büyüme aynı ölçü değildir. Bankaları çıkarmak listenin bir kısmını test dışı bırakırdı.
- Yer = (sıra − 0,5) / gruptaki hisse; her grup en iyi ve en kötü listede kabaca payı kadar bulunur.
- Sadece BIST ve sadece karışık listede geçerli; bütün finansal oranlara uygulanır.
- Dolar/avro bilançolu 9 şirket (THYAO…) diğer hisselerle kalır. Büyümeleri nominaldir ve büyüme sıralamasında yukarıda çıkabilirler (açık konu).

## 22.12: 2012 öncesi BIST hisse fiyatı İş Yatırım'dan (G-990)

- Kesim 2012-01-01. Neden: iki kaynağın oranı 2012'de on binde bir içinde sabit, 2010–2011'de hâlâ %1'den çok oynuyor; öncesinde Yahoo'da sıfır ve eksi fiyat var.
- Yahoo tablosu gece dosyasında değişmeden durur, birleştirme okurken yapılır. Neden: "geçmiş değişti mi" karşılaştırması Yahoo ile Yahoo arasında kalmalı.
- Ham kapanış günlük değil parça parça (sermaye olayları arası) düzeltilir. Neden: kaynakların yuvarlaması farklı; günlük düzeltme her güne ayrı çarpan yazar, veri paketi büyürdü.
- İş Yatırım'dan inen geçmiş her gece yeniden istenmez (60 günde bir, gecede en çok 5 hisse); sadece ölçeği ilk 60 ortak günden her gece yeniden bulunur. Neden: site yavaş (hisse başına 1–5 dakika) ve eski günler değişmez.
- Açılış fiyatı uydurulmaz, boş kalır; `clean_prices` önceki kapanışı kullanır. Sınır: 2012 öncesinde açılıştan işlem yapan BIST testi gerçek açılışı görmez.

## 23.12: BIST'in geçmiş üyeleri: 2017 Temmuz'dan beri resmî, öncesi tahmin (G-995)

- Resmî kaynak: Borsa İstanbul'un KAP'taki dönemsel endeks tabloları ve dönem içi değişiklik duyuruları. Bugünkü listeden geriye doğru yürütülünce her tarihte tam 30 ve 100 üye kalıyor.
- 2017-07-01'den öncesi için ücretsiz resmî liste bulunamadı; üyelik tahmin edilir. Yöntem: çeyrek başından iki ay önceki halka açık değer ve altı aylık işlem hacmi sıralarının kötüsü; listeye ilk 90'a (BIST 30'da 25'e) giren alınır, 110'un (35'in) dışına düşen çıkar. Neden bu yöntem: 2017–2024'ün resmî listeleriyle ortalama %88 (BIST 100) ve %92 (BIST 30) örtüştü.
- Borsadan çıkmış hisselerin halka açık değeri İş Yatırım'da boştur; toplam değer ve hacimden tahmin edildi (gizlenen değerlerde korelasyon ~0,92). Neden: boş bırakılınca Bank Asya, Petrol Ofisi, TEB gibi hisseler tahmine hiç giremiyor ve düzeltilmek istenen yanılgı geri geliyordu.
- Ölçülen yanılgı (eşit ağırlık, temettülü, bugünkü − o günkü üyeler, yılda): BIST 100 2001–2026 7 puan, 2006–2026 7,5 puan, 2021–2026 15 puan; BIST 30 2006–2026 9 puan.
- Eski üyeler ilişki istatistiğinin tablosuna bilerek girmez: sektör ortalamalarını ve deneme sayısını değiştirirdi. Sektör eşiği de tabloda olmayan eski üyeyi saymaz (`causal/sectors.py`); yoksa tek hisseli Cam ve Spor sektörleri oluşurdu.
- Eski üyeler bugünkü hisselerin sektör karşılaştırmasına da girmez (`fundamentals.peer_symbols`): taramanın sektör farkı ve ucuzluk tablosu değişmez.

## 22.12: FRED kapalıyken faizin yedeği (G-992)

- EUR için ECB mevduat faizi, USD için BIS `D.US`. BIS'in EUR serisi (`D.XM`) kullanılmaz. Neden: 2024'ten önce mevduat faizini değil ana yeniden finansman faizini verir; seri ortasında tanım değişirdi.
- Yedek sadece FRED hata verince okunur. Neden: 22.12 ölçümünde değerler aynı çıktı, ama tek kaynak kalması kaynak farkını önler.

## 22.12: BIST'te büyüme her şirkette reel, rakamlar açıklandığı gibi (G-953)

- Neden: enflasyon muhasebesi yapan şirketin büyümesi zaten reeldi; yapmayanınki (THYAO, bankalar, sigortalar) nominal olduğu için sıralamada enflasyon kadar yukarıda çıkıyordu. PEG de aynı büyümeyi kullanır.
- Her çeyrek kendi ayından son dönemin ayına TÜFE ile çevrilir, büyüme bu toplamlardan bulunur; F/K gibi oranlar nominal rakamla kalır.
- 2022 yılından itibaren geçerli: enflasyon muhasebeli ilk yıl. Kayıt sürümü değişmez, hesap okurken yapılır.
- Sigorta ölçümü (22.12): SEDDK sigortalarda enflasyon muhasebesini uygulatmıyor. TURSG 2025 net kârı 19,5, ANSGR 2026 9 ay konsolide 11,6, ANHYT 2026/3. çeyrek 2,3 milyar TL açıklandı; kayıttaki rakamlar aynı.

## 22.12: 2005 öncesi kurlar ECB'nin günlük kurundan (G-991)

- ECB'nin euro kurları kullanılır, BIST fiyatlarıyla aynı dosya ve aynı birleştirme yoluyla. Neden: TRY'yi 1999'dan beri yeni lira cinsinden verir, anahtarsızdır, kaynak belirtilerek kullanılabilir.
- Kur ölçeklenmez. Neden: hissedeki gibi düzeltme çarpanı yok; iki kaynağın farkı (ortanca %0,2–0,7) saat farkıdır.
- Sınır: ECB kuru 14:15'te belirlenir. Şubat 2001 gibi günlerde gün sonu kurundan %20'ye kadar ayrılabilir.

## 23.12: Alman şirketlerinin eski yılları ariva.de'den, denetlenerek (G-997)

- Yahoo 4–5 yıl verir. Denenenler: stockanalysis (5 yıl), finanzen.net ve boerse.de (7 yıl), filings.xbrl.org (Alman şirketi yok), onvista (otomatik okumayı yasaklıyor). ariva.de 1996–2005'ten beri verir, robots.txt bu sayfalara izin verir. Alt notunda verinin başka site ya da yazılımda kullanımı için başvuru istenir: veri kişisel kullanım için gizli pakette durur; topluluğa açmadan önce lisans gözden geçirilmeli.
- 2022–2025'te Yahoo ile fark %1'in altında olan payı: satış %94, net kâr %92, özkaynak %96, toplam varlık %81; FAVÖK %21, faaliyet kârı %12 (tanımları farklı). Bu yüzden kalemler topluca değil, şirket şirket kabul edilir: ortak yılların en az %60'ı %2 içinde tutmalı. BMW'nin özkaynağı, Deutsche Telekom ve Rheinmetall'in net kârı 2022–2023'te azınlık payını içerdiği için dışarıda kaldı.
- Bilinen 20 şirketin 2001–2012 satış ve kârlarıyla karşılaştırma: 82 rakamın 68'i %3 içinde. Kalanların çoğu sonradan düzeltilmiş rakamdır (satılan bölüm çıkarılmış): eski yıllarda hafif bir geleceği bilme payı vardır, giderilemedi.
- Pay sayısı en tehlikeli kalemdir: sayfa bugünkü bölünmelere göre yazar, ham kapanışla çarpılınca piyasa değeri katlarca yanlış çıkardı. İki bağımsız yol %15'ten çok ayrılırsa boş bırakılır. Lufthansa, TUI, Vonovia, Qiagen'de eski yıllarda F/K ve PD/DD yok; ROE ve büyüme var.
- Sayfada borç kalemi yok. Piotroski puanı iki yılda da borç yoksa borcu sıfır sayar; bu yıllarda saymaz, boş bırakır (borçlu şirkete yanlış puan verirdi).
- Çeyrekler alınmadı: SAP'nin 2023–2025 üçüncü çeyrekleri dokuz aylık toplam yazılmış.

## 22.12: Eski parametre taramasının sunucu kodu silindi, ileri test karnesi kaldı (G-1001)

- 19.12'de (G-844) `/api/strategy/sweep` testler onu kullandığı için bırakılmıştı. Ekrandan çağrılmayan yolu sınamak programı korumaz; pazar kuralı, nakit faizi ve maliyet tek, toplu ve portföy testlerinde ayrıca denetleniyor.
- Birlikte gidenler: `sweep_report`, `walk_forward_report` (eğitimde seç, sonraki yılda ölç), `run_strategy_code_grid`, `deflated_sharpe`. Gerekirse git geçmişinde: 2a7f411.
- İleri test karnesinin ekranı 12.12'de bilerek kalktı (G-540, Yağız: "Arayüzden kaldır, veriyi sakla"). Kağıt işlem kayıtları birikmeye devam ediyor ve HEDEF.md en az 3–6 ay sonra ölçülmesini istiyor; hesabı bu yüzden duruyor.

## 22.12: Ayarlar'dan veri anahtarı girme bölümü kalktı (G-984)

- Yağız: "veri anahtarı sekmesini kaldıralım". Veri paketi, haber arşivi ve BIST finansalları hesapla iner (G-983); uyarılar girişe yönlendirir.
- Daha önce kaydedilmiş `VELA_VERI_ANAHTARI` okunmaya devam eder (geçmiyorsa giriş istenir). Neden: güncelleme kimsenin verisini kesmesin; gece işleri de ortam değişkenini kullanır.

## 22.12: Hatalı kur günü, ECB'nin üç günlük aralığından %5 uzaklıkla ayrılır (G-993)

- Tek günün ECB kuruyla değil, önceki–aynı–sonraki günün aralığıyla karşılaştırılır. Neden: ECB kuru 14:15'te, Yahoo kapanışı gece belirlenir; arada olan gerçek hareket ertesi ECB gününde görünür.
- Eşik %5. Neden: 10 kurun 2000–2026 ölçümünde gerçek kriz günleri en çok %4,7, hatalı günler en az %5,4 uzakta. %2–3'lük birkaç şüpheli gün bilerek bırakıldı.
- ECB kurları artık haftada bir baştan iner (tek istek), çünkü yeni günler de denetlenir.

## 22.12: Giriş yapan kişi veri paketini anahtarsız alır; depo anahtarı bulutta kalır (G-983)

- Yağız: "bu olunca veri anahtarı girmeye gerek kalmasın". Anahtar programa ya da kişiye gönderilmez: Supabase işlevi (`bulut/veri.ts`) girişi denetler ve süreli indirme bağlantısı verir. Neden: anahtarı alan kişi hesabı kapatılsa da okumayı sürdürürdü.
- İşlev sadece programın indirdiği dosyaları verir; dosya işlevden geçmez (ücretsiz planın trafiği dolmasın).
- Kayıtlı anahtar varsa önce o kullanılır; GitHub onu kabul etmezse giriş yapılmış hesapla sürer. Ayarlar'daki anahtar kutusu da kalkacak (Yağız, 22.12), ama gerçek girişle veri indiği doğrulandıktan sonra: arada kimse verisiz kalmasın. Kayıtlı anahtar kutu kalkınca da okunur.
- Hesabı olan herkes gizli fiyat paketini okur: yeni kayıtlar açılmadan önce veri lisansı yeniden değerlendirilmeli.

## 23.12: Kalite puanına brüt kâr / toplam varlık girdi, ağırlıklar ve üst sınır aynı (G-1013)

Yağız 23.12 ("1. olsun"): ölçülen kazanç anlamsız olduğu halde ölçünün eklenmesini istedi. Ölçüm (S&P 500, 2012–2024, geliştirme dönemi): eski üç ölçüye eklemek yılda +0,22 puan (t 0,43), yani şanstan ayırt edilemez. Kaynak: Novy-Marx (2013).

- **Karar:** kalite (23) dört ölçünün ortalaması oldu: Piotroski, net kâr marjı, brüt kâr / varlık, borç / özkaynak. Grup ağırlıkları değişmedi. Bütün listelerde aynı kural geçerlidir; BIST, DAX, FTSE ve Nikkei'de geçmiş testi yapılmadı.
- **Finans şirketleri:** banka, sigorta, aracı kurum, borsa, finansal teknoloji ve diğer finans şirketlerinde kullanılmaz (kaynak çalışma da finansı dışarıda bırakır). Varlıklarının çoğu müşteri parasıdır (LSEG %1, CME %3). Kalitesi kalan ölçülerden hesaplanır. Katalogda finans yazan dört şirketin sektörü düzeltildi: CBRE, CSGP, INVH gayrimenkul, EFX iş hizmetleri.
- **Üst zaman dilimi:** `g.haftalik` ve `g.aylik` sadece ilk dokuz oranı taşıyordu; ROA, brüt marj, PEG, Piotroski gibi yedi oran hep boş geliyordu. Artık hepsi taşınır.
- **Brüt kârı olmayan şirket** cezalandırılmaz, ölçü ortalamaya girmez. Brüt kâr satıştan büyükse (SAHOL, IBKR) ölçü boş kalır.
- **Puan değişimi (22.12 verisi, sektör düzeltmeleri dahil):** ortalama mutlak değişim BIST 100'de 1,2, S&P 500'de 1,7, FTSE 100'de 1,2, Nikkei 225'te 1,9 puan (69 üzerinden). En iyi 20 hissenin BIST 100'de 17'si, S&P 500'de 18'i aynı kaldı. En çok değişen: EFX +10,7, IRM +9,1, COST −8,7, ELV −8,0.
- **Sağlık hizmetleri:** hastane, sağlık sigortası ve laboratuvarda da kullanılmaz. Çoğu tazminat ve personel giderini satış maliyetine yazmaz (UNH: brüt marj %88, faaliyet marjı %5; UHS, ELV, CVS, EHC, THC benzer). Rakamdan ayıran bir eşik bulunamadı: Datadog, Expedia, Rentokil gibi şirketlerde aynı marj farkı gerçek. Bu yüzden kural sektöre bağlandı ve katalogda "Sağlık", "Tıbbi cihaz" ya da "Biyoteknoloji" yazan 17 şirket yeni "Sağlık hizmetleri" sektörüne alındı; F/K gibi ölçülerde de artık kendi benzerleriyle karşılaştırılırlar. Brüt kârı doğru görünenler de (CI, LH, FME.DE) bu ölçüyü kaybeder. Endeks güncellemesi yeni hastane ve bakım şirketini bu sektörle ekler; Nasdaq sağlık sigortasını ayrı yazmayabilir, yeni giren sigortacının sektörü elle denetlenmeli.
- **Bilinen eksik:** sağlık dışında da maliyetin bir kısmını satış maliyetine yazmayan şirketler olabilir (şüpheli: RRC, CAR, SVT.L). Bunlar ayrılmadı.
- G-948'deki geçmiş testi eski üç ölçülü kaliteyle yapıldı; yeni puanla tekrarlanmadı (her tekrar yeni bir denemedir).

## 23.12: Sonucun yanında güvenilirliği de yazar: gereken süre, ayarların ortalaması, en iyi 5 işlem (G-1010, G-1011, G-1012)

Yağız 23.12 ("1. ve 2. olsun ve geliştirmeler"): 22.12 kaynak araştırmasının hesabı değiştirmeyen üç önerisi. Hiçbiri kararı ("final testine hazır" gibi) değiştirmez, sadece bilgi verir.

- **Gereken süre:** "iyi strateji" bilgi oranı 1 olandır (al-tut'a yıllık farkı, farkın oynaklığı kadar); süre, karnenin kendi güven aralığıyla %80 olasılıkla "iyi" çıkacağı uzunluktur: (1,96 + 0,84)² = 7,8 yıl. Denenen takip arttıkça (Bonferroni) uzar; durdurulan takip de sayılır, yoksa kötüleri durdurmak kalanı kanıta yaklaştırırdı. GitHub'daki beş sabit strateji ekranda olmadığı için burada sayılmaz (karnede sayılır). Takibin o ana kadarki farkından süre hesaplanmadı: kısa kayıtta o fark gürültüdür. İleri test karnesi ekranı 12.12'de kaldırıldığı için sayı "Sanal portföyde takip" tablosundadır; `/api/karne` da taşır.
- **Ortalama:** ayarların tek tek ölçülerinin ortalamasıdır, ayarları birlikte kullanan portföy değildir (onun Sharpe'ı daha yüksek çıkar ve beklenti olarak okunursa yanıltır). 3'ten az işlemli ve hatalı ayar girmez. Her ayar kendi al-tut'uyla karşılaştırılır: bir sembolde hata veren ayarın al-tut'u da o sembolsüzdür.
- **En iyi 5 işlem:** portföye net bileşik katkısı (maliyet, ödünç ve kaçırılan faiz düşülmüş) en yüksek 5 işlemin günleri nakde çevrilip aynı motor, maliyet ve faizle yeniden ölçülür. 5 ve daha az işlemde sayı yerine uyarı yazılır. Her strateji en iyi işlemleri çıkınca düşer: tek başına eleme ölçütü değildir, sadece kazancın kaç işleme dayandığını gösterir.

## 23.12: Piyasası kapanmamış günün fiyatı kapanış sayılmaz (G-1061)

- **Sorun:** Yahoo gün içinde o anki fiyatı "kapanış" sütununda verir. Önbellek aynı gün yeniden sormuyordu, sanal portföy bu fiyatı kalıcı yazabiliyordu. 22.12 gece paketinde 100 BIST hissesinin 94'ünün kapanışı yanlıştı: öğlenki çalışma yarım mumu sakladı, akşam Yahoo o günü vermediği için eldeki kaldı.
- **Karar:** Kapanış saatleri tek yerde (`data/market_close.py`); gün, kapanıştan 30 dakika sonra bitmiş sayılır. Önbellek bitmemiş günü işaretler ve kapanınca yeniden ister; gelmezse mum ekranda kalır ama sanal portföye yazılmaz. Gece işi bitmemiş günü saklamaz ve pakete koymaz.
- **Bedeli:** Yahoo bir günü geç verirse o gün pakette ve hizalı tabloda ertesi çalışmaya kadar eksik olur (döviz ve vadelide akşam çalışmasında hep). Eksik gün yanlış günden iyidir; program paketten sonraki günleri kaynaktan ister.

## 23.12: OECD güven serileri strateji testinde yasak, grafikte kalır (G-1030)

- 8 seri de OECD'nin öncü gösterge akışından (`DSD_STES@DF_CLI`, "AA") gelir. Aylık değişimlerinin gecikme-1 özilişkisi .70–.92; ham serilerde (işsizlik, büyüme) sıfıra yakın. Bu, iki yönlü yumuşatma izidir: bir ayın değerine sonraki aylar karışır. OECD belgesi süzgeci öncü gösterge için anlatır, güven serilerinin adını vermez: çok olası, kesin değil.
- Yayın tarihini geciktirmek düzeltmez (değer sonradan değişir) ve geleceğe bakma denetimi fiyatı keser, makro dosyayı kesmez; bu yüzden denetime bırakılmadı, seri yasaklandı.
- Eski adaylar silinmez, "geleceğe bakıyor" sayılır. Şans testinin ailesinde kalırlar: denenmişlerdir, çıkarmak çıtayı düşürürdü.

## 23.12: Boştaki para eski yıllarda da faiz kazanır; kayıtlı sonuçlar değişmez (G-1031)

- Eski kararlar G-743'te sadece nedensellik tablosuna verilmişti ("backtest sonuçları değişmesin"). Sonuç: 2000'de başlayan euro testinde 14 yıl faizsizdi; nakitte bekleyen strateji olduğundan kötü, al-tut'un Sharpe'ı olduğundan iyi görünüyordu.
- Kayıtlı adaylar yeniden hesaplanmaz: şans testi nakit faizini beceri saymadığı için p-değeri neredeyse değişmez (ölçüldü). Eski ve yeni oturumun yıllık getirisi yan yana konurken yarım puana kadar fark bundandır.
- Eski adayın şans testi o günkü nakit hesabıyla yapılır (`history=False`): eğride olmayan faiz çıkarılsaydı aday yanlışlıkla kötü ölçülürdü.

## 23.12: Finansal borç kiralamayı içerir, FD/FAVÖK ve Piotroski faaliyet kiralaması olmadan (G-1072)

- **Neden içerir:** UFRS'de (Avrupa) ve Yahoo'nun borç rakamında kiralama borçtur; SEC kaydında yoktu. Aynı puanda Microsoft'un borç/özkaynağı 0,13, Yahoo tanımıyla 0,33'tü.
- **FD/FAVÖK neden ayrı:** ABD muhasebesinde faaliyet kirası FAVÖK'ten düşülür. Borca da katılırsa kira iki kez sayılır, ABD şirketleri pahalı görünür.
- **Piotroski neden ayrı:** faaliyet kiralaması ABD bilançosuna 2019'da girdi; borç bir yılda artmış görünürdü.
- Sadece kiralaması bilinen şirkette borç boş kalır: asıl borç başka bir etikette olabilir. Borç/özkaynakta 2019'da ABD'de bir basamak vardır (Avrupa'da da, UFRS 16).

## 23.12: Açığa satışta satılan adet sabittir (G-1070)

- **Eskisi:** motor açık pozisyonu her gün sermayenin %100'üne maliyetsiz geri ayarlıyordu. Sonuç, programın kendi işlem listesiyle ve backtesting.py/vectorbt ile tutmuyordu; çoğu sembolde zarar olduğundan büyük görünüyordu.
- **Yenisi:** hedef pozisyon değişmedikçe adet değişmez. Zarar büyürse pozisyon sermayeden büyük olabilir; sermaye biterse test 0'da kalır (teminat çağrısı modellenmez).
- **Değişmeyen:** çok sembollü portföy ağırlıkları her gün dengelemeye devam eder (portföyün tanımı); 0–1 arası alım pozisyonları da eskisi gibidir. Nakit faizi ve ödünç maliyeti pozisyonun oranını değiştirmez (küçük yaklaşım).
- Kayıtlı eski sonuçlar yeniden hesaplanmaz: açığa satan eski ve yeni test yan yana konursa fark bundan olabilir. Sanal portföyün getirisi günlükten hesaplandığı için yeni kurala geçer.

## 23.12: 2000 öncesi yalnız DAX ve NASDAQ-100'de, yalnız bütün semboller eskiyse (G-1033)

- Neden: şans testinin gücü. Gerçek bir üstünlük (kalan Sharpe 0,5) 200 deneme içinde 2000'den başlayan geçmişle yaklaşık %25, 1985/1987'den başlayanla %47 olasılıkla kanıtlanıyor (23.12 ölçümü).
- Karışık sepet 2000'de başlar: yoksa ilk 15 yıl tek endeksin sonucu olur ve sepet diye okunurdu.
- O yıllar artık görülmüş veridir: iki sabit kural 23.12'de bir kez sınandı (NASDAQ-100 50/200 kaldı, DAX "Kış yarısı ve trend" kanıtsız); bu yıllar "hiç görülmemiş" kanıt sayılmaz.
- Euro 1999'da başladığı için DAX'ta boştaki para o yıllarda Almanya'nın politika faizini (Bundesbank repo faizi) kazanır; ECB mevduat faizinden yaklaşık 1 puan yüksek bir seridir, 1999 başında basamak olur.

## 23.12: Fiyat geçmişindeki yanlış basamaklar kaynağına göre üç yolla düzelir (G-1067)

- **BIST:** 2012 sonrasında da düzeltilmiş kapanışın katsayısı İş Yatırım'dan alınır; günlük hareketler Yahoo'nunkidir. %8'den büyük basamakta günün hareketini büyüten taraf kaybeder: 100 hisseden FENER (11.10.2018 bedellisi) ve GLYHO'da (01.08.2014) kaynaklar uyuşmuyor, Yahoo'nunki kaldı.
- **Yabancı hisseler:** ikinci ücretsiz kaynak yok. Eski şirketin serisi ve ana listelemeden önceki donuk günler atılır (`FIRST_DAY`), tek günlük yanlışlar elle yazılmış getiriyle düzelir (`STEP_RETURNS`). Dağıtılan hissenin değeri bilinmeyen 13 hissede o günün endeks getirisi yazıldı: ölçüm değil, en az zararlı tahmin.
- **Aralık dışı kapanış:** ancak iki komşu kapanış da aralığın ucuna çok daha yakınsa düzelir. Londra'da aralık dışı 1.500 kapanışın çoğunda yanlış olan kapanış değil aralıktı (az işlem gören günler); hepsini kırpmak doğru kapanışları bozardı.
- Ölçüm (eşit ağırlık, bugünkü üyeler, yıllık): Nikkei 2001'den beri %22,9 → %12,1; DAX 40 2000'den beri %11,7 → %10,8; FTSE 100 %10,6 → %9,8; BIST 100 2024'ten beri %14,2 → %16,6; S&P 500 aynı. Bu hisselerle önce yapılmış testler yeniden çalıştırılmalı; endeksin kendisiyle yapılanlar etkilenmez.

## 23.12: Yanlış pay sayısı okunurken onarılır, onarılamayan boş kalır (G-1062)

- **Sorun:** Piyasa değeri = pay sayısı × ham fiyat. SEC'te 100 kadar şirketin bazı dönemlerinde pay sayısı bin ya da milyon kat yanlış ya da simgesel (1, 100, 1000). Yahoo bölünmeden sonra eski dönemlerin pay sayısını da yeniler, fiyatla birlikte bölünme iki kez sayılır: 83 Japon hissesinde F/K ve PD/DD geçmişi 2 ile 25 kat yüksekti. BRK-B'de sayı A sınıfı karşılığıydı.
- **Karar:** Onarım kayıt okunurken yapılır (`data/share_counts.py`), diskteki kayıt ve SEC'ten indirme değişmez. Bölünmelerden arındırılmış sayının komşu dönemlere uyması ölçüdür; uymayan sayı boşaltılır ve önceki dönemin payı kullanılır.
- **Bedeli:** Yahoo kaynaklı hissede son bölünmeden sonra dönem açıklanana kadar piyasa değerli oranlar boştur (bugün 6861.T, 8766.T, FCIT.L): sayının eski mi yeni mi olduğu ayırt edilemez. Bütün dönemleri aynı katla yanlış olan şirketi bu yöntem görmez.
- En yeni dönemde 6 kattan büyük artış sonraki döneme kadar boş kalır. Fiyatı tam 2 ya da 3 kat düşüren şirket ayrılması bölünmeden ayırt edilemez (fiyat verisinde bölünme listesi yok): öncesinde az dönem varsa ya da kaynak Yahoo ise pay sayısı yanlış bölünebilir.
- Piotroski'nin "yeni pay çıkarmadı" ölçütü bölünmeyi artık pay artışı saymaz.
- 69 puanın geçmiş testi (G-948) onarımdan önce yapıldı, tekrar edilmedi.

## 23.12: Kayıt herkese açık, veri paketi onayla (G-1130)

- Neden: `vela-veri` gizli kalmalı, ama giriş yapan herkes veri paketini indirebiliyordu. Onay sunucuda (`uyeler` tablosu ve `veri` işlevi) aranır; programdaki yazı sadece bilgidir.
- E-posta doğrulanmaz: Supabase'in ücretsiz posta sunucusu yalnız proje ekibine yollar, ücretli hizmete geçilmez. Bu yüzden onay e-postaya değil, kişinin programında gördüğü koda bakılarak verilir. Bedeli: unutulan şifre e-postayla yenilenemez.
- Onaysız hesap da eşitlenir (hesap başına 2 MB). Onay bekleyen 50 hesapta yeni kayıt durur: otomatik hesaplar ücretsiz veritabanını dolduramaz. Bedeli: kötü niyetli biri kaydı geçici olarak kapatabilir.

## 23.12: Endeks listesinde pay da al-tut da o günün üyelerine dağıtılır (G-1032)

- Araştırma oturumları bugünkü üyelerle ölçülüyordu; toplu test ve strateji karması eski üyeleri alıyor ama al-tut'u ve payları bütün sembollere dağıtıyordu. Hisse endekse girmeden önce yükseldiyse bu al-tut'a yazılıyordu. Ölçüm (2000–2024, eşit ağırlık): DAX 40 %11,2 → %5,7, S&P 500 %18,0 → %12,3; ayrı yazılmış bir hesapla aynı.
- Eski üyeler oturumda ayrı sütunda (`former`) durur. Neden: "Bugün ne diyor?" ve takip, oturumun listesini kullanır; endeksten çıkmış hisseyle işlem yapılmamalı. Sütunu boş olan eski oturum eski hesapla kalır: final testi geliştirme dönemiyle aynı hesaptır.
- Endeksten çıktığı gün satılamayan (tavan/taban) hisse satılana kadar payda sayılır; üyelik satışı zorlasaydı kilitli günde satılmış gibi olurdu.

## 23.12: Yeni başlıklar da batch işiyle sınıflanır; haber sayfaları kendiliğinden güncellenir (G-1050, G-1051, G-1052)

Yağız 23.12 kartta "Üçünü de düzelt".

- **Neden batch:** 19.12–22.12 arasında 25 taramanın 4'ü yeşildi (14 Flex zaman aşımı, 6 Flex 503, 1 süre bütçesi). Başlık kaybolmadı ama yeni satırların %67'si zaten beklemeye kalıp batch'e gidiyordu (ortanca 5,5 saat gecikme). Canlı istek kalkınca bu hata kaynağı kalkar.
- **Bedeli:** hiçbir yeni başlık taramanın içinde sınıflanmaz; en yeni başlıkların türü çoğunlukla sonraki taramada (yaklaşık 4 saat) gelir. Batch işi en çok 24 saat sürebilir; nadir tür alan başlık iki ayrı batch işi ister (G-818), yani en az iki tarama (yaklaşık 8 saat). Geri dönüş: `--yeni canli`, ya da `vela-veri` değişkeni `HABER_BEKLEYEN=canli` (bekleyenlerle birlikte bütün yol).
- **Kendiliğinden güncelleme:** eşik 4 saat (tarama sıklığı). Arşivde sadece haber dosyaları iner, fiyat paketine dokunulmaz; başarısız deneme 30 dakika tekrarlanmaz ve sayfaya hata yazmaz (düğme yazar).

## 23.12: Endeks listesinde satırın al-tut'u da üyelik günlerinde; eşitlik yarım sayılır (G-1160)

- Toplu test satırı ve çapraz test, al-tut'u hissenin bütün geçmişinde ölçüyordu, stratejiyi sadece endekste olduğu günlerde. Hisse
  endekse çoğu zaman yükseldikten sonra girer; strateji bu yüzden olduğundan kötü görünüyordu.
- Al-tut artık üyelik günlerinde alımda olan bir stratejidir: aynı maliyet, tavan/taban kuralı ve boştaki paranın faizi.
- Çapraz testte strateji al-tut'la aynıysa bu yenilgi değildir: şans hesabında yarım sayılır (yoksa 0/54 "geride" çıkardı).
- Eski toplu ve çapraz test sonuçları yeniden hesaplanmaz; endeks listelerinde tekrar çalıştırılmalı.

## 23.12: Endeks ve emtiada açığa satışın teminatı ile satış tutarı da faiz kazanır (G-1038)

- **Sorun:** Boştaki pay 1 − |ağırlık| sayılıyordu: −1'de 0. Endeks açığa vadeliyle satılır; vadelinin fiyatı faizi içerir (vadeli getirisi ≈ endeks getirisi − faiz) ve teminat faizde kalır. Yani −1'in getirisi = −(endeks − faiz) + faiz = −endeks + 2 × faiz. Eski hesap yılda 2 × faiz eksikti (euroda 1995–2004'te ~5 puan).
- **Karar:** Endeks ve emtiada boştaki pay 1 − ağırlık. Alım pozisyonları değişmez. Hep açıkta duran strateji şans testinde artık ~0 avantaj gösterir; eskiden cezalıydı.
- **`=F` sembolleri de aynı kuralda:** Yahoo'nun serisi vade geçişlerini düzeltmeden ekler, uzun dönemde spotu izler (ES=F %6,35, S&P 500 %6,37 yılda, 2000–2026); içine gömülü faiz farkı yoktur.
- **Kalan sapma:** Fiyat endeksinde (S&P 500, NASDAQ-100) temettü hesapta yok; açığa satış yılda temettü kadar iyi görünür, sonuçta notla yazar. DAX ve MDAX getiri endeksidir, sapma yok. Emtiada vade farkı faizden farklı olabilir (ör. petrol).
- **Değişmeyenler:** Hissede satış tutarının faizini aracı kurum bireysel müşteriye genelde vermez, ayrıca ödünç maliyeti vardır. Dövizde borç alınan paranın faizi hesapta yok. İkisi de eski hesapta kalır.
- Kayıtlı eski sonuçlar yeniden hesaplanmaz: eski endeks açığa satışları olduğundan kötü görünür, karşılaştırmak için yeniden test edilir. Şans testini kolaylaştırmazlar.

## 23.12: Karşılaştırma endeksleri 1985'ten; geç başlayan seri uyarıdır, hata değil (G-1161)

- S&P 500, FTSE 100 ve Nikkei 225, NASDAQ-100 ile aynı günden (1985-10-01) başlar. Yahoo'da daha eskisi var ama dolar faizi Eylül 1985'ten beri; ortak gün sepet testlerini de eşit tutar.
- 23.12 ölçümü: 1985-1999 yıl sonu kapanışları bilinen değerlerle aynı, eksik ya da tekrarlı gün yok (Nikkei'de 1985 ve 1986'nın son günü hariç). S&P 500 açılışı çoğu yıl bir önceki kapanıştır: açılışla işlem yapan kural o çeyreklerde çalışmaz.
- BIST 100 2000'de kalır: Yahoo'da Temmuz 1997'de başlıyor, TL politika faizi 2002'den.
- Geç başlayan yardımcı seri testi durdurmaz, "Eksik veri" uyarısı verir: strateji o seriyi sadece ek süzgeç olarak kullanıyor olabilir.

## 23.12: Atölyede başlangıç günü ölçümü kırpar, veriyi değil (G-1037)

- Kod bütün geçmişte çalışır, fiyatlar ve pozisyonlar sonra seçilen günden kesilir (final testiyle aynı yol): 200 günlük ortalama ilk gün hazırdır.
- Hazır kalıpların "denendi" kaydı başlangıç gününe göre ayrıdır; şans testinde ise bütün denemeler sayılmaya devam eder. Aynı kuralı farklı başlangıç günleriyle denemek de denemedir.

## 23.12: Isı haritası elimizdeki veriden çizilir, eksik değer uydurulmaz (G-1110)

Yağız 23.12: "bist 30 nasdaq 100 de ülkeye göre haritalı gösterelim, TradingView'da olduğu gibi"; "Piyasa bakışına eklensin üste sekme olarak".

- **Şirket başına bilanço indirilmez:** pay sayısı veri paketinden ve gece kaydından gelir. Neden: S&P 500 için yüzlerce ayrı istek dakikalar sürerdi. **Bedeli:** kaydı olmayan hissenin piyasa değeri bilinmez (23.12'de 1.033 üyenin 10'u); kesik çizgili kutu endeksin ortanca boyunu alır, değer uydurulmaz.
- **Günün aralığı dışındaki kapanış atılır:** 21.12.2026'da 7 Londra hissesinin kapanışı günün en yüksek/en düşüğünün dışındaydı (PSH sahte -%35). %1'den fazla dışarıdaki gün atılır; son iki güne denk gelirse 1 günlük değişim boş kalır. Fiyat verisinin kendisi düzeltilmedi.
- **İki pay sınıfı:** GOOGL/GOOG, FOXA/FOX, NWSA/NWS'de her sınıf şirketin bütün değerini taşır; kutular ikiye bölünür, yoksa şirket iki kat görünürdü. PDD'nin bir ABD makbuzu 4 paydır; değeri dörde bölünür (509 yerine 127 milyar $).
- **Londra'da dolar/euro ile fiyatlanan hisse** (CPG, IHG, MTLN) haritada son günün kuruyla sterline çevrilir; komşu kutularla aynı ölçü olsun. Kur yoksa değer bilinmiyor sayılır.
- **14 geniş sektör:** katalogdaki 100'den çok ince sektör haritada okunmaz; sektör adına tıklayınca ince sektörler açılır.

## 2026-12-23 · İleri günlükte kapanıştan önce yazılmış satırlar sayılmaz, silinmez (G-1069)
- Karar: `recorded_at` anında o günün piyasası kapanmamışsa satır okurken hesaptan çıkarılır (`journal.final_rows`); `kayit/ileri` dalındaki dosya değişmez. Gün verilmeyen çalışma son 7 iş gününün eksik, kesinleşmiş günlerini yazar.
- Neden: 850 satırın 570'i gün ortası fiyatıyla yazılmıştı (sinyal ve kapanış yanlış). Silmek geri alınamaz; okurken ayıklamak geri alınabilir (Yağız'ın 23.12 talimatı: önerilen seçenek, veri kalsın).
- Sınır: çıkarılan günlerin arası tek adım sayılır; o aralıkta strateji son geçerli pozisyonunu taşımış kabul edilir.

## 23.12: Oto Trend çizgisi kapalı formülle; kırılım işareti eski hesapla aynı kalır (G-1080)

- Hızlandırılan göstergelerin yedisi eski hesapla son basamağa kadar aynı (aynı toplama sırası: `np.vecdot`, satır satır bitişik tablo). Oto Trend'de mum başına `np.polyfit` yerine kapalı regresyon formülü kullanılır; çizgiler son basamaklarda ayrılabilir (372.000 mumda ölçülen en büyük göreli fark 3e-14).
- Kırılım bir karşılaştırma olduğu için son basamak sonucu değiştirebilir: kapanış çizgiye göreli 1e-9'dan yakınsa o mum eski yöntemle hesaplanır. Böylece işaretler (ve onlara bağlı strateji sonuçları) değişmez.
- Bütün tabloyu `np.polyfit`'e topluca vermek denendi ve bırakıldı: bir mumun son basamağı tablodaki sonraki mumlara bağlı çıkıyor, geleceğe bakmama testi bunu yakalıyor.

## 23.12: Alarmın eşitlenen kimliği `uid`; son kontrol ve tetiklenmeler eşitlenmez (G-982)

- **Kimlik:** `id` her bilgisayarda 1'den başladığı için çakışır; eşitlemede `uid` kullanılır. Eski alarmın `uid`'si tanımından hesaplanır: aynı yedekten iki bilgisayara gelen alarm iki kez görünmez.
- **Eşitlenen:** tanım, not, tekrar, açık/kapalı, kurulma zamanı. Son kontrol günü ve tetiklenmeler her bilgisayarda ayrıdır (her kontrolde değişir, sürekli eşitleme isterdi). Yeni gelen ya da başka yerde yeniden açılan alarm geçmiş günler için çalmaz.
- **Silme:** tek seferlik alarmın çalınca kendiliğinden kapanması düzenleme sayılmaz; başka bilgisayardaki silme geçerlidir.
- **Bilinen sınır:** strateji alarmı stratejinin dosya adını taşır, kodunu taşımaz. Kod stratejiyle birlikte gelir (3/3); gelen kod eklenmediyse ya da "Alma" denildiyse alarm buradaki kodla çalışır ya da stratejinin burada olmadığını yazar.
- **Durum dosyası:** `esitleme.json`'un kopyası yanında tutulur (`esitleme.yedek.json`). Asıl dosya bozulursa hesap bağı ve sürümler kopyadan okunur; gönderilmemiş değişiklik hesaptakine yenilmez. Dosya hiç yoksa kopyaya bakılmaz: silmek hâlâ sıfırlamaktır.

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

## 2026-12-23 · Kodda verilen oynaklık gerçekleşen oynaklık sayılır, 1,15 ile endekse çevrilir (G-1280)

- **Hata:** `opsiyon(..., oynaklik=g.hv(30))` değeri hiç düzeltilmeden prime giriyordu; oynaklık endeksi yolundaki kullanım fiyatı düzeltmesi yoktu. Satım opsiyonu ucuz, satılan alım opsiyonu pahalı çıkıyor, korunma stratejisi yılda 2–7 puan fazla iyi görünüyordu. Oynaklık endeksi olmayan bütün semboller (hisseler, FTSE, Nikkei, BIST, emtia) etkileniyordu.
- **Karar:** kodun verdiği değer 1,15 ile çarpılıp oynaklık endeksi yerine konur; sonra iki yol aynıdır (`strike_vol`). Kod kendi çarpanını yazmaz.
- **Ölçüm (gerçek Cboe endeksleri, yıllık getiri, hesap / gerçek; yalnız `g.hv(30)`):** PPUT 8,04 / 7,42, BXY 8,29 / 9,55 (1990'dan); PPUT 6,01 / 5,86, BXY 6,50 / 6,75 (2000'den); BXM 5,85 / 5,72; BXN 8,35 / 8,19. Düzeltmesiz PPUT 10,97 / 7,42 ve 9,05 / 5,86. S&P 500'de 2000'den beş strateji, oynaklık endeksli hesaptan en çok 0,7 puan farklı (önce 1–6,4).
- **Seçilmeyen yollar:** (1) 1,20–1,25: S&P 500'e yakın ama NASDAQ-100, DAX ve altında satım opsiyonunu 1–3 puan pahalı yapıyor. (2) Kısa ve uzun dönem oynaklığın karışımı: daha karmaşık, 28 denemede daha iyi değil.
- **Bilinen sınır:** hissede gerçek opsiyon fiyatı yok; not bunu yazar. Kanıt dolaylı: ABD hisselerinde başa baş opsiyonun oynaklığı hissenin oynaklığının 1,02 katı, %5–20 aşağıdaki satım opsiyonu 6,4 puan daha oynak fiyatlanıyor (Xing, Zhang, Zhao 2010; 1996–2005). DAX'ta 2000–2004 için VDAX verisi yok, prim o yıllarda olasılıkla düşük.
