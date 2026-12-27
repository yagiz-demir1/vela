# G-1885, G-1886, G-1887, G-1888 · Finansallar: açıklanma günü, dolar karşılığı, noktalı grafik, yeni ekran

- **G-1885 açıklanma günleri:** `veri/bilanco_gunleri.csv` BIST şirketlerinin her dönem için KAP'taki ilk "Finansal Rapor" gününü
  taşır. `ekonomik-takvim.yml` hafta içi son 14 günü tek istekle ekler (`kayit/takvim` dalı), program dosyayı oradan indirir.
- **G-1886 dolar karşılığı:** ekran varsayılan olarak dolardır; şirket adının yanındaki USD / TRY seçimi saklanır. Her dönem kendi
  açıklandığı günün kuruyla çevrilir, büyüme dolar tutarlarından hesaplanır, piyasa değeri son kurla çevrilir. Enflasyon
  muhasebesinde rakam önce açıklandığı haline döner. Kur okunamazsa tablolar kendi parasıyla kalır.
- **G-1887 noktalar:** büyüme ve kârlılık yalnız yeni bilançoyla değişir; her bilanço bir noktadır, içi boş nokta tahmini FAVÖK.
- **G-1888 ekran:** ayarlar üstte, bölümler ince çizgiyle ayrılır, kutu yok. Büyük rakam kendi geçmişini açar (altı grafik yerine
  tek büyük grafik), kaleme basınca çubuk grafiği satırın altında açılır, "Ayrıntılı" satırları aynı tabloya ekler, benzer
  şirketler başlığa göre sıralanır (`js/financial-peers.js`). Açıklamalar "?" ipucunda ve rehberde.

THY'de gerçek veriyle: 2023 hasılatı 15,8 milyar $ (3 Nisan 2024 kuru), 2025 21,7 milyar $ (4 Mart 2026 kuru).

## Karar: kur, dönemin ortalaması değil bilançonun açıklandığı günün kurudur
İstenen ölçü bu. Sonucu: lira hızla düşerken yıl içindeki gelir ortalama kura göre daha düşük görünür (rehberde yazar).

## Karar: strateji testleri KAP günlerini kullanmaz
`fundamentals_pit` yasal son günü kullanmaya devam eder: geç tarafta kalmak geleceğe bakmayı önler. Dosya yalnız ekran içindir.

## Karar: program KAP'a sormaz
KAP sık sorguyu engelliyor (`kap.py`). Bütün geçmiş bir kez aylık aralıklarla toplandı; bir cevap en çok 2.000 satırdır.

## Kalan
Dosyada olmayan dönemde ve BIST dışında tarihi bilinmeyen bilançoda gün tahminidir, ekranda ≈ ile yazar.
