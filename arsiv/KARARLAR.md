# Kararlar arşivi (25.12.2026'ya kadar)

Bu dosyaya ekleme yapılmaz: yeni kararlar `notlar/` altındaki iş notundadır. Baştan sona okuma, Grep ile ara. Eskiden yeniye.

## 2026-10-30 · Kodlama ajanı: Google Jules, ücretsiz katman

- **Neden:** ek maliyet yok, GitHub ile doğrudan çalışıyor.
- **Alternatifler:** Claude zamanlanmış görev, ayrı Claude Pro hesabı, GitHub Actions + API.
- **Tekrar bakılacak:** 2. hafta; aynı tür görevler Claude ile denenip `OLCUM.md`'deki sayılarla karşılaştırılacak.

## 2026-10-30 · Görev listesi: depoda `BACKLOG.md`

- **Neden:** iki ajan da dosyayı okuyabiliyor; ajan değiştirmek kolay.
- **Alternatif:** GitHub Issues.

## 2026-10-30 · Çalışma sıklığı: günde 1, ilk haftadan sonra 2

- **Neden:** darboğaz ajanın kotası değil, insanın inceleme süresi.
- **Kural:** açık öneri 3 veya fazlaysa ajan yeni görev almaz.

## 2026-11-27 · İlk proje: Strateji Laboratuvarı

- **Neden:** sonuçlar sayı olduğu için testle doğrulanabilir; kariyer hedefiyle (yatırım alanı) örtüşür; izin ya da talep doğrulaması beklemeden başlanabilir.
- **Alternatifler:** işletme izleme altyapısı (talep henüz doğrulanmadı), gayrimenkul veri takibi, alarm botu.

## 2026-11-27 · Dil Python, arayüz Streamlit

- **Neden:** proje sahibi Python'u temel seviyede biliyor; Streamlit arayüzü de Python ile yazılır, ayrıca JavaScript gerekmez.
- **Alternatif:** TypeScript ile web arayüzü (okuması ve test etmesi daha zor).

## 2026-11-27 · Araştırma verisi: yfinance, günlük

- **Neden:** ücretsiz; BIST (`.IS` uzantısı) ve Xetra hisselerini kapsıyor.
- **Sınır:** resmi bir API değil, kişisel kullanım içindir ve bozulabilir. Bu yüzden veri erişimi tek bir modülde toplanır. Sonuçlar dışarıya fiyat verisi olarak yayınlanmaz.

## 2026-11-27 · Kurulum komutu: `bash setup.sh`

- **Neden:** GitHub'ın web arayüzünden yüklenen dosyalar çalıştırma iznini taşımıyor; `./setup.sh` bu yüzden hata verir.

## 2026-11-27 · Kodlama ajanı değişti: Gemini CLI + GitHub Actions (Jules yerine)

- **Neden:** Jules 11 Kasım 2026'dan beri sadece görüntüleme modunda, 31 Aralık 2026'da kapanıyor. Ajan, proje sahibinin Claude kotasından ayrı bir kotayla çalışmalı.
- **Nasıl:** `.github/workflows/ajan.yml` her gün bir kez çalışır. Model ayrı bir Google AI Studio projesinin ücretsiz API anahtarıyla (`GEMINI_API_KEY`) çağrılır. Model adı `GEMINI_MODEL` depo değişkeniyle değiştirilebilir.
- **Güvenlik:** öneriyi ajan değil iş akışının son adımı açar; ana dala yazılmaz. Testler iş akışında tekrar çalışır; `HEDEF.md`, `AGENTS.md`, `DERSLER.md` ve `.github/` değişirse öneri açılmaz.
- **Sınırlar:** ücretsiz katmanda sadece Flash modelleri; gönderilen içerik Google'ın ürün geliştirmesinde kullanılabilir.
- **Alternatifler:** Antigravity + Google AI Plus (muhtemelen bilgisayarın açık olmasını gerektirir), Claude zamanlanmış görevi (proje sahibinin Claude kotasını kullanır), aynı kurulumun ücretli API ile çalışması.
- **Tekrar bakılacak:** 2. hafta karar kapısında `OLCUM.md`'deki sayılarla.

## 2026-11-27 · Piyasalar: BIST, DAX, NASDAQ, altın ve petrol

- **Karar:** proje sahibinin seçimi. Faz 1'de her piyasadan 5 büyük hisse, 3 endeks ve 3 emtia (altın, WTI, Brent); tam endeks bileşenleri Faz 2'de.
- **Neden çekirdek evrenle başlanıyor:** bileşen listelerini doğru tutmak ayrı bir iş; Faz 1'in amacı motoru doğrulamak.
- **Bilinen sınırlar:** vadeli kontrat devirleri, farklı para birimleri ve işlem takvimleri (`HEDEF.md`).

## 2026-11-27 · Varsayımlar: Streamlit arayüzü ve 5 klasik strateji

- **Durum:** proje sahibi bu iki soruyu cevaplamadı; öneriler varsayıldı ve değiştirilebilir.
- **Arayüz:** Streamlit, önce yerel bilgisayarda.
- **Stratejiler:** hareketli ortalama kesişimi, RSI ortalamaya dönüş, 12-1 momentum, Bollinger kırılımı, MACD.

## 2026-11-27 · Mimari yön: ajan araştırır, test edilmiş motor karar verir

- **Karar:** dil modeli tabanlı ajan araştırma, hipotez üretme ve raporlamada; alım-satım kararı sabit kodlu, test edilmiş karar motorunda.
- **Neden:** dil modelinin kararları geçmiş veride güvenilir test edilemez (gelecek sızıntısı); aynı girdiye farklı cevap verebilir; ikna edici ama yanlış gerekçe üretebilir; her karar için çağırmak pahalı ve yavaş.
- **İstisna:** ajanın ürettiği skorlar sinyal olarak karar motoruna girebilir; ağırlıkları ileriye dönük testle belirlenir.
- **Alternatif:** kararı doğrudan ajanın vermesi (test edilemez, denetlenemez).

## 2026-11-27 · Yedek: ayrı bir gizli GitHub deposu

- **Karar:** ana daldaki proje her birleştirmede ve haftada bir `strateji-lab-yedek` adlı gizli depoya kopyalanır (`.github/workflows/yedek.yml`). Proje sahibinin tercihi.
- **Neden:** git geçmişi ajan hatalarına karşı zaten koruyor; yedek, ana deponun silinmesi ya da bozulması gibi durumlara karşı.
- **Güvenlik:** zorla yazma yok; geçmiş beklenmedik şekilde değişirse kopyalama durur ve yedek ezilmez. Erişim anahtarı sadece yedek deposuna yazabilir.
- **Sınır:** iki depo aynı GitHub hesabında; hesaba bir şey olursa ikisi birden etkilenir. Bu risk için ileride farklı bir sağlayıcı (ör. GitLab) eklenebilir.

## 2026-11-27 · Kodlama ajanının motoru: az istekli kendi betiğimiz (`.github/ajan/ajan.py`), ücretsiz Gemini Flash

- **Neden:** Gemini CLI her küçük adımda ayrı istek gönderiyor; ücretsiz katmanda Flash'ın günde 20, Flash-Lite'ın dakikada 15 isteklik sınırına ilk görevde takıldı (ölçüldü). Yeni betik bir görevi 2–5 istekte bitirir: önce testler (başarısız olduğu görülür), sonra kod, gerekirse en fazla 3 düzeltme.
- **Güvenlik:** model sadece görevin "Dokunulacak dosyalar" listesindeki dosyaları yazabilir; yollar betikte denetlenir. `BACKLOG.md`, `ILERLEME.md` ve `KARARLAR.md`'yi betik günceller. Başarısız çalışmada dosyalar eski hâline döner. Betik `.github/` altında olduğu için ajan kendi kodunu değiştiremez.
- **Sınırlar:** model depoyu kendisi gezemez; görev metnindeki dosya listesine güvenir. Büyük görevleri kendisi bölmez ve öneri yorumlarını düzeltmez; bunlar şimdilik insanın işi. Başarısız çalışmanın nedeni `ILERLEME.md`'ye değil, Actions çalışma özetine yazılır.
- **Model:** varsayılan `gemini-flash-latest`; `GEMINI_MODEL` depo değişkeniyle ya da elle çalıştırırken değiştirilebilir.
- **Yedek plan:** günlük sınır yetmezse Gemini'ye 5–10 $ ön ödeme (kod değişmez). İlk 5 önerinin yarısından fazlası reddedilirse 2. hafta karar kapısında model ya da yöntem yeniden değerlendirilir.
- **Alternatifler:** Gemini CLI'yı bekleyip devam ettirmek (günlük sınıra yine takılır), Aider (geliştirilmesi 2025'te durdu), birkaç ücretsiz sağlayıcıyı birleştirmek (kod tutarlılığı düşer, bakım artar), Hugging Face (ücretsiz çağrı kredisi Ekim 2026'da kaldırıldı).

## 2026-11-27 · Ajanın aynı anda en fazla 1 açık önerisi olur (önceki kural: 3)

- **Neden:** her öneri `BACKLOG.md` ve `ILERLEME.md`'yi ve çoğu zaman aynı `__init__.py` dosyalarını değiştiriyor; aynı anda açık öneriler birleştirmede çakışır. Ayrıca görevler bir öncekinin birleştirilmiş koduna dayanıyor. Darboğaz zaten inceleme süresi.
- **Nasıl:** sayı `AJAN_EN_FAZLA_ACIK` depo değişkeniyle değiştirilebilir.

## 2026-11-27 · Ajanın çalışma saati: 08:41 UTC

- **Neden:** Gemini'nin günlük kotası Pasifik saatiyle gece yarısı (Berlin 09:00) sıfırlanıyor. Çalışma sıfırlamadan hemen sonra olunca, akşam yapılan elle denemeler ertesi sabahki çalışmanın kotasını yemez.

## 2026-11-27 · Ajan, önerisi birleştirilince hemen sıradaki göreve başlar

- **Neden:** hızı kota değil inceleme belirliyor; tek ücretsiz anahtar günde yaklaşık 3 görevi karşılıyor (görev başına 2–5 istek, Flash'ta günde 20). Birden fazla kişi incelerse hız inceleme hızına çıkar. Tek açık öneri kuralı korunduğu için öneriler çakışmaz.
- **Reddedilen alternatif:** başka kişilerin Google API anahtarlarını aynı sisteme bağlamak (Google API şartları anahtarın sahibine özel olduğunu ve sınırların aşılmamasını söylüyor; risk anahtar sahiplerinin hesaplarında; ayrıca gereksiz).

## 2026-11-27 · Yarım kalan iş `taslak/G-xxx` dalına kaydedilir

- **Neden:** kota dolduğunda ya da testler geçmediğinde yazılan testler ve kod kaybolmasın; sonraki çalışma kaldığı adımdan (kod ya da düzeltme) devam etsin.
- **Sınır:** aynı görev 3 çalışmada bitmezse ajan durur; insan görevi böler ya da düzeltir ve taslak dalını siler. Kota dolması bu sayıya dahil değildir.

## 2026-11-28 · Yedek model, Google kaynaklı hatalar ve ikinci çalışma saati

- **Neden:** 28 Kasım'daki ilk planlı çalışma, Google'ın sunucuları 503 verip zaman aşımına uğradığı için yarıda kaldı; 08:41'deki zamanlanmış çalışma da GitHub tarafından hiç başlatılmadı.
- **Yedek model:** ana model (`gemini-flash-latest`) üst üste iki kez sunucu hatası verirse ya da günlük kotası dolarsa, o çalışmanın geri kalanında `gemini-flash-lite-latest` kullanılır (`AJAN_YEDEK_MODEL` değişkeniyle değiştirilebilir, boş bırakılırsa kapanır). Her modelin kendi kotası var; öneri açıklamasında hangi modelin yazdığı görünür.
- **Sayım:** kota dolması ve Google'ın sunucu hataları "3 başarısız çalışma" sınırına sayılmaz; sadece ajanın kendi başarısızlıkları sayılır.
- **İkinci saat:** her gün 14:41 UTC'de (Berlin kışın 15:41) bir çalışma daha var. Açık öneri varsa hiçbir şey yapmaz.

## 2026-11-28 · Yedek model zinciri: 3.8 Flash → 3 Flash → 3.5 Flash-Lite

- **Neden:** AI Studio'daki kullanım tablosu her model sürümünün ayrı kotası olduğunu gösterdi. 28 Kasım'da `gemini-flash-latest` (3.8 Flash) günlük 20 isteğini 503 hataları ve zaman aşımları içinde tüketti; aynı anda Gemini 3 Flash'ın 20 isteğinden 2'si, 3.5 Flash-Lite'ın 500 isteğinden 43'ü kullanılmıştı.
- **Nasıl:** `AJAN_YEDEK_MODEL` artık virgülle ayrılmış bir liste; varsayılan `gemini-3-flash-preview,gemini-flash-lite-latest`. Model bulunamazsa (404) da sıradakine geçilir.
- **Kurallara uygunluk:** kotalar Google tarafından model başına veriliyor; tek projede farklı modeller kullanmak sınırları aşmak değil (ikinci hesap ya da proje açılmıyor).

## 2026-11-28 · CAGR ve Volatilite yıllıklandırma katsayısı: 252

- **Neden:** Borsa İstanbul ve uluslararası hisse senedi piyasalarındaki yıllık yaklaşık iş günü sayısı 252'dir.

## 2026-11-28 · Sharpe oranının tanımı: standart (günlük ortalama ÷ günlük standart sapma × √252)

- **Neden:** Sharpe'ın kendi tanımı ve yaygın backtest kütüphaneleri aritmetik ortalamayı kullanır; Faz 2'deki aşırı uyum düzeltmesi (deflated Sharpe) da bu tanımı varsayar. Öneri #8'deki ilk hâl (yıllık bileşik getiri ÷ yıllık volatilite) aynı veride değeri yaklaşık %20 düşük gösteriyordu.
- **Risksiz faiz:** yıllık oran olarak verilir, günlüğe 252'ye bölünerek çevrilir; varsayılan 0.

## 2026-11-28 · Wilder ATR hesaplaması

- **Neden:** ATR standart olarak Wilder'ın "New Concepts in Technical Trading Systems" kitabındaki yöntemi (ilk window ortalaması, sonraki Wilder düzeltmesi) takip eder. Pandas'ın ewm fonksiyonu başlangıç davranışı nedeniyle bu özel başlatmayı sağlamak için döngü tercih edildi.

## 2026-11-28 · RSI stratejisi için durum korumalı bir eşikleyici (threshold_positions) tasarlandı.

- **Neden:** Bu yardımcı fonksiyon, sinyal belirli bir eşiğin altına indiğinde alım yapıp, diğer eşiğin üstüne çıkana kadar pozisyonu koruma mantığını (hysteresis) temiz bir şekilde uygular ve diğer osilatör stratejilerinde de kullanılabilir.

## 2026-11-28 · İnceleme ve birleştirme Claude'a devredildi (proje sahibinin izniyle)

- **Karar:** Claude her öneriyi görev şartlarına, kendi bağımsız hesabına ve `DERSLER.md`'ye göre inceler; sorunsuzsa birleştirir, küçük eksikleri öneriye ekleyip birleştirir. Tasarım kararı, büyük sorun ya da `DERSLER.md`'ye yazılacak bir ders gerekiyorsa durur ve proje sahibine sorar.
- **Neden:** proje sahibinin açık talebi; inceleme darboğazı ortadan kalktı.
- **Sınır:** `DERSLER.md` ve `HEDEF.md` sadece proje sahibinin onayıyla değişir.

## 2026-11-28 · Ajan, bozuk açıklama tırnaklarını kendisi onarır

- **Neden:** modeller Python'daki üçlü tırnağı (`"""`) bazen ikili tırnak olarak yazıyor; 28 Kasım'da üç görev (G-006, G-008, G-014) bu yüzden takıldı ya da düzeltme isteği harcadı.
- **Nasıl:** yazılan bir `.py` dosyası derlenmiyorsa, sadece açıklama satırlarındaki ikili tırnaklar üçlüye çevrilir; onarılmış hâl de derlenmiyorsa dosyaya dokunulmaz. Onarım öneri açıklamasında uyarı olarak yazılır.

## 2026-11-28 · Streamlit arayüzü ve hesaplama mantığının ayrılması

- **Neden:** arayüz kodunun test edilebilir olması için hesaplama mantığı `logic.py` modülüne ayrıldı.

## 2026-11-28 · Kurulum projeyi paket olarak da yükler (`pip install -e .`)

- **Neden:** testler `pyproject.toml`'daki `pythonpath` ayarıyla `src/` klasörünü buluyordu, ama README'deki `python -m stratlab.run` ve `streamlit run src/stratlab/ui/app.py` komutları "No module named 'stratlab'" hatası veriyordu. G-020 incelemesinde bulundu.
- **Nasıl:** `pyproject.toml`'a setuptools yapılandırması (`src` düzeni), `setup.sh`'e `pip install -e .` eklendi. Temiz bir ortamda denendi: komut satırı ve arayüz içe aktarımları çalışıyor.

## 2026-11-28 · Veri temizliği için ayrı bir modül tasarlandı

- **Neden:** Veri temizleme mantığının hem komut satırı hem de web arayüzünde tutarlı olması ve test edilebilirliği için `src/stratlab/data/cleaning.py` oluşturuldu.

## 2026-11-28 · Türkçe Sayı Biçimlendirme Modülü

- **Neden:** Raporların yerel kullanıcıya hitap etmesi için ondalık virgül ve binlik nokta kullanımı zorunluydu. Standart locale ayarları yerine platform bağımsızlığı ve kesin kontrol için özel formatlama fonksiyonları (format.py) tercih edildi.

## 2026-11-28 · Karşılaştırma Tablosuna Deflated Sharpe Desteği

- **Neden:** Çok sayıda strateji denendiğinde birinin tamamen şans eseri yüksek Sharpe vermesi (p-hacking) riskini yönetmek için, yapılan toplam deneme sayısını ve getirilerin istatistiksel dağılımını hesaba katan DSR metriği karşılaştırma sayfasına çekirdek bir özellik olarak eklendi.

## 2026-11-28 · Grafik ve gösterge seçimi, Faz 2'nin kalanından önce

- **Karar:** G-035'ten sonra sıra: TradingView benzeri grafik (G-036, G-037), parametre ve SMA/EMA seçimi (G-038), arayüz denemelerinin kaydı (G-039), yeni göstergeler (G-040, G-041), kural kurucu (G-042). Sonra Faz 2'nin kalanı (kayan pencere, parametre taraması, döviz çevirimi, tam endeks bileşenleri), sonra Faz 3–5.
- **Neden:** kullanıcı isteği. Nedensellik (Faz 4) bu arayüz işlerine bağlı değil ama Faz 2'nin kalan korumalarına (kayan pencere) ve döviz/makro verisine bağlı; bu yüzden nedensellik Faz 2 bitmeden başlamaz.
- **Koruma:** arayüzde parametre değiştirmek aşırı uyum riskini artırır. Bu yüzden G-039'da her elle deneme kaydedilir, deflated Sharpe'ın deneme sayısına girer ve elle denemeler varsayılan olarak ayrılmış son 2 yılı görmez.

## 2026-11-28 · Grafik kütüphanesi: Plotly

- **Neden:** Streamlit'te yerleşik (`st.plotly_chart`), mum grafiği, alt paneller ve yakınlaştırma var; şekil nesnesi testte incelenebilir (iz sayısı, değerler).
- **Değerlendirilen alternatif:** TradingView'in açık kaynaklı Lightweight Charts kütüphanesi: görünüşü en yakın, ama Streamlit sarmalayıcıları üçüncü taraf ve daha az bakımlı, testte incelemesi zor, atıf şartı var. Gerekirse grafik modülü (`ui/charts.py`) tek yerde olduğu için sonradan değiştirilebilir.

## 2026-11-28 · Gösterge kütüphanesi G-041'den sonra genişletilmez (gerekçeli istisna hariç)

- **Karar:** G-040 ve G-041 ile 4 aile (trend, momentum, volatilite/kanal, hacim) kapsanır. Bundan sonra yeni gösterge sadece belirli bir fikir ya da çalışma gerektirdiğinde, kaynağı ve hipoteziyle bir strateji kartı üzerinden eklenir.
- **Neden:** göstergelerin çoğu aynı kapanış serisinden türer ve birbirine çok benzer (ör. RSI, Stokastik, Williams %R, CCI); yeni bilgi az katar. Her gösterge ve parametre deneme sayısını artırır; deflated Sharpe eşiği yükselir ve şans eseri "kazanan" sayısı artar (gerçek veride 105 denemede Sharpe'ta 16 kazanan, düzeltmeden sonra 1). Sullivan, Timmermann ve White (1999) da teknik kuralların görünen kazancının veri madenciliği düzeltmesinden sonra büyük ölçüde kaybolduğunu buldu. Asıl ek bilgi farklı veride (faiz, kur, emtia, temel veriler; Faz 4).

## 2026-11-28 · Fiyat grafiği: TradingView Lightweight Charts (Plotly yedek)

- **Karar:** tek varlık sayfasındaki fiyat grafiği TradingView'in açık kaynaklı Lightweight Charts kütüphanesiyle (sürüm 4.2.3, tarayıcıda CDN'den) çizilir (G-043); Plotly grafiği "Basit" seçenek olarak kalır.
- **Neden:** kullanıcının istediği davranışlar (fiyat ve tarih ekseni sürüklenince ölçeğin büyüyüp küçülmesi, imleçteki günün ayrıntıları, TradingView mumları) bu kütüphanede yerleşik; Plotly'de ekseni sürüklemek ölçeklemek yerine kaydırıyor. Önceki "Plotly" kararı bu yüzden değişti.
- **Bedel:** grafik için internet bağlantısı gerekir (CDN); yoksa Plotly seçeneği kullanılır. Lisans gereği TradingView logosu grafikte kalır.

## 2026-11-28 · Çekirdek mimari: tek pozisyon arayüzü, eklentiler, JSON deneyler, eğit/test

- **Karar:** `YOL_HARITASI.md`'deki 8 ilke. Özet: pozisyon üreten her şey aynı arayüzü kullanır (−1 ile 1 arası pozisyon), stratejiler kayıt sistemiyle eklenti olarak eklenir, deneyler JSON tanımdır ve kod sürümü + veri özetiyle kaydedilir, ayarlanan her şey eğit/test (kayan pencere) ile değerlendirilir.
- **Neden:** kullanıcının hedefi kombinasyonları deneyen bir araştırma ajanı ve sonra nedensellik robotu. Bunların ikisi de motoru kod yazmadan, tekrar üretilebilir ve sayılan denemelerle kullanabilmeli; ileride eklenecek veri kaynakları ve modeller çekirdeği değiştirmeden takılabilmeli.

## 2026-11-28 · Ayrılmış dönem sınırı sabitlenir: 2024-11-29

- **Karar:** final dönemi 2024-11-29 ve sonrasıdır (G-045). Sınır sadece bir final testi yapıldıktan sonra, bu dosyaya yazılan bir kararla ileri alınır.
- **Neden:** "son 2 yıl" her gün bugüne göre hesaplandığı için sınır her gün kayıyor ve final verisi zamanla geliştirme dönemine geçiyordu. Sabit sınırda yeni gelen veri final dönemine eklenir; geliştirme verisi değişmez.

## 2026-11-29 · Deney tanımı: sabit varsayılanlar, açık uçlu bitiş

- **Karar:** deney tanımında verilmeyen alanlar sabit varsayılan alır: `start` 2015-01-01, `cost_bps` 10, `period` gelistirme. `end` verilmezse `None` kalır ve çalıştırma anında bugüne kadar kullanılır (kullanılan tarih sonuçta `end_used`). Bilinmeyen alanlar reddedilir.
- **Neden:** varsayılan olarak bugünün tarihi yazılsaydı aynı tanımın özeti her gün değişirdi (`YOL_HARITASI.md` ilke 3). Yeni gelen veri tanımı değil veriyi değiştirir; bu fark deney kaydındaki `data_hash` ile görülür (ilke 6).

## 2026-11-29 · `run_selected` kayıt sistemindeki bütün stratejileri çalıştırır

- **Karar:** 5 klasik strateji eskisi gibi `build_strategy` ile kurulur; diğer kayıtlı stratejiler (kombinasyon, kural, eklentiler) `registry.get(ad).func(fiyatlar, **parametreler)` ile çalışır (G-049).
- **Neden:** deney motoru ve ileride araştırma ajanı aynı hesap yolunu kullanmalı; kombinasyonlar ancak böyle denenebilir. Klasik stratejilerin yolu değişmediği için arayüz sonuçları aynı kalır.

## 2026-11-29 · Fiyat önbelleği CSV'si tam hassasiyetle okunur

- **Karar:** önbellek `read_csv(..., float_precision="round_trip")` ile okunur.
- **Neden:** varsayılan hızlı okuyucu son basamakta sapıyordu; ilk çalıştırma (kaynaktan) ile sonrakiler (önbellekten) farklı metrik ve veri özeti veriyordu. Tekrar üretilebilirlik (ilke 6) için veri bit bit aynı olmalı.

## 2026-11-29 · Cursor, Gemini'den sonra son yedek model

- **Karar:** bütün Gemini modellerinin günlük kotası dolunca ya da Google cevap vermeyince, o çalışmanın geri kalanında Cursor komut satırı (`agent -p`) kullanılır. Sadece `CURSOR_API_KEY` gizli değişkeni eklenmişse açılır; yoksa ajan eskisi gibi sadece Gemini kullanır. Elle çalıştırırken model `cursor` seçilirse sadece Cursor kullanılır (karşılaştırma için). Model `CURSOR_MODEL` depo değişkeniyle seçilir (boşsa Cursor'un varsayılanı); ek bayraklar `CURSOR_EKSTRA` ile verilir.
- **Neden:** proje sahibi Cursor'u kota dolunca devam etmek için kurdu ve Gemini ile Cursor'dan hangisinin daha iyi olduğuna veriye göre karar verilmesini istedi.
- **Güvenlik:** Cursor'un yazma modu çalışma klasörüne dosya yazabildiği için her istek boş bir geçici klasörde, salt okunur `--mode ask` ile ve GitHub/Gemini anahtarları olmadan çalışır. Cursor sadece JSON metni döndürür; dosyaları yine `ajan.py` yazar, izin listesi ve testler aynı kalır.
- **Maliyet:** Cursor'un kullanımı anahtarın bağlı olduğu hesabın planından düşer. Ücretli bir plan ya da ek ödeme gerekirse önce bu dosyaya yazılır (`HEDEF.md`). Sürpriz fatura olmaması için Cursor panelinde ek kullanım (on-demand) kapalı ya da sınırı 0 olmalı.
- **Karşılaştırma:** birkaç görev boyunca ilk denemede testlerin geçmesi, inceleme düzeltmeleri, görev başına maliyet ve süre (`YOL_HARITASI.md`).

## 2026-11-29 · Ajan, satır sonları "\n" yazısı olarak gelen dosyaları onarır

- **Karar:** derlenemeyen ve neredeyse hiç gerçek satır sonu olmayan `.py` dosyalarında `\n` yazıları satır sonuna çevrilir; onarılmış hâl derlenirse kullanılır (tırnak onarımıyla aynı yöntem).
- **Neden:** G-049'da `experiments/__init__.py` bu yüzden bozuk gelmişti. Aynı çalışmada test dosyası ise satır sonları tamamen silinmiş ve yarıda kesilmiş geldi; bu onarılamaz, ajan o durumda yine başarısız sayılır.

## 2026-11-29 · Ajanın bağlamı göreve göre seçilir; depo haritası

- **Karar:** modele giden bağlam sırayla: kurallar, `KARARLAR.md`'nin son 12 kararı (öncekilerin sadece başlığı), görevle ilgili dosyaların tam içeriği, bütün `src/` modüllerinin haritası (fonksiyon ve sınıf imzaları, açıklamaların ilk satırı, sabitler), kalan bütçeyle diğer dosyalar. "Görevle ilgili": görevde adı geçen dosya, modül ve fonksiyonlar; görev dosyalarının ve bunların içe aktardığı modüller (paket `__init__`'lerinin yeniden dışa aktardıkları dahil); `tests/conftest.py` ve `tests/helpers.py`. Bağlam her istekten önce yeniden kurulur; yazılan testlerin içe aktardıkları da girer.
- **Neden:** 120.000 karakterlik sınır dolmuştu ve dosyalar alfabetik sırayla eklendiği için 76 dosya (kayıt sistemi, stratejiler, doğrulama, veritabanı, `ui/logic.py`) hiç gönderilmiyordu. Son başarısız görevler tam bu dosyalara dokunuyordu (G-048 olmayan bir fonksiyonu kullanmıştı).
- **Alternatif:** sınırı büyütmek; istek başına token ve süre artar, depo büyüdükçe sorun geri gelir.

## 2026-11-29 · Flash-Lite ile yeni görev başlatılmaz

- **Karar:** `gemini-flash-lite-latest` yedek model zincirinden çıkarıldı. Güçlü modellerin (3.8 Flash, 3 Flash) günlük kotası dolunca ajan Cursor'a geçer (anahtar varsa) ya da çalışmayı kota hatasıyla bitirir; bu başarısız çalışma sayısına girmez. `AJAN_ZAYIF_MODEL_IZIN=evet` depo değişkeniyle eski davranış geri gelir. Elle çalıştırırken model olarak Flash-Lite seçmek hâlâ mümkün.
- **Neden:** 28.11'deki çalışmalarda cevabı 3 Flash'ın verdiği 7 görevin 7'si bitti; Flash-Lite 22 görevin 12'sini bitirdi, son 5'inde hiçbirini bitiremedi. Her başarısız deneme 7–8 istek harcıyor ve görev çoğu zaman Claude tarafından yeniden yazılıyor.
- **Bedel:** günde bitebilecek görev sayısı güçlü modellerin kotasıyla sınırlı (yaklaşık 40 istek, görev başına 3–7 istek). Darboğaz zaten inceleme.

## 2026-11-29 · Paket sürümleri sabit aralıkta

- **Karar:** `requirements.txt` uyumlu sürüm aralıklarıyla sabitlendi (`pandas~=3.0.5`, `numpy~=2.5.3`, `pytest~=9.1`, `streamlit~=1.67`, `plotly~=7.2`); `yfinance` sadece ana sürümde (`>=1.8,<2`).
- **Neden:** `>=` ile her kurulum en yeni sürümü alıyordu; pandas 3'e geçiş bir görevi bozmuştu (`YOL_HARITASI.md` sorun 5). yfinance Yahoo'daki değişikliklere karşı sık düzeltildiği için ara sürümlere açık bırakıldı.

## 2026-11-29 · Sıcak döngüler vektörel; sonuçlar bit bit aynı

- **Karar:** `run_backtest`, `trade_count`, `hit_rate`, `threshold_positions` (RSI stratejisi), `bollinger_breakout_positions` gün gün Python döngüsü yerine NumPy ile hesaplanır; RSI ve ATR'nin Wilder döngüsü `iloc` yerine listeden okur. Eski döngülü hâller `tests/test_vectorized_equivalence.py`'de kopya olarak durur ve yeni kod rastgele girdilerde onlarla bit bit aynı sonucu vermek zorundadır.
- **Neden:** 105 backtest'lik toplu çalıştırma 70 sn sürüyordu (%66'sı backtest döngüsü). Parametre taraması, kayan pencere ve araştırma ajanı binlerce backtest çalıştıracak. Şimdi 5,2 sn; testler 29 sn'den 18 sn'ye indi.
- **Yöntem:** backtest'te her günün iki çarpanı (getiri, maliyet) sırayla dizilip `np.cumprod` ile soldan sağa çarpılır; bu, eski döngüyle aynı işlemleri aynı sırada yapar. 105 backtest'in bütün metrikleri eski ve yeni kodla karşılaştırıldı: fark 0.

## 2026-11-29 — Sharpe'ta nakit getirisi: payda getirinin standart sapması

- **Karar:** `sharpe(..., cash_returns=...)` fazla getirinin ortalamasını getirinin (fazla getirinin değil) standart sapmasına böler.

- **Neden:** Hep nakitte duran stratejide fazla getiri sadece yuvarlama gürültüsüdür; onun standart sapmasına bölmek rastgele büyük Sharpe değerleri verir. Günlük veride iki tanımın farkı ihmal edilebilir.

## 2026-11-29 — Bozuk faiz dosyası hata verir

- **Karar:** `load_rates` dosya yoksa boş seri döner, dosya bozuksa `ValueError` verir.

- **Neden:** Bozuk dosyanın sessizce '%0 faiz' sayılması TL stratejilerini fark edilmeden kötü gösterir.

## 2026-11-29 — Önbellekte ölçek kontrolü (düzeltilmiş fiyatlar)

- **Karar:** Önbelleğe eksik kısım eklenirken önbellekteki son (baş kısımda ilk) geçerli gün de yeniden indirilir. O günün kapanışı göreli 1e-6'dan fazla değişmişse eski önbellek atılır ve bütün aralık tek seferde indirilir.

- **Neden:** yfinance `auto_adjust=True` geçmiş fiyatları her yeni temettü ve bölünmede yeniden ölçekler. Eski ölçekteki parça yeni ölçekteki parçayla birleşince birleşme gününde sahte bir getiri oluşuyordu: 2'ye 1 bölünmede −%50, temettüde temettü kadar. BIST'te bedelsiz sermaye artırımları sık olduğu için bu, TL varlıklarda önbellek her güncellendiğinde sonuçları bozabiliyordu.

- **Bedel:** Her artımlı indirme 1 gün fazla veri ister; ölçek değişince bütün aralık yeniden indirilir (temettü başına bir kez).

## 2026-11-29 — Geleceğe bakma testi

- **Karar:** `tests/test_no_lookahead.py` kayıt sistemindeki her stratejiyi (eklentiler dahil), kural kurucudaki her göstergeyi ve bütün gösterge fonksiyonlarını kesilmiş veriyle dener: t gününde kesilen verinin sonucu, bütün verinin ilk t günüyle bit bit aynı olmalı.

- **Neden:** Ajan yeni strateji ve gösterge yazdıkça geleceğe bakan bir hata (shift(-1), center=True, bütün serinin ortalaması) sonuçları sessizce şişirebilir; bu test her yeni stratejiyi otomatik yakalar. Varsayılan parametreyle çalışmayan yeni strateji için teste örnek parametre eklenmelidir.

## 2026-11-29 — İleri günlük ayrı veri dalında

- **Karar:** G-053 günlüğü ana dalda değil `kayit/ileri` veri dalında tutulur; her iş günü `ileri-gunluk.yml` sona ekler ve yedek iş akışı bu dalı da gizli yedeğe kopyalar.

- **Neden:** Ana dala her değişiklik öneriyle gelir; günlük her gün değişen veri olduğu için her gün öneri açmak gürültü olurdu. Günlük geriye dönük yeniden üretilemez; bu yüzden ayrı dalda, sadece sona eklenerek (var olan satır değişirse iş hata verir) ve yedekli tutulur.

## 2026-11-29 — Strateji atölyesi mimarisi

- **Karar (kullanıcı onayı):** Çok sembol ve grafik için dört katman: (1) sembol listesi + Parquet/DuckDB veri deposu, (2) gösterge kayıt sistemi + güvenli formül dili, (3) tarayıcı, (4) arayüz (şimdilik Streamlit + Lightweight Charts). Çekirdek arayüzden bağımsız tutulur.

- **Neden:** Göstergeler sabit listedeydi; yeni gösterge çekirdeğe dokunmayı gerektiriyordu. Çok sembolde önce tarayıcı süzer, sonra grafiğe bakılır. DuckDB çok dosyalı analitik taramada hızlı ve kurulumsuz.

- **Reddedilen:** TradingView Advanced Charts: ücretsiz lisansı sadece herkese açık ve ücretsiz ortamlarda geçerli, kütüphane açık depolarda kullanılamıyor ve Pine Script'i desteklemiyor. Elle grafik incelemek için TradingView kullanılmaya devam eder; bu sistem sistematik test, deneme sayımı ve ileriye dönük kayda odaklanır.

- **Açık soru:** Sistem ileride herkese açık bir siteye dönüşecek mi? (Arayüz seçimini etkiler; çekirdek iki durumda da aynı.)

## 2026-11-29 · Ertesi gün açılışında işlem (next_open) için vektörel hesaplama

- **Neden:** Python döngüsü yerine NumPy kullanılarak binlerce testin saniyeler içinde bitmesi sağlandı. Hesaplama gece getirisi, maliyet ve gün içi getiri olarak üç ayrı çarpanın birleşimiyle modülerleştirildi.

## 2026-11-29 · Veri deposu için zaman dilimi bazlı klasör yapısı ve sütunlu Parquet biçimi seçildi.

- **Neden:** Parquet büyük veri taramalarında CSV'ye göre çok daha hızlıdır ve veri tiplerini korur. DuckDB ile tüm depoya tek bir SQL görünümü üzerinden erişim sağlanarak analitik sorgu kapasitesi artırıldı.

## 2026-11-29 — OpenRouter üçüncü yedek (kapalı başlar)

- **Karar:** Ajan zinciri Gemini → Cursor → OpenRouter. OpenRouter elle `model=openrouter` seçilince kullanılır; kendiliğinden yedek olması `AJAN_OPENROUTER_YEDEK=evet` ile açılır.

- **Neden:** Ücretsiz modellerin kalitesi bilinmiyor. Zayıf model bir görevde 3 başarısız çalışmayı harcayıp ajanı durdurabilir (Flash-Lite dersi). Önce elle bir görevde denenecek; iyi çıkarsa açılacak. Ücretsiz sınır: günde 50 istek, hesaba toplam 10 $ yüklenince 1.000.

## 2026-11-29 · Ajan verimliliği: tek istekte test ve kod, otomatik kontroller, son yedek model

- **Karar:** İlk istek testleri ve kodu birlikte ister. "Önce test" kuralı sırayla korunur: önce sadece testler yazılıp kodsuz çalıştırılır (başarısız olmalı), sonra kod uygulanır.
- **Neden:** Ücretsiz kotada en kıt şey istek sayısı (Gemini 3.8 Flash günde 20). Her görevde 1 istek tasarruf, günde 1–2 görev daha demek. Kodsuz test çalıştırması aynı kaldığı için testin yeni davranışı ölçtüğü yine görülür.
- **Karar:** Öneri öncesi model isteği harcamayan kontroller: "i" yerine "ı" bozulması depodaki kelimelere bakılarak düzeltilir (testler bozulursa geri alınır), 3 ve daha fazla yorum satırı silinirse ve ruff bulgusu (kullanılmayan içe aktarma, tanımsız ad) varsa öneriye uyarı yazılır.
- **Neden:** Son incelemelerde en sık elle düzeltilen şeyler bunlardı (G-063 Türkçe harf, silinen açıklamalar). Uyarı incelemeyi hızlandırır; otomatik düzeltme sadece güvenli olanlarda yapılır.
- **Karar:** Zincir Gemini → Cursor → gemini-3.6-flash. Kapatmak için depo değişkeni `AJAN_SON_YEDEK=yok`.
- **Neden:** 3.6 Flash'ın ayrı günlük ücretsiz hakkı var; ölçümde kolay görevi (G-062) 2 istekte bitirdi, orta görevde (G-056) 503 hataları ve istek sınırıyla kaldı. Bu yüzden en sonda: ancak diğerleri bitince denenir.
- **Karar:** Haftalık ölçüm otomatik (`.github/ajan/olcum.py`, pazar 20:43 UTC); "düzeltmeyle" = ajan dışında birinin kod/test değiştiren commit'i. Küçük düzeltme için yaklaşık ölçü ≤10 satır.
- **Neden:** Elle sayım hatalıydı (1. hafta 34 değiştirmeden sayılmıştı, commit'lere bakınca 22). Karar kapıları doğru sayıya dayanmalı.

## 2026-11-29 · Aynı anda en fazla 2 açık ajan önerisi (bağımsız görevlerle)

- **Karar:** Sınır 1 → 2 (depo değişkeni `AJAN_EN_FAZLA_ACIK` ile değiştirilebilir). Açık önerisi olan görev alınmış sayılır; ajan BACKLOG'da sıradaki ilk uygun görevi alır. Uygun değil: açık bir göreve ya da işaretlenmemiş bir göreve bağlı olanlar ("Önce G-xxx bitmeli") ve açık bir öneriyle aynı kod/test dosyasına dokunanlar. ILERLEME/KARARLAR/BACKLOG ortak dosyadır, engel sayılmaz (çakışma birleştirmede çözülür).
- **Neden:** Tek açık öneriyle ajan, öneri incelenene kadar boş bekliyordu; günlük kota kullanılmadan kalıyordu. Bağımlılık ve dosya kontrolü, ikinci önerinin birincinin değiştirdiği koda göre eski hâlden yazılmasını önler.
- **Not:** AGENTS.md'deki "en üstteki görevi al" kuralı değişmedi; açık önerisi olan görev zaten alınmış sayılır. Sıra atlanır: G-064 açıkken G-057 yapılır (G-065…G-070 G-064'e bağlı).

## 2026-11-29 · Kabul testleri Claude tarafından önceden yazılır (`tests/kabul/`)

- **Karar:** Sıradaki görevler için Claude, bitme şartını önceden test olarak yazar (`tests/kabul/test_kabul_gXXX.py`). Ajan bu klasöre yazamaz (ajan kodu ve iş akışı ikisi de engeller). Görev metnine "Kabul testi" satırı eklenir; böylece test ajanın bağlamına tam girer ve ajanın düzeltme adımı bu testlerin hata çıktısını görür.
- **Neden:** 1. haftada önerilerin 36/59'u düzeltmeyle birleşti, çoğu mantık hatası. Ajanın kendi testleri kendi yanlış anlamasını doğruluyordu. Bağımsız yazılmış test hatayı öneri açılmadan yakalar; inceleme süresi kısalır.
- **Kural:** Kabul testi, görevin modülü ya da yeni parametresi yokken kendini atlar (`pytest.importorskip` ya da imza kontrolü); main yeşil kalır. Yazılan her kabul testi, geçici bir örnek kodla geçilebilir olduğu görülmeden eklenmez (imkânsız test ajanı 3 çalışmada durdurur).

## 2026-11-29 · Açığa satış ödünç maliyeti hesaplaması

- **Neden:** Açığa satış gerçek dünyada ücretsiz değildir. Yıllık baz puan (borrow_bps) cinsinden verilen maliyet, pozisyonun açık kaldığı her gün için (takvim günü bazında) sermayeden düşülür. Bu, özellikle uzun süreli düşüş bekleyen stratejilerin maliyetlerini gerçeğe yaklaştırır.

## 2026-11-29 · Tarayıcı modülü eklendi

- **Neden:** Çok sayıda sembolü hızlıca süzmek ve formül bazlı teknik tarama yapabilmek için DuckDB deposu ve G-065 formül dili birleştirildi. Hatalı sembollerin taranmayı durdurmaması için `attrs['errors']` mekanizması kullanıldı.

## 2026-11-29 · Öncelik: kullanıcının kendi stratejisi (formül + eklenti), sonra diğerleri

- **Karar:** Kuyruk sırası G-069 (formülle strateji) → G-070 (atölye sayfası) → G-072 (kartlar ve eklentiler toplu çalıştırmada ve deneylerde) → G-067 (izleme listeleri) → G-059 … G-061.
- **Neden:** Yağız (29.11): "sistemin sadece belirli stratejileri denemesini istemiyorum; kendi stratejisini oluşturabilen bir sistem istiyorum." Formül (arayüzde, güvenli) ve Python eklentisi (dosya olarak) birlikte desteklenir; arayüze serbest Python kodu yazma alanı konmaz (sistem ileride herkese açık olursa kod çalıştırma riski).

## 2026-11-29 · Silinen test öneriyi durdurur

- **Karar:** Ajanın değiştirdiği var olan bir test dosyasında test fonksiyonu eksilirse, bütün testler geçse bile öneri açılmaz; ajan silinen testlerin adlarıyla düzeltme adımına döner. 3 denemede geri konmazsa iş taslağa kaydedilir. Kontrol sayısı azalan testler sadece uyarı olur (görev yeni davranış istiyorsa bir kontrolün değişmesi meşru olabilir).
- **Neden:** `AGENTS.md` testleri silmeyi yasaklıyor ama bu sadece incelemede yakalanıyordu (G-057: 3 test, 4 kontrol). Silinen test, kodun bozduğu davranışı gizler; insan incelemesine bırakılmamalı.

## 2026-11-29 · Yeni hedef: TradingView benzeri, Python'la strateji yazılan özel site

- **Karar:** Arayüz Streamlit'ten tarayıcıda çalışan bir web uygulamasına geçer:
  - Arka uç FastAPI. Python çekirdeği (veri, göstergeler, motor, doğrulama) aynen kalır.
  - Ön yüz derleme adımı olmadan HTML, CSS ve JavaScript modülleriyle yazılır. Grafik kütüphanesi Lightweight Charts 5 (depoda, Apache 2.0).
  - Streamlit sayfaları, web uygulaması aynı işleri yapana kadar kalır; sonra kaldırılır. Yeni Streamlit sayfası yazılmaz (G-067 ve G-070'in sayfa kısımları çıkarıldı).
- **Neden:** Yağız (29.11): şimdiye kadar yapılanların çoğu hayal ettiğine yakın bile değil. Hedef TradingView gibi tek ekran. Onaylanan taslak:
  - solda çizim araçları (trend çizgisi, Fibonacci oranları, ölçüm…),
  - ortada mum grafiği, altında Python editörü ve strateji testi,
  - sağda düzenlenebilir izleme listesi,
  - ayrı sekmede Finansallar,
  - siyah-gri tema.
  Streamlit her tıklamada sayfayı baştan çalıştırır; kalıcı çizimler, sürüklenen ölçekler ve yan yana paneller onunla yapılamaz. Derleme adımı olmadığı için Windows'ta Node kurmadan çalışır ve ajan dosyaları doğrudan yazar.
- **Karar:** Strateji arayüzde Python koduyla yazılır. Bu, 29.11'deki "arayüze serbest Python kodu yazma alanı konmaz" kararının yerini alır.
  - Kod ayrı bir süreçte, zaman ve bellek sınırıyla çalışır.
  - Site arkadaşlara açılmadan önce gerçek yalıtım şarttır: kod ağsız, salt okunur bir konteynerde çalışır.
- **Neden:** Yağız arayüzde Python kodunu seçti. Kod çalıştırmak, siteye giren herkesin sunucuda kod çalıştırabilmesi demektir. Bu yüzden yalıtım ayrı bir görev ve sitenin açılış şartıdır.
- **Karar:** Kullanıcılar Yağız ve davet ettiği arkadaşlarıdır; hesapla giriş yaparlar. Herkese açık kayıt ve ödeme yoktur.
- **Karar:** Zaman dilimlerine 1 saat, 2 saat ve 4 saat eklenir. 1 saatlik veri indirilir, 2 ve 4 saatlik mumlar ondan üretilir.
  - Ücretsiz kaynakta saatlik veri sadece son ~2 yıl için var. Depoya yazılan veri silinmediği için geçmiş zamanla uzar.
  - Gün içi strateji sonuçları bu kısa geçmişi not eder.
- **Karar:** Ana ekranda yapay zeka asistanı yoktur (Yağız, 29.11); yapay zeka araştırma sayfasındadır. Grafikte al/sat düğmesi yoktur. Gerçek emir yoktur (HEDEF ilke 6 aynı).
- **Karar:** Finansal tablolar (gelir tablosu, bilanço, nakit akışı) gerçek veriyle gelir; bulunamayan kalem "–" olarak gösterilir. Taslaktaki rakamlar sadece örnekti.
  - Strateji testinde finansal veri kullanılmaz. Neden: kaynak açıklanma tarihini değil dönem sonunu veriyor (geleceğe bakma riski); bunun için ileride nokta-zamanlı kayıt gerekir.
- **Karar:** Kaynaktan güncel liste gerektiren veri (endeks bileşenleri) ve mimari iskelet Claude tarafından yazılır (görevde "**Yapan:** Claude"). Ajan bu görevleri almaz.
- **Neden:** Model endeks bileşenlerini ezberinden yazarsa eski ya da yanlış liste çıkar. İskelet sonraki görevlerin örneğidir; ajan onu izleyerek yazar.
- **Açık:** Barındırma (sunucu) ücretli olabilir. Seçenekler karşılaştırılıp Yağız'a sunulur; hesapları Yağız açar.

## 2026-11-29 · Web ön yüzünün yapısı ve testleri

- **Karar:**
  - Ön yüz `src/stratlab/web/static/` altında, derleme adımı yok.
  - `index.html` → `js/app.js` sadece parçaları bağlar. Hesap ve biçim işleri ayrı modüllerdedir (`format.js`, `timeframes.js`, `lists.js`, `api.js`); yeni özellik kendi modülünde yazılır.
  - Lightweight Charts 5.3.0 depoya konur (`vendor/`), CDN'den yüklenmez.
- **Neden:** Kod internet olmadan da çalışır, sürüm değişince sayfa kendiliğinden bozulmaz. Lisans TradingView'e atıf istiyor: sayfanın altında yazılı, grafikte logo var.
- **Karar:** Ön yüz testleri iki katmanlıdır.
  - Saf JavaScript fonksiyonları: `tests/js/*.test.mjs`, `node --test`. Python testi (`tests/test_web_frontend.py`) bunları çalıştırır; Node yoksa atlar.
  - Sayfa: gerekli öğe kimlikleri, bağlanan dosyaların türü, modül içe aktarmalarının gerçekten var olan dosyaları göstermesi.
- **Neden:** Olmayan bir modül yolu ya da yanlış dosya türü sayfayı hata vermeden tamamen boş bırakır; testler bunu yakalar. Görsel kontrol (ekran görüntüsü) bu görevde Claude tarafından elle yapıldı, otomatik testin parçası değil.
- **Karar:** Sunucu sadece `127.0.0.1`'i dinler. Giriş ve kod yalıtımı gelmeden ağa açılmaz.

## 2026-11-29 · Kontrol: verinin yenilenmesi, gerçek veri kontrolü, yerel sunucunun güvenliği

- **Karar:** Web arka ucu depodaki veriyi 6 saatten eskiyse yeniler; önbellek sadece eksik günleri indirir.
  - Yenileme başarısız olursa son kaydedilen veri gösterilir; grafikte sarı uyarı çıkar.
  - Aynı sembole aynı anda gelen istekler tek indirme yapar.
- **Neden:** 29.11 kontrolünde bulundu. Sembol bir kez indirildikten sonra veri hiç güncellenmiyordu; iki tıklama aynı dosyaya aynı anda yazabiliyordu.
- **Bilinen sınır:** gün içinde açılan mum, o günün ilk indirmesindeki hâliyle kalır; ertesi günkü yenilemede düzelir. Canlıya yakın fiyat sonraki iş.
- **Karar:** `Sembol kontrolü (gerçek veri)` iş akışı her sembolü API'den 1d/1w/1mo ile gerçek Yahoo verisiyle açar.
  - Sembol listesi, veri katmanı ya da web arka ucu değişen önerilerde kendiliğinden çalışır.
  - Hata, boş veri ve 7 günden eski veri sorun sayılır.
- **Neden:** Sahte veriyle geçen testler, yanlış hisse kodunu ve kaynağın gerçek davranışını göremez. 29.11'de 190 sembolün hepsi açıldı; SNDK'nın verisi 8'e 1 bölünmenin başladığı 20.11'den beri gelmiyor (kaynak tarafı).
- **Kural (kod çalıştıran görevler için):** yerel sunucuda veri değiştiren ya da kod çalıştıran her istek sadece kendi sayfamızdan kabul edilir: `Origin` ve `Host` kontrolü.
  - **Neden:** Bilgisayardaki tarayıcıda açılan başka bir site de `127.0.0.1:8000`'e istek gönderebilir. Okuma tehlikesiz, kod çalıştırma değil.

## 2026-11-29 · Ajan ekranı görecek, endeks listeleri kendiliğinden güncellenecek, al/sat işareti yok

- **Karar (Yağız):** Ajan ekran görevlerinde sayfayı gerçek tarayıcıda test eder ve ekran görüntüsünü taslakla karşılaştırır (G-079). Bu bitince ekran görevleri ajana verilir; Claude inceler.
- **Neden:** Ajan görsel sonucu göremediği için ekran görevleri Claude'a kalıyordu; Yağız Claude kotasının ajan işine harcanmasını istemiyor. Tarayıcı testi güvenilir. Ekran görüntüsü yorumu daha az güvenilir, bu yüzden görünüşün son onayı insanda kalır.
- **Karar (Yağız):** Endeks listeleri haftalık kontrol edilir; değişiklik varsa öneri kendiliğinden açılır, kendiliğinden birleşmez (G-080).
- **Neden:** BIST 30, DAX 40 ve NASDAQ-100 her çeyrek değişiyor (NASDAQ 2026'dan beri ara değişikliklerle). Ücretsiz kaynaklar bazen geç güncelleniyor; sayı kontrolü ve inceleme bu yüzden şart.
- **Karar (Yağız):** Grafikte al/sat düğmesi de, al/sat işareti de yoktur. Strateji testinin işlemleri "İşlem listesi" sekmesinde görünür.

## 2026-11-30 · Ajanın görsel kontrolü nasıl çalışıyor (G-079)

- **Tarayıcı testleri Playwright ile, önce bilgisayardaki Chrome.** GitHub'ın sunucularında Chrome hazır kurulu; ayrıca
  tarayıcı indirmek gerekmiyor. Yoksa Playwright'ın kendi Chromium'u denenir, o da yoksa testler atlanır (Yağız'ın
  Windows bilgisayarı). GitHub'da ve ajanın çalışmasında `STRATLAB_TARAYICI_ZORUNLU=1`: atlamak yerine hata verir.
  Playwright sadece testler için (`requirements-test.txt`); uygulamanın kendisi kullanmıyor.
- **Sahte veri.** Testler ve ekran görüntüsü internete çıkmaz; her sembol için sabit tohumlu rastgele mumlar
  üretilir. Neden: sonuç her seferinde aynı olsun ve Yahoo'ya bağlı kalınmasın.
- **Görsel kontrol sadece arayüz görevlerinde** (dosyalarından biri `src/stratlab/web/static/` ya da `tests/tarayici/`
  altında) ve testler geçtikten sonra. 1 model isteği; sorun bulunursa 1 düzeltme isteği daha. İkinci kez kontrol
  edilmez (istek tasarrufu); düzeltmeden sonraki görüntü öneriye konur, son onay incelemede verilir.
- **Düzeltme testleri bozarsa geri alınır**, bulunan sorunlar öneride yazar. Model isteği kalmadıysa ya da görüntü
  alınamadıysa kontrol atlanır ve öneride yazar; öneri yine açılır.
- **Görüntü yalnızca Gemini'ye gönderilir** (Cursor komut satırı görüntü almıyor). Ana modelin kotası bittiyse son yedek
  Gemini modeli kullanılır.
- **Görüntüler `kayit/ekran/<çalışma numarası>/` dalında.** Ana dala resim yazılmaz; depo açık olduğu için öneri
  açıklamasında resim doğrudan görünür. Taslak görüntüleri (`tests/tarayici/referans/`) korunan dosyalardır, ajan
  değiştiremez.

## 2026-11-30 · Endeks listelerinin otomatik güncellenmesi (G-080)

- **Kaynaklar (30.11'de GitHub'ın sunucusundan denendi):**
  - BIST 30: KAP "Endeksler" (resmî kamuyu aydınlatma platformu). Borsa İstanbul'un kendi endeks sayfası bileşenleri
    sayfaya koymuyor. Yedek: Mynet Finans.
  - DAX 40: onvista. STOXX'un sayfası otomatik isteklere 403 veriyor; İngilizce Wikipedia güncel değil (Porsche SE hâlâ
    listede), Almanca Wikipedia güncel ve yedek.
  - NASDAQ-100: Nasdaq'ın kendi API'si (resmî). Yedek: stockanalysis.com.
  - İki kaynak da okunabiliyorsa farkları öneride yazılır (biri gecikmiş olabilir).
- **Akıl kontrolü:** BIST 30 = 30, DAX 40 = 40, NASDAQ-100 = 100–110; kodlar sıkı biçimde denetlenir; bir seferde
  listenin üçte birinden fazlası değişmez. Bir liste bile tutmazsa hiçbir dosya değişmez, iş akışı kırmızı olur.
- **BIST 30'dan çıkan pay silinmez,** BIST 100 etiketiyle kalır (BIST 30 her zaman BIST 100'ün içinde). DAX ve
  NASDAQ'tan çıkanın başka etiketi yoksa satırı silinir.
- **Sektör:** kaynaktaki sektör adı doğrudan yazılmaz, eşleme tablosundan gelir; bulunamazsa "Diğer" ve öneride uyarı.
  Eşleme kaba (bugünkü elle yazılan sektörlerle: BIST 29/30, DAX 35/40, NASDAQ 56/101 aynı). Yeni şirketin sektörü
  incelemede kontrol edilir.
- **Testler kurallara bağlandı:** `tests/test_symbols.py` ve `tests/test_symbol_universe.py`'deki sabit sayılar (190,
  101, 41, 30) liste her değiştiğinde otomatik öneriyi kırmızı yapardı. Yerine aynı kurallar sınanıyor (BIST 30 = 30,
  DAX 40 = 40, NASDAQ-100 100–110, NASDAQ grubu = NASDAQ-100 etiketlileri, kaynak notundaki sayılar = listedeki
  sayılar).
