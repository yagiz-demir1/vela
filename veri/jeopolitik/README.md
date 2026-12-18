# Jeopolitik risk endeksi (GPR), günlük

`gpr.csv`: `date,gprd,gprd_act,gprd_threat` — `date` gazetenin günüdür; 1999-01-01'den beri her takvim günü bir satır.

| Sütun | Kaynaktaki ad | Ne |
|---|---|---|
| `gprd` | `GPRD` | Toplam jeopolitik risk endeksi |
| `gprd_act` | `GPRD_ACT` | Eylemler: savaşın başlaması ya da tırmanması, terör saldırısı |
| `gprd_threat` | `GPRD_THREAT` | Tehditler: savaş, nükleer ve terör tehdidi, askeri yığınak |

**Kaynak ve atıf (Creative Commons BY):** Caldara, Dario and Matteo Iacoviello (2022), "Measuring Geopolitical Risk",
*American Economic Review*, 112(4), 1194–1225. Veri: https://www.matteoiacoviello.com/gpr.htm
(günlük dosya `data_gpr_daily_recent`; ilk indirme 12.12.2026, son gün 2026-12-07). Endeks, 10 gazetede jeopolitik
gerilimden söz eden yazıların payıdır; yazarların ölçüsüdür, Vela'nın değil. Değerler iki ondalığa yuvarlanarak
saklanır; başka değişiklik yapılmaz.

**Güncelleme (G-427):** `python -m vela.data.gpr`, `.github/workflows/makro-veri.yml` içinde her pazartesi ve ayın
20'sinde çalışır (kaynak dosyayı pazartesileri yeniler). Dosya her seferinde kaynaktan yeniden kurulur; değişiklik
öneri olarak gelir. Bağlantı sayfada yoksa, beklenen sütunlar yoksa, negatif / boş değer ya da yinelenen gün varsa,
kaynak 21 günden eskiyse ya da var olan dosyadan kısaysa dosya yazılmaz. Kaynağa sadece GitHub makinesinden
ulaşılır; program çalışırken internete çıkmaz, dosya programla birlikte gelir (son günler yeni sürümle güncellenir).

## Nasıl kullanılır

Sadece nedensellik aracının olay kütüphanesinde (`src/vela/causal/events.py`): endeksin kendi son bir yılının en uç
%2'lik günlük sıçraması bir olaydır (`jeopolitik:risk`, `jeopolitik:catisma` = eylem endeksi, `jeopolitik:tehdit`).
Hizalı tabloya `jeopolitik:gpr`, `jeopolitik:gpr_eylem`, `jeopolitik:gpr_tehdit` sütunlarıyla girer
(`src/vela/data/gpr.py` `on_event_days`):

1. **Olay gününe hizalama:** basılı gazete bir önceki günü yazar; gazete günü D'nin değeri D−1 iş gününe yazılır
   (salı gazetesi → pazartesi, cumartesi gazetesi → cuma). Pazar ve pazartesi gazeteleri kullanılmaz.
