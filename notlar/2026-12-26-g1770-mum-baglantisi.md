# G-1770, G-1771, G-1772, G-1773, G-1774 · Strateji ölçüldüğü mumda çalışır

Haftalık ya da saatlik ölçülen aday kaydedilince her yerde sessizce günlük çalışıyordu: başka bir strateji ölçülüyordu.
Şimdi strateji mumunu kendisi taşır; ölçemeyen bölüm nedenini söyleyip reddeder.

- **G-1770 (mum satırı):** kodun başındaki `# Mum: 1w` yorumu. Sunucuda `research/bars.py` `bar_of`, sayfada `js/bar-line.js`.
- **G-1771 (tekli test):** haftalık, 2 ve 4 saat eklendi. Haftalık, risk kuralları ve final dönemiyle de çalışır.
- **G-1772 (listeler):** toplu test, çapraz test, strateji karması ve karşılaştırma haftalık ölçer. Karmada her kol kendi mumunda.
- **G-1773 (takip, alarm):** haftalık strateji kendi mumunda izlenir. Saatlik ve emirli haftalık strateji kabul edilmez.
- **G-1774 (sayfa):** Kaydet, Atölyede aç, Çapraz test, Sonuç geçmişindeki gönderme düğmeleri mumu taşır; kayıtlı listede yazar.

## Karar: mum istekten, yoksa koddan, o da yoksa günlük
İstekteki `timeframe` geçerlidir; boşsa koddaki satır okunur. Ayrı bir dosya alanı seçilmedi: kod kopyalanınca, takibe
alınınca ya da dışarıdan kaydedilince kaybolurdu. `2026-12-26-g1710-mum-boyu.md`deki "öteki testler günlük kalır" kararı kalktı;
saatlik için sürer.

## Karar: takip ve alarm tatille kısalan haftanın kararını ertesi işlem gününde yazar
Hafta perşembe bittiyse bunu ancak pazartesi verisi gösterir. Geçmiş testte karar perşembeye yazılır; canlı kayıtta perşembeye
yazmak o gün bilinmeyeni bilmek olurdu ve alarm değişimi hiç görmezdi (`live=True`).

## Karar: endeksle karşılaştıran gösterge kendi haftasının kapanışını bekler
Haftalık mumda endeksin cuma kapanışı gelmediyse karar yazılmaz; önceden yalnız bir önceki haftaya bakılıyordu.

## Geleceğe bakma denetimi
`tests/test_mum_baglanti.py`: bir günden sonraki fiyatlar değiştirilince o güne kadarki kararlar aynı kalır; karar yalnız
haftanın son işlem gününde değişir; takip kaydı geçmiş testle gün gün aynıdır.

## Kalan
Saatlik testte "Bugün" satırı yok.
