# G-1630: Finansallar tablo düğmeleri tablonun hemen üstünde

İstek (Yağız, 26.12): "bilanço nakit akışı gelir tablosu gibi kısımları değişen kısmın üstüne çekicez".

- Gelir tablosu / Bilanço / Nakit akışı ve "Ayrıntılı" düğmeleri sayfanın başından alınıp tablonun (ve kalem
  grafiğinin) hemen üstüne taşındı (`#finansal-tablo-secimi`).
- Karar: Yıllık / Çeyreklik / Tüm geçmiş yukarıda kaldı; özet kartları ve karşılaştırmayı da değiştiriyorlar.
- Test: `tests/tarayici/test_finansallar.py::test_table_buttons_sit_right_above_the_table`.
