# G-1944, G-1945 · Etkiler: borsa ve sektörden sonra kalan günlerde şirketin kendisi; Nedensellik iki sekme

- **Ne vardı, ne eksikti:** Etkiler'in şirket katmanında yalnız haber paketinin şirket konuları vardı. Bilanço günleri ve resmî
  bildirimler (KAP, SEC) yalnız "Sert hareketler" bloklarının kaynağıydı. Artık ikisi de şirket olayıdır (`causal.company_events`).
- **Seçim:** hisseyi olağandan sık oynatan türler her zaman olaydır. Öteki bildirimler yalnız şirketin kendi başına oynadığı günde
  gösterilir (borsa ve sektör payı ayrılınca kalan pay olağanının 2,4 katını aşmış ve hareketin en az yarısı). Günde bir kayıt.
- **Sıra:** görünen dönemde şirkete özel payı büyük olan önce; borsa ve sektör haberlerinin sırası değişmedi (site sayısı).
- **Bilanço** kâr ve beklentiyle yazılır. ABD'de takvimde karşılığı olmayan 2.02 bildirimi (Tesla'nın teslimat adedi) "Ara rakamlar"dır.

## Ölçüm (10.2021–11.2024, ayrılmış dönem okunmadı)
Şirkete özel payın olağanının 2 katını aştığı gün oranı, bütün günlere göre:
- BIST (271 hisse): bilanço 3,5 kat; söylentiye cevap 3; geri alınan pay satışı 2,7; sermaye artırımı 1,9; ihale, iştirak alım satımı,
  üretim durması, yeni iş 1,5–1,9. Genel kurul, komite, merkez değişikliği 1 kat ya da altı: olay sayılmaz.
- ABD (628 hisse): bilanço 12 kat; yeniden yapılanma ve değer düşüklüğü 3,5; yatırımcı açıklaması 2,9.

Şirkete özel günün kaç yüzdesinde kaynak var:
- ABD %36, çok sert günlerde (4 kat) %67. BIST %18, çok sert günlerde %24. THY ve altı büyük banka %14 (174 günün 25'i).
- BIST'te sıradan günlerin %9'unda da bildirim var: %18'in kabaca yarısı rastlantı olabilir. Ekran neden olduğunu yazmaz.
- "Olağan Dışı Fiyat ve Miktar Hareketleri" 6 kat çıkar ama hareketin sonucudur (borsa şirkete sorar): sebep sayılmaz.

## Kalan
- Şirketin basın haberleriyle birlikte oran: haber paketi toplanınca ölçülecek.
- Şirkete özel sayılan günlerin BIST'te %20'sinde, ABD'de %41'inde aynı sektörden en az iki şirket de aynı yöne sert oynamış:
  sektör sepeti bu günlerde kaba kalıyor (ör. çip şirketleri, büyük bankalar).

## G-1945: Nedensellik'te yalnız iki sekme
Kullanıcı kararı (27.12.2026): yalnız "Etkiler" ve "Ne kadarı fiyatlandı" kalsın. Sert hareketler, Soru sor, Sebepler birlikte ve Zincir
silinmedi: `index.html`deki sekme düğmeleri `hidden`. Testleri çalışmaya devam eder (`open_hidden`). Geri açmak için `hidden` kaldırılır
ve rehberin silinen satırları bu değişiklikten geri alınır. "MCP ile incele" düğmesi kaldı.