2. **Hafta günü düzeltmesi:** her değer, aynı hafta gününün önceki 52 değerinin medyanına oranlanır (100 = olağan).
   Düzeltilmezse cumartesi gazetesi hep düşük kaldığı için "sıçrama" günlerinin çoğu pazartesiye düşüyordu
   (182 olayın 128'i).

## Bilinen sınırlar

- **Vekil ölçü:** olay günleri tek tek seçilmiş olaylar değil, gazete haber yoğunluğunun sıçradığı günlerdir. Büyük
  ama beklenen gelişme sıçrama yapmayabilir; gazetelerin gündemi (ör. yıl dönümü yazıları) sıçrama yapabilir.
  Denetim: 11 Eylül 2001, 7 Temmuz 2005, 3 Ocak 2020, 24 Şubat 2022, 13 Haziran 2025 kendi günlerinde yakalanıyor
  (`tests/test_gpr.py`).
- **"O gün bilinen değer" değildir:** değer ertesi sabahın gazetesinden gelir ve dosya bir haftaya kadar geç
  yayımlanır. Bu sütunlar strateji formülüne, grafik göstergesine ya da zincir aramasına girmez; al-sat kuralına
  girdi olamaz.
- **Pazartesi ve cuma fazlası:** düzeltmeden sonra da toplam endeksin 170 olayının 47'si pazartesiye, 42'si cumaya
  düşüyor (gün başına 34 beklenir). Pazartesi fazlası beklenir (hafta sonu olayları pazartesiye yazılır); cuma
  fazlası cumartesi gazetesinin daha oynak olmasındandır: olayların yaklaşık onda biri bu gürültüden olabilir.
- **Kaynak geçmişi düzeltebilir:** dosya her seferinde yeniden kurulur; iş akışı değişen eski satır sayısını yazar.
- **Tür ayrımı kaba:** "eylem" endeksi savaş ve terör saldırısını ayırmaz; yaptırım ve seçim için geçmiş yok
  (GDELT ayrı görev).

# GDELT günlük olay sayıları (G-428)

`gdelt.csv`: `date` (UTC gün) + her kapsam için `<kapsam>_toplam` ve sınıf sayıları + `dosya`. 2015-02-19'dan beri.

**Kaynak ve atıf:** The GDELT Project (https://www.gdeltproject.org), GDELT 2.0 olay veritabanı
(http://data.gdeltproject.org/gdeltv2/; İngilizce ve çeviri akışı, 15 dakikalık dosyalar). Veri serbesttir; kullanımda
GDELT Project kaynak olarak belirtilir. Ham kayıt saklanmaz; sadece günlük sayılar.

| Parça | Tanım |
|---|---|
| Kök olay | `IsRootEvent = 1` (haberin ana olayı); gün = kaydın GDELT'e girdiği UTC günü (`DATEADDED`) |
| Sınıflar (CAMEO) | `protesto` kök 14, `tehdit` kök 13, `yaptirim` temel 163, `catisma` kök 18/19/20, `yumusama` temel 087 |
| Kapsamlar (olay yeri, FIPS) | `dunya` hepsi; `tr` TU; `ortadogu` IS GZ WE IR IZ SY LE JO SA YM KU AE QA MU BA EG; `rusya_ukrayna` RS UP |
| `dosya` | okunan 15 dakikalık dosya sayısı (iki akış, günde en çok 192); 96'dan azsa gün kullanılmaz |

Deneme (2024-10-07): İngilizce akış 76.356, çeviri akışı 52.374 kök olay; Türkiye'deki olayların çoğu çeviri akışında
(243'e karşı 1.136). Bu yüzden iki akış birlikte sayılır.

**Güncelleme:** `.github/workflows/gdelt-veri.yml` her pazartesi düne kadar ekler (öneri olarak gelir). İlk doldurma
yıl başına ayrı GitHub makinesinde yapıldı. Kaynağa sadece GitHub makinesinden ulaşılır; program internete çıkmaz.

## Nasıl kullanılır

Hizalı tabloda `jeopolitik:gdelt_<sınıf>_<kapsam>` = sınıfın o kapsamdaki sayısı / dünyadaki bütün kök olaylar × 1000.
Dünya toplamına bölmek GDELT'in yıllar içinde değişen kaynak sayısını ve eksik dosyaları dengeler. Hafta sonu günleri
pazartesi satırına birlikte oranlanır. Olay kütüphanesinde bu payın kendi son bir yılının en uç %2'lik günlük
sıçraması bir olaydır: `jeopolitik:<sınıf>_tr|_ortadogu|_rusya_ukrayna` ve dünya geneli yaptırım için
`jeopolitik:yaptirim`. Dünya geneli çatışma, tehdit ve yatışma GPR'den gelir.

## Bilinen sınırlar

- **Makine kodlaması:** aynı olay birçok kez, yanlış yer ya da yanlış türle kodlanabilir; tek kayıt değil günlük
  yoğunluk kullanılır. Vekil ölçüdür.
- **"O gün bilinen değer" değildir** (günün sonunda bilinir): sadece olay kütüphanesinde ve zincirde neden olarak
  (bir gün kaydırılarak) kullanılır; adım, hedef ya da al-sat kuralı olamaz.
- Seçim ve hükümet değişikliği CAMEO'da ayrı bir tür değildir (`jeopolitik:secim` geçmişsiz kalır).
- Türkiye'de yaptırım kaydı çok seyrektir (deneme gününde 1): bu türün örnekleri azdır.

## Ticaret ve ekonomik baskı olayları (G-747)

Aynı dosyada `cift_<çift>_<sınıf>` sütunları: olayın **iki tarafının ülkesine** göre sayılır (`Actor1CountryCode`,
`Actor2CountryCode`; sıra fark etmez, yalnız kök olaylar).

| Sınıf | CAMEO |
|---|---|
| `baski` | 163 (ambargo, boykot, yaptırım uygulama) ve 1312 (bunlarla tehdit) |
| `gevseme` | 085 (ekonomik yaptırımı, boykotu, ambargoyu hafifletme) |
| `isbirligi` | 061 (ekonomik işbirliği) |

Çiftler: `abd` (ABD ile başka herhangi bir ülke), `abd_cin`, `abd_ab` (AB üyeleri ve "EUR"), `tr` (Türkiye ile başka
herhangi bir ülke). Tabloda `jeopolitik:gdelt_ticaret_<sınıf>_<çift>` = sayı / dünya kök olay toplamı × 1000. Günde ortalama 2 olaydan
seyrek dört seri (ABD–Çin, ABD–AB ve Türkiye gevşeme; ABD–AB baskı) tabloya girmez (`gdelt.SPARSE`).

**Sınır:** CAMEO'da gümrük vergisi için ayrı kod yoktur; vergi haberleri çoğunlukla 163 ya da 1312 olarak kodlanır ve
gerçek yaptırımlarla aynı sayıya girer. Seri "ticaret savaşı" değil, iki ülke arasındaki ekonomik baskı haberlerinin
yoğunluğudur. Yeni sınıf ya da çift eklenince dosya `gdelt-veri.yml` ile 2015'ten yeniden doldurulur
(`python -m vela.data.gdelt bicim` "eksik" yazar).

# UCDP çatışma olayları: günlük can kaybı (G-797)

`ucdp.csv`: `date` (takvim günü) + her kapsam için `<kapsam>_olay` (olay sayısı) ve `<kapsam>_olu` (can kaybı).
1989-01-01'den beri her gün; ilk dosya 2026-10-31'de biter (13.818 gün, 421.749 olay, 2.768.566 can kaybı).

**Kaynak ve atıf:** Uppsala Conflict Data Program (UCDP), Uppsala Üniversitesi, https://ucdp.uu.se/downloads/
(CC BY 4.0: kaynak ve yayınlar belirtilerek kullanılır ve dağıtılır). Ham kayıt saklanmaz; sadece günlük sayılar.

- UCDP Georeferenced Event Dataset (GED) Global 26.1 (1989–2025): Davies, Shawn, Therése Pettersson & Magnus Öberg
  (2026). Organized violence 1989–2025, and violent political protests. *Journal of Peace Research*
  (doi:10.1093/jopres/xjag046). Sundberg, Ralph & Erik Melander (2013). Introducing the UCDP Georeferenced Event
  Dataset. *Journal of Peace Research* 50(4).
- UCDP Candidate Events Dataset (içinde bulunulan yıl, aylık): Hegre, Håvard, Mihai Croicu, Kristine Eck & Stina
  Högbladh (2020). Introducing the UCDP Candidate Events Dataset. *Research & Politics*.

| Parça | Tanım |
|---|---|
| Olay | örgütlü bir tarafın silahlı güç kullandığı, en az bir kişinin öldüğü, yeri ve günü belli tek olay; insan eliyle kodlanır. Üç şiddet türü de sayılır (devletin taraf olduğu çatışma, devlet dışı gruplar arası, sivillere tek taraflı şiddet) |
| Gün | olayın olabileceği **son** gün (`date_end`). Tarihi kesin ya da 2–6 günlük aralık olan kayıtlar alınır (`date_prec` 1–2) |
| Can kaybı | kaynağın en iyi tahmini (`best`) |
| Kapsamlar (olay yeri, Gleditsch–Ward ülke numarası) | `dunya` hepsi; `tr` 640; `ortadogu` 630 645 651 652 660 663 666 670 678 680 690 692 694 696 698 (GDELT kapsamıyla aynı ülkeler; Gazze ve Batı Şeria kaynakta İsrail altındadır); `rusya_ukrayna` 365 369 |
| Serinin sonu | bir olayın başladığı son gün; aralığı sonraki aya taşan olaylar o ayın dosyası gelene kadar alınmaz |

İlk dosyadaki toplamlar: Orta Doğu 122.668 olay / 587.188 can kaybı; Rusya–Ukrayna 47.683 / 167.121; Türkiye 7.139 /
30.894. Bilinen günler dosyada görünür: 2001-09-11 dünya 3.000, 2022-02-24 Rusya–Ukrayna 304, 2023-10-07 Orta Doğu
1.492, 2014-07-17 Rusya–Ukrayna 300 (MH17 uçağının düşürüldüğü gün), 2015-10-10 Türkiye 117.

**Güncelleme:** `python -m vela.data.ucdp` (`.github/workflows/makro-veri.yml`; her pazartesi ve ayın 20'si, öneri
olarak gelir). Kesin dosya yılda bir, aday dosyalar ayda bir yenilenir; dosya her seferinde baştan kurulur (kaynak
geçmişi düzeltir; özet satırındaki "değişen eski gün" bunu sayar). Kaynağa sadece GitHub makinesinden ulaşılır.

## Nasıl kullanılır

Hizalı tabloda `jeopolitik:ucdp_can_kaybi_<kapsam>` = o iş gününe düşen takvim günlerinin (hafta sonu pazartesiye)
**günlük ortalama** can kaybı; dosyanın bittiği günden sonrası boştur. Olay kütüphanesinde bu serinin kendi son bir
yılının en uç %2'lik günlük sıçraması, o gün can kaybı en az 10 ise (`ucdp.MIN_DEATHS`) bir olaydır:
`jeopolitik:can_kaybi_dunya|_ortadogu|_rusya_ukrayna`. İlk dosyada (1989–2026): dünya 234 olay (ortanca günlük can
kaybı 548), Orta Doğu 242 (123), Rusya–Ukrayna 157 (41). Alt sınır olmasaydı Rusya–Ukrayna 263, Orta Doğu 257 olurdu
(fazlası sakin dönemlerin birkaç can kayıplı günleri).

Türkiye serisi dosyada durur ama tabloya ve olay türlerine girmez (`ucdp.SPARSE`): 2000'den beri günde ortalama 0,25
olay vardır, günlerin %81'inde can kaybı sıfırdır; uç dilim kuralı 189 gün seçiyor, bunların 118'inde can kaybı 10'dan
az kalıyordu.

## Bilinen sınırlar

- **"O gün bilinen değer" değildir ve sonradan derlenir:** aday dosyalar yaklaşık bir ay, kesin dosya bir yıla kadar
  geç gelir; sayılar düzeltilir. Seri sadece olay kütüphanesinde ("o gün ne oldu, sonrasında fiyatlar ne yaptı")
  kullanılır: adım, hedef, al-sat kuralı ya da zincirde neden adayı olamaz; "olay günü birlikte hareket" ölçümüne
  girmez. Son bir iki ay her zaman boştur.
- **Tarihi belirsiz kayıtlar seride yoktur:** haftaya, aya ya da daha uzun döneme yayılan özet kayıtlar (15.247 kayıt,
  kayıtların %3,5'i ama can kaybının %37,2'si: 1.642.393) hangi gün olduğu bilinmediği için alınmaz. Günlük seri toplam
  can kaybını eksik gösterir; toplu kayıtla girilen büyük olaylar sıçrama olarak görünmez.
- **Hafta sonu ortalaması:** hafta sonundaki tek günlük büyük olay üç güne bölünür; pazartesi günleri sıçrama olarak
  daha az seçilir (dünya serisinde 234 olayın 30'u pazartesi).
- **Kapsam değişimi:** kaynakların (haber ajansları, yerel basın) yıllar içindeki artışı eski yılların sayısını
  düşük gösterir; kural kendi son bir yılına baktığı için düzey farkı olay seçimini bozmaz ama yıllar arası sayı
  karşılaştırması yapılmaz.
- 2–6 günlük aralıkla kayıtlı olay son gününe yazılır: gerçek gün birkaç gün önce olabilir.

# POLECAT olay kayıtları: günlük siyasi olay sayıları (G-801)

`polecat.csv`: `date` (takvim günü) + `toplam` (o gün yayımlanan İngilizce haberlerden çıkan olay sayısı) + `diger_dil`
(öteki dillerdeki olaylar; sayılmaz, sadece izlenir) + her kapsam ve sınıf için `<kapsam>_<sınıf>` (olay sayısı).
2018-01-01 … 2024-06-29 (2.372 gün; 2.231.756 tekil olay, 1.728.039'u İngilizce). **Kayıt dondu:** kaynağın son sürümü
62'dir (2024-08-16); yeni gün gelmez, zamanlanmış güncelleme yoktur.

**Kaynak ve atıf:** POLECAT Weekly Data, Harvard Dataverse, https://doi.org/10.7910/DVN/AJGVIT (lisans CC0 1.0: serbest).
Halterman, Andrew, Benjamin E. Bagozzi, Andreas Beger, Philip A. Schrodt & Grace I. Scarborough (2023). PLOVER and
POLECAT: A New Political Event Ontology and Dataset. Haber metinlerinden (Factiva) makineyle çıkarılan, PLOVER
türleriyle kodlanmış olay kayıtlarıdır; ICEWS'in devamıdır. Ham kayıt saklanmaz; sadece günlük sayılar. ICEWS'in kendisi
(1995–2023, doi:10.7910/DVN/28075) "ticari amaçla kullanılamaz" şartı taşıdığı için alınmadı.

| Parça | Tanım |
|---|---|
| Gün | `Event Date`; ölçülen dosyalarda her satırda `Publication Date` ile aynıdır: olayın değil **haberin** günü |
| Tekillik | aynı `Event ID` bir kez sayılır (yıl dosyaları örtüşür: "2023" dosyası 2022-10-13 … 2024-01-02 günlerini taşır) |
| Dil | sadece İngilizce (`Language`). Öteki diller (Rusça, İspanyolca, Fransızca, Arapça, Portekizce, Çince; 503.717 olay) 2020-04-13'te başlar; sayılsaydı o gün bölge payları basamak yapardı |
| Sınıflar (PLOVER türü) | `catisma` ASSAULT; `protesto` PROTEST; `tehdit` THREATEN; `yaptirim` SANCTION (`convict` kipi hariç); `baski` COERCE (tutuklama, sansür, sokağa çıkma yasağı); `seferberlik` MOBILIZE |
| Kapsamlar (olay yeri, `Country` ISO-3) | `dunya` hepsi (yeri bilinmeyenler dahil); `tr` TUR; `ortadogu` ISR PSE IRN IRQ SYR LBN JOR SAU YEM KWT ARE QAT OMN BHR EGY; `rusya_ukrayna` RUS UKR (GDELT kapsamlarıyla aynı ülkeler) |

Tabloda `jeopolitik:polecat_<sınıf>_<kapsam>` = sınıfın o kapsamdaki olay sayısı / bütün İngilizce olaylar × 1000
(hafta sonu pazartesi satırına toplanır; olay toplamı 300'den az olan satır boştur: 1.695 iş gününün 38'i). 24 serinin
**altısı** tabloya ve olay kütüphanesine girer (`polecat.PANEL_SERIES`): çatışma (dünya, Orta Doğu, Rusya–Ukrayna),
protesto (dünya, Orta Doğu), baskı (Rusya–Ukrayna). Kural ve ölçüm `src/vela/data/polecat.py` açıklamasında ve
`KARARLAR.md`'dedir: seri günde en az 2 olay taşımalı ve sıçrama günlerinin en az 30'u örnekleme gürültüsünün 3 katını
geçmeli. Kütüphanede altı seriden 222 olay günü çıkar (seri başına 34–40; 2018-12 … 2024-06).

Bilinen günler dosyada görünür: 2022-02-24 Rusya–Ukrayna çatışma 138 (önceki haftalarda günde 1,7), 2020-01-08 Orta
Doğu çatışma 246 (İran'ın füze saldırısı), 2023-10-07 … 09 Orta Doğu çatışma 19 + 61 + 162.

**Sınırlar:** günde yaklaşık 770 İngilizce olay (GDELT'te yaklaşık 200 bin). Olayların %52'sinin yeri yoktur. Kaynak
karışımı dengesizdir (en çok olay veren kaynak Hindustan Times). Yıllık İngilizce olay sayısı 343 binden (2018) 217 bine
(2021) düşer; pay ölçüsü bunu dengeler. Kayıt 2024 ortasında bittiği için seriler geçmiş örnek verir, bugünü ölçmez.

**Yeniden kurma:** `python -m vela.data.polecat` (`.github/workflows/polecat-veri.yml`; yedi yıl dosyasını indirir,
toplam 1,2 GB; modül değişince öneride çalışır ve depodaki dosya kaynaktan kurulandan farklıysa kırmızı olur). Kaynağa
sadece GitHub makinesinden ulaşılır.
