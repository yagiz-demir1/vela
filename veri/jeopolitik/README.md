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
