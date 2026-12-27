# G-1760, G-1761, G-1762, G-1763, G-1764, G-1765 · Yapay zekâ bağlantısı yeni özelliklere açıldı

- G-1760: mum boyu. `start_search` ve `run_test`: 1h, 2h, 4h (yalnız kripto), 1d, 1w; `run_list_test`: 1d, 1w. Seçilmezse istekte hiç gönderilmez:
  test, kodun kendi mumuyla (yoksa günlük) çalışır. Mum boyu arama cevabında ve sonuç listesinde yazar.
- G-1761: `position_today`: kayıtlı, tek sembollü, günlük ya da haftalık bir testin bugün pozisyonda olup olmadığı.
- G-1762: `world_events`: Olaylar listesi; `id` ile olayın metni, kaynakları ve piyasa etkisi.
- G-1763: `index_info`: endeksin kuralları, üyeleri, ağırlıkları, son değişiklikleri ve oynaklığı.
- G-1764: `conditions_to_code`: kural kurucunun koşullarından kod. Kullanıcının kendi göstergeleri rehberin `conditions` konusunda listelenir.
- G-1765: katmanlı stratejide son gün kapanan işlem açık görünüyordu (ekrandaki "Bugün" satırında da); motor artık gün sonunda elde kalanı bildirir.

Rehbere iki konu eklendi: `conditions`, `context`. Araç tanımları 22 araçta 14.300, 26 araçta 17.000 karakter.

## Karar: ayrılmış dönem bu araçlarda da kapalı
Ekran bugüne kadar gösterir; bağlantı göstermez. Olay etkisi ve endeks ölçüleri, `before` alanıyla ayrılmış dönemden önceki fiyatlardan
hesaplanır; ekranın kendi isteği değişmedi. `position_today` son güne bakmak zorundadır, bu yüzden yalnız kayıtlı (deneme sayılmış) testte
çalışır, yalnız yönü ve yakınsa giriş gününü söyler; getiri, fiyat ve büyüklük vermez. Serbest kod kabul etmesi elendi: sayılmayan deneme olurdu.
Üyeler ve ağırlıklar bugünkü hâlidir; cevap, sembolü bunlara göre seçmenin geriye bakış hatası olduğunu yazar.

## Kalan
Saatlik testte açık pozisyon yok (ekranda da yok).
