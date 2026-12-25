# G-1555, G-1556, G-1557 · Yapay zekâ bağlantısı: az token, tek çağrıda çok test, veri kapsamı

Ölçüm: aynı sahte veriyle, karakter / 3,3 ≈ token (kaba tahmin; asıl sayı yapay zekâya göre değişir).

| | önce | sonra |
|---|---|---|
| Araç tanımları (22 araç) | 6.200 | 4.100 |
| Gösterge rehberi | 2.900 | 500 + aranan |
| Hazır tarama listesi | 8.600 | 550 + aranan |
| Tek test (sade / katmanlı) | 1.140 / 1.580 | 210 / 510 |
| 6 test | 6 çağrı, 6.800 | 1 çağrı, 350 |
| 19 ayarlı arama (15 → 10 aday) | 2.600 | 560 |
| Listede test (25 → 15 satır) | 3.400 | 800 |

- G-1555: cevaplar kısa. Satırlar `columns` + `rows` tablosu, ölçüler dört anlamlı hane, boş alan yok, uzun notların ilk cümlesi. Uyarılar, ayarlar (parametre) ve fiyatlar kısalmaz; yan yana gelen testlerde dönem ve farklı koşullar yazar.
  Ayrıntı `get_result(detail=true)` ile, yeniden test etmeden (deneme sayısı artmaz); son 60 testin tam cevabı bellekte tutulur.
  Ayar nesnelerinin alanları araç tanımından rehbere taşındı; yanlış alan yine reddedilir.
- G-1556: `run_test` en çok 12 sembol ve 12 ayarı birlikte alır (toplam 24 test); her birleşim ayrı deneme sayılır ve geçmişe yazılır.
- G-1557: `data_coverage`: sembolün test edilebilir günleri, para birimi, saatlik veri var mı. Fiyat ve final dönemi göstermez.

`tests/test_ai_link.py::test_answers_stay_small` cevap boyunu sınırlar: yeni alan eklenip sınır aşılırsa alan ayrıntıya taşınmalı.
