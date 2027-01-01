# Uzun vadeli yol haritası

Ne, hangi sırayla ve neye bağlı olarak yapılacak. Hedefin kendisi `HEDEF.md`'de, kodun ilkeleri `YOL_HARITASI.md`'de, hemen
yapılacak işler `BACKLOG.md`'dedir. Durumlar 2027-01-01'de ana dalın kaynak kodundan okundu (`676d6f7`).

**Kurallar**

- Aşama 1 bitmeden Aşama 2'den, Aşama 2'nin dayandığı madde bitmeden Aşama 3'ten iş başlamaz. 0.1 adı, Aşama 1 bittikten sonra proje
  sahibinin kararıyla verilir.
- Buradaki madde görev değildir. Sırası gelince proje sahibi onaylar, `GOREV_SABLONU.md` biçiminde görevlere bölünür ve "Durum"
  satırı yeniden koddan okunur. Var olan parça yeniden yazılmaz, üstüne eklenir.
- Ayarlanan her şey (ağırlık, eşik, rejim) yalnız geliştirme döneminde seçilir; ayrılmış dönem ve deneme sayısı korunur.
- Durum: **Var** (yeni iş yok), **Kısmen** (temel var, yazılan eksik), **Yok**. Öncelik kendi aşamasının içindedir.

**Önceki sırayla birleşmesi.** 27 Aralık'taki sıra nedensellik, Pine Script, koşullu sepet, sadelik, Pine düzeltmeleriydi.
Nedensellik bitti. Kalanların ocak ve şubat tarihleri düştü; 0.1'den sonraya kaldılar. 30 Aralık kararıyla güvenilirlik aşamasının
ardından ilk iş hibrit karar sistemidir. Pine Script 31 Aralık listesinde yoktu; iptal edilmediği için 2.2 olarak duruyor.

## Aşama 1: 0.1 öncesi güvenilirlik

### 1.1 Matematiksel doğruluk ve geleceğe bakma denetimi
- **Durum:** Kısmen. Kayıtlı her strateji ve gösterge dört kesim gününde sınanıyor (`tests/test_no_lookahead.py`); çoklu deneme düzeltmesi var (`src/vela/validation/luck.py`). Veri temizleme ve maliyet hattı bu sınamanın dışında.
- **Öncelik:** Yüksek, ilk sırada.
- **Bağımlılık:** Yok. 1.2–1.5'in hangi noktayı sınayacağını bu denetim belirler.
- **Gerekçe:** Motor ya da veri geleceği görüyorsa üstüne kurulan her sonuç geçersizdir.
- **Tamamlanma:** Denetim raporundaki her "kanıtlanmış hata" düzeltildi ve düzeltmeden önce düşen bir testi var; hatalı veriyle üretilmiş eski sonuçlar işaretli; tekli test, çapraz test, karma, sanal takip ve yapay zekâ bağlantısı aynı girdide aynı sonucu veriyor.

### 1.2 Hypothesis ile otomatik uç durum testleri
- **Durum:** Yok. `requirements-test.txt` içinde değil; testler sabit örnekli.
- **Öncelik:** Yüksek.
- **Bağımlılık:** 1.1'in bulguları. Karar ve görevler teknik denetim planındadır.
- **Gerekçe:** Elle yazılan örneklerin akla gelmeyen uç durumlarını (boşluk, sıfır, eksi fiyat) kendisi arar.
- **Tamamlanma:** Teknik denetim planındaki kabul ölçütleri sağlandı; bilerek eklenen bir geleceğe bakma ve bir maliyet hatası yakalanıyor; kütüphane yalnız testte, `Velmast.exe`'de değil.

### 1.3 Piyasa takvimlerinin doğrulanması (Exchange Calendars)
- **Durum:** Kısmen. Kapanış saatleri ve bitmemiş gün kuralı var (`src/vela/data/market_close.py`); tatil ve yarım gün tablosu yok, eksik gün öteki sembollere bakılarak anlaşılıyor (`src/vela/data/health.py`).
- **Öncelik:** Yüksek.
- **Bağımlılık:** 1.1. Karar ve görevler teknik denetim planındadır.
- **Gerekçe:** Tatil ile veri kesintisi ayrılmazsa eksik gün sıfır getiri gibi görünür.
- **Tamamlanma:** Teknik denetim planındaki kabul ölçütleri sağlandı; seçilen borsaların resmî tatil ve yarım günleri örnek tabloyla birebir; döviz ve kripto kuralları değişmedi.

