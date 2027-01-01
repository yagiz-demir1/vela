# G-2132 · Borsa genelinde imkânsız fiyat hareketi gece raporunda uyarır

Gece raporuna iki satır eklendi (`health.impossible_days`, `health.halted`):
- Aynı gün 20'den çok BIST hissesi fiyat sınırını 1 puandan fazla aşmışsa "UYARI": borsa seansı iptal etmiş ya da kaynak bir günü
  atlamıştır. 08.02.2023 satırı durduğunda 15.02.2023'te 221 hisse yakalanıyor.
- Borsasının 10'dan çok seansında işlem görmemiş hisseler. Bugün iki tane: OGN (14), 1COV.HM (37).

30.11.2015'ten bugüne bütün BIST geçmişinde tek uyarı 12.03.2020'dir (57 hisse): kaynakta 11.03.2020 kapanışları yok, iki günün düşüşü
tek günde görünüyor. Bilinen gün olarak yazıldı (`KNOWN_BREAKS`), her gece tekrarlanmaz.

## Karar: uyarı iş akışını kırmızı yapmaz
Veri yine yayımlanır: hata çoğu zaman kaynakta ve geçmiştedir, bir gece eski veriyle kalmak daha kötü. 30.11.2015 öncesi bakılmaz; sınır seans
başınaydı, 5–6.12.2000 krizindeki gerçek hareketler yanlış alarm verirdi.
