# G-2233: "New Year's Eve" borsa olayı sayılmaz

2.01.2027. G-2230'un İngilizce eşi; yenilenen haber paketi kontrol edilirken bulundu.

- **Hata:** ABD borsasının nedeni 31.12.2026'da havai fişek kutlaması, 1.01.2027'de yılbaşı gecesi gözaltıları görünüyordu. Ortak sözler "eve" ve "celebration" idi; İngilizce tatil adlarında "eve" yoktu.
- **Düzeltme:** `market_day._HOLIDAYS["en"]`e "eve" eklendi (yalnız borsanın bütününde). `news_pack.RULE` 3 oldu: günlük iş 26.12 sonrasını bir kez daha seçer.
- **Ölçüm (gerçek GDELT, 28.12–1.01):** 31 olaydan yalnız bu ikisi çıktı, 29'u aynı kaldı.
- **Kalan sınır:** takvimle ilgisi olmayan genel haberler (30.12 DAX: "2026'nın siyasi kazananları") hâlâ seçilebilir.
- **Test:** `tests/test_market_day.py::test_new_years_eve_is_not_an_event_in_english`.
