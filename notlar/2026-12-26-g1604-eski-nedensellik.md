# G-1604 · Eski nedensellik ekranları ve motoru kalktı

Yerine Haberler → Olaylar geldi (G-1599…G-1603). Eski kod git geçmişinde durur.

**Ekrandan gidenler**
- Strateji atölyesi → İlişki istatistiği (bütün bölümleriyle) ve rehberdeki iki adımı.
- Ayarlar → Haber araması: Google aramasının aylık sınırı. Aramayı yalnız o sayfa kullanıyordu.

**Koddan gidenler**
- `causal/` altında soru, zincir, derin arama, olay etkisi, ileri kayıt ve paket modülleri; `/api/causal/*` yolları.
- `research/gemini.py`: "güçlü model" ve Google aramalı istek; ikisini de yalnız o sayfa çağırıyordu.
- Sözlüklerde yalnız bu ekranlarda geçen 700'den fazla metin.

**Kalanlar:** `headline_log`, `headline_archive`, `headlines`, `prefilter`, `accuracy`, `scan_health`, `wiki_log`,
`event_suggestions` (Haberler ve gizli depodaki işler kullanır). Ortak yardımcılar `causal/common.py`'de. `events.py` yalnız
modele verilen 105 haber türünü tutar; liste birebir aynı (`tests/test_causal_events.py` özetini denetler), yani sınıflama
istemi değişmedi.

## Karar: kullanıcının eski kayıtları silinmez
`veri/nedensellik/` klasörü diskte ve yedekte kalır (`web/backup.py`). Program eski deneme ve zincir kayıtlarını okumaz;
klasörde haber arşivi de durduğu için yolu değişmez.

## Karar: hizalı tablo kalır
`data/panel.py` gece işinin parçası: veri karnesi onunla ölçülür. Yalnız haber sütunları ve motorun yardımcıları kalktı.
GDELT, GPR, UCDP ve POLECAT dosyaları ile onları güncelleyen iş akışları da kaldı; tabloya sütun verirler.

## Karar: gizli depodaki iki iş birlikte kalkar
`olay-etkileri.yml` (her ayın 1'i) ve `gece-veri.yml`'nin olay kütüphanesi adımı silinen modülleri çağırıyordu. Aylık iş
silinmezse 1 Ocak'ta kırmızı olurdu; gece adımı eksik modülde kendini zaten atlıyor.

## Kalan
Sürümdeki eski `olay-kutuphanesi` ve `olay-etkileri` dosyaları gizli depoda durur; hiçbir program okumaz.
