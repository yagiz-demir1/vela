# Nakit getirisi için faiz verisi

Her dosya: `date,annual_pct` — o tarihten itibaren geçerli yıllık faiz (yüzde). Backtest'te pozisyonun
kullanılmayan kısmı (nakit) bu faizi kazanır (G-051, G-052). Geçmiş satırlar 2026-11-29'a kadar elle girildi (Claude).

**Kendiliğinden güncelleme (G-128):** `python -m vela.data.rates_fetch` her pazartesi ve ayın 20'sinde
`.github/workflows/makro-veri.yml` içinde çalışır. Kaynaklar (anahtar gerekmez; GitHub makinesinden denendi):
EUR → ECB (`FM` `D.U2.EUR.4F.KR.DFR.LEV`); USD → New York Fed (efektif fon faizi tablosundaki hedef aralığı, orta nokta; okunamazsa BIS `D.US`); TRY → BIS `WS_CBPOL` `D.TR`
(TCMB politika faizi); GBP ve JPY → BIS `WS_CBPOL` `D.GB`, `D.JP` (G-426). BIS'in veri API'si okunamazsa toplu dosyası
(`data.bis.org`, `WS_CBPOL_csv_flat.zip`) kullanılır (G-1875). TRY, GBP ve JPY'nin yeni kararları ayrıca bankanın kendi
kaynağından okunur: TCMB "1 Hafta Repo" tablosu, BoE `IUDBEDR`, BoJ ana sayfası (G-1876). Var olan satırlar değişmez; sadece son tarihten sonraki kararlar eklenir ve öneri olarak
gelir. Kaynak dosyanın son gününde başka bir değer veriyorsa uyarı yazılır. Kaynak boş, eski (45 günden fazla; INR'de 120, BIS Hindistan'ı geç yayımlar)
ya da akla yatkın olmayan değer verirse o dosya yazılmaz.

USD için: Content from the New York Fed subject to the Terms of Use at newyorkfed.org (orta nokta burada hesaplanır).

