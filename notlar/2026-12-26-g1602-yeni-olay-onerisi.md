# G-1602 · Yeni olay önerisi

`python -m vela.causal.event_suggestions` haftalık Wikipedia olay kaydında birden yaygınlaşan konuyu bulur ve Olaylar
listesine aday olarak önerir. Öneri gizli `vela-veri` deposunda bir kayıt (issue) olarak açılır; listeye kendiliğinden girmez.
Onaylanan olay `static/olaylar.json`a kaynaklarıyla ve üç dilde elle yazılır.

## Karar: 14 günde en az 10 haber, en az 2 bölge, önceki yılın hızının en az 5 katı
Plandaki "60 günde 12 haber, 4 bölge" ölçütü olay adı ve tarihi önceden bilinerek ölçülmüştü. Ad bilinmeden aynı ölçüt
42 olayın 22'sini buldu, geçme şartı 29'du. 14 günlük pencereyle modülün kendisi 2005–2026 kaydında:

| | Bulunan | Yılda öneri |
|---|---|---|
| 2005–2017 | 10/17 | 12 |
| 2018–2026 | 20/25 | 21 (listedeki olaylar çıkınca 13) |
| Toplam | 30/42 | |

- Bulundu = olaydan sonraki 75 günde öneri çıktı ve haberlerinin en az yarısı o olayı anlatıyor. Medyan gecikme 5,5 gün.
- Pazartesi yerine haftanın başka günü alınınca sonuç 29 ya da 30 kalıyor.
- Sayılar aynı 42 olay üzerinde yaklaşık 50 ayar denendikten sonra seçildi: yeni olaylardaki başarı biraz daha düşük olabilir.
- Kaçanlar çoğunlukla yavaş büyüyenler (finans krizi, Avrupa borç krizi, ticaret savaşı) ve az haberli tek günlük olaylar
  (Süveyş, Paris anlaşması, Tayvan). Bunlar elle eklenir.
- Önerilerin çoğu listeye girecek olay değildir (kasırga, protesto): elemeyi insan yapar.

## Karar: listedeki olayın parçası önerilmez
Haberlerinin en az yarısı listede süren (ya da biteli 180 günü geçmemiş) bir olayın Wikipedia sayfasını anan konu atlanır:
savaşın tek bir cephesi ayrı olay sayılmaz. Seçim kaydındaki lider sayfaları yalnız seçim çevresinde sayılır; yoksa o
liderle ilgili hiçbir yeni olay önerilmezdi.

## Karar: "önemli" işareti süzgeç değil
İşaretli payı en az %30 şartı yıllık öneriyi yarıya indiriyor ama 5 olay daha kaçırıyordu. Pay öneride yazar, elemez.

## Karar: hafta sonucu geçmişe göre sabit
Öneri hep aynı pazartesi hesaplanır, son 35 gün her hafta yeniden yazılır, iş akışı aynı başlığı ikinci kez açmaz: atlanan
bir hafta öneri kaybettirmez. Kayıtta eksik gün varsa sonrası beklenir; yoksa aynı olay iki ayrı başlıkla açılırdı.

## Testler
`tests/test_event_suggestions.py` (25).

## Kalan
- `vela-veri` iş akışındaki adım ayrı öneride; bu birleşmeden çalışmaz.
- Makale adı değişirse (yönlendirme) listedeki olay yeniden önerilebilir; kayıt kapatılır.