### 1.4 Bağımsız metrik doğrulaması (QuantStats)
- **Durum:** Yok. Metrikler elle hesaplanmış örneklerle sınanıyor (`src/vela/metrics/basic.py`); bağımsız ikinci hesap yok.
- **Öncelik:** Orta.
- **Bağımlılık:** 1.1. Karar ve görevler teknik denetim planındadır.
- **Gerekçe:** Aynı yanlış tanım hem kodda hem testte olabilir; dışarıdan bir hesap bunu gösterir.
- **Tamamlanma:** Teknik denetim planındaki kabul ölçütleri sağlandı; aynı tanımlı ölçüler tolerans içinde eşit, bilerek farklı tanımlar yazılı; kütüphane `Velmast.exe`'de değil.

### 1.5 Veri kalite kontrolü (Pandera değerlendirmesi)
- **Durum:** Kısmen. Düzeltme ve uyarı kuralları (`src/vela/data/quality.py`), veri sağlığı (`src/vela/data/health.py`) ve hazırlık karnesi (`src/vela/data/readiness.py`) var; girişte tek bir biçim şeması yok.
- **Öncelik:** Orta, bu aşamadaki kütüphanelerin sonuncusu.
- **Bağımlılık:** 1.1 ve 1.3. Karar ve görevler teknik denetim planındadır.
- **Gerekçe:** Bozuk tablo hesaba girmeden reddedilir. Mevcut kurallar aynı işi görüyorsa yeni bağımlılık gereksizdir.
- **Tamamlanma:** "Ekle" ya da "ekleme" kararı ölçümle yazıldı; yinelenen gün, boş fiyat ve hatalı aralık örnekleri raporlanıyor; geçerli istisnalar (eksi vadeli fiyat) korunuyor.

### 1.6 Performans, güvenlik ve dağıtım
- **Durum:** Kısmen. Strateji kodu ayrı süreçte çalışıyor (`src/vela/strategies/sandbox.py`), paket Windows'ta deneniyor ve güncelleme SHA-256 ile doğrulanıyor (`.github/workflows/windows-exe.yml`). Tam sürüm kilidi, bağımlılık taraması ve depo lisans dosyası yok; desteklenen Python sürümü `pyproject.toml` ve iş akışlarında farklı.
- **Öncelik:** Orta. Sürüm tutarlılığı 0.1'in şartı, hız işi yalnız ölçülmüş yavaşlıkta.
- **Bağımlılık:** 1.1–1.5 bittikten sonra son sürümde yeniden denenir.
- **Gerekçe:** Denenen sürümle kullanıcıya giden sürüm aynı olmalı.
- **Tamamlanma:** 0.1'in commit'inde bütün testler, paketleme ve açılış denemesi yeşil; bağımlılıklar kilitli; kurulu program gerçek veriyle baştan sona denendi ve yüksek önemde açık hata yok.

## Aşama 2: 0.1 sonrası

### 2.1 Hibrit karar sistemi
- **Durum:** Yok. Parçaları var: strateji birleştirme (`src/vela/strategies/combine.py`), neden ölçümü (`src/vela/causal/influence.py`). `HEDEF.md` Faz 5.
- **Öncelik:** Yüksek, 0.1'den sonraki ilk iş.
- **Bağımlılık:** Aşama 1; doğrulanmış en az bir teknik ve bir nedensel sinyal. Öngörü gücü kanıtlanmamış ilişki girmez.
- **Gerekçe:** Projenin uzun vadeli hedefi budur.
- **Tamamlanma:** Kayan pencerede ve maliyet sonrası, eşit ağırlıklı birleştirmeyi ve en iyi tek sinyali şans testini geçerek aşıyor; aşmıyorsa sonuç öyle yazılıyor ve basit birleştirme kalıyor.

