# G-1484, G-1485 · Telefonda kod ve strateji testi yok, Nedensellik araması ortada

Sınır: 700 piksel ve altı; yan çevrilmiş telefon da (dokunmatik, 500 pikselden alçak) telefon sayılır. Bu kadar
daraltılmış bilgisayar penceresi de telefon görünümü alır. Üstü değişmedi.

- G-1484: grafik ekranındaki strateji paneli (kod, sonuç, kayıtlılar, toplu test) ve koda götüren "Kodu aç", "Editörde
  aç" düğmeleri telefonda görünmez. Aynı paneli kullanan alarm sol çubuktan açılır, formu kesilmeden durur ve
  aynı düğmeyle kapanır.
- G-1485: Strateji testi (geriye dönük test, parametre arama, çapraz test) ve Strateji karması telefonda "Bu bölüm için
  bilgisayara geçiniz." yazar. Nedensellik'in sembol penceresi her genişlikte ekranın ortasında açılır. Parametre arama
  sayfası 641–880 piksel arasında gizli "?" açıklamaları yüzünden yana taşıyordu; açıklama artık 900 pikselin altında
  ekranın altında durur.

`2027-01-01-g1480-dar-ekran.md` yerleşiminin devamıdır. Testler: `tests/tarayici/test_dar_ekran.py`.
