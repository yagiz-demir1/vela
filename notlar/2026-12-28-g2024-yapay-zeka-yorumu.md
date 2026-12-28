# G-2024: rapora yapay zekâ yorumu

- Raporun altında "Yapay zekayla ayrıntılı yazdır": hazır istek kopyalanır, bağlı yapay zekâ (MCP) sonucu okur ve dört bölüm yazar:
  mantığı, ne zaman kazanıp kaybettiği, adımların yorumu, riskler. Yorum gelince sayfada kendiliğinden görünür ("puanı değiştirmez").
- Yeni araçlar: `strategy_exam` (bitmiş testi okur) ve `save_exam_comment`; rehber konusu `exam`. Yapay zekâ testi başlatamaz.
- Kurallar `research/exam_comment.py`de, sunucuda denetlenir: `given` yapay zekânın gördüğü, `problem` reddetme nedeni.

## Kararlar

- **Final:** yalnız hükmü ve puanı görünür (kullanıcı onayı, 28.12). Getiri, şans olasılığı, finalist sayısı ve tarih verilmez; programın
  raporundaki final cümlesi de çıkar (`with_final=False`). Neden: aynı yapay zekâ strateji de arıyor.
- **Sayılar:** yorumdaki her sayı, okuduğu cevapta (yuvarlanmış hâliyle) bulunmalı. Türkçe ve İngilizce yazım kabul edilir; gün
  YYYY-AA-GG olarak denetlenir. Yazıyla yazılan sayı ("üçte ikisi") ve doğru sayının yanlış yerde kullanılması denetlenemez.
- **Tavsiye:** Türkçe, İngilizce ve Almanca emir, gereklilik ve öneri kalıpları reddedilir; "kural alır", "al-tut" serbesttir. Kalıp
  listesi her dolaylı anlatımı yakalayamaz; rehber de aynı kuralı söyler.
- Yorum adayın kaydındadır (`strategy_exams.comment`); bir adım yeniden ölçülürse silinir, çünkü eski sayıları anlatır.
  Yapay zekâ okuduğu sonucun `version`ını geri yollar: arada değişen sonuca eski yorum yazılamaz.
- Araç listesinin metin sınırı 19.800'den 20.700'e çıktı: iki yeni araç.

## Test

`tests/test_strateji_yorumu.py`, `tests/tarayici/test_strateji_testi_ekrani.py`. Gerçek bir yapay zekâ programıyla denenmedi; araçlar testte
MCP isteğiyle çağrılıyor. Fiyatlar yapaydır.
