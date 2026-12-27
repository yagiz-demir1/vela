# G-1790: Açılan olayda VIX ve tıklanan piyasanın küçük grafiği

İstek (27.12): "olayları büyütünce vix i de koy ve tıladıgımız sembolün küçük gırafiğini görelim".

- "Sonrasında piyasalar" tablosunun en altında VIX var, yanında ne olduğunu anlatan "?".
- Tabloda bir satıra basınca sağdaki küçük grafik o piyasanınkine döner; açılışta ilk satırın grafiği durur.
- `event_effect.effects` artık her satırda grafiği (`path`, tabanın sırası `path_at`) taşır. Gün adları cevaptan çıktı (ekran
  kullanmıyordu); cevap gerçek fiyatla 321 KB.

## Karar: VIX en sonda, öne çıkmaz
Liste satırındaki sayı ve "Piyasa etkisi ne kadar sürdü?" kutusu ilk satırı anlatır. VIX yüzde olarak hep çok oynar; sıralamaya
girseydi çoğu olayda DAX ya da petrol yerine o yazardı. Bu yüzden sıralamadan sonra eklenir ve tek başına satır açmaz.
Olay türü tablosuna girmez (istenmedi). Yalnız VIX indirilemezse fiyatsız olay "Fiyatlar alınamadı" demez.

## Testler
`tests/test_olay_etkisi.py` (VIX'in yeri, her satırın grafiği), `tests/tarayici/test_olaylar_ekrani.py` (tıklanan satır, seçimin
sıfırlanması, eksen yazısının sığması, fiyat yenilenince odağın
kalması).
