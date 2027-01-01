# G-2260, G-2261, G-2262 · Faktör testleri, Tarayıcı ve Finansallar yerleşimi

Kullanıcı isteği (ekran görüntüleriyle).

- G-2260: Faktör testlerinde liste, oran, yön ve N sekmelerin ve çizginin altındaki satıra indi (üç sekmede de).
  Sırala / Puanla / Test et düğmesi sekme satırında kaldı (kırmızı kutunun dışındaydı).
- G-2261: Tarayıcıda koşullar ve "+ Koşul", liste ve sektörün altında kendi satırında.
- G-2262: Finansallar > Benzer şirketler: "Karşılaştır" başlığın hemen sağında; sembol kutusu onun sağında açılır.
  İstekte "tara düğmesi" yazıyordu; o bölümde tek düğme "Karşılaştır" olduğu için bu düğme taşındı.

Testler: `tests/tarayici/test_faktor_testi.py`, `test_tarayici.py`, `test_finansallar.py` (her birine bir yerleşim testi).