- **Öneriyi bu iş akışı açtığı için GitHub başka iş akışlarını kendiliğinden başlatmaz.** Bu yüzden testler aynı
  çalışmada koşulur (sonuç öneride ve "Endeks: testler" işaretinde), `Sembol kontrolü (gerçek veri)` öneri dalında
  elle başlatılır.
- Açık bir endeks önerisi varken yenisi açılmaz (önce o incelenir).

## 2026-11-30 · Ekran görevleri artık ajana veriliyor

- **Neden:** G-079'dan beri ajan ekranı görüyor (tarayıcı testleri + ekran görüntüsü kontrolü). Ekran işlerini Claude
  yapınca Claude'un kotası harcanıyor; ajan kendi kotasıyla çalışıyor.
- **Nasıl:** her ekran görevi iki parçaya bölünür: önce API (kabul testi Claude'dan), sonra ekran (tarayıcı testleri
  ajandan, görsel kontrol ve son onay incelemede). Ekran görevinde sabit öğe kimlikleri (`id`, `data-…`) görev
  metninde yazılır; testler bunlara dayanır.
- **Ekran görevlerinde `prompt()`, `alert()`, `confirm()` yok:** tarayıcı testlerini kilitler. Onay iki adımlı düğmeyle.
- **Listeleri değiştiren istekler sadece PUT/DELETE:** başka bir sitenin formu (POST) yerel sunucudaki listeleri
  değiştiremesin; PUT/DELETE'i tarayıcı başka siteden izinsiz göndermez.
- **Seçimler şimdilik tarayıcıda (`localStorage`):** kullanıcı hesapları gelene kadar (en son faz) göstergeler ve
  seçili liste bu tarayıcıda saklanır; izleme listeleri ise sunucuda (dosya).

## 2026-11-30 · Finansal tablo oranlarının hesaplanması

- **Neden:** Görev tanımında oranların 'son yıllık sütundan hesaplanan' olduğu belirtilmiştir. Bu nedenle bu oranlar 'period="annual"' olduğunda ve tabloda en az bir yıllık veri mevcut olduğunda hesaplanmaktadır. Çeyreklik verilerde oranlar şimdilik 'None' döner.

## 2026-11-30 · Ajan saatte bir çalışıyor

