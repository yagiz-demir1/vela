# G-2250, G-2251, G-2252, G-2253 · Son denemede bulunan küçük hatalar

9d93054 sürümünün gerçek veriyle denemesinde çıkanlar:

- G-2250: listede "eski veri" yazan kaydın raporu "veri sürümü bilinmiyor" diyordu. Rapor da "eski veri" yazar.
- G-2251: Çapraz test düğmesi ve liste yanındaki sayı yalnız bugünkü üyeleri sayıyordu (49 yazıp 69 sembol deniyordu). Artık eski üyeler de
  sayıda.
- G-2252: telefonda rapordaki "… gönder" düğmeleri yok; gittikleri sayfalar telefonda açılmıyor.
- G-2253: sanal takipte kaybolan getiri. BIST kapanışı ilk okunduğunda kesinleşmemiş olabiliyor: 18.12'de GARAN 138,9 yazıldı, ertesi gün
  139,8 oldu. Yazılan satır değişmediği, sonraki günün tabanı da yeni kapanış olduğu için aradaki %0,65 hiçbir güne yazılmıyordu.

## Karar: satır değişmez, ertesi günün satırı düzeltmeyi taşır
Yeni `before_close` sütunu, ertesi günün aynı indirmesinden iki gün önceki kapanıştır. O değişmediği hâlde önceki günün kapanışı
değiştiyse kapanış düzeltilmiştir ve fark o günün getirisine yazılır (`paper.corrections`). İkisi birden değiştiyse neden temettü, bölünme,
sonradan gelen bir gün ya da geç düzeltme olabilir: eski hesap sürer. Yalnız önceki kapanışa bakmak elendi: temettüyü ayıramıyordu.

## Kalan
- Sütundan önce yazılmış günler eskisi gibi okunur: GARAN'ın 18.12 farkı kayıtta kalır.
- Depodaki ileri test günlüğünde (`forward/journal.py`) aynı eksik vardır; o günlükte yeni sütun yoktur.
- Kontrol edilip hata bulunmayanlar: BIST 100 ile BIST 30'un 2026 farkı (kaynağın kendi kapanışları aynı) ve altın madeninde borsa haberi
  başlığı (o gün borsanın payı da olağan dışıysa olay ayrıca gösterilir; aynı gün olması neden demek değildir).
