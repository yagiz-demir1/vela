# G-1930, G-1931 · Haberden konu ve sebep okuma, konu listesi olmadan

Nedensellik ekranı artık fiyattan değil haberden başlayacak. Bu parça haberi toplayan ve tartan koddur; ekran ve program henüz kullanmaz.

- `vela.data.gdelt_titles`: bir günün İngilizce, Almanca ve Türkçe haber başlıkları (GDELT Article List, günde ~250 bin).
- `vela.causal.headline_topics`: başlığın fiyat için söylediği sebep ("Oil prices fall on supply surplus") ve o gün çoğalan sözlerden konu.
- `vela.causal.news_day`: günün emtia ve şirket konuları; `python -m vela.causal.news_day 2026-12-16`.
- `veri/haber-konu/sozler.csv.gz`: genel sözlerin sıklığı (2025'ten rastgele 14 gün); seyrek söz konu olur.
- `company_names`: "Girişim Sermayesi" (GESAN), "Apple Bowl", "Über" (Uber), "Doug Ford", GeForce RTX, MSCI fonları gibi yanlış eşleşmeler kalktı.

Ölçüm:
- Kurallar yalnız 2026 başlıklarıyla yazıldı. Hiç bakılmamış 2022–2024'ten önceden seçilmiş 47 büyük olayda ilk sürüm bir kez denendi: 43'ü günün
  ilk 4 konusunda (emtia 27/27, şirket 16/20). Bu sürüm sonradan aynı olaylarla denetlendi (artık bakılmış sayılır): emtia 25/26, şirket 19/20.
- Konuları önceden okunmamış 9 günden rastgele 45 emtia konusunun 39'u doğru (elle okundu); ilk sürümde 45'te 35'ti.
- Bulunamayan: OPEC talep kısıntısı (10.09.2024) ve Ereğli depremi (kaynakta haberi yok).

## Karar: olay türü listesi yok
Kodda yalnız varlık adları ve "yükseldi / düştü" sözleri yazılıdır. Konu, o gün en az üç sitede geçen ve genelde seyrek olan sözdür; böylece ileride
çıkacak, bugün bilinmeyen olaylar da yakalanır. Elenen: elle yazılmış konu listesi (yeni olayı kaçırır), küçük eğitilmiş model (bakılmamış örnekte %37 doğru).

## Karar: önem fiyata bakmadan ölçülür
Önem, haberi yazan ayrı site sayısıdır. Tepkisiz haber de sayılır; fiyat sonraki adımda ölçülür. Sebep başlığın sözüdür, doğruluğu iddia edilmez.

## Kalan
- Emtia sebepleri yalnız İngilizce başlıktan okunur; şirket konuları üç dildedir.
- Şirket konularının çoğu ürün, dizi ya da mağaza haberidir; ekran site sayısına ve fiyata göre süzecek.
- Sonraki parça: 5 yıllık hazır veri ve günlük toplama.
