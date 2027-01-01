# G-1643, G-1644, G-1645, G-1646 · Basit ve gelişmiş koşullar, "Geriye dönük test" sayfasının düzeni

"Kalıplarla backtest"te artık üç seçenek var: "Kendi koşulların" (basit, varsayılan), "Kendi koşulların (gelişmiş)" ve
"Bütün kalıplar".

- **G-1643:** `rules-code` isteğinde çıkış verilmeyebilir (`exit: null`). O zaman kod `giriş, ~giriş` döndürür: koşullar
  doğruyken pozisyon durur, biri bozulunca çıkılır. Boş liste hâlâ hatadır. Çıkışı girişin tersi olan 6 kalıp da böyle yazılır.
- **G-1644:** basit form tek koşul listesidir. Satırda gösterge (tek aramalı kutu, `singleBox`), ilk ayarı,
  büyüktür/küçüktür ve sayı ya da başka gösterge vardır; öteki ayarlar "Diğer ayarlar"la açılır. Ve/veya, ayrı çıkış, keser,
  kaç mum önce, haftalık değer, "Yeni gösterge yaz" ve "Sayıları aralıkla dene" gelişmiştedir.
- **G-1645:** "Ayarlar" sağ üstte, "Test et" formun sağ altında (üç kaynakta da). Form ekrana sığmazsa ikisi kenarda durur.
  Kural notu kalktı. Endeks notu tek cümledir; üyelik geçmişi ve iyimserlik bilgisi üzerine gelince görünür.
- **G-1646:** durum satırındaki sonuç formdaki kaynak ya da sembollerle çıkmadıysa başında "Önceki test" yazar.

## Karar: ayrı çıkışı olan kalıp basite çevrilmez
RSI 30/70 gibi kalıpta giriş ile çıkış arasında pozisyon korunur; basit forma sığdırmak anlamı değiştirirdi. Böyle bir
kalıp seçilince gelişmiş form açılır ve bu yazılır.

## Karar: gelişmişte üçüncü çıkış seçeneği "giriş koşulu bozulunca"
Basit koşullar gelişmişe bu seçenekle, anlamı aynı kalarak taşınır. Girişin tersini ayrı satır olarak yazmak elendi: eşitlikte
ve verisi eksik günde sonuç değişirdi, aynı sayı da iki parametre olurdu.

## Karar: iki formun içeriği ayrı saklanır
Basit form `vela.arastirma.kosullar-basit`, gelişmiş form eski `vela.arastirma.kosullar` anahtarındadır. Basitte bir şey
değiştiyse gelişmişe geçince taşınır; önceki gelişmiş koşullara bir düğmeyle dönülür. Gelişmişten basite taşıma yoktur.
