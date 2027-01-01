# G-2134 · En düşük Python tek, test aracı ayrı, ölçütler QuantStats'la aynı

- `pyproject.toml` 3.11 diyordu; denenen ve README'de yazan en düşük sürüm 3.12. Artık ikisi de 3.12.
- `pytest` programın paket listesinden `requirements-test.txt`'e taşındı.
- Sharpe (faizsiz ve %3 faizle), Sortino, en büyük düşüş, yıllık getiri ve yıllık oynaklık; kazanan, kaybeden ve her gün işlem gören üç seride QuantStats 0.0.86
  ile 1e-6 içinde aynı. Hesaplarda değişiklik gerekmedi. Sayılar `tests/fixtures/quantstats_kiyas.json`'da sabittir, kütüphane eklenmedi.
