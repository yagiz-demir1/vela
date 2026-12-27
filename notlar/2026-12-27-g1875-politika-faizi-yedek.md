# G-1875, G-1876, G-1877 · Politika faizleri BIS API'sine bağlı kalmasın

BIS'in veri API'si 23.12.2026'dan beri 503 veriyordu: 15 paranın faiz dosyası hiç kurulamadı, JPY 1,25'te kaldı (18.12 kararı 1,50).

- **G-1875:** API okunamazsa BIS'in toplu dosyası (`data.bis.org`, başka sunucu) kullanılır; bir çalışmada bir kez indirilir.
- **G-1876:** TRY, GBP ve JPY'nin yeni kararları bankanın kendi kaynağından okunur (takvim işinin ayrıştırıcıları, G-1830).
- **G-1877:** Eksik faiz dosyaları kuruldu, JPY güncellendi.

## Karar: banka kaynağı yalnız var olan dosyaya ekler
Banka sayfaları kısa geçmiş verir (BoJ yalnız son kararı). Dosya hep BIS geçmişiyle kurulur. Aynı günlerde banka kaynağı
BIS'in önündedir; yoksa BIS birkaç gün geriden geldiğinde aynı karar iki kez, geri dönüşlü yazılırdı.

## Karar: INR için 120 gün gecikme payı ve elle bir satır
BIS'in Hindistan verisi 19.10.2026'da bitiyordu; 45 günlük sınır dosyayı hiç kurmazdı. Yalnız INR'de sınır 120 gün.
RBI'nin 4.12.2026 artırımı (5,50 → 6,00) elle eklendi. Kaynak dosyanın son satırından gerideyse uyuşmazlık uyarısı yazılmaz.

## Kontrol
Son kararlar bağımsız sayfalarla karşılaştırıldı: AUD 4,85 · CAD 2,75 · CHF 0 · NOK 4,50 · NZD 3,00 · SEK 2,00 · JPY 1,50 · BRL 13,75 ·
ZAR 7,25 · PLN 3,75 · CNY 3,00 · INR 6,00 tutuyor. KRW 3,25, DKK 2,35, HKD 4,50 ve MXN 6,25'in son adımı yalnız BIS'ten.

## Kalan
- TWD ve SGD'nin faiz dosyası yok (BIS'te politika faizi yok).
