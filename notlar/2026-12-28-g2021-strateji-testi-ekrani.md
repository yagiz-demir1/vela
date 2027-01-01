# G-2021 · Strateji testi: tek düğme, dört adım ekranda

Raporun başında, rakamların yanında "Stratejiyi test et" düğmesi durur. Basınca yalnız çapraz testin listeleri sorulur
(hazır öneri SP100 ve FTSE100; strateji o listede bulunduysa sıradaki) ve ilk üç adım geçilirse finalin açılacağı yazar.
Sunucusu G-2020'dir (`2026-12-28-g2020-strateji-testi-adimlari.md`).

- "Sınavlar" bölümünün başında Şans, Parametre, Çapraz, Final satırları; satıra basınca ayrıntısı aynı yerde açılır.
  Test başlamadıysa bölüm eskisi gibidir. Başladıysa aynı şeyi ölçen dört eski sınav (şans, komşu ayar, başka sembol,
  final) yerini bu satırlara bırakır.
- Düğme duruma göre durdurur, kaldığı yerden sürdürür, ölçülemeyeni yeniden dener ya da kayıtlı sonuca iner. Rapor
  kapansa da test sunucuda sürer; rapor yeniden açılınca kaldığı yer görünür.
- Test edilemeyen sonuçta (saatlik, Risk penceresi, kodsuz kayıt) düğme pasiftir ve nedeni yazar.
- Kod: `js/strategy-exam.js` (ekran), `js/exam-steps.js` (yazılar ve düğmenin hâli, saf işlevler).

## Karar: final yalnız strateji testinde açılır
- Grafik altındaki tek testten ve karşılaştırmadan "Dönem" seçimi, adaydan "Final dönemde bir kez test et" düğmesi ve
  onun adresi (`/api/research/candidates/{id}/final`) kalktı. Neden: aynı strateji bu kapılardan finale tekrar tekrar
  bakabiliyordu, "bir kez" kuralı tutmuyordu.
- Eski final kayıtları durur, açılır ve finale giren aday sayısına katılır.
- Final hesabının testleri aynı işlevi `tests/final_period.py` ile çağırır.

## Kalan
- `/api/strategy/test` `period: "final"` isteğini hâlâ kabul eder (bugünkü sinyal aynı hesabı kullanır); sayfadan gönderilmez.
- "Final başlangıcı" alanı duruyor: sınırı ileri alan kullanıcı saklanan veriyi geliştirmeye katar. Öyle bir sonuç
  strateji testine girmez ve uyarısı yazar.
- Puan G-2022'de, programın yazdığı rapor G-2023'te gelir.
