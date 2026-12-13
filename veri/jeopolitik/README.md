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
