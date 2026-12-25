# Sembol listesinin kaynakları

`semboller.csv`'deki endeks bileşenleri bu kaynaklardan alındı. Endeksler her çeyrek yeniden düzenlenir. 29.11.2026'ya kadar liste elle güncellendi; o günden sonra haftalık otomatik kontrol değişiklikleri öneri olarak getirir (aşağıda "Otomatik güncelleme").

Bugünkü bileşenleri geçmişe uygulamak hayatta kalma yanlılığı yaratır (`HEDEF.md`, bilinen sınırlar).

## BIST 30 (elle: 1 Ekim–31 Aralık 2026 dönemi)

- Borsa İstanbul, "BIST Pay Endeksleri Dönemsel Değişiklikleri" (21.09.2026, duyuru 15598): bu dönemde DSTKF çıktı, TRMET girdi.
- Önceki dönemin 30 payı: haberkenti.com, "BIST 30 hisseleri hangileri? 2026 güncel BIST 30 listesi" (9 Eylül 2026 itibarıyla).
- Bir sonraki değişiklik 1 Ocak 2027'de (Borsa İstanbul aralık ortasında duyurur).

## DAX 40 (elle: 27.11.2026)

- boerse-express.com, "Alle 40 DAX-Werte" (kapanış 27.11.2026).
- Son değişiklikler (STOXX / Deutsche Börse):
  - 22.06.2026: Hochtief girdi, Porsche SE çıktı.
  - 22.09.2025: GEA ve Scout24 girdi, Sartorius ve Porsche AG çıktı.
  - Aralık 2025, Mart 2026 ve Eylül 2026'da DAX değişmedi.
- Bir sonraki inceleme 3 Aralık 2026 (geçerlilik 21 Aralık 2026).

## NASDAQ-100 (elle: 29.11.2026)

- 100 şirket; Alphabet'in iki hisse sınıfı (GOOGL, GOOG) ayrı sayılır.

