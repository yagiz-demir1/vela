# G-2148, G-2151, G-2154 · Nedensellik ekranının yanlış alarmları ve aynı sonuç testi

Üçü de matematik denetiminin bulgusudur (N-1, N-2, A-3). Yalnız sahte veriyle ölçüldü; final dönemi açılmadı.

**G-2148:** "Soru sor" ve "Benzer günler" şansı, olay günlerini takvimde kaydırarak hesaplar. Sert günler oynak dönemlerde toplandığı için
kaydırılan günler sakin kalıyor, hiçbir ilişki yokken "etki var" çıkıyordu. Artık hareket o güne kadarki oynaklığa, ortalama da
örneklerin kendi boyuna bölünür (`questions.calm_sizes`, `questions.pull`).

| İlişki yokken "etki var" (400 dünya, hedef %5) | Önce | Sonra |
|---|---|---|
| Soru sor, oynaklık sabit | %4–%6 | %4–%6 |
| Soru sor, kümelenen | %11–%38 | %3–%5 |
| Benzer günler, sabit | %6–%8 | %6 |
| Benzer günler, kümelenen | %20–%47 | %4–%6 |

Ekilen etki: Soru sor'da %91–%100, Benzer günler'de sonraki 5 günde %96–%100 bulunur.

**G-2151:** "Oil edges up … as US emergency crude falls" artık yükseliş okunur, "Stocks rally chokes" dışarıda kalır. Beş yıllık arşivde
14.368 yönlü başlıktan 6'sının yönü değişti ya da silindi, 330 yeni başlık yön kazandı ("edges up", "ticks down"). Yeniden yayımlanan
haber (aynı başlık, sondaki site adı sayılmaz; adresi de aynı ya da son 14 günde görülmüş) yalnız ilk günündedir. Günlük dosya 27–31 Aralık'ta 50 satırdan 38'e indi; bir sonraki günlük işte yenilenir.

**G-2154:** `tests/test_ayni_sonuc.py`: tekli test, toplu test, araştırma, karma portföy kolu, MCP ve sanal takip dört ölçüde aynı.

## Karar: şans yalnız oynaklığa bölerek düzelmez
Görev "hedef, o güne kadarki oynaklığa göre ölçeklenir" diyordu. Tek başına güçlü kümelenmede %5–%18 yanlış alarm bırakıyordu, çünkü olay
haftası oynaklığın yeni yükseldiği haftadır. Ortalamanın örneklerin kendi boyuna bölünmesi eklendi. Bedeli: oynak dönemlerde küçük
etkiler daha zor bulunur (nedenin hareketinin %15'i kadar bir bağ, sonraki hafta, güçlü kümelenmede önce %71, şimdi %28); önceki oranın bir bölümü
yanlış alarmdı.

"Benzer günler"de ekrandaki ortanca değişmedi; şans artık ortancanın değil, ölçeklenmiş ortalamanın şansıdır.

## Kalan
Sanal takip alışı ve satışı ayrı işlem yazar, tekli test ikisini bir işlem sayar; test alışları karşılaştırır.
