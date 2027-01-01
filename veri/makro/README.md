# Makro seriler (dış veri katmanı)

Enflasyon gibi dış seriler **yayın tarihiyle** saklanır; kod "o gün bilinen değeri" sorar (`vela.data.macro.as_of`),
böylece testler geleceğe bakmaz. Reel getiri (enflasyondan arındırılmış sonuç) bu serilerle hesaplanır.

## Dosyalar

- `seriler.csv`: katalog. Sütunlar: `name,title,unit,frequency,source,provider,code,lag_days,currency,older_lag`.
- `yayin_gunleri.csv`: resmî açıklama günleri (`name,period,published`); elle eklenir, kaynağı aşağıda.
- `<ad>.csv`: seri. Sütunlar: `period,value,published` (dönem, değer, yayın günü).
  Bu dosyaları **iş akışı** üretir (`.github/workflows/makro-veri.yml` → `python -m vela.data.macro_update`);
  elle sayı yazılmaz.

## Kaynaklar (anahtar gerekmez)

| Seri | Para birimi | Kaynak | Kod |
|---|---|---|---|
| `cpi_us` ABD TÜFE | USD | BLS | `CUSR0000SA0` |
| `tufe_tr` Türkiye TÜFE | TRY | OECD (COICOP 2018 akışı) | `TUR.M.N.CPI.IX._T.N._Z` |
| `cpi_de` Almanya TÜFE | EUR | OECD | `DEU.M.N.CPI.IX._T.N._Z` |
| `cpi_uk` Birleşik Krallık TÜFE | GBP | OECD | `GBR.M.N.CPI.IX._T.N._Z` |

G-352 (11.12.2026) makro seriler, hepsi OECD; ülke kodu TUR / USA / DEU / GBR (`_tr`, `_us`, `_de`, `_uk`):

| Seri | Ne | Akış (kurum, sürüm) | Gecikme (gün) |
|---|---|---|---|
| `issizlik_<ülke>` | İşsizlik oranı, %, aylık, mevsimsellikten arındırılmış | `DSD_LFS@DF_IALFS_UNE_M` (OECD.SDD.TPS, 1.0) | TR 75 (2021 öncesi 110), ABD 42, DE 65, UK 120 |
| `gsyh_<ülke>` | Reel GSYH seviyesi, çeyreklik (grafikte yıllık % büyüme olarak) | `DSD_NAMAIN1@DF_QNA` (OECD.SDD.NAD, 1.1) | TR 155 (2019 öncesi 185), ABD 125, DE 125 (2020/2. çeyrek öncesi 140, 2003/2. çeyrek öncesi 160), UK 140 |
| `is_guveni_<ülke>` | İş dünyası güveni (BCI), aylık, 100 = uzun dönem ortalaması | `DSD_STES@DF_CLI` (OECD.SDD.STES, 4.1) | 40 |
| `tuketici_guveni_<ülke>` | Tüketici güveni (CCI), aylık, 100 = uzun dönem ortalaması | `DSD_STES@DF_CLI` (OECD.SDD.STES, 4.1) | 40 |

