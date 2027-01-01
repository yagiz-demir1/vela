# G-2160 · Uzun vadeli yol haritası

`docs/yol-haritasi.md` eklendi: üç aşamada 24 madde; her birinin koddan okunmuş durumu, önceliği, bağımlılığı, gerekçesi ve
tamamlanma ölçütü var. Hiçbir özellik yazılmadı. `tests/test_yol_haritasi.py` beş alanı ve gösterilen dosyaların durduğunu denetler.

Koddan okunan durum: 16 kısmen var, 8 yok, tamamlanmış madde yok.

## Karar: yeni sıra eski ocak planının yerine geçer
0.1'den önce yeni özellik yok. 0.1'den sonra ilk iş hibrit karar sistemidir; Pine Script ve koşullu sepet ocaktan oraya kaydı ve
aralarındaki sıra korundu. Elenen seçenek: Pine Script'i silmek (son listede yoktu ama iptal de edilmedi).

## Karar: ayrı dosya
`YOL_HARITASI.md` yalnız mimari ilkeleri tutar (`tests/test_depo_duzeni.py`), `BACKLOG.md` yalnız hemen yapılacak görevleri.
Uzun vadeli maddeler bu yüzden `docs/` altındadır.

## Kalan
- Hypothesis, Exchange Calendars, QuantStats ve Pandera'nın kararı ve görevleri teknik denetim planında; o plan depoya girince 1.2–1.5 ona bağlanır.
- `HEDEF.md` 3.4 (gerçek işlem) ve 3.7 (daha çok kullanıcı) ile çelişiyor; o maddelere sıra gelmeden proje sahibi değiştirmeli.