- stockanalysis.com, "NASDAQ 100 Index Stocks List" (29.11.2026'da okundu).
- Nasdaq duyurularıyla karşılaştırıldı:
  - Yıllık yenileme (22.12.2025): ALNY, FER, INSM, MPWR, STX, WDC girdi.
  - 20.01.2026: WMT, AZN yerine girdi.
  - 20.04.2026: SNDK, TEAM yerine girdi.
  - 18.05.2026: LITE, CSGP yerine girdi.
  - 22.06.2026 çeyrek değişikliği: ALAB, CRWV, NBIS, RKLB, TER girdi; CHTR, CTSH, INSM, VRSK, ZS çıktı.
  - Temmuz 2026: SpaceX (SPCX) "hızlı giriş" kuralıyla girdi.
  - Honeywell Aerospace (HONA) bölünmeyle girdi.
  - Eylül 2026 çeyrek değişikliğinde giren ya da çıkan olmadı.
  - 09.10.2026: MRNA, WBD yerine girdi.
- 2026'dan beri her çeyrek (mart, haziran, eylül) ve aralıkta değişebilir.

## Yeni ülke ve sektör endeksleri (24.12.2026, G-1510)

19 endeks ve 5 kur (`HKD=X`, `KRW=X`, `TWD=X`, `INR=X`, `BRL=X`) Yahoo'dan, elle eklendi. Yalnız endeksin fiyatı vardır, üye listesi yoktur.
SDAX, TecDAX ve Bovespa performans endeksidir (temettü dahil). Ölçüm ve sınırlar: `KARARLAR.md`, 24.12.2026.

## Borsa fonları, yeni endeksler ve kurlar (25.12.2026, G-1570, G-1571)

- **Fonlar** (`asset_class` ve grup `fon`): ABD borsalarındaki 78 fon, Yahoo'dan. Kapanış temettü dahil düzeltilir. `sector` sütunu fonun türüdür (Endeks, Ülke, Sektör, Emtia, Tahvil, Döviz, Oynaklık, Strateji).
- Petrol, gaz ve tahılda sürekli vadelinin (`CL=F` …) yerine `USO`, `BNO`, `UNG`, `CORN`, `WEAT`, `SOYB` kullanılabilir: sözleşme geçişinin maliyeti fonun fiyatının içindedir.
- `OSEBX.OL` ve `^NZ50` performans endeksidir (temettü dahil).
- **Endeksler**: 13 ülke ve ABD endeksi, 4 oynaklık ölçüsü (`^VIX3M`, `^MOVE`, `^OVX`, `^GVZ`; alınıp tutulamaz).
- **Kurlar**: 8 dolar kuru, 8 çapraz kur. ECB'nin kurlarıyla karşılaştırılıp tek günlük hatalar düzeltilir.
- Ölçüm, elenenler ve sınırlar: `notlar/2026-12-25-g1570-yeni-araclar.md`.

## BIST 100, MDAX, S&P 100, FTSE 100, Nikkei 225 (07.12.2026)

Beş liste 07.12.2026'da otomatik güncelleme betiğiyle (aşağıda) ilk kez dolduruldu; kaynak sayfalar o gün
GitHub'ın sunucusundan okundu. Adlar ve sektörler sonra elle düzeltildi.

- BIST 100 = 100 pay (BIST 30'un hepsi içinde). MDAX = 50 pay. FTSE 100 = 100 pay. Nikkei 225 = 225 pay.
- S&P 100 = 101 menkul kıymet (Alphabet iki sınıf). 35'i NASDAQ-100'de de var: tek satır, iki etiket
  (`NASDAQ100;SP100`). Diğer 66 satır NYSE'dedir (`group` = `nyse`).
- Yahoo kodları: Londra `KOD.L` (kaynaktaki `BT.A` → `BT-A.L`, `RR.` → `RR.L`), Tokyo `NNNN.T` (harfli kod da var:
  `285A.T`), ABD'de nokta tire olur (`BRK.B` → `BRK-B`).
- **Londra fiyatları peni cinsindendir** (1 sterlin = 100 peni; Yahoo "GBp" der). Listede para birimi `GBP` yazar;
  getiri hesabı bundan etkilenmez (oran aynıdır), ama grafikteki fiyat penidir. Üç hisse sterlinle fiyatlanmaz ve
  listede kendi parasıyla yazar: `CPG.L` ve `IHG.L` dolar, `MTLN.L` euro (23.12.2026, G-1068).
- GBP ve JPY için `veri/faiz/` dosyası henüz yok: "boştaki para faiz kazanır" varsayımında bu hisselerde nakit
  getirisi 0 sayılır ve sonuçta not olarak yazılır.
- Coca-Cola Europacific Partners iki satırdır: `CCEP` (NASDAQ, USD) ve `CCEP.L` (Londra, peni).

## S&P 500 ve geçmiş üyelik (11.12.2026, G-361, G-362)

- S&P 500 = 503 menkul kıymet; tek seferlik `araclar/gecmis_uyelik.py` ile GitHub'ın sunucusunda dolduruldu (betik iş bittiği için 13.12'de silindi; git geçmişinde) (günlük endeks
  kontrolünün kodu). 152'si zaten listedeydi (S&P 100, NASDAQ-100): tek satır, birden çok etiket. 351 yeni satır
  NYSE sayılır (`group` = `nyse`); sektör Nasdaq şirket özetinden.
- Geçmiş üyelik (`veri/endeks_degisiklikleri.csv`): S&P 500 1996'dan beri (github.com/fja05680/sp500, MIT;
  ardışık tam listelerin farkı), DAX 2000'den beri (Wikipedia (de) değişiklik tablosu, CC BY-SA 4.0). fja05680'in
  son listesi 18.08.2026; sonraki 9 giriş Wikipedia'daki eklenme günüyle, 9 çıkış o aralıktaki ilk giriş günüyle
  (21.09.2026; gerçek günü kaynakta yok) yazıldı. Kod değiştiren 28 şirket (FB → META, ANTM → ELV …) Wikipedia'daki
  eklenme gününden beri yeni koduyla üye; eski kodun kaydı silindi. DAX'ta Yahoo kodu bilinmeyen eski üyeler
  `KOD-YOK:<ad>` koduyla yazıldı (fiyatı yok sayılır; liste her gün 30/40 şirket).
- Eski üyeler: Yahoo'da üye olduğu dönemle çakışan fiyatı olan 130 şirket (S&P 500 124, DAX 6) katalogda
  etiketsiz satırdır; hiçbir listede görünmez, toplu testte sadece üye olduğu günlerde pozisyon alır. Sektörü
  Yahoo'dan. Kodu bugün başka şirkete ait 9 eski üye (ör. GENZ, CCU, EP; `REUSED_CODES`) elle çıkarıldı. Fiyatı
  bulunamayan ~570 eski üyenin kaydı dosyada kalır; toplu test sayısını not eder.
