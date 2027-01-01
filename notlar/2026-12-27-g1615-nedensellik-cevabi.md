# G-1615: Nedensellik ekranının sunucu kısmı

Blok ekranının dördüncü işi ikiye bölündü: bu iş cevabı hazırlar, ekranın kendisi G-1791'dir.

- `vela.causal.five_years`: hissenin ya da sektörünün son beş yılı; toplam hareketin payları, yılların hareketi, grafik ve bloklar.
- `GET /api/causality/{symbol}` blokları kaynaklarıyla verir; kapalı kaynağın adı `sources_missing`dadır, bloklar yine gelir.
- `GET /api/causality/{symbol}/similar` açılan blokta istenir: o güne benzeyen geçmiş günler, yalnız ayrılmış dönemden önce.
- Sektör ortalamasının yüzdeliği satır satır hesaplanıyordu; numpy ile aynı sayı (test var). Emlak sektöründeki 34 hissenin benzer günleri
  14 sn yerine 4 sn, tek hisse 0,3 sn.

## Kararlar
- **Beş yıl yıl başından sayılır** ve temmuzda bir yıl ilerler: 27.12.2026'da da 04.01.2027'de de 2022'den başlar. Yoksa yılbaşında ekrandan
  bir yıl birden silinirdi.
- **Benzer bir şirketin fiyatı gelmezse** ekran yine açılır ve şirket adıyla yazılır. Hissenin ya da bir nedenin fiyatı gelmezse hesap yapılmaz.
- Almanya ile İngiltere ortak sepetteyse sektörün benzer günleri için öbür ülkenin borsası ve kuru da okunur; gelmezse o ülkenin şirketleri atlanır.
- Yol, ayrılmış dönemin (29.11.2024 sonrası) fiyatını okur: yalnız açıklama ekranı için verilmiş karar. Yapay zekâ bağlantısında aracı yoktur.

## Gerçek veriyle
Toplam hareket fiyatın kendisiyle aynı çıktı: PLD −%8,0, NVDA +%385,1, THYAO +%1.639,8 (temettü dahil).

## Testler
`tests/test_five_years.py`, `tests/test_influence.py` (yüzdelik).
