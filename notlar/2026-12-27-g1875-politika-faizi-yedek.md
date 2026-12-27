# G-1875, G-1876, G-1877 · Politika faizleri BIS API'sine bağlı kalmasın

BIS'in veri API'si 23.12.2026'dan beri 503 veriyordu: 15 paranın faiz dosyası hiç kurulamadı, JPY 1,25'te kaldı (18.12 kararı 1,50).

- **G-1875:** API okunamazsa BIS'in toplu dosyası (`data.bis.org`, başka sunucu) kullanılır; bir çalışmada bir kez indirilir.
- **G-1876:** TRY, GBP ve JPY'nin yeni kararları bankanın kendi kaynağından okunur (takvim işinin ayrıştırıcıları, G-1830).
- **G-1877:** Eksik faiz dosyaları kuruldu, JPY güncellendi.

## Karar: banka kaynağı yalnız var olan dosyaya ekler
Banka sayfaları kısa geçmiş verir (BoJ yalnız son kararı). Dosya hep BIS geçmişiyle kurulur. Aynı günlerde banka kaynağı
BIS'in önündedir; yoksa BIS birkaç gün geriden geldiğinde aynı karar iki kez, geri dönüşlü yazılırdı.
