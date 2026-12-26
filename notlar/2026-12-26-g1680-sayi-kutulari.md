# G-1680: Durum ve sonuç satırlarında sayı kutuları

Satırlardaki sayılar, açıklama yazısıyla aynı soluk düz metindi; ayırt edilmiyordu.

## Karar
- Üç taslaktan "sayı kutuları" seçildi (küçük etiket, altında değer).
- Yalnız sayılar ve test durumu kutudur. Liste/evren adı, dönem, yöntem, varsayımlar düz yazı kalır (yer kaplamasın).
- 0 sönüktür; kırmızı hata, sarı uyarı, yeşil tamam. İki temada da tema değişkenleri kullanılır.
- Ortak parça: `dom.js` `statBox` ve `setBoxStats`; stil: `app.css` `.sayi-kutusu`.

## Nerede
Veri sağlığı, strateji atölyesi durumu, parametre arama durumu, tarayıcı sonucu, ısı haritası, sektör gezgini,
takvim, başlıklar ve haber arşivi sayıları.

Dışarıda bırakılan: cümle olan ilerleme/hata yazıları, nedensellik sayfası, genel bakış sayfası.

## Test
`tests/tarayici/test_sayi_kutulari.py`; eski testlerdeki düz metin beklentileri kutu metnine çevrildi.
