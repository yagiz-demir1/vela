# G-1900, G-1901, G-1902, G-1903 · Haber arşivi ekranı yenilendi

Haberler → Haber arşivi öteki yeni ekranların diline geçti: üstte olay türlerinin sayıları (tıklanınca o tür süzülür),
altında gün ya da hafta çizimi, sonra tek sıra süzgeç (önemli/hepsi, tür, kaynak, tarih, en az 3 kuruluş, arama) ve bölge sırası,
en altta günlere ayrılmış liste. Sol sütun, kutular ve sayfadaki açıklama yazıları kalktı; uzun açıklama rehberde.
Çizimde bir güne tıklanınca o gün, sürüklenince aralık seçilir. Kesintide eksik kalan günler taralıdır.

- `/api/news/archive`: tür, bölge ve kaynak listeleri sayılarıyla gelir; her liste kendi süzgeci dışındaki süzgeçlere uyar.
- `/api/news/archive/summary`: listenin süzgeçlerini alır; günler tarayıcıda seçili saat dilimine göre ayrılır.
- Gerçek arşivle (18.105 satır) liste ilk açılışta 0,35 s, sonra 0,09 s; özet 0,21 s.

## Karar: ekran "Önemli" ile açılır
Arşivin yaklaşık %70'i (18.105 satırın 12.610'u) piyasayı oynatmayan başlıktır. "Hepsi" tek tıkla durur, işlev eksilmedi.

## Karar: tür renkleri süzgeçle değişmez
Renkli altı tür bütün arşivin en sık önemli türleridir; süzgeç yalnız sayıları değiştirir. Renkler her süzgeçte yeniden
dağıtılsaydı aynı renk iki ayrı türü gösterirdi. Altının dışından seçilen tür kendi satırını alır, kalanlar gri "Diğer türler" olur.

## Karar: satır yerinde açılmaz
Satır eskisi gibi haberin kaynağını açar.
