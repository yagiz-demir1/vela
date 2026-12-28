# G-2023 · Strateji testi: programın yazdığı rapor

Test bitince raporun başında, puanın yanında kısa bir metin durur: ne yapıyor, sonuç, en güçlü yanı, en zayıf yanı,
sonraki adım. Yapay zekâ kullanılmaz. Metin test biterken pencere açıksa kendiliğinden görünür; düğme "Raporu göster" olur.

## Kurallar (`src/vela/research/exam_report.py`)
- Metin saklanmaz, testin kayıtlı adımlarından ve puanından yazılır: aynı sonuç hep aynı metni verir.
- Ne yapıyor: kod hazır bir stratejininkiyse (ayarları farklı olabilir) onun sayısız tanımı; değilse kodun başındaki
  yorum; o da yoksa kullandığı göstergeler. Yanında pozisyonda geçen gün payı ve işlem sayısı.
- Sonuç: puan, geçtiği adımlar, kalan ya da ölçülemeyen her adımın nedeni; final koştuysa finale giren aday sayısı.
- En güçlü yanı: puanının en büyük payını alan bölüm (en az %60). Eşitlikte sıra: final, çapraz, şans, parametre, risk.
- En zayıf yanı: en küçük payı alan ölçülmüş bölüm. Ölçülmeyen adım ve açılmayan final zayıf yan sayılmaz. 30'dan az
  işlem ayrıca yazar.
- Geleceğe bakan kodda güçlü yan yazılmaz: bütün adımların sonucu şişmiş olabilir.
- Sonraki adım: ilk engele göre tek öneri. Yatırım tavsiyesi vermez.

## Kararlar
- Cümleler sunucuda yazılır: yapay zekâ bağlantısı (G-2024) aynı metni okur. Her cümle ayrı satırdır, sayfadaki
  çevirmen İngilizce ve Almancaya cümle cümle çevirir; testi bütün cümle çeşitlerini dener.
- Risk denetimlerinde ölçülmeyen değer artık "geçemedi" değil "ölçülmedi"dir (puanı yine 0).

## Yanında düzeltilen
- Test bitince adım satırlarına puan yazılırken klavye odağı kayboluyordu (G-2022'den).