- **Neden:** GitHub zamanlanmış çalışmaları bu depoda 6–8 saat geciktiriyor (28–30.11: 08:41 → ~17:10, 14:41 →
  ~21:55 UTC; pazartesi 05:17'deki endeks kontrolü de öğlene kadar başlamadı). Günde iki çalışma akşama kayıyordu.
  Saatlik çalışma gecikse de gün içinde düzenli başlar. Yağız saatlik istedi.
- **Boş çalışmalar ucuz:** açık öneri sınırı dolu, görev yok ya da kota dolu ise çalışma birkaç saniyede biter
  (depo herkese açık; Actions dakikaları ücretsiz).
- **Kota dolunca çalışma başarılı biter** (`exit_code`, `.ajan/kota_doldu`): yoksa her saat "başarısız" çalışma ve
  bildirim olurdu. Yarım kalan iş yine `taslak/` dalına kaydedilir. Sunucu sorunu (ServiceUnavailable) kota sayılmaz;
  sonraki saat yeniden denenir.
- **Kota işareti `refs/ajan/kota/<Pasifik günü>` referansı:** önbellek dala bağlı olduğu için birleştirme sonrası
  çalışmada yazılan işaret saatlik çalışmalara görünmezdi. Referans dal ya da etiket değildir: arayüzde görünmez, iş
  akışı tetiklemez; eski günlerinki silinir. Elle başlatılan çalışma işarete bakmaz.

## 2026-11-30 · Python stratejileri için kontrollü exec ortamı

- **Neden:** Kullanıcıların esnek bir şekilde strateji yazabilmesi için Python'un dinamik yapısından faydalanıldı. `exec` kullanımı, strateji fonksiyonunu `(f, g, p)` arayüzüyle yalıtılmış bir ortamda çalıştırarak hem kullanım kolaylığı sağlar hem de gelecekteki yalıtım (sandbox) çalışmalarına temel oluşturur.

## 2026-11-30 · Windows programı: PyInstaller, tek dosya, Artifacts

- **Neden PyInstaller tek dosya (onefile):** kullanıcı "bir exe dosyası gibi" çift tıklayınca açılan bir program istedi.
  Tek dosya taşınabilir; bedeli her açılışta geçici klasöre açılma (10–30 sn). Açılış çok yavaş gelirse klasör
  biçimine (onedir, zip içinde) geçilir: daha hızlı açılır, virüs programlarının yanlış alarmı daha seyrektir.
- **Neden Release değil Actions Artifacts:** Release herkese açık içerik yayımlamaktır; kullanıcının ayrıca izni
  gerekir. Artifacts sadece GitHub girişiyle indirilir ve 30 gün sonra silinir.
- **Veriler `%LOCALAPPDATA%\StratejiLab`:** program geçici klasörden çalıştığı için göreli yollar (`.cache/…`,
  `veri/izleme_listeleri.json`) oraya yönlendirilir; yeni sürüm indirilince veriler kalır. Kullanıcının kendi
  `STRATLAB_*` ayarları ezilmez.
- **Programa alınmayanlar:** Streamlit, plotly, matplotlib, pytest, eski arayüz (`stratlab.ui`): web arayüzü
  kullanmıyor; program küçülür.
- **Yeni kütüphane:** `pyinstaller` (sadece `requirements-exe.txt`, programı oluştururken; uygulama kullanmaz).

## 2026-11-30 · Ajan: görev ön kontrolü, Google meşgulken bekleme, kota tablosu

- **Görev ön kontrolü (`task_problems`):** ajan görevi almadan önce, model isteği harcamadan, görev metnini koda karşı
  denetler: listedeki yeni dosyanın adı başka yerde var mı (yol yanlış); arayüz görevi metnindeki API ucunu
  (`/api/...`) `api.js` biliyor mu, `api.js` listede değilse; uç `app.py`'de var mı; kabul testinin içe aktardığı adlar,
  modül listede değilse, modülde var mı. Sorunlu görev atlanır, sıradaki alınır; sorunlar kota tablosunda görünür.
  - **Neden:** 30.11'de G-081'in iki denemesi (günün kotasının yaklaşık yarısı) `api.js` listede olmadığı için boşa
    gitti; kontrol o görevi baştan yakalıyor (eski metinle denendi). Bütün liste testte de denetlenir
    (`test_current_backlog_passes_the_precheck`): Claude'un yazdığı hatalı görev CI'da kırmızı olur.
  - **Sınır:** sadece kesin ölçülebilen eksikler; görevin gerektirdiği her dosyayı bulamaz.
- **Google meşgulken (503, zaman aşımı):** bu denemeler çalışmanın 10 isteklik sınırına sayılmaz (kotadan düşmez);
  çalışma başarısız sayılmaz (taslak sayacı artmaz) ve kota işareti konmaz (kotası dolmamış model varsa);
  ajan 1 saat sonra kendini yeniden başlatır, bir zincirde en fazla 3 kez.
  - **Neden:** 30.11 12:50: ana model gün boyu 503 verdi, 10 isteklik sınır 503'lerle doldu ve çalışma "başarısız"
    sayıldı (1/3). Zamanlanmış çalışmalar bu depoda saatlerce gecikiyor; 1 saatlik bekleme ayrı bir işte
    (`mesgul_tekrar`) ve "ajan" grubunu tutmuyor. Depo herkese açık olduğu için beklemenin maliyeti yok.
- **Kota tablosu:** her çalışmadan sonra model başına günlük kullanım `kayit/kota` dalındaki `KOTA.md`'ye yazılır
  (`.github/ajan/kota.py`). Sayılar ajanın kendi kayıtlarından (Google kalan kotayı göstermiyor); "DOLDU" Google'ın
  günlük kota cevabıyla kesinleşir. Ana dala yazılmaz.

## 2026-11-30 · Kota tablosu ayrı depoda (`ajan-kota`), deponun ana sayfasında

- **Karar:** kota tablosu ayrı, gizli `yagiz-demir1/ajan-kota` deposunun ana sayfasında (README'nin başı) görünür.
  strateji-lab sadece veriyi üretir: ajan her çalışmadan sonra `kayit/kota` dalına yazar. `ajan-kota` 4 saatte bir
  bu dalı okur (depo herkese açık, anahtar gerekmez), strateji-lab'deki `kota.py` ile tabloyu çizer (gün
  değiştiyse sıfırlar) ve README'ye yazar.
- **Neden:** Yağız tablonun strateji-lab ve Claude dışında, 4 saatte bir kendini yenileyerek durmasını istedi.
  Önce Claude'da bir sayfa (veri Hugging Face üzerinden) kuruldu; Yağız Claude'u yormamak için kaldırttı. GitHub
  ana sayfası ek servis ve anahtar gerektirmiyor; GitHub uygulamasından da açılır.
- **Not:** `ajan-kota` `kota.py`'yi strateji-lab'in ana dalından indirir; `kota.py`'nin komut satırı
  (`--durum`, `--tablo`, `--ozet`) değişirse `ajan-kota/.github/workflows/kota.yml` da değişmeli.

## 2026-11-30 · Ajanın ana modeli `gemini-3.8-flash`, zincir uzadı

- **Ölçüm (model yoklama, 30.11 ~18:20):** `gemini-flash-latest`, `gemini-3.6-flash`, `gemini-3.5-flash`,
  `gemini-3.1-flash-lite-preview` → 503 (Google: "high demand"); `gemini-3.8-flash`, `gemini-3-flash-preview`,
  `gemini-3.1-flash-lite`, `gemini-3.5-flash-lite`, `gemini-flash-lite-latest` → cevap verdi; `gemini-3.7-flash` → zaman
  aşımı; `gemini-2.5-flash(-lite)` → artık yeni kullanıcılara kapalı (404). Birkaç dakika sonra 3.8 de 503 verdi.
- **Karar:** ana model `gemini-3.8-flash` (= `gemini-flash-latest`, aynı kota: 28.11 AI Studio tablosu; yoklamada takma
  ad 503 verirken bu ad cevap verdi). Yedekler: `gemini-3-flash-preview`, `gemini-3.7-flash`, `gemini-3.5-flash`
  (+ zayıf `gemini-flash-lite-latest`, varsayılan kapalı), sonra Cursor, son `gemini-3.6-flash`. Her modelin kendi
  günlük kotası var: 3.7 ve 3.5 Flash günlük kapasiteye eklendi. Meşgul model 2 denemede atlanır (istek sınırına
  sayılmaz).
- **Açık soru:** yoklamada `gemini-3-flash-preview` küçük isteğe cevap verdi, birkaç dakika sonra ajanın büyük
  isteği "günlük kota doldu" aldı. Ya son istek hakkını yoklama kullandı ya da dolan kota istek değil token kotası.
  Günlük kota hatası artık hangi kotanın dolduğunu (`quotaId`) yazıyor; ilk seferde netleşir.
- Elle yoklama: Actions → Model yoklama (`.github/ajan/model_yoklama.py`).

## 2026-11-30 · Ek model kaynakları: Mistral, OpenRouter, ücretli Gemini

- **Neden:** 30.11'de ücretsiz Gemini öğleden sonra tükendi/meşguldü; ajan 13:00'ten sonra hiç iş çıkaramadı.
  Yağız üç kaynağı birden istedi: Mistral (ücretsiz plan), OpenRouter (ücretsiz modeller), Gemini (10 $ ön ödeme).
- **Sıra:** ücretsiz Gemini (3.8 → 3 preview → 3.7 → 3.5) → Cursor → `gemini-3.6-flash` → Mistral → OpenRouter →
  ücretli Gemini. Para harcayan en sonda: ücretsiz hakların hepsi bitmeden kullanılmaz, 10 $ uzun dayanır.
- **Mistral ve OpenRouter kendiliğinden yedek değil** (`AJAN_MISTRAL_YEDEK`, `AJAN_OPENROUTER_YEDEK` varsayılanı
  hayır): önce biten bir görevde ölçülür (Model ölçümü, `model: mistral`/`openrouter`); iyi çıkarsa açılır (Flash-Lite
  dersi: zayıf model 3 başarısız çalışmayı harcayıp görevi durdurabilir).
- **Ücretli Gemini anahtarı ayrı projede** (`GEMINI_UCRETLI_API_KEY`): ücretsiz projeye ödeme bağlanırsa ücretsiz hak
  biter ve her istek ücretli olur. Ön ödeme (otomatik yükleme kapalı) harcamayı 10 $ ile sınırlar; kredi bitince
  ajan bunu kota gibi görür (başarısız sayılmaz). Kapatmak için `AJAN_UCRETLI=hayir`. Ölçümler para harcamaz.
- **Kota tablosu:** Mistral (aylık hak: istek sayısı), OpenRouter (günde 50), ücretli Gemini (istek sayısı) satırları.
- **Kod:** OpenAI uyumlu yedekler tek sınıfta (`ChatClient`); Mistral JSON modu kullanır, "capacity exceeded"
  meşgul, aylık sınır kota sayılır. Model yoklama Mistral ve OpenRouter modellerini de dener.

## 2026-12-01 · KARARLAR.md bozulması onarıldı

- #125'teki bir düzenleme betiği boş metni değiştirdi (`str.replace("", …)`): karar metni dosyanın her karakterinin
  arasına girdi ve dosya 537 satırdan 264.578 satıra (25 MB) çıktı. Ajan son 12 kararı isteğine koyduğu için
  #125'ten sonraki çalışmaların istekleri dev boyuta ulaştı. Dosya #123'teki hâlinden ve #125/#127 kararlarından
  yeniden kuruldu.
- **Önlem:** `test_decision_and_progress_files_stay_small` KARARLAR.md ve ILERLEME.md'nin boyutunu sınırlar; Claude
  belge düzenlerken aranan metnin bulunduğunu (`count == 1`) doğrular.

## 2026-12-01 · Mistral'in ücretsiz API planı yok

- Yağız'ın hesabında yönetim panelinde görüldü (admin.mistral.ai → Subscription): planlar Free, Pro, Education, Team;
  Free planda API için kullandıkça öde açılması gerekiyor (aylık 10 $ hakkı sadece Vibe ve Studio için). İnternetteki
  "Experiment (ücretsiz) planı" bilgisi eski. Ayrıca `mistral-medium-latest`'in dakikalık sınırı 20 bin token; ajanın
  bir isteği ~45 bin token.
- **Karar:** Mistral kapalı kalır (kod hazır, `AJAN_MISTRAL_YEDEK` hayır). Ek kapasite için OpenRouter ölçülür.

## 2026-12-01 · Ajan bölünmüş Türkçe kelimeleri de onarıyor

- G-069 önerisinde model kelimeleri "ğ" ve "ş" harfinden sonra boşlukla bölmüş, "ü" yerine İspanyolca "ñ" ve HTML
  kodu (`&#252;`) yazmıştı; mevcut onarım (sadece "i" → "ı") bunları yakalamadı. Claude incelemede elle düzeltti.
- **Yeni onarım (`repair_split_words`):** Türkçe harflerin HTML kodları harfe; depoda hiç "ñ" yoksa "ñ" → "ü";
  bölünmüş kelime birleşik hâli depoda geçiyorsa (ya da sol parça "ğ" ile bitip depoda hiç geçmiyorsa) birleştirilir.
  Gerçek kelime çiftlerine ("giriş ve") dokunulmaz; testler bozulursa onarım geri alınır (eski kural).
- **Dikkat:** depodaki kelimeler sözlük olarak kullanılır. Belgelere ve testlere bozuk kelime örnekleri yazma
  (`.github/` hariç); yoksa onarım o kelimeyi "doğru" sanar.

## 2026-12-01 · G-088 (Finansallar sekmesi) dört göreve bölündü

- **Neden:** üç denemede bitmedi. Taslak görevi yapmak yerine var olan `app.js`'in ~560 satırını, `api.js`'i ve test
  sunucusunu baştan yazdı (açıklamalar, URL kodlaması, saat dilimli sahte saatlik veri kayboldu); sahte finansal kaynağı
  `get_financials`'ın beklemediği biçimde yazdığı için kartlar boş kaldı. Taslak kullanılmadı.
- **Bölünme:** G-089 biçim fonksiyonları (`financials.js`, ekrandan bağımsız) · G-090 sekme, adres, başlık, mesajlar ·
  G-091 özet kartları ve dönem düğmeleri · G-092 tablolar. Her ekran görevinde "var olan kodu yeniden yazma" kapsam dışı.
- **Claude'un hazırlığı:** sahte finansal kaynak `tests/tarayici/sunucu.py`'ye eklendi (`fake_financials_source`, sabit
  değerler; FAVÖK ve temettü verimi bilerek yok). Ekran görevlerinin beklenen değerleri bu veriden; `sunucu.py` ekran
  görevlerinde kapsam dışı.
- Finansallar açıkken grafik verisi arka planda yine yüklenir: tarayıcı testlerinin sayfa-hazır beklemesi (`#mum-bilgisi`)
  doğrudan `#SEMBOL/finansallar` açılışında da çalışsın. Hata mesajı `#durum` yerine `#finansal-mesaj`'da (grafik alanı gizli).

## 2026-12-01 · Finansal sayıların biçimlendirilmesinde JavaScript'in yerleşik 'Intl' (toLocaleString) yeteneklerinden faydalanıldı.

- **Neden:** Türkçe ondalık virgül, binlik nokta ve sayısal kısaltmaların tarayıcı ortamında tutarlı ve performanslı bir şekilde yapılması için en güvenilir yöntem budur.

## 2026-12-01 · Başarısız denemeden sonra ajan kendini yeniden başlatır

- **Neden:** G-091'in ilk denemesi 04:02 UTC'de başarısız oldu; ajan sadece öneri açınca kendini yeniden başlatıyordu ve
  saatlik zamanlanmış çalışma bu depoda gelmediği için 5,5 saat boş kaldı.
- **Karar:** `ajan.yml`'de `basarisiz_tekrar` işi: deneme başarısızsa (kota dolmadıysa, Google meşgul değilse) ve
  taslakta bu görev için 3'ten az başarısızlık varsa hemen yeni çalışma başlatır. Sınır görevin kendisi: 3. başarısızlıkta
  ajan o görevde durur, taslak yazmaz, zincir biter. Ücretsiz modeller doluysa ya da meşgulse yeniden denemeler ücretli
  yedeğe geçebilir (en fazla görev başına iki ek deneme).
- Günlük kota türü belli oldu (01.12 gece): `GenerateRequestsPerDayPerProjectPerModel-FreeTier`, yani istek sayısı
  (token değil); istekleri küçültmek kotayı artırmaz.

## 2026-12-01 · Kart stratejileri ve parametresiz çalışabilen stratejiler (G-072)

- `--strategies all` ve deneyler eklentileri ve atölye kartlarını (`kart:{ad}`) da yükler; hangi stratejinin
  parametresiz çalışabileceği ad listesinden değil, 300 iş günlük sahte OHLCV tablosunda denenerek bulunur
  (`runnable_strategies`). Yeni eklenti ya da kart kod değişikliği olmadan "all"a girer.
- Kartın tanımı (`giris`, `cikis`, `yon`) `StrategyCard.params`'ta; aynı adla gelen kart, tanımı aynıysa atlanır.
- İnceleme (Claude): ajan `batch.py` ve `spec.py`'de görevle ilgisiz docstring, açıklama ve yardım metinlerini silmiş,
  kombinasyon hata yolunu bozmuştu (`members[{i}]`); iki dosya `main`'den alınıp sadece görevin satırları eklendi.

## 2026-12-01 · İzleme listeleri JSON dosyasında (G-067)

- Kullanıcı listeleri `veri/izleme_listeleri.json` (`STRATLAB_IZLEME_DOSYASI`): `{ad: [sembol, ...]}`; elle de
  düzenlenebilir, SQLite gerekmez. Kayıt atomik (geçici dosya + `os.replace`). Hazır listeler (BIST30, DAX40,
  NASDAQ100, Emtia) dosyada tutulmaz, `select_symbols`'tan gelir; değiştirilemez, silinemez.
- İnceleme (Claude): ajanın dosyasında Türkçe harfler bozuktu (Ř/đ/Ġ, görünmez karakterler); modül yeniden yazıldı.
  Varsayılan yol diğer modüller gibi çalışma klasörüne göre (`veri/...`); ajan paket klasöründen yukarı çıkıyordu,
  bu Windows programında (PyInstaller) yanlış klasörü gösterirdi.

## 2026-12-01 · Çok Varlıklı Portföy Motoru Faktör Yapısı

- **Neden:** `run_portfolio` içindeki sermaye ve maliyet hesaplaması, `run_backtest`'teki vektörel 'faktör' mantığını (maliyet, getiri, maliyet zinciri) birebir takip ederek bit-seviyesinde tutarlılık sağlar. Bu yapı, tek varlıklı portföyün `run_backtest` ile aynı sonucu vermesini garanti eder.

## 2026-12-01 · İş akışları sadece ana depoda; Windows programına stratlab.ui girer

- **Karar 1:** Her iş akışındaki her işin koşulu `github.repository_owner == 'yagiz-demir1' && !endsWith(github.repository, '-yedek')` ile başlar (test: `tests/test_is_akislari.py`).
  - **Neden:** Yedek deposu (strateji-lab-yedek) projenin birebir kopyası; iş akışlarını orada da çalıştırdı. 01.12'de ileri günlük (10:52) ve arşiv (11:10) yedekte ayrıca çalışıp kendi kayıtlarını yazdı; ana deponun kayıtları yedeğe "fetch first" hatasıyla kopyalanamadı. Ana depodaki veri sağlam.
  - Yedekteki iki ayrık dal (`kayit/ileri`, `kayit/arsiv`) bir kez elle silinmeli; sonraki yedek ana deponunkini koyar. Yedek zorla yazmaz (bilerek).
- **Karar 2:** Windows programından (PyInstaller) sadece Streamlit tarafı ve ağır paketler çıkarılır; `stratlab.ui` paketi çıkarılmaz.
  - **Neden:** G-083 web uygulamasına `stratlab.ui.watchlists`'i ekledi; paket çıkarıldığı için program açılmadı. Test (`test_web_app_starts_without_the_modules_left_out_of_the_program`) aynı durumu Windows'a gerek kalmadan yakalar.

## 2026-12-01 · Tek kurulum: kur.bat, masaüstünde tek kısayol (Yağız'ın isteği)

- **Karar:** Windows'ta tek kurulum yolu `kur.bat`: paketleri kurar, uygulamayı bir kez dener (`baslat.ps1 -Web -SadeceKur` → `stratlab.web.masaustu --test`), sadece başarılıysa masaüstüne tek kısayol ekler ("Strateji Laboratuvarı" → `baslat_web.bat`, yeni web ekranı). Kaldırma `kaldir.bat` ile, aynen.
  - README'de tek "Kurulum" bölümü. Windows programı (exe) talimatı README'den çıktı; exe GitHub'da üretilmeye devam ediyor. "Sonuçları güncelle" kısayolu ve eski ekran README'den çıktı (`baslat.bat`, `sonuclari_guncelle.bat` dosyaları duruyor). `masaustu_kisayolu_olustur.bat` silindi (yerini `kur.bat` aldı).
  - Eski kurulumdan kalan ikinci kısayol `kur.bat` ile kaldırılır.
- **Neden:** İki ayrı kurulum talimatı kafa karıştırıyordu. İleride sunucuya geçilince yerel kurulum gereksizleşeceği için en basit hali yeterli.
- Deneme verisi kullanıcının `%LOCALAPPDATA%` klasörüne değil depo klasörüne (`.cache/kurulum_denemesi`) yazılır; `kaldir.bat` klasörle birlikte siler.
- Windows'un kısayol aracı (WScript.Shell) dosya adındaki "ı"yı Windows'un dil ayarına göre "i" yapıyor (GitHub'ın Windows makinesinde görüldü: "Strateji Laboratuvari.lnk"). Kısayol Türkçe harfsiz geçici adla kaydedilip asıl adına taşınır; eski "i"li adlar kurulumda ve `kaldir.bat`'ta da aranır (önceki kaldırıcı bunları bulamıyordu).
- Test: `tests/test_launcher.py`; gerçek Windows'ta baştan sona: `.github/workflows/windows-kurulum.yml`.

## 2026-12-01 · Sadeleştirme 1: ortak kurulum adımı, tek test çalıştırması, biten görevler arşivde

- **Ortak kurulum:** Python ve paket kurulumu tek yerde, `.github/actions/kurulum` (pip önbelleğiyle). Bütün iş akışları onu çağırır; `setup.sh` ve Windows başlatıcısı paketleri tek pip çağrısıyla kurar. Test: `tests/test_is_akislari.py`.
  - **Neden:** Aynı 5–6 satır 8 iş akışında tekrar ediyordu; her çalıştırmada paketler baştan indiriliyordu (~28 sn).
- **Testler iki paralel işte:** proje testleri ve ajan/kontrol testleri ayrı işlerde aynı anda.
- **Ajan iş akışında ikinci test çalıştırması kaldırıldı** ("Testleri doğrula" ve ona bağlı kayıt adımı).
  - **Neden:** Ajan testleri kendi içinde aynı klasörde iki kez çalıştırıyor (`run_full_tests`, G-053); öneri açılınca "Testler" bağımsız olarak bir kez daha çalışıyor ve Claude yeşil olmadan birleştirmiyor. Üçüncü çalıştırma görev başına ~50 sn'ydi.
- **Model denemeleri tek iş akışında:** "Cursor testi" ve "OpenRouter testi" kaldırıldı; "Model yoklama" OpenRouter'ı (zaten) ve Cursor'u (paralel iş) dener.
- **Biten görevler `BACKLOG_ARSIV.md`'de:** `BACKLOG.md` sadece bekleyen görevler ve taslak notlar (2318 → 200 satır). Bağımlılık satırı arşivdeki görevi bitmiş sayar (ajan sadece işaretlenmemiş görevlere bakar).

## 2026-12-01 · Sadeleştirme 2: tekrar eden hesaplar tek fonksiyonda

- **Karar:** Sermaye eğrisinin standart beş metriği (toplam/yıllık getiri, volatilite, Sharpe, en büyük düşüş) `stratlab.metrics.equity_metrics(sermaye, nakit_getirisi)` ile, Türkçe adları `METRIC_LABELS` ile tek yerde. Al-tut backtesti `stratlab.engine.backtest.run_buy_and_hold(kapanış, **seçenekler)`. Gösterge ve strateji eklentilerinin yüklenmesi `stratlab.plugins.import_submodules`.
  - Kullananlar: karşılaştırma tablosu, deney ve toplu çalıştırma, ekran mantığı, komut satırı; G-094 de bunları kullanacak (görev metninde yazılı).
  - **Neden:** Aynı beş metrik ve Türkçe adları dört modülde ayrı ayrı yazılıydı, al-tut iki yerde elle kuruluyordu, eklenti yükleyici iki kayıt modülünde birebir aynıydı. Yeni bir metrik ya da ad değişikliği artık tek yerde.
  - Toplu çalıştırmada al-tut Sharpe'ı her zaman nakit getirisine göre (ekrandaki "Al-tut Sharpe Oranı" ile aynı değer; önceden bu değer yoksa nakitsiz hesaplanıyordu).
- Kullanılmayan içe aktarmalar (testlerde 30 satır) ve yer tutucusu olmayan f-string'ler temizlendi. Kabul testlerine dokunulmadı.

## 2026-12-01 · Sadeleştirme 3: ajan testleri bir kez çalıştırır, depoya iz bırakılmasını denetler

- **Karar:** `run_full_tests` testleri bir kez çalıştırır; öncesi ve sonrası depodaki dosyaların (boyut, değişme zamanı) karşılaştırılır. Test depoya dosya yazar, değiştirir ya da silerse başarısız (önbellek klasörleri hariç).
  - **Neden:** İki kez üst üste çalıştırma (G-053, 29.11) testin önceki çalışmadan kalan dosyaya bağlı olmasını yakalamak içindi; bunun kaynağı testin depoya iz bırakması. Doğrudan denetim milisaniyeler sürüyor; ikinci çalıştırma her seferinde ~55 sn'ydi (görev başına 1–3 kez). İş akışındaki doğrulama adımı da kaldırıldığı için (Sadeleştirme 1) ikinci çalıştırmanın asıl gerekçesi kalmadı.
  - Bugünkü testler depoya hiçbir şey yazmıyor (yerelde denendi: 1233 test, iz yok).
- **Ölçüm (01.12):** CI "Testler" ~126 sn → ~66 sn (iki paralel iş + kurulu paket önbelleği; kurulum 28 → 9 sn). Ajan görev başına: iş akışındaki tekrar test (~50 sn) ve ajan içindeki ikinci çalıştırmalar (~55 sn × 1–3) kalktı.
- **Tarayıcı testlerinde bekleme sınırı 10 sn** (Playwright varsayılanı 30 sn; `tests/tarayici/sayfa.py`, `DEFAULT_TIMEOUT`). Ekran bozulunca her test 30 sn bekliyordu: ajanın G-084 denemesi bu yüzden 28 dakika sürdü. Sayfa sahte veriyle yerelde 1–2 sn'de geliyor.

## 2026-12-02 · G-094 Claude'da; kod çalıştıran isteklerin denetimi tek fonksiyonda

- **Karar:** G-094'ü ajan 3 denemede yapamadı (`app.py`'yi baştan yazıp mum, haftalık grafik ve Finansallar API'lerini bozdu); Yağız'ın onayıyla Claude yaptı. Mevcut `app.py`'ye sadece görevin parçaları eklendi.
- Kod çalıştıran isteklerin denetimi tek fonksiyonda: `check_own_page` (Host 127.0.0.1/localhost; Origin varsa aynı bilgisayar ve port, `http`). İzinli adlar `OWN_HOSTS`. Sunucuya geçişte değişecek yer burası.
- Zaman → UNIX saniyesi çevirisi tek fonksiyonda (`unix_seconds`): mumlar, göstergeler ve sermaye eğrileri aynı noktalara denk gelir.
- Durma noktası (01.12): G-093 ve G-094 bitti; bekleyen görev yok, ajan boşta biter.

## 2026-12-05 · Web ekranındaki strateji testi sabit final sınırına uyar (G-095)

- **Karar:** `POST /api/strategy/test` varsayılan olarak sadece geliştirme dönemini kullanır; kod final verisini hiç görmez. Final dönemi panelde uyarıyla seçilir ve "final" denemesi olarak kaydedilir. Streamlit ekranındaki kuralla (G-039, G-045) aynı.
- **Neden:** G-094'te test bütün veride yapılıp "geliştirme" denemesi sayılıyordu. Ekranda kod değiştirip tekrar tekrar test etmek, final dönemine göre aşırı uyuma (final verisinin sızmasına) yol açar ve deneme sayıları yanlış olurdu.
- **Finalde:** Pozisyonlar bütün veriden hesaplanır (göstergeler ısınsın), sonra final günlerine kesilir.
- **Ek:** Panel, al-tut'a göre Sharpe farkını ve p değerini (G-061) gösterir. Deflated Sharpe ekranda yok: ekran denemelerinin Sharpe'ları saklanmıyor; yerine deneme sayısı uyarısı var.

## 2026-12-05 · Çizimler sembol başına dosyada, noktalar mum zamanında (G-096)

- **Karar:** Grafik çizimleri `veri/cizimler.json`'da sembol başına tutulur (izleme listeleriyle aynı yol; dosya depoya girmez). Bir nokta `{time: mumun UNIX saniyesi, price}`; ekrandaki konum mumların sıra numarasından hesaplanır, verinin dışı (gelecek) tipik mum aralığıyla uzatılır.
- **Neden:** Zamana bağlı nokta, çizimin günlük, haftalık ve saatlik grafikte aynı tarihte durmasını sağlar; sıra numarasıyla saklamak zaman dilimi değişince çizimi kaydırırdı. Dosya, hesaplar ve sunucu gelene kadar yeterli; o zaman kullanıcı başına veritabanına taşınır.
- **Etkileşim:** Çizim aracı seçiliyken ya da çizimin üstüne basılınca basış grafiğe iletilmez (grafik kaymaz); boş yerde grafik eskisi gibi kayar. Bunu ölçen tarayıcı testi, engelleme kapatılınca düştüğü doğrulanarak yazıldı.

## 2026-12-05 · Araştırma ajanı: bilgisayarda, Python adaylarıyla, bütün denemeler sayılır (G-097)

- **Karar (Yağız, 05.12):** Araştırma ajanı Yağız'ın bilgisayarında, web ekranından çalışır. Önce ücretsiz Gemini kullanılır, kotası dolunca ücretli Gemini'ye geçilir. Model adayları Python koduyla yazar (G-085 biçimi) ve kod ayrı süreçte çalışır (G-093). Gemini anahtarlarını Yağız bilgisayarına kendisi yazar.
- **Değişen ilke:** YOL_HARITASI'ndaki "araştırma ajanı kod yazmaz, JSON tanım yazar" ilkesinin yerini bu karar alır. Onaylanan araştırma ekranı taslağında adaylar Python kodu.
- **Değerlendirme:**
  - Adaylar sadece geliştirme döneminde denenir. Evren eşit ağırlıklı portföy olarak al-tut'la karşılaştırılır.
  - Ek denetimler: 3/1 yıl kayan pencere, iki kat maliyet, geleceğe bakma.
- **Karar kuralı:** "Final testine hazır" için üç şart: geleceğe bakmıyor, deflated Sharpe ≥ 0,95, pencerelerin en az yarısında al-tut'tan iyi.
- **Deflated Sharpe:** Bütün araştırma oturumlarındaki değerlendirilmiş adaylarla hesaplanır (N ve Sharpe varyansı); deneme arttıkça eşik yükselir. Hatalı (derlenmeyen) aday deneme sayılmaz, çünkü sonucu görülmedi.
- **Final:** Final dönemi aday başına bir kez açılır ve "final" denemesi olarak sayılır.

## 2026-12-05 · Kayıtlı Python stratejileri dosya olarak saklanır (G-103)

- **Karar:** Paneldeki kod `veri/stratejiler/<dosya>.py` olarak kaydedilir; dosya adı `@strateji(ad=...)` adından üretilir (Türkçe harfler sadeleşir). Aynı ad üstüne yazmayı onayla ister.
- **Neden:** Dosya olarak saklanan kod okunabilir, git'le izlenebilir ve ileride toplu deneylerde ya da araştırma ajanında aynen kullanılabilir. Kaydederken kod çalıştırılmaz, sadece `check_code` ile denetlenir.
- **Not:** G-070 formül kartları aynı klasörde `.json` olarak durur; listede sadece `.py` dosyaları görünür.

## 2026-12-05 · Kendi listelerim: seçili liste kuralı ve kayıt güvenliği (G-105)

- **Seçili liste:** Sembol seçilince açık liste sembolü içeriyorsa ya da kullanıcının listesiyse değişmez; değilse sembolü içeren ilk hazır listeye geçilir. Neden: kullanıcı listesinde gezinirken panel hazır listeye atlamasın.
- **Kayıt güvenliği:** Liste kaydetme ve silme isteklerine (`PUT/DELETE /api/watchlists`) "kendi sayfamız" denetimi eklenmedi. Neden: istekler JSON gövdeli PUT/DELETE olduğu için başka bir site tarayıcıdan gönderemez (CORS ön isteği reddedilir). Kalan risk (DNS yeniden bağlama) sadece listeleri değiştirir; ayrıca G-083 kabul testi değişmeden kalır. Kod çalıştıran ve dosya yazan istekler (strateji, araştırma, kayıtlı stratejiler) denetimli kalır.

## 2026-12-05 · Tarayıcı geçmişi: neler kayıt açar (G-106)

- **Karar:** Sembol seçimi, grafik/finansallar sekmesi ve sayfa açma/kapama geçmişe yeni kayıt ekler; zaman dilimi eklemez (adres yerinde güncellenir). Açık sayfa adreste değil `history.state.sayfa`'da durur. Tek kullanıcı hareketi en çok bir kayıt açar (ör. tarayıcı sonucuna tıklamak).
- **Neden:** Geri tuşu "önceki ekrana" dönmeli; zaman dilimi denemeleri geçmişi doldurmamalı. Sayfa adı adrese yazılmadı: adres biçimi (`#SEMBOL/görünüm`) ve eski bağlantılar değişmesin.
- **Bilinen sınır:** Sayfa yenilenince açık sayfa (araştırma, tarayıcı) geri gelmez, grafik açılır.

## 2026-12-05 · Eski Streamlit arayüzü kaldırıldı (G-107, Yağız'ın kararı)

- **Karar:** Streamlit ekranı (`ui/app.py`, `ui/pages/`), sadece onun kullandığı grafik yardımcıları (`ui/charts.py`, `ui/tv_chart.py`, `ui/layers.py`), Streamlit ekranını çalıştıran testler ve `streamlit` ile `plotly` paketleri depodan çıkarıldı. Tek arayüz web uygulamasıdır.
- **Neden:** Yağız'ın kararı ("Kaldır", 05.12). İki arayüzü birlikte sürdürmek her değişiklikte çift iş ve yavaş test demekti.
- **Kalanlar:** Ekrandan bağımsız mantık yerinde: `ui/logic.py` (toplu çalıştırma ve deney motoru kullanır), `ui/params.py`, `ui/compare.py` (karşılaştırma tablosu ve deflated Sharpe hesabı), `ui/options.py`, `ui/workshop.py`. Bunların mantık testleri de kaldı.
- **Web ekranında henüz karşılığı olmayanlar** (Yağız biliyor; gerekirse ayrı görev olur):
  - Karşılaştırma sayfası: toplu sonuçlarda strateji × varlık tablosu, "kaç varlıkta al-tut'u geçti", Sharpe farkı tablosu, deflated Sharpe, dönem seçimi. Hesap mantığı `ui/compare.py`'de duruyor.
  - Kayıtlı hazır stratejileri (ortalama kesişimi, RSI…) menüden seçip parametreyle çalıştırma ve strateji kartını gösterme. Web ekranında strateji Python koduyla yazılır.
  - Kural kurucu (gösterge A, gösterge B'yi yukarı keser…) ile kod yazmadan strateji.
  - İşlem seçenekleri (ertesi gün açılışında işlem, nakit getirisi, para birimi) ekrandan seçimi.
- **Not:** `HEDEF.md`'de "Eski Streamlit arayüzü, web uygulaması aynı işleri yapana kadar kalır" cümlesi ve dizin listesindeki "eski arayüz (Streamlit)" satırı bu kararla eskidi; `HEDEF.md` Yağız'ın onayıyla güncellenecek.
- **Kabul testi:** `tests/kabul/test_kabul_g071.py`'den Streamlit ekranını çalıştıran iki test çıkarıldı; seçeneklerin mantığını sınayan üç test kaldı.

## 2026-12-05 · Toplu test sadece geliştirme döneminde (G-108)

- **Karar:** `POST /api/strategy/batch` final dönemini hiç açmaz; kod sabit final sınırından sonraki veriyi görmez. Final testi tek sembolde, uyarıyla kalır. Toplu testte her sembol ayrı bir deneme olarak kaydedilir (kaynak "ekran").
- **Neden:** Otuz sembolde birden final açmak ayrılmış veriyi tek tıklamayla tüketir ve "en iyi çıkan sembolü seçme" yanlılığına kapı açar. Denemelerin hepsini saymak deflated Sharpe eşiğini dürüst tutar.
- **"Al-tut'tan iyi" tanımı:** Sharpe oranı o sembolün al-tut Sharpe'ından büyük (karşılaştırma tablosundaki `beat_count` ile aynı).
- **Portföy özeti:** araştırma ajanıyla aynı hesap (`evaluate_candidate`): her gün pozisyondaki sembollere eşit pay; karşılaştırma bütün sembollere eşit paylı al-tut.

## 2026-12-06 · Sınırlı sadeleştirme turu: ne silindi, ne silinmedi (G-109, Yağız'ın kararı)

- **Karar:** Yağız sınırlı bir sadeleştirme turu istedi ("sistemi değiştirdikten sonra yine optimize etmek gerekecek; gereksiz olanları sil"). Kapsam ölçümle belirlendi: içe aktarma grafiği (giriş noktalarından ulaşılamayan modüller), hiçbir yerde çağrılmayan fonksiyonlar, kullanılmayan JS dışa aktarımları ve CSS kuralları.
- **Silinenler:** `ui/options.py` ve iki test dosyası (kabul testi G-071 dahil; seçenekleri sadece Streamlit ekranı kullanıyordu), `sonuclari_guncelle.bat` ve `baslat.ps1`'deki toplu sonuç yolu (yerelde bu sonuçları gösteren ekran kalmadı), iki CSS kuralı, `_finite`'in iki kopyası.
- **Bilerek silinmeyenler:** ekrana henüz bağlanmamış ama `HEDEF.md`'de planlı çekirdek işlevler (`validation/sweep.py` parametre taraması, `engine/portfolio.strategy_weights`, formül kartları `ui/workshop.save_card`, `experiments/run.py`); `ui/compare.py` (GitHub'daki `karsilastirma_ozeti.py` kullanıyor); `baslat.bat` ve `baslat_web.bat` (aynı işi yapıyorlar ama biri kurulu kısayolların hedefi, diğeri kaldırıcının proje işareti; birini silmek kurulu bilgisayarda kısayolu bozar).
- **Yağız'a bırakılan:** Windows programı (exe: `windows-exe.yml`, `araclar/exe_olustur.py`) README'de yok ve kullanılmıyor; kaldırılması ayrı karar. `src/stratlab/ui/` adı artık yanıltıcı (ortak mantık); yeniden adlandırma çok dosyaya dokunduğu için yapılmadı.
- **Sonuç:** büyük bir sorun bulunmadı; ölü kod azdı. Asıl kazanç ön yüzde (G-110).

## 2026-12-06 · Ön yüz modül düzeni (G-110)

- **Karar:** `app.js` sadece grafik, mum bilgisi, veri yükleme, adres/geçmiş, üst çubuk ve başlangıcı içerir. Her konu kendi modülündedir: `indicator-panel.js`, `financials-view.js`, `list-panel.js`, `strategy.js`, `strategy-batch.js`, `drawings.js`, `research.js`, `scanner.js`. Ortak durum `state.js`'de, ortak yardımcılar `dom.js` (öğe kurma, kart, durum mesajı, iki basışlı onay) ve `format.js`'de (sayı ve tarih biçimleri).
- **Kural:** Yeni bir konu `app.js`'ye değil kendi modülüne yazılır (`tests/test_web_frontend.py`: `app.js` en fazla 550 satır; ortak yardımcılar tek yerde tanımlı).
- **Neden:** Her web görevi `app.js`'ye dokunuyordu; dosya büyüdükçe bir değişikliğin başka özelliği bozma riski artıyordu (ajan bu dosyayı iki kez bozdu). Küçük, konu başına dosyalar ajan için de daha güvenli.
- **Neden ortak durum nesnesi:** kod neredeyse satır satır taşındı (davranış değişmesin diye); ekranın parçaları aynı seçime (sembol, zaman dilimi, liste) bakıyor. Modüller arası çağrılar (`selectSymbol`, grafik nesnesi) kurulum fonksiyonlarıyla verilir.

## 2026-12-06 · Program gerçek işlem yapmaz; test varsayımları (G-111)

- **Kapsam (Yağız, 06.12):** Program sadece takip, izleme ve strateji testi içindir; işleme girilmez. "İşlem zamanı", "ödünç maliyeti" gibi ayarlar gerçek emir değil, testin geçmiş veride varsaydığı alım satımın hesap seçenekleridir. Ekranda bu yüzden "Test varsayımları" adıyla durur.
- **Ekranın varsayılanı ertesi gün açılışı:** sinyal kapanış fiyatıyla oluşur; aynı kapanıştan işlem yapıldığını varsaymak sonucu olduğundan iyi gösterebilir. API'nin varsayılanı eski davranıştır (kapanış, ödünç 0, yerel para): eski istekler ve testler aynı sonucu verir.
- **USD bazında ölçüm:** strateji kodu her zaman yerel fiyatı görür (sinyaller değişmez); sadece ölçülen fiyat serisi kurla çevrilir. Kur, o güne kadarki son kapanışla hizalanır (geleceğe bakmaz). İşlem listesi grafikteki yerel fiyatlarla kalır.
- **Toplu testte portföy özeti:** portföy hesabında açılış fiyatı yok. "Ertesi gün açılışı" seçiliyken pozisyonlar bir gün geciktirilir (işlem ertesi günün kapanışında sayılır) ve bu not olarak gösterilir. Ödünç maliyeti portföy özetine girmez, sembol satırlarına girer.
- **Bilinen fark:** araştırma ajanının değerlendirmesi (G-097) kapanışta işlem varsayar. Aynı stratejinin araştırma sayfasındaki ve strateji panelindeki sonucu bu yüzden farklı çıkabilir; ajanı da ertesi gün açılışına almak ayrı karar (eski adaylarla karşılaştırılabilirlik bozulur).

## 2026-12-06 · İş bölümü: kilit kısımlar Claude'da, saf Python hesapları Gemini'de (Yağız'ın kararı)

- **Karar:** Yağız, verim için Gemini'nin (depodaki kodlama ajanı) daha çok kullanılmasını istedi: "çok kilit kısımları sen yaz ve tasarla". Claude şunları yazar: tasarım ve görev tanımı, kabul testleri, kullanıcı kodunu çalıştıran bölüm (`sandbox.py`), güvenlik denetimleri, final dönemi koruması, API yollarının iskeleti, web ekranı. Ajan şunları yazar: kabul testleriyle tanımlanmış saf Python hesapları ve veri katmanı.
- **Nasıl:** Görev iki parçaya bölünür. Claude yolu ve korumaları yazar; hesap ayrı bir saf modüle (`validation/…`, `data/…`) bırakılır ve ajana görev olur. Ajan `src/stratlab/web/` ve `sandbox.py`'ye dokunmaz (bu dosyaları iki kez bozdu; güvenlik orada).
- **Geçici köprü:** Hesap modülü yokken yol 501 ("henüz yazılmadı") döner ve kabul testi kendini atlar; böylece ana dal yeşil kalır. Ekran görevi (Claude) bu köprüyü kaldırır.
- **Maliyet:** Ajan önce ücretsiz Gemini kotasını kullanır; biterse zincirin sonunda ücretli anahtara geçer. Ücretli kullanım olursa Yağız'a söylenir.
- **Parametre taramasında Sharpe'ı tanımsız kombinasyon** (hiç pozisyon almayan) 0.0 sayılır: sıralama ve kayan pencere seçimi tanımlı kalsın; "hiç işlem yapmamak" getirisi 0, riski 0 bir seçenektir.

## 2026-12-06 · Reel getiri: enflasyon verisi FRED ve OECD'den, yayın tarihi yaklaşık, eksik veride hesap yok (G-118)

- **Kaynak:** ABD FRED'den (`CPIAUCSL`); Türkiye, Almanya ve Birleşik Krallık OECD'nin veri servisinden. İkisi de anahtar istemez. Veri depoda durur (`veri/makro/`), aylık iş akışı öneri açarak günceller; böylece bilgisayardaki program internete ayrıca çıkmaz ve sonuçlar tekrarlanabilir kalır.
- **Yayın tarihi yaklaşık:** kaynaklar bu çıktılarda yayın gününü vermez. `yayın = dönem + 45 gün` alındı (iki ülke için de gerçek takvimden geç, yani temkinli). Gerçek ilk açıklanan değerler (revizyon öncesi) saklanmıyor; reel getiri için etkisi küçük, nedensellik testlerinde (Faz 4) gerekirse kaynak değişir.
- **Hangi enflasyon:** ölçüm para biriminin enflasyonu. TRY sonuç → Türkiye TÜFE; USD varlık ya da USD bazında ölçüm → ABD TÜFE; EUR → Almanya TÜFE (euro bölgesi ortalaması değil: evrendeki EUR varlıklar DAX hisseleri, Yağız Almanya'da yaşıyor); GBP → Birleşik Krallık. Başka para biriminde reel getiri gösterilmez.
- **Eksik veride hesap yok:** seri testin sonunu kapsamıyorsa son değer ileri taşınmaz (bu, o günlerde enflasyonu sıfır saymak olur ve reel getiriyi olduğundan iyi gösterir). Sınır: son yayından 75 gün. Ekranda nedeni yazar.
- **Kaynak seçimi ölçülerek yapıldı** (GitHub makinesinden, 06.12): FRED'deki Türkiye serisi (`TURCPIALLMINMEI`) 2025-04'te, OECD'nin eski akışı (COICOP 1999) 2025-12'de bitiyor; yeni akış (COICOP 2018) aynı bazla 2026-10'a kadar geliyor. Bu yüzden Türkiye yeni akıştan alınır. İstekler kendini tanıtan ajan adıyla (`strateji-lab/1.0 (+depo adresi)`) ve `Accept: text/csv` başlığıyla gider: OECD Python'ın varsayılan ajan adına 403 veriyor, FRED başlıksız kısa ajan adını cevapsız bırakıyor.
- **Bilinen risk:** bir ülke eski akışta güncellenmeyi bırakırsa serisi eskir. O zaman reel getiri hesaplanmaz (not düşülür) ve aylık çalışmanın özetinde son dönem görünür; katalogdaki kod yeni akışa çevrilir.
- **Kapsam:** şimdilik sadece tek sembol testinde ve sadece toplam getiri için. Reel Sharpe gösterilmiyor: enflasyon aylık basamaklı geldiği için günlük reel oynaklık yanıltıcı olur. Ekrandaki Sharpe nominaldir ve nakit getirisi (faiz) düşülmez; yüksek faizli para birimlerinde (TRY) bu Sharpe'ı olduğundan yüksek gösterir. Çekirdekte karşılığı var (`equity_metrics(cash_returns=…)`, G-052); ekrana bağlamak ayrı görev.

## 2026-12-06 · Ekrandaki testlerde boştaki nakit faiz kazanır, Sharpe faize göre ölçülür (G-119 … G-122)

- **Sorun:** ekrandaki testlerde pozisyonda olmayan para getirisiz sayılıyor, Sharpe faiz düşülmeden ölçülüyordu. Faiz %40 iken bu iki yönden yanıltır: çoğu zaman nakitte duran strateji olduğundan kötü görünür (faizi alamaz), her stratejinin Sharpe'ı ise olduğundan iyi (faizin kendisi "getiri" sayılır).
- **Karar:** test varsayımlarına `cash` eklendi. Ekranın varsayılanı `"rate"` (faizli), API'nin varsayılanı `"none"` (eski sonuçlar ve betikler değişmesin). Tek sembol, toplu test (satırlar ve portföy), tarama ve geçmişe yazılan istatistik aynı kuralı kullanır.
- **Hangi faiz:** boştaki para varlığın para biriminin politika faizini kazanır (`veri/faiz/`; USD ölçümünde kurla dolara çevrilir). Sharpe ölçüm para biriminin faizine göre ölçülür (USD ölçümünde dolar faizi). Portföy özetinde para birimi sembollerin çoğunluğununkidir.
- **Sharpe tanımı değişmedi:** pay faizin üstündeki ortalama getiri, payda getirinin (fazla getirinin değil) standart sapması (`metrics.basic.sharpe`, G-052). Ajan tarama raporundaki günlük Sharpe'larda ve `daily_stats`'ta aynı paydayı kullandı; görev metni "fazla getirinin standart sapması" diyordu. Ajanın seçimi kabul edildi: çekirdekle tutarlı, hep nakitte duran sermayede sayısal gürültüye bölmüyor; faiz günden güne neredeyse sabit olduğu için iki payda arasındaki fark ihmal edilebilir.
- **Eksik faiz verisi sessizce 0 sayılmaz:** para biriminin dosyası yoksa ya da test daha erken başlıyorsa sonuçta not çıkar (GBP için dosya yok).
- **Bilinen sınırlar:** faiz dosyaları elle güncelleniyor (her faiz kararından sonra); politika faizi bir yatırımcının gerçekten aldığı getiriden biraz farklıdır (`veri/faiz/README.md`). Araştırma ajanının değerlendirmesi hâlâ faizsiz. Portföy özeti ertesi gün açılışını ve ödünç maliyetini zaten yaklaşık hesaplıyordu; nakit faizi bunlara eklenir.
- **Reel getiri** artık toplu testte (satırlar, portföy), taramada (en iyi ve al-tut) ve geçmiş kayıtlarında da var: nominal toplam getiri, dönemin başındaki ve sonundaki (o gün yayımlanmış) endeks değerleriyle arındırılır; tek sembol testindeki hesapla aynı sonucu verir.

## 2026-12-06 · Araştırma ekrandaki testlerle aynı varsayımlarla; faizli ve faizsiz karşılaştırma (G-123)

- **Sorun:** yapay zeka araştırması adayları kapanışta işlem ve faizsiz nakitle değerlendiriyordu; strateji paneli ise ertesi gün açılışı ve faizli nakitle. Aynı strateji iki sayfada farklı sonuç veriyordu.
- **Karar:** araştırma oturumu strateji panelindeki varsayımlarla başlar ve onları saklar. Hesap toplu testin portföy özetiyle ortaktır (`web/portfolio_measure.py`), böylece iki sayfa aynı sayıyı verir.
- **Karşılaştırma (Yağız'ın isteği):** her aday öteki nakit varsayımıyla da ölçülür (faizli ↔ faizsiz) ve tabloda asıl satırın altında gösterilir. Bu **ayrı deneme sayılmaz** (aynı strateji, başka ölçüm) ve kararı değiştirmez: "final testine hazır" oturumun kendi varsayımına göre verilir. Karşılaştırmanın deflated Sharpe'ı aynı deneme sayısıyla, kendi Sharpe'larının varyansıyla hesaplanır.
- **Eski oturumlar:** varsayımı kayıtlı olmayan oturumlar eski hesapla kalır (final testleri de); ekranda "eski hesap" yazar.
- **Bilinen sınır:** modele verilen istek metni varsayımları anlatmıyor; model faizli ortamda "nakde geçmenin" ödüllendirildiğini sonuçlardan öğrenir.

## 2026-12-06 · Faiz değişim noktaları hesaplanırken 4 ondalık hassasiyet seçildi.

- **Neden:** Politika faizleri genellikle 0.25 (25 baz puan) veya 0.10 adımlarla değişir; 4 ondalık (baz puanın yüzde biri) gürültüyü temizlemek için yeterli bir eşiktir.

## 2026-12-06 · Faz 3 öncesi turu: bugünkü durum, hazır stratejiler, kural kurucu, karşılaştırma (G-129 … G-131)

- **Bugünkü durum final dönemini de kullanır (G-130):** takip için son günün sinyali gerekir. Getiri ölçülmez (sadece girişten beri fiyat değişimi), deneme sayılmaz, geçmişe yazılmaz; böylece ayrılmış dönem strateji seçiminde kullanılmış olmaz. Sinyal günün kapanışına göredir; "bugün değişti" ertesi gün açılışta işlem demektir.
- **Hazır stratejiler ve kural kurucu kod üretir (G-129):** ayrı bir strateji türü yerine editöre Python kodu yazılır; test, toplu test, tarama, kaydetme ve geçmiş aynen çalışır. Şablonların yerleşik stratejilerle aynı sonucu verdiği testle sınanır. Kod tarayıcının metin ekleme komutuyla yazılır (Ctrl+Z eski kodu getirir).
- **Karşılaştırma ayrı API değil (G-131):** her strateji var olan toplu test yoluyla çalışır; deneme sayımı, geçmiş kaydı ve varsayımlar toplu testle aynı kalır. Strateji başına deflated Sharpe gösterilmez (toplu kayıtta günlük istatistik yok).
- **Web ekranında karşılığı olmayanlar listesi (2026-12-06 · G-107) kapandı:** karşılaştırma G-131, hazır stratejiler ve kural kurucu G-129, işlem seçenekleri G-111/G-122.

## 2026-12-06 · Tek kurma, tek kaldırma (Yağız'ın isteği)

- **İstek:** "1 tane kurma, 1 tane de silme olsun." Depo kökünde iki başlatıcı (`baslat.bat`, `baslat_web.bat`) ve bir `setup.sh` vardı; kurulum dosyası gibi görünüp karışıyordu.
- **Karar:** Windows'ta kök klasörde sadece `kur.bat` (kurma), `kaldir.bat` (kaldırma) ve kısayolun açtığı `baslat_web.bat` kalır. `baslat.bat` silindi (aynı işi yapıyordu; kurulu kısayollar `baslat_web.bat`'ı gösteriyor, o yüzden ona dokunulmadı). Kaldırıcının proje işareti `kur.bat` oldu. `setup.sh` → `araclar/gelistirme_kurulum.sh` (sadece GitHub, ajan ve Mac/Linux geliştirme ortamı; Windows kullanıcısı için değil).
- **Windows programı (exe)** ayrı bir kurulum değil: GitHub'da üretilir, kurulum gerektirmez, README'de yok.

## 2026-12-06: Kod paketi adı `vela`
Yağız programın adını Vela yaptı ve "hepsi, kod paketi de" dedi. Paket `src/vela`, ortam değişkenleri `VELA_*`. `src/stratlab` sadece eski başlatıcı için köprü (`python -m stratlab.web` → `vela.web`); yeni kod oraya eklenmez. Geçmiş kayıtlar (ILERLEME, BACKLOG_ARSIV, KARARLAR) eski adı korur. `HEDEF.md`'deki eski ad Yağız'ın onayıyla değişir.

## 2026-12-07 · Endeks üyeleri: beş yeni liste ve kaynakları

- **Karar:** BIST 100, MDAX, S&P 100, FTSE 100 ve Nikkei 225 üyeleri `semboller.csv`'ye eklendi ve günlük endeks kontrolüne bağlandı (Yağız, 07.12).
- **Kaynaklar:** her aday kaynak GitHub'ın sunucusundan denendi (geçici teşhis betiği). BIST 100: KAP + Mynet. FTSE 100: Wikipedia (en) + Hargreaves Lansdown. Nikkei 225: Nikkei bileşen sayfası + Nikkei ağırlık dosyası. **S&P 100 ve MDAX tek kaynaklı:** S&P 100 için denenen diğer kaynaklar (stockanalysis, slickcharts, iShares) ya 404 verdi ya da tam listeyi vermedi; MDAX için Wikipedia tablosunda sembol yok, İngilizce Wikipedia eski. Tek kaynak okunamazsa iş akışı kırmızı olur, dosya değişmez.
- **Wikipedia:** tarayıcı gibi görünen istek 429 alıyor; kendini otomatik istek olarak tanıtan başlıkla okunuyor (`headers_for`). Başlıkta depo ya da kişi adı yok.
- **Satır kuralları:** iki listede olan şirket tek satırdır (`NASDAQ100;SP100`); S&P 100'ün yeni satırları `group` = `nyse`, borsa NYSE. Londra `KOD.L` (peni cinsinden fiyat, para birimi `GBP` yazılır; getiri hesabı etkilenmez), Tokyo `NNNN.T`.
- **Hazır listelerin sırası:** API'de ilk dört liste (BIST30, DAX40, NASDAQ100, Emtia) yerinde kaldı, yeniler arkaya eklendi; G-083 kabul testi değişmedi. Sağ paneldeki sıra `lists.js`'tedir (BIST 30, BIST 100, DAX 40, MDAX …).
- **Bilinen eksik:** GBP ve JPY faiz dosyası yok (nakit getirisi bu hisselerde 0 sayılır, not düşülür).

## 2026-12-07 · Haberler → Ekonomik takvim

- **İstek (Yağız, 07.12):** ekonomik takvim "Haberler" başlığının alt sayfası olsun (sonra başka haberler de eklenecek); resmi tarihler ve geçmişte açıklananlar görünsün.
- **Ekran:** üst çubukta "Haberler" grubu (Strateji atölyesi gibi alt başlık şeridi; `pages.js` `GROUPS`). İlk alt sayfa "Ekonomik takvim": yaklaşan ve geçmiş olaylar, ülke ve tür süzgeci, saatler bilgisayarın saatiyle.
- **Kaynaklar sadece resmi:** toplantı tarihleri bankaların kendi sayfaları (Fed, ECB, BoE, BoJ, TCMB); veri tarihleri FRED (BLS takvimi; BLS sitesi GitHub'a 403 veriyor), Eurostat iCal, ONS bülten sayfaları. Karar sonrası faiz BIS `WS_CBPOL`; değerler FRED, ECB veri API'si (Eurostat HICP; eski `prc_hicp_manr` 2025'te bitti), ONS `D7G7`. Hepsi GitHub makinesinden denendi (geçici teşhis iş akışı, silindi).
- **Saklama:** `kayit/takvim` dalında tek `takvim.csv` (ileri test günlüğü gibi); ana dala veri önerisi açılmaz, program dosyayı indirir. Olay kodu sabit, `date`+`time_utc` açıklama anı; ilk yazılan `actual` değişmez (nedensellik aşaması "o gün ne biliniyordu"yu geleceğe bakmadan sorar). Geçmişe dönük ilk doldurmada istihdam, işsizlik ve Euro bölgesi enflasyonu bugünkü (revize) değerdir.
- **Eksikler (sonraki adım):** Türkiye ve Japonya TÜFE tarihleri (TÜİK ve Japonya istatistik sayfaları programla okunamadı), piyasa beklentisi (resmi kaynak yok), GBP/JPY dışında yeni ülke.

## 2026-12-07 · Piyasaya göre maliyet ve BIST açığa satış kısıtı (güvenilirlik denetimi)

- **Karar:** Test varsayımlarına iki seçenek: `costs` ("market": sembolün piyasasına göre komisyon + kayma [+ vergi], `engine/market_rules.py`; "fixed": kutudaki bps) ve `shorts` ("market": BIST hisselerinde kısa pozisyon 0; "allow": her yerde serbest). Ekranın varsayılanı ikisi de "market"; sunucunun varsayılanı eski davranış (eski istekler ve kayıtlar aynı sonucu verir).
- **Değerler (işlem başına, bps):** BIST hissesi 20 (komisyon 10 + kayma 10), ABD 5 (1 + 4), Xetra ve Tokyo 10 (5 + 5), Londra 35 (5 + 5 + alıştaki %0,5 damga vergisinin işlem başına payı 25), BIST endeksi 10, diğer endeks/emtia/tahvil 5, döviz 3, TL'li döviz 15, katalogda olmayan 10. Bireysel yatırımcı için ortalama; kesin değil.
- **Neden:** Yağız (07.12) gerçekçi maliyetin ve BIST açığa satış kısıtının her testte varsayılan olmasını onayladı. Tek tip 10 bps BIST'te maliyeti düşük, ABD'de yüksek gösteriyordu; BIST hisselerinde açığa satış bireysel yatırımcıya fiilen kapalı (kredili hesap ve ödünç gerekir; SPK 2020, 2023 ve 2025'te uzun süreli yasak koydu), test ise serbest sayıyordu.
- **Portföy:** `run_portfolio` maliyeti varlık başına sözlük olarak da alır; araştırmanın "iki kat maliyet" kontrolü her sembolün maliyetini ikiye katlar, raporda ortalama yazılır.

## 2026-12-07 · Endeks üyelik geçmişi (hayatta kalma yanılgısı)

- **Karar:** Günlük endeks kontrolü giriş ve çıkışları tarihiyle `veri/endeks_degisiklikleri.csv`'ye yazar. Endeksten çıkan şirketin satırı artık silinmez (etiketsiz kalır). Toplu testte endeks listesi seçilince eski üyeler de teste girer ve her sembol sadece üye olduğu günlerde pozisyon alır (`vela.data.membership`). Kayıt başlamadan önceki dönem için bugünkü üyeler kullanılır ve sonuçta not edilir.
- **Neden:** Yağız (07.12) onayladı. Bugünkü üyeleri geçmişe uygulamak sonucu yukarı saptırır. Ücretsiz kaynaklarda geçmiş üye listesi yok (bulut ortamı KAP, Wikipedia ve Yahoo'ya da çıkamıyor); bu yüzden kayıt bugünden başlar ve yanılgı zamanla azalır.
- **Sınır:** Yapay zeka araştırması ve tek sembol testi üyelik kuralını uygulamaz. Yeni bir listenin ilk doldurması giriş sayılmaz (üyelerin ne zamandan beri endekste olduğu bilinmiyor).

## 2026-12-07 · Tek testte deflated Sharpe

- **Karar:** Tek strateji testinin sonucu, Karşılaştır'daki hesapla (`history.comparison`) aynı deflated Sharpe'ı ve hesaba giren deneme sayısını da döndürür; notlarda 0,95 eşiğine göre yorumlanır. Geçmişte aynı dönemde iki kayıt yoksa hesaplanmaz.
- **Neden:** Yağız (07.12) aşırı uyum kontrolünü onayladı. Kayıt, deneme sayımı ve ayrılmış final dönemi zaten vardı; tek testte sadece deneme sayısı uyarısı görünüyordu, şans düzeltmesi görünmüyordu.

## 2026-12-07 · Piyasa rejimi: tek uzun ortalamaya dayanan basit kural

- **Kural:** kapanış 200 günlük ortalamanın üstünde ve ortalama 20 günde en az %1 yükselmişse yükseliş; altında ve en az %1 düşmüşse düşüş; diğer günler yatay. Rejim, yenisi art arda 5 gün sürünce değişir. Bir günün getirisi önceki kapanıştaki rejime yazılır.
- **Neden:** açıklanabilir ve geleceğe bakmaz; nedensellik aşamasında rejim bir koşul olarak kullanılabilir. Eşikler sabit, veriye göre ayarlanmadı (aşırı uyum olmasın).
- **Alternatifler:** gizli Markov modeli ya da kümeleme (açıklaması zor, geçmişe göre yeniden etiketler), ADX ile trend gücü (yön için ayrıca kural gerekir), oynaklık rejimi (ileride ayrı bir eksen olarak eklenebilir).

## 2026-12-08 · Temizlik turu 2: ne yapıldı, ne bilerek yapılmadı (Yağız'ın isteği)

- **Yapılanlar:** ortak atomik kayıt (`data/atomic.atomic_write_text`; Parquet deposu metin yazmadığı için kendi yolunda kalır), günlük veri belleği (`DAILY_MEMORY_MAX = 150`, sembol başına ~0,45 MB), denemelerin tek işlemde yazılması (`log_trials`; ya hepsi ya hiçbiri), test yalıtımı (`tests/helpers.temporary_paths`: programın okuduğu her dosya ayarı listede olmalı, `test_test_isolation.py` denetler), paralel testler.
- **Paralel testler sadece GitHub'da zorunlu:** `test.yml` `-n auto` ile çalışır. `python -m pytest` yerelde ve ajanda eskisi gibi tek süreçtir (ajan pytest çıktısını okuyor; biçimi değişmesin). Yerelde hız için `python -m pytest -n auto`. Kazanç makineye bağlı: GitHub'da %13 (4 dk 07 sn → 3 dk 35 sn), 4 çekirdekli geliştirme makinesinde 2 kat. Yeni kütüphane: `pytest-xdist` (sadece test).
- **Bilerek yapılmayanlar:**
  - `src/stratlab` köprüsü silinmedi: Yağız'ın bilgisayarındaki eski kaynak klasörünün (`Projeler\strateji-lab`, #216 sürümü) başlatıcısı hâlâ `python -m stratlab.web` çalıştırıyor.
  - `web/app.py`'deki `create_app` (çok uzun) bölünmedi: davranışı değiştirmeyen büyük bir taşıma, aynı dosyaya dokunan paralel işlerle çakışır; kazancı kullanıcıya görünmez. Yeni yollar zaten kendi modülünde (`register_*_routes`).
  - Ekrana bağlanmamış ama `HEDEF.md`'de planlı fonksiyonlar (G-109'daki liste) yerinde.
  - Hızlı açılış (exe her açılışta 211 MB'ı geçici klasöre açıyor; açılış ~24 sn) Yağız'ın kararıyla şimdilik ertelendi.
- **Ölçüm (Yağız'ın bilgisayarı, kurulu Vela.exe):** mumlar 0,05 sn, kod çalıştırma (alt süreç) 0,77 sn, BIST30 taraması 0,65 sn. Strateji testinde sürenin çoğu alt sürecin açılması; hazır bekleyen yedek süreç fikri ayrı iş.

## 2026-12-08 · Semboller aynı anda indirilir (optimizasyon)

- **Karar:** Çok sembollü isteklerde eskimiş (6 saatten eski ya da depoda olmayan) günlük veriler önce aynı anda indirilir (`PREFETCH_WORKERS = 6`), sonra eskisi gibi sembol sembol depodan okunur. Hesaplar ve sonuçlar değişmez.
- **Neden 6:** Yahoo'yu sıkıştırmadan bekleme süresini ~5'te 1'e indirir; yfinance'in kendi çoklu indirmesi de iş parçacığı kullanır.
- **Hata:** ön indirmede hata veren sembolün hatası 60 sn boyunca bir kez hatırlanır; aynı isteğin döngüsü onu ikinci kez indirmeye çalışmaz. Sonraki istek yeniden dener.
- **Sembol dosyası:** (yol, değişme zamanı, boyut) anahtarıyla bellekte; dosya değişince yeniden okunur, çağıran hep kopya alır.

## 2026-12-08 · BIST finansal tabloları İş Yatırım'dan

- Yahoo'da BIST tabloları eksik ve eski (THYAO'da son kayıt 2022). İş Yatırım'ın mali tablo verisi anahtarsız, KAP'a gönderilen tabloların aynısı ve güncel (2026 9 ay dahil). `.IS` hisselerinde önce İş Yatırım, okunamazsa Yahoo.
- Hisse başı kâr İş Yatırım'da yuvarlanmış (0) geliyor: net kâr / ödenmiş sermaye ile hesaplanır (BIST'te pay başı nominal 1 TL). FAVÖK = brüt kâr − pazarlama − genel yönetim − Ar-Ge + amortisman.
- Grup seçimi: en yeni yılı dolu grup (AKGRT'de konsolide tablo 2023'te kalmış).

## 2026-12-07 · Kağıt işlem kaydı (Faz 6: kendi stratejilerin)

- **İstek (Yağız, 07.12):** sinyaller canlı kaydedilsin ve aynı dönemin backtestiyle karşılaştırılsın; gerçek paradan önce 1–3 ay izlenecek.
- **Karar:** İleri test sayfasının üstünde "Kağıt işlem" bölümü (`forward/paper.py`, `web/paper_api.py`, `js/paper.js`). Kayıtlı bir strateji bir sembolde ya da listede (en çok 100 sembol) takibe alınır; kod o andaki haliyle kopyalanır (dosya sonradan değişse de takip aynı kodla sürer, ekranda not). Kayıt bu bilgisayarda (`veri/kagit/`, .gitignore'da); program açıkken açılışta ve saatte bir kontrol edilir.
- **Kesinleşmiş gün:** bir gün ancak piyasanın kapanışından 30 dakika sonra yazılır (borsa başına saat dilimi ve kapanış saati `MARKET_CLOSE`); gün içindeki yarım Yahoo mumu kaydedilmez. Takipten önce kapanmış gün yazılmaz. Her günün sinyali veri o günde kesilerek hesaplanır. Uygulama kapalıyken kaçan günler sonradan yazılır ama kapanıştan 24 saatten fazla sonra yazılan satır "geç" işaretlenir.
- **Hesap:** işlem o günün kapanışından (programın varsayılanı); maliyet piyasa profilinden, BIST hisselerinde kısa pozisyon yok (backtestle aynı kurallar). Karşılaştırma: aynı kod bugünkü veriyle çalıştırılır, aynı günlerde pozisyon ve getiri karşılaştırılır; "uyuşmayan gün" geleceğe bakan kodu ya da sonradan düzeltilen veriyi gösterir.
- **Neden GitHub değil:** kayıtlı stratejiler kullanıcının bilgisayarında; GitHub günlüğü (beş sabit strateji) olduğu gibi kalır. Bilgisayar kapalı kalırsa "geç" işareti bunu dürüstçe gösterir.
- **Sınır:** risk ayarları (zarar kes, boyut) ve açılış fiyatıyla işlem kağıt kayda uygulanmaz.

## 2026-12-08 – Gemini ajanı beklemede (Yağız kararı)

- **Karar:** `ajan.yml` sadece elle (Actions → Ajan → Run workflow) başlar; saatlik çalışma ve "öneri birleşince sıradaki görev" tetiklemesi kaldırıldı.
- **Neden:** Ajanın son birleşen önerisi 06.12 (#215); sonraki iki önerisi (#226, #235) kapatıldı, 08.12'deki denemeler Google 503 hatasıyla düştü. 07.12'den beri birleşen bütün işler Claude'dan geldi; ajan saatte bir boşa çalışıyordu.
- **Geri açmak:** `ajan.yml`'deki `on:` açıklamasında yazan iki tetikleyici geri eklenir ve `tests/test_is_akislari.py::test_agent_is_paused_and_only_starts_by_hand` güncellenir. Kota tablosu (ajan-kota) ve model yoklama değişmedi.

## 2026-12-08 – KARARLAR.md kısaltılmış okunur (Yağız onayı)

- **Karar:** `AGENTS.md` 1. adım: son 15 karar tam metin, eskilerin sadece `## ` başlıkları; işle ilgili eski karar gerekirse tamamı açılır.
- **Neden:** dosya 121 karar, 108 KB (~30 bin token) ve her çalışmanın başında baştan sona okunuyordu. Gemini ajanı zaten son 12 kararla çalışıyordu (`ajan.py` `CONTEXT_DECISIONS`).

## 2026-12-08 · Gece veri hazırlama: GitHub'da, veri gizli depoda (Yağız'ın kararı)

- **Nerede:** GitHub Actions (Yağız seçti; bilgisayarın açık olması gerekmez). Hafta içi 22:37 UTC.
- **Veri gizli:** bu depo herkese açık; sürüm eki herkesçe indirilebilir ve Yahoo verisini açıkça dağıtmak kullanım
  şartlarıyla çelişebilir. Bu yüzden iş akışı ve veri gizli `yagiz-demir1/vela-veri` deposunda; kod (`data/nightly.py`)
  burada. Gizli depoda Actions ayda 2000 dk ücretsiz; bir gece ~5 dk.
- **Saklama:** depoya işlenmez, `gece-veri` sürüm ekinde tek `fiyatlar.parquet` (uzun tablo, ~100 MB) her gece üzerine
  yazılır; depo şişmez. Haber arşivi (sadece sona eklenen) aynı gizli depoda olacak.
- **Düzeltilmiş fiyatlar:** son günlerle önceki 10 gün de indirilir; ortak günlerde kapanış %0,01'den fazla değişmişse
  (küçük temettü dahil) ya da ortak gün yoksa sembol baştan indirilir. Saklanan son gün karşılaştırılmaz (vadeliler gece
  de işlem görür). Tam indirme saklanandan bir yıldan fazla kısa dönerse eski geçmiş korunur.
- **Hata:** indirilemeyen sembolün eski satırları kalır; indirilemeyen pay %10'u aşarsa iş akışı kırmızı olur. Kaynakta
  yeni gün yoksa (işlem durmuş) "degismedi" sayılır, hata değil; eskilik `ozet.json`'daki `stale` ile görünür.
  Sembol listesi boşsa dosyalara dokunulmaz; önceki gecenin dosyası indirilemezse yükleme yapılmaz.

## 2026-12-08 · Hizalanmış veri tablosu: doldurmasız kapanış, yayın günü, iş günü satırları

- **Satırlar** pazartesi–cuma; her piyasanın tatili ayrı olduğu için ortak takvim iş günüdür.
- **Kapanışlar doldurulmaz:** işlem olmayan gün boş kalır (hangi günün gerçek işlem günü olduğu kaybolmasın).
  Doldurma okuyanda (`asof_close`, en çok 5 iş günü); getiri sadece işlem günleri arasında (`returns`), tatil sıfır
  getiri sayılmaz.
- **Dış seriler yayın gününe göre** (`external`, G-135): enflasyon açıklandığı günden itibaren bilinir. Takvim olayı
  açıklandığı ilk iş günü 1.
- **Saat farkı:** D satırı D günü sonunda (UTC) bilinenlerdir; ABD aynı gün BIST'ten sonra kapanır, ABD → BIST
  ilişkisinde en az bir gün gecikme kullanılmalı (modül notunda yazıyor).
- **Bilinen sınırlar:** kapanışlar düzeltilmiş olduğu için fiyat **düzeyi** sonradan değişir (bölünme); düzey kuralları
  ("10 TL altı") bu tabloyla sınanmaz, getiri ve oran kuralları güvenli. Enflasyonun ilk açıklanan değeri saklanmaz.
- **Eksik kurulum kırmızıdır:** takvim inmezse ya da bütün faiz/enflasyon sütunları boşsa tablo yazılır ama iş akışı kırmızı olur;
  tablo kurulamazsa eski tablo silinir (fiyatlarla uyuşmayan tablo kalmasın).
- G-135 Gemini'nin göreviydi; ajan beklemede olduğu ve tablo buna dayandığı için Claude yaptı (kabul testi aynen).

## 2026-12-08 · Çoklu zaman dilimi: hafta bitmeden haftalık değer kullanılmaz (G-139)

- **Karar:** Haftalık (aylık) değer, hafta takvimde bittikten (pazar) sonraki ilk günden itibaren kullanılır; bitmemiş haftanın "gelişen" değeri grafikte de stratejide de yok. Hesap tek yerde (`vela.indicators.timeframe`); grafik (`source_timeframe`), strateji kodu (`g.haftalik`, `f.aylik`) ve kural kurucu (`timeframe`) bunu kullanır.
- **Neden:** Böylece veri hangi günde kesilirse kesilsin sonuç aynı çıkar (geleceğe bakma denetimi geçer; kağıt işlem kaydı backtestle uyuşur). Gelişen değer TradingView'daki gibi daha güncel görünür ama backtestte cuma kapanışını hafta içine sızdırır.
- **Bedeli:** cuma kapanışıyla oluşan haftalık değer pazartesi kullanılabilir (bir iş günü gecikme). Haftalık grafikte "haftalık" kaynak yok sayılır (grafikten büyük olmayan kaynak).
- **Veri zaten haftalıksa:** "haftalık" değer mumun kendisidir (gecikme yok). Haftalık mumlardan aylık değer kurulmaz (ay sınırını aşan hafta yanlış aya düşer): strateji kodunda açık hata; grafikte haftalık grafiğin aylık göstergesi günlük veriden hesaplanıp haftanın son işlem gününe okunur.
- **Parametreler:** kural kurucuda haftalık parçanın parametresi ayrı adla yazılır (`haftalik_sma_window`), tarama günlük ve haftalık uzunluğu ayrı değiştirebilsin.

## 2026-12-08 · Parametre sağlamlık haritası: komşuların koruma oranı (G-138)

- **Karar:** Skor = en iyi ayarın komşularının (her parametrede ızgarada en çok bir adım) en iyinin Sharpe'ını koruma oranının ortalaması × 100; oran 0–1'e kırpılır, hata veren komşu 0. ≥70 "sağlam", ≥40 "orta", altı "kırılgan"; en iyi Sharpe ≤ 0 ise 0. "Sağlam bölge" = kendisi ve komşularının ortalama Sharpe'ı en yüksek iç kombinasyon (kenardakilerin öte tarafı denenmedi). Isı haritasında diğer parametreler en iyinin değerinde.
- **Neden:** Aşırı uyumun en açık belirtisi sivri tepe; oran açıklanabilir ve stratejinin Sharpe ölçeğinden bağımsız. Deflated Sharpe "çok denemede şans mı?" sorusunu, bu skor "ayar kırılgan mı?" sorusunu cevaplar; ikisi birlikte gösterilir. Eşikler sabit, veriye göre ayarlanmadı. Hesap saf Python (`validation/robustness.py`), web'e taşınırken aynen kullanılır.
- **Alternatifler:** komşuların Sharpe standart sapması (ölçeğe bağlı, yorumu zor), parametreye gürültü ekleyip yeniden test (ek deneme sayısı ve süre), sadece en kötü komşu (tek kötü noktaya aşırı duyarlı).

## 2026-12-08 · Monte Carlo: işlem blokları, sabit tohum, 10 işlem alt sınırı (G-137)

- **Karar:** Monte Carlo günlük getirileri değil işlem bloklarını karıştırır (işlemin başladığı günden sonraki işleme kadar, nakit günleri dahil; blok içinde gün gün yol korunur). İki yöntem: sıra karıştırma (düşüş dağılımı; karıştırmaların ≥%90'ında düşüş daha derinse "şanslı sıra") ve yerine koyarak yeniden örnekleme (getiri dağılımı, zarar olasılığı). 1000 deneme, sabit tohum; 10'dan az işlemde hesaplanmaz. Maliyet, nakit faizi ve risk kuralları sermaye eğrisinden gelir.
- **Neden:** Soru "sonuç işlemlerin sırasına/şansına mı dayanıyor"; günlük getirileri karıştırmak işlemleri parçalar ve trend stratejilerinin yapısını bozar. Sabit tohum "her çalıştırmada aynı sonuç" ilkesi için. Eşik %90 ve 10 işlem ayarlanmadı, açıklanabilir sabitler.
- **Bilinen sınır:** bir işlemin giriş maliyeti önceki bloğun son gününe düşer (toplam değişmez). Bloklar birbirinden bağımsız varsayılır (rejim bağımlılığı yok sayılır).

## 2026-12-08 · Haber başlığı arşivi: sadece resmi kaynak, sadece başlık

- **Neden şimdi:** ücretsiz kaynaklar geçmiş başlıkları vermez; arşiv ancak bugünden itibaren birikir.
- **Kaynaklar:** TCMB (basın duyuruları, PPK), Fed, ECB, BoE, BoJ, EIA (enerji). Hepsi kurumların kendi RSS/Atom akışı.
  Uygulama ileride topluluğa açılacak (Yağız, 08.12): haber sitelerinin içeriği dağıtılmaz; sadece başlık, bağlantı,
  zaman saklanır, metin saklanmaz. Şirket duyuruları (KAP) programla sorgulamayı engellediği için yok.
- **Sadece eklenir:** satır ilk görüldüğü gibi kalır; `first_seen_utc` "o gün biliniyor muydu" için esas (TCMB
  akışında yayın zamanı yok).
- **Sıklık:** üç saatte bir, gizli depoda ayda ~240 dk (gece işiyle birlikte ~300 dk / 2000).

## 2026-12-08 · Nedensellik adımı: koşullu olasılık, dairesel kaydırmalı p-değeri

- **Ölçü:** P(Y | X) ve taban oran P(Y). Getiri regresyonu yerine olasılık, çünkü Yağız zincirde her adımın ve bütün zincirin olasılığını istiyor; olasılıklar zincirde çarpılıp doğrudan gözlemle karşılaştırılabilir.
- **Olay eşiği:** önceki 252 işlem gününün uç dilimi (varsayılan %10), o gün hariç. Sabit eşik (ör. −%2) farklı oynaklıktaki semboller ve dönemler için aynı anlama gelmez; kayan dilim geleceğe bakmaz.
- **p-değeri:** olay dizisi zamanda dairesel kaydırılır (1000 kez, sabit tohum). Olayların kümelenmesi ve sonucun kendi gidişi korunur; rastgele karıştırma kümelenmeyi bozup p'yi olduğundan küçük gösterirdi. Yapay bağsız veride %5 eşiğinde yanlış alarm oranı 60 denemede %3.
- **Örtüşme:** b günlük pencerede bir olaydan sonraki b gün içindeki olaylar atlanır; aksi halde aynı hareket birkaç kez sayılır ve n şişer.
- **Bilinen sınır:** düzeltilmiş kapanışlar yüzünden fiyat düzeyi olayı reddedilir. Öngörü gücü nedensellik değildir; ortak bir üçüncü neden (ör. küresel risk iştahı) için endeksten arındırma tek kontroldür.

## 2026-12-08 · Nedensellik zinciri: üç okuma ve "şüpheli" kuralı (G-141)

- **Karar:** Zincir tek sayıyla değil üç okumayla verilir. (1) Adım adım: 2. adımdan itibaren olay, önceki düğümün **koşulsuz** hareketidir (A'dan bağımsız, bütün günlerde), böylece n büyük kalır. (2) Çarpım: adım olasılıklarının çarpımı, "her adım sadece bir öncekine bağlı" (Markov) varsayımıyla. (3) Doğrudan: A olduktan sonra ara düğümler gerçekten beklenen yönde gittiğinde son düğümün olasılığı ve bütün yolun olasılığı; her aşamada yolda kalan olay sayısı gösterilir.
- **Neden:** Çarpım, ara düğümün "herhangi bir düşüşü" ile "A'dan sonraki büyük düşüşü"nü aynı sayar; A'nın son düğüme ara düğümden geçmeyen bir yolu varsa (ortak neden ya da doğrudan etki) doğrudan okuma çarpımdan yüksek çıkar. İkisinin farkı tam olarak "ara düğüm gerçekten aracı mı" sorusunun cevabıdır. Doğrudan okuma tek başına da yetmez: adım arttıkça n hızla düşer (gerçek veride 3 adımda 331 → 81).
- **Şüpheli:** doğrudan okumanın %95 Wilson aralığı ile çarpımın kaba aralığı (adım aralıklarının alt ve üst uçlarının çarpımı) hiç örtüşmüyorsa, ya da bir okuma n < 30 ise. Çarpım aralığı yaklaşıktır (adımlar bağımsız sayılır); kural kaba bir eleme, kesin bir test değil. Eşik veriye göre ayarlanmadı.
- **Seyreltme:** doğrudan yolda olaylar bütün yolun uzunluğuyla (b'lerin toplamı) seyreltilir; adım okumalarında kendi penceresiyle. Bu yüzden doğrudan okumanın n'i ilk adımınkinden küçüktür. Huni (yolda kalan sayılar) aynı olay kümesinde sayılır: yolun bir penceresi ölçülemeyen (tatil) günler baştan düşer; ilk sayı n, son sayı isabettir.
- **Dış seri düğüm:** kapanışta oran, faiz/enflasyon/reel seride fark ölçülür (`step.outcome` tam sütun adı kabul eder).
- **Sınır:** p-değerleri çoklu deneme düzeltmesinden geçmedi (3. parça); öngörü gücü nedensellik değildir, sonuç notunda yazar.

## 2026-12-08 · Nedensellik: bulma 2000–2017, doğrulama 2018–, FDR bütün denemeler üzerinde (G-142)

- **Karar:** Zincir hükmü iki aşamalı. Bulma döneminde (2000–2017 olayları) doğrudan yol okumasının p-değeri, kayıttaki **bütün** nedensellik denemeleriyle birlikte Benjamini-Hochberg'den (q = 0,05) geçmeli; sonra aynı tarif, değiştirilmeden, doğrulama döneminde (2018–bugün) aynı yönde p < 0,05 vermeli. İkisi de tutarsa "destekleniyor"; bir dönemde n < 30 ise "belirsiz"; yol yazıldığı yönün tersine (beklenenden az) gerçekleşiyorsa "ters"; aksi hâlde "desteklenmiyor". Okumalar tutarsızsa (G-141 "şüpheli") hüküm değişmez ama nedende yazar ve kayda girer.
- **Neden sabit tarih:** Strateji testlerindeki kayan "son 2 yıl" ayrılmış dönemi burada yetersiz: nadir olaylarda (yılda ~25) 2 yıl 50 olay eder, n < 30 sınırına takılır. 2018 sınırı iki dönemde de yüzlerce olay bırakır (gerçek tabloda ~160–250 / dönem). Doğrulama dönemi tek kullanımlıktır: tutmayan tarif değiştirilip yeniden denenirse yeni deneme olarak kayda girer; bu yüzden kayıt sadece eklenir ve her okuma/ekleme öncesi dosya yeniden okunur (iki yerden yazılsa da numaralar çakışmaz, FDR ailesi eksik kalmaz).
- **Neden FDR (Benjamini-Hochberg):** Bonferroni'den daha az tutucu, aramada yüzlerce deneme olacak; yanlış keşif oranı "bulduklarımızın kaçı şans" sorusuna doğrudan cevap verir. Aile = kayıttaki bütün denemeler (hipotez, arama, Gemini birlikte); yeni deneme geldikçe eskilerin düzeltilmiş değeri değişir, `fdr_table` güncel hâlini verir.
- **Dönem olayları kırpar, veriyi değil:** eşik penceresi (252 gün) ve dönem sonundaki sonuç pencereleri bütün tablodan okunur; böylece 2018 başındaki olaylar 2017 eşiğiyle ölçülür ve 2017 sonundaki olayların sonucu kaybolmaz.
- **Bilinen sınır:** FDR tek bir p-değeri (doğrudan yol) üzerinden; adım adım okumalar ve çarpım bilgi amaçlı. Gemini önerileri için ayrıca ileriye dönük test şart (model geçmişi biliyor).

## 2026-12-08 · Sektör serileri eşit ağırlıklı; arama dar ve her taranan aday deneme (G-143)

- **Sektör serisi:** aynı borsadaki aynı sektör hisselerinin eşit ağırlıklı günlük getirisi (o gün fiyatı olan üyeler). Piyasa değeri ağırlığı yok: tablo piyasa değeri tutmuyor ve eşit ağırlık küçük sektörlerde tek hissenin baskınlığını önler. En az 2 üye (aramada 3). Bugünkü üyelik geçmişe uygulanır (bilinen hayatta kalma yanlılığı).
- **Arama sadece sektörde:** hisse sütunları aramaya girmez (Yağız: hisse düzeyi sadece açık soruda). Işın araması: her adımda sektör × yön × gecikme adayları hızlı p ile sıralanır, en iyi `beam` (3) alınır, `depth` (2) adım. Aynı sektör yolda iki kez kullanılmaz.
- **Taranan her aday deneme:** tarama p-değerleri tek bir arama satırında (`screened_p`) kayda yazılır ve FDR ailesine girer (n < 30 olan aday sayılır ama p'si yok: küçük n'de p yanıltıcı). Kayıt verilmeyen aramada bile aile aynı kurulur (geçici kayıt). Sonuç: 1444 adaylık bir aramada p = 0,001'lik zincir bile düzeltmeden geçemez. Bu bilerek böyle: arama bir eleme aracıdır, hükmü hipotez gibi az denemeyle ve ileriye dönük testle alınır. Aramayı geniş tutmak sonucu daha "iyi" göstermez, sadece aileyi büyütür.
- **FDR'ye giren p:** normal yaklaşımı (`p_analytic`), çünkü kaydırma testi 1/1001'den küçük p veremez ve büyük ailede rank-1 eşiği (0,05/1445 ≈ 3·10⁻⁵) hiç geçilemezdi. Kaydırma p'si (kümelenme kontrolü) ayrıca < 0,05 olmalı; ikisi de raporda.
- **Piyasa arındırma:** aramada sektör kendi borsa endeksinden arındırılabilir (`market_by_exchange`: BIST→XU100, XETRA→DAX, NASDAQ→NDX, NYSE→S&P 500, LSE→FTSE, TSE→Nikkei); varsayılan yok, çağıran verir.

## 2026-12-08 · Gemini zincir önerisi: model önerir, motor karar verir; asıl sınav ileri kayıt (G-144)

- **Sadece mevcut Gemini istemcisi** (`GeminiProposer.ask`); Claude API yok (Yağız'ın seçimi).
- **Her geçerli öneri bir deneme:** `trials.evaluate(source="gemini")` ile kayda ve FDR ailesine girer. Geçersiz (bilinmeyen sütun, hisse, adım sayısı, gecikme) ya da kayıtta zaten olan zincir ölçülmez ve deneme sayılmaz; aynı tarifi tekrar ölçmek aynı veriye ikinci kez bakmaktır.
- **Bulaşma:** model 2000–bugün piyasasını eğitiminden biliyor olabilir; geçmişte "doğrulanan" zincir ezber olabilir. Bu yüzden sonuç `contaminated` işaretlenir ve zincir ileri test kaydına girer (kayıttan sonraki ilk iş gününden itibaren olaylar). Gemini zincirinde güvenilir hüküm ileri kayıttan gelir.
- **Modele sadece bulma dönemi sonucu gösterilir** (p, n). Doğrulama sonucu gösterilseydi model ona göre tarif değiştirir, doğrulama dönemi tek kullanımlık olmaktan çıkardı.
- **Hisse sütunu istemde yok** (sektör düzeyi varsayılan); `allow_stocks=True` sadece kullanıcının açık sorusu için.

## 2026-12-08 · Sert hareket açıklaması: "aynı anda olan" ve taban oranıyla birlikte (G-145)

- **Sert hareket:** kendi son 252 iş gününün en uç %2'si (iki yön), eşik sadece geçmişten. Sabit yüzde (ör. %3) yerine kendi dağılımı: sakin ve oynak seriler aynı ölçüyle karşılaştırılır.
- **Bilinen neden sadece ilgili olanlar:** BIST için TR/TCMB ve ABD/Fed olayları, TRY ve USD faizi; Avrupa için EA/ECB; Londra BoE/UK; Tokyo BoJ/JP; döviz çiftinde iki para biriminin olayları; bilinmeyen borsada (emtia) sadece ABD/Fed. Takvimde saat olmadığı için aynı gün ve önceki işlem günü birlikte bakılır. Hepsini saymak her güne bir neden bulurdu. Sürücüler (petrol, USD/TRY, ABD 10 yıllık, dolar endeksi) de aynı %2 uçta, aynı gün ya da önceki gün.
- **Taban oran zorunlu:** sıradan günlerin ne kadarında da "bilinen neden" var (`base_known`) her sonuçta döner. Gerçek tabloda XU100 2010–: sert günlerde %54, sıradan günlerde %32 (S&P 500: %61 / %30). Fark var ama etiket kesin açıklama değildir.
- **Haber:** adaylar önceki kapanış → o günün kapanışı (borsa saatiyle) arasında yayımlanan resmi başlıklar. Model sadece adaylardan numarayla gösterebilir; listede olmayan numara atılır. Başlık metinleri istemde "veri, talimat değil" diye işaretlenir. Arşiv 08.12'de başladı; öncesi "haber arşivi yok".
- **Sosyal medya:** kaynak yok; her zaman "veri yok" (uydurma etiket verilmez).
- **İlişki değişti mi:** iki oran testi (önce/sonra doğrudan yol olasılığı); tarih veriye bakılarak seçildiyse p iyimserdir (notta yazıyor).

## 2026-12-08 · Nedensellik sekmesi: tablo bu bilgisayarda kurulur (G-146)

- Uygulama hizalanmış tabloyu kendisi kurar (bütün semboller depodan, eskiyse indirilir; ilk sefer birkaç dakika). Gizli `vela-veri` deposundan indirmek token ister ve uygulama topluluğa açılınca çalışmaz; kendi kurulumu her kullanıcıda çalışır.
- Haber başlıkları uygulamada ayrı bir yerel arşivde (`veri/nedensellik/haberler.csv`); "Başlıkları güncelle" ile resmi akışlardan eklenir. Gizli depodaki arşiv uygulamaya gelmez.
- Hisse sütunu sadece kullanıcının kendi zincirinde ("Hisseleri de göster"); arama ve Gemini önerisi sektör düzeyinde kalır.

## 2026-12-09 · FDR'ye giren p-değeri kümelenmeyi sayar (G-147)

- **Sorun:** `p_analytic` (normal yaklaşımı) olayları bağımsız sayıyordu. Olaylar kümelendiğinde (aynı haftaya düşen uç günler) ve sonuç kalıcı olduğunda (faiz, enflasyon: aylarca aynı yön) yakın olaylar aynı sonucu paylaşır, etkin örnek sayısı küçülür. Bağ olmayan yapay veride p < 0,05 oranı %15–35 çıktı; FDR ailesi bu p'yi kullandığı için düzeltme koruma sağlamıyordu (kaydırma testi doğruydu: %3–5).
- **Çözüm:** varyans `design_effect` ile büyütülür: D = 1 + 2/n · Σ ρ(olaylar arası gün farkı); ρ sonuç serisinin öz ilişkisi (Bartlett ağırlıklı, 252 güne kadar), D en az 1. Sıfır hipotezi kaydırma testininkiyle aynı (olay günleri sabit, sonuç serisi bağımsız ama kendi içinde ilişkili). Hızlı kalır, çözünürlüğü sınırsız kalır.
- **Sonuç:** aynı yapay veride yanlış alarm %1–2,5 (biraz temkinli); bağımsız sonuçta D ≈ 1, güç kaybı yok. Gerçek tabloda D fiyat adımlarında 1,0–1,5, faiz/enflasyon düğümlerinde 1,4–2,5.
- **Eski kayıt:** daha önce kaydedilmiş denemelerin `p_discovery` değeri eski yöntemle; FDR tablosu kayıttaki değeri kullanır. Kayıt 08.12'de başladığı için yeniden ölçülmedi.

## 2026-12-09 · ABD şirket bildirimleri: SEC EDGAR, ayrı ve seyrek (G-152)

- **Kaynak:** SEC'in ücretsiz resmi JSON arayüzü (şirket başına `submissions`). Formlar 8-K (madde numaralarından kısa Türkçe başlık), 10-Q, 10-K, 6-K, 20-F, 40-F. Metin indirilmez (topluluğa açılacak üründe başkasının içeriği dağıtılmaz).
- **SEC kuralları:** istekte ad ve iletişim e-postası (`VELA_SEC_KULLANICI`; koda yazılmaz, vela-veri'de gizli değişken) ve saniyede en çok 10 istek (burada 5).
- **Zaman:** `acceptanceDateTime` sonunda "Z" olsa da New York saatidir; New York sayılır. Yanılırsak zaman ileri kayar, geriye değil: başlık kapanıştan önce yayımlanmış gibi görünmez.
- **Seyrek ve ayrı:** ~170 şirket = ~170 istek. Saatlik arşive girmez (varsayılan değil), 4 saatte bir ayrı iş akışıyla çalışır; uygulamadaki "Başlıkları güncelle" de çağırmaz.
- **İlgi:** şirket bildirimi sadece kendi hissesinin sert hareketine aday olur; yoksa her endeks hareketine yüzlerce aday düşerdi.

## 2026-12-10 · Ters giden vakada sebep: karşılaştırma tutan vakalarla (G-156)

- **Karar:** Bir etkenin "sebep olabilir" sayılması için, o adımda kopan vakalarda görülme oranı, yolun tuttuğu vakaların aynı adımdaki penceresinde görülme oranından belirgin yüksek olmalı (tek yönlü Fisher kesin testi, adım × etken sayısıyla Bonferroni). Ters vaka ya da tutan vaka 10'dan azsa "yetersiz".
- **Neden:** Bütün günlerin oranıyla karşılaştırmak zincirin kendi olayıyla birlikte gelen etkenleri (ör. olay günü uç hareket) sebep sanardı. Tutan vakaların oranını kesin taban sayan binom testi yapay veride %10 yanlış alarm verdi; Fisher iki grubun gürültüsünü de sayar (%5). Adımlar ayrı test edilir: bir düğümü bozan etken öteki adımın vakalarıyla seyrelmesin.
- **Sınır:** Aynı anda olmak neden olmak değildir; model sadece arşivdeki başlıklardan seçer, motorun hükmünü değiştirmez.

## 2026-12-10 · KAP: çalışma başına tek istek (G-157)

- **Karar:** KAP bir çalışmada tek istekle okunur (son iki günün bütün şirket bildirimleri, sonra izlenen hisselere süzülür); şirket başına istek yok. 4 saatte bir, SEC ile aynı iş akışında. 429 ya da hata tekrar denenmez; sonraki çalışma aynı günleri yine kapsar.
- **Neden:** KAP sık sorguyu engelliyor (Yağız). Şirket başına sorgu ~250 istek olurdu. Arşiv tekrarı attığı için iki günlük pencere kaçırılan çalışmayı kapatır.
- **Sınır:** Başlıkta KAP'ın tek satırlık özeti kısaltılmış durur; bildirim metni ve ekleri indirilmez (topluluk açılışı: sadece başlık).

## 2026-12-10 · İngiltere bildirimleri: FCA NSM, bağlantısız (G-158)

- **Karar:** NSM'den başlık ve zaman alınır; bağlantı her satırda FCA ana sayfası. Arşivde satırlar NSM bildirim numarasıyla ayrılır (`key`). Şirket eşlemesi ad sadeleştirmesiyle birebir.
- **Neden:** FCA NSM kullanım şartları ana sayfa dışına bağlantıyı yasaklıyor (Yağız kartta "genel bağlantıyla yap" seçti). NSM satırlarında sembol yok; LEI eşlemesi ayrı bir kaynak isterdi.
- **Sınır:** Uç nokta belgesiz (arama sayfası kullanıyor); biçimi değişirse okuma hata verir ve özet "okunamadı" gösterir. Ad eşleşmeyen hisseler (ör. "Autotrader" / "Auto Trader") kaçar; aynı adlı yan şirket ya da borç ihraççısının bildirimi hisseye yazılabilir ("Final Terms" atlanır). Sayfa sınırı (3 × 500) dolarsa en eski kısım okunmaz.

## 2026-12-10 · vela-veri işleri herkese açık depodaki tetikleyiciyle başlar (G-153)

- **Sorun:** gizli vela-veri'deki zamanlanmış işler GitHub'da sık atlanıyor; 09.12 07:06 → 10.12 01:30 arası hiçbiri başlamadı (iş akışları "aktif", elle başlatınca çalışıyor). Herkese açık vela'nın zamanlanmış işleri de gecikiyor ama başlıyor.
- **Seçilen yol:** vela'da 10 dakikada bir çalışan küçük betik, her vela-veri işinin son başlangıcına bakar ve vadesi gelmişi `workflow_dispatch` ile başlatır. Kaçan çalışma bir sonraki denemede telafi edilir; vela-veri'nin kendi zamanlaması da yerinde kalır (hangisi önce gelirse).
- **Neden bu:** herkese açık depoda dakika ücretsiz; veri gizli depoda kalır (tetikleyici veriyi görmez, günlüğe sadece iş adları yazılır). Claude'un zamanlanmış görevi kotadan yerdi; uzun süre bekleyen (uyuyan) iş GitHub'ın kullanım kurallarına uymazdı.
- **Gerekli:** `VELA_VERI_TETIK` gizli değişkeni: sadece vela-veri'de "Actions: Read and write" izinli ince ayarlı token.

## 2026-12-10 · Logo: eğit/test yelkeni (P2)

- **Karar:** Yağız ~40 taslak arasından P2'yi seçti: sağ yelken çapraz bölünmüş (yeşil = eğitim verisi, kırmızı uç = test verisi), sol yelken açık yeşil, düz gövde.
- **Neden:** eski logoda gri yelken ve ince direk 16–22 pikselde kayboluyordu; yeni çizim küçükte okunur ve programın temel yöntemini (eğitim/test ayrımı) anlatır. Mumlu yelkenler reddedildi (küçükte çubuk grafiğe dönüşüyor).
- **Kural:** logo tek kaynaktan çizilir: `static/logo.svg` ile `masaustu_guncelle.LOGO_SVG` aynı şekilleri taşır (test denetler); `vela.ico` ve `vela_acilis.png` bu SVG'den üretilir. Taslaklar: proje dosyalarında `vela-logo/`.

## 2026-12-11 · Başlık arşivi uygulamaya salt okunur anahtarla iner (G-167)

- **Karar:** Yağız (kart) salt okunur GitHub anahtarını seçti: `VELA_VERI_ANAHTARI` (`anahtarlar.env` ya da ortam), sadece `vela-veri` içeriğini okuma izni. Anahtar yoksa uygulama KAP/NSM'yi kendisi okur.
- **Neden:** arşiv saatlik ve boşluksuz; doğrudan okuma sadece düğmeye basılan anları (KAP son 2 gün) kapsar. Veri gizli kalır (Yağız, 08.12).
- **Kural:** arşiv satırı kendi `first_seen_utc`'siyle eklenir, ileri tarihli satır atılır (ileriye bakma yok); arşiv önce eklenir ki bu bilgisayarda henüz olmayan başlıkta arşivin erken zamanı kalsın (var olan satır değişmez). KAP/NSM en fazla 30 dakikada bir sorgulanır (KAP sık sorguyu engelliyor).

## 2026-12-11 · Gemini: JSON şeması, sıcaklık varsayılan (G-168)

- Zincir önerisi ve soru çevirisi `responseMimeType: application/json` + `responseJsonSchema` ile istenir; model ya da API 400 verirse o istemci için JSON modu kapanır ve düz istemle tekrar denenir. Neden: bozuk cevap ve ret azalır; yeni model adlarında kırılmaz.
- `temperature` gönderilmez (önceden 0,9). Neden: Google, Gemini 3 modellerinde varsayılan 1,0'ı öneriyor; düşük değer döngüye girme ve kalite kaybı yapabiliyor (ai.google.dev, Gemini 3 belgesi).
- Model doğrulama/ileri test sonucunu yine görmez; yeni gördükleri sadece ret nedenleri, n < 30 işareti ve konu sayıları.

## 2026-12-11 · Hata kaydı yerel kalır (G-185)

- **Karar:** Hatalar sadece kullanıcının bilgisayarındaki `hatalar.jsonl`'e yazılır; dış hata toplama servisi (Sentry vb.) ve otomatik gönderim yok. Kullanıcı kaydı Ayarlar'dan kopyalayıp kendisi paylaşır.
- **Neden:** Yağız veriyi gizli tutmak istiyor (08.12); dış servis hem gizlilik metni hem hesap gerektirir. Beta kullanıcısı az olduğu sürece elle paylaşım yeterli. Dış servis Yağız onaylarsa ayrı görev.
- **Kural:** kayda yazmadan önce anahtar/token/şifreye benzeyen değerler `***` olur; arayüzden gelen kayıt sadece kendi sayfamızdan ve dakikada 30 taneyle sınırlı.

## 2026-12-11 · Yedek sunucuda yazılır, tarayıcıdan inmez (G-186)

- **Karar:** "Yedek al" dosyayı Belgeler\Vela yedekleri'ne (`VELA_YEDEK_DIR`) yazar; "Klasörü aç" Gezgin'i açar. Başka yerdeki yedek "Dosyadan ekle…" ile seçilir.
- **Neden:** Vela.exe penceresi (pywebview, WebView2) dosya indirmeyi varsayılan olarak engelliyor (`ALLOW_DOWNLOADS` kapalı); açmak masaüstü başlatıcısını değiştirmeyi gerektirirdi. Belgeler klasörü Vela kaldırılsa da kalır.
- **Kural:** API anahtarları (`anahtarlar.env`) ve fiyat verisi yedeğe girmez. Geri yükleme önce şimdiki durumu yedekler; yedekte olan parça yedekteki hâliyle değişir, olmayan parçaya dokunulmaz. Biçim `manifest.json` `bicim` ile sürümlenir; daha yeni biçim reddedilir.

## 2026-12-11 · BIST tavan/taban: kilitli günde işlem ertesi güne kalır (G-169)

- **Karar:** BIST hisselerinde kapanış %9,5 ve üstü yükselmiş ve günün en yükseğindeyse alım, %9,5 ve üstü düşmüş ve günün en düşüğündeyse satım o gün yapılmaz; pozisyon önceki hâlinde kalır, ertesi gün hedefe yeniden gidilir. "next_open"da aynı kural işlemin yapılacağı açılışa uygulanır. Risk kurallarından sonra uygulanır (zarar kes satışı da tabanda dolmaz). Ekranın varsayılanı açık, sunucunun varsayılanı eski davranış.
- **Neden:** Gerçek veride (BIST 100, 2000–2026) günlük değişimler %9,5–10'da yığılıyor (sınır); tavan kapanışı günlerin %0,55'i, 2020–2023'te %1–2,3'ü. Motor bunu bilmeyince sert yükselişi kovalayan stratejiler gerçekte dolmayan alımlarla iyi görünüyordu: yıllık getiri 20 günlük kırılımda ortalama −0,7 puan, sert yükseliş takibinde −1,9 puan (en kötü sembolde −25) değişti; 50/200 ortalama kesişiminde etki yok.
- **Sınır:** Fiyatlar düzeltilmiş olduğu için sınır tam %10 değil, %9,5 eşiği kullanılır; temettü günlerinde sapabilir. Tavanda kısmi dolum ve seans içi sınır dokunuşları modellenmez. Portföy hesabı "ertesi gün açılışı"nda ertesi kapanıştan dolduğu için kilidi ertesi kapanışa bakar. Tek testte düşüş durdurmasının satışı da kurala uyar; toplu/karma portföy düşüş durdurmasında uygulanmaz. Kağıt işlem ve alarmlar kapsam dışı.

## 2026-12-11 · Toplu Yahoo indirmesi yapılmadı; zamanlanmış işler dış saatle başlar

- **Bulgu:** yfinance 1.8 `download([çok sembol])` her sembol için ayrı istek atıyor (iş parçacığıyla); istek sayısı azalmaz, program zaten 6 işçiyle aynı anda indiriyor. İstek sayısını gerçekten azaltan yol vela-veri'nin hazır dosyası (uygulamaya token gerekir; sunucu adımına bırakıldı).
- **Bulgu:** GitHub zamanlayıcısı vela'daki 10 dakikalık tetikleyiciyi de atlıyor (10.12'de ~23 saatte 1 çalışma). Yağız'a dış zamanlayıcı (cron-job.org → `veri-tetik.yml` `workflow_dispatch`, sadece vela'da Actions izinli ayrı token) kurulumu verildi; kod değişmedi.

## 2026-12-11 · Sadece testlerin kullandığı kod tutulmaz (G-180)

- **Karar:** Yağız (kart) "kırpma" işini seçti. Uygulamanın, iş akışlarının ve `.github` betiklerinin çağırmadığı fonksiyon ve modüller silindi; `tests/test_olu_kod.py` yenilerini yakalar.
- **Neden:** böyle kod ekranda hiçbir şey yapmaz ama bakım ister, testleri uzatır ve ajanlara yanlış ipucu verir (ör. eski `validation/sweep.py` dururken yeni tarama `code_sweep.py`'de yazılmıştı).
- **Kural:** yeni bir fonksiyon bir giriş noktasına bağlanmadan birleşmez. Bilerek bekletilen kod (geliştirilen nedensellik parçaları, `vela-veri`'deki iş akışının çalıştırdığı `data/nightly.py`) testteki `IZINLI` listesine nedeniyle yazılır; kullanılmaya başlayınca oradan çıkar (liste eskiyince test uyarır).

## 2026-12-11 · İngilizce çeviri: kod Türkçe kalır, sözlük sayfayı çevirir (G-160)

- **Karar:** Metinler kodda Türkçe kalır. English seçilince `js/i18n.js` sayfadaki metin düğümlerini ve ipuçlarını `static/i18n/en.json` sözlüğüyle değiştirir; sonradan yazılanları (sunucu mesajları dahil) MutationObserver yakalar. Değişkenli metinler `{}` kalıbıyla (`"Son kapanış: {}"` → `"Last close: {1}"`); aynı kelime yerine göre farklıysa `scoped` (CSS seçici). Dil değişince sayfa yeniden yüklenir.
- **Neden:** ~1.800 metin 40 JS dosyasına ve sunucuya dağılmış; her birini `t('anahtar')`'a çevirmek her dosyayı değiştirir ve paralel işlerle sürekli çakışır. Bu yolla sayfa modülleri değişmeden kalır, Türkçede hiçbir şey değişmez (çeviri sadece English'te çalışır).
- **Kural:** `translate="no"` olan öğeler (şirket adları, haber başlıkları gibi veriler) ve kod kutuları çevrilmez. Tuvale (canvas) yazılan metin sayfa çevirisine girmez: orada `t()` çağrılır. Ekrandaki metni Türkçe bir sabitle karşılaştıran kod yazılmaz (İngilizcede metin değişmiştir). index.html'ye eklenen her metin sözlüğe de eklenir (`tests/test_ceviri.py` denetler).

## 2026-12-11 · DuckDB çıktı; exe'ye pyarrow'un sadece Parquet parçaları girer (G-181)

- **Karar:** Yağız (kart) "kırpma" işini seçti. DuckDB kaldırıldı; `araclar/pyinstaller_hooks/hook-pyarrow.py` hazır kancanın yerine geçer.
- **Neden:** Vela.exe v2026.12.11 açılınca 237 MB; DuckDB 45 MB'tı ve tek kullanıcısı (`store.query`) uygulamada çağrılmıyordu. pyarrow'un Flight, S3, ORC, başlık ve `.lib` dosyaları ~35 MB ve hiç kullanılmıyor (Parquet sadece yerel diskte, pandas ile).
- **Kural:** Çok sembollü SQL sorgusu gerekirse DuckDB geri eklenir (exe'de `--exclude-module duckdb` satırı da çıkar). pyarrow'dan yeni bir parça (ör. S3) kullanılırsa kancadaki `LEFT_OUT`'tan çıkarılır. `Vela.exe --test` Parquet'i dener; Windows derlemesi eksik parçayı yakalar.

## 2026-12-11 · İleri test karnesi: 3 aydan önce hüküm yok, çoklu satır düzeltmesi (G-171)

- **Karar:** Strateji satırı 63 iş gününden (≈3 ay) önce hüküm almaz ("erken"; yıllık fark gösterilmez). Hüküm günlük farkın (strateji − al-tut) ortalamasının aralığından; aralık hüküm alan satır sayısına göre Bonferroni ile genişler. Zincirlerde "tutuyor" oranı şansla beklenen α/2 = %2,5'in yanında yazılır.
- **Neden:** HEDEF.md Faz 6 "en az 3–6 ay" diyor; kısa kayıtta yıllığa çevrilmiş fark yüzlerce puan oynar. Çok strateji aynı anda izlenince biri şansla "iyi" çıkar; düzeltme olmadan karne yanıltır (topluluğa gösterilecek kanıt olacak).
- **Sınır:** Günler bağımsız sayılır (otokorelasyon yok varsayımı); çok sembollü takipte günlük fark sembollerin eşit ağırlıklı ortalaması, toplam getiri ise sembol getirilerinin ortalaması (kağıt tablosuyla aynı).

## 2026-12-11 · Düzeltilmemiş kapanış aynı istekten; strateji f.raw_close ile görür (G-170)

- **Karar:** Fiyat Yahoo'dan `auto_adjust=False, actions=True` ile alınır. Düzeltilmiş OHLC = OHLC × (Adj Close / Close) (yfinance'in `auto_adjust` hesabı; getiriler değişmez). `raw_close` = Close × o günden sonraki bölünme oranlarının çarpımı. Strateji `f.raw_close` ile görür; `f.close` düzeltilmiş kalır. Sadece kapanış tutulur (seviye kuralları için yeterli; OHLC'nin ham hâli gerekirse aynı oranla türetilir).
- **Neden:** Düzeltilmiş fiyatta geçmiş seviyeler değişir (bölünme ve BIST bedelsizlerinde katlarca); "100 TL'yi geçerse" kuralı eski yıllarda yanlış günlerde tetiklenirdi. Ayrı indirme gerekmez: aynı istek iki fiyatı da verir.
- **Sınır:** Yeni bölünme olunca önbellek zaten baştan iner (ölçek kontrolü), ham değerler o zaman yeniden hesaplanır. İlk güncellemede eski önbellekteki her sembol bir kez baştan iner (715 sembolde birkaç dakika). Endeks ve dövizde ham = düzeltilmiş. Gece veri tablosu ve saatlik veri henüz ham kapanış taşımaz.

## 2026-12-11 · Zaman damgalı kur/faiz/emtia arşivi silindi (G-054 kaldırıldı)

- **Karar (Yağız, karar kartı):** `vela/archive`, `tests/test_archive.py` ve hafta içi çalışan `arsiv.yml` silindi. `kayit/arsiv` dalındaki toplanmış dosyalar silinmedi.
- **Neden:** Arşiv hiçbir ekranda ya da hesapta kullanılmıyordu. 7 seri (USDTRY, EURUSD, EURTRY, Brent, altın, ABD 10 yıl, VIX) gece veri hazırlığında zaten var. Piyasa fiyatları sonradan pek değişmez; değişen kısım çoğunlukla temettü/bölünme düzeltmesi, bunu da veri sağlığı ekranı yakalıyor.
- **Yan etki:** `model-olcum.yml`'den G-054 seçeneği kaldırıldı (kabul testi silindi).

## 2026-12-11 · İkinci gösterge paketi: dönem sayı kodu, geleceğe bakanlar yok (G-200)

- VWAP ve Pivot'un dönemi sayı kodudur (0 gün, 1 hafta, 2 ay, 3 yıl; varsayılan 1). Neden: ayar penceresi, `/api/indicator` ve formül dili sadece sayı parametre alır; seçenek listesi üç yeri birden değiştirirdi. Etiket kodları açıklar.
- Pivot takvimde hemen önceki dönemin değerlerini kullanır; verideki ilk dönem (yarım olabilir) ve arada mumsuz dönem varsa değer boştur. VWAP dönem içinde birikir. İkisi de kesilmiş veride aynı sonucu verir.
- Tarihsel oynaklık yıllıklaştırmayı mum aralığından bulur (günlük 252, haftalık 52, aylık 12, saatlik günlük mum × 252); `annual` 0 dışında verilirse o kullanılır.
- ZigZag ve ortalanmış DPO eklenmedi: ikisi de sonraki mumlara bakar, testte sahte başarı üretir.

## 2026-12-11 · Finansal oranların dayanağı: son yıl ya da son 4 çeyrek (G-203)

- Yıllıkta oranlar son yıl sütunundan; çeyreklikte akış kalemleri (hasılat, kâr, FAVÖK, serbest nakit) son 4 çeyreğin toplamı, bilanço kalemleri son çeyrek. Art arda 4 çeyrek yoksa tablodan hesaplanan oranlar boş kalır. Neden: tek çeyrek yıllık oranlarla (F/K, FD/FAVÖK) karşılaştırılamaz; eksik çeyrekle toplam yanıltır.
- Çeyreklik büyüme geçen yılın aynı çeyreğine göre (mevsimsellik). Yahoo çoğunlukla 5 çeyrek verir; son 4 çeyreği önceki 4 çeyrekle karşılaştırmak 8 çeyrek isterdi.
- Eski değer sıfır ya da eksiyse büyüme, payda eksiyse kat (F/K, FD/FAVÖK, net borç/FAVÖK) boş. Neden: zarardan kâra geçişte yüzde ve eksi kat anlamsız sayı üretir.
- Piyasa değeri kaynağın güncel değeri, tablolar son dönem: FD/FAVÖK ve serbest nakit verimi bu ikisini karıştırır; ekranda not olarak yazılı. Strateji testinde finansal veri yine kullanılmaz (bkz. 2026-11 kararı).

## 2026-12-11 · Benzer şirket: aynı pazar ve sektör, düğmeyle indirme (G-204)

- Benzer = sembol listesinde aynı pazar (grup; NASDAQ+NYSE tek "ABD") ve aynı sektör. Neden: farklı ülkelerde muhasebe, para birimi ve piyasa çarpanları farklı; sektör listedeki tek ortak sınıflama. 227 pazar-sektör grubunun 83'ünde tek şirket var: bu yüzden elle sembol ekleme var.
- Tablo kendiliğinden değil "Karşılaştır" ile indirilir: 10'a yakın şirketin tablosu ilk seferde yavaş (önbellek 7 gün). Aynı şirkette dönem değişince yenilenir; başka şirkete geçince sıfırlanır.
- Ortanca seçili şirket hariç. Para birimleri karışıksa piyasa değeri ortancası yazılmaz (oranlar birimsiz, karşılaştırılabilir).

## 2026-12-11 · Zincir karnesinde ileri sonuç düzeltilir (G-205)

- `forward.check` her zinciri tek başına p < 0,05 ile "tutuyor" sayar; karne bütün hükümlü ileri kayıtları birlikte Benjamini-Hochberg ile düzeltir (q < 0,05). Tek başına anlamlı ama düzeltmeden geçemeyen "zayif". Neden: 40 zincir izlenince ilişki yokken ~1'i şansla "tutuyor" görünür. `forward.check` değişmedi (İleri test karnesi ve YZ karnesi aynı sayıları kullanmaya devam eder).
- Özet testi tek başına tutma sayısını şansla beklenen α/2 oranıyla karşılaştırır (tek yönlü binom). Zincirler aynı günleri paylaşır, bağımsız değildir: p yaklaşık; ekranda yazılı.
- Kullanıcının ve taramanın zincirleri ileri teste kendiliğinden girmez, düğmeyle eklenir (aynı zincir bir kez). Neden: tarama çok aday üretir; hepsini izlemek ailenin düzeltmesini gereksiz ağırlaştırır.

## 2026-12-11 · Hız turu: blok özetleriyle hesap; düz örneklem sayılmaz; (G-240, G-242, G-244)

- **Tek test (G-240):** Sharpe farkı testi ve Monte Carlo günleri tek tek kopyalamak yerine blok toplamları/özetleriyle hesaplanır; yöntem, örneklem sayısı ve tohum aynıdır, sonuçlar eski hesapla yuvarlama farkı dışında aynıdır. Neden: "Test et" süresinin 3/4'ü bu yan hesaplardı (600 → ~110 ms) ve Sharpe testi her testte geçici ~260 MB bellek ayırıyordu.
- **Davranış düzeltmesi:** Sharpe farkı testinde tamamen düz örneklem (bütün günleri aynı getiri, ör. hep nakit) artık kesin olarak sayılmaz. Eski kod bunu `std > 0` ile amaçlıyordu ama yuvarlama gürültüsü (1e-19) yüzünden sayıyor, Sharpe 4e16 çıkıyor ve güven aralığının üst ucu bozuluyordu. Sadece çok az işlem yapan stratejilerde ve kısa dönemlerde p değeri değişebilir.
- **Tarama (G-244):** Kayan pencere Sharpe'ları toplu; getirisi tanımsız (sermayesi sıfıra inen) aday için eski tek tek hesap kullanılır ki seçim aynı kalsın.
- **Arşiv (G-243):** `BACKLOG.md` kısa tutulur: biten görevler `BACKLOG_ARSIV.md`'nin sonuna taşınır. Neden: her çalışma başında baştan okunan dosya 104 KB olmuştu. Yağız 11.12'de `kur.bat` kurulum yolunun ve bekleyen Gemini ajanı dosyalarının şimdilik kalmasını seçti.
- **Ek hazır süreçler (G-246):** Karşılaştırma ve karma testi kalan iş sayısı kadar (en çok 4) süreci önceden açtırır; her iş yine tek kullanımlık süreçte. Stratejileri aynı anda çalıştırmak seçilmedi: deneme sayımı ve Geçmiş sırası değişirdi, kazancın çoğu zaten süreç açılmasındaydı. Sınır 4: süreç başına ~100 MB ve 4 çekirdekte yüklemeler birbirini yavaşlatmasın.
- **Testlerin hızı (ölçüm, değişiklik yok):** 606 işlemci-saniyesi, 4 çekirdek dolu (~2,5 dk); sabit bekleme ~5 sn. Kalan büyük pay tarayıcı testleri (%55) ve strateji süreçlerinin açılması (%17). Testlerde hazır süreci kapatmak ya da Linux'ta `forkserver` kullanmak süreyi kısaltırdı ama Windows'taki gerçek yolu (spawn + hazır süreç) daha az sınardı; yapılmadı.

## 2026-12-11 · Üçüncü gösterge paketi: tanım seçimleri (G-230)

- Connors RSI'ın yüzdelik sırası önceki `rank` getiriden **küçük** olanların yüzdesidir (Connors'un tanımı; TradingView "küçük ya da eşit" sayar, fark sadece eşit getirilerde).
- McGinley Dinamik TradingView gibi k sabiti olmadan (`window · (K/önceki)^4`), ilk değer basit ortalama. Fisher dönüşümü Ehlers'in 0,33/0,67 yumuşatmasıyla, ±0,999'da kırpılır.
- Endekse göre göreli güç bu pakete alınmadı: ikinci sembolün fiyatını göstergeye taşımak gösterge API'sini değiştirir; ayrı öneri (G-231).

## 2026-12-11 · Walk-forward: adım = test süresi, verim oranı yıllık getiriyle (G-241)

- Pencere test süresi kadar kayar; test dilimleri çakışmaz, böylece art arda eklenince her gün bir kez sayılır (birleşik eğri). Eski 1 yıllık adım 1 yıllık testte aynı sonucu verir.
- Seçim ölçütü eskisi gibi eğitimdeki Sharpe (taramanın sıralamasıyla aynı).
- Verim oranı (Pardo'nun walk-forward efficiency'si): testteki yıllık getiri / eğitimde seçilenlerin yıllık getirilerinin ortalaması; 0,5 ve üstü kabul. Eğitim ortalaması yıllık %1'in altındaysa oran anlamsız (sıfıra yakın bölen dev sayı, negatif bölen ters işaret verir): gösterilmez. Eğitimi %75'ten, testi yarıdan kısa dilim atlanır (kısa dilimi yıllıklaştırmak abartır).
- İki olasılık: al-tut'u en az bu kadar pencerede şansla yenme (her pencere yazı-tura, tek yönlü binom; pencereler az olduğu için kaba) ve test günlerinde Sharpe farkı için eşleştirilmiş blok önyükleme p değeri (G-061'in testi, 1000 örnek).
- Ayrı sekme açılmadı: walk-forward tarama ızgarasının üstünde çalışır; aynı denemeler tekrar sayılmaz.

## 2026-12-11 · Dönemli göstergelerde mum boyu ve oynaklık yıllıklaştırması (G-232)

- Mum boyu her mumda o ana kadarki en kısa aralıktan bulunur (sadece geçmiş; hafta sonu/tatil etkilemez). Gün içi grafikte günlük mum sayısı, verinin ilk (çoğu zaman yarım) günü hariç biten günlerin medyanıdır. Neden: bütün serinin medyanı yarım kalan son günle geçmiş değerleri değiştiriyordu (geleceğe bakma).
- Bilinen sınır: veri cuma akşamı tek saatlik mumla başlarsa ilk mumlar günlük sanılır; VWAP verinin ilk pazartesisinde bir kez gün ortasında sıfırlanabilir. Sonrası etkilenmez.
- Pivot: istenen dönem mumdan kısaysa mumun kendi dönemi kullanılır (aylık grafikte haftalık pivot = önceki ayın pivotu). VWAP: dönem mumdan uzun olmalı, değilse bir üst dönem (günlük grafikte "gün" seçilirse hafta, aylıkta yıl). Neden: aksi halde pivot hiç çizilmiyor, VWAP tipik fiyata eşit kalıyordu; kullanıcı hata görmüyordu.

## 2026-12-11 · Finansal veri stratejide: açıklanma günü geç tarafta (G-284)

- **İstek (Yağız, 11.12):** finansallar strateji formülünde kullanılabilsin ("çok önemli"). 2026-11 kararı (dönem sonu verildiği için kullanılmaz) nokta-zamanlı kayıtla kaldırılıyor.
- **Açıklanma günü:** BIST'te yasal son gün (SPK II-14.1 konsolide: çeyrek 40, sınırlı denetimli 6 ay 50, yıl 70 gün) + 10 gün tatil payı + 1 gün; 2024 Ç1/Ç2 ek süreleri (21.06, 30.09) tabloda; 2019 yıl – 2020 6 ay salgın ertelemesi kesin bilinmediği için +60 gün. Diğer piyasalarda Yahoo'nun açıklama günü + 1 (kapanıştan sonra açıklanmış olabilir); yoksa çeyrek 90, yıl 120 gün. Neden: erken tarih geleceğe bakar (sahte başarı), geç tarih sadece sinyali birkaç hafta geciktirir.
- **Piyasa değeri:** dönem sonundaki ham fiyat × o dönemin pay sayısı × sonraki düzeltilmiş getiri. Neden: bölünme/bedelsiz pay sayısı açıklanmadan önce olur; ham fiyat × eski pay sayısı F/K'yı yarıya düşürürdü. Sınır: aradaki temettü değeri birkaç puan yukarı iter.
- **TTM:** art arda 4 çeyrek ya da daha yeni yıllık tablo; zararda F/K, FD/FAVÖK boş; eski değer sıfır/eksiyse büyüme boş (G-203 ile aynı).
- **Önbellek birikir:** ilk görülen rakam korunur (o gün bilinen buydu; kaynakların sonradan düzelttiği dönemler değişmez). Yahoo sadece 5 çeyrek verdiği için geçmiş zamanla uzar.
- **Sınır:** Yahoo'da geçmiş 4–5 yıl. Daha uzun geçmiş: BIST İş Yatırım (15 yıl istenir), ABD SEC (G-286).

## 2026-12-11 · Finansal oranlar gösterge; veri sadece istenince iner (G-285)

- **Karar:** 9 oran (fk, pddd, fd_favok, net_marj, favok_marj, roe, borc_ozk, satis_buyume, kar_buyume) gösterge kaydında; değerler fiyat tablosundaki `fin_*` sütunlarından. Günlük veri (`checked_daily`) her hissede önbellekteki kaydı ekler; istekteki kod/formül/gösterge adı bu adları içeriyorsa (`fundamentals_pit.want`, istek başına ContextVar) önce ağdan yenilenir. Neden: her grafik açılışında finansal indirme olmasın; strateji testi, toplu test, tarama, portföy, kağıt işlem, alarm ve grafik aynı yoldan geçer.
- Veri olmayan günde değer NaN: `fk() < 10` sağlanmaz (işlem yok). Sonuç uyarısında kapsam: ilk gün, dönem sayısı ve tarih dayanağı. Hisse olmayan sembolde açık not.
- Haftalık/aylıkta dönemin son günündeki değer. Saatlik grafikte oranlar gösterge ucunda eklenir.
- **İnceleme sonrası (11.12):** İş Yatırım yıl sayıları 4'ün katı (ilk 16, yenileme 4; 4'ten az dönemli istek boş döner). Uzun geçmiş gelene kadar (BIST'te kaynak Yahoo'ya düştüyse) her yenilemede yeniden istenir. Fiyat ve tablo para birimi farklıysa (ör. TWD tablo, USD fiyat) piyasa değerli oranlar (F/K, PD/DD, FD/FAVÖK) boş; Londra fiyatı peni → sterlin. Ham kapanış yoksa (saatlik mum, eski depo) piyasa değerli oranlar boş (bölünmeden sonra yanlış olurdu); marj, ROE, büyüme yine hesaplanır. Bilanço kalemleri onları taşıyan en yeni dönemden. Haftalık/aylık son değer boşsa boş kalır. Alarm ve kağıt takipte indirme bayrağı her iş için ayrı. Yapay zeka araştırması finansal veriyi henüz indirmediği için oranlar modelin gösterge listesinde yok.

## 2026-12-11 · Hacme göre kayma: Kyle-Obizhaeva makas terimi, sabit kaymanın altına inmez (G-310)

- Model: yarım makas = 8,21 bps · (σ/%2) · (W/W*)^(−1/3), W = σ · günlük dolar hacmi, W* = 0,02 · 40 milyon $ (Kyle-Obizhaeva 2016, Econometrica; değerler yazarların sunumundan). σ ve hacim (medyan) önceki 60 günden, en az 20 gün; o günün verisi kullanılmaz.
- Neden bu model: günlük OHLC'den makas tahmini (Abdi-Ranaldo) gerçek veride (715 sembol, 2016–2026, çeyreklik) büyük hisselerde de ~30 bps verdi ve hacimle ilişkisi çıkmadı (oynaklık gürültüsü). Endeks üyesi dışında küçük hisse verisi olmadığı için kendi kalibrasyonumuz mümkün değildi.
- Kayma en az piyasanın eski sabit değeri: büyük hissede sonuç değişmez, model sadece cezayı artırır (tutucu). Tavan 300 bps. Hacim dolara çevrilir (TL enflasyonu nominal hacmi şişirmesin); Yahoo Londra fiyatı peni olduğu için 100'e bölünür.
- Sadece hisselerde (endeks, döviz, emtia hacmi anlamlı değil). Seçenek ayrı ("liquidity"); varsayılan "market" kaldı: Yağız seçerse varsayılan yapılabilir.
- Bilinen sınır: düzeltilmiş kapanış × hacim eski yıllarda dolar hacmini temettü oranı kadar düşük gösterir (kayma biraz yüksek çıkar); kendi emrinin fiyat etkisi yok.

## 2026-12-11 · Grafikte para birimi çevrimi (G-340)

- **Karar:** Mumlar sunucuda çevrilir: günlük mum o günün kur kapanışıyla (OHLC aynı kurla, mumun şekli korunur), haftalık/aylık mum çevrilmiş günlüklerden, saatlik mum bir önceki günün kur kapanışıyla. Kur zinciri USD üzerinden. Kur yoksa son bilinen kur (sadece geçmiş); kur başlamadan önceki mumlar gösterilmez.
- **Neden:** Göstergeler ve çizimler grafiğin gördüğü fiyatı kullanmalı; saatlikte günün kapanış kuru o saatte bilinmez (geleceğe bakma). Açılışı da kapanış kuruyla çevirmek günlük mumda küçük bir yaklaşıklıktır; grafik içindir, strateji testi bu yolu kullanmaz.
- **Ana seri:** Her grafik türü için bir seri bir kez kurulur, seçili olmayan boş kalır: seriyi kaldırmak fare grafiğin üstündeyken Lightweight Charts'ta "Assertion failed" veriyordu.

## 2026-12-11 · Rehberin "görüldü" bilgisi dosyada (G-275)

- Vela.exe'nin penceresi pywebview ile açılır; pywebview varsayılan olarak gizli modda çalışır (`private_mode=True`): localStorage her kapanışta silinir. Rehber bu yüzden her açılışta çıkıyordu.
- Rehber bilgisi `veri/rehber.json`'a yazılır (masaüstünde `%LOCALAPPDATA%\Vela\veri`). pywebview belgeleri de önemli ayarlar için Python tarafında dosyayı önerir; `private_mode=False` port değişince (8000–8010) yine kaybeder.
- Aynı sorun diğer `vela.*` ayarlarını (tema, dil, saat…) da etkiler; ayrı görev olarak önerildi.

## 2026-12-11 · Endekse göre göreli güç: endeks verisi ve zamanlama (G-231)

- Göstergeye sadece mumlar gelir; endeks mumları istek başına verilen okuyucudan (`relative.use_loader`, `contextvars`) okunur. Neden: gösterge API'si ve formül dili değişmeden ikinci sembol okunabilsin; paralel isteklerde okuyucu karışmasın.
- Okuyucu şimdilik sadece grafik isteğinde (`/api/indicator`) var; strateji kodu ayrı süreçte çalıştığı için orada değer boş kalırdı. Bu yüzden kural kurucuda gizli (`CHART_ONLY_INDICATORS`), başka zaman dilimi seçilemez (400). Strateji testi G-233.
- Endeks verisi en çok 5 mum ileri taşınır (tatil); daha eskiyse değer boş (indirme yarım kalmışsa donmuş endeksle yanlış çizgi çıkmasın).
- Endeks hisseyle aynı saat dilimindeyse aynı günün kapanışı, değilse bir önceki mumun kapanışı kullanılır (BIST hissesi + S&P 500: S&P aynı gün daha geç kapanır; yoksa geleceğe bakardı). Bilerek temkinli: önce kapanan endekste de (ABD hissesi + BIST 100) bir mum geriden gelir; haftalık grafikte bir hafta.
- `window` 0: ortalama yok, ham oran × 100 (görevdeki "isteğe bağlı oran ortalaması"). Varsayılan Mansfield (50): ham oran (ör. 0,03) okunmuyor; 0 çizgisi "endeksten iyi/kötü".

## 2026-12-11 · Karşılaştırma ölçütü varsayımların dışında (G-341)

- **Karar:** Karşılaştırma (al-tut / endeks / faiz) strateji testi isteğinde ayrı alan (`benchmark`), `Assumptions`'ta değil. Ekranda Test varsayımları penceresinde seçilir ve saklanır.
- **Neden:** Varsayımlar toplu test, tarama, karma, araştırma ve sonuç geçmişinde aynı sözlükle saklanıp karşılaştırılıyor; yeni alan eski kayıtlarla eşleşmeyi bozardı. Karşılaştırma şimdilik sadece tek testte anlamlı.
- **Endeks eşlemesi:** BIST → BIST 100, NASDAQ/NYSE → S&P 500, XETRA → DAX, LSE → FTSE 100, Tokyo → Nikkei 225. Endeks ölçüm parasına günün kuruyla çevrilir; eksik günde son kapanış.
- **Faiz:** Ölçüm parasının politika faizi (`veri/faiz`); mevduat stopajı ve banka farkı yok (gerçek mevduat getirisi biraz daha düşük).

## 2026-12-11 · Oynaklık hedefi: boyut, bant, kaldıraç yok (G-333)

- Boyut = min(1, hedef / tarihsel oynaklık(20)). Oynaklık `hist_vol` ile, sadece o güne kadarki kapanışlardan; pozisyon o günün kapanışında alınır (geleceğe bakmaz). Neden 1 üst sınır: kaldıraç motorda yok (pozisyon −1…1), düşük oynaklıkta boyut büyütülmez.
- Boyut girişte alınır; işlem sürerken yeni boyut 10 puan ve üstü farklıysa güncellenir. Neden: her gün yeniden boyutlamak küçük farklarda bile maliyet doğurur; işlem başına risk de girişte sabitti.
- İşlem başına riskle birlikte seçilirse küçük boyut. Neden: çarpım iki kuralın hiçbirine karşılık gelmez.
- Isınmada (ilk 20 getiri) girilmez: ATR'li zarar kesle aynı davranış.

## 2026-12-11 · Arayüz ayarları dosyada; pencere gizli modda değil (G-276)

- Kökten çözüm: `webview.start(private_mode=False, storage_path=<veri>/pencere)`. Yetmez: port 8000 doluysa başka porta geçilir ve localStorage o adrese ayrıdır; WebView2 profili silinebilir. Bu yüzden asıl kopya dosyada.
- Genel eşitleme: `js/kalici.js` `Storage.prototype.setItem/removeItem`'ı sarar; `vela.` ile başlayan her anahtar tam liste olarak `PUT /api/arayuz-ayarlari`'ye gider. Açılışta eşzamanlı GET (yerel sunucu, ms) eksik anahtarları doldurur; tema ve dil ilk çizimden önce hazır olur.
- Çakışmada tarayıcıdaki değer kazanır (en yeni odur); dosya sadece eksikleri doldurur. `localStorage.clear()` dosyaya yansımaz (exe'nin silmesiyle aynı görünür).
- Yeni ayar ekleyen: anahtarı `vela.` ile başlat, değeri metin yap; başka bir şey gerekmez.

## 2026-12-11 · Rejim sonucu: yeterlilik eşiği, şans testi ve oynaklık ekseni (G-330)

- **Yeterlilik:** rejimde 63 getiri gününden azsa (≈3 ay, ileri test karnesindeki "erken" eşiğiyle aynı) yıllık getiri ve şans testi gösterilmez, toplam getiri soluk yazılır. 22 günü yıllığa çevirmek uç sayılar üretir.
- **Şans testi:** rejim günlerindeki günlük fark getirisinin (strateji − al-tut) ortalaması sıfırdan farklı mı; dairesel blok önyükleme (blok ≈ n^(1/3), 1000 çekiliş, sabit tohum), iki yönlü. Bir eksende birden çok rejim sınandığı için Bonferroni (p × testli rejim sayısı < 0,05). Sharpe farkı yerine ortalama fark: rejim günleri parça parça ve kısa, Sharpe tahmini oynak.
- **Oynaklık ekseni:** 20 günlük günlük log getiri oynaklığı, kendi geçmiş 252 günlük ortancasının üstündeyse yüksek, değilse düşük; 5 gün onay (trend rejimiyle aynı). Ortanca sadece geçmişten; eşik veriye göre ayarlanmadı. Alternatifler: sabit oynaklık eşiği (varlıklar arasında taşınmaz), VIX (her piyasada yok).

## 2026-12-11 · Hayatta kalma yanılgısı ölçüldü; uyarı sayıyla (G-360)

- **Ölçüm:** vela-veri `claude/project-thread-kf4iwv` dalı, `olcum/hayatta_kalma.py`. S&P 500, 2006–2025, günlük eşit ağırlık, Yahoo fiyatları; geçmiş üyeler github.com/fja05680/sp500 (MIT). Bugünkü 503 üye: yıllık %16,5, Sharpe 0,84. O gün üye olanlar (976 sembolün 660'ının verisi var, üye-gün kapsaması %76): %11,6, 0,62. Gerçek eşit ağırlıklı fon RSP: %9,7. 200 günlük ortalama stratejisi %8,9'a karşı %6,1. Her 5 yıllık dilimde 4–6 puan.
- **Karar:** Uyarı "yılda ~5–7 puan" yazar (alt sınır ölçülen 4,9; üst sınır fona göre 6,8). "Al-tut'a göre fark daha güvenilir" cümlesi kaldırıldı: fark da ~2 puan saptı.
- **Neden S&P 500:** ücretsiz ve günlük geçmiş üyelik sadece burada var. BIST, FTSE, Nikkei, NASDAQ-100, S&P 100 için bulunamadı; Borsa İstanbul sitesi GitHub sunucusundan bağlantıyı kesiyor.
- **Sınır:** Yahoo batmış ve satın alınmış şirketlerin çoğunun fiyatını tutmuyor; tam düzeltme ücretli veri ister.

## 2026-12-11 · S&P 500 ve DAX geçmiş üyeliği (G-361, G-362)

- **Karar:** Yağız (11.12, kart) "uyarı + S&P 500 ve DAX geçmişi"ni seçti. S&P 500 hazır liste oldu; geçmişi fja05680/sp500'den (1996+), DAX'ınki Wikipedia (de) değişiklik tablosundan (2000+, ad → Yahoo kodu elle eşlendi) `endeks_degisiklikleri.csv`'ye yazıldı (`araclar/gecmis_uyelik.py`, GitHub'ın sunucusunda çalıştırıldı). `membership.HISTORY_START` bu iki listede kaydın başladığı günü söyler; test o günden sonra başlıyorsa genel uyarı yerine fiyatı bulunamayan eski üyelerin sayısı not edilir.
- **Eski üyeler:** Yahoo'da üye olduğu dönemle çakışan ≥20 günlük fiyatı olanlar (130) katalogda etiketsiz satır. Kodu bugün başka şirkete ait olanlar (GENZ, CCU, EP … 9 tane) elle çıkarıldı: fiyatları yanlış şirketin olurdu. ~600 eski üyenin fiyatı yok (çoğu satın alınan ya da batan); sonuç hâlâ biraz iyimser (ölçümde geçmiş üyelerle %11,6, gerçek fon %9,7).
- **Kod değişikliği:** geçmiş dosyası FB → META'yı "FB çıktı, META girdi" diye gösterir. Wikipedia'nın "Date added" günü yeni kodun girişinden ≥7 gün önceyse şirket o günden beri yeni koduyla üye sayılır, eski kodun kaydı silinir (28 şirket). Aynı gün birden çok çıkış varsa eski kod bilinemez; kaydı kalır.
- **Sınır:** fja05680'in son listesi 18.08.2026; sonraki girişler Wikipedia'daki günle, çıkışlar o aralıktaki ilk giriş günüyle (21.09.2026) yazıldı. DAX'ta Yahoo kodu bilinmeyen eski üyeler (Mannesmann, Metro, Schering …) `KOD-YOK:<ad>` koduyla kayıtta: fiyatı bulunamayan eski üye olarak sayılırlar, liste her gün 30/40 şirket. Sembol sayısı arttığı için toplu test ve karma sınırı 230 → 900.
- **Lisans:** fja05680 MIT; 1996–2019 kısmı A. Clenow'un kitabından (Norgate verisi). Topluluğa açılışta ayrıca bakılmalı.

## 2026-12-11 · Nedensellik derin arama: ayrı aile, koşullu tarama, adım adım doğrulama (G-370)

- **Ayrı aile:** Geniş arama neden başına 13–28 bin aday tarar. Bunlar ana aileye girseydi elle yazılan her zincir düzeltmeden geçemez olurdu. Kayıt satırındaki `family` aileyi ayırır; düzeltme her ailede ayrı. Kayda p ≤ 0,2 olan tarama değerleri tek tek, gerisi sayı olarak yazılır (satır ~80 KB; p > 0,05 zaten geçemez).
- **Doğrulama da düzeltilir:** 2018 sonrası dönem aramanın bütün finalistleri arasında paylaşılıyor; adlı ailede doğrulama p'leri bütün finalistlerle birlikte Benjamini-Hochberg'den geçer. Her yeni derin arama eski "destekleniyor" hükmünü düşürebilir (`verdict_now`).
- **Adım adım doğrulama:** Bütün yolun p'si tek güçlü adım sayesinde küçülür; test verisinde araya şansla giren halka bütün yol p'si 10⁻²⁰ iken "destekleniyor" çıkıyordu. Aramayla bulunan zincirde doğrulama p'si = max(bütün yol, her adımın yolda kalanlar arasındaki koşullu p'si). Doğrulama dönemi seçimde kullanılmadığı için adım testleri yansız.
- **Koşullu tarama:** Eski sektör aramasında 2. adımın olayı önceki düğümün koşulsuz hareketi. Gerçek veride geniş havuzla bu, her nedenin arkasına aynı genel bağı (VIX düştü → Nikkei çıktı) ekledi. Derin aramada sıradaki olay yolun kendisi (neden oldu, adımlar tuttu); adım ancak p < 0,05 ve fark > 0 ise alınır; ışın sırası bütün yolun p'si; son adım 30'dan az olayla ölçülecekse yol orada biter. Eski sektör araması (`conditional=False`) aynen duruyor.
- **Tam binom:** Büyük hareketlerden oluşan yolun tabanı binde birkaçtır; normal yaklaşımı tek isabeti "imkânsız" gösteriyordu (gerçek veride q = 0,02 ile geçen sahte zincir). Beklenen isabet 5'ten azsa `step.binomial_p`.
- **Bilinen sınır (ölçüldü):** 18 yıllık bulma döneminde %10'luk neden ~130–350 olay verir; her adım olayı kabaca yarılar, 4–5 adımda 30'un altına iner. %2'lik neden (~35 olay) tek adım bile taşımaz. Büyük hareketler oynaklık kümelenmesi yüzünden her sarsıntıdan sonra iki yönde de artar; bu yön bilgisi değildir, G-372'de sonuçta ayrı etiketlenecek.
- **Gece verisinde makro yok:** vela-veri'deki `hizali.parquet`'te işsizlik/büyüme/güven sütunları henüz yok (uygulamanın yerelde kurduğu tabloda var); havuz tabloda olanı alır.

## 2026-12-11 · Ek finansal oranların tanımı (G-371)

- PEG = F/K / yıllık net kâr büyümesi (%); büyüme sıfır ya da eksiyse boş (eksi PEG yanıltır).
- FCF verimi = TTM serbest nakit akışı / piyasa değeri × 100; eksi olabilir (nakit yakan şirket).
- Cari oran ve ROA bilançodaki en yeni değerden; bankalar ve sigortada dönen varlık ayrımı olmadığı için cari oran boş.
- Önbellekte kalem sürümü (`rows`); sürüm eskiyse kayıt günü dolmadan uzun geçmişle yeniden indirilir, yoksa eski dönemlerde yeni oranlar hep boş kalırdı.

## 2026-12-11 · Faktör testi: dönem başı sıralama, arada tutma, şans testi (G-390)

- **Karar:** Sıralama dönemin (ay, çeyrek, yıl) ilk işlem günü, o günün kapanışında bilinen oranla; işlem aynı kapanışta ("ertesi gün" varsayımında bir gün sonra). Pozisyonlar iki dengeleme arasında kendi fiyatıyla büyür (`engine/factor.py`, `run_portfolio` değil): `run_portfolio` ağırlığı her gün sabit tutar, bu bedava günlük dengeleme olurdu. Maliyet sadece dengeleme günündeki alım-satımdan.
- **Karşılaştırma:** en iyi N, en kötü N, listenin (o gün üye olan) eşit ağırlıklısı ve piyasa endeksi. "Faktör işe yarıyor mu" için en iyi − en kötü farkı ve en iyinin eşit ağırlıklıyı kaç dönemde geçtiği; olasılık yazı-tura (binom, iki yönlü). 24 dönemden azsa not: Yahoo finansalları çoğu hissede 4–5 yıl.
- **Eksik değer:** Oranı olmayan (zarar eden şirketin F/K'sı dahil) hisse o dönemde sıralanmaz; yerine 0 ya da son değer konmaz. En az N hissenin oranı olan ilk dengelemede test başlar.
- **Hayatta kalma:** Endeks listesinde eski üyeler okunur, her hisse sadece üye olduğu günlerde sıralanır; geçmiş kaydı yoksa `membership.survivorship_note`, endeks olmayan listede ayrı uyarı (kutuda, notların başında).
- **Neden:** Yağız 11.12 faktör portföy testini seçti; geleceğe bakmama ve hayatta kalma yanılgısı bu testte en büyük sapma kaynakları.

## 2026-12-11 · Mevduata karşı Sharpe testi fazla getiriyle (G-341 düzeltmesi)
- Mevduat serisi neredeyse hiç oynamaz: ham Sharpe'ı 15–30 çıkar ve "Sharpe farkı" anlamsız biçimde anlamlı görünür. Karşılaştırma mevduatsa onun Sharpe'ı 0 sayılır (kendi faizine göre) ve test stratejinin faizin üstündeki günlük getirisinin Sharpe'ının 0'dan farkıdır (`sharpe_excess_test`).
- Geçmişe karşılaştırmanın adı varsayımların içinde `benchmark_label` olarak yazılır, sadece al-tut dışındaysa: eski kayıtlar ve al-tut kayıtları aynı kalır.

## 2026-12-11 · Derin arama: üç geçiş, bellekte tek iş, oynaklık etiketi (G-372)

- **Üç geçiş** (Yağız'ın seçimi "ikisi birden"): her hareket, büyük hareket, nadir neden (%5). Tek havuzda birlikte taranınca büyük hareket adayları (tabanı düşük, p'si küçük) ışını dolduruyor, yön ilişkileri hiç çıkmıyordu; ayrı geçişte her birinden en çok 5 finalist. %2'lik neden yok: 18 yılda ~35 olay, tek adım taşımıyor (G-370'te ölçüldü).
- **Arka plan işi bellekte, aynı anda tek iş:** bir arama gerçek veride ~2 dakika. Durum dosyaya yazılmaz; program kapanırsa ilerleme gider ama bulunan zincirler deneme kaydında kalır.
- **Oynaklık etiketi hükmü değiştirmez:** büyük hareket adımında yolda kalan olaylarda karşı yöndeki büyük hareket de sayılır; yazılan yön işaret testinde (p < 0,05) daha sık değilse "Oynaklık". Kuyruk riski bilgisi olarak geçerli (büyük hareket olasılığı gerçekten arttı), yön bilgisi değil; bu yüzden eleme yerine etiket.
- **Sıralama:** desteklenenler başta, sonra doğrulama dönemindeki olasılığın tabana oranı ("Tabanın katı"): en uç olasılıklar üstte.

## 2026-12-11 · BIST mali tabloları gece indirilir (G-373)

- Neden: İş Yatırım gündüz programdan 20 sn'de çoğu zaman cevap vermiyor, Yahoo 4–5 yıl veriyor. Gece 90 sn bekleme ve 3 deneme ile 2007'den beri (veri 2008'den) indirilir; Yağız gece indirmeyi seçti (11.12 kart).
- Gecede yalnız İş Yatırım: Yahoo'ya düşülmez, okunamayan sembolün eski kaydı kalır. 45 dk sınır; kalan sonraki gece. Güncel kayıt 7 gün atlanır.
- Dosya gizli vela-veri'nin `kayit/finansallar` dalında (veri dağıtılmaz; birkaç MB, sürüm ekindeki yönlendirme/anahtar sorunu yok); program haber arşiviyle aynı salt okunur anahtarla 12 saatte bir indirir (G-374). Anahtar yoksa eski yol.

## 2026-12-11 · Piotroski F ve Altman Z tanımı (G-372)

- Piotroski: 9 ölçüt, bir yıl önceki döneme (TTM ve 4 çeyrek önceki bilanço) göre. Uzun vadeli borç yerine toplam finansal borç / varlık (İş Yatırım ve Yahoo'da ortak kalem). Kalemlerden biri eksikse boş (eksik ölçütü 0 saymak skoru düşük gösterirdi).
- Altman Z: 1968 orijinali (halka açık sanayi). Banka/sigortada dönen varlık yok → boş. Esas faaliyet kârı FVÖK yerine kullanıldı.
- Eşikler sadece çizgi (Piotroski 2/8, Altman 1,81/2,99); al-sat önerisi değil.

## 2026-12-11 · ABD finansal geçmişi SEC'ten, ilk başvurulan rakamla (G-286)

- **Karar:** NYSE/NASDAQ hisselerinde nokta-zamanlı kayıt SEC XBRL companyfacts'ten (`data/sec_financials.py`). Aynı dönemin rakamı sonraki raporlarda karşılaştırma ya da düzeltme olarak yeniden geçer: ilk başvurulan kullanılır. Dönem, kullandığı rakamların ilk başvuru günlerinin en geçinden bir gün sonra görünür (başvuru kapanıştan sonra olabilir).
- Çeyrek: 3 aylık rakam, yoksa aynı başlangıçlı birikimlilerin farkı (Ç4 = yıl − 9 ay). FAVÖK = esas faaliyet kârı + amortisman; borç = uzun vadeli (kısa ve uzun kısmı) + kısa vadeli borçlanma + ticari senet. Pay sayısı bilançodan, yoksa kapak sayfasındaki ilk sayımdan. Şirket etiket değiştirince (Revenues → RevenueFromContract…) sıradaki etiket.
- 52/53 haftalık mali yıl: çeyrek numarası bitiş gününden bir hafta geri sayılır (Apple'ın 1 Temmuz'da biten çeyreği Haziran çeyreği).
- **İletişim bilgisi şart:** SEC iletişim adresi olmayan isteği reddediyor (11.12 ölçüm: e-postasız User-Agent ile 403). `VELA_SEC_KULLANICI` ortamda ya da `anahtarlar.env`'de yoksa SEC'e gidilmez, Yahoo kullanılır.

## 2026-12-11 · SEC gerçek veri kontrolü sonrası (G-286)

- 5 hisse, Actions'ta gerçek SEC verisiyle denendi: veri 2009'dan beri. Yahoo'nun son yılıyla net kâr, özkaynak, toplam varlık, dönen kalemler, yükümlülük ve birikmiş kâr aynı çıktı.
- Fark kalanlar:
  - Borç: SEC rakamına kiralama yükümlülüğü katılmıyor (MSFT %−29); KO'da fark %0,1.
  - Esas faaliyet kârı: KO'da %−7,7; şirketin beyanı esas alındı.
- Borç kalemi iki yılda da yoksa Piotroski'de borç 0 sayılır: borçsuz şirketlerin (ör. AAPL 2012) skoru boş kalmasın.
- Bilinen boşluk: bazı çeyreklerde işletme nakit akışı türetilemiyor (AAPL, MSFT 2018). O günlerde Piotroski boş kalıyor.

## 2026-12-11 · Kullanıcı test tarih aralığını ve final sınırını seçer (G-395)

- **Karar:** Tek testte (▶ Test et) başlangıç ve bitiş tarihi seçilebilir; aralık seçili dönemin içinde uygulanır. Geliştirmede bitiş 29.11.2024 sınırını geçerse sınırın öncesine, finalde başlangıç sınırdan önceyse sınıra kırpılır ve sonuçta not yazar. Strateji yine dönemin bütün geçmişini görür (göstergeler ısınsın), sonuç sadece seçilen günlerden ölçülür.
- **Neden:** Yağız test aralığını kendisi seçmek istedi.
- **Ek (Yağız, 11.12 kart):** Final başlangıcı (sınır) da tek testte seçilebilir; boşsa 29.11.2024 (G-045 varsayılanı değişmez). Sınır varsayılandan sonraya alınırsa sonuçta aşırı uyum uyarısı yazar ve geçmiş kaydına `final_boundary` girer. Uyarı ayarın hemen altında durur. Risk: saklanan veri geliştirmeye katılır; bunu Yağız bilerek seçti.

## 2026-12-12 · Görünen ad Adiutorius; iç adlar Vela kalır (G-413)

- **Karar:** Kullanıcının gördüğü ad Adiutorius. Depo, Python paketi `vela`, ayar anahtarları `vela.`, `X-Vela-Dil` başlığı ve yedek manifestindeki uygulama kimliği "Vela" değişmez. Windows programı, kısayol ve klasörler ayrı görevde (G-414) taşınır.
- **Neden:** "VELA" ABD'de Exegy adına alım-satım/piyasa verisi yazılımı için 5 kayıtla tescilli; topluluğa açılışta çakışma riski yüksek. Yağız tek seferlik değişiklik istedi; adiutorius.com/.app ve GitHub adı boş. İç adlar değişirse kayıtlı ayarlar ve eski yedekler kaybolur; kullanıcı onları görmez. Exe adı ayrı, çünkü kurulu eski Vela.exe güncellemeyi `Vela.exe` adlı dosyada arıyor: geçiş adımı Windows'ta denenmeli.

## 2026-12-12 · Olay tabanlı nedensellik: geçmiş yapılandırılmış olaydan, bugün haberden (G-420 … G-426)

- **Karar:** Nedensellik fiyat serisi seçerek değil olay türleriyle kurulur. Geçmiş olaylar hizalı tablodan çıkar (faiz kararı, makro açıklama, takvim, sürücü serilerin sert hareketi); haber başlıkları sadece "bugün ne oluyor"u olay türüne çevirmek için kullanılır (Gemini, "YZ çıkarımı" etiketiyle). Kullanıcı tarih/gecikme seçmez: 1, 5 ve 20 günlük pencereler birlikte ölçülür ve birlikte düzeltilir.
- **Neden:** Yağız fiyat hareketi zincirlerinin asıl istediği şey olmadığını söyledi (12.12). Haber arşivi 08.12.2026'da başlıyor; geçmiş haberden kurulamaz.
- **Yağız'ın seçimi (12.12 kart):** Geçmiş kaynakları = eldeki veri + BoE/BoJ faiz geçmişi + GDELT (2015'ten beri, jeopolitik olaylar; son parça). Ücretli beklenti verisi alınmadı.
- **Bilinen sınırlar:** Beklenti verisi yok, "sürpriz" ölçülmez (sadece önceki değere göre yön). Faiz kararlarında örnek az (TCMB 18 artırım / 29 indirim, Fed 21 / 11, ECB 12 / 12): çoğu "yetersiz" çıkar. Makale metni saklanmaz (başlık, link, tür kodu).
- **Tarihleme:** Faiz dosyası bazı kararları yürürlük gününe yazar; artırım/indirim olayı en çok bir iş günü geç tarihlenir (erken değil), "sabit" hükmü ertesi iş gününü bekler.

## 2026-12-12 · Güncel haber: Gemini + Google arama, sayaç ve önbellekle (G-421)

- **Ölçüm:** Haber arşivindeki 406 başlığın ~35'i faiz kararıyla ilgili, sadece 2'si kararın yönünü söylüyor (TCMB başlıkları hep "Faiz Oranlarına İlişkin Basın Duyurusu"). Başlık sınıflaması durumu anlamaya yetmez.
- **Yağız'ın seçimi (12.12 kart):** Güncel durum Gemini'nin Google aramasıyla alınır (ücretli anahtar). Seçilmeyenler: resmi sayfa metnini anlık okuma, sadece başlık.
- **Kurallar:** Model sadece sabit tür kodlarını döndürür; her satır "YZ çıkarımı", arama bağlantısı yoksa gösterilmez; olasılığı motor ölçer, model ölçüm görmez. Haber metni saklanmaz (tür kodu, tek cümle özet, tarih, kaynak adı, bağlantılar).
- **Maliyet (Google fiyat sayfası, 28.10.2026 kopyası; uygulamaya koymadan önce Yağız'ın anahtarıyla denenecek):** Arama ücretsiz anahtarda yok; ücretli anahtarda ayda 5.000 arama ücretsiz, sonrası 1.000 arama 14 $. Bir soru birkaç arama yapabilir; sayaç yapılan arama sayısını sayar. Aynı hedef aynı gün bir kez aranır; aylık sınır varsayılan 1000 (`VELA_ARAMA_LIMIT` ya da ayar), sınırda sadece ölçülen olaylar döner. Zamanlanmış otomatik arama yok.
- **Sağlayıcı değişebilir:** `situation.run` sadece `search(istem, schema)` işlevini bilir; başka sağlayıcı aynı biçimde cevap veren tek işlevle bağlanır.

## 2026-12-12 · Olay etkisi penceresi olaydan önceki kapanışta başlar; benzer gün yöntemi kendi karnesiyle gelir (G-422)

- **Karar:** Olay → hedef ölçümünde pencere D−1 kapanışından D+1, D+5, D+20 kapanışına. Tabloda saat yok: gün içinde açıklanan karar aynı gün, kapanıştan sonra açıklanan ertesi gün fiyatlanır; ikisi de pencerede kalır. Bu tepki ölçümüdür, al-sat kuralı değil (olay gününün hareketi dahil); `sert_*` türlerinde aynı günkü birlikte hareket nedensellik kanıtı sayılmaz.
- **İstatistik:** P(yükseliş | olay) taban orana karşı, kaydırma testi ile kümelenme düzeltmeli p'nin büyüğü, üç pencere için × 3. Getiri özeti ortanca (düzeltilmiş eski fiyatlarda ortalama anlamsız: THYAO'da 20 günlük ortalama %314 çıkıyordu). Keşif/doğrulama ayrımı yok (nadir olayda örnek yetmez); örnek dışı kontrol ileri test (G-425).
- **Benzer gün:** 30 komşu, aralarında ≥ 20 iş günü. Her sonuçla birlikte yöntem kontrolü döner (geçmiş tarihlerde aynı yöntemin yön isabeti, "hep çoğunluk yönü"ne karşı). 12.12 gerçek veri ölçümü: 6 hedefin hiçbirinde naif tahmini geçemedi. Arayüz (G-424) bunu sonucun yanında göstermeli; "benzer günlerde şöyle oldu" cümlesi karnesiz yazılmaz.

## 2026-12-12 · Vela.exe'den Adiutorius.exe'ye geçiş yolu (G-414)

- **Karar:** Her sürüm `Adiutorius.exe` ile birlikte aynı dosyanın `Vela.exe` adlı kopyasını da yayımlar. Kurulu eski program güncellemeyi `Vela.exe` adında aradığı için bu kopyayı indirir; kopya eski yerinden (`Programs\Vela`) açılınca kendini `Programs\Adiutorius`'a kurar, "Adiutorius" kısayolunu ekler, "Vela" kısayolunu siler, yeni yerden ilk açılışta eski program klasörünü kaldırır (içinde bilinmeyen dosya varsa klasör kalır).
- **Veri:** `%LOCALAPPDATA%\Vela` (yoksa daha eski `StratejiLab`) açılışın en başında, günlük dosyası açılmadan önce, klasör olarak bütün halde `Adiutorius` adını alır (öğe öğe birleştirme yok: SQLite ve WebView2 deposu yarım taşınmasın). Kilitliyse 5 kez denenir; yine olmazsa o açılışta eski klasör kullanılır, taşıma sonraki açılışta denenir. Yeni klasörde sadece günlük ve konum notu varsa onlar eskiye eklenip taşınır; gerçek veri iki yerde birden varsa hiçbirine dokunulmaz. Hiçbir şey silinmez ya da üzerine yazılmaz. Yedek klasörü "Vela yedekleri" bir kez "Adiutorius yedekleri" adını alır.
- **Neden:** Tek seferlik ad değişikliğinde kullanıcı hiçbir şey yapmadan yeni ada geçsin ve verisi kaybolmasın. `Vela.exe` kopyası, kurulu programların çoğu yeni ada geçince (birkaç hafta) kaldırılabilir.

## 2026-12-12 · Testler GitHub'da parçalara bölünür; sembol kontrolü her öneride değil her gün (G-430)

- **Bölme:** `VELA_TEST_PARCASI="i/n"` (tests/conftest.py) toplanan testleri sırayla n parçaya dağıtır; `test.yml` proje testlerini 2, tarayıcı testlerini 3 makinede çalıştırır. Neden: testler işlemciye bağlı (4 çekirdek dolu), tek tek hızlandırılacak büyük bir test yok (en yavaşı ~7 sn, toplamın %1'i); depo herkese açık olduğu için ek makine ücretsiz. Yerelde ayar yokken bütün testler çalışır.
- **Yapılmadı:** stratejiyi testlerde `spawn` yerine `fork`/`forkserver` ile çalıştırmak (~%15 kazanç). Program Windows'ta `spawn` kullanıyor; testler başka yoldan çalışırsa o yol sınanmamış kalır, çok iş parçacıklı süreçte `fork` da yeni ara sıra düşmeler getirir.
- **Testler arası sızıntı:** tarayıcı testlerinin sunucusu oturum boyunca açık ve dosya yollarını istek anındaki ortamdan okuyor. Sayfa kapanırken giden istek sonraki testin ortamında işlenebiliyordu. `RunningServer.wait_idle` her testin sonunda süren istek kalmayana kadar bekler. Yeni tarayıcı testi yazarken ayrıca beklemeye gerek yok.
- **Sembol kontrolü:** öneri tetikleyicisinden `src/vela/web/**` çıktı (neredeyse her öneride 6–17 dk çalışıyordu), zamanlama haftalıktan günlüğe çıktı. Bedeli: web katmanından gelen gerçek veri bozulması birleşmeden önce değil en geç ertesi sabah görünür. Mum/fiyat yolunu değiştiren öneride elle çalıştırılır.

## 2026-12-12 · Soru kutusunda yapay zeka sadece sınıflar; sayıları ve cümleleri motor verir (G-424)

- **Karar:** Tek soru kutusunda Gemini'nin işi soruyu çözmektir: kip (olay / hisse / durum), sabit katalogdan olay kodları ve (birden çok seri anılmışsa) hedef. Cevap metnini model yazmaz; ekrandaki cümleler motorun sayılarından sabit kalıplarla kurulur. Böylece "modelin yazdığı sayı motorla tutuyor mu" denetimine gerek kalmaz.
- **Model yoksa:** Soru kural tabanlı çözülür (sadece hedefin adı ya da "ne etkiler" → hisse görünümü; "şu an", "güncel" gibi kelimeler → durum) ve bu ekranda söylenir. Olay sorusu modelsiz çözülmez; hisse görünümüne düşer.
- **Hedef:** Kod BÜYÜK HARFLE ya da şirketin tam adı (G-153 kuralı), birkaç gündelik ad (dolar, altın, petrol, BIST) ya da listeden seçim. Model hedefi sadece soruda anılan seriler arasından seçebilir.
- **Haber araması varsayılan kapalı:** Durum sorusu kutu işaretlenmeden arama yapmaz (ücretli, aylık sınıra sayılır); ölçülen olaylar her zaman gösterilir. Anahtar yoksa cevap yine gelir, hata cevabın içinde yazar.
- **Deneme sayımı:** Ölçülen her olay sorusu (tür → hedef, gün başına bir kez) ve her hisse görünümü "olay" ailesiyle kayda girer; elle yazılan zincirlerin ailesini büyütmez.
- **Eski bölümler:** Zincir, Derin arama, Sektör araması, Gemini önerisi, Sert hareketler, Kayıt "Gelişmiş" düğmesinin altında; seçim saklanır.

## 2026-12-12 · Olay tahminleri ileri testte: sadece belirgin cevap yazılır, hüküm sonraki olaylardan gelir (G-425)

- **Ne:** Soru kutusunda belirgin çıkan olay → hedef cevabı (en güçlü penceresiyle) kendiliğinden kayda girer; aynı olay + hedef + pencere bir kez yazılır. Ölçümde sadece başlangıçtan sonraki olaylar sayılır; yükselme sayısı kayıt anındaki taban orana karşı tek yönlü tam binom testiyle sınanır. `tutuyor`: p < 0,05; `tutmuyor`: 30 yeni olay birikti ve fark belirgin değil; yoksa `bekliyor`.
- **Neden:** Geçmiş ölçüm aynı veriden seçildiği için iyimserdir (çok tür × pencere denenir, belirgin olan gösterilir); temiz sınama ancak cevaptan sonraki olaylarla olur. "Fark yok" cevabı bir tahmin değildir, yazılmaz. Olay seyrek olduğu için (yılda 6–7) 30 olay beklemeden de güçlü etki görülebilsin diye normal yaklaşım yerine tam binom kullanılır.
- **Bilinen sınırlar:** (1) Hüküm yavaş gelir: 30 yeni olay 4–5 yıl. (2) Durum her bakışta yeniden hesaplanır; çok tahmin ve çok bakış varken bir kısmı şansla "tutuyor" görünür (tahmin başına %5'ten fazla), bu yüzden karnede sayı olarak gösterilir, tek tek kanıt sayılmaz. (3) 30 olayda orta büyüklükte gerçek bir etkinin (ör. %38'e karşı %54) yakalanma olasılığı yaklaşık yarıdır; `tutmuyor` "etki yok" değil "30 olayda görülemedi" demektir. (4) Taban oran kayıt anında dondurulur; taban kayarsa ölçüm de kayar.

## 2026-12-12 · BoE ve BoJ faizi sadece nedensellik tablosunda; grafik göstergesi değil (G-426)

- **Ne:** `veri/faiz/GBP.csv` ve `JPY.csv` BIS'ten kurulur ve `rates_fetch` ile güncellenir. Hizalı tabloya `faiz:GBP`, `faiz:JPY` olarak girer (`external.PANEL_RATES`, `external.policy_rate`); `external.available` ve `on_bars` bunları tanımaz.
- **Neden:** (1) Kabul testi `tests/kabul/test_kabul_g135.py` `faiz:GBP`'yi "bilinmeyen dış seri" örneği olarak kullanıyor; kabul testleri değiştirilmez (`DERSLER.md`). (2) Seçilebilen seri listesine girseydi grafik göstergesi, reel faiz (Japonya TÜFE'si yok) ve çeviri işleri de gerekirdi; istenen şey olay geçmişiydi.
- **Yan etki (bilerek):** `veri/faiz`'deki dosya nakit getirisinde de kullanılır. Londra (`.L`, `^FTSE`) ve Tokyo (`.T`, `^N225`) varlıklarında boşta nakit artık BoE / BoJ faizini kazanır; önceden "faiz verisi yok" notuyla 0 sayılıyordu. Bu, TRY / EUR / USD ile aynı davranıştır; bu varlıkların backtest sonuçları nakitte kalınan dönemler kadar yükselir (BoE faizi 2023–2024'te %5 civarı; BoJ 2024'e kadar yaklaşık 0).
- **Bilinen sınırlar:** BIS bazı BoJ kararlarını yürürlük gününe yazar (olay günü bir iş günü geç). Örnek sayıları küçük: BoE 29 / 28, BoJ 8 / 6; hepsi "yetersiz". Toplantı takvimi 2026'dan önce yok: "sabit" türü geçmişte ölçülemez.

## 2026-12-12 · Jeopolitik olay geçmişi GPR endeksinin sıçrama günlerinden; olay gününe hizalı, hafta gününe göre düzeltilmiş (G-427)

- **Ne:** `jeopolitik:risk`, `jeopolitik:catisma`, `jeopolitik:tehdit` türlerinin geçmiş örnekleri, Caldara ve Iacoviello'nun günlük jeopolitik risk endeksinin (toplam, eylem, tehdit) kendi son bir yılının en uç %2'lik günlük sıçramasıdır (`sharp.TAIL`, `sharp.WINDOW`; `sert_*` türleriyle aynı kural). Gazete günü D'nin değeri D−1 iş gününe yazılır; her değer aynı hafta gününün önceki 52 değerinin medyanına oranlanır (`gpr.weekday_adjusted`, sadece geçmiş). Cevapta bu türlerin "vekil ölçü" olduğu yazılır (`events.proxy_note`).
- **Neden:** (1) Yağız'ın seçimi (12.12): önce GPR, sonra GDELT. GPR tek küçük dosyadır (310 KB), 1999'dan beri vardır ve akademik olarak belgelidir; GDELT olay dosyaları onlarca GB'dir. (2) Olay gününe hizalama: olay tabanlı ölçüm "o gün ne oldu, hedef ne yaptı" diye sorar (pencere olaydan önceki kapanıştan başlar); gazete ertesi gün yazdığı için gazete gününe yazılsaydı tepki bir gün önce görünürdü. Denetim: 11 Eylül 2001 sıçraması 12 Eylül gazetesindedir. (3) Hafta günü düzeltmesi: düzeltmesiz tanımda 182 olayın 128'i pazartesiydi (cumartesi gazetesi az haber taşır, salı gazetesi normale döner); bu, olayı değil takvimi ölçerdi. z-skorlu sağlam bir seçenek de denendi (bilinen 11 şoktan 9'unu yakaladı, oran yöntemi 10'unu); daha basit olan seçildi. (4) Tanım fiyat etkisine bakılmadan sabitlendi; etki ölçümü sonra yapıldı (seçim yanlılığı olmasın diye).
- **Bilerek:** Bu sütunlar "o gün bilinen değer" sözleşmesine uymaz (değer ertesi sabah, dosya bir haftaya kadar geç gelir). Bu yüzden `propose.EXTERNAL_PREFIXES`'e eklenmedi: zincir aramasına, soru kutusunun sütun listesine, strateji formülüne ve grafik göstergesine girmez; sadece olay kütüphanesi okur. İleri testte (G-425) jeopolitik bir tahminin yeni olayları veri geldikçe sayılır: dosya haftada bir yenilenir ve kurulu programa yeni sürümle girer (faiz ve makro dosyaları gibi).
- **Bilinen sınırlar:** (1) Vekil ölçü: haber yoğunluğu sıçraması tek tek seçilmiş olay değildir; "eylem" endeksi savaş ile terör saldırısını ayırmaz. (2) Düzeltmeden sonra da pazartesi (47) ve cuma (42) fazlası var (gün başına 34 beklenir); cuma fazlası gürültüdür, olayların yaklaşık onda biri. (3) Kaynak geçmişi düzeltebilir; dosya her güncellemede yeniden kurulur. (4) Gerçek veride bu türlerin günlük yön olasılığına belirgin etkisi çıkmadı (99 ölçümde 2 tek başına belirgin, şansla beklenen 1,7); "etki yok" değil, "bu tanım ve bu örnekle (n ≈ 100–180) yaklaşık 12 puandan küçük fark görülemiyor" demektir. Büyüklük (getirinin boyu, oynaklık) ölçülmedi: motor yön olasılığını ölçer. (5) Kurulu programda son olaylar ancak yeni sürüm kurulunca görünür.

## 2026-12-12 · Bulunan haberler kalıcı kayıtta; aynı hedef 24 saat içinde yeniden aranmaz (G-470)

- **Ne:** Her haber araması `haber-kayit.jsonl`'a bir satır olarak eklenir ve silinmez. Önbellek (`guncel-durum.json`) takvim günü yerine aramadan sonraki 24 saat geçerlidir; cevap aramanın zamanını gösterir, "Yeniden ara" 24 saati beklemeden yeni arama yapar (aylık sınıra sayılır).
- **Neden:** Yağız'ın isteği (12.12): bulunan haberler kayda geçsin, token harcanmasın, güncellik için tarih yazılsın. Takvim günü (UTC) kuralında 23:50 ve 00:10'daki iki soru iki arama harcıyordu; 24 saat kuralı bunu önler. Kalıcı kayıt ayrı dosyadır, çünkü önbellek süresi dolanı siler; kayıt ise ileride `sirket:*` ve `jeopolitik:yaptirim` gibi bugün geçmişi olmayan türlerin geçmişi olabilir.
- **Saklanan:** aramanın zamanı (UTC), hedef, model, arama sorguları, kaynak adı ve bağlantıları; haber başına tür, başlık, modelin tek cümlelik özeti, haberin tarihi, kaynak adı. Haber metni saklanmaz (G-421 kuralı).
- **Bilinen sınırlar:** (1) 24 saat içinde çıkan yeni haber kayıttan dönen cevapta görünmez; arama zamanı bu yüzden her cevapta yazar. (2) Kaynak bağlantıları Google'ın yönlendirme adresleridir ve zamanla çalışmaz olur; kalıcı olan kaynağın adıdır. (3) Kayıt YZ çıkarımıdır: yanlış sınıflanmış haber de kayda girer; olay kütüphanesine geçmiş olarak alınmadan önce doğruluk ölçülmelidir (kapsam dışı). (4) Tekilleştirme hedef + tür + haber tarihiyledir: aynı gün aynı türden iki ayrı haber tek satır görünür. (5) Kayıt hedefe özeldir: THYAO için bulunan TCMB haberi GARAN sorusunda yeniden aranır.

## 2026-12-12 · Olay etkisinde ikinci ölçü: büyük hareket sıklığı; tanım sonuçlara bakılmadan sabitlendi (G-471)

- **Ne:** Her olay türü → hedef ölçümünde yön yanında "büyük hareket" sıklığı da ölçülür. Büyük hareket: D−1 kapanışından D+gün kapanışına hareketin mutlak değeri, hedefin D'den önce bitmiş son 252 penceresinin en büyük %10'u içinde (`analog.BIG_TAIL`, `sharp.WINDOW`). Hükümler: "buyuk" / "kucuk" / "fark yok" / "yetersiz". Pencereler ve örnek sınırı (30) yönle aynıdır.
- **Neden:** Yağız'ın seçimi (12.12). Jeopolitik ve faiz olaylarında yön ölçümü bir şey göstermedi (G-427); bu tür olayların yönü değil oynaklığı değiştirmesi akla yatkın bir varsayımdı ve ölçülmeden bilinemezdi.
- **Tanım neden böyle:** (1) Eşik hedefin kendi son bir yılına göredir: sabit bir yüzde (ör. %3) sakin ve oynak hedefleri, sakin ve oynak dönemleri karıştırırdı; kayan eşikte taban oran her hedefte yaklaşık %10'dur ve oynak dönemde kümelenen olaylar tek başına "büyük" çıkmaz (test: 20 denemede en çok 2 yanlış alarm). (2) Eşik sadece bitmiş pencerelerden hesaplanır (gün + 1 kaydırma); tablonun başı tek başına aynı sonucu verir (test). (3) %10 ve üç pencere gerçek veriye bakılmadan seçildi ve sonra değiştirilmedi; ayarlanabilir yapılmadı (ayar = ek deneme).
- **Şans düzeltmesi:** Tek soruda yön ve büyüklük ayrı ailelerdir (her biri üç pencere, Bonferroni × 3): büyüklüğün eklenmesi eski yön hükümlerini değiştirmez. Hisse görünümünde bütün tür × pencere × ölçü satırları tek Benjamini-Hochberg ailesidir (346 ölçüm). Bilinen yan etki: aileye çok sayıda gerçek büyüklük etkisi girince BH eşiği gevşer; gerçek veride yön bulguları azalmadı (ör. S&P 500'de 5 → 6, THYAO'da 3 → 4; kütüphane de bu arada büyüdü).
- **Yanlış alarm denetimi:** Sıçramalı bir hedef (günlerin %2,5'inde ±%6) ve ilgisiz olaylarla 150 sahte tabloda p < 0,05 oranı: büyüklükte %4,3 / %3,3 / %2,7 (1 / 5 / 20 gün), yönde %4,7 / %3,0 / %2,0. Test nominal ya da tutucu.
- **Gerçek veri (11.12 tablosu):** Jeopolitik risk / çatışma / tehdit: 9 hedef × 3 pencere × 3 tür = 81 ölçümün hiçbiri belirgin değil (tepki penceresinde ortalama %11,6–11,8, taban %10,6); n ≈ 100–180 ile yaklaşık 8 puandan küçük fark görülemez (tahmin). Faiz kararları: hepsi yetersiz. Sert piyasa hareketleri: hedef başına 6–12 tür belirgin, çoğu sadece tepki penceresinde (aynı gün birlikte hareket). Olay günü dışarıda bırakılınca da günlük büyük hareket oranı 5–10 gün boyunca tabanın yaklaşık iki katı kalıyor (VIX sert yükseliş → S&P 500: olay günü %73, sonraki günler %22–27, taban %10,5): bu bilinen oynaklık kümelenmesidir, yön bilgisi değildir; ekrandaki notta yazar.
- **Bilinen sınırlar:** (1) Pencere olay gününü içerir: 5 ve 20 günlük "kalıcılık" olay gününün kendi hareketinden gelebilir; olay gününü dışarıda bırakan pencere eklenmedi (kapsam dışı). (2) "kucuk" hükmünün gücü düşüktür: taban %10 iken 100 örnekte sıfıra yakın oran gerekir. (3) Büyüklük tahminleri ileri testte yön tahminlerinden ayrı satırdır (`measure`); alanı olmayan eski satırlar yön sayılır. (4) Hisse görünümü süresi 0,5 sn'den yaklaşık 1,8 sn'ye çıktı (ölçüm sayısı iki katı).

## 2026-12-12 · "Sonraki günler" penceresi D+1 kapanışında başlar ve kendi ailesinde düzeltilir (G-472)

- **Ne:** Her olay türü → hedef ölçümüne ikinci bir bölüm eklendi (`after`): yön ve büyük hareket, D+1 kapanışından 1, 5 ve 20 işlem günü sonrasına. Olay günü (D) ve ertesi gün (D+1) bilerek dışarıdadır.
- **Neden:** Yağız'ın seçimi (12.12). Tepki penceresi (D−1 → D+gün) olay gününün hareketini içerir; G-471'de "büyük hareket" bulgularının çoğu aynı gün birlikte hareketti ve "olay bilindikten sonra ne olur" sorusunu cevaplamıyordu.
- **Neden D kapanışı değil D+1 kapanışı:** Tabloda saat yok. ABD seansındaki sert hareket ya da kapanıştan sonra açıklanan karar, daha erken kapanan borsalarda (BIST, Londra, Tokyo) ancak ertesi gün fiyatlanır; pencere D kapanışında başlasaydı bu ilk tepki "sonrası" sayılırdı. D+1 kapanışında ilk tepki her borsada bitmiştir; bu aynı zamanda en kısa tepki penceresinin (D−1 → D+1) bittiği yerdir, yani iki bölüm üst üste binmez. Bedeli: aynı saat dilimindeki olay–hedef çiftlerinde bir gün kaybedilir. Olayın saatine göre borsa bazında başlangıç kapsam dışı (olay başına saat verisi yok).
- **Şans düzeltmesi:** Tek soruda sonraki günlerin altı ölçümü (iki ölçü × üç pencere) tek ailedir (Bonferroni × 6); hisse görünümünde sonraki günlerin bütün satırları kendi Benjamini-Hochberg ailesidir (`tests_after`). İlke: yeni ölçü eklemek eski cevapları değiştirmez (kayda yazılmış tahminler yeniden üretilebilir kalır). Denendi: tek ortak ailede (692 ölçüm) BIST 100, THYAO ve S&P 500'de birer yön bulgusu düşüyor, sonraki günlerde ise tepki ailesinin güçlü bulgularına yaslanan üç sınırda yön bulgusu çıkıyordu; ayrı ailede bunlar çıkmıyor.
- **Tanım sonuçlardan önce mi:** Pencere başlangıcı (D+1), süreler (1 / 5 / 20) ve eşik (G-471 ile aynı %10) ölçümden önce seçildi. Açık not: G-471'de olay gününden sonraki günlerin günlük büyük hareket oranlarına bir tanı olarak bakılmıştı (oynaklık kümelenmesi görülmüştü); bu parçanın ölçüsü o tanıya göre ayarlanmadı.
- **Gerçek veri (11.12 tablosu):** Yön: 6 hedefin hiçbirinde hiçbir olay türü belirgin değil. Büyük hareket: sadece sert piyasa günlerinden sonra (S&P 500: 6 tür, AAPL: 3, BIST 100: 2; THYAO, GARAN, altın: 0), hepsi en çok D+1 → D+2 penceresinde, oran %20–28 (taban %10). Tanı: bu oranın çoğu hedefin kendi oynaklık kümelenmesi. VIX sert yükselişi → S&P 500: olaydan sonra %26,1 (n = 165); olay yok ama S&P 500'ün kendisi tepki penceresinde sert oynamışsa %22,8 (n = 623). Hedef olay gününde sert oynamadıysa bile oran tabanın üstünde (S&P 500 sert düşüşü → BIST 100: %16,7, n = 138, taban %10,2; tek bakış, düzeltilmemiş). Jeopolitik: 3 tür × 9 hedef × 6 = 162 ölçümden 1'i belirgin (çatışma → Brent, sonraki 5 gün %21,1, taban %11,1, düzeltilmiş p = 0,027); 27 ayrı ailede %5 hata payıyla beklenen yanlış bulgu yaklaşık 1,4.
- **Bilinen sınırlar:** (1) Sonraki günlerdeki büyük hareket, olayın değil oynak dönemin belirtisi olabilir (ortak neden); ekrandaki not bunu söyler; hedefin kendi oynaklığına göre düzeltilmiş karşılaştırma kapsam dışı. (2) 20 günlük pencerede olaylar seyreltildiği için örnek çoğu türde 60'ın altındadır. (3) İleri testte "sonraki" tahminler ayrı satırdır (`yon_sonra`, `buyukluk_sonra`); bir olay türü için en çok dört tahmin birikebilir. (4) Hisse görünümünün süresi hedef başına yaklaşık 1,9 sn.

## 2026-12-12 · Seri listelerinde arama: liste kutusu kalır, önüne arama kutusu gelir (G-473)

- **Ne:** Nedensellik sayfasındaki her seri listesinin (`<select>`) önüne küçük bir arama kutusu eklendi (`select-search.js`, `searchable(select)`). Yazdıkça eşleşmeyen seçenekler `hidden` olur, ilk eşleşen seçilir ve "change" olayı çıkar.
- **Neden:** Yağız'ın isteği (12.12): liste 1.300'den fazla seri içeriyor, kaydırarak seçmek yavaş.
- **Neden özel açılır menü değil:** Listeyi okuyan kod (`select.value`, "change" dinleyicileri, `setColumns`) ve tarayıcı testleri (`select_option`) hiç değişmeden çalışmaya devam eder; klavye ve ekran okuyucu davranışı tarayıcınınki olarak kalır. Bedeli: sonuçlar yazarken açılır liste olarak görünmez, seçilen seri liste kutusunda görünür; daralan listeyi görmek için kutuya tıklamak gerekir.
- **Kurallar:** Arama hem görünen adda hem kodda yapılır; kelimelerin hepsi geçmelidir; Türkçe harfler ve büyük-küçük harf sadeleşir. Kodu ilk kelimeyle başlayan seçenek öne alınır ("thy" → THYAO; yoksa adında "thy" geçen ilk seri seçilirdi). Eşleşme yoksa seçim değişmez, kutu uyarı rengine döner. Liste yeniden doldurulunca (tablo yenilenince) arama silinir. Seçim başka yerden değişip seçili seri gizli kalmışsa (örnek soru, "Zincire aktar") ya da aramanın eşleşmesi yoksa, listeye gelindiğinde arama silinir ve bütün liste döner (kod incelemesi bulgusu).
- **Bilinen sınırlar:** (1) `option.hidden` Chromium tabanlı görünümlerde (uygulamanın penceresi WebView2, tarayıcıda Chrome/Edge) çalışır; Safari gizlemeyi uygulamaz, orada sadece "ilk eşleşen seçilir" kısmı işler. (2) Kısa aramada ilk eşleşen istenen olmayabilir ("sp" → kodu SP ile başlayan ilk seri); doğrusu için birkaç harf daha ya da listeden seçim gerekir. (3) Başka sayfalardaki listelere eklenmedi.

## 2026-12-12 · Haberden zincir: model kurar, motor etiketler; zincire olasılık verilmez (G-474)

- **Ne:** Soru kutusunda ikinci düğme "Zincir kur". Yazılan gelişme (öncül) ve, arama açıksa, bulunan haberler Gemini'ye verilir; model en çok üç zincir kurar ve her zinciri ölçülebilir bir tahminle bitirir (seri, yön, 1 / 5 / 20 işlem günü). Motor her adımı etiketler ve adımın katalogda karşılığı varsa o olay türünün tahmin edilen serideki geçmiş etkisini ölçer (`news_chain.build`).
- **Neden:** Yağız'ın asıl isteği (12.12): "Netanyahu'nun oylarının zayıfladığını, bu durumda savaşın sakinleşeceğini, sonucunda petrolün düşeceğini anlayabilen bir sistem". Kart seçimi: "Zincir + ileri puanlama".
- **Neden zincir olasılığı yok:** Ara adımların (siyasi sonuçlar) geçmiş kaydı yok; olasılıkları bilinmediği için çarpım yapılamaz. Modelin yazacağı bir yüzde ölçüm gibi görünürdü ama uydurma olurdu; bu yüzden istemde sayı yazması yasak ve şemada olasılık alanı yok. Ekrandaki tek sayılar: ölçülen adımın geçmiş oranı ve tahminin taban oranı (hiçbir şey bilmeden o yönün sıklığı).
- **"Ölçüldü" ne demek:** Sadece "bu olay türü olduğunda tahmin edilen seri geçmişte ne yaptı" (tahminin süresindeki tepki penceresi; `analog.event_effect`, tür içinde Bonferroni). Adımın gerçekleşeceğini ya da zincirin doğru olduğunu göstermez; not bunu söyler. Ölçülen (tür, seri) çifti olay sorusuyla aynı deneme kaydına bir kez yazılır.
- **Neden kural tabanlı yedek yok:** Olay sorusunda model sadece sınıflar, yokluğunda kural çalışır. Zinciri ise ancak model kurabilir; cevap vermezse ya da biçime uymazsa hata döner, zincir uydurulmaz.
- **Neden ayrı düğme:** Soru sınıflayıcısına dördüncü kip eklemek her soruda yanlış kipe düşme riskini artırırdı; zincir her seferinde bir model çağrısıdır ve kullanıcının isteğiyle başlamalı.
- **Karşı senaryo:** İstem, zincirlerden birinin öncül doğru olsa da beklenen sonucun neden gerçekleşmeyebileceğini anlatmasını ister (zorunlu değil). Amaç tek yönlü ikna edici hikâyeyi dengelemek.
- **Yeni olay türü `jeopolitik:yumusama`:** "Savaş sakinleşir" adımının ölçülebilmesi için. Tanım: toplam GPR serisinin kendi son bir yılının en uç %2'lik günlük düşüşü; bir sıçrama olayından sonraki üç iş günü içindeki düşüş sayılmaz (o, haber yoğunluğunun sönmesidir). Açık not: tanımdan önce ham sert düşüş günlerine bakılmıştı (yaklaşık %42'si bir sıçramanın 1–3 gün sonrasıydı; Brent'te 72 ölçümden hiçbiri belirgin değildi); "sönme" günlerinin çıkarılması o gözleme dayanır, sonuçları iyileştirmek için ayarlanmadı.
- **Gerçek veri (11.12 tablosu):** Yatışma: 104 gün (2000-12 … 2026-07, yılda ortanca 4). Altı hedefte (Brent, BIST 100, S&P 500, altın, THYAO, USD/TRY) tepki ve sonraki gün pencerelerinin hiçbirinde belirgin fark yok; Brent 20 günde %55,2 yükseldi (n = 58), taban %54,7. Hisse görünümünde tür eklenince hedef başına ölçüm 346'dan 352'ye çıktı; altı hedefin beşinde eski hükümler aynı, THYAO'da sınırdaki bir bulgu (ABD büyümesi yükseldi → yön) düştü.
- **Kod incelemesi düzeltmeleri:** Taban oran tahmin edilen yönün oranıdır (değişmeyen günler "düştü" sayılmaz); serinin geçmişi süreden kısaysa oran boş kalır (NaN cevabı bozuyordu); sadece haberlerden kurulan zincirde habere dayanmayan ilk adım "öncül" değil "YZ çıkarımı" etiketini alır.
- **Bilinen sınırlar:** (1) Gerçek Gemini çağrısı denenmedi (bulutta anahtar yok); modelin şemaya uyumu ve zincir kalitesi Yağız'ın bilgisayarında görülecek. (2) İkna edici ama yanlış zincir riski: ara adımlar doğrulanamaz. (3) Geriye dönük sınama yapılamaz (model geçmişi bilir); yöntemin değeri ancak G-475'in ileriye dönük sayımıyla anlaşılır. (4) Yatışma türü zayıf bir vekildir: gerçek bir ateşkes ya da barış haberini ayırt etmez.

## 2026-12-12 · Neden olayı o yönde gerçek bir hareket ister; yön listesi seriye göre adlandırılır (G-476)

- **Ne:** `step.event` (getiri / fark olayı) artık uç dilim koşuluna ek olarak değerin o yönde gerçekten hareket etmesini ister (`value < 0` ya da `value > 0`). Zincir, Sektör araması ve Derin arama bölümlerinde nedenin yön listesi seçilen seriye göre adlandırılır.
- **Neden:** Yağız sordu (12.12): "Neden'i ilk listeden seçiyoruz, sonraki listede sadece bu ikisi var". Bakınca hata çıktı: faiz ve aylık makro serilerinde fark çoğu gün sıfırdır, son bir yılın %10'luk dilimi de sıfır olur ve "değer ≤ eşik" koşulu değişmeyen her günü olay sayar. Gerçek tabloda TCMB faizi "sert düşüş": 2.983 günün 2.965'i, TÜFE: 6.777 günün 6.620'si. Bu serilerle kurulan zincirlerde neden "hemen her gün" olduğu için sonuç anlamsızdı.
- **Neden böyle bir koşul:** Tek satırlık ve ilkesel: uç bir düşüş en azından bir düşüştür. Seri türüne göre ayrı kod yolu gerekmez; fiyat serilerinde eşik zaten sıfırdan uzaktır ve olay günleri değişmez (testi var; gerçek tabloda Brent 512 / 472, BIST 100 655 / 659 gün, önceki sayılarla aynı).
- **Sonuç (gerçek tablo):** TCMB faizi 27 indirim / 18 artırım, Fed 11 / 21, ECB 11 / 12; TÜFE 154 düşüş / 157 yükseliş; ABD işsizliği 132 / 98. Faiz kararlarında örnek 30'un altında: zincirler çoğunlukla "yetersiz" çıkar; bu doğru cevaptır.
- **Kayıttaki eski zincirler:** Nedeni basamaklı seri (faiz, makro) olan eski denemeler yeniden ölçüldüğünde yeni tanımı kullanır ve hükmü değişebilir; eski hükümleri zaten anlamsızdı. Nedeni fiyat serisi ya da takvim olayı olanlar etkilenmez.
- **Etkilenmeyenler:** Olay kütüphanesi ve Soru kutusu (faiz ve makro türleri orada zaten değişim günlerinden kurulur); sert piyasa hareketleri ve jeopolitik türler (sürekli seriler).
- **Bilinen sınırlar:** (1) Dış serilerin listedeki adı hâlâ kodudur ("faiz:TRY"). (2) Aylık makro serisinde "düştü" yeni açıklanan değerin öncekinden düşük olmasıdır; beklentiye göre sürpriz ölçülmez. (3) Kur gibi bazı fiyat serilerinin eski yıllarında değişmeyen günler çoksa uç dilim eşiği sıfıra yaklaşabilir; o günler artık olay sayılmaz (doğru davranış).

## 2026-12-12 · Almanca arayüz: aynı sözlük düzeni, sabit finans terimleri (G-450)
- **Karar:** Almanca, İngilizceyle aynı yöntemle gelir (metinler kodda Türkçe, `i18n/de.json` yerinde değiştirir). de.json
  en.json ile birebir aynı anahtarları taşır; test eksik/fazla anahtarı yakalar, yeni İngilizce metin eklenince Almancası da gerekir.
- **Terimler (tutarlılık testi var):** Backtest, Forward-Test, Rendite, Drawdown, Sharpe/Sharpe-Ratio, Deflated Sharpe,
  Walk-Forward, KGV (F/K), KBV (PD/DD), Kennzahlen, Kausalität, Kette, Basisrate, Zufallskorrektur, Buy & Hold, Papierhandel,
  Strategiewerkstatt, Marktübersicht, Einstellungen; hitap "du".
- **Sayılar:** Almancada ayraçlar Türkçeyle aynı (1.234,5); sadece yüzde işareti boşlukla sona geçer ("44,8 %").
- **Neden:** Ayrı bir çeviri altyapısı (i18next vb.) gerekmedi; mevcut yapı 3. dili tek dosya ve birkaç satırla taşıyor.

## 2026-12-12 · Zincir tahminlerinin karnesi: sadece ana tahmin, üst üste binmeyen pencereler, sıkı kıyas (G-475)

- **Karar:** Haberden kurulan her zincirin son tahmini kayda geçer, ama karneye sadece her cevabın ilk zinciri girer. Aynı seride bir öncekinin penceresi kapanmadan başlayan tahmin sayılmaz. Tutan sayısı, her tahminin kayıt anında dondurulan kıyasına (bütün geçmişin ve son beş yılın taban oranından yüksek olanı) karşı tek yönlü tam testle (Poisson-binom kuyruğu) sınanır. 30 ana tahminin süresi dolmadan hüküm verilmez.
- **Neden:** (1) Modelden karşı senaryo da isteniyor; ikinci ve üçüncü zincir çoğu kez ana zincirin tersini söyler, hepsi sayılsa isabet kendiliğinden %50'ye çekilir ve hiçbir zaman fark görünmezdi. Bu yüzden istem modele zincirleri en olasıdan başlayarak sıralatır ve sıra kayda yazılır. (2) Aynı soruyu art arda sormak ya da her gün aynı seriye tahmin kurmak bağımsız kanıt üretmez; pencereler üst üste bindiği için aynı fiyat hareketi tekrar tekrar sayılırdı. (3) Sadece bütün geçmişin taban oranıyla kıyaslanınca yükselen piyasada hep "yukarı" diyen rastgele tahminler gerçek tabloda %12 "taban oranı geçiyor" çıkıyordu (beklenen en çok %5); yüksek olan oranla %4'e iniyor, rastgele yönde %1.
- **Bilinen sınırlar:** Ayrı serilerin aynı günlerdeki pencereleri bağımsız sayılır; birlikte hareket eden serilerde (ör. S&P 500 ve BIST 100) p iyimser kalabilir. Ölçüm ertesi iş gününün kapanışında başladığı için haberin aynı gün fiyatlanan kısmı tahmine yazılmaz (bilerek: tahmin, yazıldığı gün görülen hareketle şişirilemesin). Değişmeyen fiyat "tutmadı" sayılır. Güç düşük: taban %50 iken 30 tahminde 20 isabet gerekir; gerçek isabet %60 ise fark %29, %70 ise %73 olasılıkla görünür. Aynı seride 5 günlük 30 ana tahmin yaklaşık 7 ay sürer; farklı serilere yayılırsa daha kısa.

## 2026-12-12 · İleri test sekmesi yerine çapraz test; şans hesabı etkin sembol sayısıyla (G-540)
- **Karar:** "İleri test" sekmesi arayüzden kalktı; yerine Strateji fikirleri'nin sağında "Çapraz test". Karne ve kağıt işlem ekranları silindi, sunucu kodu ve kayıtlar kaldı (Yağız kartı 12.12 16:39 UTC: "Arayüzden kaldır, veriyi sakla"). Açık kağıt takipleri `js/paper-background.js` ile arka planda yazılmaya devam eder. Zincir karnesi Nedensellik sayfasında zaten var.
- **Şans hesabı:** Yenme ölçüsü toplu testle aynı (Sharpe > al-tut Sharpe). Aynı piyasadaki semboller bağımsız değil: tek yönlü binom, sembollerin günlük fazla getirilerinin ortalama korelasyonuyla küçültülmüş etkin sayıyla (n / (1 + (n − 1)ρ)) hesaplanır. Düz hesap (her sembol bağımsız) şansı olduğundan küçük gösterirdi.
- **Keşif evreni:** Fikrin bulunduğu semboller sayılmaz (strateji onlara uydurulmuştu), ayrıca gösterilir. Sadece geliştirme dönemi; her sembol bir deneme olarak kaydedilir.

## 2026-12-12 · Haber kaynağı: genel arama yerine haber sitelerinin RSS başlıkları, tek çağrıda ön eleme (G-477)

- **Karar (Yağız):** Güncel haberler varsayılan olarak haber sitelerinin kendi RSS akışlarından okunur (CNBC, MarketWatch, Investing.com, Bloomberg HT, AA ekonomi). Gemini numaralı başlıkları tek çağrıda tarar ve önemli olanları sabit olay türlerine çevirir. Google aramalı yol (ücretli anahtar) seçenek olarak kalır.
- **Neden:** Google araması ücretli anahtar ister ve arama başına sayılır; RSS ücretsizdir ve ücretsiz anahtarla çalışır. Kaynak seçimi kullanıcının elindedir (hangi sitelerin başlığı okunuyor belli). Sayfa kazınmaz: sadece sitenin kendi yayımladığı akış, sadece başlık, bağlantı ve zaman.
- **Sınırlar:** (1) Tarama hedeften bağımsızdır (genel gündem); bir şirkete özel haber RSS'te çıkmayabilir, onun için Google yolu ya da şirket bildirimleri (KAP) gerekir. (2) Başlıktan türe çeviri YZ çıkarımıdır; haberin metni okunmaz (bağlantının okunması G-478). Başlık yanıltıcıysa tür de yanlış olur. (3) Akış adresleri bulut ortamından denenemedi; Investing.com otomatik istekleri engelleyebilir. Okunamayan kaynak arayüzde adıyla yazılır, diğerleri kullanılır. (4) Basın kaynakları başlık arşivine (`data/news.py` kaydı, saatlik gizli arşiv) eklenmedi: orası resmi kurum ve şirket bildirimleri içindir; basın başlıklarının arşivlenmesi ayrı bir karar ister. (5) API'de `news_source` verilmezse eski davranış (Google) sürer; arayüz varsayılan olarak "rss" gönderir.

## 2026-12-12 · Önemli başlığın sayfası okunur, metin saklanmaz; sadece kaynağın kendi sitesi açılır (G-478)

- **Karar (Yağız):** RSS taramasında önemli bulunan başlıkların ilk 5 tanesinin sayfası analiz anında açılır; düz metnin ilk 3.000 karakteri ikinci bir Gemini çağrısına gider ve olay türü ile tek cümlelik özet buna göre kesinleşir. Sayfa metni hiçbir yere yazılmaz (önbellek, haber kaydı, günlük).
- **Neden:** Başlık çoğu kez yönü ya da büyüklüğü söylemez ("Faiz Oranlarına İlişkin Basın Duyurusu"); tür yanlış seçilirse geçmiş etki yanlış olay türünden okunur. 5 sınırı: ücretsiz anahtarda istem boyu (en çok ~15.000 karakter) ve bekleme süresi (sayfalar birlikte okunur, her biri en çok 15 sn).
- **Güvenlik:** Bağlantılar dış kaynaktan gelir. Sadece http(s) ve akışın kendi sitesindeki (ya da alt alanındaki) adres açılır; yönlendirme de bu sitelerin dışına çıkamaz (yerel ağ adresine istek atılamaz). Sayfa metni istemde veri olarak işaretlidir; modelin cevabı yine sadece listedeki kodlar ve tek cümle özet olabilir.
- **Sınırlar:** (1) Ücret duvarı aşılmaz: metin 200 karakterden kısaysa "okunabilir metin yok" sayılır ve başlıkla yetinilir (Bloomberg HT ve Investing'de sık olması beklenir; ölçülmedi). (2) Metin çıkarma basittir (`<article>` ya da `<p>`); betikle dolan sayfalar okunamaz. (3) Teyit çağrısı düşerse tarama düşmez, satırlar "sadece başlık" kalır. (4) Tarama başına Gemini çağrısı 1'den 2'ye çıkar (sayfa okunabildiyse). (5) Gerçek siteler bulut ortamından denenemedi; kaç sayfanın okunabildiği tarama satırında görünür.

## 2026-12-12 · Üç bölüm: Sektör ve Makro tabloları tek düzeltme ailesi, en çok 12 olay türü (G-479)

- **Karar (Yağız):** İlişki istatistiği → Soru üç hazır bölüme ayrılır: Sektör (kararlar ve haberler sektörleri nasıl etkilemiş), Makro (genel piyasa göstergeleri), Hisse (kullanıcının seçtiği hisse). Serbest soru kutusu ve zincir kipi kalır.
- **Karar (Claude):** (1) Sektör ve Makro tablosunda bütün satırlar (olay türü × seri × 1/5/20 gün, yön ve büyüklük) tek Benjamini-Hochberg ailesidir; "sonraki günler" ölçümü ikinci ailedir (hisse görünümündeki kuralın aynısı, `stock_view._correct`). (2) Birlikte ölçülen olay türü en çok 12'dir (`sections.MAX_TYPES`); haberden çıkan türler önce gelir, sığmayanlar adıyla yazılır ve tek tek seçilebilir. (3) Sektör bölümü tek piyasa ister ("bütün piyasalar" seçeneği yok). (4) Bölümler haber için sadece RSS taramasını kullanır (hedefe bağlı Google araması burada anlamsız; arama sayacı harcanmaz). (5) Hisse bölümü soruyu yorumlamaz: kip "güncel durum" olarak zorlanır, model çağrılmaz; altına hisse görünümünün tamamı eklenir. (6) Bir serinin kendi sert hareketi o seriye karşı ölçülmez. (7) Her tablo deneme kaydına bir kez yazılır (aile "olay", kaynak bölüm adı, gün başına bir kez).
- **Neden:** Tablo büyüdükçe şansa bağlı "belirgin" satır sayısı artar; satırları ayrı ailelere bölmek bunu gizler. 12 sınırı: gerçek tabloda 11 olay türü × 13 BIST sektörü 858 ölçüm ve 6 sn; 118 sektörün hepsi 7.748 ölçüm ve 48 sn sürdü ve düzeltme o boyutta küçük etkileri tamamen siler.
- **Gerçek veride (12.12):** BIST 13 sektör × 11 olay türü: 15 belirgin satır. 13'ü dolar/TL sert yükselişidir: 13 sektörün hepsinde "büyük hareket" (aynı gün birlikte oynama), yön farkı yalnız Banka'da (yükselme %35,7, olağan %52,0, n=126). Kalan 2 satır Almanya güven verisi düşüşüdür (iş dünyası güveni → Gıda: %35,5, olağan %50,8, n=155; tüketici güveni → Holding: %42,8, olağan %55,7, n=159); açık bir mekanizması yok, şans ya da takvim çakışması olabilir (858 ölçümde düzeltmeden sonra beklenen yanlış bulgu payı %5). NYSE 27 sektör: 1.782 ölçümde belirgin satır yok. Makro: 522 ölçümde 3 belirgin (dolar/TL sert yükseliş → BIST 100 yükselme %37,5, olağan %53,9, n=128). Faiz kararı türleri n<30 olduğu için ölçülmez (TCMB indirimi n=29).
- **Sınırlar:** (1) Aynı piyasanın sektörleri birlikte hareket eder; bir olayda birçok sektörün belirgin çıkması bağımsız kanıt değildir (not arayüzde yazar). (2) Belirgin çıkanların çoğu piyasa hareketi türleridir (dolar, VIX, petrol sert hareketi); haber türü olayların (şirket, jeopolitik) geçmiş örneği ya yoktur ya azdır. (3) Tepki penceresi olaydan önceki kapanıştan başlar: aynı gün birlikte hareket nedensellik kanıtı değildir. (4) Gerçek RSS taraması ve gerçek Gemini çağrısı bulut ortamından denenemedi.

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
