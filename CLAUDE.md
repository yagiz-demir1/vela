@AGENTS.md

Claude: işe başlamadan `.claude/skills/vela-calisma/SKILL.md`yi oku (kurulum, test komutu, ekran görüntüsü, birleştirme ve sürüm).

## Token kuralları (19.12)
- `arsiv/` altındaki dosyaları baştan sona okuma: Grep ile ara (satırlar uzundur, sonuca `| cut -c1-300` ekle).
- `veri/` altındaki büyük csv/parquet dosyalarını (ör. `veri/jeopolitik/*.csv`) baştan sona açma: gereken satırı Grep ile bul ya da şemayı/özeti kısa bir Python komutuyla yazdır.
- `.claude/settings.json` önbelleği (`.cache/`), derleme çıktılarını ve `.env` dosyalarını okumayı yasaklar.
