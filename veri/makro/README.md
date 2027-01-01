# Makro seriler (dış veri katmanı)

Enflasyon gibi dış seriler **yayın tarihiyle** saklanır; kod "o gün bilinen değeri" sorar (`vela.data.macro.as_of`),
böylece testler geleceğe bakmaz. Reel getiri (enflasyondan arındırılmış sonuç) bu serilerle hesaplanır.

## Dosyalar

- `seriler.csv`: katalog. Sütunlar: `name,title,unit,frequency,source,provider,code,lag_days,currency`.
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
| `issizlik_<ülke>` | İşsizlik oranı, %, aylık, mevsimsellikten arındırılmış | `DSD_LFS@DF_IALFS_UNE_M` (OECD.SDD.TPS, 1.0) | TR 70, ABD 40, DE 65, UK 105 |
| `gsyh_<ülke>` | Reel GSYH seviyesi, çeyreklik (grafikte yıllık % büyüme olarak) | `DSD_NAMAIN1@DF_QNA` (OECD.SDD.NAD, 1.1) | TR 155, ABD 125, DE 125, UK 140 |
| `is_guveni_<ülke>` | İş dünyası güveni (BCI), aylık, 100 = uzun dönem ortalaması | `DSD_STES@DF_CLI` (OECD.SDD.STES, 4.1) | 40 |
| `tuketici_guveni_<ülke>` | Tüketici güveni (CCI), aylık, 100 = uzun dönem ortalaması | `DSD_STES@DF_CLI` (OECD.SDD.STES, 4.1) | 40 |

- Gecikmeler 11.12.2026'da kaynakta görünen son döneme göre seçildi: o gün bilinen son dönem + gecikme ≤ 11.12 ve
  bir sonraki dönem + gecikme > 11.12 (ör. UK işsizliği: Ağustos var, Eylül yok → 105 gün). Dönem ayın/çeyreğin ilk günü.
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

- **Yayın tarihi yaklaşık:** kaynaklar bu çıktılarda sadece dönemi verir, yayın gününü vermez.
  `published = dönem + lag_days`. Aylık TÜFE için 45 gün: Ocak verisi (dönem 1 Ocak) 15 Şubat'ta biliniyor sayılır.
  Gerçekte Türkiye izleyen ayın 3'ünde, ABD ve Almanya izleyen ayın ortasında açıklar; 45 gün hepsi için temkinli taraftadır.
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