### 2.2 Pine Script çevirisi
- **Durum:** Yok. TradingView kodunu okuyan bir parça bulunmuyor.
- **Öncelik:** Orta. Önceki sırada sepetin önündeydi, yeri korundu.
- **Bağımlılık:** Aşama 1. Motor değişmez.
- **Gerekçe:** Kullanıcı elindeki stratejiyi yeniden yazmadan sınar.
- **Tamamlanma:** Seçilmiş basit kodlar Python'a çevrilip elle yazılmış karşılığıyla aynı pozisyonları veriyor; desteklenmeyen her komut adıyla bildiriliyor, hiçbiri sessizce atlanmıyor.

### 2.3 Strateji sepetleri ve korelasyon analizi
- **Durum:** Kısmen. 2–8 strateji ortak hesapta, sabit ya da eşit payla çalışıyor; korelasyon tablosu, benzer çiftler, çeşitlendirme özeti ve karmanın şans olasılığı var (`src/vela/engine/multi_strategy.py`, `src/vela/web/portfolio_api.py`). Eksik: koşula göre değişen pay, haftalık ve aylık dengeleme (bugün yalnız günlük), zamana ve düşüş dönemlerine göre korelasyon, karmanın geçmişe kaydı.
- **Öncelik:** Yüksek.
- **Bağımlılık:** Aşama 1.
- **Gerekçe:** "Endeks ortalamasının üstündeyse hisse ve altın, değilse tahvil" gibi kurallar bugün kurulamıyor. Korelasyon krizde yükselebilir; tek ortalama bunu gizler.
- **Tamamlanma:** Koşullu pay ve üç dengeleme sıklığı elle hesaplanan örnekle aynı; dengelemeler arasında pay fiyatla kayıyor, maliyet yalnız işlemden kesiliyor; sepet tek aday olarak şans testine giriyor.

### 2.4 Portföy optimizasyonu ve strateji ağırlıklandırması
- **Durum:** Kısmen. Elle verilen ya da eşit pay (`src/vela/engine/multi_strategy.py`) ve tek stratejide oynaklık hedefi (`src/vela/engine/risk.py`) var. Veriden ağırlık öğrenen yöntem yok.
- **Öncelik:** Orta.
- **Bağımlılık:** 2.3.
- **Gerekçe:** Ağırlık seçimi sonucu belirgin değiştirir, ama geçmişe aşırı uymanın da en kolay yoludur. Önce ters oynaklık ve eşit risk payı, beklenen getiri tahmini isteyen yöntemler en son.
- **Tamamlanma:** Ağırlıklar yalnız o güne kadarki veriyle, kayan pencerede seçiliyor; her yöntem eşit payla yan yana, maliyet sonrası raporlanıyor; her deneme şans testine yazılıyor.

### 2.5 Piyasa rejimine göre performans
- **Durum:** Kısmen. Yükseliş, düşüş, yatay ve oynaklık kırılımı tek testte ve saatlik testte var (`src/vela/metrics/regime.py`, `src/vela/web/regime_api.py`). Toplu test, karma, faktör testi ve strateji sınavında yok.
- **Öncelik:** Orta.
- **Bağımlılık:** Aşama 1; karma için 2.3.
- **Gerekçe:** Tek rejimde kazanan strateji ortalamada iyi görünebilir. Hesap hazır, iş öteki ekranlara bağlamaktır.
- **Tamamlanma:** Aynı strateji tek testte ve tek sembollü toplu testte aynı rejim satırlarını veriyor; karmada rejimin hangi endeksten okunduğu yazıyor; az günlü rejimde sonuç yerine "yetersiz veri" çıkıyor.

