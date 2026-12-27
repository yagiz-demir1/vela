# G-1608 · Olay türü tablosu ekranı

Haberler → Olaylar'da "Olay türü seç" listesi: tür seçilince o türün bütün örnekleri tek tabloda, olaydan 1 gün, 1 hafta ve
1 ay sonrası. Üstte sonuç cümlesi, piyasa seçimi, ortadaki değer, kaçında yükseldiği ve şans olasılığı. Satıra basınca olay
açılır; "geri" ve Esc tabloya, oradan listeye döner; komşu olaylar aynı türdendir. Resim koddan önce Yağız'a gösterildi.

## Kararlar
- Önce cümle, sonra sayı: "13 örnek: sonrasındaki hareket şanstan ayırt edilmiyor." Olasılık 5 %'in altındaysa yanında bütün
  türlerde kaç hesabın düşük çıktığı ve yalnız şansla kaç beklendiği yazar; tek düşük sayı keşif gibi okunmasın.
- Ayrılmış dönemin satırları soluk ve "hesaba katılmadı" notlu; tabloda durmaları istenen "bütün örnekler" için.
- Ekranda neden sözcüğü ("etkiledi", "neden oldu") yok; üç dilde testle denetlenir.
- Tür süzgeç değil ekran açar: mevcut üç süzgeç ve cetvel değişmedi.
- Ortak parçalar `event-parts.js`, tablo `event-types.js`.
- Tablo yeniden istenirken eldeki tablo ekranda kalır; türün yalnız son isteğinin cevabı kullanılır.
- Kapalı tür listesinde ok tuşu listeyi açar: Windows'ta aksi hâlde hep ilk türün tablosu açılırdı.
- Telefon genişliği DejaVu Sans ile de denenir: Inter kurulu değilse yazı daha geniş çizilir.