| Dosya | Seri | Kaynak |
|---|---|---|
| `TRY.csv` | TCMB bir hafta vadeli repo (politika faizi) | tcmb.gov.tr → Merkez Bankası Faiz Oranları → 1 Hafta Repo |
| `EUR.csv` | ECB mevduat imkânı faizi (deposit facility, "with effect from") | ecb.europa.eu → Key ECB interest rates |
| `USD.csv` | Fed politika faizi hedef aralığının orta noktası (üst sınır − 0,125); yürürlük tarihi toplantının ertesi günü | federalreserve.gov → FOMC açıklamaları ve uygulama notları |
| `GBP.csv` | Bank of England Bank Rate (G-426; dosyanın tamamı BIS'ten, elle girilen satır yok) | BIS `WS_CBPOL` `D.GB` (kaynağı: bankofengland.co.uk → Bank Rate) |
| `JPY.csv` | Bank of Japan politika faizi (G-426; dosyanın tamamı BIS'ten) | BIS `WS_CBPOL` `D.JP` (kaynağı: boj.or.jp) |
| `CHF`, `HKD`, `KRW`, `INR`, `CNY`, `CAD`, `AUD`, `BRL` | O ülkenin politika faizi (G-1512; yeni ülke endeksleri). Dosya yoksa BIS'ten 1999'dan kurulur. Tayvan yok | BIS `WS_CBPOL` `D.CH`, `D.HK`, `D.KR`, `D.IN`, `D.CN`, `D.CA`, `D.AU`, `D.BR` |
| `SEK`, `NOK`, `DKK`, `MXN`, `ZAR`, `PLN`, `NZD` | Aynı (G-1571). Singapur yok: merkez bankası faizi değil kuru yönetir | BIS `WS_CBPOL` `D.SE`, `D.NO`, `D.DK`, `D.MX`, `D.ZA`, `D.PL`, `D.NZ` |

## Eski kararlar (`gecmis/`, G-743)

`gecmis/<PARA>.csv` aynı biçimdedir ve ana dosyanın ilk gününden **önceki** kararları taşır (1999'dan beri). Nedensellik
tablosunun `faiz:<PARA>` sütunları, nakit getirisi ve faiz / reel faiz göstergeleri (G-1033) okur (G-1031, 23.12.2026: önceden euro 2014'ten, dolar 2008'den, TL
2014'ten önce 0 sayılıyordu); hizalı tablonun reel faiz sütunları ana dosyadan okur. `python -m vela.data.rates_fetch` dosya yoksa bir kez
indirir, varsa dokunmaz. Kaynaklar: TRY → BIS `WS_CBPOL` `D.TR`; EUR → ECB; USD → BIS `D.US`
(2008'den önceki tek hedef). GBP ve JPY ana dosyaları zaten 1999'dan başlar.

**1999 öncesi (G-1033):** EUR ve USD geçmiş dosyalarının başındaki satırlar BIS'ten bir kez eklendi: EUR için Almanya'nın
politika faizi (`D.DE`, 1987-12'den 1998 sonuna; euro yoktu), USD için `D.US` (1985-09'dan; ilk aylarda günlük oynar, hedef
açıklanmıyordu). Sadece 2000 öncesi fiyatı olan endekslerin testinde kullanılır. GBP (`D.GB`, 1985-09'dan) ve JPY (`D.JP`, 1985-09'dan)
dosyaları G-1161 ile eklendi (FTSE 100 ve Nikkei 225); ana dosyaları 1999'dan başladığı için geçmişlerinde sadece bu kararlar var.

## Bilinen sınırlar

- **GBP ve JPY (G-426):** bu dosyalar gelmeden önce Londra ve Tokyo varlıklarında nakit getirisi 0 sayılıyordu ("faiz verisi yok" notuyla). Artık boşta nakit BoE / BoJ faizini kazanır; bu varlıkların backtest sonuçları nakitte kalınan dönemler kadar değişir. BoE ve BoJ faizi grafik göstergesi olarak sunulmaz; sadece nedensellik tablosunda (`faiz:GBP`, `faiz:JPY`) durur.

- Bunlar politika faizleri; bir yatırımcının gerçekten alabileceği nakit getirisi (para piyasası fonu, mevduat) biraz farklıdır.
- **TRY, Kasım 2016 – Haziran 2018:** bu dönemde TCMB fonlamayı büyük ölçüde geç likidite penceresinden (bir hafta repodan yüksek) yaptı; tablo bir hafta repo faizini (%8) gösterdiği için TL nakit getirisi bu dönemde olduğundan düşük kalır.
- **TRY, 20 Mart – 17 Nisan 2025:** bir hafta repo ihalelerine ara verilip fonlama gecelik borç verme faizinden (%46) yapıldı; tablo bu dönemde %42,5 gösterir.
- EUR 2014–2022 arasında negatif: nakit bu dönemde para kaybeder (para piyasası fonlarında da böyleydi).
- Faiz değişikliğinden sonra yeni bir karar eklenmezse son değer geçerli kalır; dosyalar her faiz kararından sonra güncellenmeli.
- **JPY:** BIS bazı BoJ kararlarını yürürlük gününe yazar (ör. 24 Ocak 2025 kararı dosyada 27 Ocak); 2001–2006 ve 2013–2016 arasındaki miktar hedefli dönemlerde politika faizi tek bir sayı değildi, BIS'in yazdığı değer kullanılır. 2000'den beri 14 değişiklik var: olay ölçümü için yetersiz.
- **INR:** BIS Hindistan'ı aylar geriden yayımlar; 4 Aralık 2026 satırı (6,00) RBI kararından elle girildi (G-1877). BIS o güne gelince uyuşmazlık varsa uyarı yazar.
- **MXN (2008 öncesi), ZAR ve NZD (1999), AUD (2008):** BIS bu dönemlerde hedefi değil günlük piyasa faizini yazar; satır sayısı bu yüzden çoktur, hepsi karar değildir.
- **GBP:** 2000'den beri 29 artırım, 28 indirim (12.12.2026); olay ölçümü eşiğinin (30) hemen altında.
- **TRY eski kararlar:** 20 Mayıs 2010'dan önce politika faizi gecelik borçlanma faiziydi; o gün bir hafta repoya geçiş seride bir artırım gibi görünür (gerçek bir sıkılaştırma değildi). Akla yatkın olmayan değerlerin (2001 krizi) olduğu günler ve öncesi alınmaz.
- **EUR eski kararlar:** 8 Ekim 2008 indirimi ve 9 Ekim 2008 koridor daraltması (mevduat faizi 3,25 → 2,75 → 3,25) alınmadı; ikincisi artırım değildi. İndirim 12 Kasım 2008 satırıyla görünür.
- **Tarihler yürürlük günüdür, açıklama günü değil:** EUR'da (ana dosya dahil) karar genellikle açıklamadan birkaç gün sonra yürürlüğe girer (ör. 7 Nisan 2011 kararı 13 Nisan satırında); USD ana dosyasında toplantının ertesi günü, USD eski kararlarda kaynağın yazdığı gün. Olay ölçümünde ilk tepki bu yüzden olay gününden önce verilmiş olabilir.

