# Adiutorius

![Adiutorius logosu](src/vela/web/static/logo.svg)

Programın eski adı Vela (12.12'de değişti; "Vela" ABD'de finans yazılımında tescilli), daha önce Strateji Laboratuvarı. Kurulu eski Vela.exe kendiliğinden Adiutorius.exe'ye geçer; veri klasörü taşınır (G-414). (Depo adı `vela`; eski `strateji-lab` adresi GitHub tarafından yönlendirilir). Yatırım stratejilerini toplayan, kaydeden ve geçmiş veride test eden bir araştırma sistemi.

## Ne işe yarar

Adiutorius, bir yatırım fikrinin **geçmiş veride gerçekten işe yarayıp yaramadığını** ölçen Windows programıdır. Al-sat tavsiyesi
vermez, emir göndermez; amaç, bir stratejinin şansa mı yoksa gerçek bir etkiye mi dayandığını olasılıklarla göstermektir.
Veriler Yahoo Finance'ten (gecikmeli, kişisel kullanım) ve resmi kaynaklardan gelir.

![Adiutorius açılış ekranı](docs/ekran/acilis.png)

### 1. Grafik, göstergeler ve strateji testi

Sembol arayıp mum grafiğini açarsınız; göstergeler, çizim araçları, TL/USD/EUR para birimi ve haber işaretleri grafikte durur.
Altta strateji kodunu (ya da hazır şablonu) yazıp **Test et**'e basarsınız: sonuç maliyet ve kayma dahil, al-tut ile karşılaştırılarak çıkar.
Grafikteki işaretler o günün önemli haberlerini gösterir.

![Grafik ekranı: mum grafiği, haber işaretleri, strateji editörü ve izleme listesi](docs/ekran/grafik.png)

### 2. Strateji fikirleri (yapay zeka)

Bir istek yazarsınız ("emtialarda trend takip eden stratejiler bul"). Yapay zeka aday stratejiler yazar; Adiutorius bunları
geçmiş veride test eder. Her deneme sayılır ve "şans eseri iyi çıkma" olasılığı (deflated Sharpe) düzeltilir; son dönem
final testi için saklı kalır.

![Strateji fikirleri: adaylar, Sharpe, deflated Sharpe ve karar](docs/ekran/strateji-fikirleri.png)

### 3. Çapraz test

Bir sembolde iyi görünen strateji başka sembollerde de çalışıyor mu? Aynı kodu seçtiğiniz listelerin (BIST 30, DAX 40, S&P 500…)
her sembolünde ayrı ayrı test eder ve al-tut ile karşılaştırır; özet tablo "şansa uymuş olma" olasılığını verir.

![Çapraz test: liste özeti ve sembol sonuçları](docs/ekran/capraz-test.png)

### 4. İlişki istatistiği (neden-sonuç)

"X olursa Y ne yapar?" sorusunu geçmişteki benzer olaylardan ölçer: faiz, petrol, VIX, haber olayı gibi nedenlerin sektörlere ve
hisselere etkisini, olağan günlerle karşılaştırarak tabloya döker. Sonuç bir tepki ölçümüdür; nedensellik kanıtı ya da
yatırım tavsiyesi değildir.

![İlişki istatistiği: olayların sektörler üzerindeki geçmiş etkisi](docs/ekran/iliski-istatistigi.png)

### 5. Tahmin karnesi

Kurduğunuz zincirlerin tahminleri kaydedilir ve süresi dolunca gerçekleşenle karşılaştırılır; tahminlerin kaçı tuttuğu,
hiçbir şey bilmeden beklenenle birlikte görünür.

![Tahmin karnesi: bekleyen, tutan ve tutmayan tahminler](docs/ekran/tahmin-karnesi.png)

### 6. Haber arşivi

Dünya ve Türkiye haber sitelerinden ve resmi kurumlardan başlıklar toplanır; her başlık bir kez sınıflanır (olay türü, bölge,
önemli mi). Arşivde arayıp süzebilir, önemli olayları grafikte işaretli görebilirsiniz.

