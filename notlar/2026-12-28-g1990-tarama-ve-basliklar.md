# G-1990, G-1991, G-1992, G-1993 · Tarama sistemleri ve Başlıklar yeni tasarım

Beğenilen taslağın kodu. Dört sayfa Haber arşivinin düzenine geçti: ayarlar üstte tek satır, altında ince çizgi, sonuç tam genişlikte.

- **Başlıklar (G-1990):** güne göre bölümler, şirket kodu ayrı sütun, süzgeçler düğme. 500 satırda bir "devamı" (`offset`).
- **Kaynaklar (G-1991, yeni görünüm):** haber taramasının okuduğu bütün kaynakların durumu, son 30 okuması ve tarama başına yeni
  başlık sayısı. `scan_health` artık yalnız sorunluları değil hepsini verir; `news_sync` arşiv kaynaklarının okumalarını saklar.
- **Tarayıcı (G-1992):** koşullar düzenlenebilir kutucuk; örnekler, formül ve yazıyla tarif kayan satırda. "Ucuzluk" ikinci tablo
  değil, sonucun öteki görünümü. Sütun başlığı sıralar.
- **Faktör testleri (G-1993):** oranın girdileri ayrı sütun; ilk N çizgiyle ayrılır, ötekiler soluk. Puanlamada satıra basınca
  ölçüler açılır. Portföy testinde yıllık getiriler büyük, eğri logaritmik, notlar "Ayrıntılar"da, uyarılar hep görünür.

Ortak parçalar: `panel-parts.js` (düğmeler, kayan satır), `sort-table.js`, `track-bar.js`, `news-days.js`; CSS'te `.duz-*`.

## Karar: sayfada açıklama paragrafı yok
Açıklama "?" ipucunda ve rehberdedir. Yalnız sonucu yanıltabilecek uyarı (hayatta kalma yanılgısı, ölçülemeyen hisse) açıkta kalır.

## Kalan
- Bugünkü sıralamada "En kötü N" etiketi yok: taslakta yalnız seçilen ilk N ayrıldı; en kötüler listenin sonunda.
- Kaynaklar görünümündeki tarama çubukları, tarama durumu yeni biçimde yazıldıkça dolar (birleştirmeden sonraki taramalar).