### 2.6 Sermaye kapasitesi ve likidite
- **Durum:** Kısmen. Hacim ve oynaklığa göre kayma var (`liquidity_slippage`, `src/vela/engine/market_rules.py`). Hesap büyüklüğü ve emrin fiyatı oynatması hesapta yok.
- **Öncelik:** Orta. 3.3'ten önce zorunlu.
- **Bağımlılık:** 1.1 (maliyet denetimi).
- **Gerekçe:** Az işlem gören hissede iyi görünen sonuç, gerçek bir sermayeyle alınamayabilir.
- **Tamamlanma:** Hesap büyüklüğü girilince emir günlük hacmin payı olarak ölçülüyor, kayma büyüklükle artıyor; rapor getirinin al-tut'un altına indiği sermayeyi aralık olarak yazıyor; büyüklük verilmezse eski sonuç bit bit aynı.

### 2.7 Deney yönetimi ve strateji kütüphanesi
- **Durum:** Kısmen. Sonuç geçmişi, favori listeleri, kayıtlı stratejiler ve sınav kaydı var (`src/vela/results/history.py`, `src/vela/ui/saved_strategies.py`, `src/vela/research/exam_store.py`). Kod sürümü ve veri özeti yalnız deney motorunda saklanıyor (`src/vela/experiments/runner.py`), geçmiş kaydında yok; stratejinin eski sürümleri tutulmuyor.
- **Öncelik:** Yüksek.
- **Bağımlılık:** 1.1 (eski sonuçların nasıl geçersiz sayılacağı kararı).
- **Gerekçe:** Veri düzeltilince hangi sonucun eskidiği bugün kayıttan anlaşılmıyor.
- **Tamamlanma:** Her yeni kayıtta program sürümü, veri özeti ve varsayımlar var; aynı kayıt yeniden çalıştırılınca aynı sonuç ya da değişen girdinin adı çıkıyor; kayıtlı stratejinin önceki sürümüne dönülebiliyor.

### 2.8 Düzenli yatırım, temettü, yeniden dengeleme ve portföy simülasyonu
- **Durum:** Kısmen. Dönemli dengeleme yalnız faktör testinde (`src/vela/engine/factor.py`); temettü düzeltilmiş fiyatın içinde, tarihleri grafikte (`src/vela/data/corporate_actions.py`). Düzenli para ekleme, nakit temettü akışı ve temettüyü yeniden yatırma seçeneği yok.
- **Öncelik:** Orta.
- **Bağımlılık:** 2.3 (dengeleme aynı hesap olmalı); vergi için `BACKLOG.md` G-1101.
- **Gerekçe:** Uzun vadeli yatırımcının sonucu tek seferlik alımdan farklıdır; para girişi olunca toplam getiri yanıltır.
- **Tamamlanma:** Elle hesaplanan aylık yatırım örneği kuruşuna tutuyor; para ağırlıklı ve zaman ağırlıklı getiri ayrı yazılıyor; temettü iki kez sayılmıyor (düzeltilmiş ve ham fiyat yolları aynı toplamı veriyor).

### 2.9 Uzun vadeli yatırım araştırma modülü
- **Durum:** Kısmen. Ayrı modül yok; yapı taşları var: faktör testi (`src/vela/engine/factor.py`), 69 puanlık sıralama (`src/vela/engine/score.py`), açıklandığı günle bilanço (`src/vela/data/fundamentals_pit.py`), ucuzluk analizi (`src/vela/scan/valuation.py`).
- **Öncelik:** Orta, 2.8'den sonra.
- **Bağımlılık:** 2.8.
- **Gerekçe:** Parçalar ayrı ekranlarda. Uzun vade daha az bağımsız örnek demektir; ekran bu belirsizliği göstermelidir.
- **Tamamlanma:** Tek ekranda şirket seçimi, düzenli yatırım ve sonuç aralığı aynı akışta; mevcut hesaplar çağrılıyor, kopyası yok; örnek sayısı ve endeksten çıkan şirketlerin etkisi sonuçta yazıyor.

