# G-1620, G-1621 · Endeks açılınca bileşenleri, ağırlıkları ve genel bilgileri göster

Grafikte endeks açıkken "Finansallar" sekmesinin adı "Bileşenler" olur (EN Constituents, DE Zusammensetzung) ve endeks sayfasını
açar: özet kartlar, üyelerin sıralanabilir tablosu (ağırlık, fiyat, 1 gün, 1 yıl, piyasa değeri; satıra basınca grafiği açılır),
genel bilgiler (hesaplayan, ağırlık ölçüsü, temettü, gözden geçirme, başlangıç), sektör dağılımı, son giren ve çıkanlar.
ES=F, NQ=F, YM=F, RTY=F dayanak endeksin sayfasını gösterir. Bilgiler `data/index_info.py`, ağırlıklar `data/index_weights.py`,
adresler `web/index_api.py`, sayfa `js/index-page.js`.

26.12.2026'da canlı denendi, bütün üyeler eşleşti: S&P 500 503/503, NASDAQ-100 101/101, DAX 40/40, MDAX 50/50, FTSE 100 100/100,
Nikkei 225 225/225. BIST 30 İş Yatırım tablosundan hesaplandı (ASELS %16,2).

## Karar: ağırlığın kaynağı ve tahmin kuralı
Sıra: (1) Dolar endeksi: kuraldaki sabit ağırlık. (2) BIST: piyasa değeri × halka açık pay (İş Yatırım); yalnız piyasa değeri
Garanti'yi %2,8 yerine %7,3 gösterirdi. (3) Nikkei: kendi ağırlık dosyası (aylık). (4) S&P 500, NASDAQ-100, DAX, MDAX, FTSE 100:
endeksi izleyen iShares fonunun payları, nakit ve vadeli satırları çıkarılarak. (5) Kaynak okunamazsa saklanan son dosya, kendi
tarihiyle; o da yoksa piyasa değerinden tahmin ve ekranda "Tahmin" uyarısı. Nikkei fiyat ağırlıklı olduğu için tahmin edilmez.
Dosyadaki üyeler listemizin %90'ıyla uyuşmuyorsa dosya kullanılmaz: yanlış ağırlık göstermektense tahmin.

Üye listesi olmayan endekste (CAC 40, SMI, Dow Jones, Russell 2000 …) yalnız genel bilgiler ve "üye listesi yok" yazısı çıkar;
uydurma üye gösterilmez.

## Karar: ağırlık dosyaları dağıtılmaz
Dosya kullanıcının bilgisayarına iner ve bir gün saklanır; depoya ve veri paketine konmaz.

## Kalan
- Kapalı sitede ağırlıkları sunucu indirip üyelere göstermiş olur; site açılmadan önce iShares ve Nikkei'nin kullanım şartlarına
  bakılmalı ya da site kipinde ağırlık kapatılmalı.
- iShares adresi belgelenmemiş (ürün sayfasındaki indirme düğmesinin adresi); değişirse sayfa tahmine düşer.