- Dönem ayın ya da çeyreğin ilk günüdür; gecikme o günden sayılır. Yayın günü kuralı aşağıda (G-2121).
- Çeyreklik GSYH'de dönem çeyreğin ilk günüdür (2026 Ç3 → 2026-07-01).
- PMI yok: resmî ücretsiz kaynağı yok (S&P Global/ISM lisanslı); yerine OECD iş dünyası güveni (anket tabanlı, benzer yön).
- İlk dosyalar 11.12.2026'da Yağız'ın bilgisayarından aynı adreslerle indirildi (bulut ortamı OECD'ye çıkamıyor);
  sonraki güncellemeleri `makro-veri.yml` yapar.

- BLS: `https://api.bls.gov/publicAPI/v1/timeseries/data/` (POST; istek başına 10 yıl, günde 25 istek). Son 10 yıl istenir, daha eskisi
  dosyada kalır. BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov.
- OECD: `https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,<veri akışı>,1.0/<anahtar>?format=csvfile`; katalogda
  kod `<kurum>,<veri akışı>,<sürüm>/<anahtar>` yazılırsa o kurum ve sürüm kullanılır.
- Bütün adresler 06.12.2026'da GitHub makinesinden denendi; hepsi 2026-10 dönemine kadar veri veriyordu.

## Varsayımlar ve bilinen sınırlar

- **Yayın günü (G-2121):** kaynaklar bu çıktılarda yayın gününü vermez. Sıra:
  1. `yayin_gunleri.csv`'de dönem varsa resmî açıklama günü (ABD TÜFE ve işsizlik 1972'den beri her ay; ABD GSYH'de hükûmetin
     kapandığı beş çeyrek),
  2. yoksa dönem + `lag_days`; dönem `older_lag` gününden önceyse oradaki gecikme (`2021-01-01:110` = 2021 öncesi dönemler
     110 gün).
  Gecikmeler, denetlenen resmî açıklama günlerinin en geçini örter (test: `OFFICIAL`). Bu yüzden değer, TR ve DE TÜFE dahil,
  gerçek açıklamadan birkaç gün sonra görünür; önce görünmez. Resmî günü bulunamayan dönemler (Almanya GSYH 2003 öncesi,
  BK 1990'lar, ABD 1972 öncesi) için gecikme varsayımdır. Güven endekslerinin gecikmesi denetlenmedi; testte zaten kapalılar.
- **Revizyonlar:** dosyada serinin bugünkü hâli durur; geçmişte açıklanan ilk değerler değil. Mevsimsellikten
  arındırılmış ABD serisi geriye dönük küçük değişiklikler görür. Reel getiri için etkisi küçüktür; nedensellik
  testlerinde (Faz 4) ilk açıklanan değerler gerekirse kaynak değiştirilmelidir.
- **Türkiye'de neden COICOP 2018 akışı:** OECD'nin eski akışında (COICOP 1999) ve FRED'deki `TURCPIALLMINMEI`
  serisinde Türkiye 2025'te bitiyor (TÜİK 2026'da yeni sınıflamaya geçti). Yeni akış aynı baz yılıyla (2015=100) sürüyor.
  Başka bir ülke de eski akışta güncellenmeyi bırakırsa serisi eskir; o zaman reel getiri hesaplanmaz, ekranda not
  düşülür ve katalogdaki kod yeni akışa çevrilir.
- **Birleşik Krallık serisi CPIH'dir:** OECD'deki `GBR.M.N.CPI.IX._T.N._Z` anahtarı ONS'un konut maliyetlerini
  (ev sahibinin kira eşdeğeri, belediye vergisi) içeren endeksi CPIH ile örtüşüyor, manşet CPI ile değil.
  Dosyadaki yıllık oranlar: 2022-12 %9,2, 2023-12 %4,2, 2024-12 %3,5 (CPIH; manşet CPI aynı aylarda %10,5, %4,0, %2,5).
  Reel getiri GBP varlıklarda bu endeksle hesaplanır; manşet CPI gerekirse katalogdaki kod değiştirilir.
- **EUR için Almanya:** euro bölgesi ortalaması yerine Almanya TÜFE'si kullanılır (evrendeki EUR varlıklar DAX
  hisseleri; kullanıcı Almanya'da yaşıyor).
- **Eksik veride hesap yok:** seri testin sonunu kapsamıyorsa son değer ileri taşınıp enflasyon sıfırmış gibi
  gösterilmez; reel getiri hesaplanmaz.

## Günlük seriler (`gunluk/`, G-1473)

`python -m vela.data.daily_series` üretir; sütunlar `date,value`. Günün değeri programda ertesi günden itibaren bilinir.

| Dosya | Ne | Kaynak |
|---|---|---|
| `getiri_usd_2/10/30` | ABD sabit vadeli Hazine getirisi, % | Federal Reserve Board, H.15 |
| `getiri_eur_2/10/30` | Euro bölgesi AAA devlet tahvili, sıfır kuponlu, sürekli bileşik, % | European Central Bank |
| `getiri_de_2/10/30` | Almanya federal tahvili, yıllık kuponlu, % | Deutsche Bundesbank |
| `getiri_jp_2/10/30` | Japonya devlet tahvili, sabit vadeli, altı aylık bileşik, % | Ministry of Finance Japan |
| `petrol_wti`, `petrol_brent` | Spot fiyat, varil başına USD (alınıp satılamaz) | U.S. Energy Information Administration |

## Resmî açıklama günlerinin kaynakları (G-2121, okundu 01.01.2027)

- ABD TÜFE ve işsizlik: BLS arşiv listeleri (`bls.gov/bls/news-release/cpi.htm`, `…/empsit.htm`) ve 2000 öncesi için
  `bls.gov/bls/histreleasedates.pdf`. Ekim 2025 hiç yayımlanmadı.
- ABD GSYH: BEA duyuruları (1995/4, 2013/3, 2018/4, 2025/3, 2025/4).
- BK: ONS bülten tarihleri. Almanya: Destatis basın bültenleri (TÜFE nihai sonuç; GSYH ilk tahmin 30.07.2020'den beri 30,
  öncesinde 45 gün sonra). Türkiye: TÜİK bültenlerinin yayım günü.
