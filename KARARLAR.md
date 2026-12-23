# Kararlar

Her karar için: tarih, karar, neden, değerlendirilen alternatifler.

Eski kararlar `KARARLAR_ARSIV.md`'de (eskiden yeniye). Her çalışmada okunmaz; gerekince Grep ile ara. Koddaki "KARARLAR <tarih>" atıfları da orada olabilir.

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

## 19.12: Dönem tabanı uyarıdır, testi değiştirmez (G-883)

- Soru: Wikipedia kaydı yıldan yıla değişiyor (2.987 madde 2008, 8.363 madde 2021; çatışma 2005'te 275, 2026'da 1.641); olay günleri belli yıllarda yoğunsa "olaysız günler" tabanı farkı dönemden üretebilir mi?
- Ölçüm (19.12, 90 tür × hedef, 5 gün yükselme, S&P 500 / BIST 100 / altın): aynı yılların tabanı bütün günlerinkinden ortanca 0,3 puan, en çok 3,4 puan ayrılıyor. Yıllık tabanların örnek hatası (~0,7–0,9 puan) hesaba katılınca 90 çiftin 5'i uyarı veriyor; bu şans düzeyine yakın. Tek açık örnek salgın × BIST 100 (+3,4 puan, ~4 standart hata; lift +0,5 → −3,0).
- Karar: test ve hüküm bütün günlerin tabanıyla kalır; her pencere `base_year`, `era_shift`, `era_warning` verir, kart uyarı cümlesi gösterir. Neden: etki küçük ve çoğunlukla gürültü; tabanı yıla bağlamak her testin gücünü düşürür (yıl başına ~250 gün) ve kaydırma testini (`step.stats`) yeniden kurmayı gerektirirdi.
- Uyarı eşiği: |fark| > 1 puan VE > 2 × standart hata; rastgele olayda yanlış alarm ~%5.
- Bilinen sınır: gece hesaplanan olay etkileri paketi (`effect_pack`) bu alanları taşımaz; hisse görünümü ve bölüm tablolarında uyarı yok (sadece soru kartı).

## 19.12: Hatalı kapanış sadece hizalanmış tabloda boşaltılır; kalıcı sıçrama kalır (G-884)

- Gerçek tablo (19.12): 247 şüpheli gün (tek günde ×3 / ÷3). 207'si LIN.DE'de (2007-01 … 2008-07 arası iki listeleme karışmış: 32 → 3 → 41 → …). Kalan 40'ı 31 seride kalıcı tek sıçrama: bir kısmı gerçek (FNMA/FMCC 08.09.2008 kamulaştırma, JAL 9201.T yeniden listeleme), bir kısmı düzeltilmemiş bölünme ya da birim değişimi olabilir (CCOLA.IS 2024, eski BIST 2000–2005).
- Kural: sıçrayıp ertesi işlem günü ters yönde aynı ölçüde dönen kapanış ve 60 işlem günü içinde ≥ 3 sıçrama olan dönem (ilk sıçramadan sonuncusuna) tabloda boş. Kalıcı tek sıçrama gerçek olabildiği için kalır; veri karnesi gösterir.
- Neden sadece tablo: depodaki fiyatlar strateji testinin de verisidir; onları değiştirmek ayrı karar ister. İstatistik (İlişki istatistiği, olay kütüphanesi) tablodan okur.
- Geleceğe bakmama istisnası: hata ancak ertesi gün anlaşılır. ×3 sıçrayıp ertesi gün geri dönen gerçek fiyat neredeyse yoktur; seçim yanlılığı ihmal edilebilir. Tablo belgesinde yazılı.
- Tahvil getirileri (^IRX, ^FVX, ^TNX, ^TYX) hiç boşaltılmaz (oran sıfıra yakın getiride anlamsız; G-882 ile aynı liste, `panel.YIELD_SYMBOLS`).

## 19.12: Gemini yan işleri `GEMINI.md` kurallarıyla, her iş ayrı `[gemini]` PR'ı

- Yağız 19.12: Claude kotası bitince Gemini (CLI / Jules) yan iş yapsın; AGENTS.md'yi yeniden yazmak yerine `GEMINI.md` `@AGENTS.md`'yi içe alır ve sınırları ekler (daha kısıtlayıcı olan geçerli).
- İzinli: arayüz/tasarım, i18n en/de, README/rehber metni, küçük bağımsız ekran. Yasak: `causal`, `data`, `research`, `engine`, `validation`, vela-veri, test zayıflatma, `main`'e yazma. Neden: bu alanlar ölçüm doğruluğunu taşır, hatayı geç fark ederiz.
- PR'lar "en fazla 4 eş zamanlı iş" sınırına sayılır; açık Claude işinin dosyasına dokunulmaz; birleştirme Claude incelemesi ve Yağız'ın kartıyla.
- `.gemini/settings.json` `context.fileName` = `["GEMINI.md","AGENTS.md"]` (Gemini CLI resmî ayarı).
- Doğrulanan sınır: Google AI Plus, Gemini CLI'da desteklenmeyen kademe (Google ile giriş ücretsiz kotayı kullanır); Jules sınırları Ücretsiz 15 / Pro 100 / Ultra 300 görev. Jules `GEMINI.md`'yi okumaz, `AGENTS.md`'yi okur: görev metnine eklenir. AGENTS.md'ye yönlendirme satırı eklemek öneri olarak Yağız'a bırakıldı (ajan AGENTS.md'yi değiştiremez).

