# Görev şablonu

`BACKLOG.md`'deki her görev bu biçimde yazılır. Biten görevin metni iş notuna taşınır (`notlar/README.md`).

```markdown
## [ ] G-000: Görevin kısa adı

**Hedef:** Tek cümle: bu görev bitince ne mümkün olacak.

**Bitme şartı (test):**
- Otomatik testle kontrol edilecek, ölçülebilir koşul 1
- Koşul 2

**Kabul testi (isteğe bağlı):** `tests/kabul/test_kabul_g000.py` — Claude önceden yazar; ajan değiştiremez, kodu bunu da geçmeli.

**Dokunulacak dosyalar:** `src/...`, `tests/...`

**Kapsam dışı:** Bu görevde yapılmayacak olanlar.

**Örnek girdi → çıktı:** `fonksiyon(girdi)` → `beklenen sonuç`
```

## Kurallar

- Görev tek bir öneride bitebilecek büyüklükte olmalı (kabaca 200 satırdan az değişiklik).
- Bitme şartı ölçülebilir olmalı. "İyileştir", "güzelleştir", "hızlandır" gibi ölçüsüz kelimeler kullanılmaz; kullanılacaksa bir sayıya bağlanır.
- Görev başka bir göreve bağlıysa adını yaz: "Önce G-003 bitmeli."
- Görev numaraları artarak gider ve tekrar kullanılmaz.
- Kabul testi `tests/kabul/` altında durur ve görevin modülü (ya da yeni parametresi) yokken kendini atlar (`pytest.importorskip` ya da imza kontrolü); böylece main'deki testler yeşil kalır.
