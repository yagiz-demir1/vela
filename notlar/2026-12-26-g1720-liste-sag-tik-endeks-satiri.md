# G-1720, G-1721, G-1722 · Kendi listede sağ tık menüsü, endeks listesinde endeks satırı

Kendi listedeki satıra sağ tıklayınca "Üstüne sembol ekle" ve "Sembolü sil". Eklenen sembol tıklanan satırın hemen
üstüne girer (listede varsa oraya taşınır); sütuna göre sıralıyken ekleme kutusu açılınca liste kendi sırasına döner.
Hazır endeks listesi açıkken en üstte endeksin kendisi durur (`lists.js` `head`).

## Karar: endeks satırı listenin üyesi değildir
Ayrı bir `#endeks-satiri` kutusunda, yalnız görünümdür: tarama, test, sıralama ve satır sayısı onu görmez. Ona basınca
liste değişmez. S&P 100 endeksinin kendisi veride olmadığı için o listede satır yok.