## 22.12: Parametre aramada 5.000 kombinasyon: süre tahmini iki paylı, büyük oturumun cevabı kısa (G-906)

- Sınırlar (parametre başına 200 değer, 5.000 kombinasyon) sadece `param_grid.py`'de; sayfa `GET /api/research/param-limits` ile okur.
- Ölçüm (22.12, 4 çekirdekli Linux, yapay günlük veri 10–26 yıl): kombinasyon başına 1 sembolde 0,49–0,62 sn, 25 sembolde 0,58–0,65 sn, 100 sembolde 0,71–1,0 sn. Her kombinasyonun kodu ayrı süreçte başladığı için süre sembol sayısıyla çarpılmaz: tahmin = kombinasyon × (0,55 + 0,004 × sembol) sn. Görev metnindeki kombinasyon × sembol × ölçüm formülü 25 sembolde ~20 kat fazla gösterirdi.
- Bu bilgisayarda en az 5 kombinasyonluk bir arama yapıldıysa paylar onun hızına ölçeklenir (Windows'ta süreç başlatma daha yavaş).
- Aday başına sonuç ~145 kB, %90'ı sermaye eğrisi: 5.000 kombinasyonda her yenileme ~700 MB olurdu. Eğriler ayrı sütunda sıkıştırılır; 200'den çok adaylı oturumun cevabı eğrisiz ve ayrıntısız gelir (~14 MB, ~1,5 sn), seçilen aday tek başına tam okunur.
- Bilinen sınır: 5.000 kombinasyonluk tek arama sonuç veritabanında ~270 MB yer tutar.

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

## 23.12: Endeks listesinde pay da al-tut da o günün üyelerine dağıtılır (G-1032)

- Araştırma oturumları bugünkü üyelerle ölçülüyordu; toplu test ve strateji karması eski üyeleri alıyor ama al-tut'u ve payları bütün sembollere dağıtıyordu. Hisse endekse girmeden önce yükseldiyse bu al-tut'a yazılıyordu. Ölçüm (2000–2024, eşit ağırlık): DAX 40 %11,2 → %5,7, S&P 500 %18,0 → %12,3; ayrı yazılmış bir hesapla aynı.
- Eski üyeler oturumda ayrı sütunda (`former`) durur. Neden: "Bugün ne diyor?" ve takip, oturumun listesini kullanır; endeksten çıkmış hisseyle işlem yapılmamalı. Sütunu boş olan eski oturum eski hesapla kalır: final testi geliştirme dönemiyle aynı hesaptır.
- Endeksten çıktığı gün satılamayan (tavan/taban) hisse satılana kadar payda sayılır; üyelik satışı zorlasaydı kilitli günde satılmış gibi olurdu.

## 23.12: Yeni başlıklar da batch işiyle sınıflanır; haber sayfaları kendiliğinden güncellenir (G-1050, G-1051, G-1052)

Yağız 23.12 kartta "Üçünü de düzelt".

- **Neden batch:** 19.12–22.12 arasında 25 taramanın 4'ü yeşildi (14 Flex zaman aşımı, 6 Flex 503, 1 süre bütçesi). Başlık kaybolmadı ama yeni satırların %67'si zaten beklemeye kalıp batch'e gidiyordu (ortanca 5,5 saat gecikme). Canlı istek kalkınca bu hata kaynağı kalkar.
- **Bedeli:** hiçbir yeni başlık taramanın içinde sınıflanmaz; en yeni başlıkların türü çoğunlukla sonraki taramada (yaklaşık 4 saat) gelir. Batch işi en çok 24 saat sürebilir; nadir tür alan başlık iki ayrı batch işi ister (G-818), yani en az iki tarama (yaklaşık 8 saat). Geri dönüş: `--yeni canli`, ya da `vela-veri` değişkeni `HABER_BEKLEYEN=canli` (bekleyenlerle birlikte bütün yol).
- **Kendiliğinden güncelleme:** eşik 4 saat (tarama sıklığı). Arşivde sadece haber dosyaları iner, fiyat paketine dokunulmaz; başarısız deneme 30 dakika tekrarlanmaz ve sayfaya hata yazmaz (düğme yazar).

## 23.12: Endeks ve emtiada açığa satışın teminatı ile satış tutarı da faiz kazanır (G-1038)

- **Sorun:** Boştaki pay 1 − |ağırlık| sayılıyordu: −1'de 0. Endeks açığa vadeliyle satılır; vadelinin fiyatı faizi içerir (vadeli getirisi ≈ endeks getirisi − faiz) ve teminat faizde kalır. Yani −1'in getirisi = −(endeks − faiz) + faiz = −endeks + 2 × faiz. Eski hesap yılda 2 × faiz eksikti (euroda 1995–2004'te ~5 puan).
- **Karar:** Endeks ve emtiada boştaki pay 1 − ağırlık. Alım pozisyonları değişmez. Hep açıkta duran strateji şans testinde artık ~0 avantaj gösterir; eskiden cezalıydı.
- **`=F` sembolleri de aynı kuralda:** Yahoo'nun serisi vade geçişlerini düzeltmeden ekler, uzun dönemde spotu izler (ES=F %6,35, S&P 500 %6,37 yılda, 2000–2026); içine gömülü faiz farkı yoktur.
- **Kalan sapma:** Fiyat endeksinde (S&P 500, NASDAQ-100) temettü hesapta yok; açığa satış yılda temettü kadar iyi görünür, sonuçta notla yazar. DAX ve MDAX getiri endeksidir, sapma yok. Emtiada vade farkı faizden farklı olabilir (ör. petrol).
- **Değişmeyenler:** Hissede satış tutarının faizini aracı kurum bireysel müşteriye genelde vermez, ayrıca ödünç maliyeti vardır. Dövizde borç alınan paranın faizi hesapta yok. İkisi de eski hesapta kalır.
- Kayıtlı eski sonuçlar yeniden hesaplanmaz: eski endeks açığa satışları olduğundan kötü görünür, karşılaştırmak için yeniden test edilir. Şans testini kolaylaştırmazlar.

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

## 23.12: SEC zamanı UTC'dir; yeniden okunan SEC satırının yayın zamanı düzeltilir (G-1053)

- **Kanıt:** kayıttaki 575 SEC satırının 11'i, ilk görüldüğü andan sonraki bir zamanı taşıyordu; ham saatler UTC kabul edilince kapanış sonrasına (21:00) ve açılış öncesine (11–13) yığılıyor.
- **Kural:** `news.RETIMED` (yalnız `sec_edgar`) dışında "eski satır değişmez" kuralı aynen. Başlık ve ilk görülme hiç değişmez.
- **Eski satırlar:** 22.01.2027'ye kadar her okuma 22.11'e döner (`REPAIR_FROM`), böylece 30 günü dolan satırlar da zamanlanmış ilk başarılı okumada düzelir; elle iş akışı gerekmez, yeni istek atılmaz (aynı şirket listesi).

## 23.12: Testlerde tekrar eden iş azdır; birleştirme kuralı ve küçük liste (G-1120)

Yağız 23.12: testleri birleştir, gereksizleri sil, aynı işlemin sonucunu tek değerlendirmede ölç.

- **Ölçüm:** 4.569 Python testinin programa yaptığı 52.493 çağrı argüman ve sonuç özetiyle kaydedildi. Aynı dosyada aynı çağrıyı aynı sonuçla tekrar eden iş, çağrı süresinin %7'si (873 sn'nin 65 sn'si). Bütün çağrıları başka bir testin içinde olan test 88 tane ve toplam 9 sn. 12.12 ve 13.12 denetimlerinin sonucu (belirgin tekrar yok) yeni kodda da geçerli.
- **Asıl kayıp:** üç dosyada toplu testler hazır BIST30 listesiyle çalışıyordu (her istekte 45 sembol indirme ve depoya yazma). Ölçülen kural listeden bağımsız; dört hisselik liste aynı hatayı yakalar.
- **Kural:** (1) Toplu test, tarama ve portföy testleri, liste üyeliğinin kendisini ölçmüyorsa 3–5 sembollük kendi listesini kullanır. (2) İki test aynı çağrıyı aynı girdiyle yapıp sadece farklı alanlara bakıyorsa tek testte birleşir; ikinci testin adı yorum satırı olarak kalır. (3) Ortak çağrı sadece karşılaştırma tabanıysa ve testler ayrı davranış ölçüyorsa birleştirilmez: kazanç istek başına 0,3–0,6 sn, bedeli düşen testin neyi gösterdiğinin bulanması.
- **Silinenler:** başka dosyada aynı çağrıyı yapıp aynı ya da daha fazlasını denetleyen ikizi olan testler (çoğu `tests/kabul` ile sıradan test çifti) ve Streamlit'in kaldırılmasını (G-107, 01.12) bekleyen dört test.
- **Dokunulmayan:** süreç yaşam döngüsü senaryoları (`test_sandbox.py`), sembol tablosu denetimleri (milisaniye), istatistik testleri. Kalan süre tekrar değil sabit bedel: 547 uygulama kurulumu (her biri 0,15 sn, FastAPI yol kaydı), 252 süreç açma ve `score_history` (G-1080 turunda hızlanacak).
- DERSLER'deki "test dosyasına sadece ekleme yapılır" kuralından Yağız'ın açık isteğiyle ayrılındı; birleşen testlerde assert satırları ve yorumları aynen taşındı.