### 2.10 Performans raporları ve görselleştirme
- **Durum:** Kısmen. Rapor penceresi, aylık getiri tablosu, en büyük düşüşler, işlem listesi (`src/vela/research/report_parts.py`), Markdown raporu (`src/vela/web/static/js/report-export.js`) ve işlem CSV'si (`src/vela/web/static/js/trade-export.js`) var. Kayan Sharpe ve oynaklık, su altı grafiği ve PDF yok.
- **Öncelik:** Düşük.
- **Bağımlılık:** 1.4 (ölçü tanımları); 2.7 (raporda sürüm ve veri özeti).
- **Gerekçe:** Dönemsel bozulma tek sayıdan görülmez. Mevcut çizim koduyla yapılır, ağır grafik kütüphanesi eklenmez.
- **Tamamlanma:** Kayan ölçüler ve su altı grafiği raporda; dosya raporu ekrandaki sayılarla aynı; şans olasılığı ve veri uyarıları rapordan çıkarılamıyor.

### 2.11 Arayüz ve kullanıcı deneyimi
- **Durum:** Kısmen. Üç dil, rehber, temalar ve tek düğmeli strateji testi var (`src/vela/web/static/js/guide.js`, `src/vela/web/static/js/strategy-exam.js`). Dışarıdan kullanıcıyla ölçülmüş deneme yok.
- **Öncelik:** Orta, her maddeyle birlikte sürer.
- **Bağımlılık:** 0.1; en az üç kişilik deneme.
- **Gerekçe:** Neyin zor olduğunu tahmin yerine gözlem söyler.
- **Tamamlanma:** Kod bilmeyen üç kişiden üçü yardımsız ilk testini bitiriyor; sonuç önce tek cümlelik yargı ve şans olasılığını gösteriyor; takıldıkları her nokta düzeltildi ya da nedeni yazıldı.

## Aşama 3: Uzun vadeli hedefler

### 3.1 Çoklu veri sağlayıcısı
- **Durum:** Kısmen. Yahoo ana kaynak; kripto Binance'ten (`src/vela/data/binance.py`), eski BIST günleri ikinci kaynaktan (`src/vela/data/old_prices.py`) geliyor. Okuma tek kapıdan (`src/vela/data/loader.py`); kullanıcının sağlayıcı seçmesi ve kaynaklar arası karşılaştırma yok.
- **Öncelik:** Yüksek, bu aşamanın ilki.
- **Bağımlılık:** 1.3 ve 1.5; 2.7 (sonuçta kaynağın adı).
- **Gerekçe:** Tek kaynağın hatası ya da kesintisi bütün programı etkiliyor; canlı veri de bu kapıya bağlanır.
- **Tamamlanma:** İkinci sağlayıcı motor değişmeden takılıyor; aynı günlerin farkı raporlanıyor; iki kaynak bir seride sessizce karışmıyor; anahtar koda ve kayda yazılmıyor.

### 3.2 Canlı piyasa verisi
- **Durum:** Yok. Fiyatlar gecikmeli günlük, izleme listesi beş dakikada bir yenileniyor (`src/vela/web/quotes_api.py`).
- **Öncelik:** Orta.
- **Bağımlılık:** 3.1; verinin kullanım şartları; ücretliyse ayrı karar.
- **Gerekçe:** Yalnız gün içi takip ve 3.3 için gerekir; gün sonu stratejilerinin sonucunu değiştirmez.
- **Tamamlanma:** Gecikme ekranda yazıyor; bağlantı kopunca eski fiyat canlı gibi görünmüyor; bitmemiş mum hiçbir teste ve sinyale girmiyor.

### 3.3 Gelişmiş sanal portföy (paper trading)
- **Durum:** Kısmen. Kayıtlı strateji kapanışta izleniyor, gün içi emir, maliyet, geç kayıt ve geçmiş testle fark var (`src/vela/forward/paper.py`), sonuçlar karnede (`src/vela/forward/scorecard.py`). Ortak nakitli hesap, sepet takibi ve emir büyüklüğü yok.
- **Öncelik:** Yüksek.
- **Bağımlılık:** 2.3 ve 2.6. Canlı veri yalnız gün içi sürüm için.
- **Gerekçe:** Geçmişe uydurulmamış tek kanıt ileriye dönük kayıttır; en az 3–6 ay sürdüğü için erken başlaması kazandırır.
- **Tamamlanma:** Sepet tek nakit hesabında izleniyor; kayıt sonradan değişmiyor; aynı günlerde geçmiş testle fark günlük ve nedeniyle yazılıyor; en az üç aylık kesintisiz kayıt var.

