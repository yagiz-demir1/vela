# Adiutorius

![Adiutorius logosu](src/vela/web/static/logo.svg)

Programın eski adı Vela (12.12'de değişti; "Vela" ABD'de finans yazılımında tescilli), daha önce Strateji Laboratuvarı. Kurulu eski Vela.exe kendiliğinden Adiutorius.exe'ye geçer; veri klasörü taşınır (G-414). (Depo adı `vela`; eski `strateji-lab` adresi GitHub tarafından yönlendirilir). Yatırım stratejilerini toplayan, kaydeden ve geçmiş veride test eden bir araştırma sistemi.

## Neler var

Grafik ve göstergeler, formülle ya da Python'la strateji yazma ve geçmiş veride test (maliyet, kayma, sabit final
dönemi, kayan pencere, Monte Carlo), tarayıcı, portföy ve faktör testleri, finansallar, makro seriler, ilişki
istatistiği (nedensellik), haberler ve ekonomik takvim, ileri test ve kâğıt işlem. Arayüz Türkçe, İngilizce ve
Almanca. Ayrıntılı hedef `HEDEF.md`'de, mimari ilkeler `YOL_HARITASI.md`'de.

## Kurulum

Windows'ta, bir kez:

1. **İndirmek:** [son sürüm sayfasından](https://github.com/yagiz-demir1/vela/releases/latest) `Adiutorius.exe` dosyasını indirin.
2. **Açmak:** dosyaya çift tıklayın. Python ya da başka bir şey kurmanız gerekmez. Windows "Windows bilgisayarınızı korudu"
   derse: **Ek bilgi → Yine de çalıştır** (program imzalı değil).
3. İlk açılışta program kendini `%LOCALAPPDATA%\Programs\Adiutorius` klasörüne kurar, masaüstüne ve Başlat menüsüne
   **Adiutorius** kısayolunu ekler. Sonra hep bu kısayolla açın.

Her açılışta son sürüme bakılır; yeni sürüm varsa kendiliğinden kurulur. Uygulama kendi penceresinde açılır ve sadece
bu bilgisayardan erişilir. Kapatmak için pencereyi kapatın.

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

### Komut Satırı (CLI)

Bir stratejiyi belirli bir varlık için test etmek:

```bash
python -m vela.run --ticker THYAO.IS --strategy ma_crossover --start 2024-01-01
```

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
