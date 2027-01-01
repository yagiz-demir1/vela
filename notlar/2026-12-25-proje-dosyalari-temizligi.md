# Proje dosyalarının temizliği

`KARARLAR.md`, `ILERLEME.md`, `BACKLOG.md` ve rehberler kısaldı; eski kayıtların tamamı `arsiv/` altına taşındı, satır kaybı
olmadığı betikle denetlendi. Son 60 birleştirmenin 50'si `ILERLEME.md`'ye, 33'ü `KARARLAR.md`'ye, 28'i `BACKLOG.md`'ye
dokunmuştu: hepsi aynı satırların sonuna eklediği için açık öneriler birbirini her birleştirmede çakıştırıyordu.

## Karar: her iş kendi not dosyasını ekler
- `notlar/` altında iş başına bir dosya; ilerleme ve karar aynı notta. Ortak günlük, ortak karar dosyası ve elle tutulan dizin yok.
- `BACKLOG.md` yalnız açık görevleri tutar. Biten görev silinir, metni nota taşınır.
- `KARARLAR.md` yer gösterici olarak kalır: kod yorumlarındaki "KARARLAR.md" atıfları geçerli olsun, program kodu değişmesin.
- Elenenler: `.gitattributes` ile `merge=union` (GitHub'ın bunu uyguladığı doğrulanmadı; uygulasa
  bile dosyalar şişmeye devam eder); ay başına bir dosya (aynı ayın işleri yine çakışır).
- Dosya boyları ve bu düzen `tests/test_depo_duzeni.py` ile korunur.