- DAX'ın eski üyeleri (G-996, 23.12.2026): Xetra'dan çıkmış Wirecard (`WDI.HM`), Covestro (`1COV.HM`) ve
  KarstadtQuelle'nin (`ARO.HM`) fiyatı Yahoo'da Hamburg borsasından gelir (hacmi Xetra'nınkinden çok küçüktür); eski
  Metro AG bugünkü Ceconomy'dir (`CEC.DE`). `LIN.DE` 2018-10-29'dan beri Linde plc'dir, öncesi atılır
  (`loader.FIRST_DAY`). 2013'ten beri fiyatı olmayan tek gerçek üye eski Linde AG'dir (2018-10-31'e kadar); 2012 ve
  öncesinde MAN, Postbank, Hypo Real Estate, Altana, Schering, Epcos, HypoVereinsbank, Degussa, Dresdner Bank,
  Mannesmann, VIAG ve Veba eksik.
- BIST 30 ve BIST 100'ün geçmişi (G-995, 23.12.2026): 2017-07-01'den beri Borsa İstanbul'un KAP duyuruları; 2000-04 ile
  2017-06 arası tahmin (yöntem ve isabet: `KARARLAR.md`). Eski üyelerin satırları etiketsizdir; ad ve sektör KAP'tan,
  borsadan çıkmış 42 hissede (`symbols.DELISTED_BIST`) elle yazıldı. Kod değişiklikleri yeni kodla tutulur (KOZAL → TRALT,
  KOZAA → TRMET, IPEKE → TRENJ, YAZIC → AGHOL, GUSGR → TURSG, KERVT → BESLR, DGKLB → DGNMO, EFORC → EFOR). İttifak
  Holding'in (`ITTFH.IS`) fiyatı bulunamadı.
- Hayatta kalma yanılgısının ölçümü: `KARARLAR.md` (2026-12-11; BIST: 2026-12-23).

## Endeksler, emtialar, dövizler

Yahoo Finance kodları:
- Endeksler: `XU100.IS`, `XU030.IS`, `^GDAXI`, `^NDX`, `^GSPC`.
- Ek endeksler (07.12): `^DJI`, `^RUT`, `^VIX`, `DX-Y.NYB` (dolar endeksi), `^STOXX50E`, `^MDAXI`, `^FTSE`,
  `^N225`, `XBANK.IS`. `^FTSE` GBP, `^N225` JPY cinsindendir.
- ABD tahvil getirileri (07.12; yüzde cinsinden getiri, fiyat değil): `^IRX` (13 hafta), `^FVX` (5 yıl), `^TNX` (10 yıl), `^TYX` (30 yıl).
- Vadeli emtialar: `GC=F`, `SI=F`, `PL=F`, `CL=F`, `BZ=F`, `NG=F`, `HG=F`, `ZW=F`, `ZC=F`.
- Dövizler: `USDTRY=X`, `EURTRY=X`, `GBPTRY=X`, `EURUSD=X`, `GBPUSD=X`, `JPY=X` (USD/JPY; yen → dolar çevrimi için),
  `USDCHF=X`, `AUDUSD=X`, `USDCAD=X`, `USDCNY=X` (G-894). `USDJPY=X` eklenmedi: `JPY=X` ile aynı kur.

Vadeli kontratlarda kontrat devirlerinde fiyat sıçrayabilir (`HEDEF.md`).

## Otomatik güncelleme (G-080)

`.github/workflows/endeks-guncelle.yml` hafta içi her gün `.github/kontrol/endeks_guncelle.py` ile listeleri okur; fark
varsa `altyapi/endeks-…` dalında öneri açar (kendiliğinden birleştirilmez).

| Liste | Birinci kaynak | İkinci kaynak | Yeni şirketin sektörü |
|---|---|---|---|
| BIST 30 | KAP, Endeksler (kap.org.tr/tr/Endeksler) | Mynet Finans | Şirket adındaki belirgin sözcük, KAP Sektörler; bankalar addan |
| DAX 40 | onvista, DAX bileşenleri | Wikipedia (de), DAX | Wikipedia (de), "Branche" |
| NASDAQ-100 | Nasdaq (api.nasdaq.com, NASDAQ-100 listesi) | stockanalysis.com | Nasdaq şirket özeti (Sector, Industry) |
| BIST 100 | KAP, Endeksler | Mynet Finans | BIST 30 ile aynı |
| MDAX | onvista, MDAX bileşenleri | yok (Wikipedia'daki tabloda sembol yok) | Wikipedia (de), "Branche"; şirket adına göre eşlenir |
| S&P 100 | Wikipedia (en), S&P 100 | yok | Nasdaq şirket özeti; alınamazsa Wikipedia'daki GICS sektörü |
| S&P 500 | Wikipedia (en), List of S&P 500 companies | yok | S&P 100 ile aynı |
| FTSE 100 | Wikipedia (en), FTSE 100 Index | Hargreaves Lansdown (hl.co.uk) | Wikipedia'daki ICB sektörü |
| Nikkei 225 | Nikkei, bileşen sayfası (indexes.nikkei.co.jp) | Nikkei ağırlık dosyası (ay sonu) | Nikkei'nin sanayi sınıfı |

- STOXX'un (DAX'ın resmî sağlayıcısı) sayfası otomatik isteklere kapalı (403); bu yüzden DAX'ta birinci kaynak onvista.
- Akıl kontrolü: BIST 30 = 30, BIST 100 = 100, DAX 40 = 40, MDAX = 50, NASDAQ-100 = 100–110, S&P 100 = 100–103,
  S&P 500 = 500–510, FTSE 100 = 100–101, Nikkei 225 = 225 kıymet; bir seferde kurulu listenin üçte birinden fazlası
  değişmez. Tutmazsa dosyalar değişmez, iş akışı kırmızı olur.
- Sektör eşleme tablosunda olmayan sektör "Diğer" yazılır; öneride belirtilir, incelemede düzeltilir. Eşleme kaba
  olabilir (29.11 denemesi: BIST 29/30, DAX 35/40, NASDAQ 56/101 elle yazılanla aynı); incelemede bakılır.
- BIST 30'dan çıkan pay listeden silinmez, BIST 100 etiketiyle kalır; BIST 100'den de çıkarsa satırı
  etiketsiz kalır (07.12'den beri; geçmiş testlerde üye olduğu günlerde kullanılır). Diğer listelerde de böyledir.
- Yeni bir liste ilk kez doldurulurken "üçte bir" kuralı uygulanmaz (liste henüz kurulu değildir).

- Kripto (24.12.2026): Binance arşivindeki on USDT çifti (`src/vela/data/binance.py`); elle yazılır, haftalık kontrol dokunmaz.

Aşağıdaki bölümü betik yazar; elle değiştirilmez.

<!-- endeks-guncelle:başla -->
Güncel sayılar: BIST 30 = 30 pay, BIST 100 = 100 pay, DAX 40 = 40 pay, MDAX = 50 pay, NASDAQ-100 = 101 menkul kıymet, S&P 100 = 101 menkul kıymet, S&P 500 = 503 menkul kıymet, FTSE 100 = 100 pay, Nikkei 225 = 225 pay.

Otomatik değişiklikler (en yenisi üstte):
- 2026-12-21 · NASDAQ-100: +ANT, +MDLN, +GM, +HLT, +KMB, −ODFL, −MCHP, −DXCM, −CRWV, −ALNY (kaynak: Nasdaq duyurusu)
- 2026-12-21 · MDAX: +BFSA.DE, −SMHN.DE (kaynak: onvista)
- 2026-12-21 · S&P 500: +LNG, +ROIV, −ARE, −MOS (kaynak: Wikipedia (en))
- 2026-12-21 · FTSE 100: +AMC.L, −IGG.L (kaynak: Wikipedia (en))
- 2026-12-11 · S&P 500: ilk doldurma: 351 yeni satır, 152 satıra etiket (kaynak: Wikipedia (en))
- 2026-12-07 · BIST 100: ilk doldurma: 70 yeni pay (30 pay zaten listedeydi) (kaynak: KAP)
- 2026-12-07 · MDAX: ilk doldurma: 50 pay (kaynak: onvista)
- 2026-12-07 · S&P 100: ilk doldurma: 66 yeni satır, 35 NASDAQ-100 satırına etiket (kaynak: Wikipedia (en))
- 2026-12-07 · FTSE 100: ilk doldurma: 100 pay (kaynak: Wikipedia (en))
- 2026-12-07 · Nikkei 225: ilk doldurma: 225 pay (kaynak: Nikkei)
<!-- endeks-guncelle:bitir -->