### 3.4 Aracı kurum ve gerçek işlem
- **Durum:** Yok. `HEDEF.md` Faz 7 ve `AGENTS.md` ajanın emir gönderen kod yazmasını yasaklıyor; bu satır yasağı kaldırmaz.
- **Öncelik:** Düşük, en son.
- **Bağımlılık:** 3.2, 3.3 ve 2.6; kuralın proje sahibince yazılı değiştirilmesi ya da kodu bir insanın yazması; aracı kurumun yazılı şartları.
- **Gerekçe:** Hata doğrudan para kaybettirir; kazancı ancak sanal kayıt geçmiş testle tutarlıysa ölçülebilir.
- **Tamamlanma:** `HEDEF.md` Faz 7'nin ön koşulları sağlandı (pozisyon üst sınırı, günlük zarar limiti, acil durdurma); önce aracının deneme hesabında, kopan bağlantı ve yinelenen emir denemeleri geçti; her emir insan onaylı.

### 3.5 DuckDB'nin yeniden değerlendirilmesi
- **Durum:** Yok. Önceden vardı, G-181'de çıkarıldı. Depo dosyayı bütün okuyup tarihe göre sonra süzüyor (`src/vela/data/store.py`).
- **Öncelik:** Düşük.
- **Bağımlılık:** Ölçülmüş yavaş bir sorgu; önce mevcut PyArrow ile sütun ve tarih süzme denenir.
- **Gerekçe:** Bugün ölçülmüş bir ihtiyaç yok ve programı büyütür.
- **Tamamlanma:** Aynı sorguda bugünkü okuma, PyArrow süzmesi ve DuckDB süre, bellek ve program boyutuyla karşılaştırıldı; sonuçlar aynı; ekle ya da ekleme kararı sayılarla yazıldı.

### 3.6 Çoklu yapay zekâ sağlayıcısı (LiteLLM)
- **Durum:** Yok, bugün gerekmiyor. Program model çağırmaz; kullanıcı kendi yapay zekâsını bağlar (`src/vela/ai_link/server.py`). Yalnız haber sınıflaması tek sağlayıcıyla sunucuda çalışır.
- **Öncelik:** Düşük.
- **Bağımlılık:** Sunucuda ikinci bir sağlayıcıya gerçek ihtiyaç.
- **Gerekçe:** İhtiyaçtan önce eklenirse yalnız bağımlılık ve güvenlik riski getirir.
- **Tamamlanma:** İhtiyaç yazılı; harcama sınırı sert ve sahte sağlayıcıyla sınanmış; ücretli modele sessiz geçiş yok; masaüstü programına girmiyor.

### 3.7 Ölçeklenebilirlik
- **Durum:** Kısmen. Kişi başına ayrı kutuya yönlendiren giriş kapısı var (`src/vela/gate/app.py`); çok kullanıcılı yük ölçülmedi.
- **Öncelik:** Düşük.
- **Bağımlılık:** 2.11 ve 3.1; `HEDEF.md`'nin bugünkü "davetli birkaç kişi" kapsamının proje sahibince değiştirilmesi.
- **Gerekçe:** Kullanıcı sayısı belli olmadan yapılan ölçek işi yanlış yere harcanabilir.
- **Tamamlanma:** Hedef kullanıcı sayısı yazılı; o yükte yanıt süresi ve kişi başı maliyet ölçüldü; bir kullanıcının verisine ötekinin erişemediği testle gösterildi.

## Mimari sınır: makine öğrenmesi ayrı projedir

Makine öğrenmesi ve derin öğrenmeyle strateji üretimi bu deponun işi değildir ve buraya taşınmaz. İleride bağlanırsa öteki proje
yalnız `YOL_HARITASI.md` ilke 1'deki biçimi verir: gün gün −1 ile 1 arası pozisyon, üretildiği an ve modelin sürümü. Velmast onu
herhangi bir aday gibi sınar; model kütüphanesi Velmast'ın bağımlılığı olmaz, eğitimde ayrılmış dönem kullanılmaz.
