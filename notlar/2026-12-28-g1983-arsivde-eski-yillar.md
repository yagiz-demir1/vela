# G-1983: haber arşivinde eski yılların haberi

Yağız 27.12: "tamam bun kalanları çıkaralım ve ilgili olanları alalım arşive". Nedensellik işinin 5 yıllık okumada onayladığı
haberler (2022 – Kasım 2026, 282 satır) gizli arşivin ay dosyalarına eklenecek; sayfa buna hazırlandı.

- Başka yılın tarihi yılıyla yazılır (gün başlığı, dönem, tarih süzgeci, haftalık çizimin ekseni).
- Günlük çizim arşivin son 90 günüdür: 5 yılın tek tük günü bugünün çubuklarını sıkıştırıyordu. Haftalık çizim bütün arşivdir.
- `model` sütunu `headline_archive.PAST` olan satırın yalnız günü bilinir: saat yazılmaz (`day_only`).

## Karar
- Veri kayda değil doğrudan arşiv sürümüne eklenir: tarama kaydı 13.12.2026'dan başlar ve yalnız kendi aylarını yeniden kurar; eski ay
  dosyalarına dokunmaz. Aralık 2026'nın 3 haberi bu yüzden eklenmez.
- `summary` alanı basından değil, yapay zekânın kısa yorumudur; "Yorum:" ile başlar.