![Haber arşivi](docs/ekran/haber-arsivi.png)

Bunların yanında tarayıcı (formülle ya da yazıyla hisse tarama), finansallar (oranlar, çeyreklik, benzer şirket karşılaştırması),
makro seriler, piyasa bakışı, sektör gezgini, portföy ve faktör testleri, ekonomik takvim, alarmlar ve ileri test de vardır.
Arayüz Türkçe, İngilizce ve Almanca. Ayrıntılı hedef `HEDEF.md`'de, mimari ilkeler `YOL_HARITASI.md`'de.

## Kurulum

Windows'ta, bir kez:

1. **En son sürümü bulmak:** [Son sürüm sayfasını](https://github.com/yagiz-demir1/vela/releases/latest) açın. Sayfa her zaman
   en yeni sürümü gösterir (ana dala her kod değişikliği eklendiğinde yeni sürüm kendiliğinden yayımlanır).
2. **İndirmek:** sayfanın altındaki **Assets** bölümünde `Adiutorius.exe` dosyasına tıklayın. Listedeki `Vela.exe` eski adla
   yayımlanan kopyadır (eski kurulumların kendiliğinden geçişi için); yeni kurulumda `Adiutorius.exe`'yi indirin.
3. **Açmak:** dosyaya çift tıklayın. Python ya da başka bir şey kurmanız gerekmez. Windows "Windows bilgisayarınızı korudu"
   derse: **Ek bilgi → Yine de çalıştır** (program imzalı değil).
4. İlk açılışta program kendini `%LOCALAPPDATA%\Programs\Adiutorius` klasörüne kurar, masaüstüne ve Başlat menüsüne
   **Adiutorius** kısayolunu ekler. Sonra hep bu kısayolla açın.

Her açılışta son sürüme bakılır; yeni sürüm varsa kendiliğinden kurulur, yani bir daha indirmeniz gerekmez. Uygulama kendi
penceresinde açılır ve sadece bu bilgisayardan erişilir. Kapatmak için pencereyi kapatın.

## Kaldırma

- Masaüstündeki ve Başlat menüsündeki **Adiutorius** kısayolunu silin.
- Programı silin: `%LOCALAPPDATA%\Programs\Adiutorius` klasörü.
- Verileri de silmek isterseniz (indirilen fiyatlar, izleme listeleri, çizimler, stratejiler, anahtar dosyası):
  `%LOCALAPPDATA%\Adiutorius` klasörü. Saklamak istediklerinizi önce başka bir yere kopyalayın
  (Ayarlar → Yedekleme de kullanılabilir).
- Eski, klasörden kurulan sürüm (13.12'ye kadar; artık güncellenmez ve açılmaz): indirdiğiniz proje klasörünü ve
  masaüstündeki eski kısayolu silin. Adiutorius ilk açılışında o klasördeki verileri kendi klasörüne kopyalar;
  silmeden önce Adiutorius'u bir kez açın.

## Geliştirme ve testler

Geliştirme ortamı (Mac/Linux): `bash araclar/gelistirme_kurulum.sh`.

Bütün testleri çalıştırmak için:

```bash
python -m pytest                          # proje testleri (tarayıcı testleri dahil; Chrome yoksa atlanır)
python -m pytest .github/kontrol -q       # kontrol betiklerinin testleri
```

- Tarayıcı testleri (`tests/tarayici/`) Playwright ile bilgisayardaki Chrome'u kullanır (`pip install -r requirements-test.txt`).
  GitHub'da atlanamaz (`VELA_TARAYICI_ZORUNLU=1`).
- Kabul testleri (`tests/kabul/`) görevden önce yazılır; görevin kodu yokken kendini atlar, görev bitince atlama kaldırılır.

## Otomatik işler (GitHub Actions)

Saatler UTC'dir (Berlin kışın +1, yazın +2). Hiçbiri ana dala doğrudan yazmaz; değişiklik önerisi açar ya da
`kayit/` veri dallarına yazar.

| İş akışı | Ne zaman | Ne yapar |
|---|---|---|
| Testler | her öneride ve ana dala her eklemede | bütün testler (tarayıcı ve JavaScript testleri dahil) |
| Windows programı | kod ana dala eklenince; elle | `Adiutorius.exe`'yi oluşturur, Windows'ta dener, sürüm (Release) olarak yayımlar |
| Endeks listeleri | hafta içi 05:17 | endeks bileşenlerini kaynaklardan okur; fark varsa öneri açar (kendiliğinden birleşmez) |
| Sembol kontrolü (gerçek veri) | her gün 06:23; sembol listesi ya da veri katmanı değişince | her sembol gerçek veriyle açılıyor mu; bilinen sorunlar `.github/kontrol/bilinen_sorunlar.csv`'de |
| Makro veri ve faizler | pazartesi ve ayın 20'si 06:23 | enflasyon, makro seriler, politika faizleri, jeopolitik risk; fark varsa öneri açar |
| Ekonomik takvim | hafta içi 06:41 ve 18:41 | faiz kararları ve veri açıklamalarını `kayit/takvim` dalına yazar |
| GDELT olay sayıları | pazartesi 07:41 | günlük siyasi olay sayıları; fark varsa öneri açar |
| İleri günlük | hafta içi 22:17 | sabit stratejilerin o günkü sinyalini `kayit/ileri` dalına ekler (sanal portföy) |
| Veri tetikleyicisi | 10 dakikada bir | gizli `vela-veri` deposundaki vadesi gelmiş veri işini başlatır |
| Yedek | her eklemede ve pazar 04:23 | ana dalı ve `kayit/` dallarını gizli yedek deposuna kopyalar |
| Gerçek veri kontrolü | elle | ayrı deneme |

## Kullanım

### Arayüz (web)

Yeni web arayüzü (grafik, izleme listesi; TradingView benzeri):

```bash
python -m vela.web          # http://127.0.0.1:8000 açılır; sadece bu bilgisayardan erişilir
```

Windows'ta kurulu Adiutorius aynı arayüzü kendi penceresinde açar.

### Strateji fikirleri (yapay zeka)

"Strateji fikirleri" sekmesi araştırma sayfasını açar. İsteği yazarsın (ör. "BIST30'da trendi takip eden
stratejiler bul"); Gemini aday stratejiler yazar. Her aday sadece geliştirme döneminde test edilir. Final dönemi
her aday için bir kez açılır.

Gemini anahtarını sen eklersin; anahtar sadece bilgisayarında kalır ve depoya girmez:

1. `anahtarlar.env` adlı bir metin dosyası oluştur. Yeri: `%LOCALAPPDATA%\Adiutorius` (kaynak koddan
   çalışırken depo klasörü). Anahtar yokken araştırma sayfası dosyanın tam yolunu gösterir.
2. İçine şu satırı yaz: `GEMINI_API_KEY=...` (Google AI Studio'daki ücretsiz anahtarın).
3. İsteğe bağlı: ücretsiz kota dolunca ücretli anahtara geçilsin diye `GEMINI_UCRETLI_API_KEY=...` satırını da ekle.
4. Uygulamayı yeniden başlat.

Haber arşivi (isteğe bağlı): Nedensellik → "Başlıkları güncelle" gizli `vela-veri` deposundaki saatlik başlık arşivini
de indirsin diye aynı dosyaya `VELA_VERI_ANAHTARI=...` satırını ekle. Anahtar GitHub → Settings → Developer settings →
Fine-grained tokens'tan, sadece `vela-veri` deposu ve "Contents: Read-only" izniyle oluşturulur.

---

Daha fazla bilgi için `HEDEF.md` dosyasını inceleyebilirsiniz.
