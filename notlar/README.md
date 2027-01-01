# İş notları

Her iş (öneri) buraya **bir yeni dosya** ekler: ne yapıldı, hangi karar alındı, ne kaldı. Ortak bir günlüğe satır eklenmez; bu
yüzden aynı anda açık öneriler çakışmaz. Dizin de tutulmaz: dosya adları dizindir.

**Dosya adı:** `YYYY-AA-GG-g1536-kisa-konu.md` (küçük harf, Türkçe karaktersiz; görev numarası yoksa `YYYY-AA-GG-kisa-konu.md`).

```markdown
# G-1536, G-1537 · İşin kısa adı

Ne değişti ve neden, 1–5 satır. Ölçüm varsa sayısı.

## Karar: neye karar verildi
Yalnız sonraki işleri bağlayan bir karar varsa: karar, nedeni, elenen seçenek.

## Kalan
Yalnız bilinen eksik varsa.

## Görev
Yalnız iş `BACKLOG.md`'den geldiyse: görevin oradan taşınan metni.
```

Kurallar:

- Bitirilen her görev numarası `# ` başlığında tam yazılır ("G-1530…G-1534" yerine beşi de); testler biten görevi buradan bilir.
- Not en çok 4.000 karakterdir. Test listesi ve ayrıntılı ölçüm öneri açıklamasına yazılır.
- Birleşmiş not değişmez. Karar değişirse yeni not eskisinin dosya adını anar.
- Depo herkese açık: kişi adı, e-posta ve anahtar yazma.

Bul: `ls notlar | tail -15` (son işler), `grep -rniE '^#.*<konu>' notlar arsiv/KARARLAR.md` (kararlar).
25.12.2026'dan öncesi `arsiv/` altındadır.
