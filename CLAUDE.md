@AGENTS.md

Claude: işe başlamadan `.claude/skills/vela-calisma/SKILL.md`yi oku (kurulum, test komutu, ekran görüntüsü, birleştirme ve sürüm).

## Token kuralları (19.12)
- `BACKLOG_ARSIV.md`, `KARARLAR_ARSIV.md` ve `ILERLEME.md`'yi baştan sona okuma: Grep ile ara; ekleme yaparken sadece dosyanın sonunu oku.
- `veri/` altındaki büyük csv/parquet dosyalarını (ör. `veri/jeopolitik/*.csv`) baştan sona açma: gereken satırı Grep ile bul ya da şemayı/özeti kısa bir Python komutuyla yazdır.
- `.claude/settings.json` önbelleği (`.cache/`), derleme çıktılarını ve `.env` dosyalarını okumayı yasaklar.
