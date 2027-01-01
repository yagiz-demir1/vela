# Görev arşivi (25.12.2026'ya kadar)

Bu dosyaya ekleme yapılmaz: biten iş `notlar/` altına yazılır. Baştan sona okuma, Grep ile ara; buradaki görevler
bağımlılıkta bitmiş sayılır. Sıra `BACKLOG.md`'deki sıradır.

## Faz 1 – Çekirdek

## [x] G-001: Testler için örnek fiyat verisi

**Hedef:** Testlerin internete çıkmadan kullanacağı küçük, sabit fiyat verisi ve onu okuyan yardımcı fonksiyon.

**Bitme şartı (test):**
- `tests/fixtures/` altında iki CSV dosyası var: `yukselen.csv` ve `dalgali.csv`. Her biri 60 iş günü, sütunlar `date, open, high, low, close, volume`.
- Veriler el ile ya da sabit tohumlu (seed) bir betikle üretilmiş sentetik veridir; gerçek piyasa verisi değildir.
- `yukselen.csv`'de kapanış fiyatı her gün bir öncekinden yüksek; `dalgali.csv`'de en az 5 kez yön değiştiriyor.
- `tests/helpers.py` içindeki `load_fixture(name)` fonksiyonu tarihi indeks olan bir pandas DataFrame döndürür.
- Testler: satır sayısı 60; sütun adları doğru; tarihler artan sırada; eksik değer yok; her satırda `low <= open, close <= high`.

**Dokunulacak dosyalar:** `tests/fixtures/yukselen.csv`, `tests/fixtures/dalgali.csv`, `tests/helpers.py`, `tests/test_fixtures.py`

**Kapsam dışı:** İnternetten veri indirme, `src/` altındaki kod.

**Örnek girdi → çıktı:** `load_fixture("yukselen")` → 60 satırlık DataFrame, indeks `date`.

## [x] G-002: Basit ve üstel hareketli ortalama (SMA, EMA)

**Hedef:** Stratejilerin kullanacağı ilk iki gösterge.

**Bitme şartı (test):**
- `sma(series, window)` ve `ema(series, window)` fonksiyonları girdiyle aynı uzunlukta bir pandas Series döndürür.
- `sma`: `[1, 2, ..., 10]` serisi, `window=3` için son değer `9.0`; ilk 2 değer NaN.
- `ema`: `adjust=False` ve `alpha = 2 / (window + 1)` ile hesaplanır. `[1, 2, 3]` serisi, `window=2` için değerler yaklaşık `[1.0, 1.6667, 2.5556]` (4 basamak).
- `window < 1` için `ValueError`.

**Dokunulacak dosyalar:** `src/stratlab/indicators/__init__.py`, `src/stratlab/indicators/moving_averages.py`, `tests/test_moving_averages.py`

**Kapsam dışı:** Diğer göstergeler.

**Örnek girdi → çıktı:** `sma(pd.Series([1,2,3,4]), 2)` → `[NaN, 1.5, 2.5, 3.5]`

## [x] G-003: RSI göstergesi

**Hedef:** Wilder yöntemiyle RSI.

**Bitme şartı (test):**
- `rsi(close, window=14)` girdiyle aynı uzunlukta Series döndürür; ilk `window` değer NaN.
- Tanımlı bütün değerler 0 ile 100 arasında.
- Her gün yükselen bir seride son değer 100; her gün düşen bir seride 0.
- Hiç değişmeyen bir seride değerler NaN.
- `window < 2` için `ValueError`.

**Dokunulacak dosyalar:** `src/stratlab/indicators/rsi.py`, `src/stratlab/indicators/__init__.py`, `tests/test_rsi.py`

**Kapsam dışı:** Diğer göstergeler, stratejiler.

**Örnek girdi → çıktı:** `rsi(pd.Series(range(1, 31)), 14).iloc[-1]` → `100.0`

## [x] G-004: Tek varlık backtest motoru (maliyetsiz)

**Hedef:** Pozisyon serisinden (0 = nakit, 1 = alımda) günlük strateji getirisi ve sermaye eğrisi.

**Bitme şartı (test):**
- `run_backtest(close, positions)` sütunları `returns` ve `equity` olan bir DataFrame döndürür; `equity` 1.0'dan başlar.
- Bugünkü pozisyon yarının getirisine uygulanır (geleceği görme hatası yok): pozisyon bir gün kaydırılır.
- Pozisyon hep 1 ise son `equity`, `close` son değerinin ilk değerine oranına eşit (al-tut).
- Pozisyon hep 0 ise bütün getiriler 0, `equity` hep 1.0.
- 5 günlük elle hesaplanmış bir örnek: `close = [100, 110, 99, 99, 108.9]`, `positions = [1, 1, 0, 1, 1]` → son `equity` = `1.1 × 0.9 × 1.0 × 1.1` = `1.089`.
- `close` ve `positions` uzunlukları farklıysa `ValueError`.

**Dokunulacak dosyalar:** `src/stratlab/engine/__init__.py`, `src/stratlab/engine/backtest.py`, `tests/test_backtest.py`

**Kapsam dışı:** İşlem maliyetleri, çok varlık, açığa satış.

**Örnek girdi → çıktı:** yukarıdaki 5 günlük örnek.

## [x] G-005: İşlem maliyetleri

Önce G-004 bitmeli.

**Hedef:** Backtest'e komisyon ve spread'i temsil eden maliyet eklemek.

**Bitme şartı (test):**
- `run_backtest(close, positions, cost_bps=0)` parametresi eklenir; varsayılan 0 ve G-004 testleri değişmeden geçer.
- Pozisyonun her değiştiği gün `equity`, `(1 - cost_bps / 10000)` ile çarpılır.
- Hiç pozisyon değişikliği yoksa maliyetin etkisi 0.
- Fiyatı sabit bir seride bir alım ve bir satım, `cost_bps=10` ile son `equity` = `0.999 × 0.999`.
- Negatif `cost_bps` için `ValueError`.

**Dokunulacak dosyalar:** `src/stratlab/engine/backtest.py`, `tests/test_backtest.py`

**Kapsam dışı:** Kayma (slippage) modeli, vergi.

**Örnek girdi → çıktı:** sabit fiyat, `positions = [0, 1, 1, 0]`, `cost_bps=10` → son `equity` ≈ `0.998001`.

## [x] G-021: İşlem maliyeti düzeltmesi (öneri #6'dan kalan eksikler)

Önce G-005 bitmeli.

**Hedef:** G-005 birleştirildikten sonra incelemede bulunan iki eksiği gidermek: 0. gündeki alımın maliyeti düşülmüyor ve "pozisyon hiç değişmezse maliyet 0" şartının testi yok.

**Bitme şartı (test):**
- Başlangıçta nakitte olunduğu varsayılır: 0. gün pozisyon 1 ise bu bir değişikliktir ve 0. günün `equity` değeri `(1 - cost_bps / 10000)` ile çarpılır. Sabit fiyat, `positions = [1, 1, 1, 1]`, `cost_bps=10` → bütün `equity` değerleri `0.999`.
- `cost_bps=0` iken `equity` 1.0'dan başlar; G-004 testleri değişmeden geçer.
- Pozisyon hep 0 ise `cost_bps=10` ile de `equity` hep 1.0.
- Sabit fiyat, `positions = [0, 1, 1, 0]`, `cost_bps=10` → son `equity` ≈ `0.998001` (bugünkü davranış korunur).

**Not:** `tests/test_backtest.py`'deki 5 günlük örnek testine, öneri #6'da silinen elle hesap açıklamaları (her günün getirisi ve sermayesi) yorum olarak geri eklenir.

**Dokunulacak dosyalar:** `src/stratlab/engine/backtest.py`, `tests/test_backtest.py`

**Kapsam dışı:** Pozisyon büyüklüğüne göre maliyet, kayma (slippage) modeli.

**Örnek girdi → çıktı:** `run_backtest(pd.Series([100.0] * 4), pd.Series([1, 1, 1, 1]), cost_bps=10)["equity"]` → `[0.999, 0.999, 0.999, 0.999]`

## [x] G-006: Temel performans metrikleri

Önce G-004 bitmeli.

**Hedef:** Bir sermaye eğrisini özetleyen sayılar.

**Bitme şartı (test):**
- `src/stratlab/metrics/basic.py` içinde: `total_return`, `annual_return` (252 iş günü), `annual_volatility`, `sharpe` (risksiz faiz 0), `max_drawdown`.
- `max_drawdown([1.0, 1.2, 0.9, 1.1])` = `-0.25`.
- `total_return([1.0, 1.1, 1.21])` = `0.21` (4 basamak).
- Getirileri hep 0 olan bir seride volatilite 0 ve Sharpe NaN.
- Hepsi elle hesaplanmış örneklerle test edilir.

**Dokunulacak dosyalar:** `src/stratlab/metrics/__init__.py`, `src/stratlab/metrics/basic.py`, `tests/test_metrics.py`

**Kapsam dışı:** İsabet oranı, işlem sayısı, al-tut karşılaştırması.

**Örnek girdi → çıktı:** `max_drawdown(pd.Series([1.0, 1.2, 0.9, 1.1]))` → `-0.25`

## [x] G-007: Hareketli ortalama kesişimi stratejisi

Önce G-002 bitmeli.

**Hedef:** İlk strateji: kısa ortalama uzun ortalamanın üstündeyken alımda kal.

**Bitme şartı (test):**
- `ma_crossover_positions(close, fast, slow)` 0/1 değerli bir Series döndürür.
- Kısa ortalama uzun ortalamanın üstündeyse 1, değilse 0; ortalamaların henüz hesaplanamadığı ilk günler 0.
- `fast >= slow` için `ValueError`.
- `load_fixture("yukselen")` ile `fast=5, slow=20` için 20. günden sonra bütün pozisyonlar 1.

**Dokunulacak dosyalar:** `src/stratlab/strategies/__init__.py`, `src/stratlab/strategies/ma_crossover.py`, `tests/test_ma_crossover.py`

**Kapsam dışı:** Backtest motorunu çalıştırmak, parametre taraması.

**Örnek girdi → çıktı:** sürekli yükselen seri, `fast=2, slow=4` → 4. günden itibaren 1.

## [x] G-008: Al-tut karşılaştırmalı Markdown rapor

Önce G-004 ve G-006 bitmeli.

**Hedef:** Bir backtest sonucunu al-tut ile yan yana gösteren rapor.

**Bitme şartı (test):**
- `make_report(name, strategy_equity, benchmark_equity)` Markdown metni döndürür.
- Rapor bir başlık, iki sütunlu (Strateji, Al-tut) metrik tablosu ve "Fark" satırı içerir.
- Metrikler G-006 fonksiyonlarıyla hesaplanır; yüzdeler 2 basamaklı.
- Test: bilinen iki sermaye eğrisiyle üretilen raporda beklenen başlık ve sayılar geçiyor.

**Dokunulacak dosyalar:** `src/stratlab/reports/__init__.py`, `src/stratlab/reports/markdown.py`, `tests/test_report.py`

**Kapsam dışı:** Grafik, HTML, dosyaya yazma, arayüz.

**Örnek girdi → çıktı:** `make_report("MA 5/20", eq_strateji, eq_altut)` → `# MA 5/20` başlıklı, tablolu metin.

## [x] G-009: Çekirdek varlık evreni

**Hedef:** Faz 1'de test edilecek varlıkların tek bir yerde tanımlı olması.

**Bitme şartı (test):**
- `src/stratlab/data/universe.py` içinde `UNIVERSE` sözlüğü; gruplar ve içerik tam olarak:
  - `bist`: `THYAO.IS`, `ASELS.IS`, `KCHOL.IS`, `GARAN.IS`, `BIMAS.IS`
  - `dax`: `SAP.DE`, `SIE.DE`, `ALV.DE`, `DTE.DE`, `MBG.DE`
  - `nasdaq`: `AAPL`, `MSFT`, `NVDA`, `AMZN`, `GOOGL`
  - `endeksler`: `XU100.IS`, `^GDAXI`, `^NDX`
  - `emtia`: `GC=F` (altın), `CL=F` (WTI petrol), `BZ=F` (Brent petrol)
- `all_tickers()` tekrarsız düz liste döndürür; `group_of(ticker)` grubun adını döndürür; bilinmeyen ticker için `KeyError`.
- Testler: grup boyutları 5, 5, 5, 3, 3; `bist` hisseleri `.IS`, `dax` hisseleri `.DE` ile bitiyor; tekrar yok.

**Dokunulacak dosyalar:** `src/stratlab/data/__init__.py`, `src/stratlab/data/universe.py`, `tests/test_universe.py`

**Kapsam dışı:** Veri indirme; tam endeks bileşen listeleri (Faz 2).

**Örnek girdi → çıktı:** `group_of("GC=F")` → `"emtia"`

## [x] G-010: Veri indirme ve yerel önbellek

Önce G-001 ve G-009 bitmeli.

**Hedef:** Günlük fiyat verisini indirip yerelde saklayan, kaynağı değiştirilebilir bir katman.

**Bitme şartı (test):**
- `load_prices(ticker, start, end, source=None, cache_dir=".cache/prices")` sütunları `open, high, low, close, volume` olan, tarih indeksli bir DataFrame döndürür.
- `source` verilmezse yfinance kullanılır (bölünme ve temettü düzeltilmiş fiyatlar). Testlerde `source` olarak sahte bir fonksiyon verilir; testler internete çıkmaz.
- İlk çağrıda veri önbelleğe CSV olarak yazılır. Aynı parametrelerle ikinci çağrıda kaynak fonksiyonu hiç çağrılmaz (test: çağrı sayacı 1).
- Kaynak boş veri döndürürse `ValueError`.
- `requirements.txt`'ye `yfinance` eklenir.

**Dokunulacak dosyalar:** `src/stratlab/data/loader.py`, `src/stratlab/data/__init__.py`, `requirements.txt`, `tests/test_loader.py`

**Kapsam dışı:** Önbelleği güncelleme ya da uzatma mantığı, döviz çevirimi.

**Örnek girdi → çıktı:** `load_prices("THYAO.IS", "2020-01-01", "2020-03-31", source=sahte)` → sahte kaynağın verisi, aynı biçimde.

## [x] G-011: Bollinger bantları ve ATR

Önce G-002 bitmeli.

**Hedef:** İki gösterge daha.

**Bitme şartı (test):**
- `bollinger(close, window=20, k=2)` sütunları `mid, upper, lower` olan bir DataFrame döndürür. `mid` = SMA; bant genişliği = `k` × standart sapma (popülasyon, `ddof=0`). Sabit bir seride `upper == lower == mid`.
- `atr(high, low, close, window=14)` Wilder yöntemiyle hesaplanır. Gerçek aralık (true range) = `max(high - low, |high - önceki close|, |low - önceki close|)`; ilk ATR ilk `window` gerçek aralığın ortalaması.
- Elle örnek: `high = [10, 12, 11]`, `low = [8, 9, 9]`, `close = [9, 11, 10]`, `window = 2` → `[NaN, 2.5, 2.25]`.
- Sabit fiyatlı bir seride ATR 0.

**Dokunulacak dosyalar:** `src/stratlab/indicators/bollinger.py`, `src/stratlab/indicators/atr.py`, `src/stratlab/indicators/__init__.py`, `tests/test_bollinger.py`, `tests/test_atr.py`

**Kapsam dışı:** Stratejiler.

**Örnek girdi → çıktı:** yukarıdaki ATR örneği.

## [x] G-012: MACD göstergesi

Önce G-002 bitmeli.

**Hedef:** MACD, sinyal çizgisi ve histogram.

**Bitme şartı (test):**
- `macd(close, fast=12, slow=26, signal=9)` sütunları `macd, signal, hist` olan bir DataFrame döndürür.
- `macd` = `ema(close, fast) - ema(close, slow)` (G-002'deki `ema`); `signal` = `ema(macd, signal)`; `hist` = `macd - signal`.
- Sabit bir seride üç sütun da 0.
- `fast >= slow` için `ValueError`.

**Dokunulacak dosyalar:** `src/stratlab/indicators/macd.py`, `src/stratlab/indicators/__init__.py`, `tests/test_macd.py`

**Kapsam dışı:** Stratejiler.

**Örnek girdi → çıktı:** sabit seri → `macd`, `signal`, `hist` hep 0.

## [x] G-022: RSI'da Wilder başlatması ve bilinen örnek testi

Önce G-003 bitmeli.

**Hedef:** RSI'ı ATR (G-011) ile aynı Wilder yöntemiyle hesaplamak. İlk ortalama kazanç ve kayıp, ilk `window` değişimin basit ortalamasıdır; sonrakiler `(önceki × (window − 1) + bugünkü) / window`. Bugünkü üstel ortalama başlatması ilk 50–100 günde çok farklı değer veriyor (aşağıdaki örnekte ilk RSI 70.46 yerine 50.66).

**Bitme şartı (test):**
- Klasik örnek, `window=14`, 33 kapanış: `[44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64, 46.21, 46.25, 45.71, 46.45, 45.78, 45.35, 44.03, 44.18, 44.22, 44.57, 43.42, 42.66, 43.13]`.
- İlk 14 değer (indeks 0–13) NaN; indeks 14'ten itibaren RSI (±0.01): `[70.46, 66.25, 66.48, 69.35, 66.29, 57.92, 62.88, 63.21, 56.01, 62.34, 54.67, 50.39, 40.02, 41.49, 41.90, 45.50, 37.32, 33.09, 37.79]`.
- İlk değerin elle hesabı test içinde yorum olarak yazılır: ilk 14 değişimin ortalama kazancı 0.238571, ortalama kaybı 0.100000 → RS = 2.38571 → RSI = 100 − 100 / (1 + 2.38571) = 70.46.
- G-003'ün mevcut testleri değiştirilmeden geçer (sürekli yükselen seride 100, sürekli düşen seride 0, sabit seride NaN, ilk 14 değer NaN, pencere < 2 ise hata).

**Dokunulacak dosyalar:** `src/stratlab/indicators/rsi.py`, `tests/test_rsi.py`

**Kapsam dışı:** Diğer göstergeler ve stratejiler.

**Örnek girdi → çıktı:** yukarıdaki 33 kapanış → indeks 14'te RSI 70.46, son değer 37.79.

## [x] G-013: RSI ortalamaya dönüş stratejisi

Önce G-003 bitmeli.

**Hedef:** RSI düşükken al, yüksekken sat.

**Bitme şartı (test):**
- Yardımcı fonksiyon `threshold_positions(signal, low, high)`: sinyal `low`'un altına inince 1'e geçer, `high`'ın üstüne çıkınca 0'a döner, arada önceki pozisyonu korur; başlangıç 0.
- Elle örnek: sinyal `[50, 25, 40, 75, 50]`, `low = 30`, `high = 70` → `[0, 1, 1, 0, 0]`.
- `rsi_reversion_positions(close, window=14, low=30, high=70)` bu yardımcıyı RSI ile kullanır; RSI'nın hesaplanamadığı günler 0.
- `low >= high` için `ValueError`.

**Dokunulacak dosyalar:** `src/stratlab/strategies/rsi_reversion.py`, `src/stratlab/strategies/__init__.py`, `tests/test_rsi_reversion.py`

**Kapsam dışı:** Backtest motorunu çalıştırmak.

**Örnek girdi → çıktı:** yukarıdaki elle örnek.

## [x] G-014: 12-1 momentum stratejisi

**Hedef:** Son bir yılın getirisi (son ay hariç) pozitifse alımda kal.

**Bitme şartı (test):**
- `momentum_positions(close, lookback=252, skip=21)`: `t` gününde getiri = `close[t - skip] / close[t - lookback] - 1`; getiri > 0 ise 1, değilse 0. İlk `lookback` gün 0.
- Her gün yükselen bir seride ilk `lookback` günden sonra bütün pozisyonlar 1; her gün düşen bir seride hepsi 0.
- `skip >= lookback` için `ValueError`.

**Dokunulacak dosyalar:** `src/stratlab/strategies/momentum.py`, `src/stratlab/strategies/__init__.py`, `tests/test_momentum.py`

**Kapsam dışı:** Birden çok varlık arasında sıralama (kesitsel momentum).

**Örnek girdi → çıktı:** `momentum_positions(pd.Series(range(1, 301)), 252, 21)` → ilk 252 değer 0, sonrası 1.

## [x] G-015: Bollinger kırılım stratejisi

Önce G-011 bitmeli.

**Hedef:** Fiyat üst bandı aşınca al, orta bandın altına inince sat.

**Bitme şartı (test):**
- `bollinger_breakout_positions(close, window=20, k=2)`: kapanış üst bandın üstüne çıkınca 1'e geçer, orta bandın altına inince 0'a döner, arada önceki pozisyonu korur; bantların hesaplanamadığı günler 0.
- Elle kurulmuş bir seriyle test: uzun süre sabit fiyattan sonra ani bir yükseliş 1'e geçirir; ardından orta bandın altına düşüş 0'a döndürür.

**Dokunulacak dosyalar:** `src/stratlab/strategies/bollinger_breakout.py`, `src/stratlab/strategies/__init__.py`, `tests/test_bollinger_breakout.py`

**Kapsam dışı:** Açığa satış.

**Örnek girdi → çıktı:** 25 gün 100, sonra 110 → o gün pozisyon 1.

## [x] G-016: MACD stratejisi

Önce G-012 bitmeli.

**Hedef:** MACD sinyal çizgisinin üstündeyken alımda kal.

**Bitme şartı (test):**
- Yardımcı fonksiyon `cross_positions(a, b)`: `a > b` olan günler 1, diğerleri 0; iki seriden biri NaN ise 0.
- Elle örnek: `a = [1, 2, 3, 2]`, `b = [2, 2, 1, 3]` → `[0, 0, 1, 0]`.
- `macd_positions(close, fast=12, slow=26, signal=9)` = `cross_positions(macd, signal)`.

**Dokunulacak dosyalar:** `src/stratlab/strategies/macd_strategy.py`, `src/stratlab/strategies/__init__.py`, `tests/test_macd_strategy.py`

**Kapsam dışı:** Histogram tabanlı varyantlar.

**Örnek girdi → çıktı:** yukarıdaki elle örnek.

## [x] G-017: İşlem sayısı ve isabet oranı

Önce G-004 bitmeli.

**Hedef:** Bir stratejinin kaç işlem yaptığını ve işlemlerin ne kadarının kârlı olduğunu ölçmek.

**Bitme şartı (test):**
- `trade_count(positions)`: 0'dan 1'e geçişlerin sayısı. `[0, 1, 1, 0, 1, 0]` → 2.
- `hit_rate(close, positions)`: G-004'teki backtest kuralıyla (pozisyon bir gün kaydırılır) her işlemin toplam getirisi hesaplanır; kârlı işlemlerin oranı döner.
- Elle örnek: `close = [100, 110, 110, 90, 100, 105]`, `positions = [0, 1, 1, 0, 1, 0]` → ilk işlem zararda (-%18,18), ikinci kârda (+%5) → `0.5`.
- Hiç işlem yoksa `hit_rate` NaN.

**Dokunulacak dosyalar:** `src/stratlab/metrics/trades.py`, `src/stratlab/metrics/__init__.py`, `tests/test_trades.py`

**Kapsam dışı:** Ortalama işlem süresi, işlem listesi raporu.

**Örnek girdi → çıktı:** yukarıdaki elle örnek → `0.5`.

## [x] G-018: Komut satırından backtest

Önce G-007, G-008, G-010 ve G-013 – G-017 bitmeli.

**Hedef:** Tek komutla bir varlıkta bir stratejiyi test edip rapor üretmek.

**Bitme şartı (test):**
- `python -m stratlab.run --ticker THYAO.IS --strategy ma_crossover --start 2015-01-01` komutu `reports/THYAO.IS_ma_crossover.md` dosyasını yazar.
- Test edilebilirlik için `src/stratlab/run.py` içinde `main(argv: list[str], source=None) -> int` fonksiyonu bulunur; `source` G-010'daki `load_prices`'a iletilir. Komut satırından çalışınca `sys.exit(main(sys.argv[1:]))`.
- Seçenekler: `--ticker`, `--strategy`, `--start`, `--end` (varsayılan bugün), `--cost-bps` (varsayılan 10), `--reports-dir` (varsayılan `reports`).
- Strateji adları `STRATEGIES` sözlüğünden gelir (`src/stratlab/strategies/__init__.py`): `ma_crossover`, `rsi_reversion`, `momentum_12_1`, `bollinger_breakout`, `macd`. Her biri `close` alıp pozisyon serisi döndüren bir fonksiyondur (varsayılan parametrelerle).
- Veri temizliği: kapanışı boş (NaN) olan günler stratejiye verilmeden önce atılır. Test: ortasında NaN olan sahte veride rapor yine üretilir ve sayılar NaN değildir.
- Al-tut, aynı maliyetle `run_backtest(close, hep 1 olan pozisyon, cost_bps)` olarak hesaplanır; rapor G-008'deki `make_report` ile üretilir. Raporun sonuna G-017'deki işlem sayısı ve isabet oranı satırları eklenir.
- Test: sahte veriyle çalıştırılır; rapor dosyası oluşur, başlığı doğru (`# THYAO.IS – ma_crossover` gibi), işlem sayısı satırı var; bilinmeyen strateji adı çıkış kodu 2 ile biter.
- Depo kökündeki `reports/` klasörü `.gitignore`'a **`/reports/`** olarak eklenir (başındaki `/` şart: `src/stratlab/reports/` paketi git dışı kalmamalı).

**Dokunulacak dosyalar:** `src/stratlab/run.py`, `src/stratlab/strategies/__init__.py`, `.gitignore`, `tests/test_run.py`

**Kapsam dışı:** Birden çok varlığı aynı anda test etmek, arayüz, gerçek internetten veri çeken test.

**Örnek girdi → çıktı:** yukarıdaki komut → `reports/THYAO.IS_ma_crossover.md`.

## [x] G-019: Streamlit arayüzü (tek sayfa)

Önce G-017 ve G-018 bitmeli.

**Hedef:** Varlık ve strateji seçip sonucu grafikle görmek.

**Bitme şartı (test):**
- Hesaplama arayüzden ayrı bir fonksiyonda: `run_selected(ticker, strategy, start, end, cost_bps, source=None)` → sermaye eğrisi (strateji ve al-tut) ve metrik tablosu. Bu fonksiyon sahte veri kaynağıyla test edilir.
- `src/stratlab/ui/app.py`: kenar çubuğunda varlık (G-009 evreni), strateji, tarih aralığı ve maliyet seçimi; "Çalıştır" ile sermaye eğrisi grafiği ve metrik tablosu (işlem sayısı ve isabet oranı dahil). Metinler Türkçe.
- Arayüz testi: `streamlit.testing.v1.AppTest` ile uygulama hatasız açılıyor.
- `requirements.txt`'ye `streamlit` eklenir.

**Dokunulacak dosyalar:** `src/stratlab/ui/__init__.py`, `src/stratlab/ui/app.py`, `src/stratlab/ui/logic.py`, `requirements.txt`, `tests/test_ui.py`

**Kapsam dışı:** Birden çok sayfa, kullanıcı hesabı, sunucuya yükleme.

**Örnek girdi → çıktı:** `streamlit run src/stratlab/ui/app.py` → tarayıcıda tek sayfalık arayüz.

## [x] G-020: Faz 1 kapanışı: uçtan uca test ve kullanım kılavuzu

Önce G-019 bitmeli.

**Hedef:** Faz 1'in bitme şartının otomatik olarak kontrol edilmesi ve kullanım talimatının yazılması.

**Bitme şartı (test):**
- `tests/test_faz1.py`: 5 stratejinin hepsi iki örnek veri dosyasıyla hatasız çalışıyor ve her biri için rapor üretiliyor.
- `README.md` (Türkçe): projenin ne olduğu, kurulum, testler, komut satırı ve arayüzün nasıl çalıştırılacağı.

**Dokunulacak dosyalar:** `tests/test_faz1.py`, `README.md`

**Kapsam dışı:** Faz 2 işleri.

**Örnek girdi → çıktı:** `python -m pytest tests/test_faz1.py` → geçiyor.

## Faz 2 – Kayıt ve karşılaştırma

**Faz 2 bitme şartı (öneri):** bütün çekirdek evren × 5 strateji sonuçları veritabanında; karşılaştırma sayfasında strateji ve al-tut yan yana görülüyor; her sonuç geliştirme/final dönemi, işlem sayısı yeterliliği ve deflated Sharpe ile işaretli; bütün testler yeşil.

## [x] G-023: Veri temizliği: boş ve pozitif olmayan fiyatlar

Önce G-018 ve G-019 bitmeli.

**Hedef:** Kapanışı boş (NaN) ya da sıfır/negatif olan günlerin stratejiye girmeden atılması ve bunun raporda not edilmesi (ör. Nisan 2020'de WTI vadeli fiyatı negatifti; CL=F'de MACD stratejisi bu yüzden −%295 gibi imkânsız bir sonuç verdi).

**Bitme şartı (test):**
- `src/stratlab/data/cleaning.py` içinde `clean_prices(df) -> tuple[pd.DataFrame, list[str]]`: kapanışı NaN ya da ≤ 0 olan satırları atar; atılan her neden için Türkçe bir not döndürür (ör. `"1 gün atıldı: kapanış ≤ 0 (2020-04-20)"`, `"1 gün atıldı: kapanış boş"`).
- Kapanışlar `[10, -5, 0, NaN, 12]` olan beş günlük veride sonuç 2 satır (10 ve 12) ve 2 not.
- Temiz veride (hepsi > 0) sonuç girdiyle aynı ve not listesi boş.
- `run_selected` (G-019) ve komut satırı (G-018) `dropna` yerine `clean_prices` kullanır; `run_selected` sonucuna `"notes"` anahtarı eklenir; komut satırı notları rapor sonuna `## Veri notları` başlığıyla yazar.
- Test: sahte kaynakta bir gün kapanış −37.63 olan veriyle `run_selected` çalışır; stratejinin ve al-tut'un toplam getirisi −1'den büyük (−%100'ün altına inemez) ve `notes` boş değil.
- Test: aynı sahte kaynakla komut satırı (`main([...], source=...)`, geçici rapor ve önbellek klasörü) 0 döndürür ve rapor `## Veri notları` başlığını içerir; temiz veride bu başlık yoktur.
- Mevcut testler değiştirilmeden geçer.

**Dokunulacak dosyalar:** `src/stratlab/data/cleaning.py`, `src/stratlab/ui/logic.py`, `src/stratlab/run.py`, `tests/test_cleaning.py`

**Kapsam dışı:** Vadeli kontrat devri düzeltmesi, döviz çevirimi.

**Örnek girdi → çıktı:** kapanışlar `[10, -5, 0, NaN, 12]` → 2 satır, 2 not.

## [x] G-024: Türkçe sayı biçimi

Önce G-008 bitmeli.

**Hedef:** Rapor ve arayüzdeki sayıların Türkçe biçimde yazılması (ondalık virgül, "−%0,00" yerine "%0,00").

**Bitme şartı (test):**
- `src/stratlab/reports/format.py` içinde `fmt_pct(x)` ve `fmt_num(x)`:
  - `fmt_pct(0.2112)` → `"%21,12"`; `fmt_pct(-0.25)` → `"-%25,00"`; `fmt_pct(-0.00001)` → `"%0,00"` (eksi sıfır yazılmaz); `fmt_pct(12.345)` → `"%1.234,50"` (binlik ayırıcı nokta); `fmt_pct(NaN)` → `"–"`.
  - `fmt_num(1.234)` → `"1,23"`; `fmt_num(-0.004)` → `"0,00"`; `fmt_num(NaN)` → `"–"`.
- `make_report` (G-008) bu fonksiyonları kullanır. G-008 testlerindeki beklenen metinler sadece yeni biçime çevrilir (ör. `"%21.00"` → `"%21,00"`, `"-%25.00"` → `"-%25,00"`); testlerde başka bir şey değişmez.
- Komut satırı raporundaki isabet oranı da `fmt_pct` ile yazılır (test: isabet oranı 0.5 olan çalıştırmada raporda `%50,00` geçer).

**Dokunulacak dosyalar:** `src/stratlab/reports/format.py`, `src/stratlab/reports/markdown.py`, `src/stratlab/run.py`, `tests/test_format.py`, `tests/test_report.py`

**Kapsam dışı:** Arayüz değişikliği (G-025).

**Örnek girdi → çıktı:** `fmt_pct(0.2112)` → `"%21,12"`

## [x] G-025: Arayüzde strateji ve al-tut yan yana

Önce G-023 ve G-024 bitmeli.

**Hedef:** Tek varlık sayfasında her metriğin strateji, al-tut ve fark olarak yan yana görülmesi (`HEDEF.md` ilke 5: her sonuç al-tut ile karşılaştırılır).

**Bitme şartı (test):**
- `src/stratlab/reports/comparison.py` içinde `comparison_table(strategy_equity, benchmark_equity) -> pd.DataFrame`: indeks metrik adları (`Toplam Getiri`, `Yıllık Getiri`, `Yıllık Volatilite`, `Sharpe Oranı`, `En Büyük Düşüş`), sütunlar `Strateji`, `Al-tut`, `Fark` (ham sayılar, Fark = Strateji − Al-tut).
- Test: strateji eğrisi `[1.0, 1.1, 1.21]`, al-tut `[1.0, 1.05, 1.1025]` → `Toplam Getiri` satırı `0.21`, `0.1025`, `0.1075` (±1e-9).
- `make_report` tabloyu bu fonksiyondan üretir; G-008 ve G-024 testleri değişmeden geçer.
- `run_selected` sonucuna `"comparison"` anahtarı eklenir (test: sahte kaynakla sonucu 5 satır × 3 sütun); arayüz bu tabloyu G-024 biçimleriyle gösterir; işlem sayısı ve isabet oranı tablonun altında kalır.
- Arayüz testi (AppTest) hatasız açılır; mevcut arayüz testleri değişmeden geçer.

**Dokunulacak dosyalar:** `src/stratlab/reports/comparison.py`, `src/stratlab/reports/markdown.py`, `src/stratlab/ui/logic.py`, `src/stratlab/ui/app.py`, `tests/test_comparison.py`

**Kapsam dışı:** Birden çok varlığı karşılaştırma (G-028).

**Örnek girdi → çıktı:** yukarıdaki iki eğri → `Fark` sütununda Toplam Getiri `0.1075`.

## [x] G-026: Sonuç veritabanı (SQLite)

**Hedef:** Her backtest çalıştırmasının kalıcı olarak saklanması ve sonradan okunabilmesi.

**Bitme şartı (test):**
- `src/stratlab/results/db.py` içinde `save_run(db_path, run: dict) -> int` (yeni satırın id'si) ve `load_runs(db_path) -> pd.DataFrame`. Veritabanı ve `runs` tablosu yoksa ilk kayıtta oluşturulur. Sadece Python'un yerleşik `sqlite3` modülü kullanılır.
- `runs` sütunları: `id, created_at (UTC, ISO), ticker, grp, strategy, params (JSON metin), start, end, cost_bps, period ('gelistirme' ya da 'final'), total_return, annual_return, annual_volatility, sharpe, max_drawdown, trades, hit_rate, bench_total_return, bench_sharpe, bench_max_drawdown, n_days, notes, error`.
- Test (geçici klasörde): iki kayıt kaydedilir; `load_runs` 2 satır döndürür; sayılar ve `params` sözlüğü (JSON'dan geri çevrilince) aynı; `id`'ler 1 ve 2.
- `error` dolu, metrikleri boş (NaN/None) bir kayıt da kaydedilip okunabilir.

**Dokunulacak dosyalar:** `src/stratlab/results/__init__.py`, `src/stratlab/results/db.py`, `tests/test_results_db.py`

**Kapsam dışı:** Toplu çalıştırma (G-027), arayüz (G-028).

**Örnek girdi → çıktı:** `save_run("t.sqlite", {...})` → `1`; `load_runs("t.sqlite")` → 1 satırlık DataFrame.

## [x] G-027: Toplu çalıştırma (bütün varlıklar × stratejiler)

Önce G-023 ve G-026 bitmeli.

**Hedef:** Tek komutla seçilen varlık ve stratejilerin hepsinin çalıştırılıp sonuçlarının veritabanına yazılması.

**Bitme şartı (test):**
- `src/stratlab/batch.py` içinde `run_batch(tickers, strategies, start, end, cost_bps, db_path, source=None, cache_dir=".cache/prices") -> pd.DataFrame` (bu çalıştırmada kaydedilen satırlar). Her kombinasyon `run_selected` (G-019) ile çalışır; al-tut metrikleri `bench_equity`'den hesaplanır; `grp` `group_of` (G-009) ile, `params` `STRATEGY_PARAMS` sözlüğünden (aşağıda) gelir; `n_days` = `len(strat_equity)`; `notes` = `run_selected` notlarının `"; "` ile birleşimi; `period` şimdilik hep `'gelistirme'`.
- `src/stratlab/strategies/__init__.py`'ye `STRATEGY_PARAMS` eklenir: her stratejinin varsayılan parametreleri (ör. `"ma_crossover": {"fast": 50, "slow": 200}`); sarmalayıcı fonksiyonlar parametreleri bu sözlükten alır. Test: her strateji için, test verisinde `STRATEGIES[ad](close)` ile alttaki fonksiyonun `**STRATEGY_PARAMS[ad]` ile çağrılması aynı sonucu verir.
- Bir kombinasyon hata verirse çalışma durmaz; o satır `error` dolu olarak kaydedilir.
- Komut satırı: `python -m stratlab.batch --tickers all --strategies all --start 2015-01-01 --db results/sonuclar.sqlite` (`all` = G-009'daki bütün varlıklar / bütün stratejiler; virgülle liste de verilebilir). Depo kökündeki `/results/` `.gitignore`'a eklenir.
- Test (sahte kaynak, geçici klasör): 2 varlık × 2 strateji → veritabanında 4 satır; kaynağı hata veren üçüncü bir varlık eklenince 6 satır, 2'sinde `error` dolu.

**Dokunulacak dosyalar:** `src/stratlab/batch.py`, `src/stratlab/strategies/__init__.py`, `.gitignore`, `tests/test_batch.py`

**Kapsam dışı:** Arayüz, ayrılmış dönem (G-030), parametre taraması.

**Örnek girdi → çıktı:** 2 × 2 sahte çalıştırma → 4 satır.

## [x] G-028: Karşılaştırma (benchmark) sayfası

Önce G-024 ve G-027 bitmeli.

**Hedef:** Veritabanındaki bütün sonuçların arayüzde tek sayfada, al-tut ile yan yana görülmesi.

**Bitme şartı (test):**
- `src/stratlab/ui/compare.py` içinde saf fonksiyonlar:
  - `comparison_frame(runs, groups=None, strategies=None) -> pd.DataFrame`: hatasız satırlar; sütunlar `Grup, Varlık, Strateji, Strateji getirisi, Al-tut getirisi, Getiri farkı, Sharpe, Al-tut Sharpe, Sharpe farkı, En büyük düşüş, İşlem, Yeterli işlem`; `Sharpe farkı`na göre büyükten küçüğe sıralı. `Yeterli işlem`, işlem sayısı ≥ `MIN_TRADES` (= 30) ise `True`.
  - `beat_count(frame) -> tuple[int, int]`: Sharpe'ı al-tut'tan büyük olan satır sayısı ve toplam satır.
  - `sharpe_diff_pivot(frame) -> pd.DataFrame`: satırlar varlık, sütunlar strateji, değerler Sharpe farkı.
- Test: elle hazırlanmış 5 satırlık `runs` (2 varlık, 2 strateji; 4 hatasız satırın sadece 1'inde Sharpe al-tut'tan büyük; 5. satırda `error` dolu): `comparison_frame` 4 satır döndürür ve `Sharpe farkı` azalan sırada; `beat_count` → `(1, 4)`; grup filtresiyle sadece o grubun satırları kalır; `sharpe_diff_pivot` boyutu 2 × 2; işlem sayısı 29 olan satırda `Yeterli işlem` `False`, 30 olanda `True`.
- Streamlit çok sayfalı yapı: `src/stratlab/ui/pages/1_Karsilastirma.py`. Kenar çubuğunda veritabanı yolu (varsayılan `results/sonuclar.sqlite`), grup ve strateji filtreleri. Sayfada: "Al-tut'u Sharpe'ta geçen: X / N" satırı, karşılaştırma tablosu (G-024 biçimleriyle) ve Sharpe farkı tablosu (varlık × strateji). Veritabanı yoksa hata değil, "Önce toplu çalıştırma yapın: python -m stratlab.batch ..." uyarısı gösterilir.
- Arayüz testi (AppTest, geçici veritabanıyla): sayfa hatasız açılır ve tablo görünür; veritabanı yokken uyarı görünür.

**Dokunulacak dosyalar:** `src/stratlab/ui/compare.py`, `src/stratlab/ui/pages/1_Karsilastirma.py`, `tests/test_compare.py`

**Kapsam dışı:** Grafikler, ayrılmış dönem filtresi (G-030'dan sonra eklenir).

**Örnek girdi → çıktı:** 4 satırlık sonuç → "Al-tut'u Sharpe'ta geçen: 1 / 4".

## [x] G-029: Strateji kartları

Önce G-027 bitmeli.

**Hedef:** Her stratejinin kaynağı, hipotezi, kuralları ve parametreleriyle kayıtlı olması (`HEDEF.md` ilke 4).

**Bitme şartı (test):**
- `src/stratlab/strategies/cards.py` içinde `StrategyCard` (dataclass: `name, title, source, hypothesis, rules, params, added`) ve `CARDS: dict[str, StrategyCard]`.
- Kaynaklar: `ma_crossover` → Brock, Lakonishok ve LeBaron (1992), "Simple Technical Trading Rules and the Stochastic Properties of Stock Returns"; `rsi_reversion` → J. Welles Wilder (1978), "New Concepts in Technical Trading Systems"; `momentum_12_1` → Moskowitz, Ooi ve Pedersen (2012), "Time Series Momentum"; `bollinger_breakout` → John Bollinger (2001), "Bollinger on Bollinger Bands"; `macd` → Gerald Appel (1970'lerin sonu).
- Test: `STRATEGIES`'teki her ad için kart var; bütün alanlar boş değil; `params`, `STRATEGY_PARAMS` (G-027) ile aynı; `added` `YYYY-MM-DD` biçiminde.
- Tek varlık sayfasında seçilen stratejinin kartı (başlık, kaynak, hipotez, kurallar, parametreler) strateji seçiminin altında gösterilir; arayüz testi hatasız açılır.

**Dokunulacak dosyalar:** `src/stratlab/strategies/cards.py`, `src/stratlab/ui/app.py`, `tests/test_cards.py`

**Kapsam dışı:** Kartların arayüzden düzenlenmesi (Faz 3).

**Örnek girdi → çıktı:** `CARDS["rsi_reversion"].source` → `"J. Welles Wilder (1978), New Concepts in Technical Trading Systems"`

## [x] G-030: Ayrılmış dönem (son 2 yıl)

Önce G-027 bitmeli.

**Hedef:** Son 2 yılın sadece açıkça istenen final testinde kullanılması; bütün geliştirme ve karşılaştırmaların bu dönem hariç yapılması (aşırı uyuma karşı koruma).

**Bitme şartı (test):**
- `src/stratlab/validation/holdout.py` içinde `split_holdout(df, years=2) -> tuple[pd.DataFrame, pd.DataFrame]` (geliştirme, final): `sınır = son tarih − years yıl` (`pd.DateOffset(years=years)`); final dönem tarihi sınırdan büyük olan günler, geliştirme dönemi geri kalanı. Çakışma yok; ikisinin birleşimi girdiye eşit.
- Test: 2015-01-01 – 2024-12-31 iş günü verisinde (`pd.bdate_range`) final 2023-01-02 ile başlar; geliştirme 2022-12-30'da biter.
- `run_selected`'e `period=None` parametresi eklenir (`None`, `"gelistirme"` ya da `"final"`). Pozisyonlar her zaman bütün veride hesaplanır (göstergeler geçmişi kullanabilsin diye); `period` verilmişse kapanış ve pozisyonlar `split_holdout` ile o döneme kesilir, sonra strateji ve al-tut backtest'i sadece o dönemde çalışır. `period=None` iken sonuç eskisiyle aynıdır (mevcut testler değişmeden geçer).
- `run_batch`'e `final=False` parametresi eklenir: varsayılan olarak `period="gelistirme"` ile çalışır ve veritabanına `'gelistirme'` yazar; `final=True` ise `period="final"` ve `'final'` yazar. Komut satırına `--final` seçeneği eklenir.
- Test: sahte 5 yıllık veride `run_batch` varsayılan çalışmada `n_days` geliştirme dönemi gün sayısına eşit; `final=True` ile final dönemi gün sayısına eşit.

**Dokunulacak dosyalar:** `src/stratlab/validation/__init__.py`, `src/stratlab/validation/holdout.py`, `src/stratlab/ui/logic.py`, `src/stratlab/batch.py`, `tests/test_holdout.py`

**Kapsam dışı:** Arayüzde dönem filtresi.

**Örnek girdi → çıktı:** 2015–2024 verisi → final 2023-01-02'de başlar.

## [x] G-031: Olasılıksal ve deflated Sharpe

**Hedef:** Çok sayıda deneme yapıldığında Sharpe'ın şansla yüksek çıkma ihtimalini hesaba katan ölçü (Bailey ve López de Prado, "The Deflated Sharpe Ratio", 2014).

**Bitme şartı (test):**
- `src/stratlab/validation/dsr.py` içinde, sadece standart kütüphane (`statistics.NormalDist`) ile:
  - `probabilistic_sharpe(sr, sr_star, n, skew, kurt) -> float` = Φ((sr − sr_star) · √(n − 1) / √(1 − skew · sr + (kurt − 1) / 4 · sr²)). `sr` dönem başına (yıllıklandırılmamış) Sharpe; `kurt` normal dağılımda 3.
  - `expected_max_sharpe(n_trials, var_sr) -> float` = √var_sr · ((1 − γ) · Φ⁻¹(1 − 1/N) + γ · Φ⁻¹(1 − 1/(N·e))), γ = 0.5772156649.
  - `deflated_sharpe(returns, n_trials, var_sr) -> float`: günlük getirilerden `sr = returns.mean() / returns.std()`, `skew = returns.skew()`, `kurt = returns.kurt() + 3` ve `n = len(returns)` hesaplanır; `sr_star = expected_max_sharpe(n_trials, var_sr)`; sonuç `probabilistic_sharpe(sr, sr_star, n, skew, kurt)`.
  - Test: sabit tohumla üretilmiş 500 günlük getiride `deflated_sharpe(r, 1, 0.01)`, aynı değerlerle elle çağrılan `probabilistic_sharpe(sr, 0.0, n, skew, kurt)` ile aynı (±1e-12); `n_trials=10` iken sonuç `n_trials=1`'den küçük.
- Test (±1e-4): `probabilistic_sharpe(0.1, 0.0, 253, 0.0, 3.0)` → `0.943346`; `probabilistic_sharpe(0.05, 0.0, 500, -0.5, 6.0)` → `0.864668`; `expected_max_sharpe(10, 0.01)` → `0.157460`; `expected_max_sharpe(100, 0.01)` → `0.253060`; `probabilistic_sharpe(0.1, expected_max_sharpe(10, 0.01), 253, 0.0, 3.0)` → `0.181444`.
- `n_trials` 1 ise `expected_max_sharpe` 0 döndürür (tek denemede düzeltme yok).

**Dokunulacak dosyalar:** `src/stratlab/validation/dsr.py`, `tests/test_dsr.py`

**Kapsam dışı:** Veritabanı ve arayüze bağlama (sonraki görev).

**Örnek girdi → çıktı:** `expected_max_sharpe(10, 0.01)` → `0.15746`

## [x] G-032: Getiri istatistiklerinin veritabanına yazılması

Önce G-027 ve G-031 bitmeli.

**Hedef:** Deflated Sharpe'ın sonradan hesaplanabilmesi için her çalıştırmanın günlük Sharpe, çarpıklık ve basıklık değerlerinin saklanması.

**Bitme şartı (test):**
- `runs` tablosuna `sr_daily`, `ret_skew`, `ret_kurt` (REAL) sütunları eklenir. Eski veritabanı (bu sütunlar olmadan oluşturulmuş) açılınca eksik sütunlar `ALTER TABLE ... ADD COLUMN` ile eklenir; eski satırlar korunur ve bu alanları boş (NULL) olur.
- `run_batch` her başarılı satır için stratejinin günlük getirilerinden (`strat_equity.pct_change().dropna()`) `sr_daily = mean / std`, `ret_skew = skew()`, `ret_kurt = kurt() + 3` hesaplayıp kaydeder (G-031'deki tanımlarla aynı).
- Test: sahte kaynakla `run_batch` sonrası `load_runs` satırındaki `sr_daily`, aynı veriyle `run_selected(..., period="gelistirme")` sonucundan elle hesaplanan değere eşit (±1e-12); `ret_kurt` ve `ret_skew` de aynı şekilde.
- Test: G-026 şemasıyla (yeni sütunlar olmadan, `sqlite3` ile elle) oluşturulmuş bir veritabanına `save_run` yeni bir satır yazabilir; `load_runs` iki satır döndürür, eski satırda `sr_daily` boş.
- Mevcut testler değiştirilmeden geçer.

**Dokunulacak dosyalar:** `src/stratlab/results/db.py`, `src/stratlab/batch.py`, `tests/test_return_stats.py`

**Kapsam dışı:** Deflated Sharpe'ın sayfada gösterilmesi (G-033).

**Örnek girdi → çıktı:** günlük getiriler `[0.01, -0.01, 0.02]` → `sr_daily` = ortalama `0.006667` / standart sapma `0.015275` ≈ `0.4364`

## [x] G-033: Karşılaştırma sayfasında deflated Sharpe

Önce G-032 bitmeli.

**Hedef:** Karşılaştırma sayfasındaki her sonucun, yapılan deneme sayısı hesaba katılarak şanstan ayrılıp ayrılmadığının görülmesi.

**Bitme şartı (test):**
- `src/stratlab/ui/compare.py` içinde `add_deflated_sharpe(frame, runs) -> pd.DataFrame`: `comparison_frame` çıktısına `DSR` ve `Anlamlı` sütunlarını ekler.
  - Deneme sayısı `N` = `runs` içinde aynı `period` değerine sahip, hatasız ve `sr_daily` dolu satır sayısı (tekrar eden kayıtlar `comparison_frame`'deki gibi bir kez sayılır).
  - `var_sr` = bu satırların `sr_daily` değerlerinin varyansı (`ddof=1`).
  - `DSR` = `probabilistic_sharpe(sr_daily, expected_max_sharpe(N, var_sr), n_days, ret_skew, ret_kurt)` (G-031).
  - `Anlamlı` = `DSR ≥ 0.95`. `sr_daily` boşsa `DSR` NaN, `Anlamlı` `False`.
- `comparison_frame` sonucuna `period` bilgisinin kaybolmaması için `Dönem` sütunu eklenir.
- Test (elle hazırlanmış 3 satır, aynı dönem): `N = 3`; `var_sr` ve bir satırın `DSR`'si G-031 fonksiyonlarıyla elle hesaplanan değere eşit (±1e-9); `sr_daily` boş bir dördüncü satırda `DSR` NaN.
- Sayfada tabloya `DSR` (G-024 `fmt_num`) ve `Anlamlı` sütunları eklenir; özet satırının altında "Deflated Sharpe ≥ 0,95: X / N" yazar. AppTest: geçici veritabanıyla sayfa hatasız açılır ve bu satır görünür.

**Dokunulacak dosyalar:** `src/stratlab/ui/compare.py`, `src/stratlab/ui/pages/1_Karsilastirma.py`, `tests/test_compare_dsr.py`

**Kapsam dışı:** Dönem filtresi (G-034).

**Örnek girdi → çıktı:** 3 denemede `sr_daily` `[0.05, 0.02, -0.01]` → `N = 3`, `var_sr = 0.0009`.

## [x] G-034: Karşılaştırma sayfasında dönem seçimi

Önce G-030 ve G-033 bitmeli.

**Hedef:** Geliştirme ve final (ayrılmış son 2 yıl) sonuçlarının karıştırılmadan ayrı ayrı görülmesi.

**Bitme şartı (test):**
- `comparison_frame`'e `period=None` parametresi eklenir; verilirse sadece o dönemin satırları kalır. `None` iken davranış eskisiyle aynıdır (mevcut testler değişmeden geçer).
- Sayfanın kenar çubuğunda "Dönem" seçimi: `Geliştirme` (varsayılan) ve `Final`; veritabanında olmayan dönem listede görünmez. Final seçiliyken sayfanın üstünde "Final dönemi: bu sonuçlara bakarak strateji değiştirmeyin (aşırı uyum)." uyarısı gösterilir.
- Test: iki dönemden satır içeren `runs` ile `comparison_frame(runs, period="final")` sadece final satırlarını döndürür.
- AppTest (geçici veritabanı, iki dönem): varsayılan seçimde tablo sadece geliştirme satırlarını gösterir; `Final` seçilince sadece final satırları ve uyarı görünür.

**Dokunulacak dosyalar:** `src/stratlab/ui/compare.py`, `src/stratlab/ui/pages/1_Karsilastirma.py`, `tests/test_compare_period.py`

**Kapsam dışı:** Grafikler.

**Örnek girdi → çıktı:** 2 geliştirme + 1 final satırı, `period="final"` → 1 satır.

## [x] G-035: Al-tut'a göre deflated Sharpe (fazla getiri)

Önce G-033 bitmeli.

**Hedef:** "Anlamlı" işaretinin "Sharpe sıfırdan büyük" değil, "al-tut'u şanstan fazla geçiyor" anlamına gelmesi. (G-033'teki DSR stratejinin kendi getirisiyle hesaplanıyor; gerçek veride tek anlamlı sonuç NVDA ma_crossover çıktı: 3 işlem, neredeyse al-tut ile aynı, al-tut Sharpe'ı zaten 1,41.)

**Bitme şartı (test):**
- `run_batch` her başarılı satır için günlük fazla getiriyi `ex = strat_ret − bench_ret` (`strat_ret = strat_equity.pct_change().dropna()`, `bench_ret` aynı şekilde `bench_equity`'den, aynı tarihlerde) hesaplar ve `ex_sr_daily = ex.mean() / ex.std()`, `ex_skew = ex.skew()`, `ex_kurt = ex.kurt() + 3` olarak kaydeder. `ex.std()` 0 ise (strateji hep al-tut ile aynı) `ex_sr_daily = 0`, `ex_skew = 0`, `ex_kurt = 3`.
- `runs` tablosuna bu üç sütun G-032'deki gibi eklenir (eski veritabanında `ALTER TABLE`).
- `add_deflated_sharpe` `DSR` ve `Anlamlı` sütunlarını fazla getiri istatistikleriyle hesaplar (deneme sayısı ve varyans `ex_sr_daily` üzerinden); eski hesap `DSR (mutlak)` adıyla kalır. Sayfadaki özet satırı "Al-tut'u anlamlı geçen (deflated Sharpe ≥ 0,95): X / N" olur.
- Test: strateji eğrisi al-tut ile aynı olan satırda `ex_sr_daily == 0` ve `DSR < 0.95`.
- Test: sahte kaynakla `run_batch` sonrası `ex_sr_daily`, aynı veriyle `run_selected(..., period="gelistirme")` eğrilerinden elle hesaplanan değere eşit (±1e-12).
- Test: elle hazırlanmış 3 satırda `DSR`, `ex_sr_daily` değerleriyle G-031 fonksiyonlarından elle hesaplanan değere eşit (±1e-9).
- Mevcut testler değiştirilmeden geçer; G-033 testlerinde `DSR` yerine `DSR (mutlak)` bekleyen satırlar varsa sadece sütun adı değiştirilir.

**Dokunulacak dosyalar:** `src/stratlab/results/db.py`, `src/stratlab/batch.py`, `src/stratlab/ui/compare.py`, `src/stratlab/ui/pages/1_Karsilastirma.py`, `tests/test_excess_dsr.py`, `tests/test_compare_dsr.py`

**Kapsam dışı:** Döviz çevirimi, parametre taraması.

**Örnek girdi → çıktı:** strateji günlük getirileri `[0.02, 0.00, 0.01]`, al-tut `[0.01, 0.01, 0.00]` → fazla getiri `[0.01, -0.01, 0.01]`, `ex_sr_daily ≈ 0.2887`.

## Arayüz – grafik ve gösterge seçimi (kullanıcı isteği, 2026-11-28)

## [x] G-036: Mum grafiği ve hacim (Plotly)

Önce G-025 bitmeli.

**Hedef:** Tek varlık sayfasında fiyatın TradingView benzeri mum grafiği ve hacimle, yakınlaştırılabilir biçimde görülmesi.

**Bitme şartı (test):**
- `requirements.txt`'e `plotly>=5.20` eklenir (yeni kütüphane: Streamlit'te `st.plotly_chart` ile yerleşik çalışır; şekil nesnesi testte incelenebilir).
- `run_selected` sonucuna `"prices"` (temizlenmiş OHLCV verisi, backtest'te kullanılan tarihlerle) ve `"positions"` (stratejinin pozisyon serisi) anahtarları eklenir.
- `src/stratlab/ui/charts.py` içinde `price_chart(prices) -> plotly.graph_objects.Figure`: iki satırlı, x ekseni ortak şekil; üstte `Candlestick` (açılış, en yüksek, en düşük, kapanış), altta hacim çubukları (`Bar`); alt kaydırma çubuğu (rangeslider) kapalı; eksen başlıkları Türkçe ("Fiyat", "Hacim").
- Test: 30 günlük sahte veride şekilde 1 `Candlestick` ve 1 `Bar` izi var; mum izinin `open/high/low/close` değerleri girdiyle aynı ve uzunluğu 30.
- Arayüzde "Çalıştır"dan sonra mum grafiği sermaye eğrisinin üstünde gösterilir. AppTest (sahte kaynakla, G-025'teki gibi ağa çıkmadan): düğmeye basınca hata yok ve sayfada 1 Plotly grafiği var.
- Mevcut testler değiştirilmeden geçer.

**Dokunulacak dosyalar:** `requirements.txt`, `src/stratlab/ui/charts.py`, `src/stratlab/ui/logic.py`, `src/stratlab/ui/app.py`, `tests/test_charts.py`

**Kapsam dışı:** Göstergeler ve al/sat işaretleri (G-037).

**Örnek girdi → çıktı:** 30 günlük OHLCV → mum + hacim, 2 satırlı şekil.

## [x] G-037: Grafikte göstergeler ve al/sat işaretleri

Önce G-036 bitmeli.

**Hedef:** Stratejinin kullandığı göstergelerin ve al/sat noktalarının fiyat grafiği üstünde görülmesi.

**Bitme şartı (test):**
- `charts.py` içinde `trade_markers(positions) -> pd.DataFrame` (sütunlar `date`, `side`): pozisyon 0'dan 1'e geçtiği gün `"al"`, 1'den 0'a geçtiği gün `"sat"`. Test: pozisyonlar `[0, 1, 1, 0, 1, 1]` → 1. günde al, 3. günde sat, 4. günde al (3 satır).
- `strategy_overlays(strategy, prices) -> tuple[dict[str, pd.Series], list[dict[str, pd.Series]]]`: fiyatın üstüne çizilecek çizgiler ve alt paneller, G-002, G-011, G-012 ve G-022'deki göstergelerle ve `STRATEGY_PARAMS` (G-027) parametreleriyle:
  - `ma_crossover` → üstte `SMA 50` ve `SMA 200`; `bollinger_breakout` → üstte üst, orta ve alt bant; `rsi_reversion` → altta `RSI` paneli ve 30/70 eşik çizgileri; `macd` → altta `MACD` ve `Sinyal`; `momentum_12_1` → üstte ve altta hiçbir şey.
- `price_chart(prices, overlays=None, panels=None, markers=None)`: alt panel sayısı kadar ek satır (mum + hacim + paneller); al işaretleri yukarı, sat işaretleri aşağı üçgen (`Scatter`, `marker.symbol` `triangle-up` / `triangle-down`).
- Test: `rsi_reversion` için şekil 3 satırlı ve RSI izi var; `ma_crossover` için mum izine ek 2 çizgi izi var; 3 işaretli pozisyonda işaret izlerindeki nokta sayısı toplamı 3.
- Arayüz, seçilen stratejinin göstergelerini ve işaretlerini çizer. AppTest (sahte kaynak): `macd` seçilip çalıştırılınca hata yok.

**Dokunulacak dosyalar:** `src/stratlab/ui/charts.py`, `src/stratlab/ui/app.py`, `tests/test_chart_overlays.py`

**Kapsam dışı:** Parametre seçimi (G-038).

**Örnek girdi → çıktı:** `trade_markers([0, 1, 1, 0, 1, 1])` → `al`, `sat`, `al`.

## [x] G-038: Arayüzde strateji parametreleri ve SMA/EMA seçimi

Önce G-037 bitmeli.

**Hedef:** Stratejilerin parametrelerinin ve hareketli ortalama türünün arayüzden değiştirilebilmesi.

**Bitme şartı (test):**
- `ma_crossover_positions`'a `ma_type="sma"` parametresi eklenir (`"sma"` ya da `"ema"`, G-002'deki `ema` ile); varsayılanla sonuç eskisiyle aynı; bilinmeyen tür `ValueError`.
- `src/stratlab/ui/params.py` içinde `PARAM_SPECS`: her strateji için her parametrenin türü, en küçük ve en büyük değeri, adımı ve varsayılanı (varsayılanlar `STRATEGY_PARAMS` ile aynı; `ma_crossover`'a ek olarak `ma_type`, varsayılan `"sma"`). `STRATEGY_PARAMS` değişmez.
- `build_strategy(name, params) -> Callable[[pd.Series], pd.Series]`: verilmeyen parametreler varsayılandan gelir; aralık dışı değer `ValueError`.
- `run_selected`'e `params: dict | None = None` eklenir; verilirse strateji `build_strategy` ile kurulur. `None` iken sonuç eskisiyle aynı.
- Test: `build_strategy("ma_crossover", {"fast": 10, "slow": 30, "ma_type": "ema"})(close)` → `ma_crossover_positions(close, 10, 30, ma_type="ema")` ile aynı; `{"fast": 50, "slow": 20}` → `ValueError`; her strateji için `PARAM_SPECS` varsayılanları `STRATEGY_PARAMS` ile aynı.
- Arayüz: strateji seçiminin altında parametre kutuları (sayılar için `number_input`, `ma_type` için seçim kutusu). AppTest (sahte kaynak): `fast` 10 yapılıp çalıştırılınca hata yok ve sonuç varsayılan parametreli sonuçtan farklı.

**Dokunulacak dosyalar:** `src/stratlab/strategies/ma_crossover.py`, `src/stratlab/ui/params.py`, `src/stratlab/ui/logic.py`, `src/stratlab/ui/app.py`, `tests/test_params.py`

**Kapsam dışı:** Yeni göstergeler (G-040, G-041), kural kurucu (G-042).

**Örnek girdi → çıktı:** `build_strategy("rsi_reversion", {"low": 25})` → `window=14, low=25, high=70` ile RSI stratejisi.

## [x] G-039: Arayüz denemelerinin kaydı ve geliştirme dönemi

Önce G-030, G-033 ve G-038 bitmeli.

**Hedef:** Arayüzde elle yapılan her denemenin sayılması (deflated Sharpe'ın deneme sayısına girmesi) ve elle denemelerin ayrılmış son 2 yılı görmemesi.

**Bitme şartı (test):**
- `results/db.py` içinde `log_trial(db_path, trial: dict) -> int` ve `count_trials(db_path, period) -> int`; `trials` tablosu: `id, created_at, ticker, strategy, params (JSON), start, end, period, source` (`source` = `"arayuz"`).
- Tek varlık sayfasında "Dönem" seçimi: `Geliştirme` (varsayılan) ve `Final`; `run_selected`'e `period` olarak geçer (G-030). `Final` seçiliyken G-034'teki uyarı gösterilir. Her "Çalıştır" bir deneme kaydeder (veritabanı yolu kenar çubuğunda, varsayılan `results/sonuclar.sqlite`).
- `add_deflated_sharpe` (G-033) deneme sayısına aynı dönemdeki arayüz denemelerini ekler: `N = toplu çalıştırma satırları + count_trials(period)`. Varyans sadece toplu çalıştırma satırlarından hesaplanır.
- Test: 3 deneme kaydedilince `count_trials(..., "gelistirme")` 3; elle hazırlanmış 3 satırlık `runs` ve 2 arayüz denemesiyle `DSR`, `N = 5` ile G-031 fonksiyonlarından elle hesaplanan değere eşit (±1e-9).
- AppTest (sahte kaynak, geçici veritabanı): iki kez "Çalıştır" → `trials` tablosunda 2 satır; varsayılan dönemde `n_days` geliştirme dönemi gün sayısına eşit.

**Dokunulacak dosyalar:** `src/stratlab/results/db.py`, `src/stratlab/ui/compare.py`, `src/stratlab/ui/app.py`, `tests/test_trials.py`

**Kapsam dışı:** Toplu çalıştırmanın deneme kaydı (zaten `runs` tablosunda).

**Örnek girdi → çıktı:** 2 elle deneme + 3 toplu satır → deneme sayısı 5.

## [x] G-040: Yeni göstergeler: Stokastik, Williams %R, Donchian, OBV

**Hedef:** Gösterge kütüphanesinin genişletilmesi (sonucu elle hesaplanabilen örneklerle).

**Bitme şartı (test):**
- `src/stratlab/indicators/oscillators.py`: `stochastic(high, low, close, k=14, d=3) -> pd.DataFrame` (`k`, `d` sütunları; %K = (C − en düşük) / (en yüksek − en düşük) · 100, %D = %K'nin `d` günlük basit ortalaması) ve `williams_r(high, low, close, window=14)` = (en yüksek − C) / (en yüksek − en düşük) · −100.
- `src/stratlab/indicators/channels.py`: `donchian(high, low, window=20) -> pd.DataFrame` (`upper` = en yüksek, `lower` = en düşük, `mid` = ortalaması).
- `src/stratlab/indicators/volume.py`: `obv(close, volume)`: ilk gün 0; kapanış yükselirse hacim eklenir, düşerse çıkarılır, aynıysa değişmez.
- Test verisi: high `[10, 12, 11, 14, 13, 15]`, low `[8, 9, 9, 11, 10, 12]`, close `[9, 11, 10, 13, 11, 14]`, volume `[100, 200, 150, 300, 250, 400]`, pencere 3:
  - Stokastik %K → `[NaN, NaN, 50, 80, 40, 80]`; %D (`d=3`) → `[NaN, NaN, NaN, NaN, 56.6667, 66.6667]`.
  - Williams %R → `[NaN, NaN, -50, -20, -60, -20]`.
  - Donchian `upper` → `[NaN, NaN, 12, 14, 14, 15]`, `lower` → `[NaN, NaN, 8, 9, 9, 10]`, `mid` → `[NaN, NaN, 10, 11.5, 11.5, 12.5]`.
  - OBV → `[0, 200, 50, 350, 100, 500]`.
- En yüksek = en düşük olan pencerede %K ve %R NaN (sıfıra bölme yok).

**Dokunulacak dosyalar:** `src/stratlab/indicators/oscillators.py`, `src/stratlab/indicators/channels.py`, `src/stratlab/indicators/volume.py`, `tests/test_new_indicators.py`

**Kapsam dışı:** Bu göstergelerle strateji (G-042).

**Örnek girdi → çıktı:** yukarıdaki veri → OBV `[0, 200, 50, 350, 100, 500]`.

## [x] G-041: Yeni göstergeler: CCI, Keltner, ADX, Ichimoku

Önce G-040 bitmeli.

**Hedef:** Gösterge kütüphanesine trend ve kanal göstergelerinin eklenmesi.

**Bitme şartı (test):**
- `oscillators.py`: `cci(high, low, close, window=20)` = (TP − TP'nin ortalaması) / (0.015 · ortalama mutlak sapma), TP = (H + L + C) / 3. G-040'taki veride pencere 3 ile → `[NaN, NaN, 12.5, 100, 0, 90.9091]` (±1e-4).
- `channels.py`: `keltner(high, low, close, window=20, atr_window=10, mult=2.0) -> pd.DataFrame`: `mid` = kapanışın EMA'sı (G-002), `upper/lower` = `mid ± mult · ATR` (G-011). Test: `upper − mid` = `mult · atr(...)` (±1e-12) ve `mid` = `ema(close, window)`.
- `src/stratlab/indicators/trend.py`: `adx(high, low, close, window=14) -> pd.DataFrame` (`plus_di`, `minus_di`, `adx`; Wilder yumuşatması, G-022'deki gibi ilk değer basit ortalama). Test: her gün 1 artan düzgün yükselişte (60 gün) son günün `adx` değeri > 25 ve `plus_di > minus_di`; bütün değerler 0–100 arasında.
- `trend.py`: `ichimoku(high, low, close) -> pd.DataFrame` (`tenkan` 9, `kijun` 26, `senkou_a` = (tenkan + kijun) / 2, `senkou_b` 52 günlük orta nokta). Bulut ileriye kaydırılmaz ve `chikou` hesaplanmaz (geleceğe bakmamak için); bu docstring'de yazılır. Test: `tenkan` = 9 günlük (en yüksek + en düşük) / 2 elle hesaplananla aynı.

**Dokunulacak dosyalar:** `src/stratlab/indicators/oscillators.py`, `src/stratlab/indicators/channels.py`, `src/stratlab/indicators/trend.py`, `tests/test_trend_indicators.py`

**Kapsam dışı:** Grafikte gösterim.

**Örnek girdi → çıktı:** G-040 verisi, `cci(..., window=3)` → 4. gün `100`.

## [x] G-042: Kural kurucu (özel strateji)

Önce G-039 ve G-041 bitmeli.

**Hedef:** Arayüzden "gösterge A, gösterge B'yi ya da bir eşiği yukarı/aşağı keser / büyüktür / küçüktür" biçiminde giriş ve çıkış kuralı kurulup test edilebilmesi.

**Bitme şartı (test):**
- `src/stratlab/strategies/rules.py`: `IndicatorSpec(name, params, column=None)` (`name`: `close`, `sma`, `ema`, `rsi`, `macd`, `stochastic`, `williams_r`, `cci`, `adx`), `Rule(left, op, right)` (`op`: `">"`, `"<"`, `"crosses_above"`, `"crosses_below"`; `right` bir `IndicatorSpec` ya da sayı) ve `rule_positions(prices, entry, exit) -> pd.Series`: giriş kuralı doğru olunca 1, çıkış kuralı doğru olunca 0, arada önceki pozisyon korunur (G-013'teki `threshold_positions` mantığı).
- Test: `close crosses_above sma(3)` girişi ve `close crosses_below sma(3)` çıkışı, elle hesaplanan 10 günlük örnekte beklenen pozisyon serisini verir; `rsi(14) < 30` giriş / `rsi(14) > 70` çıkış, `rsi_reversion_positions(close, 14, 30, 70)` ile aynı sonucu verir.
- Arayüz: strateji listesinde "Özel strateji" seçeneği; seçilince giriş ve çıkış kuralı için gösterge, işlem ve karşı taraf seçimleri. Her çalıştırma G-039'daki gibi deneme olarak kaydedilir. AppTest (sahte kaynak): özel strateji kurulup çalıştırılınca hata yok.

**Dokunulacak dosyalar:** `src/stratlab/strategies/rules.py`, `src/stratlab/ui/app.py`, `tests/test_rules.py`

**Kapsam dışı:** Kurulan stratejinin kart olarak kaydedilmesi (Faz 3).

**Örnek girdi → çıktı:** `Rule(IndicatorSpec("rsi", {"window": 14}), "<", 30)` → RSI 30'un altındaki günlerde `True`.

## Arayüz ve çekirdek – kombinasyon ve deney motoru (2026-11-28; sıra ve gerekçe: `YOL_HARITASI.md`)

## [x] G-043: TradingView tarzı fiyat grafiği (Lightweight Charts)

Önce G-037 bitmeli.

**Hedef:** Fiyat grafiğinin TradingView gibi çalışması: ızgara (kareler), fiyat ekseni tutulup sürüklenince dikey ölçek büyüyüp küçülür, tarih ekseni tutulup sürüklenince yatay ölçek büyüyüp küçülür, imlecin olduğu günün ayrıntıları sağ üstte yazar, TradingView'deki gibi mumlar.

**Bitme şartı (test):**
- Kütüphane: TradingView'in açık kaynaklı Lightweight Charts'ı, sürüm tam olarak `4.2.3`, tarayıcıda `https://cdn.jsdelivr.net/npm/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js` adresinden yüklenir (Python paketi eklenmez). Sürüm 4 API'si kullanılır: `createChart`, `addCandlestickSeries`, `addHistogramSeries`, `addLineSeries`, `series.setMarkers`, `chart.subscribeCrosshairMove`, `timeScale().subscribeVisibleLogicalRangeChange`. TradingView logosu (attributionLogo) kapatılmaz (lisans şartı).
- `src/stratlab/ui/tv_chart.py` içinde saf fonksiyonlar:
  - `chart_payload(prices, overlays=None, panels=None, markers=None) -> dict`: `candles` (`time` "YYYY-AA-GG", `open`, `high`, `low`, `close`), `volume` (`time`, `value`, `color`: kapanış ≥ açılış ise `#26a69a80`, değilse `#ef535080`), `overlays` (ad → `[{time, value}]`, NaN günler atılır), `panels` (G-037'deki paneller: ad → çizgiler, NaN atılır), `markers` (G-037 `trade_markers` → al: `belowBar`, `arrowUp`, `#26a69a`, metin `AL`; sat: `aboveBar`, `arrowDown`, `#ef5350`, metin `SAT`).
  - `chart_html(payload, height=560) -> str`: tek HTML; veri `json.dumps` ile gömülür. Grafik ayarları: `grid.vertLines` ve `grid.horzLines` görünür; `handleScale: {axisPressedMouseMove: {time: true, price: true}, mouseWheel: true, pinch: true}`; `crosshair.mode` Normal; mumlar `upColor #26a69a`, `downColor #ef5350`, `wickUpColor #26a69a`, `wickDownColor #ef5350`, `borderVisible false`; hacim histogramı aynı grafikte ayrı ölçekte (`priceScaleId: ""`, `scaleMargins {top: 0.8, bottom: 0}`); her gösterge bir çizgi serisi; her alt panel (RSI, MACD) altta ayrı bir grafik ve zaman eksenleri birbirine bağlı (biri kaydırılınca diğeri de kayar).
  - Sağ üstte ayrıntı kutusu: imlecin olduğu gün için Tarih, Açılış, En yüksek, En düşük, Kapanış, Değişim % (önceki kapanışa göre), Hacim ve gösterge değerleri; imleç grafikte değilken son gün gösterilir. Sayılar G-024 biçiminde (ondalık virgül).
- Test (saf fonksiyonlar): 30 günlük veride `candles` 30 satır ve değerler girdiyle aynı; NaN içeren gösterge çizgisinde NaN günler yok; `trade_markers` çıktısındaki al/sat doğru eşleniyor; düşüş gününün hacim rengi kırmızı; `chart_html` çıktısında sürümlü adres, `axisPressedMouseMove`, `subscribeCrosshairMove` ve `subscribeVisibleLogicalRangeChange` geçiyor; RSI paneli verilince HTML'de 2 `createChart` çağrısı var.
- Arayüz: tek varlık sayfasında "Grafik" seçimi: `TradingView tarzı` (varsayılan, `streamlit.components.v1.html` ile) ve `Basit (Plotly)` (G-036/G-037 grafiği, internet yoksa yedek). AppTest (sahte kaynak): iki seçenekte de düğmeye basınca hata yok.
- Mevcut testler değiştirilmeden geçer.

**Dokunulacak dosyalar:** `src/stratlab/ui/tv_chart.py`, `src/stratlab/ui/app.py`, `tests/test_tv_chart.py`

**Kapsam dışı:** Çizim araçları (trend çizgisi vb.), gün içi veri.

**Örnek girdi → çıktı:** `chart_payload(30 günlük veri)["candles"][0]` → `{"time": "2025-01-01", "open": ..., "high": ..., "low": ..., "close": ...}`

## [x] G-044: Motorun genelleştirilmesi: kesirli ve açığa satış pozisyonları

Önce G-017 bitmeli.

**Hedef:** Kombinasyon stratejileri ve ileride portföy/nedensellik sinyalleri için pozisyonun 0/1 dışında da (−1 ile 1 arası) doğru hesaplanması.

**Bitme şartı (test):**
- `run_backtest`: pozisyonlar −1 ile 1 arasında herhangi bir sayı olabilir; dışında ya da NaN ise `ValueError`. Maliyet, işlem gören miktarla orantılı: her gün sermaye `1 − cost_bps / 10000 · |pozisyon değişimi|` ile çarpılır (0. gün `|pozisyon|`). 0/1 pozisyonlarda sonuç eskisiyle aynı (mevcut testler değişmeden geçer).
- Test: 0 → 0.5 geçişinde maliyet 0 → 1 geçişinin yarısı; −1 → 1 geçişinde iki katı; açığa satışta (−1) fiyat %10 düşünce sermaye yaklaşık %10 artar.
- `trade_count`: bir işlem, aynı işaretli (pozitif ya da negatif) kesintisiz pozisyon dizisidir; işaret değişimi yeni işlemdir; büyüklük değişimi (0.5 → 1) yeni işlem değildir. `hit_rate`: her işlemin getirisi o dizideki günlük getirilerin bileşiği (Π(1 + pozisyon · getiri) − 1). 0/1 pozisyonlarda ikisi de eskisiyle aynı.
- Test: `[0, 1, 1, 0, -1, -1, 0.5, 0.5, 0]` → 3 işlem; fiyat düşerken yapılan açığa satış işlemi kârlı sayılır.

**Dokunulacak dosyalar:** `src/stratlab/engine/backtest.py`, `src/stratlab/metrics/trades.py`, `tests/test_engine_general.py`

**Kapsam dışı:** Açığa satış ödünç maliyeti, kaldıraç (> 1).

**Örnek girdi → çıktı:** `run_backtest([100, 100], [0.5, 0.5], cost_bps=10)` → son sermaye `1 − 0.0005` = `0.9995`

## [x] G-045: Sabit ayrılmış dönem başlangıcı ve final erişim kaydı

Önce G-030 ve G-039 bitmeli.

**Hedef:** Ayrılmış dönemin her gün kaymaması (şu an "son 2 yıl" her gün bir gün ileri kayıyor ve final verisi zamanla geliştirme dönemine geçiyor) ve final döneminin kaç kez görüldüğünün bilinmesi.

**Bitme şartı (test):**
- `src/stratlab/config.py`: `HOLDOUT_START = "2024-11-29"` (final dönemi bu tarih ve sonrası; değiştirilmesi `KARARLAR.md` kararı gerektirir, açıklamada yazılır).
- `split_holdout(df, years=2, cutoff=None)`: `cutoff` verilirse final = tarihi `cutoff` ve sonrası olan günler; verilmezse eski davranış (son tarihten geriye `years` yıl). Test: 2020–2026 iş günü verisinde `cutoff="2024-11-29"` → final 2024-11-29 ile başlar, geliştirme 2024-11-28'de biter.
- `run_selected` ve `run_batch` `cutoff` parametresi alır ve `split_holdout`'a geçirir (varsayılan `None`: eski davranış, mevcut testler değişmeden geçer). Arayüz (`app.py`) ve toplu çalıştırma komut satırı `cutoff` olarak `holdout_start()` değerini verir: `STRATLAB_HOLDOUT_START` ortam değişkeni varsa o (boş metin = `None`, kayan 2 yıl), yoksa `config.HOLDOUT_START`. `tests/conftest.py`'ye `STRATLAB_HOLDOUT_START=""` eklenir (testlerdeki kısa sahte veride kayan 2 yıl kullanılır); bu satır dışında conftest değişmez.
- Tek varlık sayfasında Final seçiliyken "Final dönemi bu veritabanında X kez çalıştırıldı" yazar (`count_trials(db, "final")`).
- Test: `holdout_start()` ortam değişkeni yokken `"2024-11-29"`, `""` iken `None`; arayüz testinde (ortam değişkeni geçici olarak `"2016-06-01"`) Final seçilip çalıştırılınca `run_selected`'e giden `cutoff` `"2016-06-01"` ve sayfada "1 kez" yazar.

**Dokunulacak dosyalar:** `src/stratlab/config.py`, `src/stratlab/validation/holdout.py`, `src/stratlab/ui/logic.py`, `src/stratlab/batch.py`, `src/stratlab/ui/app.py`, `tests/conftest.py`, `tests/test_holdout_cutoff.py`

**Kapsam dışı:** Final dönemini kilitleyen parola/onay.

**Örnek girdi → çıktı:** `split_holdout(df_2020_2026, cutoff="2024-11-29")[1].index[0]` → `2024-11-29`

## [x] G-046: Varlık başına artımlı fiyat önbelleği

Önce G-010 bitmeli.

**Hedef:** Aynı varlığın fiyatının her gün baştan indirilmemesi (şu an önbellek dosyası adı bitiş tarihini içeriyor; her gün yeni dosya ve tam indirme).

**Bitme şartı (test):**
- `load_prices` önbelleği varlık başına tek dosyada tutar (`{cache_dir}/{ticker}.csv`). İstenen aralık önbellekte varsa kaynak çağrılmaz; önbellekteki son tarihten sonrası istenirse sadece eksik kısım indirilip birleştirilir (tekrar eden tarihlerde yeni veri geçerli); öncesi istenirse sadece eksik baş kısım indirilir. Dönen veri her zaman istenen `[start, end)` aralığıdır (yfinance'taki gibi bitiş hariç).
- Test (sayaçlı sahte kaynak): 1. çağrı 2024-01-01 – 2024-03-01 (1 kaynak çağrısı); aynı aralık tekrar (0 çağrı); 2024-01-01 – 2024-04-01 (1 çağrı, sadece 2024-03-01 sonrası istenir); 2024-02-01 – 2024-03-01 (0 çağrı). Dönen verilerin satırları beklenen tarihlerle aynı.
- `tests/test_run.py`'deki `test_main_uses_given_cache_dir` testinde sadece beklenen dosya adı `THYAO.IS.csv` olarak değişir; başka test değişmez.

**Dokunulacak dosyalar:** `src/stratlab/data/loader.py`, `tests/test_loader_cache.py`, `tests/test_run.py`

**Kapsam dışı:** Önbellekteki eski verinin (düzeltilmiş fiyat değişimi) yenilenmesi.

**Örnek girdi → çıktı:** aynı aralık ikinci kez → kaynak çağrısı 0

## [x] G-047: Strateji kayıt sistemi (eklentiler)

Önce G-038 ve G-042 bitmeli.

**Hedef:** Her stratejinin tek bir arayüzle (fiyat tablosu + parametreler → pozisyon) kayıtlı olması; yeni stratejilerin başka dosyaya dokunmadan eklenti olarak eklenebilmesi (kombinasyonlar ve deney motoru buna dayanır).

**Bitme şartı (test):**
- `src/stratlab/strategies/registry.py`: `StrategyDef` (dataclass: `name`, `func(prices: DataFrame, **params) -> Series`, `param_specs` (G-038 biçimi), `card` (G-029, yoksa `None`)), `register(defn)`, `get(name)`, `names()`. Aynı ad iki kez kaydedilirse `ValueError`.
- Mevcut 5 strateji ve kural kurucu (`"kural"`, parametreleri `entry`/`exit` sözlükleri, G-042) kayıtlıdır; `PARAM_SPECS` (G-038) bilgisi kayıttan gelir; `STRATEGIES`, `STRATEGY_PARAMS` ve `build_strategy` aynı sonuçları vermeye devam eder (mevcut testler değişmeden geçer).
- `src/stratlab/strategies/plugins/` klasöründeki her modül `load_plugins()` ile içe aktarılır ve kendini `register` ile kaydeder. Test: geçici bir eklenti modülü (tmp_path + `sys.path`) yüklenince `names()` içinde görünür ve `get(ad).func` çalışır.
- Test: her kayıtlı stratejinin `func`'ı test verisinde `len(prices)` uzunlukta, −1 ile 1 arasında pozisyon döndürür; parametresiz çağrı `STRATEGIES[ad](close)` ile aynı.

**Dokunulacak dosyalar:** `src/stratlab/strategies/registry.py`, `src/stratlab/strategies/plugins/__init__.py`, `src/stratlab/strategies/__init__.py`, `src/stratlab/ui/params.py`, `tests/test_registry.py`

**Kapsam dışı:** Arayüzde eklenti yönetimi.

**Örnek girdi → çıktı:** `get("macd").func(prices, fast=12, slow=26, signal=9)` → pozisyon serisi

## [x] G-048: Strateji kombinasyonları

Önce G-044 ve G-047 bitmeli.

**Hedef:** Birden çok stratejinin sinyallerinin birleştirilmesi (ortalama, oylama, hepsi, herhangi biri, ağırlıklı, filtre); kombinasyonun kendisinin de kayıtlı bir strateji olması (iç içe kurulabilir).

**Bitme şartı (test):**
- `src/stratlab/strategies/combine.py`: `combine_positions(positions: list[Series], method, weights=None) -> Series`:
  - `"average"`: ortalama; `"weighted"`: ağırlıklı ortalama (ağırlıklar toplamı 1'e ölçeklenir; negatif ağırlık `ValueError`); `"vote"`: üyelerin yarısından fazlası > 0 ise 1, yarısından fazlası < 0 ise −1, değilse 0; `"all"`: hepsi > 0 ise 1, hepsi < 0 ise −1, değilse 0; `"any"`: herhangi biri > 0 ise 1, değilse 0.
  - `filter_positions(base, gate)`: `gate > 0` olan günlerde `base`, diğer günlerde 0 (ör. "MACD al, ama sadece 200 günlük ortalamanın üstündeyken").
- Kayıtlı strateji `"kombinasyon"`: parametreler `method`, `members` (`[{"name": ..., "params": {...}}, ...]`, iç içe `"kombinasyon"` olabilir), isteğe bağlı `weights` ve `gate` (bir üye tanımı).
- Test (elle hazırlanmış pozisyonlar): `[1,1,0,0]`, `[1,0,1,0]`, `[1,0,0,0]` → average `[1, 1/3, 1/3, 0]`, vote `[1, 0, 0, 0]`, all `[1, 0, 0, 0]`, any `[1, 1, 1, 0]`; weights `[2, 1, 1]` → `[1, 0.5, 0.25, 0]`; filtre örneği; iç içe kombinasyonun kayıt sistemiyle çalışması; `run_backtest` ile kesirli pozisyonun maliyeti G-044 kuralına uyar.

**Dokunulacak dosyalar:** `src/stratlab/strategies/combine.py`, `tests/test_combine.py`

**Kapsam dışı:** Ağırlıkların optimizasyonu (kayan pencereyle, sonraki görevler).

**Örnek girdi → çıktı:** `combine_positions([[1,1,0,0],[1,0,1,0],[1,0,0,0]], "vote")` → `[1, 0, 0, 0]`

## [x] G-049: Deney tanımı ve deney motoru

Önce G-045 ve G-048 bitmeli.

**Hedef:** Bir insanın ya da ileride araştırma ajanının stratejileri ve kombinasyonları JSON bir "deney tanımı" ile deneyebilmesi; her deneyin tekrar üretilebilir biçimde kaydedilmesi ve deneme sayısına girmesi.

**Bitme şartı (test):**
- `src/stratlab/experiments/spec.py`: deney tanımı sözlüğü: `asset`, `strategy` (`{"name": ..., "params": {...}}`, kayıt sistemindeki herhangi bir strateji; kombinasyon ve kural dahil), `start`, `end`, `cost_bps`, `period` (`"gelistirme"` varsayılan ya da `"final"`). `validate_spec(spec) -> dict` (eksik alanlara varsayılan; bilinmeyen strateji, alan ya da dönem `ValueError`), `spec_hash(spec) -> str` (anahtarları sıralı JSON'un SHA-256'sı; aynı tanım her zaman aynı özet).
- `src/stratlab/experiments/runner.py`: `run_experiment(spec, db_path, source=None, cache_dir=".cache/prices", allow_final=False) -> dict`: G-019'daki hesapları (`run_selected`, G-045 `cutoff`) kullanır; döner: metrikler, al-tut metrikleri, fazla getiri istatistikleri (G-035), `trial_id`. `experiments` tablosuna kaydeder: `created_at, spec (JSON), spec_hash, code_version` (`git rev-parse HEAD`, yoksa `"bilinmiyor"`), `data_hash` (kapanış serisinin SHA-256'sı), `period`, metrikler. Her deney G-039'daki deneme sayısına da girer (`source = "deney"`). `period="final"` ve `allow_final=False` → `ValueError`.
- Komut satırı: `python -m stratlab.experiments.run --spec deney.json --db results/sonuclar.sqlite` sonucu JSON olarak yazar.
- Test (sahte kaynak, geçici veritabanı): aynı tanım iki kez → aynı `spec_hash`, aynı metrikler, 2 kayıt; anahtar sırası farklı aynı tanım → aynı özet; kombinasyon tanımı çalışır; izinsiz final `ValueError`; komut satırı çıktısı geçerli JSON.

**Dokunulacak dosyalar:** `src/stratlab/experiments/__init__.py`, `src/stratlab/experiments/spec.py`, `src/stratlab/experiments/runner.py`, `src/stratlab/experiments/run.py`, `tests/test_experiments.py`

**Kapsam dışı:** Deneyleri öneren ajan (Faz 3), çok varlıklı deney.

**Örnek girdi → çıktı:** `spec_hash({"asset": "AAPL", "strategy": {"name": "macd"}})` → 64 karakterlik onaltılık metin

## [x] G-050: Kayan pencere değerlendirmesi ve eğit/test arayüzü

Önce G-049 bitmeli.

**Hedef:** Stratejilerin yıllara bölünmüş pencerelerde, eğitim penceresinde ayarlanıp sonraki pencerede test edilebilmesi (parametre seçimi ve ileride öğrenen/nedensel modeller için geleceğe bakmadan değerlendirmenin tek yolu).

**Bitme şartı (test):**
- `src/stratlab/validation/walkforward.py`:
  - `walk_forward_splits(index, train_years=3, test_years=1, step_years=1) -> list[tuple[DatetimeIndex, DatetimeIndex]]`: eğitim ve test pencereleri çakışmaz, test pencereleri art arda gelir; test penceresi eğitimden hemen sonra başlar. Test: 2015-01-01 – 2022-12-31 iş günü verisinde 5 pencere; ilk test 2018 yılı.
  - `Model` arayüzü: `fit(train_prices) -> dict` (seçilen parametreler) ve `positions(prices, params) -> Series`. `FixedModel(strategy_name, params)`: `fit` parametreleri aynen döndürür.
  - `walk_forward(prices, model, splits, cost_bps) -> dict`: her pencerede `fit` sadece eğitim verisini görür; pozisyon eğitim + test verisiyle hesaplanır (göstergeler geçmişi kullanabilsin) ama sadece test günleri backtest'e girer; döner: pencere başına metrikler (tablo) ve test pencerelerinin birleşik sermaye eğrisi.
- Test: `fit`'e verilen verinin son tarihi her pencerede test başlangıcından önce (geleceğe bakma yok; sahte model `fit`'e gelen tarihleri kaydeder); `FixedModel` ile birleşik eğrinin uzunluğu test günleri toplamına eşit; pencere tablosunda her satırda al-tut getirisi de var.

**Dokunulacak dosyalar:** `src/stratlab/validation/walkforward.py`, `tests/test_walkforward.py`

**Kapsam dışı:** Parametre optimizasyonu yapan model (sonraki görev), arayüz.

**Örnek girdi → çıktı:** 2015–2022 verisi, 3/1/1 → 5 pencere

## Ölçüm düzeltmeleri ve birikim (2026-11-29; sıra ve gerekçe: `YOL_HARITASI.md`, "Sıra değişikliği 2026-11-29")

## [x] G-051: Nakit getirisi: faiz modülü ve motor

Önce G-050 bitmeli.

**Hedef:** Pozisyonun kullanılmayan kısmı (nakit) varlığın para birimindeki kısa vadeli faizi kazanabilsin ve Sharpe oranı risksiz getiriyle hesaplanabilsin. Bugün nakit %0 sayılıyor; TL'de bu, piyasa dışında kalan stratejileri sistematik olarak kötü gösteriyor.

**Bitme şartı (test):**
- `src/stratlab/data/rates.py`:
  - `currency_of(ticker) -> str`: `.IS` ile biten → `"TRY"`; `.DE` ile biten ya da `^GDAXI` → `"EUR"`; diğerleri → `"USD"`.
  - `load_rates(currency, rates_dir=None) -> pd.Series`: `{rates_dir}/{currency}.csv` dosyasını okur (sütunlar: `date`, `annual_pct`; her satır o tarihten itibaren geçerli yıllık faiz, yüzde). Dönen seri tarih sıralı, değerler yüzde. `rates_dir` verilmezse `STRATLAB_FAIZ_DIR` ortam değişkeni, o da yoksa depo kökündeki `veri/faiz`. Dosya yoksa boş seri döner (hata vermez).
  - `daily_cash_returns(index, rates) -> pd.Series`: verilen işlem günleri için nakdin günlük getirisi. Gün i'nin getirisi = (1 + r/100) ^ (takvim günü farkı / 365) − 1; r, bir önceki işlem gününde geçerli olan oran (o güne kadarki son değişiklik). İlk gün ve ilk orandan önceki günler 0. Boş `rates` → hepsi 0.
- `run_backtest(close, positions, cost_bps=0.0, cash_returns=None)`: `cash_returns` verilirse her gün sermaye `(1 + p·fiyat_getirisi + (1 − |p|)·nakit_getirisi)` ile büyür (p: önceki günün pozisyonu). Verilmezse sonuç eskisiyle birebir aynı. Uzunluk `close`'tan farklıysa `ValueError`.
- `sharpe(equity, risk_free=0.0, cash_returns=None)`: `cash_returns` verilirse günlük fazla getiri = günlük getiri − aynı günün nakit getirisi; verilmezse eskisi gibi.
- Testler (internete çıkmaz; oranlar geçici klasördeki CSV'lerden): para birimi eşlemesi; CSV okuma ve eksik dosya → boş seri; yıllık %36 sabit oranla 365 takvim günü sonunda nakit sermayesi 1,36 (yaklaşık, 6 basamak); hafta sonu (3 takvim günü) getirisi 1 günlükten büyük; tamamen nakit (p = 0) sermaye = nakit getirilerinin bileşiği; p = 1 iken sonuç `cash_returns` olmadan aynı; p = 0,5 iken fiyat ve nakit getirisinin yarısı; `cash_returns` = 0 iken Sharpe eskisiyle aynı.

**Dokunulacak dosyalar:** `src/stratlab/data/rates.py`, `src/stratlab/engine/backtest.py`, `src/stratlab/metrics/basic.py`, `tests/test_rates.py`, `tests/test_backtest_cash.py`

**Kapsam dışı:** `run_selected`, toplu çalıştırma, arayüz ve deney motoruna bağlamak (G-052); gerçek faiz verisi dosyaları (`veri/faiz/*.csv`, Claude ekler); açığa satış gelirinin faizi (nakit payı 1 − |p| kabul edilir); döviz çevirimi.

**Örnek girdi → çıktı:** `daily_cash_returns(pd.DatetimeIndex(["2025-01-03", "2025-01-06"]), pd.Series([36.0], index=pd.to_datetime(["2025-01-01"])))` → `[0.0, 1.36 ** (3 / 365) - 1]`

## [x] G-052: Nakit getirisini hesaplara bağlamak

Önce G-051 bitmeli.

**Hedef:** Arayüz dışındaki bütün hesaplar (tek çalıştırma, toplu çalıştırma, deney motoru) varsayılan olarak nakit getirisini ve risksiz getirili Sharpe'ı kullansın.

**Bitme şartı (test):**
- `run_selected(..., cash=True)`: `cash=True` iken varlığın para birimi `currency_of` ile bulunur, `load_rates` ve `daily_cash_returns` ile strateji backtest'ine `cash_returns` verilir; stratejinin ve al-tut'un "Sharpe Oranı" aynı nakit getirisiyle hesaplanır (al-tut hep tam yatırımdadır, sermayesi değişmez). Sonuca `"cash_currency"` (ör. `"TRY"`) ve `"cash_rates_found"` (faiz dosyası bulundu mu) eklenir. `cash=False` → eski sonuçlarla birebir aynı.
- `run_batch(..., cash=True)` ve komut satırında `--nakitsiz` (nakit getirisini kapatır); kaydedilen her çalıştırmaya `cash` alanı (0/1) yazılır.
- Deney tanımına `cash` alanı (varsayılan `true`) eklenir; `run_experiment` bunu `run_selected`'e geçirir.
- `tests/conftest.py`: `STRATLAB_FAIZ_DIR` testin geçici klasöründe boş bir klasöre ayarlanır; böylece var olan testler dosya bulamaz, nakit getirisi 0 olur ve sonuçları değişmez.
- Testler: geçici klasöre yazılan `TRY.csv` (%36) ile, hep nakitte duran bir stratejide (`kural` stratejisi, hiç gerçekleşmeyen giriş koşuluyla) `cash=True` toplam getirisi > 0, `cash=False` = 0; `cash_currency` `THYAO.IS` için `"TRY"`, `AAPL` için `"USD"`; `--nakitsiz` ile kaydedilen çalıştırmada `cash = 0`; deney tanımında `cash` varsayılanı ve özeti.

**Dokunulacak dosyalar:** `src/stratlab/ui/logic.py`, `src/stratlab/batch.py`, `src/stratlab/results/db.py`, `src/stratlab/experiments/spec.py`, `src/stratlab/experiments/runner.py`, `tests/conftest.py`, `tests/test_cash_integration.py`, `tests/test_experiments.py`

Not (Claude, 2026-11-29): deney tanımına `cash` alanı eklenince `tests/test_experiments.py::test_validate_spec_fills_defaults_without_todays_date` testinin beklenen varsayılanlarına `"cash": True` eklenmeli (test zayıflatılmaz, sadece yeni alan eklenir). Bu dosya ilk listede unutulmuştu; 1. deneme bu yüzden başarısız oldu.

**Kapsam dışı:** Streamlit arayüzü (`ui/app.py`; ayrı görev), döviz çevirimi, faiz verisi dosyaları.

**Örnek girdi → çıktı:** `run_selected("THYAO.IS", "macd", ..., cash=True)["cash_currency"]` → `"TRY"`

## [x] G-053: Sanal portföy günlüğü (ileriye dönük test)

**Hedef:** Seçilen sabit stratejilerin her iş günü kapanıştaki sinyali, o gün bilinen fiyatla ve kod sürümüyle bir günlüğe yazılsın; bu kayıt sonradan değiştirilmeyen gerçek örneklem dışı sonuç olur (`HEDEF.md` Faz 6, ilke 8).

**Bitme şartı (test):**
- `src/stratlab/forward/journal.py`:
  - `FORWARD_SET`: günlüğe alınan (varlık, strateji, parametreler) listesi; başlangıç: evrendeki 21 varlık × 5 klasik strateji, varsayılan parametreler.
  - `record_signals(asof, journal_path, source=None, cache_dir=".cache/prices", entries=None) -> int`: her girdi için `asof` gününe kadarki fiyatlarla pozisyonu hesaplar ve günlüğe bir satır ekler: `asof, ticker, strategy, params (JSON), position, close, code_version, recorded_at`. `asof` günü için verisi olmayan (tatil) varlık atlanır. Aynı (`asof`, `ticker`, `strategy`, `params`) satırı varsa yeniden yazılmaz. Döner: eklenen satır sayısı.
  - Günlük CSV dosyasıdır (`journal_path`, varsayılan `veri/ileri/gunluk.csv`); dosya sadece sona eklenerek büyür, var olan satırlar değiştirilmez.
  - `forward_equity(journal_path) -> pd.DataFrame`: her (ticker, strategy) için ardışık iki kayıttan gerçekleşen getiri = önceki pozisyon × (kapanış / önceki kapanış − 1); sermaye eğrisi ve al-tut eğrisi.
- Komut satırı: `python -m stratlab.forward.run --asof 2026-12-01 --journal veri/ileri/gunluk.csv` (varsayılan `asof` bugün).
- Testler (sahte kaynak, geçici dosya): ilk çağrı N satır ekler; aynı gün ikinci çağrı 0 ekler ve dosya bayt bayt aynı kalır; ertesi gün eklenen satırlar eskileri değiştirmez; tatil günü verisi olmayan varlık atlanır; `forward_equity` iki günlük örnekte elle hesaplanan getiriyi verir; sinyal sadece `asof`'a kadarki veriyle hesaplanır (`asof`'tan sonraki fiyatları değiştirmek o günün pozisyonunu değiştirmez).

**Dokunulacak dosyalar:** `src/stratlab/forward/__init__.py`, `src/stratlab/forward/journal.py`, `src/stratlab/forward/run.py`, `tests/test_forward.py`

**Kapsam dışı:** Her gün çalıştıran zamanlanmış iş akışı ve günlüğün depoya yazılması (Claude, `.github/`); arayüz sayfası; gerçek emir (yasak).

**Örnek girdi → çıktı:** `record_signals("2026-12-01", path, source=sahte)` → `105`; aynı çağrı tekrar → `0`

## [x] G-054: Zaman damgalı piyasa verisi arşivi

**Hedef:** Nedensellik testleri (Faz 4) için kur, faiz ve emtia serileri her gün "o gün bilinen hâliyle" saklansın; sonradan düzeltilen değerler geçmişe sızmasın (`YOL_HARITASI.md` ilke 7).

**Bitme şartı (test):**
- `src/stratlab/archive/snapshot.py`:
  - `ARCHIVE_SERIES`: ad → ticker sözlüğü; başlangıç: `usdtry: TRY=X`, `eurusd: EURUSD=X`, `eurtry: EURTRY=X`, `brent: BZ=F`, `altin: GC=F`, `abd10y: ^TNX`, `vix: ^VIX`.
  - `take_snapshot(asof, archive_dir, source=None, lookback_days=30) -> list[str]`: her seri için son `lookback_days` günün verisini kaynaktan indirir (önbellek kullanmadan) ve `{archive_dir}/{asof}/{ad}.csv` olarak yazar; dosyanın ilk satırı `# alindi: <UTC ISO zaman>` yorum satırıdır. O gün için dosya zaten varsa üzerine yazılmaz. Döner: yazılan dosya yolları. Bir serinin indirilmesi hata verirse diğerleri yazılır, hata `{archive_dir}/{asof}/hatalar.txt`'e eklenir.
  - `as_known_on(name, day, archive_dir) -> pd.DataFrame`: `day` ve öncesindeki en son anlık görüntüden o serinin verisi (o gün bilinen hâli); hiç yoksa `ValueError`.
- Komut satırı: `python -m stratlab.archive.run --asof 2026-12-01 --dir veri/arsiv`.
- Testler (sahte kaynak, geçici klasör): dosyalar ve zaman satırı yazılır; aynı gün ikinci çağrı dosyaları değiştirmez; bir seri hata verince diğerleri yazılır ve hata kaydedilir; iki farklı günün görüntüsünde aynı tarihin değeri farklıysa (sonradan düzeltilmiş veri) `as_known_on` her gün için o günün görüntüsündeki değeri verir.

**Dokunulacak dosyalar:** `src/stratlab/archive/__init__.py`, `src/stratlab/archive/snapshot.py`, `src/stratlab/archive/run.py`, `tests/test_archive.py`

**Kapsam dışı:** Haber başlıkları (ayrı görev); her gün çalıştıran iş akışı (Claude, `.github/`); makro veri (enflasyon vb.) kaynakları.

**Örnek girdi → çıktı:** `take_snapshot("2026-12-01", d, source=sahte)` → 7 dosya yolu; tekrar → `[]`

## [x] G-055: Toplu çalıştırmaların deneme sayısına girmesi

**Hedef:** Deflated Sharpe'ın deneme sayısı, aynı varlık ve strateji için tekrarlanan toplu çalıştırmaları da saysın; bugün sadece sonuncusu sayılıyor ve bu zamanla anlamlılık eşiğini düşürüyor.

**Bitme şartı (test):**
- `run_batch` hatasız biten her çalıştırma için `log_trial(..., source="toplu")` çağırır.
- `count_trials(db_path, period, source=None)`: `source` verilirse sadece o kaynağın denemeleri sayılır; verilmezse eskisi gibi hepsi.
- Karşılaştırma sayfasının deneme sayısı (her dönem için): `max(tekilleştirilmiş çalıştırma sayısı, toplu denemeler) + diğer kaynakların denemeleri`. Böylece toplu denemeleri olmayan eski veritabanlarında sonuç bugünküyle aynı kalır.
- Testler (sahte kaynak, geçici veritabanı): aynı toplu çalıştırma 3 kez → `count_trials(..., source="toplu")` 3 katı; deneme sayısı 1 kez çalıştırmaya göre büyür ve DSR düşer; toplu denemesi olmayan veritabanında sayı eskisiyle aynı; arayüz ve deney denemeleri ayrıca eklenir.

**Dokunulacak dosyalar:** `src/stratlab/batch.py`, `src/stratlab/results/db.py`, `src/stratlab/ui/compare.py`, `tests/test_trial_counting.py`

**Kapsam dışı:** DSR formülünün kendisi; eski veritabanlarına geriye dönük deneme eklemek.

**Örnek girdi → çıktı:** `run_batch(["AAPL"], ["macd"], ...)` 3 kez → `count_trials(db, "gelistirme", source="toplu")` = 3

## [x] G-056: Ertesi gün açılışında işlem (motor seçeneği)

**Hedef:** Sinyal kapanışta oluşur, işlem ertesi günün açılışında yapılır seçeneği olsun. Bugün işlemin sinyalin oluştuğu kapanış fiyatından yapıldığı varsayılıyor; gerçekte en erken ertesi sabah işlem yapılabildiği için sonuçlar biraz iyimser.

**Bitme şartı (test):**
- `run_backtest(close, positions, cost_bps=0.0, cash_returns=None, open_prices=None, execution="close")`:
  - `execution="close"`: sonuç eskisiyle bit bit aynı (`open_prices` yok sayılır).
  - `execution="next_open"`: `s_t`, t günü kapanışında üretilen pozisyondur ve t+1 açılışında uygulanır (`s_{-1} = 0`). 0. günün sermayesi 1'dir (0. gün işlem yapılmaz). Gün i ≥ 1 için sermaye şu üç çarpanla büyür:
    1. Gece: `1 + s_{i-2} · (O_i / C_{i-1} − 1)`
    2. Açılıştaki işlemin maliyeti: `1 − cost_bps / 10000 · |s_{i-1} − s_{i-2}|`
    3. Gün içi: `1 + s_{i-1} · (C_i / O_i − 1) + (1 − |s_{i-1}|) · nakit_i` (nakit_i: `cash_returns` verilmezse 0)
  - `next_open` iken `open_prices` yoksa, tarihleri `close`'tan farklıysa ya da NaN veya ≤ 0 değer içeriyorsa `ValueError`. Bilinmeyen `execution` → `ValueError`.
- `run_selected(..., execution="close")`: seçenek strateji ve al-tut backtest'ine aynı biçimde geçirilir (`open_prices = df["open"]`, dönem kesmesinden sonra). Sonuca `"execution"` eklenir.
- Testler:
  - Rastgele 300 günlük veride `execution="close"` sonucu, parametresiz çağrıyla bit bit aynı.
  - Örnekteki 3 günlük hesap.
  - Son gün değişen pozisyon sonucu etkilemez (veri bittikten sonra uygulanır).
  - `next_open` ile al-tut (hep 1) toplam getirisi = `C_son / O_1 − 1` (maliyet 0).
  - `run_selected(..., execution="next_open")` sonucu `"close"`dan farklı ve `"execution"` alanı doğru.
  - Hata durumları.

**Dokunulacak dosyalar:** `src/stratlab/engine/backtest.py`, `src/stratlab/ui/logic.py`, `tests/test_execution.py`

**Kapsam dışı:**
- Toplu çalıştırma, deney tanımı ve kayan pencereye bağlamak (G-057).
- Varsayılanı değiştirmek: Claude gerçek veriyle karşılaştırıp `KARARLAR.md`'ye yazacak.
- Açığa satış ödünç maliyeti (G-057).
- Gün içi fiyat kayması (slippage).

**Örnek girdi → çıktı:** `run_backtest(pd.Series([100, 110, 121]), pd.Series([1, 1, 1]), open_prices=pd.Series([100, 105, 115]), execution="next_open")["equity"]` → `[1.0, 110/105, 121/105]` (aynı tarih indeksiyle)

## [x] G-062: Sembol listesi

**Hedef:** Her sembolün adı, borsası, para birimi, varlık türü, sektörü ve endeks üyeliği tek bir dosyadan okunsun. Sembol sayısı arttıkça tarayıcı, grafik ve portföy aynı listeyi kullansın.

**Bitme şartı (test):**
- `src/stratlab/data/symbols.py`:
  - `load_symbols(path=None) -> pd.DataFrame`:
    - `veri/semboller.csv` dosyasını okur (Claude ekledi). Sütunlar: `symbol, name, group, exchange, currency, asset_class, sector, indices, timezone`. `indices` `;` ile ayrılmış liste.
    - `path` verilmezse `STRATLAB_SEMBOL_DOSYASI` ortam değişkeni, o da yoksa depo kökündeki dosya kullanılır (`data/rates.py`'deki gibi).
    - Boş hücreler boş metin olarak okunur (NaN değil).
  - Doğrulama (`ValueError`):
    - Aynı sembol iki kez.
    - Eksik sütun.
    - `currency` TRY, EUR, USD dışında.
    - `asset_class` hisse, endeks, emtia dışında.
  - `get_symbol(symbol, path=None) -> dict`: bilinmeyen sembol → `KeyError`.
  - `select_symbols(index=None, exchange=None, asset_class=None, group=None, path=None) -> list[str]`: verilen bütün süzgeçlere uyan semboller, dosyadaki sırayla.
- Testler:
  - Depodaki dosya okunur: 21 sembol.
  - Evrendeki (`universe.all_tickers()`) her sembol listede ve aynı sırada; `group`, `group_of` ile aynı.
  - Hisse ve endekslerde `currency`, `rates.currency_of` ile aynı.
  - `select_symbols(index="BIST30")` → 5 BIST hissesi; `select_symbols(asset_class="emtia")` → 3 sembol; süzgeçler birlikte çalışır.
  - Geçici dosyayla her doğrulama hatası.
  - Ortam değişkeni başka dosyayı seçer.

**Dokunulacak dosyalar:** `src/stratlab/data/symbols.py`, `tests/test_symbols.py`

**Kapsam dışı:**
- Sembol dosyasının içeriğini değiştirmek ya da yeni sembol eklemek (Claude).
- `universe.py`'yi bu dosyaya bağlamak (sonra).
- Arayüz.

**Örnek girdi → çıktı:** `select_symbols(index="DAX40")` → `["SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE", "MBG.DE"]`

## [x] G-063: Parquet + DuckDB veri deposu ve zaman dilimleri

Önce G-062 bitmeli.

**Hedef:** Çok sayıda sembolün fiyatları sütunlu dosyalarda (Parquet) saklansın ve hepsi birden tek sorguyla (DuckDB) taranabilsin. Haftalık ve aylık mumlar günlük veriden üretilsin.

**Bitme şartı (test):**
- `requirements.txt`'e `duckdb~=2.0` ve `pyarrow~=26.0` eklenir (Parquet okuma/yazma ve sorgu için; Claude sürümleri denedi).
- `src/stratlab/data/store.py`:
  - Depo klasörü `STRATLAB_DEPO_DIR` ortam değişkeni, yoksa `.cache/depo`. Dosya yolu: `{depo}/{zaman_dilimi}/{sembol}.parquet`. Sembol, dosya adında `urllib.parse.quote(sembol, safe="")` ile yazılır (`^GDAXI`, `GC=F` gibi adlar için).
  - `write_prices(symbol, df, timeframe="1d", root=None)`:
    - OHLCV tablosunu `symbol` sütunu ve `date` indeksiyle yazar; dosyanın tamamı yenilenir.
    - Önce geçici dosyaya yazıp sonra adını değiştirir: yarıda kesilen yazma eski dosyayı bozmaz.
  - `read_prices(symbol, start=None, end=None, timeframe="1d", root=None) -> pd.DataFrame`: `[start, end)` aralığı (bitiş hariç, `load_prices` gibi). Dosya yoksa `FileNotFoundError`.
  - `update_store(symbols, start, end, source=None, cache_dir=None, root=None) -> dict`:
    - Her sembolü `load_prices` ile yükler (artımlı önbellek ve ölçek kontrolü orada) ve `1d`, `1w`, `1mo` dosyalarını yazar.
    - Hata veren sembol atlanır. Döner: `{"yazilan": [...], "hatalar": {sembol: mesaj}}`.
  - `resample_prices(df, timeframe) -> pd.DataFrame` (`"1w"`: hafta, `"1mo"`: ay):
    - Açılış ilk gün, en yüksek en büyük, en düşük en küçük, kapanış son gün, hacim toplam.
    - Mumun tarihi o dönemin **verisi olan son günüdür**, takvim sonu değil (henüz gelmemiş bir tarih yazılmaz).
    - Bilinmeyen zaman dilimi → `ValueError`.
  - `query(sql, root=None) -> pd.DataFrame`: DuckDB'de `fiyatlar` adlı görünüm (`symbol, timeframe, date, open, high, low, close, volume`) depodaki bütün dosyalardan kurulur ve sorgu çalıştırılır.
- Testler (sahte kaynak, geçici klasör):
  - Yaz–oku bit bit aynı (`^GDAXI` ve `GC=F` adlarıyla da).
  - `[start, end)` süzgeci.
  - Elle hesaplanmış 2 haftalık örnekte haftalık mum; ay ortasında biten veride son aylık mumun tarihi son veri günü.
  - `update_store` iki sembol için 3'er dosya yazar; hata veren sembol `hatalar`da.
  - `query("SELECT symbol, count(*) FROM fiyatlar WHERE timeframe = '1d' GROUP BY 1")` iki sembolün gün sayısını verir.
  - Geçici dosyaya yazarken hata olursa eski dosya aynen kalır.

**Dokunulacak dosyalar:** `requirements.txt`, `src/stratlab/data/store.py`, `tests/test_store.py`

**Kapsam dışı:**
- Gün içi (dakika, saat) veri.
- `load_prices` önbelleğinin biçimini değiştirmek.
- Arayüz.
- Depoyu her gün güncelleyen iş akışı (Claude).

**Örnek girdi → çıktı:** `resample_prices(günlük_10_gün, "1w")` → 2 satır; ilk satırın tarihi ilk haftanın son işlem günü

## [x] G-064: Gösterge kayıt sistemi

**Hedef:** Bütün göstergeler tek bir kayıt sisteminde tanımlansın: adı, parametreleri, çıktı sütunları ve nerede çizileceği. Kayda eklenen her gösterge (eklenti dosyaları dahil) kendiliğinden grafikte, kural kurucuda ve formüllerde kullanılabilsin.

**Bitme şartı (test):**
- `src/stratlab/indicators/registry.py`:
  - `IndicatorDef(name, func, param_specs, outputs, display, levels=(), title="")`:
    - `func(prices: DataFrame, **params) -> DataFrame` (sütunları `outputs`).
    - `param_specs` G-038 biçiminde.
    - `display`: `"fiyat"` (fiyatın üstüne) ya da `"panel"` (ayrı panel).
    - `levels`: panelde yatay çizgiler (ör. RSI 30/70).
  - `register`, `get` (bilinmeyen → `ValueError`), `names()`.
  - `compute(name, prices, **params) -> DataFrame`:
    - Eksik parametreler varsayılanla doldurulur.
    - Bilinmeyen parametre, `min`/`max` dışı değer ya da seçenek dışı değer → `ValueError`.
  - `load_plugins(package="stratlab.indicators.plugins")`: `strategies/registry.py`'deki gibi.
- `src/stratlab/indicators/builtin.py`: var olan 14 gösterge kaydedilir: sma, ema, rsi, macd, bollinger, atr, donchian, keltner, stochastic, williams_r, cci, adx, ichimoku, obv.
  - Parametre adları bugünkü fonksiyonlarla aynı.
  - `display` ve `levels`: rsi panel 30/70; stochastic panel 20/80; williams_r panel −20/−80; cci panel −100/100; adx panel 25; macd, atr, obv panel; diğerleri fiyat.
- `src/stratlab/indicators/plugins/__init__.py`: boş eklenti paketi.
- `GOSTERGE_YAZMA.md`: eklenti dosyasıyla gösterge yazmanın kısa anlatımı ve örnek dosya.
- `strategies/rules.py`:
  - `INDICATOR_NAMES` = `["close"]` + kayıttaki adlar.
  - `indicator_series` kayıt sistemini kullanır: `column` verilmezse ilk çıktı.
  - Var olan kural kurucu testleri değiştirilmeden geçer.
- `tests/test_no_lookahead.py`: elle yazılmış `INDICATORS` sözlüğü yerine kayıttaki bütün göstergeler (varsayılan parametrelerle, bütün çıktı sütunları) test edilir.
- Testler:
  - 14 gösterge kayıtlı.
  - `compute` sonucu doğrudan fonksiyonla bit bit aynı.
  - Parametre hataları.
  - Geçici bir eklenti paketiyle (`tmp_path` + `sys.path`) kaydedilen gösterge kayıtta, kural kurucuda ve geleceğe bakma testinde görünür.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g064.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/indicators/registry.py`, `src/stratlab/indicators/builtin.py`, `src/stratlab/indicators/plugins/__init__.py`, `src/stratlab/strategies/rules.py`, `GOSTERGE_YAZMA.md`, `tests/test_indicator_registry.py`, `tests/test_no_lookahead.py`

**Kapsam dışı:**
- Yeni gösterge eklemek (`KARARLAR.md`: gerekçesiz yeni gösterge yok).
- Grafik ve arayüz (G-066).
- Formüller (G-065).

**Örnek girdi → çıktı:** `compute("rsi", prices)` → tek sütunlu (`rsi`) tablo, `rsi(prices["close"], 14)` ile aynı; `get("rsi").levels` → `(30, 70)`

## [x] G-065: Formül dili (gösterge ve koşul yazma)

Önce G-064 bitmeli.

**Hedef:** Kullanıcı kod yazmadan, güvenli bir formülle yeni gösterge ve koşul yazabilsin (ör. `(ema(close, 12) - ema(close, 26)) / atr(14)`, `rsi(close, 14) < 30 and close > sma(close, 200)`). Formüller geleceğe bakamaz.

**Bitme şartı (test):**
- `src/stratlab/indicators/formula.py`:
  - `parse_formula(text) -> Formula`: Python `ast` ile `mode="eval"` ayrıştırılır ve sadece izinli parçalar kabul edilir. Başka her şey `ValueError` verir; mesajda formülün ilgili kısmı geçer. Örnekler: öznitelik erişimi, köşeli parantez, lambda, metin sabiti (tek istisna: `column="..."` değeri), bilinmeyen ad, `__` içeren ad.
  - İzinli parçalar:
    - Sayılar.
    - Fiyat adları: `open, high, low, close, volume`.
    - Aritmetik: `+ - * / **` ve tekli `-`.
    - Karşılaştırma: `< <= > >=`.
    - Mantık: `and`, `or`, `not`.
    - İzinli fonksiyon çağrıları (aşağıda).
  - Seri fonksiyonları (ilk argüman bir ifade):
    - `sma(x, n)`, `ema(x, n)`, `rsi(x, n)`: bugünkü fonksiyonlarla aynı.
    - `stdev(x, n)`, `highest(x, n)`, `lowest(x, n)`: kayan pencere (`x.rolling(n).std()`, `.max()`, `.min()`).
    - `shift(x, n)`: sadece n ≥ 0; negatif → `ValueError` (geleceğe bakma).
    - `change(x, n=1)` = `x − shift(x, n)` (fark, yüzde değil), `abs(x)`, `log(x)` (doğal logaritma).
    - `crosses_above(a, b)`, `crosses_below(a, b)`: kural kurucudaki tanım.
  - Kayıttaki diğer göstergeler (fiyat tablosuyla çalışanlar) adıyla çağrılır. `sma`, `ema` ve `rsi` adları yukarıdaki seri fonksiyonlarıdır (öncelik onlarda):
    - Sayı argümanları `param_specs` sırasıyla eşlenir; anahtar kelimeyle de verilebilir.
    - İsteğe bağlı `column="..."` çıktı sütununu seçer. Örnekler: `atr(14)`, `macd(12, 26, 9, column="signal")`.
  - `evaluate(formula_or_text, prices) -> pd.Series`: sayısal ya da mantıksal seri. Mantıksal sonuçta NaN olan günler `False` olur.
- Kayıtlı formül göstergeleri:
  - `load_formula_indicators(directory=None) -> list[str]`: `{klasör}/*.json` dosyalarını okur (`{"name", "formula", "display", "levels"}`) ve her birini `IndicatorDef` olarak kaydeder (çıktı `["deger"]`, parametresiz).
  - Klasör `STRATLAB_GOSTERGE_DIR`, yoksa depo kökündeki `veri/gostergeler`.
  - Kayıttaki bir adla çakışan ad → `ValueError`.
- Testler:
  - `ema(close, 12) - ema(close, 26)` sonucu `macd(...)["macd"]` ile bit bit aynı.
  - `sma(close, 20)` = `sma(close, 20)` fonksiyonu.
  - Karşılaştırma ve `and`.
  - Güvenlik: `shift(close, -1)`, `__import__("os")`, `close.__class__`, `close[0]`, `(lambda: 1)()`, `"a"` → `ValueError`.
  - `atr(14) / close` çalışır.
  - Kaydedilen JSON gösterge kayıtta ve kural kurucuda görünür.
  - Geleceğe bakma: formül sonucu kesilmiş veride bit bit aynı.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g065.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/indicators/formula.py`, `tests/test_formula.py`

**Kapsam dışı:**
- Arayüzde formül yazma alanı (G-066, G-070).
- Formülle strateji (G-069).
- Döngü, değişken atama, kullanıcı tanımlı fonksiyon.

**Örnek girdi → çıktı:** `evaluate("rsi(close, 14) < 30", prices)` → `bool` seri; `parse_formula("shift(close, -1)")` → `ValueError`

## [x] G-071: İşlem seçenekleri arayüzde (işlem zamanı, ödünç maliyeti, USD, nakit getirisi)

**Hedef:** G-052, G-056, G-057 ve G-058'de motora eklenen seçenekler arayüzden seçilebilsin ve sonuçta hangi ayarla çalışıldığı görünsün. Bugün arayüz hep varsayılanla çalışıyor (kapanışta işlem, ödünç yok, yerel para, nakit açık) ve kullanıcı bunu göremiyor.

**Bitme şartı (test):**
- `src/stratlab/ui/options.py`:
  - `EXECUTION_LABELS = {"close": "Sinyal günü kapanışı", "next_open": "Ertesi gün açılışı"}`, `CURRENCY_LABELS = {"local": "Varlığın para birimi", "USD": "USD"}`.
  - `run_options(execution="close", borrow_bps=0.0, base_currency="local", cash=True) -> dict`: `run_selected`'e verilecek dört anahtar (`execution`, `borrow_bps` float, `base_currency`, `cash`). Bilinmeyen işlem ya da para birimi, negatif ya da sayı olmayan ödünç, boolean olmayan `cash` → `ValueError`.
  - `options_note(options, cash_currency, rates_found) -> str`: tek satırlık Türkçe özet, ör. "İşlem: Ertesi gün açılışı · Ödünç: 50 bps · Ölçüm: USD · Nakit getirisi: USD faizi". Nakit kapalıysa "kapalı"; faiz verisi yoksa para birimi ve "%0" geçer (sessizce sıfır sayıldığı görünsün).
- `src/stratlab/ui/app.py` (kenar çubuğunda, "Çalıştır" düğmesinden önce):
  - `st.sidebar.selectbox("İşlem zamanı", ..., key="execution_select")` (değerler `close`/`next_open`, etiketler `EXECUTION_LABELS`).
  - `st.sidebar.number_input("Ödünç maliyeti (yıllık baz puan)", min_value=0.0, value=0.0, step=5.0, key="borrow_bps_input")`.
  - `st.sidebar.selectbox("Ölçüm para birimi", ..., key="currency_select")` (değerler `local`/`USD`).
  - `st.sidebar.checkbox("Nakit getirisi (faiz)", value=True, key="cash_checkbox")`.
  - Seçimler `run_options` ile `run_selected`'e geçirilir. Sonuç başlığının altında `st.caption(options_note(...))` (`cash_currency` ve `cash_rates_found` sonuçtan) ve varsa `result["notes"]` (ör. "açılış fiyatı yoktu") gösterilir.
- Testler:
  - `run_options` varsayılanları ve hata durumları; `options_note` üç durumda (seçenekli, faiz yok, nakit kapalı).
  - `AppTest`: dört bileşen varsayılan değerlerle görünür; uygulama hatasız açılır; `tests/test_ui.py`'deki tek "Çalıştır" düğmesi testi geçmeye devam eder.
  - `AppTest`: seçenekler değiştirilip "Çalıştır"a basılınca `run_selected`'e aynı değerler gider (`stratlab.ui.logic.run_selected` sahte fonksiyonla değiştirilerek).

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g071.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/ui/options.py`, `src/stratlab/ui/app.py`, `tests/test_ui_options.py`

**Kapsam dışı:**
- Toplu çalıştırma ve deney tanımına USD bazı (ayrı görev).
- Karşılaştırma sayfası (`ui/pages/1_Karsilastirma.py`).
- Grafik ve atölye sayfaları (G-066 … G-070).
- Deneme kaydına (`log_trial`) seçeneklerin yazılması.

**Örnek girdi → çıktı:** "Ertesi gün açılışı", 50 bps, USD, nakit açık → `run_selected(..., execution="next_open", borrow_bps=50.0, base_currency="USD", cash=True)`; başlığın altında "İşlem: Ertesi gün açılışı · Ödünç: 50 bps · Ölçüm: USD · Nakit getirisi: USD faizi"

## [x] G-066: Grafik sayfası: gösterge seçme, zaman dilimi, logaritmik ölçek

Önce G-063, G-064 ve G-065 bitmeli.

**Hedef:** Stratejiden bağımsız bir grafik sayfasında herhangi bir sembol açılsın, kayıttaki göstergelerden ve formüllerden istenenler parametreleriyle çizilsin.

**Bitme şartı (test):**
- `src/stratlab/ui/layers.py`: `indicator_layers(prices, selections) -> (overlays, panels)`.
  - `selections`: `[{"name": ..., "params": {...}}]` ya da `[{"formula": "...", "display": "panel"}]`.
  - `display` `"fiyat"` olanlar üst grafiğe çizilir; `"panel"` olanlar her gösterge için ayrı panele, `levels` yatay çizgi olarak.
  - Etiketler parametreli yazılır (ör. `EMA(20)`, `MACD(12, 26, 9) signal`).
  - Çıktı G-036/G-043 grafiklerinin beklediği biçimdedir (`price_chart` ve `chart_payload` değiştirilmeden kullanılır).
- `src/stratlab/ui/tv_chart.py`: `chart_payload(..., log_scale=False)` ve `chart_html` logaritmik fiyat ekseni seçeneği (Lightweight Charts `priceScale.mode = 1`).
- `src/stratlab/ui/pages/2_Grafik.py`:
  - Sembol seçimi: G-062 listesi, grup ya da endekse göre süzülebilir.
  - Tarih aralığı.
  - Zaman dilimi (günlük, haftalık, aylık; `resample_prices`).
  - Gösterge çoklu seçimi ve seçilen her göstergenin parametreleri (`param_specs`'ten).
  - Formül kutusu ve "fiyat/panel" seçimi.
  - Logaritmik ölçek kutusu.
  - Grafik motoru seçimi (TradingView tarzı / Plotly).
  - Fiyatlar `load_prices` ile yüklenir.
- Testler:
  - `indicator_layers`: fiyat ve panel ayrımı, etiketler, `levels`, formül katmanı.
  - `chart_payload(..., log_scale=True)` çıktısında ölçek modu.
  - `AppTest` ile sayfa: sahte kaynakla açılır, iki gösterge ve bir formül seçilince hata vermeden grafik çizer; haftalık seçilince veri satır sayısı azalır.

**Dokunulacak dosyalar:** `src/stratlab/ui/layers.py`, `src/stratlab/ui/tv_chart.py`, `src/stratlab/ui/pages/2_Grafik.py`, `tests/test_chart_page.py`

**Kapsam dışı:**
- İzleme listesi ve çoklu grafik (G-067).
- Çizim araçları (trend çizgisi vb.).
- Ana sayfanın (`app.py`) değişmesi.

**Örnek girdi → çıktı:** `indicator_layers(prices, [{"name": "ema", "params": {"window": 20}}, {"name": "rsi", "params": {}}])` → `overlays` içinde `EMA(20)`, `panels` içinde RSI paneli (30/70 çizgileriyle)

## [x] G-068: Tarayıcı (bütün sembollerde koşul arama)

Önce G-063 ve G-065 bitmeli.

**Hedef:** "Bütün BIST'te RSI 30'un altında ve fiyat 200 günlük ortalamanın üstünde olanlar" gibi bir koşul, seçilen bütün sembollerde tek seferde aransın. Sonuç tablo olarak gelsin; tıklanan sembol grafikte açılabilsin.

**Bitme şartı (test):**
- `src/stratlab/scan/__init__.py` ve `src/stratlab/scan/screener.py`:
  - `scan(symbols, condition, columns=None, asof=None, timeframe="1d", root=None) -> pd.DataFrame`:
    - Her sembolün verisi depodan (`read_prices`) `asof` gününe kadar (dahil) okunur.
    - `condition` (G-065 mantıksal formül) son mumda doğru olanlar döner.
    - Sonuç sütunları: `symbol`, `date` (son mum günü), `close` ve `columns` ile verilen her formülün son değeri (ör. `{"RSI": "rsi(close, 14)"}`).
    - Depoda verisi olmayan ya da formülü hata veren sembol sonuç tablosuna girmez; `{sembol: hata metni}` olarak tablonun `attrs["errors"]` alanına yazılır.
    - Sonuç `symbol` sırasına göre.
  - Geleceğe bakmaz: `asof`'tan sonraki veriyi değiştirmek sonucu değiştirmez.
- `src/stratlab/ui/pages/3_Tarayici.py`:
  - Sembol kümesi (izleme listesi, endeks ya da hepsi), koşul formülü, ek sütun formülleri, tarih.
  - "Tara" düğmesi, sonuç tablosu ve "grafikte aç" (sembol seçilince Grafik sayfasına bağlantı ya da aynı sayfada grafik).
- Testler (geçici depo):
  - 3 sembolden koşula uyan 2'si döner, ek sütun değerleri elle hesaplananla aynı.
  - Verisi olmayan sembol `attrs["errors"]`'da.
  - `asof` ile geçmiş bir günde tarama o günün sonucunu verir; sonraki veriyi değiştirmek sonucu değiştirmez.
  - `AppTest`: sayfa açılır, tarama sonucu tabloyu gösterir.

**Dokunulacak dosyalar:** `src/stratlab/scan/__init__.py`, `src/stratlab/scan/screener.py`, `src/stratlab/ui/pages/3_Tarayici.py`, `tests/test_screener.py`

**Kapsam dışı:**
- Gün içi tarama.
- Alarm ve bildirim.
- Temel analiz verileri (F/K vb.).

**Örnek girdi → çıktı:** `scan(["A", "B", "C"], "close > sma(close, 3)", columns={"SMA3": "sma(close, 3)"})` → koşula uyan semboller ve `SMA3` sütunu

## Yeni hedef: TradingView benzeri özel site (2026-11-29, Yağız onayı)

Onaylanan ekran taslağında üç ekran var: grafik ve atölye, yapay zeka araştırması, Finansallar. Kararlar ve gerekçeleri `KARARLAR.md`'de (2026-11-29 · Yeni hedef). Sıra:
1. Veri ve web iskeleti (G-073 … G-077).
2. Ekranın parçaları (aşağıdaki taslak).
3. En son giriş, kod yalıtımı ve yayın.

"**Yapan:** Claude" yazan görevleri ajan almaz (bkz. `KARARLAR.md`).

## [x] G-073: Sembol evreni: BIST 30, DAX 40 ve NASDAQ-100 bileşenleri, emtialar, dövizler

**Yapan:** Claude (bileşen listeleri güncel kaynaktan alınır; ezberden yazılmaz).

**Hedef:** Sembol listesinde en az 180 sembol olsun: üç endeksin bugünkü bütün bileşenleri, ana endeksler, emtialar ve dövizler.

**Bitme şartı (test):**
- `veri/semboller.csv`:
  - `BIST30` etiketli tam 30, `DAX40` etiketli tam 40 sembol. `NASDAQ100` etiketli sembol sayısı kaynaktaki bileşen sayısına eşit (`veri/semboller_kaynak.md`'de yazar; Alphabet'in iki hisse sınıfı yüzünden 100'den fazla olabilir).
  - BIST hisseleri `.IS` ile biter, `TRY`, `Europe/Istanbul`. DAX hisseleri `.DE` ile biter, `EUR`, `Europe/Berlin`. NASDAQ hisseleri `USD`, `America/New_York`.
  - En az 8 emtia: altın, gümüş, WTI, Brent, doğalgaz, bakır, buğday, mısır.
  - En az 5 döviz, yeni varlık sınıfı `doviz` ile: USD/TRY, EUR/TRY, EUR/USD…
  - Ana endeksler: XU100, XU030, DAX, NASDAQ-100, S&P 500.
  - Her hissede `name` ve `sector` (Türkçe) dolu.
- `veri/semboller_kaynak.md`: her listenin kaynağı ve alındığı tarih.
- `src/stratlab/data/symbols.py`: `doviz` geçerli varlık sınıfıdır.
- Testler (`tests/test_symbol_universe.py`): yukarıdaki sayılar, sonekler, para birimleri, saat dilimleri, emtia ve döviz sayısı; toplam ≥ 180; sembol tekrarı yok.

**Dokunulacak dosyalar:** `veri/semboller.csv`, `veri/semboller_kaynak.md`, `src/stratlab/data/symbols.py`, `tests/test_symbol_universe.py`

**Kapsam dışı:**
- Geçmişteki bileşenler (hayatta kalma yanlılığı; `HEDEF.md` bilinen sınırlar).
- BIST 100'ün tamamı.
- Verinin indirilmesi (depo ayrı güncellenir).

**Örnek girdi → çıktı:** `select_symbols(index="DAX40")` → 40 sembol; `select_symbols(asset_class="doviz")` → `["USDTRY=X", "EURTRY=X", …]`

## [x] G-074: Web arka ucu: FastAPI iskeleti, sembol ve mum API'si

**Yapan:** Claude (mimari iskelet; sonraki web görevleri bunu örnek alır).

**Hedef:** Yeni arayüzün veri aldığı yerel bir sunucu olsun. Sunucu sembol listesini ve depodaki mumları JSON olarak verir.

**Bitme şartı (test):**
- `src/stratlab/web/app.py`, `create_app(source=None, store_root=None) -> FastAPI`:
  - `GET /api/symbols`: semboller dosya sırasıyla gelir. Alanlar `symbol`, `name`, `group`, `exchange`, `currency`, `asset_class`, `sector`, `indices`.
  - `GET /api/candles?symbol=THYAO.IS&timeframe=1d`:
    - Dönen alanlar: `symbol`, `name`, `currency`, `timeframe`, `candles`.
    - `candles`: `[{time, open, high, low, close, volume}]`, eskiden yeniye. `time` UNIX saniyesidir (UTC).
    - Zaman dilimleri `1d`, `1w`, `1mo`. Saatlikler (`1h`, `2h`, `4h`) G-076'dan sonra açılır; şimdilik 400 ve Türkçe mesaj döner.
  - Sembol depoda yoksa veri indirilir ve depoya yazılır (`update_store`, 2000-01-01'den bugüne), sonra depodan okunur.
  - Hatalar: bilinmeyen sembol → 404, bilinmeyen zaman dilimi → 400, veri kaynağı hatası → 502. Mesajlar Türkçe.
  - `GET /`: ön yüz (`static/index.html`). `/static/...` altındaki dosyalar da sunulur.
  - `.js` dosyaları `text/javascript` türüyle sunulur. Neden: Windows kayıt defteri bunu `text/plain` yapabiliyor, o zaman tarayıcı modülleri yüklemiyor.
- `src/stratlab/web/__main__.py`: `python -m stratlab.web` sunucuyu `127.0.0.1:8000`'de başlatır (sadece bu bilgisayardan erişilir) ve tarayıcıyı açar.
- `requirements.txt`: fastapi, uvicorn, httpx (testler için).
- Testler (`tests/test_web_api.py`, sahte kaynak, geçici depo):
  - Sembol listesi.
  - Mumlar: sayı, sıra, ilk mumun değerleri, UNIX zamanı. Haftalık mumlar.
  - Depoda olmayan sembol: kaynak 1 kez çağrılır, ikinci istekte çağrılmaz.
  - 404, 400 ve 502 durumları.
  - `.js` türü.

**Dokunulacak dosyalar:** `src/stratlab/web/__init__.py`, `src/stratlab/web/app.py`, `src/stratlab/web/__main__.py`, `requirements.txt`, `tests/test_web_api.py`

**Kapsam dışı:** giriş ve hesaplar, göstergeler (G-078), saatlik veri (G-076), ağdan erişim.

**Örnek girdi → çıktı:** `GET /api/candles?symbol=AAPL&timeframe=1w` → `{"symbol": "AAPL", "timeframe": "1w", "candles": [{"time": 1704412800, "open": …}, …]}`

## [x] G-075: Web ön yüzü iskeleti: siyah-gri tema, mum grafiği, mum bilgisi, zaman dilimleri, sembol listesi

**Yapan:** Claude (mimari iskelet).

Önce G-074 bitmeli.

**Hedef:** `python -m stratlab.web` açılınca taslaktaki ana ekranın iskeleti görünsün:
- üstte sembol arama ve zaman dilimleri,
- ortada hacimli mum grafiği,
- sol üstte yazıyla mum bilgisi,
- sağda sembol listesi.

**Bitme şartı (test):**
- `src/stratlab/web/static/`: `index.html`, `css/app.css`, `js/app.js`, `js/format.js`, `js/timeframes.js`, `vendor/lightweight-charts.standalone.production.js` (Lightweight Charts 5, lisansıyla).
- `js/format.js`:
  - `formatPrice(1234.5)` → `"1.234,50"`.
  - `formatChange(prevClose, close)` → `"+1,20 (+%0,41)"`.
  - `legendParts(bar, prevClose)`: açılış, yüksek, düşük, kapanış, değişim ve yön.
- `js/timeframes.js`: 1s, 2s, 4s, 1G, 1H, 1A; hangilerinin hazır olduğu (saatlikler G-076'ya kadar kapalı).
- Grafik:
  - Siyah zemin, gri ızgara, yeşil/kırmızı mumlar, altta hacim.
  - Sağda fiyat ölçeği ve son fiyat etiketi.
  - İmleç gezdikçe sol üstteki A/Y/D/K ve değişim güncellenir.
  - Logaritmik ölçek düğmesi.
- Sağ panel: hazır listeler (BIST 30, DAX 40, NASDAQ 100, Emtia, Döviz, Endeksler) ve semboller. Tıklanan sembol grafiğe gelir.
- Taslaktaki diğer yerler boş ama yerinde: çizim araçları (solda), alt panel.
- Testler:
  - `tests/test_web_frontend.py`: sayfadaki gerekli öğe kimlikleri var. Bağlanan bütün `js` ve `css` dosyaları 200 ile sunuluyor.
  - `tests/js/*.test.mjs` (`node --test`): `format.js` ve `timeframes.js`. Node kurulu değilse Python testi bunları atlar.

**Dokunulacak dosyalar:** `src/stratlab/web/static/` altındaki dosyalar, `tests/test_web_frontend.py`, `tests/js/`, `baslat_web.bat`

**Kapsam dışı:** göstergeler (G-078), çizim araçları, izleme listesi düzenleme, Python editörü, Finansallar sekmesi.

**Örnek girdi → çıktı:** `formatChange(292.0, 293.2)` → `"+1,20 (+%0,41)"`

## [x] G-076: Saatlik veri ve 2 saatlik, 4 saatlik mumlar

**Hedef:** 1 saatlik mumlar indirilip depoya yazılsın, 2 ve 4 saatlik mumlar bunlardan üretilsin. Depodaki eski saatlik veri silinmesin; böylece geçmiş zamanla uzar (ücretsiz kaynak sadece son ~2 yılı veriyor).

**Bitme şartı (test):**
- `src/stratlab/data/intraday.py`:
  - `load_hourly(symbol, source=None) -> pd.DataFrame`:
    - Varsayılan kaynak yfinance: `period="730d"`, `interval="1h"`, `auto_adjust=True`. `source(symbol)` verilirse o çağrılır.
    - Sütunlar `open`, `high`, `low`, `close`, `volume` (küçük harf).
    - İndeks saat dilimli ve UTC'dir, eskiden yeniye sıralıdır. Kapanışı boş satırlar atılır.
    - Kaynak saat dilimsiz zaman verirse `ValueError` (hangi saat olduğu belirsiz).
  - `resample_hours(df, hours, timezone) -> pd.DataFrame`:
    - `hours` 1, 2 ya da 4; başka değer → `ValueError`. `hours=1` girdinin kopyasıdır.
    - Gruplama: sembolün yerel saatinde (`timezone`, ör. `Europe/Istanbul`) her işlem günü ayrı gruplanır. Günler arası birleştirme yok.
      - Gruplar o günün ilk saatlik mumunun saatinden başlar, `hours` saatlik dilimlerdir.
      - Saate göre gruplanır, sıraya göre değil: arada eksik mum varsa sonraki dilimler kaymaz.
      - Günün son dilimi eksik olabilir (ör. ABD'de 9:30–13:30 ve 13:30–16:00).
    - Mumun değerleri: açılış ilk mumun, yüksek en yüksek, düşük en düşük, kapanış son mumun; hacim toplam.
    - Mumun zamanı dilimdeki ilk saatlik mumun zamanıdır (UTC).
  - `update_hourly_store(symbols, source=None, root=None) -> dict`:
    - Her sembol için yeni veri, depodaki 1 saatlik veriyle birleştirilir. Aynı zaman varsa yeni değer geçerlidir; depoda olup yeni veride olmayan eski satırlar kalır.
    - `1h`, `2h` ve `4h` depoya yazılır (`store.write_prices`). Saat dilimi sembol listesinden gelir (`get_symbol(...)["timezone"]`).
    - Bir sembolün hatası diğerlerini durdurmaz. Döner: `{"yazilan": [...], "hatalar": {sembol: mesaj}}` (`update_store` gibi).
  - `read_hourly(symbol, timeframe="1h", root=None) -> pd.DataFrame`: depodan okur, saat dilimi korunur.
- Testler (sahte kaynak, geçici depo):
  - BIST: iki gün, 10:00–17:00 arası 8'er mum → 4 saatlikte 4 mum (değerler elle hesaplanmış), 2 saatlikte 8 mum.
  - ABD: 9:30–15:30 arası 7 mum → 2 mum (4 + 3), ikincisi 13:30'da başlar.
  - Eksik mum (11:00 yok) → dilimler kaymaz.
  - `hours=3` → `ValueError`. Saat dilimsiz kaynak → `ValueError`.
  - Birleştirme: eski satırlar kalır, çakışan saat güncellenir. 2 ve 4 saatlik mumlar depodan okunur.
  - Listede olmayan sembol `hatalar`a girer, diğerleri yazılır.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g076.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/data/intraday.py`, `tests/test_intraday.py`

**Kapsam dışı:**
- Web API'de saatlik zaman dilimlerini açmak (sonraki görev).
- Motorda ve metriklerde saatlik getiri (yıllıklandırma 252 gün varsayıyor).
- 1 saatten kısa mumlar.
- Zamanlanmış güncelleme.

**Örnek girdi → çıktı:** `resample_hours(bist_1h, 4, "Europe/Istanbul")` (iki gün, 8'er mum) → 4 satır; ilk mumun zamanı 10:00 İstanbul (07:00 UTC)

## [x] G-077: Finansal tablolar verisi (gelir tablosu, bilanço, nakit akışı, özet oranlar)

**Hedef:** Seçili hissenin finansal tabloları yıllık ve çeyreklik olarak tek biçimde alınsın; bulunamayan kalem boş (`None`) kalsın. Finansallar sekmesi (taslak) bunu gösterecek.

**Bitme şartı (test):**
- `src/stratlab/data/fundamentals.py`:
  - `ITEMS`: tablo başına sabit, sıralı kalemler (kod adı → Türkçe başlık).
    - `income`: `revenue` Hasılat, `gross_profit` Brüt kâr, `ebitda` FAVÖK, `operating_income` Esas faaliyet kârı, `net_income` Net kâr, `eps` Hisse başı kâr.
    - `balance`: `total_assets` Toplam varlıklar, `total_liabilities` Toplam yükümlülükler, `equity` Özkaynaklar, `cash` Nakit ve benzerleri, `total_debt` Toplam borç.
    - `cashflow`: `operating_cash_flow` İşletme faaliyetlerinden nakit, `capex` Yatırım harcamaları, `free_cash_flow` Serbest nakit akışı.
  - Kaynaktaki (Yahoo) satır adları → kod adı:
    - Gelir tablosu: `Total Revenue`, `Gross Profit`, `EBITDA`, `Operating Income`, `Net Income`, `Diluted EPS`. `Diluted EPS` yoksa `Basic EPS` kullanılır.
    - Bilanço: `Total Assets`, `Total Liabilities Net Minority Interest`, `Stockholders Equity`, `Cash And Cash Equivalents`, `Total Debt`.
    - Nakit akışı: `Operating Cash Flow`, `Capital Expenditure`, `Free Cash Flow`.
  - `get_financials(symbol, period="annual", source=None, cache_dir=None, max_age_days=7) -> dict`:
    - `period`: `annual` ya da `quarterly`; başka değer → `ValueError`.
    - Hisse için döner:
      - `symbol`, `available: True`, `currency` (kaynaktaki `financialCurrency`, yoksa sembolün para birimi), `period`.
      - `columns`: eskiden yeniye. Yıllıkta `"2024"`, çeyreklikte `"2025 Ç3"` (dönem sonu ayına göre). Yıllıkta en fazla son 5, çeyreklikte son 8 sütun.
      - `income`, `balance`, `cashflow`: her biri `ITEMS` sırasıyla `[{"key", "title", "values"}]`. `values` sütun sırasıyla sayı ya da `None`; eksik kalem ve NaN → `None`.
      - `stats`:
        - Kaynaktan: `market_cap` (`marketCap`), `pe` (`trailingPE`), `pb` (`priceToBook`), `dividend_yield` (`trailingAnnualDividendYield`, kesir).
        - Son yıllık sütundan hesaplanan: `net_margin` = net kâr / hasılat, `roe` = net kâr / özkaynak, `debt_to_equity` = toplam borç / özkaynak.
        - Değer yoksa `None`.
    - Hisse olmayan varlık (endeks, emtia, döviz) için `{"symbol", "available": False, "asset_class", "message"}` döner. Mesaj Türkçedir (ör. "Emtia için finansal tablo yok."). Kaynak çağrılmaz.
    - Bilinmeyen sembol → `KeyError` (`get_symbol` gibi).
    - Önbellek: sonuç `cache_dir`'e yazılır (varsayılan `.cache/finansallar/`). `max_age_days`'den yeni önbellek varsa kaynak çağrılmaz. Bozuk önbellek dosyası → yeniden indirilir.
    - Kaynak hatası yükselir; sessizce boş sonuç dönmez.
  - Kaynak arayüzü `source(symbol) -> dict`:
    - Anahtarlar: `income_annual`, `income_quarterly`, `balance_annual`, `balance_quarterly`, `cashflow_annual`, `cashflow_quarterly`. Her biri bir DataFrame: satırlar Yahoo kalem adları, sütunlar dönem sonu tarihleri (Yahoo'daki gibi yeniden eskiye olabilir).
    - Ayrıca `info` (sözlük).
    - Varsayılan kaynak yfinance `Ticker`: `income_stmt`, `quarterly_income_stmt`, `balance_sheet`, `quarterly_balance_sheet`, `cashflow`, `quarterly_cashflow`, `info`.
    - Eksik anahtar ya da boş tablo → o tablonun bütün değerleri `None`.
- Testler (sahte kaynak, geçici önbellek): sütun sırası ve etiketleri, eksik kalem ve NaN → `None`, `Basic EPS` yedeği, 5/8 sütun sınırı, oranlar, hisse olmayan varlık (kaynak çağrılmaz), önbellek (ikinci çağrıda kaynak çağrılmaz; `max_age_days=0` → çağrılır), bilinmeyen sembol.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g077.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/data/fundamentals.py`, `tests/test_fundamentals.py`

**Kapsam dışı:**
- Arayüz (Finansallar sekmesi, taslak).
- Endeks bileşenleri ve ağırlıkları.
- Strateji testinde finansal veri. Neden: kaynak açıklanma tarihini vermiyor, geleceğe bakma riski var; nokta-zamanlı kayıt sonra.

**Örnek girdi → çıktı:** `get_financials("THYAO.IS")["income"][0]` → `{"key": "revenue", "title": "Hasılat", "values": [52e9, 88e9, …]}`

## [x] G-078: Web API: göstergeler

**Hedef:** Grafikte gösterge çizebilmek için kayıtlı göstergelerin listesi ve hesaplanmış değerleri web API'sinden alınabilsin.

**Bitme şartı (test):**
- `src/stratlab/web/app.py`:
  - `GET /api/indicators` → kayıt sistemindeki (G-064) her gösterge için `{name, title, display, levels, outputs, params}`.
    - `params` = `param_specs` (tür, en az, en çok, varsayılan…). `levels` liste.
    - Yerleşik göstergeler (`stratlab.indicators.builtin`) her zaman kayıtlı olur.
  - `GET /api/indicator?symbol=…&timeframe=…&name=…&<parametre>=…` → `{symbol, timeframe, name, title, display, levels, params, series: [{output, points: [{time, value}]}], warning}`.
    - Hesap, `/api/candles`'ın aynı sembol ve zaman dilimi için döndürdüğü mumlarla yapılır (aynı temizlik); `time` mumun zamanıdır (UNIX saniyesi).
    - Boş (NaN) ve sonsuz değerler gönderilmez (ör. RSI'ın ilk 13 mumu).
    - Parametreler sorgudan gelir ve `param_specs`'teki türe çevrilir (`int`, `float`). `params` alanı kullanılan bütün parametreleri (varsayılanlar dahil) verir.
    - `series` sırası `outputs` sırasıdır.
    - Hatalar (Türkçe `detail`):
      - bilinmeyen gösterge, bilinmeyen parametre, sınır dışı değer → 400 (kayıt sisteminin mesajı);
      - sayıya çevrilemeyen değer → 400 (mesajda parametrenin adı geçer);
      - bilinmeyen sembol → 404; saatlik zaman dilimi `/api/candles` ile aynı davranır.
- Testler (`tests/test_web_api.py`'ye eklenir, sahte kaynak): liste; RSI değerleri kayıt sistemiyle aynı; `int` ve `float` parametre; MACD'nin üç çıktısı; haftalık mumlar; her hata türü.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g078.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/web/app.py`, `tests/test_web_api.py`

**Kapsam dışı:** Ekran (G-081). Formülle gösterge yazma (G-065'te var; kayıt sistemindeyse listede kendiliğinden görünür). Önbellek.

**Örnek girdi → çıktı:** `GET /api/indicator?symbol=AAPL&timeframe=1d&name=rsi&window=14` → `{"name": "rsi", "display": "panel", "levels": [30, 70], "params": {"window": 14}, "series": [{"output": "rsi", "points": [{"time": 1736985600, "value": 61.2}, …]}], …}`

## [x] G-081: Web ekranı: göstergeler menüsü ve grafikte göstergeler

Önce G-078 bitmeli.

**Hedef:** "ƒx Göstergeler" düğmesinden gösterge seçilsin; fiyat göstergeleri mumların üstünde, panel göstergeleri grafiğin altındaki ayrı bölmede çizilsin.

**Bitme şartı (test):**
- Düğmeye `id="gostergeler"` verilir ve açılır (artık `disabled` değil). Tıklanınca `#gosterge-menusu` açılır:
  - `/api/indicators`'daki her gösterge bir satır: `button[data-gosterge="<ad>"]`, metni Türkçe başlık.
  - Esc ya da menünün dışına tıklama menüyü kapatır.
- Bir göstergeye tıklanınca varsayılan parametrelerle eklenir (`/api/indicator`):
  - `display == "fiyat"` → mumların bölmesine çizgi(ler). `panel` → grafiğin altında yeni bölme (Lightweight Charts 5: `chart.addSeries(..., paneIndex)`).
  - `levels` → bölmede kesikli yatay çizgi.
  - Çok çıktılı göstergelerde her çıktı ayrı renk; MACD'nin `hist` çıktısı histogram.
  - `#grafik` öğesinin `data-bolme-sayisi` özniteliği bölme sayısıdır: sadece mumlar 1; RSI eklenince 2; SMA eklenince değişmez.
- Mum bilgisinin altında `#gosterge-listesi`. Her gösterge bir satır:
  - "RSI (14)" ve artı imlecin olduğu mumdaki değer(ler), Türkçe biçimde (`formatPrice`);
  - `button[data-kaldir="<ad>"]` (×): gösterge ve boş kalan bölmesi silinir, `data-bolme-sayisi` azalır.
- Seçili göstergeler (ad ve parametreler) tarayıcıda saklanır (`localStorage`, anahtar `stratlab.gostergeler`). Sayfa yenilenince ve sembol ya da zaman dilimi değişince yeniden çizilir.
- Aynı gösterge iki kez eklenmez. En fazla 3 panel bölmesi; dördüncüde `#durum`'da Türkçe uyarı, ekleme yapılmaz.
- Gösterge isteği hata verirse `#durum`'da mesaj; mumlar ve diğer göstergeler çalışmaya devam eder.
- `static/js/indicators.js` (ekrandan bağımsız fonksiyonlar), birim testleri `tests/js/indicators.test.mjs`:
  - `indicatorLabel(def, params)` → "RSI (14)", "Bollinger Bantları (20, 2)"; parametresiz gösterge sadece başlık.
  - `paneLayout(selected, defs)` → her göstergenin bölme numarası: fiyat göstergeleri 0, panel göstergeleri sırayla 1, 2, 3.
- Tarayıcı testleri (`tests/tarayici/test_gostergeler.py`, sahte veri):
  - menü bütün göstergeleri listeliyor; Esc kapatıyor;
  - RSI ekle → `data-bolme-sayisi` 2, `#gosterge-listesi`'nde "RSI (14)" ve bir sayı;
  - SMA ekle → bölme sayısı değişmiyor;
  - × ile silme;
  - sayfa yenilenince göstergeler duruyor; sembol değişince yeniden çiziliyor;
  - dördüncü panel göstergesinde uyarı;
  - hiçbir testte konsol hatası, JavaScript hatası ya da 4xx/5xx yok (`app.problems`).

**Dokunulacak dosyalar:** `src/stratlab/web/static/index.html`, `src/stratlab/web/static/js/app.js`, `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/js/indicators.js`, `src/stratlab/web/static/css/app.css`, `tests/js/indicators.test.mjs`, `tests/tarayici/test_gostergeler.py`

**Not (30.11):** `api.js`'e gösterge istekleri için fonksiyonlar eklenir (`fetchIndicators()`, `fetchIndicator(symbol, timeframe, name, params)`). İlk denemede `app.js` olmayan bir `api.js` fonksiyonunu içe aktardığı için sayfa hiç açılmadı; tarayıcı testlerinin hata mesajı artık sayfadaki JavaScript hatasını gösteriyor.

**Kapsam dışı:** Parametre düzenleme penceresi (sonraki görev). Formülle gösterge yazma ekranı. Al/sat işaretleri (hiç yok; `HEDEF.md`).

**Örnek girdi → çıktı:** Menüden "Göreceli Güç Endeksi" tıklanır → grafiğin altında RSI bölmesi, 30 ve 70'te kesikli çizgi; mum bilgisinin altında "RSI (14) 56,23 ×".

## [x] G-082: Web: saatlik zaman dilimleri (1s, 2s, 4s)

Önce G-076 bitmeli.

**Hedef:** Grafikte 1, 2 ve 4 saatlik mumlar seçilebilsin.

**Bitme şartı (test):**
- `create_app(source=None, store_root=None, hourly_source=None)`: `hourly_source`, `intraday.load_hourly`'nin `source` parametresine verilir (testlerde sahte).
- `/api/candles?timeframe=1h|2h|4h`:
  - Depoda saatlik veri (`store_path(symbol, "1h")`) yoksa ya da 1 saatten eskiyse önce `intraday.update_hourly_store([symbol], source=hourly_source, root=store_root)`; sonra `intraday.read_hourly(symbol, timeframe, root=store_root)`.
  - Yanıt günlükle aynı biçimde (`candles`, `warning`); mumun zamanı UNIX saniyesi (UTC).
  - İndirme hatası: depoda saatlik veri yoksa 502 (mesajda sembol), varsa eski veri ve `warning`.
  - Aynı sembolün saatlik indirmesi kilitli (günlüktekiyle aynı ilke). Günlük zaman dilimleri saatlik kaynağı çağırmaz.
- Ön yüz: `timeframes.js`'te 1s, 2s, 4s `ready: true`; seçilince adres `#SEMBOL/4h` olur, zaman ekseninde saat görünür.
- `tests/tarayici/sunucu.py`: sahte saatlik kaynak (sabit tohumlu, sembolün saat diliminde işlem saatleri); `RunningServer` bunu `hourly_source` olarak verir.
- Tarayıcı testi `test_hourly_timeframes_are_disabled_until_hourly_data`'nın adı korunur (silinen test öneriyi durdurur), içeriği yeni davranışa göre değişir: düğmeler açık; 4s tıklanınca mum bilgisi "· 4s ·" gösterir ve adres `#THYAO.IS/4h` olur.
- Testler (`tests/test_web_api.py`'ye, sahte kaynaklar): 4 saatlik mumlar; 1 saat içinde tek indirme; 502 ve uyarı; günlük mumlar saatlik kaynağı çağırmıyor. `tests/js/timeframes.test.mjs`: saatlikler hazır.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g082.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/web/app.py`, `src/stratlab/web/static/js/timeframes.js`, `src/stratlab/web/static/js/app.js`, `tests/test_web_api.py`, `tests/js/timeframes.test.mjs`, `tests/tarayici/sunucu.py`, `tests/tarayici/test_ana_ekran.py`

**Kapsam dışı:** Saatlik veriyle strateji testi. 1 saatten kısa mumlar.

**Örnek girdi → çıktı:** `GET /api/candles?symbol=THYAO.IS&timeframe=4h` → 2.11.2026 için iki mum: 10:00 ve 14:00 (İstanbul saati).

## [x] G-083: Web API: izleme listeleri

Önce G-067 bitmeli.

**Hedef:** Sağ paneldeki kendi listeler (G-084) için listeler API'den okunsun, kaydedilsin ve silinsin.

**Bitme şartı (test):**
- `GET /api/watchlists` → `[{name, symbols, builtin}]`: önce hazır listeler bu sırayla: `BIST30`, `DAX40`, `NASDAQ100`, `Emtia` (`builtin: true`), sonra kullanıcının listeleri (kayıt sırasıyla). Kaynak: `ui/watchlists.py` (G-067).
- `PUT /api/watchlists/{ad}`, gövde `{"symbols": [...]}` → kaydeder (yoksa oluşturur, varsa değiştirir) ve `{name, symbols, builtin: false}` döner. Ad Türkçe harf ve boşluk içerebilir.
  - Bilinmeyen sembol ya da boş ad → 400 (`save_watchlist`'in mesajı; bilinmeyen sembol mesajda geçer); hiçbir şey kaydedilmez.
  - Gövde biçimi yanlış → 400 ya da 422. Hazır liste adı → 400.
- `DELETE /api/watchlists/{ad}` → 200; hazır liste → 400; olmayan liste → 404.
- Listeleri değiştiren istekler sadece PUT ve DELETE: başka bir sitenin formu (POST) listeleri değiştiremez (yerel sunucunun güvenliği, `KARARLAR.md` 29.11). POST → 404 ya da 405.
- Testler (`tests/test_web_api.py`'ye; `STRATLAB_IZLEME_DOSYASI` geçici dosya): yukarıdaki her madde.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g083.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/web/app.py`, `tests/test_web_api.py`

**Kapsam dışı:** Ekran (G-084). Kullanıcı hesapları (listeler bu bilgisayarda tutulur).

**Örnek girdi → çıktı:** `PUT /api/watchlists/Bankalar` `{"symbols": ["GARAN.IS"]}` → `{"name": "Bankalar", "symbols": ["GARAN.IS"], "builtin": false}`

## [x] G-085: Python'la yazılan strateji (çekirdek)

**Hedef:** Strateji, sitenin alt panelinde yazılacak biçimde bir Python fonksiyonu olarak yazılıp pozisyona çevrilebilsin ve geleceğe bakıp bakmadığı otomatik denetlensin. (Ekran ve kodun ayrı süreçte çalışması sonraki görevler.)

**Bitme şartı (test):**
- `src/stratlab/strategies/python_strategy.py`:
  - Kullanıcının yazdığı kod (metin) tek bir fonksiyon tanımlar, `@strateji(ad, parametreler=None, yon="uzun")` ile işaretlidir. `strateji` koda içe aktarmadan verilir (modülden de içe aktarılabilir).
  - Fonksiyon `(f, g, p)` alır ve `(giris, cikis)` döndürür:
    - `f.open`, `f.high`, `f.low`, `f.close`, `f.volume`: fiyat serileri.
    - `g.<gösterge>(...)`: kayıt sistemindeki (G-064) gösterge. Sıralı değerler `param_specs` sırasıyla eşleşir (`g.sma(5)` → `window=5`), adla da verilebilir. Tek çıktılı gösterge seri, çok çıktılı tablo döndürür (`g.macd()["signal"]`).
    - `p.<ad>`: parametre (varsayılanlar `parametreler`'den).
  - `compile_strategy(code) -> PythonStrategy`: `name` (`ad`), `params` (varsayılanlar), `yon`; metotlar:
    - `signals(prices, **params) -> (giris, cikis)`: iki mantıksal seri, fiyatlarla aynı indeks.
    - `positions(prices, **params) -> pd.Series`: giriş günü `1` (`yon="kisa"` ise `-1`); giriş yok ve çıkış varsa `0`; arada önceki pozisyon; başlangıç `0`. Aynı gün ikisi de doğruysa giriş (kural kurucu `rule_positions` ile aynı).
  - Hatalar `ValueError`, Türkçe mesaj: sözdizimi hatası (mesajda "satır" ve satır numarası); `@strateji` işaretli fonksiyon yok; birden fazla; dönüş iki değer değil; mantıksal seri değil; indeks ya da uzunluk farklı; bilinmeyen gösterge; bilinmeyen parametre (mesajda "parametre").
  - `lookahead_dates(strategy, prices, cuts=None, **params) -> list[pd.Timestamp]`: veriyi her kesim noktasında kesip hesaplanan sinyaller ve pozisyonlar, bütün veriyle hesaplananın ilk günleriyle karşılaştırılır; farklı günler döner (boşsa geleceğe bakmıyor). Varsayılan kesimler: verinin %30'undan sonuna kadar eşit aralıklı 20 nokta. Yöntem `tests/test_no_lookahead.py` ile aynı.
- Kod bu görevde aynı süreçte çalışır (yerel kullanım, eklentilerle aynı güven). Web'den çalıştırma ayrı süreçte ve sınırlarla olacak (sonraki görev); bu modül ağ ya da dosya erişimi eklemez.
- Testler (`tests/test_python_strategy.py`):
  - Elle hesaplanmış 6 günlük örnek (giriş öncelikli gün dahil); `yon="kisa"`.
  - RSI örneği, kayıt sistemiyle aynı; parametre değiştirme ve bilinmeyen parametre.
  - `g` kısayolları: sıralı, adla, çok çıktılı.
  - Her hata türü.
  - Geleceğe bakma: dürüst strateji boş liste; `f.close.shift(-1)` kullanan strateji yakalanır (5 farklı veride).

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g085.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/strategies/python_strategy.py`, `tests/test_python_strategy.py`

**Kapsam dışı:** Ekran (editör, "Test et"). Kodu ayrı süreçte, zaman ve bellek sınırıyla çalıştırma. Stratejinin kayıt sistemine ve toplu çalıştırmaya eklenmesi (G-072'den sonra). Birden fazla varlık.

**Örnek girdi → çıktı:**
```python
@strateji(ad="RSI dönüşü", parametreler={"alt": 30, "ust": 70})
def rsi_donus(f, g, p):
    r = g.rsi(14)
    return r < p.alt, r > p.ust
```
`compile_strategy(kod).positions(fiyatlar, alt=40)` → RSI 40'ın altına inince 1, 70'i geçince 0.

## [x] G-087: Web API: finansal tablolar

**Hedef:** Finansallar sekmesi (G-088) için seçili hissenin finansal tabloları web API'sinden alınsın.

**Bitme şartı (test):**
- `create_app(..., financials_source=None)`: `financials_source`, `fundamentals.get_financials`'ın `source` parametresine verilir (testlerde sahte).
- `GET /api/financials?symbol=…&period=annual|quarterly` (varsayılan `annual`) → `get_financials`'ın sonucu olduğu gibi (JSON; eksik değer `null`).
  - Önbellek: `store_root` verilmişse `store_root / "finansallar"`, verilmemişse `get_financials`'ın varsayılanı.
  - Hisse olmayan varlık → 200, `available: false` ve mesaj; kaynak çağrılmaz.
  - Bilinmeyen sembol → 404. Geçersiz dönem → 400 (mesajda dönem). Kaynak hatası → 502 (mesajda sembol ve hata).
  - Uç nokta `async` değil (indirme sunucunun diğer isteklerini bekletmesin; G-078 incelemesi).
- Testler (`tests/test_web_api.py`'ye, sahte kaynak, geçici klasör): yıllık ve çeyreklik, önbellek (ikinci istekte kaynak çağrılmıyor), hisse olmayan varlık, her hata türü.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g087.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/web/app.py`, `tests/test_web_api.py`

**Kapsam dışı:** Ekran (G-088). Yeni kalem ya da oran (G-077'deki liste kullanılır).

**Örnek girdi → çıktı:** `GET /api/financials?symbol=THYAO.IS` → `{"available": true, "columns": ["2022", "2023", "2024"], "income": [{"key": "revenue", "title": "Hasılat", "values": [260.0, 474.0, 690.0]}, …], "stats": {"market_cap": 4.04e11, …}, …}`

## [x] G-088: Web ekranı: Finansallar sekmesi (özet ve tablolar) — bölündü

01.12: Üç denemede bitmedi; taslak (`taslak/G-088`) var olan `app.js`, `api.js` ve `tests/tarayici/sunucu.py`'yi baştan yazmıştı. G-089 … G-092 olarak bölündü. Sahte finansal kaynak Claude tarafından eklendi (`tests/tarayici/sunucu.py`, `fake_financials_source`; değerleri `tests/tarayici/test_sahte_finansal.py`'de).

## [x] G-089: Web: finansal sayı biçimleri (financials.js)

**Hedef:** Finansallar ekranı (G-091, G-092) için tutar, oran ve tablo birimi Türkçe biçimde yazılabilsin; ekrandan bağımsız, birim testli.

**Bitme şartı (test):**
- Yeni dosya `src/stratlab/web/static/js/financials.js` (ekran kodu yok, sadece dışa aktarılan saf fonksiyonlar):
  - `formatAmount(value, currency)`: büyüklüğe göre kısaltma ("tn" ≥ 1e12, "mr" ≥ 1e9, "mn" ≥ 1e6, "bin" ≥ 1e3) ve para simgesi (TRY ₺, USD $, EUR €; diğerlerinde kodun kendisi). En fazla 3 anlamlı basamak, Türkçe ondalık virgül, sondaki sıfırlar yazılmaz. Eksi değer eksi işaretiyle. `null`/`undefined`/NaN → "–".
  - `formatRatio(value, kind)`: `kind="yuzde"` → yüzde, tek ondalık; `kind="kat"` → en fazla 2 ondalık, sondaki sıfırlar yazılmaz. Boş değer → "–".
  - `tableUnit(rows, currency)`: `rows` = `[{key, values}]`; `key="eps"` satırı hariç en büyük mutlak değere göre ortak birim: `{label, divisor}` (ör. `{label: "milyar ₺", divisor: 1e9}`; "trilyon", "milyar", "milyon", "bin"; 1000'den küçükse sadece simge ve `divisor: 1`). Bütün değerler boşsa simge ve 1.
  - `formatInUnit(value, divisor)`: `value / divisor`, Türkçe binlik nokta, en fazla 1 ondalık, sondaki sıfırlar yazılmaz; boş → "–".
- Birim testleri `tests/js/financials.test.mjs` (`node --test`; `tests/test_web_frontend.py` bunları kendiliğinden çalıştırır): aşağıdaki örneklerin hepsi ve her fonksiyonda boş değer.

**Dokunulacak dosyalar:** `src/stratlab/web/static/js/financials.js`, `tests/js/financials.test.mjs`

**Kapsam dışı:** Ekran, `app.js`, `index.html` (G-090 … G-092). Var olan JavaScript dosyalarına dokunmak.

**Örnek girdi → çıktı:** `formatAmount(404e9, "TRY")` → "404 mr ₺"; `formatAmount(1.234e6, "USD")` → "1,23 mn $"; `formatAmount(-5e9, "EUR")` → "-5 mr €"; `formatAmount(12.5e9, "GBP")` → "12,5 mr GBP"; `formatRatio(0.142, "yuzde")` → "%14,2"; `formatRatio(0.05, "yuzde")` → "%5,0"; `formatRatio(4.1, "kat")` → "4,1"; `formatRatio(0.8234, "kat")` → "0,82"; `tableUnit([{key: "revenue", values: [260e9, 690e9]}, {key: "eps", values: [164.5]}], "TRY")` → `{label: "milyar ₺", divisor: 1e9}`; `formatInUnit(1250e9, 1e9)` → "1.250"; `formatInUnit(-70e9, 1e9)` → "-70"; `formatInUnit(12.34e9, 1e9)` → "12,3"

## [x] G-090: Web ekranı: Finansallar sekmesi (geçiş, adres, başlık, mesajlar)

**Hedef:** Üstteki "Finansallar" sekmesi açılsın: grafik gizlenir, seçili hissenin başlığı ve yüklenme/hata/uygun değil mesajları görünür (kartlar ve tablolar G-091, G-092).

**Bitme şartı (test):**
- `index.html`: "Grafik" bağlantısı `a#sekme-grafik`; "Finansallar" `span.kapali` yerine `a#sekme-finansallar`. `main.orta` içinde `section#finansallar` (başta `hidden`); içinde `#finansal-baslik` ve `#finansal-mesaj` (G-091 ve G-092 bu bölüme ekleyecek).
- Finansallar seçilince: adres `#SEMBOL/finansallar`; `section.grafik-alani` gizlenir (`hidden`), `section#finansallar` görünür; seçili sekmede `secili` sınıfı ve `aria-current="page"`. Grafik verisi arka planda yine yüklenir (adres doğrudan `#THYAO.IS/finansallar` açıldığında da; böylece tarayıcı testlerindeki sayfa-hazır beklemesi çalışır).
- "Grafik"e dönünce adres `#SEMBOL/<son zaman dilimi>`, grafik görünür.
- Finansallar açıkken aramadan ya da sağdaki listeden sembol seçmek o sembolün finansallarını getirir ve adresi günceller.
- `#finansal-baslik`: şirket adı (sembol listesinden), sembol ve para birimi (API'nin `currency`'si), ör. "Türk Hava Yolları · THYAO.IS · TRY".
- `#finansal-mesaj`: yüklenirken "Yükleniyor…"; veri gelince boş ve gizli; `available: false` ise API'nin `message`'ı; hata (502) olursa "Finansal tablolar alınamadı: " + sunucunun mesajı (mesajda sembol geçer).
- `api.js`: `fetchFinancials(symbol, period = "annual")` → `/api/financials` (`URLSearchParams` ile; var olan fonksiyonlar değişmez).
- `tests/tarayici/ekran_goruntusu.py`: `SCREENS`'e sadece `"finansallar.png": "#THYAO.IS/finansallar"` satırı eklenir.
- Tarayıcı testleri (yeni dosya `tests/tarayici/test_finansallar.py`; sahte veri `tests/tarayici/sunucu.py`'deki `fake_financials_source`, `sunucu.py` değişmez): sekme geçişi ve adres; doğrudan `#THYAO.IS/finansallar` açılınca bölüm görünür; başlık; XU100.IS için mesaj; SNDK için hata mesajında "SNDK"; listeden başka sembol seçince başlık değişir; grafiğe dönüş; her testte `app.problems == []`.

**Dokunulacak dosyalar:** `src/stratlab/web/static/index.html`, `src/stratlab/web/static/js/app.js`, `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/css/app.css`, `tests/tarayici/ekran_goruntusu.py`, `tests/tarayici/test_finansallar.py`

**Kapsam dışı:** Özet kartları, dönem düğmeleri (G-091); tablolar (G-092); grafikler. Var olan kodu yeniden yazmak: sadece gereken satırları ekle ya da değiştir; var olan fonksiyonların biçimini (satır birleştirme), adlarını ve açıklamalarını değiştirme (G-088 bu yüzden bitmedi). `tests/tarayici/sunucu.py`.

**Örnek girdi → çıktı:** `#THYAO.IS/1d`'de "Finansallar"a tıkla → adres `#THYAO.IS/finansallar`, başlık "Türk Hava Yolları · THYAO.IS · TRY"; "Grafik"e tıkla → `#THYAO.IS/1d`.

## [x] G-091: Web ekranı: finansal özet kartları ve dönem düğmeleri

Önce G-089 ve G-090 bitmeli.

**Hedef:** Finansallar bölümünde seçili hissenin 7 özet oranı kart olarak görünsün; yıllık ve çeyreklik arasında geçilebilsin.

**Bitme şartı (test):**
- `section#finansallar` içinde dönem düğmeleri `button[data-donem="annual"]` ("Yıllık") ve `button[data-donem="quarterly"]` ("Çeyreklik"); seçili olanda `aria-pressed="true"`, diğerinde `"false"`. Tıklanınca o dönemin verisi istenir (`fetchFinancials(symbol, period)`). Sembol değişince seçili dönem korunur.
- `#finansal-ozet`: sırayla 7 kart (`.kart`; içinde `.etiket` ve `.deger`): Piyasa değeri (`stats.market_cap`, `formatAmount` + para birimi), F/K (`pe`, kat), PD/DD (`pb`, kat), Temettü verimi (`dividend_yield`, yüzde), Net kâr marjı (`net_margin`, yüzde), Özsermaye kârlılığı (`roe`, yüzde), Borç/özsermaye (`debt_to_equity`, kat). Biçimler `financials.js`'ten (G-089). Değer yoksa "–".
- `available: false` ya da hata olursa kartlar ve dönem düğmeleri gizlenir, sadece `#finansal-mesaj` görünür.
- Tarayıcı testleri `tests/tarayici/test_finansallar.py`'ye (G-090'ın testleri kalır): THYAO.IS'te 7 kartın etiket ve değerleri (aşağıdaki örnek); Çeyreklik'e tıklayınca `aria-pressed` değişir ve Net kâr marjı "–" olur (API çeyrekte hesaplamaz); XU100.IS'te kart yok; `app.problems == []`.

**Dokunulacak dosyalar:** `src/stratlab/web/static/index.html`, `src/stratlab/web/static/js/app.js`, `src/stratlab/web/static/css/app.css`, `tests/tarayici/test_finansallar.py`

**Kapsam dışı:** Tablolar (G-092). `financials.js`'teki fonksiyonları değiştirmek. Var olan kodu yeniden yazmak (sadece ekle).

**Örnek girdi → çıktı:** `#THYAO.IS/finansallar` (sahte veri) → kartlar: "Piyasa değeri 404 mr ₺", "F/K 4,1", "PD/DD 0,82", "Temettü verimi –", "Net kâr marjı %32,9", "Özsermaye kârlılığı %46,3", "Borç/özsermaye 0,67"

## [x] G-092: Web ekranı: finansal tablolar (gelir, bilanço, nakit akışı)

Önce G-091 bitmeli.

**Hedef:** Finansallar bölümünde gelir tablosu, bilanço ve nakit akışı seçilen dönemle tablo olarak görünsün.

**Bitme şartı (test):**
- Tablo düğmeleri `button[data-tablo="gelir"]` ("Gelir tablosu"), `"bilanco"` ("Bilanço"), `"nakit"` ("Nakit akışı"); başta gelir seçili; seçili olanda `aria-pressed="true"`. API alanları: gelir → `income`, bilanço → `balance`, nakit → `cashflow`.
- `table#finansal-tablo`: başlık satırı "Kalem" ve API'nin `columns`'ı; her kalem bir satır `tr[data-kalem="<key>"]`: ilk hücre `title`, sonra değerler `formatInUnit(değer, birim.divisor)` ile; `eps` satırı birimsiz, 2 ondalık; değer yoksa "–".
- Tablonun üstünde `#finansal-birim`: `tableUnit(satırlar, currency).label` (ör. "milyar ₺").
- Dönem (G-091) değişince tablo o dönemin sütunlarıyla yeniden çizilir; seçili tablo korunur.
- `available: false` ya da hatada tablo ve düğmeler gizlenir.
- Tarayıcı testleri `tests/tarayici/test_finansallar.py`'ye (önceki testler kalır): başlık hücreleri; gelir tablosunda hasılat ve FAVÖK satırları; bilanço ve nakit akışına geçiş; Çeyreklik'te sütunlar; birim; `app.problems == []`.

**Dokunulacak dosyalar:** `src/stratlab/web/static/index.html`, `src/stratlab/web/static/js/app.js`, `src/stratlab/web/static/css/app.css`, `tests/tarayici/test_finansallar.py`

**Kapsam dışı:** Grafikler (hasılat ve net kâr, serbest nakit akışı). Sağdaki bilgi kutuları. Var olan kodu yeniden yazmak (sadece ekle).

**Örnek girdi → çıktı:** `#THYAO.IS/finansallar` (sahte veri) → birim "milyar ₺"; başlık "Kalem | 2022 | 2023 | 2024"; `tr[data-kalem="revenue"]` → "Hasılat | 260 | 474 | 690"; `tr[data-kalem="ebitda"]` → "FAVÖK | – | – | –"; "Bilanço" → `total_assets` son hücre "1.250"; "Nakit akışı" → `capex` son hücre "-70"; "Çeyreklik" → başlık "Kalem | 2025 Ç2 | 2025 Ç3".

## [x] G-079: Ajanın ekranı görmesi: tarayıcı testleri ve ekran görüntüsü kontrolü

**Yapan:** Claude (ajan altyapısı ve iş akışları; ajan `.github/`'a yazamaz).

**Hedef:** Ekran görevlerinde ajan, yaptığı sayfayı gerçek bir tarayıcıda açıp test etsin ve ekran görüntüsünü onaylı taslakla karşılaştırsın. Böylece ekran görevleri de ajana verilebilir (Yağız, 29.11: "ajan görsün").

**Bitme şartı (test):**
- **Tarayıcı testleri** (`tests/tarayici/`, Playwright + Chromium):
  - Sahte veriyle çalışan yerel sunucu bir test aracıyla (fixture) başlatılır.
  - Ana ekran açılır; konsolda hata, 4xx/5xx cevap ve yakalanmamış JavaScript hatası olmaz.
  - Mum bilgisi dolar. Zaman dilimi, liste, arama ve log ölçek tıklanınca beklenen değişiklik olur.
  - Playwright ya da Chromium kurulu değilse testler atlanır (Windows'ta Yağız'ın bilgisayarı). CI'da ve ajanın iş akışında kurulu, atlanmaz.
- **Ajan:** görev `src/stratlab/web/static/` altına dokunuyorsa, testler geçtikten sonra:
  - Sayfanın ekran görüntüsü alınır (1440×900, sahte veri).
  - Görüntü; görev metni ve onaylı taslağın görüntüsüyle (`tests/tarayici/referans/`) birlikte modele gönderilir. Model, göreve göre eksik ya da bozuk görünen yerleri kısa liste olarak yazar.
  - Liste ve ekran görüntüsü öneri açıklamasına eklenir.
  - Model göreve ait bir sorun bulursa bir düzeltme turu yapılır.
  - Bu adım 1 model isteği harcar; günlük istek kalmadıysa atlanır ve öneride yazar.
- Testler: ekran adımı sadece arayüz görevlerinde çalışır; sonuç öneri açıklamasına girer; istek kalmayınca atlanır. Model sahte olarak verilir (`test_ajan.py`).

**Dokunulacak dosyalar:** `tests/tarayici/`, `.github/ajan/ajan.py`, `.github/ajan/test_ajan.py`, `.github/workflows/ajan.yml`, `.github/workflows/test.yml`, `requirements.txt`

**Kapsam dışı:**
- Piksel piksel görsel karşılaştırma.
- Telefon görünümü.
- Görünüşün son onayı (Yağız ya da Claude'da kalır).

**Örnek girdi → çıktı:** G-078 (göstergeler) önerisinin açıklamasında "Görsel kontrol: RSI paneli var, sağ ölçekte değer etiketi yok (görevde isteniyor)" ve ekran görüntüsü

## [x] G-080: Endeks listelerinin kendiliğinden güncellenmesi

**Yapan:** Claude (iş akışı ve kaynak seçimi).

**Hedef:** BIST 30, DAX 40 ya da NASDAQ-100 bileşenleri değişince `veri/semboller.csv` için kendiliğinden bir öneri açılsın (Yağız, 29.11: "olmalı").

**Bitme şartı (test):**
- `.github/kontrol/endeks_guncelle.py`:
  - Üç listeyi kaynaklardan okur (önce resmi kaynak: Borsa İstanbul, STOXX/Deutsche Börse, Nasdaq; olmazsa güvenilir ikinci kaynak). Kaynaklar `veri/semboller_kaynak.md`'ye yazılır.
  - `semboller.csv` ile karşılaştırır.
    - Giren şirkete satır eklenir ya da var olan satıra endeks etiketi eklenir.
    - Çıkan şirketin etiketi silinir; başka etiketi kalmayan hisse satırı silinir.
    - `semboller_kaynak.md`'deki tarih güncellenir.
  - **Akıl kontrolü:** BIST 30 = 30, DAX 40 = 40, NASDAQ-100 100–110 kıymet olmalı. Tutmazsa dosya değişmez, iş akışı kırmızı olur (kaynak bozulmuş olabilir).
  - Yeni şirketin Türkçe sektörü kaynaktaki sektörden bir eşleme tablosuyla bulunur. Bulunamazsa "Diğer" yazılır ve öneride belirtilir.
- `.github/workflows/endeks-guncelle.yml`: haftada bir (pazartesi) ve elle çalışır. Fark varsa `altyapi/endeks-…` dalında öneri açar; kendiliğinden birleştirmez. Öneriyi `Sembol kontrolü (gerçek veri)` iş akışı da sınar.
- Testler (`.github/kontrol/test_endeks_guncelle.py`, internetsiz, kaydedilmiş örnek sayfalarla):
  - giren, çıkan ve etiket değişen şirket,
  - akıl kontrolü,
  - sektör eşlemesi,
  - değişiklik yoksa dosya aynen kalır.

**Dokunulacak dosyalar:** `.github/kontrol/endeks_guncelle.py`, `.github/kontrol/test_endeks_guncelle.py`, `.github/workflows/endeks-guncelle.yml`, `veri/semboller_kaynak.md`

**Kapsam dışı:**
- Kendiliğinden birleştirme.
- BIST 100.
- Geçmiş bileşen listeleri.

**Örnek girdi → çıktı:** NASDAQ'ta X girdi, Y çıktı → "Endeks listeleri güncellendi (NASDAQ-100: +X, −Y)" önerisi

## Yeni hedef – sonraki görevler (taslak; ajan bunları almaz, sırayla şablona çevrilecek)

Ekranın parçaları:
- Göstergeler (G-078, G-081), saatlik zaman dilimleri (G-082) ve kendi listelerim (G-083, G-084) göreve çevrildi (30.11).
- **Gösterge parametre penceresi** (G-081'den sonra): göstergenin parametreleri düzenlenir, renk seçilir.
- **İzleme listesi 2** (G-084'ten sonra): sürükleyerek sıralama, bölüm başlıkları, son fiyat ve günlük değişim.
- **Çizim araçları 1:**
  - Çizimlerin veri biçimi ve sembol başına kaydı (API).
  - İmleç, trend çizgisi, yatay çizgi.
  - Seçme, taşıma, silme; kilitle, gizle, hepsini sil.
- **Çizim araçları 2:** Fibonacci düzeltme oranları, ölçüm (fiyat farkı, yüzde, mum sayısı), dikdörtgen, metin, paralel kanal, mıknatıs.
- **Python strateji arayüzü:** çekirdeği G-085 olarak göreve çevrildi (30.11).
- **Kodu ayrı süreçte çalıştırma ve strateji testi API'si:** G-093, G-094 olarak göreve çevrildi (01.12).
- **Strateji testi paneli:**
  - Editör, "Test et" düğmesi.
  - Metrikler ve al-tut, deflated Sharpe uyarısı; her test deneme olarak sayılır.
  - İşlem listesi (G-070), sermaye eğrisi.
  - Grafikte al/sat işareti yok (Yağız, 29.11); işlemler "İşlem listesi" sekmesinde.
- **Kayıtlı stratejilerim:** kod dosya olarak kaydedilir ve yüklenir. Toplu çalıştırma ve deneylerde kullanılır (G-072 ile).
- **Finansallar sekmesi:** API G-087, özet ve tablolar G-089 … G-092 (G-088 bölündü, 01.12). Kalan: grafikler (hasılat ve net kâr, serbest nakit akışı), sağdaki bilgi kutuları.
- **Tarayıcı sayfası:** formül koşuluyla bütün sembollerde arama (G-068 çekirdeği).
- **Yapay zeka araştırma sayfası:** aday stratejiler, deflated Sharpe, kayan pencere, final testine bir kez gönderme. Araştırma ajanı Faz 3.
- **Streamlit arayüzünü kaldırmak:** web uygulaması aynı işleri yapınca.

Giriş ve yayın (en son):
- **Hesaplar ve giriş:**
  - Davetli kullanıcılar; parola özeti, oturum çerezi.
  - Her kullanıcının kendi listeleri, çizimleri ve stratejileri.
- **Gerçek yalıtım:** kullanıcı kodu ağsız, salt okunur, CPU/bellek/süre sınırlı bir konteynerde çalışır. Site açılmadan önce şart.
- **Barındırma:** seçenekler ve aylık maliyet karşılaştırılır, Yağız seçer. Hesapları Yağız açar.

## [x] G-069: Formülle strateji

Önce G-065 bitmeli.

**Hedef:** Giriş ve çıkış koşulu formülle yazılan bir strateji backtest edilebilsin, deney tanımında kullanılabilsin ve geleceğe bakma testinden geçsin.

**Bitme şartı (test):**
- `src/stratlab/strategies/formula_strategy.py`:
  - Kayıt sistemine `"formul"` adlı strateji eklenir: `func(prices, giris, cikis, yon="uzun")`.
    - `giris` doğru olan gün pozisyon `1` (`yon="kisa"` ise `−1`).
    - `giris` yanlış ve `cikis` doğru olan gün `0`; arada önceki pozisyon korunur (kural kurucuyla aynı; giriş öncelikli).
  - Formül hatası `ValueError` olarak yükselir. Mantıksal olmayan sonuç (ör. `close + 1`) → `ValueError`.
- `strategies/__init__.py` ya da `builtin.py` bu modülü içe aktarır; `kayıt sistemi.names()` `"formul"`ü içerir.
- `tests/test_no_lookahead.py` içindeki `EXAMPLE_ARGS`'a `"formul"` için örnek eklenir. Örnek giriş: `crosses_above(close, sma(close, 20)) and rsi(close, 14) < 70`; çıkış: `close < sma(close, 20)`.
- Deney tanımında `{"name": "formul", "params": {"giris": "...", "cikis": "..."}}` çalışır (`run_experiment`). Deneme kaydında formüller `params` içinde görünür.
- Testler:
  - Elle hesaplanmış 6 günlük örnek (giriş ve çıkış günleri).
  - `yon="kisa"`.
  - Giriş ve çıkış aynı gün → giriş.
  - Mantıksal olmayan formül ve hatalı formül → `ValueError`.
  - `run_selected("AAPL", "formul", ..., params={...})` sahte kaynakla çalışır.
  - Deney motoru kaydı.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g069.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/strategies/formula_strategy.py`, `src/stratlab/strategies/builtin.py`, `tests/test_formula_strategy.py`, `tests/test_no_lookahead.py`

**Kapsam dışı:**
- Pozisyon büyüklüğü formülü (sonra).
- Arayüz (G-070).
- Çok varlıklı formül.

**Örnek girdi → çıktı:** `get("formul").func(prices, giris="close > 102", cikis="close < 101")` (kapanış 100, 103, 104, 100, 102, 103) → `[0, 1, 1, 0, 0, 1]`

## [x] G-070: Atölyenin hesapları: işlem listesi ve strateji kartları

**Hedef:** Bir stratejinin işlemleri tek tek listelensin ve formülle yazılan strateji kart olarak kaydedilip yüklensin. (29.11 akşamı daraltıldı: Streamlit sayfası yazılmaz; bu fonksiyonları yeni web arayüzünün strateji testi paneli kullanır. Bkz. KARARLAR, yeni hedef.)

**Bitme şartı (test):**
- `src/stratlab/ui/workshop.py` (saf fonksiyonlar):
  - `trade_list(prices, positions) -> pd.DataFrame`: her işlem bir satır; sütunlar `giris_tarihi`, `giris_fiyati`, `cikis_tarihi`, `cikis_fiyati`, `yon` (`uzun`/`kisa`), `getiri`, `gun`.
    - İşlem, pozisyonun 0'dan çıktığı günün kapanışında açılır; 0'a döndüğü ya da yön değiştirdiği günün kapanışında kapanır (yön değişiminde aynı gün yeni işlem açılır).
    - `getiri`: uzunda `çıkış / giriş − 1`, kısada `1 − çıkış / giriş`. `gun`: giriş ile çıkış arasındaki işlem günü sayısı.
    - Açık kalan işlemde `cikis_tarihi` ve `cikis_fiyati` boş (NaT/NaN); `getiri` ve `gun` son kapanışla.
  - `save_card(name, giris, cikis, yon, hypothesis, directory=None) -> Path`:
    - Kart `veri/stratejiler/{ad}.json` dosyasına yazılır (`STRATLAB_STRATEJI_DIR` ile değişir).
    - Kart içeriği: `{"name", "giris", "cikis", "yon", "hypothesis"}` (G-072 bu biçimi okur).
    - Ad boş ya da dosya adı olamayacak karakter içeriyorsa (`/`, `\`, `..`) `ValueError`. `yon` `uzun` ya da `kisa`.
    - Aynı ad varsa `ValueError` (üzerine yazılmaz).
    - Formüller kaydetmeden önce doğrulanır.
  - `load_cards(directory=None) -> list[dict]`.
- Testler:
  - `trade_list`: elle hesaplanmış 2 işlemli örnek (biri açık kalan).
  - Kart kaydet, yükle; aynı ad hatası; hatalı formülle kayıt hatası.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g070.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/ui/workshop.py`, `tests/test_workshop.py`

**Kapsam dışı:**
- Sayfa ya da arayüz (yeni web arayüzünde ayrı görev).
- Kartları kayıt sistemine strateji olarak kaydetmek (G-072).
- Parametre optimizasyonu (G-060).
- Paylaşma.

**Örnek girdi → çıktı:** `trade_list(prices, positions=[0, 1, 1, 0, 1])` → 2 satır; ikincisinin çıkış tarihi boş


## [x] G-072: Kendi stratejilerin her yerde: kartlar ve eklentiler toplu çalıştırmada ve deneylerde

Önce G-069 ve G-070 bitmeli.

**Hedef:** Atölyede kaydedilen strateji kartları (G-070) ve `strategies/plugins/` klasöründeki Python stratejileri, hazır 5 strateji gibi toplu çalıştırmada ve deneylerde kullanılabilsin. Bugün `--strategies all` sadece 5 sabit stratejiyi çalıştırıyor; kullanıcının kendi stratejileri gerçek veride hiç denenmiyor.

**Bitme şartı (test):**
- `src/stratlab/strategies/card_strategies.py`:
  - `load_card_strategies(directory=None) -> list[str]`: kart klasöründeki (G-070: `veri/stratejiler`, `STRATLAB_STRATEJI_DIR`) her kartı `kart:{ad}` adıyla strateji kayıt sistemine ekler ve eklenen adları döndürür.
    - Stratejinin fonksiyonu `formul` stratejisidir (G-069), kartın `giris`, `cikis` ve `yon` değerleriyle; parametresizdir (`param_specs={}`).
    - `card`: G-029 `StrategyCard` (başlık = kart adı, hipotez = kartın hipotezi, kurallar = [giriş, çıkış], kaynak = "atölye").
    - Fonksiyon tekrar çağrılabilir: `kart:{ad}` kayıtta zaten varsa ve aynı karttan geliyorsa (aynı formüller ve yön) atlanır, hata vermez. Karar kayda bakılarak verilir, modülde ayrı bir "yüklendi" listesi tutulmaz (testler kaydı geri alabilir).
    - Aynı adla farklı bir kart (ör. iki dosyada aynı `name`), hatalı formül ya da `yon` `uzun`/`kisa` dışında → `ValueError`; mesajda dosya adı geçer.
  - `runnable_strategies() -> list[str]`: parametre verilmeden çalışabilen bütün kayıtlı stratejiler (yerleşik 5 + eklentiler + kartlar), kayıt sırasıyla. Karar elle yazılmış ad listesinden değil, denemeyle verilir: strateji parametresiz olarak 300 iş günlük sahte bir fiyat tablosunda çağrılır, hata verirse dışarıda kalır. (`kural`, `formul` zorunlu parametre istediği; `kombinasyon` boş üye listesiyle hata verdiği için düşer. İmzaya bakmak yetmez: `kombinasyon`'un bütün parametrelerinin varsayılanı var.)
- `src/stratlab/batch.py`: `--strategies all` önce eklentileri (`load_plugins`) ve kartları yükler, sonra `runnable_strategies()`'i çalıştırır. `--strategies kart:ad` tek kartı çalıştırır.
- `src/stratlab/experiments/spec.py`: `validate_spec` kartları da yükler; `{"name": "kart:ad"}` deney tanımı çalışır.
- Testler (geçici kart klasörü ve sahte kaynak):
  - Kart kayıtta; pozisyonları `formul` stratejisinin aynı formüllerle verdiği pozisyonla aynı.
  - `run_batch(..., strategies="all")` kartı ve geçici bir eklenti stratejisini de çalıştırıp `runs` tablosuna yazar; `kural`/`kombinasyon`/`formul` çalıştırılmaz.
  - `kart:ad` ile deney (`run_experiment`).
  - Tekrar yükleme hata vermez; hatalı formüllü kart ve ad çakışması `ValueError`.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g072.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/strategies/card_strategies.py`, `src/stratlab/batch.py`, `src/stratlab/experiments/spec.py`, `tests/test_card_strategies.py`

**Kapsam dışı:**
- Gerçek veri kontrolü iş akışı (`.github/kontrol/gercek_veri.py`): ajan `.github/`'a yazamaz; Claude bu görevden sonra `runnable_strategies()`'e bağlar.
- Karşılaştırma ve atölye sayfalarında kart listesi (atölye kartları zaten yükleyebiliyor).
- Kart silme ve düzenleme.

**Örnek girdi → çıktı:** `veri/stratejiler/rsi_dip.json` (`{"name": "rsi_dip", "giris": "rsi(close, 14) < 30", "cikis": "rsi(close, 14) > 50", "yon": "uzun", "hypothesis": "..."}`) → `load_card_strategies()` → `["kart:rsi_dip"]`; `python -m stratlab.batch --strategies all` çalıştırmasında `kart:rsi_dip` satırları

## [x] G-067: İzleme listelerinin kaydı

**Hedef:** Kullanıcının sembol listeleri (izleme listesi) kaydedilsin, düzenlensin ve silinsin. (29.11 akşamı daraltıldı: Streamlit'te çoklu grafik sayfası yazılmaz; listeleri yeni web arayüzünün sağ paneli kullanır. Bkz. KARARLAR, yeni hedef.)

**Bitme şartı (test):**
- `src/stratlab/ui/watchlists.py`:
  - İzleme listeleri `veri/izleme_listeleri.json` dosyasında tutulur (`STRATLAB_IZLEME_DOSYASI` ile değişir): `{ad: [sembol, ...]}`.
  - Fonksiyonlar: `load_watchlists()`, `save_watchlist(name, symbols)`, `delete_watchlist(name)`.
  - Sembol listede (G-062) yoksa `ValueError`.
  - Boş ad → `ValueError`.
  - Kayıt atomiktir (geçici dosya + ad değiştirme).
  - Hazır listeler (dosyada olmasa da görünür, silinemez): `BIST30`, `DAX40`, `NASDAQ100`, `Emtia` (`select_symbols` ile).
  - `grid_layout(n, columns=3) -> list[list[int]]`: n grafiğin satır/sütun yerleşimi.
- Testler:
  - Kaydet–yükle–sil.
  - Bilinmeyen sembol ve boş ad hataları.
  - Hazır listeler silinemez.
  - `grid_layout(7, 3)` → `[[0, 1, 2], [3, 4, 5], [6]]`.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g067.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/ui/watchlists.py`, `tests/test_watchlists.py`

**Kapsam dışı:**
- Sayfa ya da arayüz (yeni web arayüzünde ayrı görev).
- Grafikler arası imleç senkronizasyonu.
- Fiyat alarmları.
- Canlı veri.

**Örnek girdi → çıktı:** `save_watchlist("Bankalar", ["GARAN.IS"])` → `load_watchlists()["Bankalar"] == ["GARAN.IS"]`

## [x] G-057: Açığa satış ödünç maliyeti; işlem seçeneklerinin hesaplara bağlanması

Önce G-056 bitmeli.

**Hedef:** Açık pozisyon (p < 0) taşındığı her gün ödünç maliyeti ödesin. İşlem zamanı (`execution`) ve ödünç maliyeti toplu çalıştırmada ve deney tanımında seçilebilsin, kaydedilsin.

**Bitme şartı (test):**
- `run_backtest(..., borrow_bps=0.0)`: `borrow_bps` yıllık baz puandır.
  - Gün i'de taşınan pozisyon `p` ise (`close`'da `p_{i-1}`, `next_open`'da gün içi `s_{i-1}`) sermaye ayrıca `1 − max(−p, 0) · borrow_bps / 10000 · takvim_günü / 365` ile çarpılır. takvim_günü: gün i ile önceki işlem günü arasındaki takvim günü sayısı.
  - `borrow_bps=0` → sonuç eskisiyle bit bit aynı. `borrow_bps < 0` → `ValueError`.
- `run_selected(..., borrow_bps=0.0)` motora geçirir.
- `run_batch(..., execution="close", borrow_bps=0.0)`:
  - Komut satırında `--islem kapanis|acilis` (`acilis` = `next_open`) ve `--odunc-bps`.
  - `runs` tablosuna `execution` (TEXT) ve `borrow_bps` (REAL) sütunları eklenir; eski veritabanlarına sütun eklenir.
- Deney tanımına `execution` (`"close"` ya da `"next_open"`, varsayılan `"close"`) ve `borrow_bps` (≥ 0, varsayılan `0.0`) alanları eklenir. `validate_spec` denetler; `run_experiment` `run_selected`'e geçirir.
- `tests/test_experiments.py`'deki varsayılan tanım testine yeni iki alan eklenir (test zayıflatılmaz).
- Testler:
  - Düz fiyatta hep −1 pozisyonla 1 yılda (365 takvim günü, iş günleri) sermaye ≈ ∏(1 − b·g/365) ve 1'den küçük.
  - Uzun pozisyon etkilenmez.
  - `borrow_bps=0` bit bit aynı.
  - `--islem acilis --odunc-bps 50` ile kaydedilen çalıştırmada sütunlar `next_open` ve `50.0`.
  - Deney tanımı varsayılanları ve yanlış değerde `ValueError`.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g057.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/engine/backtest.py`, `src/stratlab/ui/logic.py`, `src/stratlab/batch.py`, `src/stratlab/results/db.py`, `src/stratlab/experiments/spec.py`, `src/stratlab/experiments/runner.py`, `tests/test_borrow_and_options.py`, `tests/test_experiments.py`

**Kapsam dışı:**
- Arayüz (`ui/app.py`).
- Kayan pencere.
- Varlığa göre değişen ödünç oranı.
- Açığa satış gelirinin faizi.

**Örnek girdi → çıktı:** `python -m stratlab.batch --tickers AAPL --strategies macd --start 2015-01-01 --islem acilis --odunc-bps 50` → kaydedilen satırda `execution = "next_open"`, `borrow_bps = 50.0`

## [x] G-058: Döviz çevirimi (sonuçları USD bazında ölçmek)

**Hedef:** TL ve EUR varlıkların sonuçları USD bazında da ölçülebilsin. Bugün BIST sonuçları nominal TL'de ve piyasalar birbiriyle karşılaştırılamıyor.

**Bitme şartı (test):**
- `src/stratlab/data/fx.py`:
  - `FX_TICKERS = {"TRY": "TRY=X", "EUR": "EURUSD=X"}`. `TRY=X` 1 USD'nin TL fiyatıdır, `EURUSD=X` 1 EUR'nun USD fiyatıdır.
  - `usd_per_unit(currency, index, start, end, source=None, cache_dir=None) -> pd.Series`: verilen günler için 1 birim yerel paranın USD değeri.
    - USD → hep 1.0. TRY → `1 / TRY=X kapanışı`. EUR → `EURUSD=X kapanışı`.
    - Kur, `load_prices` ile yüklenir ve `index`'e o güne kadarki son değerle (geçmişten ileri doldurma, geleceğe bakmadan) hizalanır.
    - İlk günler için kur yoksa ya da para birimi bilinmiyorsa `ValueError`.
  - `to_usd(close, currency, start, end, source=None, cache_dir=None) -> pd.Series`: `close × usd_per_unit`.
- `run_selected(..., base_currency="local")`, `base_currency="USD"` iken:
  - Pozisyonlar yerel fiyatlarla hesaplanır (strateji yerel varlığı işler).
  - Backtest ve al-tut USD'ye çevrilmiş kapanışla yapılır. `next_open` seçilmişse açılış da çevrilir.
  - Nakit getirisi USD faiziyle hesaplanır (`load_rates("USD")`).
  - Sonuca `"base_currency"` eklenir; `"cash_currency"` USD olur.
- Testler (sahte kaynak, ticker'a göre ayrı veri):
  - TL fiyatı sabit 100 ve USD/TRY 10'dan 20'ye çıkıyor → USD bazında al-tut getirisi −%50.
  - Kurun olmadığı günde (tatil) önceki günün kuru kullanılır.
  - Kur serisinde gelecekteki bir değeri değiştirmek bugünün USD fiyatını değiştirmez.
  - USD varlıkta `base_currency="USD"` sonucu `"local"`la bit bit aynı.
  - Kur başlangıçta yoksa `ValueError`.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g058.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/data/fx.py`, `src/stratlab/ui/logic.py`, `tests/test_fx.py`

**Kapsam dışı:**
- Toplu çalıştırma ve deney tanımına bağlamak (sonra ayrı görev).
- Enflasyona göre reel getiri (TÜİK verisi gerekiyor; ayrı görev).
- Arayüz.

**Örnek girdi → çıktı:** `to_usd(pd.Series([100.0, 100.0]), "TRY", ...)` (USD/TRY 10 → 20) → `[10.0, 5.0]`

## [x] G-059: Çok varlıklı portföy motoru

**Hedef:** Birden çok varlığa ağırlık veren stratejiler ve eşit ağırlıklı al-tut ölçütü backtest edilebilsin. Literatürde en çok tekrar edilen sistematik bulgular portföy düzeyindedir.

**Bitme şartı (test):**
- `src/stratlab/engine/portfolio.py`:
  - `align_closes(frames: dict[str, pd.DataFrame]) -> pd.DataFrame`: varlık başına fiyat tablolarından kapanışları ortak tarih ekseninde (bütün günlerin birleşimi) tek tabloya dizer.
    - Bir varlığın piyasasının kapalı olduğu günde (tatil) önceki kapanış ileri doldurulur; o gün getiri 0 olur.
    - Varlığın ilk verisinden önceki günler NaN kalır (geriye doldurma yok).
  - `run_portfolio(closes, weights, cost_bps=0.0) -> pd.DataFrame` (`returns`, `equity`):
    - `weights`: aynı tarih ve sütunlarla hedef ağırlıklar. t kapanışında kurulur, t+1 getirisine uygulanır (`run_backtest`'teki gibi).
    - Gün i getirisi = Σ_j w_{i−1,j} · r_{i,j}. Kalan 1 − Σ|w| nakittir (getirisi 0).
    - Maliyet: `cost_bps / 10000 · Σ_j |w_{i,j} − w_{i−1,j}|`; 0. gün nakitten ilk ağırlıklara geçiş.
    - Fiyatı NaN olan varlığa ağırlık verilirse, herhangi bir günde Σ|w| > 1 ise ya da ağırlıklar −1…1 dışındaysa `ValueError`.
  - `equal_weight(closes) -> pd.DataFrame`: her gün fiyatı olan varlıklar arasında eşit ağırlık (Σ = 1); fiyatı henüz olmayan varlığa 0.
  - `strategy_weights(frames, strategy, params=None) -> pd.DataFrame`: her varlıkta kayıt sistemindeki stratejinin pozisyonu (yerel fiyat tablosuyla hesaplanır), varlık sayısına bölünür (eşit risk bütçesi değil, eşit sermaye).
- Testler:
  - İki varlık, 3 günlük elle hesaplanmış örnek.
  - Tek varlık ve ağırlık hep 1 → `run_backtest` sonucuyla aynı (göreli fark < 1e-12).
  - Bir varlığın tatil gününde NaN çıkmaz ve o varlığın getirisi 0.
  - Geç başlayan varlık başlayana kadar ağırlık almaz.
  - Aynı iki varlığın eşit ağırlıklı portföyü tek varlığın al-tut'una eşit.
  - Hata durumları.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g059.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/engine/portfolio.py`, `tests/test_portfolio.py`

**Kapsam dışı:**
- Para birimi çevirimi: çağıran USD'ye çevrilmiş kapanış verir (G-058 `to_usd`).
- Nakit getirisi.
- Fiyat kaymasıyla ağırlıkların kayması (her gün hedef ağırlığa dönüldüğü varsayılır).
- Arayüz, toplu çalıştırma.
- Portföy düzeyindeki yeni stratejiler (sonraki görevler).

**Örnek girdi → çıktı:** `run_portfolio(closes={"A": [100, 110], "B": [100, 90]}, weights=[[0.5, 0.5], [0.5, 0.5]])["equity"]` → `[1.0, 1.0]`

## [x] G-060: Parametre taraması ve optimizasyonlu kayan pencere

Önce G-055 bitmeli.

**Hedef:** Her eğitim penceresinde en iyi parametre seçilsin, sadece sonraki (görülmemiş) pencerede ölçülsün ve denenen her kombinasyon deneme sayısına girsin. Bugün parametreler elle sabit ve aynı veride seçilip ölçülme riski var.

**Bitme şartı (test):**
- `src/stratlab/validation/sweep.py`:
  - `DEFAULT_GRIDS`: 5 klasik strateji için küçük ızgaralar:
    - `ma_crossover`: fast [10, 20, 50], slow [100, 150, 200], ma_type [sma, ema]
    - `rsi_reversion`: window [7, 14, 21], low [20, 30], high [70, 80]
    - `momentum_12_1`: lookback [126, 252], skip [5, 21]
    - `bollinger_breakout`: window [10, 20, 40], k [1.5, 2.0, 2.5]
    - `macd`: fast [8, 12], slow [21, 26], signal [5, 9]
  - `param_grid(strategy, grid=None) -> list[dict]`: ızgaranın bütün kombinasyonları, sabit sırada. `fast` ve `slow` birlikte varsa `fast < slow` olmayanlar atlanır. Her kombinasyon stratejinin `param_specs` sınırları içinde olmalı (değilse `ValueError`).
  - `OptimizedModel(strategy, grid, cost_bps=10.0)` (G-050 `Model` arayüzü):
    - `fit(train_prices)`: her kombinasyonu sadece eğitim verisinde backtest eder ve Sharpe'ı en yüksek olanı döndürür. Eşitlikte ızgara sırasında ilk; Sharpe NaN olanlar en kötü sayılır.
    - `positions` kayıt sistemindeki stratejiyi çağırır.
    - Denenen kombinasyon sayısını `trials` alanında toplar.
  - `optimized_walk_forward(prices, strategy, splits, grid=None, cost_bps=10.0, db_path=None, ticker=None) -> dict`: `walk_forward` sonucu + `"trials"` (pencere sayısı × kombinasyon sayısı). `db_path` verilirse her (pencere, kombinasyon) için `log_trial(..., source="tarama", period="gelistirme")`.
- Testler (sahte veri):
  - Kısa ortalamanın açıkça daha iyi olduğu sentetik veride `fit` beklenen parametreyi seçer.
  - Test penceresindeki fiyatları değiştirmek o pencerenin seçilen parametresini değiştirmez (sadece eğitimi görür).
  - `trials` ve veritabanındaki `tarama` denemesi sayısı = pencere × kombinasyon.
  - `fast >= slow` kombinasyonları atlanır.
  - Sınır dışı ızgara `ValueError`.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g060.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/validation/sweep.py`, `tests/test_sweep.py`

**Kapsam dışı:**
- Komut satırı ve arayüz.
- Paralel çalıştırma.
- Final dönemi (tarama sadece geliştirme döneminde).
- Bayesçi optimizasyon.

**Örnek girdi → çıktı:** `len(param_grid("macd"))` → `8`; 5 pencerelik `optimized_walk_forward(..., "macd", ...)["trials"]` → `40`

## Web ekranı, araştırma ajanı ve sadeleştirme (01–06.12.2026)

G-084 ertelendi; yerine küçültülmüş G-105 yapıldı. G-095 … G-109'u Claude yaptı.

## [x] G-061: Sharpe farkının anlamlılık testi

Sıra (2026-12-01, Yağız: önce gerekli işler): çekirdek doğrulama olduğu için G-084'ten sonra, web ekranı görevlerinden (G-093, G-094) önce.

**Hedef:** Bir stratejinin Sharpe oranının al-tut'unkinden yüksek olmasının şans olup olmadığı ölçülsün. G-035'teki deflated Sharpe getiri farkını ölçüyor; riski yarıya indirip biraz az kazanan strateji o testte kaybediyor.

**Bitme şartı (test):**
- `src/stratlab/validation/sharpe_test.py`: `sharpe_diff_test(ret_a, ret_b, n_boot=2000, block=None, seed=0) -> dict`.
  - Girdi: aynı tarihli günlük getiri serileri.
  - Döner:
    - `diff`: yıllık Sharpe A − B (√252 ile).
    - `p_value`: iki yönlü.
    - `ci_low`, `ci_high`: %95 güven aralığı.
    - `block`: kullanılan blok uzunluğu.
  - Yöntem: eşleştirilmiş dairesel blok önyükleme (Ledoit ve Wolf 2008'deki gibi iki seriden aynı bloklar). Blok uzunluğu verilmezse `max(1, round(n ** (1/3)))`.
    - p değeri: merkezlenmiş önyükleme farklarının (Δ*_b − Δ̂) mutlak değeri |Δ̂|'ye eşit ya da büyük olanların oranı.
    - Güven aralığı: Δ*'ın %2,5 ve %97,5 yüzdelikleri.
  - Aynı `seed` aynı sonucu verir. Uzunluk ya da tarih farklıysa, 30 günden azsa ya da NaN varsa `ValueError`. Standart sapması 0 olan seri → `diff` NaN, `p_value` 1.0.
- Testler:
  - Aynı iki seri → `diff` 0, `p_value` 1.0.
  - A = B + sabit günlük %0,1 (aynı gürültü, 1000 gün) → `p_value` < 0,01 ve güven aralığı 0'ı içermez.
  - Aynı dağılımdan 20 bağımsız çift (sabit tohumlar) → `p_value` < 0,05 olan çift sayısı ≤ 3.
  - Aynı tohum → aynı sonuç.
  - Hata durumları.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g061.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/validation/sharpe_test.py`, `tests/test_sharpe_test.py`

**Kapsam dışı:** Karşılaştırma sayfasına ve toplu çalıştırmaya eklemek (sonra ayrı görev); çoklu test düzeltmesi.

**Örnek girdi → çıktı:** `sharpe_diff_test(r, r)` → `{"diff": 0.0, "p_value": 1.0, ...}`

## [ertelendi] G-084: Web ekranı: sağ panelde kendi listelerim

Yerine küçültülmüş G-105 yapıldı (2026-12-05). Ertelendi (2026-12-01, Claude; Yağız: önce gerekli işler): ajan taslakta (taslak/G-084) `app.js`'yi baştan yazıp var olan web ekranı özelliklerini bozdu (finansal tablolar ve gösterge menüsü tarayıcı testleri düştü). Yeniden açılırken görev küçültülmeli ve `app.js`'de sadece liste paneli değişmeli; taslak kullanılmamalı.

Önce G-083 bitmeli.

**Hedef:** Sağ panelde hazır listelerin yanında kendi listeler oluşturulsun; sembol eklenip çıkarılsın, liste silinsin.

**Bitme şartı (test):**
- `#liste-secimi`: hazır listelerden (G-075) sonra kullanıcının listeleri (`/api/watchlists`'te `builtin: false` olanlar) ve "+ Liste" düğmesi (`#yeni-liste`).
  - Tıklanınca ad alanı açılır (`input#yeni-liste-adi`, Enter ile kaydeder, Esc ile kapanır). Boş ad kabul edilmez.
  - `prompt()`, `alert()`, `confirm()` kullanılmaz (tarayıcı testlerini kilitler).
- Kullanıcı listesi seçiliyken:
  - `#listeye-ekle` ("Grafikteki sembolü ekle"): o an grafikteki sembolü ekler; zaten varsa bir şey olmaz.
  - Her satırda `button[data-cikar="<sembol>"]` (×): sembolü listeden çıkarır.
  - `#listeyi-sil`: iki adımlı onay (ilk tıklamada düğme metni "Emin misin?" olur, ikincisi siler).
- Hazır listelerde bu düğmeler yok.
- Her değişiklik hemen `PUT`/`DELETE` ile kaydedilir. Hata olursa `#durum`'da Türkçe mesaj ve liste eski hâline döner.
- Seçili liste `localStorage`'da (`stratlab.secili_liste`); sayfa yenilenince o liste açılır.
- `lists.js`: `mergeLists(builtinLists, userLists)` → hazır listeler + kullanıcı listeleri (ekran sırası); birim testleri `tests/js/lists.test.mjs`'e.
- `tests/tarayici/sunucu.py`: `RunningServer` geçici bir izleme dosyası kullanır (`STRATLAB_IZLEME_DOSYASI`; testten sonra eski değer geri konur).
- Tarayıcı testleri (`tests/tarayici/test_listelerim.py`): liste oluştur; grafikteki sembolü ekle; çıkar; sayfa yenilenince liste ve seçim duruyor; iki adımlı silme; boş ad reddi; hazır listede düğmeler yok; konsol hatası yok.

**Dokunulacak dosyalar:** `src/stratlab/web/static/index.html`, `src/stratlab/web/static/js/app.js`, `src/stratlab/web/static/js/lists.js`, `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/css/app.css`, `tests/js/lists.test.mjs`, `tests/tarayici/sunucu.py`, `tests/tarayici/test_listelerim.py`

**Kapsam dışı:** Sürükleyerek sıralama, bölüm başlıkları, son fiyat ve günlük değişim (sonraki görev).

**Örnek girdi → çıktı:** "+ Liste" → "Bankalar" yazılıp Enter → panelde "Bankalar" seçili ve boş; GARAN grafikteyken "Grafikteki sembolü ekle" → listede GARAN.

## [x] G-093: Python stratejisini ayrı süreçte, sınırlarla çalıştırma

**Hedef:** Ekranda yazılan Python stratejisi (G-085) sunucunun kendi sürecinde değil, ayrı bir süreçte; zaman ve bellek sınırıyla ve sadece izinli içe aktarmalarla çalışsın. Sonsuz döngü ya da hatalı kod sunucuyu kilitlemesin. Bu bir kaza önleyicidir, güvenlik değildir (KARARLAR 29.11: gerçek yalıtım sitenin açılış şartı, ayrı iş).

**Bitme şartı (test):**
- `src/stratlab/strategies/sandbox.py`:
  - `ALLOWED_IMPORTS = ("math", "statistics", "numpy", "pandas")`.
  - `check_code(code)`: kod çalıştırılmadan önce `ast` ile denetlenir:
    - Sözdizimi hatası → `ValueError`, mesajda "satır" ve satır numarası (G-085 ile aynı).
    - `import x` / `from x import y`: `x`'in ilk parçası izinli değilse → `ValueError("İzin verilmeyen içe aktarma: x (izinli: math, statistics, numpy, pandas)")`.
    - `__import__`, `eval`, `exec`, `open`, `compile`, `importlib` adı kodda geçerse → `ValueError("İzin verilmeyen ad: …")`.
  - `run_strategy_code(code, prices, params=None, timeout=10.0, memory_mb=1024) -> dict`:
    - Önce `check_code`. Sonra kod `multiprocessing`'in `spawn` bağlamıyla ayrı bir süreçte `compile_strategy` (G-085) ile derlenir ve çalışır; fiyat tablosu ve sonuç süreçler arasında `Pipe` ile gider.
    - Döner: `{"name", "params" (varsayılanlar + verilenler), "direction", "positions" (pd.Series), "lookahead" (lookahead_dates'in sonucu)}`.
    - `timeout` saniyede cevap yoksa süreç öldürülür → `ValueError("Strateji … saniyede bitmedi (zaman sınırı).")`.
    - Bellek: alt süreçte `resource.setrlimit(RLIMIT_AS, memory_mb MB)` (pandas ve numpy içe aktarıldıktan sonra). `resource` yoksa (Windows) bellek sınırı uygulanmaz, zaman sınırı uygulanır. Bellek aşılırsa → `ValueError`, mesajda "bellek". Not: `PythonStrategy.signals` hataları `ValueError`'a sarar; `MemoryError` hata zincirinde (`__context__`/`__cause__`) aranmalı.
    - Stratejinin kendi hataları (bilinmeyen gösterge vb.) aynı Türkçe mesajla `ValueError` olarak döner. Alt süreç beklenmedik kapanırsa `ValueError` (mesajda çıkış kodu).
    - Bir hatadan sonra sonraki çağrılar normal çalışır.
- `src/stratlab/web/masaustu.py`: Windows programı (PyInstaller) alt süreç başlatabilsin diye `run()`'ın başında `multiprocessing.freeze_support()`.
- Testler (`tests/test_sandbox.py`; ayrıca `tests/test_masaustu.py`'ye `freeze_support` çağrısının testi): her madde.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g093.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/strategies/sandbox.py`, `src/stratlab/web/masaustu.py`, `tests/test_sandbox.py`, `tests/test_masaustu.py`

**Kapsam dışı:** Web API ve ekran (G-094 ve sonrası). Gerçek yalıtım (ağsız, salt okunur konteyner). `python_strategy.py`'yi değiştirmek.

**Örnek girdi → çıktı:** `run_strategy_code("import os\n…", fiyatlar)` → `ValueError: İzin verilmeyen içe aktarma: os (izinli: math, statistics, numpy, pandas)`; `while True: pass` içeren strateji, `timeout=3` → 3 saniye sonra `ValueError: … (zaman sınırı)`.

## [x] G-094: Web API: strateji testi

Önce G-093 bitmeli.

**Hedef:** Ekranda yazılan Python stratejisi seçili sembolde test edilsin: metrikler, al-tut karşılaştırması, sermaye eğrileri, işlem listesi ve geleceğe bakma uyarısı tek istekte gelsin; her test deneme olarak sayılsın (aşırı uyum koruması).

**Bitme şartı (test):**
- `create_app(..., results_db=None)`: deneme veritabanı; verilmezse `STRATLAB_SONUC_DB` ya da `results/sonuclar.sqlite`.
- `POST /api/strategy/test`, JSON gövde `{"code", "symbol", "timeframe": "1d", "params": {}, "cost_bps": 10.0}`:
  - Fiyatlar `/api/candles` ile aynı depodan ve aynı yenilemeyle (`read_or_download`). Bilinmeyen sembol → 404. Şimdilik sadece `1d`; başka zaman dilimi → 400, mesajda "günlük".
  - Strateji `run_strategy_code` (G-093) ile çalışır; `ValueError` → 400, `detail` = mesaj.
  - Backtest `run_backtest(kapanış, pozisyonlar, cost_bps)`; al-tut `run_buy_and_hold(kapanış, cost_bps=…)` (aynı maliyet). Nakit getirisi bu görevde yok.
  - Cevap:
    - `name`, `params`, `direction`, `warning` (veri yenilenemediyse, mum API'sindeki gibi).
    - `metrics`: `total_return`, `annual_return`, `annual_volatility`, `sharpe`, `max_drawdown`, `trades`, `hit_rate` (beş sermaye metriği `stratlab.metrics.equity_metrics(sermaye)` ile tek çağrıda; `trades`/`hit_rate`: `trade_count`, `hit_rate`). `benchmark`: `total_return`, `sharpe`, `max_drawdown` (`equity_metrics`'ten).
    - `equity` ve `benchmark_equity`: `[{time, value}]`, `time` mum API'sindeki gibi UNIX saniyesi.
    - `trades`: `workshop.trade_list` (G-070) satırları; tarihler `YYYY-AA-GG`, boş değerler `null`.
    - `lookahead`: geleceğe bakan günler `YYYY-AA-GG` listesi (boşsa geleceğe bakmıyor).
    - `trials`: bu test dahil, ekrandan yapılan deneme sayısı.
  - Her başarılı test `log_trial(..., source="ekran", period="gelistirme", strategy="python:<ad>")` ile kaydedilir.
- Güvenlik (KARARLAR 29.11, kod çalıştıran istek): istek sadece kendi sayfamızdan kabul edilir, yoksa 403 ve hiçbir şey çalışmaz:
  - `Host` başlığının adı `127.0.0.1` ya da `localhost` olmalı (DNS yeniden bağlama).
  - `Origin` varsa `http://127.0.0.1:<aynı port>` ya da `http://localhost:<aynı port>` olmalı; `null` ya da başka site → 403.
  - JSON olmayan gövde (form) → 400, 415 ya da 422.
- Testler (`tests/test_web_api.py`'ye; `TestClient(app, base_url="http://127.0.0.1:8000")`, sahte kaynak, geçici veritabanı): her madde.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g094.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/web/app.py`, `tests/test_web_api.py`

**Kapsam dışı:** Ekran (strateji testi paneli, sonraki görev). Saatlik veride test. Nakit getirisi, deflated Sharpe (panelde deneme sayısıyla uyarı). Kodu kaydetme.

**Örnek girdi → çıktı:** `POST /api/strategy/test` `{"code": "<ortalama üstü stratejisi>", "symbol": "THYAO.IS", "params": {"pencere": 10}}` (kendi sayfamızdan) → 200, `{"name": "Ortalama üstü", "metrics": {...}, "equity": [...], "trades": [...], "lookahead": [], "trials": 1, ...}`; aynı istek `Origin: https://kotu.example` ile → 403.

## [x] G-095: Web ekranı: strateji testi paneli

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz.

**Hedef:** Ekranın altındaki panelde Python stratejisi yazılıp seçili sembolde test edilsin: metrikler ve al-tut karşılaştırması, Sharpe farkı testi (G-061), deneme sayısı uyarısı, sermaye eğrileri ve işlem listesi. Test, sabit final sınırına (G-045) uyar: varsayılan geliştirme dönemi; final dönemi uyarıyla seçilir ve "final" denemesi sayılır.

**Bitme şartı (test):**
- API (`POST /api/strategy/test`, G-094'e ek):
  - Gövdede `period`: `"gelistirme"` (varsayılan) ya da `"final"`; başka değer → 400.
  - Dönem `split_holdout(fiyatlar, cutoff=holdout_start())` ile ayrılır. Geliştirmede kod sadece geliştirme verisinde çalışır. Finalde pozisyonlar bütün veriden hesaplanır (göstergelerin ısınması için), sonra final günlerine kesilir. Dönemde veri yoksa → 400.
  - Deneme `period` ile kaydedilir; `trials` o dönemin ekran denemesi sayısıdır.
  - Cevaba eklenenler: `period`, `cutoff` (final sınırı, YYYY-AA-GG), `sharpe_test` (strateji ve al-tut günlük getirileriyle `sharpe_diff_test`: `diff`, `p_value`; 30 günden kısa veride `null`).
- Ekran (`strategy.js`):
  - "Python kodu" sekmesi: kod alanı (örnek stratejiyle açılır, Tab dört boşluk ekler, kod tarayıcıda saklanır), dönem seçimi (finalde uyarı), maliyet (bps), "Test et".
  - "Strateji testi" sekmesi: metrik tablosu (strateji ve al-tut), Sharpe farkı ve p değeri, deneme sayısı uyarısı, geleceğe bakma uyarısı, sermaye eğrileri (strateji ve al-tut).
  - "İşlem listesi" sekmesi: işlemler tablosu. Grafikte al/sat işareti yok (Yağız, 29.11).
  - Hata (ör. sözdizimi) panelde Türkçe mesajla görünür; sayfa çökmez.
- Testler: `tests/test_web_api.py` (API maddeleri), `tests/tarayici/test_strateji_paneli.py` (ekran maddeleri).

**Dokunulacak dosyalar:** `src/stratlab/web/app.py`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/static/js/app.js` (sadece paneli başlatan satırlar), `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/js/strategy.js` (yeni), `tests/test_web_api.py`, `tests/kabul/test_kabul_g094.py` (final sınırı ayarı), `tests/tarayici/sunucu.py` (geçici deneme veritabanı), `tests/tarayici/test_strateji_paneli.py` (yeni).

**Kapsam dışı:** Kodu dosya olarak kaydetme ("Kayıtlı stratejilerim"). Saatlik veride test. Parametre giriş kutuları. Grafikte işlem işaretleri.

**Örnek girdi → çıktı:** Örnek stratejiyle "Test et" → "Strateji testi" sekmesi açılır; tabloda Sharpe satırında strateji ve al-tut değerleri, altında "Al-tut'a göre Sharpe farkı … (p = 0,43)" ve "Bu dönemde ekrandan 3 deneme yapıldı" yazar.

## [x] G-096: Web ekranı: çizim araçları 1 (trend çizgisi, yatay çizgi)

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz.

**Hedef:** Grafiğe trend çizgisi ve yatay çizgi çizilebilsin; çizimler seçilip taşınabilsin, silinebilsin; hepsi kilitlenip gizlenebilsin, hepsi silinebilsin. Çizimler sembol başına kaydedilir ve sayfa yeniden açılınca, başka zaman diliminde de yerinde durur.

**Bitme şartı (test):**
- Veri biçimi ve kayıt (`stratlab/ui/drawings.py`):
  - Çizim: `{"id", "type": "trend" | "yatay", "points": [{"time": UNIX saniyesi, "price"}], "color": "#rrggbb"}`; trend 2, yatay 1 nokta.
  - `load_drawings(sembol)` ve `save_drawings(sembol, çizimler)`: `veri/cizimler.json` (`STRATLAB_CIZIM_DOSYASI` ile değişir), sembol başına liste. Hatalı çizim → `ValueError`; en fazla 500 çizim; boş liste sembolü dosyadan siler.
- API: `GET /api/drawings?symbol=` → `{"symbol", "drawings"}`; `PUT /api/drawings?symbol=` gövde `{"drawings": [...]}`; bilinmeyen sembol 404, hatalı çizim 400; `PUT` sadece kendi sayfamızdan (`check_own_page`).
- Ekran (`drawings.js`, `drawing-geometry.js`):
  - Sol araç çubuğunda İmleç, Trend çizgisi, Yatay çizgi; altta Kilitle, Gizle, Hepsini sil (iki kez basınca).
  - Trend: iki tıklama (ilki başlangıç, ikincisi bitiş; arada önizleme). Yatay: tek tıklama. Çizimden sonra araç İmleç'e döner. Noktalar mumun zamanına oturur, fiyat serbest. Esc çizimi iptal eder.
  - İmleçle çizime tıklayınca seçilir (uçlarında tutamaçlar). Gövdesinden sürükleyince taşınır, ucundan sürükleyince o uç taşınır. Delete ya da Backspace seçili çizimi siler. Çizim sürüklerken grafik kaymaz; boş yerde grafik eskisi gibi kayar.
  - Kilitliyken çizimler taşınmaz ve silinmez; gizliyken görünmez ve seçilmez.
  - Yatay çizginin fiyatı fiyat ekseninde etiketle görünür.
  - Zaman ↔ grafik konumu dönüşümü saf fonksiyonlardır (`timeToLogical`, `logicalToTime`; verinin dışındaki zamanlar son adımla uzatılır) ve Node ile test edilir.
- Testler: `tests/test_drawings.py`, `tests/js/drawings.test.mjs`, `tests/tarayici/test_cizim_araclari.py`.

**Dokunulacak dosyalar:** `src/stratlab/ui/drawings.py` (yeni), `src/stratlab/web/app.py`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/static/js/app.js` (sadece başlatma ve veri yüklenince bildirme satırları), `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/js/drawings.js` (yeni), `src/stratlab/web/static/js/drawing-geometry.js` (yeni), `tests/conftest.py` (geçici çizim dosyası), testler.

**Kapsam dışı:** Çizim araçları 2 (Fibonacci, ölçüm, dikdörtgen, metin, paralel kanal, mıknatıs). Renk ve kalınlık seçimi. Göstergelerin alt bölmelerine çizim. Dokunmatik ekran. Geri al.

**Örnek girdi → çıktı:** Trend çizgisi aracı, 12.03.2024 mumunda 140 ve 18.06.2024 mumunda 150'ye tıklama → `PUT /api/drawings?symbol=THYAO.IS` `{"drawings": [{"type": "trend", "points": [{"time": 1710201600, "price": 140}, {"time": 1718668800, "price": 150}], ...}]}`; sayfa yeniden açılınca çizgi aynı yerde.

## [x] G-097: Araştırma ajanı çekirdeği: aday değerlendirme ve araştırma döngüsü

**Yapan:** Claude (Yağız onayı, 05.12: araştırma bilgisayarda çalışır, adaylar Python kodudur). Ajan bu görevi almaz.

**Hedef:** Bir araştırma isteği için aday Python stratejileri sırayla değerlendirilsin ve kaydedilsin. Her aday bir varlık evreninde (ör. BIST 30) sadece geliştirme döneminde test edilir. Bakılanlar: geleceğe bakma, eşit ağırlıklı portföy olarak al-tut'a karşı sonuç, kayan pencere, iki kat maliyet ve deflated Sharpe (bütün araştırma denemeleri sayılır). Final dönemi her aday için bir kez açılır. Adayları yazan dil modeli bu görevde yok; arayüzü (`Proposer`) ve testler için sahte modeli var.

**Bitme şartı (test):**
- `sandbox.run_strategy_code_many(kod, {sembol: fiyatlar}, ...)`: kod tek alt süreçte bütün sembollerde çalışır. Döner: `name`, `params`, `direction`, `positions` (sembol başına), `errors` (çalışmayan semboller), `lookahead` (ilk birkaç sembolde geleceğe bakan günler). Derleme hatası ya da hiçbir sembolde çalışmama → `ValueError`.
- `research.evaluate.evaluate_candidate(frames, positions, cost_bps)`:
  - Strateji ağırlığı = pozisyon / o gün fiyatı olan varlık sayısı. Al-tut eşit ağırlıklıdır. Motor `run_portfolio`'dur. Her gün tam pozisyonda olan strateji al-tut ile aynı sonucu verir.
  - Döner:
    - `metrics`: beş sermaye metriği ve işlem sayısı; `benchmark`;
    - `stats`: al-tut'a göre fazla günlük getirinin Sharpe'ı, çarpıklığı, basıklığı ve gün sayısı;
    - `windows`: 3 yıl eğitim, 1 yıl test penceresi; her test yılında strateji ve al-tut getirisi, `beat`;
    - `cost`: iki kat maliyetle al-tut'a göre fark;
    - `curves`: haftalık örneklenmiş sermaye eğrileri.
- `research.store`: `research_sessions` ve `research_candidates` tabloları (sonuç veritabanında). Oturum oluşturma, durum güncelleme, aday ekleme; final sonucu aday başına bir kez yazılır (ikincisi `ValueError`).
- `research.session.run_session(db, oturum, proposer, frames, stop=None, runner=...)`:
  - `proposer.propose(istek, geçmiş, adet)` ile adaylar alınır.
  - Bütçe kadar aday değerlendirilir. Hatalı aday kaydedilir ama bütçeden ve deneme sayısından düşmez; deneme sınırı bütçenin 2 katıdır.
  - Her değerlendirilen aday `log_trial(..., source="arastirma", period="gelistirme")` ile sayılır.
  - Geçmiş, sonraki öneriye özetle verilir. `stop` olayı döngüyü durdurur. Durumlar: `calisiyor`, `bitti`, `durduruldu`, `hata`.
- `research.session.session_summary(db, oturum)`:
  - Adayların deflated Sharpe'ı, bütün araştırma oturumlarındaki değerlendirilmiş adaylarla hesaplanır (N ve Sharpe varyansı).
  - Karar: `hata`, `geleceğe bakıyor`, `final testine hazır` (deflated Sharpe ≥ 0,95 ve pencerelerin en az yarısında al-tut'tan iyi), `zayıf`.
- `research.session.final_test(db, aday, tüm_frames, cutoff, runner=...)`: kod bütün veride çalışır, pozisyonlar final günlerine kesilir, sonuç bir kez kaydedilir ve `period="final"` denemesi sayılır.
- Testler: `tests/test_research.py`.

**Dokunulacak dosyalar:** `src/stratlab/strategies/sandbox.py`, `src/stratlab/research/` (yeni: `__init__.py`, `evaluate.py`, `store.py`, `session.py`), `tests/test_research.py`.

**Kapsam dışı:** Gemini bağlantısı (G-098). Web API'si ve araştırma sayfası (G-099). Parametre optimizasyonu.

**Örnek girdi → çıktı:** Sahte model "her gün tam pozisyon" stratejisi önerir → aday kaydedilir, sonuç al-tut ile aynı, fazla getiri Sharpe'ı 0, karar `zayıf`; `trials` tablosunda 1 `arastirma` denemesi.

## [x] G-098: Araştırma ajanı: Gemini ile aday önerme

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz.

**Hedef:** Araştırma döngüsünün (G-097) `Proposer`'ı Gemini olsun. Önce ücretsiz anahtarla model sırası denenir; günlük kotalar dolunca ücretli anahtara geçilir (Yağız, 05.12). Ücretli kredi bitince araştırma durur. Anahtarlar Yağız'ın bilgisayarındaki dosyadan ya da ortam değişkeninden okunur; koda, depoya ve mesajlara yazılmaz.

**Bitme şartı (test):**
- `research.keys.load_keys()`:
  - Önce `GEMINI_API_KEY` ve `GEMINI_UCRETLI_API_KEY` ortam değişkenleri okunur. Yoksa `anahtarlar.env` dosyası (`STRATLAB_ANAHTAR_DOSYASI` ile değişir) `AD=değer` satırlarıyla okunur; `#` yorum satırıdır.
  - Ücretsiz anahtar yoksa ücretli de olmaz.
  - Dosya `.gitignore`'da.
- `research.gemini.GeminiProposer(keys, ...)`:
  - **Model sırası:** ücretsiz anahtarla model sırası denenir; günlük kota (429, `PerDay`) ya da 404 olunca sıradaki modele geçilir. Dakikalık kotada beklenir; 5xx ve bağlantı hatasında tekrar denenir.
  - **Ücretli anahtar:** ücretsiz modeller bitince ücretli anahtara geçilir. Kredi bitti cevabında ya da ücretli anahtar yoksa `QuotaExhausted` Türkçe mesajla oluşur. Hiçbir mesajda anahtar görünmez.
  - **İstem:** isteği, kod biçimini, kayıtlı göstergelerin listesini (kayıttan, parametre ve çıktılarıyla), yasakları ve geçmişi (ad, Sharpe, getiri ve al-tut, pencereler, hata) içerir.
  - **Cevap:** içindeki ```python bloklarından `@strateji` içerenler döner.
  - `usage`: model başına istek sayısı ve ücretli istek sayısı.
- Testler: `tests/test_research_gemini.py` (sahte HTTP; ağa çıkılmaz).

**Dokunulacak dosyalar:** `src/stratlab/research/keys.py`, `src/stratlab/research/gemini.py` (yeni), `.gitignore`, `tests/test_research_gemini.py`, `tests/conftest.py` (testlerde anahtar dosyası yok).

**Kapsam dışı:** Web API'si ve sayfa (G-099). Gemini dışında sağlayıcı.

**Örnek girdi → çıktı:** İstek "BIST30'da trendi takip eden stratejiler bul", 3 aday → Gemini'ye bir istek; cevaptaki üç ```python bloğu → üç kod metni.

## [x] G-099: Yapay zeka araştırma sayfası ve API'si

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz.

**Hedef:** Onaylanan taslaktaki "Yapay zeka araştırması" sayfası çalışsın. Akış:
- İstek yazılır; evren, bütçe ve maliyet seçilir; araştırma başlatılır.
- Adaylar geldikçe tabloda görünür (Sharpe, al-tut'a fark, kayan pencere, deflated Sharpe, karar).
- Seçilen adayın kodu, sermaye eğrisi ve denetimleri sağda görünür.
- Final testi aday başına bir kez yapılır. Aday "Atölyede aç" ile strateji paneline taşınır.

**Bitme şartı (test):**
- API (`stratlab/web/research_api.py`, `create_app`'e bağlı):
  - `GET /api/research/keys`: `{"free", "paid", "required"}` anahtar var mı (değerler asla dönmez).
  - `GET /api/research/universes`: izleme listeleri ve sembol sayıları.
  - `POST /api/research/start`: `{"request", "universe", "budget" 1–100, "cost_bps"}`, sadece kendi sayfamızdan.
    - Veri ve döngü arka planda çalışır. Aynı anda tek araştırma olur, ikincisi 409.
    - Bilinmeyen evren 400; anahtar yoksa 400 ("anahtar").
    - Final sınırı: sabit sınır, yoksa evrenin son tarihinden 2 yıl önce. Döngü sadece geliştirme verisini görür.
  - `GET /api/research/sessions`: oturumlar, en yeni önce. `GET /api/research/{id}`: özet (G-097), dönem bilgisi, model ve kullanım; bilinmeyen oturum 404.
  - `POST /api/research/{id}/stop` ve `POST /api/research/candidates/{id}/final`: sadece kendi sayfamızdan. Final ikinci kez → 400.
- Sayfa (`research.js`): üstteki "Yapay zeka araştırması" düğmesi sayfayı açar, "Grafik" geri döner.
  - Anahtar yoksa nasıl ekleneceği yazılır.
  - Çalışırken durum "çalışıyor · n / bütçe deneme" olarak görünür ve birkaç saniyede bir yenilenir. "Durdur" vardır.
  - Aday tablosundan seçilen aday sağda görünür: kod, sermaye eğrisi (strateji ve al-tut), denetim listesi (geleceğe bakma, kayan pencere, deflated Sharpe ve deneme sayısı, iki kat maliyet, final).
  - "Final dönemde bir kez test et" iki basış ister; sonuç adayda görünür.
  - "Atölyede aç" kodu strateji paneline koyar ve grafiğe döner.
- Testler: `tests/test_research_api.py` (sahte model, aynı süreçte çalıştırma), `tests/tarayici/test_arastirma.py` (sahte model).

**Dokunulacak dosyalar:** `src/stratlab/web/research_api.py` (yeni), `src/stratlab/web/app.py`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/static/js/app.js` (başlatma), `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/js/research.js` (yeni), `tests/tarayici/sunucu.py` (sahte model), testler.

**Kapsam dışı:** Nedensellik kartları (Faz 3–4). Oturum geçmişini silme. Birden fazla eşzamanlı araştırma.

**Örnek girdi → çıktı:** "BIST30'da trendi takip eden, düşüşte nakde geçen stratejiler bul", evren BIST30, bütçe 40 → durum "çalışıyor · 23 / 40 deneme"; tabloda adaylar; seçili aday "Final testine hazır" ise final düğmesi açık.

## [x] G-100: Web ekranı: çizim araçları 2 (Fibonacci, ölçüm, dikdörtgen, metin, paralel kanal, mıknatıs)

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz.

**Hedef:** G-096'daki çizim araçlarına onaylanan taslaktaki diğer araçlar eklensin. Yeni araçlar da aynı şekilde seçilir, taşınır, silinir, kilitlenir, gizlenir ve sembol başına kaydedilir.

**Bitme şartı (test):**
- Veri biçimi (`stratlab/ui/drawings.py`): yeni türler ve nokta sayıları:
  - `fib` 2, `olcum` 2, `dikdortgen` 2, `kanal` 3, `metin` 1.
  - `metin` 1–200 karakterlik `text` ister; diğer türlerde `text` olamaz.
- Saf fonksiyonlar (`drawing-geometry.js`, Node testleri):
  - `fibLevels(fiyat0, fiyat1)`: oranlar 0, 0,236, 0,382, 0,5, 0,618, 0,786, 1. Oran 0 ikinci noktanın, 1 ilk noktanın fiyatıdır.
  - `measure(nokta0, nokta1, mum farkı)`: fiyat farkı, yüzde, mum sayısı.
  - `channelLines`: üçüncü noktadan geçen paralel çizgi.
  - `snapToBar`: mıknatıs; fiyat, mumun açılış, yüksek, düşük ve kapanışından en yakınına oturur.
  - `hitTest`: yeni türler için (Fibonacci seviyeleri, dikdörtgen ve ölçüm içi, metin kutusu, kanalın iki çizgisi).
- Ekran:
  - **Araç çubuğu:** Paralel kanal (3 tıklama), Fibonacci, Ölçüm, Dikdörtgen (2 tıklama), Metin (tıkla, yaz, Enter; Esc iptal; çift tıklayınca düzenlenir), Mıknatıs düğmesi.
  - **Fibonacci:** seviyeler fiyatlarıyla yazılır.
  - **Ölçüm:** "+3,87 (+%1,30) · 14 mum" biçiminde etiket.
- Testler: `tests/test_drawings.py`, `tests/js/drawings.test.mjs`, `tests/tarayici/test_cizim_araclari.py`.

**Dokunulacak dosyalar:** `src/stratlab/ui/drawings.py`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/static/js/drawings.js`, `src/stratlab/web/static/js/drawing-geometry.js`, testler.

**Kapsam dışı:** Renk ve kalınlık seçimi. Geri al. Dokunmatik ekran. Göstergelerin alt bölmelerine çizim.

**Örnek girdi → çıktı:** Ölçüm aracı, 100 ile 103,87 arası, 14 mum → etiket "+3,87 (+%3,87) · 14 mum".

## [x] G-101: Web ekranı: tarayıcı sayfası

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz.

**Hedef:** Üstteki "Tarayıcı" düğmesi bir sayfa açsın. Sayfada bir formül koşuluyla (G-065 formül dili) seçilen evrendeki bütün semboller taranır (G-068 çekirdeği); koşulu son mumda sağlayanlar tabloda listelenir. Satıra tıklayınca o sembolün grafiği açılır.

**Bitme şartı (test):**
- API (`stratlab/web/scan_api.py`): `GET /api/scan?condition=&universe=`.
  - Evrenin sembolleri önce güncellenir (grafikteki yenileme), sonra `scan` çalışır.
  - Döner: `results` (sembol, ad, tarih, kapanış, günlük değişim, RSI 14, SMA 200'e uzaklık; hesaplanamayan değer `null`), `errors` (sembol: mesaj), `count`, `total`.
  - Formül hatası ya da mantıksal olmayan koşul → 400 ve Türkçe mesaj. Bilinmeyen evren → 400.
- Sayfa geçişi (`pages.js`): grafik, araştırma ve tarayıcı sayfalarından aynı anda biri açıktır. Araştırma sayfası da bu modülü kullanır.
- Sayfa (`scanner.js`):
  - Koşul alanı, evren seçimi, "Tara" (Enter da çalışır).
  - Örnek koşul düğmeleri; kısa formül yardımı.
  - Durum: "Emtia: koşulu son mumda sağlayan 4 / 9 sembol". Hatalı semboller sayılır.
  - Sonuç tablosu; satıra tıklayınca o sembolün grafiği açılır. Hatalı formülde mesaj görünür.
- Testler: `tests/test_scan_api.py`, `tests/tarayici/test_tarayici.py`.

**Dokunulacak dosyalar:** `src/stratlab/web/scan_api.py` (yeni), `src/stratlab/web/app.py`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/static/js/app.js`, `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/js/pages.js` (yeni), `src/stratlab/web/static/js/scanner.js` (yeni), `src/stratlab/web/static/js/research.js` (sayfa geçişi), testler.

**Kapsam dışı:** Taramayı kaydetme ve zamanlama. Kendi sütunlarını ekleme. Saatlik veride tarama.

**Örnek girdi → çıktı:** Koşul `close > sma(close, 200) and rsi(close, 14) < 40`, evren BIST30 → bu iki şartı son mumda sağlayan hisseler; THYAO satırına tıklayınca THYAO grafiği.

## [x] G-102: Web ekranı: Finansallar grafikleri ve bilgi kutuları

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz.

**Hedef:** Onaylanan Finansallar taslağındaki iki grafik ve sağdaki iki bilgi kutusu eklensin:
- "Hasılat ve net kâr" grafiği: yıl ya da çeyrek başına iki çubuk.
- "Serbest nakit akışı" grafiği: değerleri yazılı çubuklar; eksi değer kırmızı ve sıfır çizgisinin altında.
- Bilgi kutuları: varlık türüne göre bu sekmede ne olduğu; verinin kaynağı.

**Bitme şartı (test):**
- `financial-charts.js` (saf, Node testleri):
  - `barChartSvg({categories, series, divisor, valueLabels, signColors})`: bir SVG metni döndürür.
    - Her eksik olmayan değer için bir çubuk (`rect.cubuk`, `data-seri`, `data-kategori`).
    - Eksi çubuk sıfır çizgisinin altında. Eksik değerde çubuk yok, `–` etiketi var.
    - Değer etiketleri tablonun biriminde.
  - `missingNote(kategoriler, değerler)`: "2020 verisi bulunamadı: çubuk yok, değer –".
- Ekran:
  - Grafikler özet kartlarının altında; birim tablonunkiyle aynı (ör. "milyar ₺"). Dönem (yıllık, çeyreklik) değişince grafikler de değişir.
  - Finansal tablosu olmayan varlıkta (emtia vb.) grafikler gizli, bilgi kutuları görünür.
- Testler: `tests/js/financial-charts.test.mjs`, `tests/tarayici/test_finansallar.py`'ye ek.

**Dokunulacak dosyalar:** `src/stratlab/web/static/js/financial-charts.js` (yeni), `src/stratlab/web/static/js/app.js`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, testler.

**Kapsam dışı:** Endeks bileşenleri ve döviz faizleri (taslaktaki bilgi kutusunda geçiyor; veri yok). Grafiğe tıklayıp ayrıntı.

**Örnek girdi → çıktı:** THYAO yıllık (2022–2024): hasılat ve net kâr için 6 çubuk; serbest nakit akışında "40", "65", "80" etiketli 3 çubuk; birim "milyar ₺".

## [x] G-103: Web ekranı: kayıtlı stratejilerim (Python kodunu kaydetme ve açma)

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz.

**Hedef:** Strateji panelinde yazılan Python stratejisi bir adla kaydedilsin. Kaydedilenler "Kayıtlı stratejilerim" sekmesinde listelensin, açılsın ve silinsin. Kod kaydedilirken çalıştırılmaz: adı ve geçerliliği koddan ayrıştırılarak (AST) okunur.

**Bitme şartı (test):**
- `stratlab/ui/saved_strategies.py`:
  - Kod `veri/stratejiler/<dosya>.py` olarak kaydedilir (`STRATLAB_STRATEJI_DIR`; formül kartlarıyla aynı klasör).
  - `strategy_name(kod)`: `@strateji(ad=...)` ya da ilk argümandan okunur; yoksa `ValueError`.
  - `slugify(ad)`: Türkçe harfler sadeleştirilir ("Ortalama üstü" → `ortalama-ustu`).
  - `save_strategy(kod, overwrite)`:
    - `check_code` (G-093) geçmeli;
    - aynı dosya varsa ve `overwrite` yoksa `FileExistsError`;
    - kod en fazla 50 000 karakter.
  - `list_strategies()`: ad, dosya, son değişiklik; en yeni önce. `load_strategy(dosya)`, `delete_strategy(dosya)`: geçersiz ya da olmayan dosya → `KeyError` (klasör dışına çıkılamaz).
- API (`stratlab/web/strategies_api.py`):
  - `GET /api/strategies`, `GET /api/strategies/{dosya}`.
  - `POST /api/strategies` `{"code", "overwrite"}`: 409 aynı ad, 400 hatalı kod.
  - `DELETE /api/strategies/{dosya}`.
  - Yazan ve silen istekler sadece kendi sayfamızdan.
- Ekran:
  - "Kaydet" düğmesi. Aynı adlı strateji varsa ikinci basış üzerine yazar.
  - "Kayıtlı stratejilerim" sekmesinde tablo: Aç (kodu Python kodu sekmesine yükler) ve Sil (iki basış).
- Testler: `tests/test_saved_strategies.py`, `tests/tarayici/test_strateji_paneli.py`'ye ek.

**Dokunulacak dosyalar:** `src/stratlab/ui/saved_strategies.py` (yeni), `src/stratlab/web/strategies_api.py` (yeni), `src/stratlab/web/app.py`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/js/strategy.js`, `tests/conftest.py` (geçici strateji klasörü), `src/stratlab/strategies/sandbox.py` (hata düzeltmesi: `f.open` reddediliyordu), testler.

**Kapsam dışı:** Kayıtlı Python stratejilerini toplu çalıştırmada ve deneylerde kullanmak (sonraki görev; formül kartları G-072'de zaten kullanılıyor). Sürüm geçmişi.

**Örnek girdi → çıktı:** `@strateji(ad="Ortalama üstü")` kodu "Kaydet" → `veri/stratejiler/ortalama-ustu.py`; listede "Ortalama üstü".

## [x] G-104: Web ekranı: gösterge ayarları penceresi (parametre, renk, kalınlık)

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz.

**Hedef:** Grafikteki bir göstergenin parametreleri (ör. SMA uzunluğu 20 → 50), çizgi renkleri ve kalınlıkları bir pencereden değiştirilebilsin; ayarlar sayfa yenilenince korunsun.

**Bitme şartı (test):**
- `indicators.js` (saf mantık, `tests/js/indicators.test.mjs`):
  - `defaultParams(def)`: tanımdaki varsayılanlar.
  - `validateParams(def, değerler)` → `{params, errors}`: sayı olmayan, tam sayı beklenirken ondalık ve min–max dışı değer hata verir; hata yoksa sayıya çevrilmiş parametreler.
  - `outputStyle(def, stil, çıktı, sıra)` → `{color, lineWidth}`: stil yoksa ya da geçersizse (ör. `"red"`, kalınlık 9) varsayılan renk ve 1,5 kalınlık; histogram gri.
  - `paramLabel(anahtar)`: `window` → "Uzunluk" gibi Türkçe adlar; bilinmeyen anahtar aynen.
- Tarayıcı (`tests/tarayici/test_gostergeler.py`):
  - Gösterge satırındaki ⚙ düğmesi pencereyi açar; başlıkta göstergenin adı, alanlarda mevcut değerler.
  - Geçersiz değer (SMA uzunluğu 0) hata gösterir, pencere açık kalır, gösterge değişmez.
  - Uzunluk 50 ve renk `#ff0000` → etiket "(50)", değer yeni parametreyle hesaplanır, değer rengi kırmızı; yenileyince ayarlar durur.
  - "Varsayılanlar" alanları varsayılana döndürür; "İptal" ve Esc değişiklik yapmadan kapatır.
  - Aynı göstergenin aynı parametrelerle ikinci kopyası yapılamaz (hata).

**Dokunulacak dosyalar:** `src/stratlab/web/static/js/indicators.js`, `src/stratlab/web/static/js/app.js`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `tests/js/indicators.test.mjs`, `tests/tarayici/test_gostergeler.py`.

**Kapsam dışı:** Sunucu tarafı (parametre sınırları zaten `/api/indicators`'tan geliyor ve `/api/indicator` doğruluyor), seviye çizgilerini (RSI 30/70) değiştirme, göstergeyi gizleme.

**Örnek girdi → çıktı:** `validateParams(smaTanımı, {window: "0"})` → `errors: ["Uzunluk 1 ile 500 arasında olmalı."]`

## [x] G-105: Web ekranı: sağ panelde kendi listelerim (G-084'ün küçültülmüş hâli)

**Yapan:** Claude (Yağız onayı, 05.12). Ajan bu görevi almaz. G-084 taslağı kullanılmaz; sunucu tarafı (G-083 `/api/watchlists`) hazır.

**Hedef:** Sağ panelde hazır listelerin yanında kendi listeler oluşturulsun; grafikteki sembol eklensin, sembol çıkarılsın, liste silinsin; seçili liste sayfa yenilenince dursun.

**Bitme şartı (test):**
- `lists.js` (`tests/js/lists.test.mjs`):
  - `userLists(apiListeleri, semboller)`: sadece `builtin: false` listeler; anahtar `kullanici:<ad>`; sembol listesinde olmayan sembol atlanır.
  - `chooseList(listeler, seçili, sembol)`: seçili liste sembolü içeriyorsa ya da kullanıcı listesiyse değişmez; değilse sembolü içeren ilk hazır liste; o da yoksa seçili (yoksa varsayılan).
  - `listNameError(ad, listeler)`: boş, 40 karakterden uzun, "/" içeren ya da var olan ad → Türkçe hata; geçerliyse `null`.
- Tarayıcı (`tests/tarayici/test_listelerim.py`):
  - "+ Liste" (`#yeni-liste`) → ad alanı (`#yeni-liste-adi`); Enter kaydeder ve listeyi seçer, Esc kapatır, boş ad reddedilir (`#durum`). `prompt`/`alert`/`confirm` yok.
  - Kullanıcı listesinde `#listeye-ekle` grafikteki sembolü ekler (ikinci kez eklemez); satırdaki `button[data-cikar]` çıkarır; başka sembole geçince liste seçili kalır.
  - `#listeyi-sil` iki basışla siler; sonra varsayılan liste seçilir.
  - Hazır listede bu düğmeler yok.
  - Kayıt hatasında `#durum`'da mesaj, liste sunucudaki hâliyle kalır.
  - Sayfa yenilenince liste, içeriği ve seçim durur (`stratlab.secili_liste`).
- `tests/conftest.py`: her test geçici izleme dosyası kullanır (`STRATLAB_IZLEME_DOSYASI`).

**Dokunulacak dosyalar:** `src/stratlab/web/static/js/lists.js`, `src/stratlab/web/static/js/app.js` (sadece liste paneli), `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/js/strategy.js` (iki basışlı onay işlevi paylaşılır), `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `tests/js/lists.test.mjs`, `tests/conftest.py`, `tests/tarayici/test_listelerim.py`.

**Kapsam dışı:** Sunucu tarafı, sürükleyerek sıralama, liste adını değiştirme, son fiyat ve günlük değişim sütunları.

**Örnek girdi → çıktı:** "+ Liste" → "Bankalar" + Enter → panelde "Bankalar" seçili ve boş; GARAN grafikteyken "+ Grafikteki sembol" → listede GARAN.

## [x] G-106: Web ekranı: tarayıcının geri/ileri tuşları

**Yapan:** Claude (Yağız onayı, 05.12: "ileri/geri tuşunda sayfa güncellenmiyor" hatası). Ajan bu görevi almaz.

**Hedef:** Tarayıcının geri ve ileri tuşları uygulamanın içinde gezinsin: önceki sembole, sekmeye (grafik/finansallar) ya da sayfaya (araştırma/tarayıcı) dönülsün; adres elle değişince ekran da değişsin.

**Bitme şartı (test):**
- Sembol seçimi, grafik/finansallar sekmesi ve sayfa açma/kapama geçmişe kayıt ekler (`pushState`); zaman dilimi değişikliği eklemez (adres güncellenir, `history.length` aynı kalır).
- Geri/ileri (`popstate`): adresteki sembol, sekme ve zaman dilimi uygulanır; değişen veri yeniden yüklenir; listede seçili satır güncellenir.
- Geçmişteki sayfa (`history.state.sayfa`) açılır; sayfanın açılış işi (ör. araştırma sayfasında anahtar ve oturum okuma) geri/ileri ile açılınca da çalışır.
- Adres elle değişince (`location.hash = "#AAPL/1d"`) grafik o sembole geçer.
- Tarayıcı testleri `tests/tarayici/test_gecmis.py`; konsol hatası yok.

**Dokunulacak dosyalar:** `src/stratlab/web/static/js/app.js`, `src/stratlab/web/static/js/pages.js`, `tests/tarayici/test_gecmis.py`.

**Kapsam dışı:** Araştırma oturumu ya da tarama koşulunun adrese yazılması, sayfa adlarının adreste görünmesi.

**Örnek girdi → çıktı:** THYAO → ASELS → KCHOL seçildikten sonra geri → ASELS grafiği; bir daha geri → THYAO.

## [x] G-107: Eski Streamlit arayüzünü kaldırmak

**Yapan:** Claude (Yağız'ın kararı, 05.12: "Kaldır"). Ajan bu görevi almaz.

**Hedef:** Eski Streamlit ekranı ve sadece onun kullandığı kod, testler ve paketler depodan çıksın; tek arayüz web uygulaması olsun.

**Bitme şartı (test):**
- `src/stratlab/ui/app.py`, `ui/pages/`, `ui/charts.py`, `ui/tv_chart.py`, `ui/layers.py` yok; ortak mantık (`logic`, `params`, `compare`, `options`, `workshop`, `watchlists`, `drawings`, `saved_strategies`) yerinde (`tests/test_no_streamlit.py`).
- `src`, `tests`, `araclar` altında hiçbir dosya `streamlit` ya da `plotly` içe aktarmaz; ikisi de `requirements.txt`'de yok.
- `araclar/baslat.ps1` her zaman web uygulamasını açar (`-Web` anahtarı kabul edilir, etkisizdir); `-m streamlit` ve 8501 yok (`tests/test_launcher.py`).
- `araclar/kaldir.py` isteğe bağlı paket kaldırmada eski sürümün kurduğu `streamlit` ve `plotly`'yi de kaldırır (`tests/test_kaldir.py`).
- Streamlit ekranını çalıştıran testler (AppTest) silinir; aynı dosyalardaki mantık testleri kalır.

**Dokunulacak dosyalar:** yukarıdaki `ui/` dosyaları, `requirements.txt`, `araclar/baslat.ps1`, `araclar/kaldir.py`, `araclar/exe_olustur.py` (açıklama), `README.md`, `YOL_HARITASI.md`, `src/stratlab/ui/__init__.py` ve `ui/logic.py` (açıklama), Streamlit testlerini içeren test dosyaları (`tests/kabul/test_kabul_g071.py` dahil), `tests/test_no_streamlit.py`.

**Kapsam dışı:** `HEDEF.md` (Yağız'ın onayıyla ayrıca güncellenir). Streamlit'te olup web ekranında olmayanlar yeniden yazılmaz; liste `KARARLAR.md`'de.

**Örnek girdi → çıktı:** `baslat.bat` → web uygulaması (http://127.0.0.1:8000) açılır.

## [x] G-108: Toplu test: Python stratejisini bir listenin bütün sembollerinde çalıştırma

**Yapan:** Claude (Yağız onayı, 05.12: "Evet, yap"). Ajan bu görevi almaz.

**Hedef:** Strateji panelindeki (ya da kayıtlı) Python stratejisi tek sembol yerine bir listenin (BIST30, kendi listem…) bütün sembollerinde test edilsin; sembol başına sonuç ve al-tut karşılaştırması tek tabloda görülsün.

**Bitme şartı (test):**
- API `POST /api/strategy/batch` `{code, universe, cost_bps}` (`src/stratlab/web/batch_api.py`, `tests/test_batch_api.py`):
  - Sadece kendi sayfamızdan (değilse 403). Bilinmeyen ya da boş liste 400; hatalı kod 400.
  - **Sadece geliştirme dönemi:** kod sabit final sınırından (G-045) sonraki veriyi görmez. Final testi tek sembolde kalır.
  - Cevap: `rows` (sembol, ad, getiri, Sharpe, en büyük düşüş, işlem sayısı, al-tut getirisi ve Sharpe'ı, `beat`: Sharpe al-tut'tan büyük mü), Sharpe'a göre büyükten küçüğe; `summary` (sembol sayısı, al-tut'u geçen sayısı, medyan Sharpe, eşit ağırlıklı portföy ve eşit ağırlıklı al-tut); `errors`, `failed` (veri yok), `lookahead` (geleceğe bakıyor mu), `cutoff`, `start`, `end`, `trials`.
  - Her sembol bir deneme sayılır (`log_trial`, kaynak "ekran", dönem "gelistirme").
  - Bir sembolde hata olursa diğerleri yine raporlanır.
- Ekran (`tests/tarayici/test_strateji_paneli.py`): alt panelde "Toplu test" sekmesi: liste seçimi, "Toplu test et", özet kartları, sonuç tablosu; satıra tıklayınca o sembolün grafiği açılır; hata mesajı Türkçe.

**Dokunulacak dosyalar:** `src/stratlab/web/batch_api.py` (yeni), `src/stratlab/web/app.py` (bağlama), `src/stratlab/web/static/js/strategy-batch.js` (yeni), `src/stratlab/web/static/js/strategy.js` (sekme), `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/js/app.js` (satır tıklaması için tek satır), `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, testler.

**Kapsam dışı:** Final döneminde toplu test, parametre taraması, sonuçların kaydedilip karşılaştırılması (karşılaştırma sayfası), birden fazla stratejiyi aynı anda çalıştırma.

**Örnek girdi → çıktı:** "Ortalama kesişimi" kodu + BIST30 → 30 satırlık tablo; üstte "18 / 30 sembolde al-tut'tan iyi" ve portföy özeti.

## [x] G-109: Sadeleştirme 1: kullanılmayan kodu silmek ve biten görevleri arşive taşımak

**Yapan:** Claude (Yağız onayı, 06.12: sınırlı sadeleştirme turu, "gereksiz olan şeyleri de sil"). Ajan bu görevi almaz.

**Hedef:** Streamlit kalktıktan sonra hiçbir yerde kullanılmayan kod, betik ve stil silinsin; `BACKLOG.md` sadece bekleyen işleri göstersin. Davranış değişmez.

**Bitme şartı (test):**
- `src/stratlab/ui/options.py` ve onun kabul testi (`tests/kabul/test_kabul_g071.py`) yok: seçenekleri sadece Streamlit ekranı kullanıyordu.
- `sonuclari_guncelle.bat` ve `baslat.ps1`'deki `-SonuclariGuncelle` yolu yok: yerelde bu sonuçları gösteren ekran kalmadı (toplu çalıştırma GitHub'da `gercek-veri.yml` ile sürer). `tests/test_launcher.py` bunu sınar.
- JSON için "sonlu sayı ya da None" yardımcı fonksiyonu tek yerde (`stratlab.metrics.finite_or_none`); üç kopya yok (`tests/test_metrics_finite.py`).
- Kullanılmayan CSS kuralları (`.sekme.kapali`, `.yakinda`) yok.
- `BACKLOG.md`'deki `[x]` görevler ve yerine G-105 yapılan G-084 `BACKLOG_ARSIV.md`'ye taşındı; `ajan.py --sec` hâlâ "uygun görev yok" der.
- Bütün testler geçer.

**Dokunulacak dosyalar:** yukarıdakiler, `araclar/baslat.ps1`, `.github/workflows/windows-kurulum.yml` (eski kısayol denemesinin hedefi), `src/stratlab/metrics/__init__.py`, `src/stratlab/web/app.py`, `src/stratlab/web/batch_api.py`, `src/stratlab/research/evaluate.py`, `src/stratlab/web/static/css/app.css`, `BACKLOG.md`, `BACKLOG_ARSIV.md`, testler.

**Kapsam dışı:** `HEDEF.md`. Henüz ekrana bağlanmamış ama planda olan çekirdek işlevler (parametre taraması, portföy ağırlıkları, formül kartları) silinmez. Windows programı (exe) ayrı karar.

**Örnek girdi → çıktı:** `finite_or_none(float("nan"))` → `None`; `finite_or_none(1)` → `1.0`.

## Çekirdeği ekrana bağlama turu (2026-12-06, Yağız onayı: "bu adımları uygulayalım")

Program gerçek işlem yapmaz (Yağız, 06.12): sadece takip, izleme ve strateji testi. Sıra: G-111 test varsayımları → G-112 parametre taraması → G-113 sonuçları saklama ve karşılaştırma → G-114 izleme listesinde son fiyat ve günlük değişim → G-115 dış veri katmanı (faiz, enflasyon, kur). İş bölümü (Yağız, 06.12: "Gemini'yi kullan; kilit kısımları sen yaz ve tasarla"): Claude tasarımı, kabul testlerini, güvenlik ve final dönemi korumasını, kod çalıştıran bölümü ve web ekranını yazar; saf Python hesapları ve veri katmanı ajana (Gemini) görev olarak verilir.

## [x] G-112: Parametre taraması hesabı (`sweep_report`)

**Hedef:** Bir Python stratejisinin parametre kombinasyonlarının sonuçlarından tarama raporu çıkaran saf fonksiyon: kombinasyon tablosu, en iyinin deflated Sharpe'ı ve kayan pencere (eğitimde seç, sonraki yılda ölç). API yolu (`web/sweep_api.py`), kodu çalıştıran `run_strategy_code_grid` ve güvenlik hazır (Claude yazdı); bu görev sadece hesabı yazar.

**Bitme şartı (test):**
- Yeni modül `src/stratlab/validation/code_sweep.py`, tek dışa açık fonksiyon:
  `sweep_report(results, close, cost_bps=0.0, options=None, train_years=3, test_years=1) -> dict`
  - `results`: `run_strategy_code_grid(...)["results"]` biçiminde liste: `{"params": dict, "positions": pd.Series | None, "error": str | None}`.
  - `close`: ölçüm kapanış serisi (tarih indeksli). `options`: `run_backtest`'e aynen geçen ek seçenekler (`execution`, `open_prices`, `borrow_bps`); `None` ise boş.
- Her çalışan kombinasyon (`error` yok) için:
  - sermaye = `run_backtest(close, positions, cost_bps=cost_bps, **options)["equity"]`;
  - `total_return`, `sharpe`, `max_drawdown` = `stratlab.metrics.equity_metrics(sermaye)`; `trades` = `trade_count(positions)` (int).
  - Sayılar `stratlab.metrics.finite_or_none` ile temizlenir; **Sharpe sonlu değilse 0.0 yazılır** (hiç pozisyon almayan kombinasyon: getiri 0, Sharpe 0).
- Dönen sözlüğün anahtarları tam olarak: `combos`, `best`, `benchmark`, `deflated_sharpe`, `walk_forward`.
  - `combos`: çalışanlar Sharpe'a göre büyükten küçüğe (eşitlikte `results` sırası korunur), her biri `{"params", "total_return", "sharpe", "max_drawdown", "trades"}`; sonra hata verenler `results` sırasıyla, her biri `{"params", "error"}`.
  - `best`: `combos[0]`.
  - `benchmark`: al-tut, `run_buy_and_hold(close, cost_bps=cost_bps, **options)` sermayesinin `{"total_return", "sharpe", "max_drawdown"}` metrikleri.
  - `deflated_sharpe`: çalışan kombinasyon sayısı 2'den azsa `None`. Değilse `stratlab.validation.dsr.deflated_sharpe(en iyinin günlük getirileri, n_trials=çalışan sayısı, var_sr=günlük Sharpe'ların varyansı)`; günlük getiri = `sermaye.pct_change().dropna()`; bir kombinasyonun günlük Sharpe'ı = ortalama / standart sapma (standart sapma 0 ise 0.0); varyans `numpy.var(..., ddof=1)`. Sonuç `float`.
  - `walk_forward`: `walk_forward_splits(close.index, train_years=train_years, test_years=test_years)` pencere vermezse `None`. Verirse:
    - Her pencerede (eğitim, test): her çalışan kombinasyonun eğitim Sharpe'ı = `stratlab.metrics.sharpe(sermaye.loc[eğitim])` (sonlu değilse 0.0); en büyüğü seçilir (eşitlikte `combos` sırasında önce gelen).
    - `test_return` = seçilenin `sermaye.loc[test[-1]] / sermaye.loc[eğitim[-1]] - 1`; `bench_return` = aynı hesap al-tut sermayesiyle; `beat` = `test_return > bench_return` (Python `bool`).
    - `windows`: her pencere `{"train_start", "train_end", "test_start", "test_end"` (YYYY-AA-GG), `"params", "test_return", "bench_return", "beat"}`.
    - `count` (pencere sayısı), `beat` (geçilen pencere sayısı, int), `oos_total_return` = `∏(1 + test_return) - 1`, `oos_bench_return` = `∏(1 + bench_return) - 1`, `distinct_params` (seçilen farklı parametre takımı sayısı).
- Çalışan kombinasyon yoksa `ValueError`, mesajda "çalışan kombinasyon yok".
- Dönen değerlerin hepsi JSON'a yazılabilir olmalı: `float`, `int`, `bool`, `str`, `None`, `list`, `dict` (numpy türü yok).
- Kendi testlerin `tests/test_code_sweep.py`'de: sıralama ve hatalıların sonda olması; Sharpe'ı tanımsız kombinasyonun 0.0 olması; `options`'ın stratejiye ve al-tut'a geçmesi; deflated Sharpe'ın tek kombinasyonda `None` olması; kayan pencerede seçimin sadece eğitim verisine bakması (test yılının verisi değişince seçim değişmemeli); kısa veride `walk_forward` `None`.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g112.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli (ikinci bölümü `POST /api/strategy/sweep` yolunu senin fonksiyonunla uçtan uca dener).

**Dokunulacak dosyalar:** `src/stratlab/validation/code_sweep.py`, `tests/test_code_sweep.py`

**Kapsam dışı:** `src/stratlab/web/` altındaki her şey (yol hazır; `app.py` ve `sweep_api.py` değişmez), `strategies/sandbox.py`, `validation/sweep.py` (kayıtlı klasik stratejilerin taraması; ayrı modül, değişmez), ekran (G-116), final dönemi.

**Örnek girdi → çıktı:** iki kombinasyon (hep içeride, hep dışarıda) + yükselen 6 yıllık seri → `combos[0]["params"]` hep içeride olan; `walk_forward["count"]` → `3`; `deflated_sharpe` 0 ile 1 arasında.

## [x] G-116: Web ekranı: parametre taraması sekmesi

**Yapan:** Claude (Yağız onayı, 06.12). Ajan bu görevi almaz.

Önce G-112 bitmeli.

**Hedef:** Strateji panelinde "Parametre taraması" sekmesi: ızgara yazılır (koddan önerilir), "Tara"ya basılır; kombinasyon tablosu, en iyinin şans eseri olma olasılığı ve kayan pencere özeti görülür.

**Bitme şartı (test):**
- `sweep-grid.js` (saf, `tests/js/sweep-grid.test.mjs`): `parseGrid("hizli=10,20; yavas=50:150:50")` → `{hizli: [10, 20], yavas: [50, 100, 150]}`; hatalı yazımda Türkçe hata; `suggestGrid(kod)`: koddaki `parametreler={...}` sayılarından öneri.
- Tarayıcı (`tests/tarayici/test_strateji_paneli.py`): sekme, ızgara alanı, "Tara", özet kartları, kombinasyon tablosu, kayan pencere özeti; hatalı ızgarada Türkçe mesaj; test varsayımları (G-111) taramada da kullanılır.
- `sweep_api.py`'deki geçici "hesap henüz yazılmadı" (501) yolu kaldırılır; içe aktarma dosyanın başına alınır.

**Dokunulacak dosyalar:** `src/stratlab/web/static/js/sweep-grid.js`, `src/stratlab/web/static/js/strategy-sweep.js`, `src/stratlab/web/static/js/strategy.js`, `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/sweep_api.py`, `tests/js/sweep-grid.test.mjs`, `tests/tarayici/test_strateji_paneli.py`

**Kapsam dışı:** Final döneminde tarama, çok sembollü tarama, en iyi parametreyi koda otomatik yazma.

**Örnek girdi → çıktı:** `hizli=10,20,30; yavas=50,100` → 6 satır; üstte "En iyi Sharpe 1,12 · Deflated Sharpe 0,71 · Kayan pencere: 3 / 5 yılda al-tut'tan iyi".

## [x] G-113: Sonuç geçmişi ve karşılaştırma (`results/history.py`)

**Hedef:** Ekrandan yapılan testlerin sonuçları (tek sembol, toplu, tarama) kalıcı olarak saklansın ve seçilen sonuçlar yan yana, deflated Sharpe ile karşılaştırılabilsin. Bu görev saf Python kaydı ve hesabı yazar; API yolları ve ekran ayrı görevde (G-117, Claude).

**Bitme şartı (test):**
- Yeni modül `src/stratlab/results/history.py`. Kayıtlar deneme veritabanındaki (`results/db.py` ile aynı SQLite dosyası) yeni `history` tablosunda durur; `trials` ve `runs` tablolarına dokunulmaz. Sözlük alanları JSON metni olarak saklanır ve okurken sözlüğe çevrilir.
- `record_result(db_path, entry) -> int` (yeni kaydın `id`'si). `entry` anahtarları:
  - zorunlu: `kind` (`"tek"` | `"toplu"` | `"tarama"`), `strategy` (boş olmayan metin), `target` (sembol ya da liste adı), `period` (`"gelistirme"` | `"final"`), `cost_bps` (≥ 0), `assumptions` (sözlük), `params` (sözlük), `metrics` (sözlük: `total_return`, `sharpe`, `max_drawdown`, `trades`), `benchmark` (sözlük: `total_return`, `sharpe`, `max_drawdown`), `start`, `end` (YYYY-AA-GG);
  - isteğe bağlı: `stats` (sözlük `sr_daily`, `skew`, `kurt`, `n_days` ya da `None`), `code` (metin ya da `None`), `created_at` (ISO; verilmezse şimdiki UTC zamanı, saat dilimiyle).
  - Eksik zorunlu anahtar, geçersiz `kind`/`period`, boş `strategy`, negatif `cost_bps`, sözlük olmayan `metrics` → `ValueError`; mesajda alanın adı geçer; hiçbir şey kaydedilmez. Veritabanının klasörü yoksa oluşturulur.
- `list_results(db_path, kind=None, strategy=None, target=None, limit=200) -> list[dict]`: en yeni önce (`created_at`, eşitlikte `id` büyükten küçüğe); filtreler tam eşleşme; her satırda `id` ve `code` dışındaki bütün alanlar. Veritabanı dosyası yoksa `[]` döner ve dosya **oluşturulmaz**.
- `get_result(db_path, id) -> dict`: `code` dahil bütün alanlar; yoksa (ya da dosya yoksa) `KeyError`.
- `delete_result(db_path, id)`: siler; yoksa `KeyError`.
- `daily_stats(equity) -> dict | None`: sermaye eğrisinin günlük getirilerinden (`pct_change().dropna()`) `sr_daily` (ortalama / standart sapma), `skew`, `kurt` (`kurt() + 3`), `n_days`; 30 günden az getiri ya da standart sapma 0 ise `None`. Değerler Python `float`/`int` (numpy türü değil).
- `comparison(db_path, ids) -> list[dict]`: verilen sırada satırlar; her satır tam olarak şu anahtarlar: `id`, `created_at`, `kind`, `strategy`, `target`, `period`, `params`, `cost_bps`, `assumptions`, `start`, `end`, `total_return`, `sharpe`, `max_drawdown`, `trades`, `bench_total_return`, `bench_sharpe`, `excess_return` (= `total_return − bench_total_return`), `beat` (`sharpe > bench_sharpe`, Python `bool`; biri `None` ise `False`), `deflated_sharpe`, `n_trials`. Olmayan `id` → `KeyError`.
  - `n_trials` = `max(count_trials(db_path, dönem), o dönemdeki geçmiş kaydı sayısı)` (dönem: satırın `period`'u; `count_trials` bütün kaynakları sayar).
  - `deflated_sharpe`: satırın `stats`'ı yoksa `None`. Aynı dönemdeki `stats`'lı kayıt sayısı 2'den azsa `None`. Değilse `probabilistic_sharpe(sr_daily, expected_max_sharpe(n_trials, var_sr), n_days, skew, kurt)`; `var_sr` = aynı dönemdeki bütün `stats`'lı kayıtların `sr_daily` değerlerinin `numpy.var(..., ddof=1)`'i. Sonuç `float`.
- Kendi testlerin `tests/test_history.py`'de: her madde; ayrıca iki ayrı veritabanı dosyasının birbirini etkilemediği ve aynı dosyaya art arda 50 kaydın sırasının korunduğu.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g113.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/results/history.py`, `tests/test_history.py`

**Kapsam dışı:** `src/stratlab/results/db.py` (değişmez; `count_trials` oradan içe aktarılır), `src/stratlab/web/` altındaki her şey, ekran, sonuçların otomatik kaydı (G-117), sermaye eğrisinin saklanması.

**Örnek girdi → çıktı:** `record_result(db, {...})` → `1`; `list_results(db)[0]["strategy"]` → `"Ortalama kesişimi"`; `comparison(db, [1])[0]["excess_return"]` → `0.12`.

## [x] G-114: İzleme listesinde son fiyat ve günlük değişim

**Yapan:** Claude (Yağız onayı, 06.12). Ajan bu görevi almaz.

**Hedef:** Sağ paneldeki listede her sembolün yanında son kapanış fiyatı ve günlük değişimi görünsün (takip ve izleme).

**Bitme şartı (test):**
- API `GET /api/quotes?symbols=A,B,C` (`src/stratlab/web/quotes_api.py`, `tests/test_quotes_api.py`): her sembol için `{symbol, close, prev_close, change, date}`; `change` = son kapanış / önceki kapanış − 1. Veri grafiğin kullandığı depodan (gerekirse yenilenir). Verisi alınamayan sembol `close: null` ve `error` ile döner; diğerleri etkilenmez. Bilinmeyen sembol reddedilmez, hata satırı olur. En fazla 60 sembol; boş liste 422.
- Ekran (`tests/tarayici/test_listelerim.py`): liste satırında fiyat ve renkli yüzde değişim; liste ya da sembol değişince korunur; fiyatlar gelmeden liste kullanılabilir (satırlar hemen çizilir, fiyatlar sonradan dolar); kullanıcı listelerinde de görünür.

**Dokunulacak dosyalar:** `src/stratlab/web/quotes_api.py`, `src/stratlab/web/app.py`, `src/stratlab/web/static/js/list-panel.js`, `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/js/state.js`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `tests/test_quotes_api.py`, `tests/tarayici/test_listelerim.py`

**Kapsam dışı:** Canlı (gün içi) fiyat, kendiliğinden yenileme, değişime göre sıralama, fiyat alarmı.

**Örnek girdi → çıktı:** `GET /api/quotes?symbols=THYAO.IS` → `[{"symbol": "THYAO.IS", "close": 158.82, "prev_close": 151.61, "change": 0.0475, "date": "2026-11-27"}]`.

## [x] G-115: Dış veri katmanı: yayın tarihli makro seriler (`data/macro.py`)

**Hedef:** Enflasyon gibi dış seriler **yayın tarihiyle** saklansın ve "o gün bilinen değer" sorulabilsin; böylece testler ve ileride nedensellik sınamaları geleceğe bakmaz. Sermaye eğrisi enflasyondan arındırılabilsin (reel getiri). Bu görev saf Python katmanını yazar; gerçek veriyi indiren iş akışı ve ekran ayrı görevde (Claude).

**Bitme şartı (test):**
- Yeni modül `src/stratlab/data/macro.py`. Klasör: `STRATLAB_MAKRO_DIR` ortam değişkeni, yoksa depo kökündeki `veri/makro` (`data/rates.py`'deki `_REPO_RATES_DIR` gibi dosyanın yerinden hesaplanır).
- Dosya biçimi `<klasör>/<ad>.csv`, sütunlar tam olarak `period,value,published`: `period` değerin ait olduğu dönem (YYYY-AA-GG), `published` değerin kamuya açıklandığı gün. Seri adı `^[a-z0-9_]{1,40}$`; değilse okurken `KeyError`, yazarken `ValueError` (mesajda "ad").
- `load_series(name) -> pd.DataFrame`: sütunlar `period`, `value`, `published` (tarihler `datetime64`, `value` `float`), `period`'a göre sıralı, indeks 0..n-1. Dosya yoksa `KeyError` (mesajda ad). Doğrulama hataları `ValueError`, Türkçe mesajla:
  - eksik sütun → mesajda sütunun adı; `period` artan sırada değil → "sıralı"; aynı `period` iki kez → "iki kez"; `published < period` → "yayın tarihi"; sayı olmayan `value` → "sayı".
- `save_series(name, frame)`: aynı doğrulamadan geçirir, sonra atomik yazar (geçici dosya + `os.replace`; hata olursa eski dosya bozulmaz, `.tmp` kalmaz). Tarihler `YYYY-AA-GG`, satır sonu `\n`, değerler `repr(float)` gibi (`310.0`, `311.5`).
- `as_of(series, index) -> pd.Series`: `series` ad ya da `load_series` tablosu. Her gün için **o gün ya da daha önce yayımlanmış** satırlar arasından `period`'u en yeni olanın değeri; hiçbiri yayımlanmamışsa `NaN`. Dönen serinin indeksi `pd.DatetimeIndex(index)`, adı serinin adı (tablo verildiyse `None`).
- `list_series() -> list[dict]`: `<klasör>/seriler.csv` kataloğundaki sırayla (sütunlar `name,title,unit,frequency,source`); her biri bu beş alan + `rows` (dosyadaki satır sayısı; dosya yoksa 0), `last_period`, `last_published` (YYYY-AA-GG; dosya yoksa `None`). Katalog yoksa `[]`.
- `parse_fred_csv(text, lag_days) -> pd.DataFrame`: FRED'in CSV çıktısını (`observation_date,<KOD>` başlıklı; eksik değer `.`) tabloya çevirir; eksik değerli satırlar atlanır; `published = period + lag_days gün`. Başlık FRED biçiminde değilse `ValueError` (mesajda "FRED"); `lag_days < 0` → `ValueError` (mesajda "lag_days").
- `real_equity(equity, price_index) -> pd.Series`: `equity / (price_index / price_index.iloc[0])`. İndeksler aynı değilse `ValueError` (mesajda "tarih"); `price_index`'te `NaN` varsa `ValueError` (mesajda "enflasyon verisi").
- Kendi testlerin `tests/test_macro.py`'de: her madde; ayrıca `as_of`'un aynı gün yayımlanan iki dönemde en yeni dönemi seçtiği ve boş indeksle boş seri döndürdüğü.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g115.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/data/macro.py`, `tests/test_macro.py`

**Kapsam dışı:** Gerçek veri dosyaları ve internetten indirme (sayı uydurma: `veri/makro/` altına dosya ekleme), `data/rates.py` (faiz verisi; değişmez), `src/stratlab/web/` altındaki her şey, ekran.

**Örnek girdi → çıktı:** Ocak TÜFE'si 5 Şubat'ta yayımlandıysa `as_of("tufe_tr", ["2024-02-04", "2024-02-05"])` → `[NaN, 100.0]`.

## [x] G-118: Gerçek enflasyon verisi ve strateji sonucunda reel getiri

**Yapan:** Claude (Yağız onayı, 06.12: "devam"). Ajan bu görevi almaz.

Önce G-115 bitmeli.

**Hedef:** ABD, Türkiye, Almanya ve Birleşik Krallık TÜFE'si kaynaktan (FRED, OECD) indirilip `veri/makro/` altında dursun; strateji testinin sonucu enflasyondan arındırılmış (reel) getiriyi de göstersin.

**Bitme şartı (test):**
- Katalog `veri/makro/seriler.csv` (G-115 sütunları + `provider`, `code`, `lag_days`, `currency`): `cpi_us` (FRED CPIAUCSL, USD), `tufe_tr` (OECD, TRY), `cpi_de` (OECD, EUR), `cpi_uk` (OECD, GBP); gecikme 45 gün.
- `python -m stratlab.data.macro_update` (`update_all(fetch, folder)`): katalogdaki serileri indirir (FRED ve OECD çıktısı ayrı ayrıştırılır; OECD çıktısında birden fazla seri varsa hata), `published = dönem + lag_days` ile yazar. Kaynak bozuk, boş, eskisinden kısa ya da pozitif olmayan değerli ise o seri yazılmaz ve eski dosya kalır; bir serinin hatası diğerlerini durdurmaz; değişiklik yoksa dosya değişmez.
- İş akışı `.github/workflows/makro-veri.yml`: ayda bir ve elle; fark varsa `altyapi/makro-<tarih>` dalında öneri açar, kendiliğinden birleştirmez. Betik değişen önerilerde canlı kaynakla denenir (öneri açmadan).
- `POST /api/strategy/test` cevabında `real`: `series`, `title`, `last_period`, `inflation`, `total_return`, `benchmark_total_return`. Seri ölçüm para birimine göre seçilir (USD ölçümü ya da USD varlık → `cpi_us`; TRY → `tufe_tr`; EUR → `cpi_de`; GBP → `cpi_uk`) ve her gün **o gün yayımlanmış** son değerle hizalanır.
- Veri yoksa, para birimi için seri tanımlı değilse, test seriden önce başlıyorsa ya da seri testin sonunu kapsamıyorsa (son yayından 75 günden fazla sonra) `real` `null` olur ve nedeni `notes`'ta yazar; son değer ileri taşınmaz.
- Ekran: özet kartlarının altında tek satır "Reel getiri · Reel al-tut · Enflasyon (dönem)"; notlarda hangi seriyle arındırıldığı. Veri yokken satır görünmez, not görünür.
- Testlerde makro klasörü geçicidir (`STRATLAB_MAKRO_DIR`); testler depodaki veriye bağlı değildir.

**Dokunulacak dosyalar:** `src/stratlab/data/macro_update.py`, `src/stratlab/web/real_returns.py`, `src/stratlab/web/app.py`, `src/stratlab/web/static/js/strategy.js`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/static/index.html`, `veri/makro/seriler.csv`, `veri/makro/README.md`, `.github/workflows/makro-veri.yml`, `tests/conftest.py`, `tests/test_macro_update.py`, `tests/test_real_returns.py`, `tests/tarayici/test_strateji_paneli.py`

**Kapsam dışı:** Toplu test, tarama ve geçmiş sayfasında reel getiri; reel Sharpe ve reel düşüş; euro bölgesi ortalaması (EUR için Almanya kullanılır); makro serileri grafikte gösterme; faiz verisi (`data/rates.py`).

**Örnek girdi → çıktı:** nominal +%100, dönemde enflasyon +%60 → `real.total_return` = `2.0 / 1.6 − 1` = `0.25`.

## [x] G-117: Web ekranı: sonuç geçmişi ve karşılaştırma

**Yapan:** Claude (Yağız onayı, 06.12). Ajan bu görevi almaz.

Önce G-113 bitmeli.

**Hedef:** Tek sembol, toplu test ve tarama sonuçları kendiliğinden geçmişe kaydedilsin; "Geçmiş" sayfasında listelensin, seçilenler yan yana (deflated Sharpe ile) karşılaştırılsın, silinebilsin.

**Bitme şartı (test):**
- API (`src/stratlab/web/history_api.py`): `GET /api/history`, `GET /api/history/{id}`, `DELETE /api/history/{id}` (kendi sayfamızdan), `POST /api/history/compare`. Test, toplu test ve tarama yolları başarılı sonucu `record_result` ile kaydeder.
- Ekran: üst çubukta "Geçmiş" sayfası; tablo (tarih, strateji, hedef, dönem, getiri, Sharpe, al-tut); satır seçip "Karşılaştır"; "Kodu aç" stratejiyi editöre yükler; iki basışla silme.

**Dokunulacak dosyalar:** `src/stratlab/web/history_api.py`, `src/stratlab/web/app.py`, `src/stratlab/web/batch_api.py`, `src/stratlab/web/sweep_api.py`, `src/stratlab/web/static/js/history.js`, `src/stratlab/web/static/js/pages.js`, `src/stratlab/web/static/js/api.js`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `tests/test_history_api.py`, `tests/tarayici/test_gecmis_sayfasi.py`

**Kapsam dışı:** Sermaye eğrilerini saklama ve üst üste çizme, dışa aktarma.

**Örnek girdi → çıktı:** iki test yap → "Geçmiş"te iki satır → ikisini seç, "Karşılaştır" → yan yana tablo.

## [x] G-111: Test varsayımları: ertesi gün açılışı, ödünç maliyeti, USD bazında ölçüm

**Yapan:** Claude (Yağız onayı, 06.12). Ajan bu görevi almaz.

**Hedef:** Strateji testi ve toplu test, geçmişteki varsayılan alım satımı daha gerçekçi hesaplayabilsin. Çekirdek hazır (G-056 … G-058); bu görev ekrana bağlar. Gerçek emir gönderilmez; bunlar sadece testin hesap varsayımlarıdır.

**Bitme şartı (test):**
- `src/stratlab/web/assumptions.py`: `Assumptions` (`execution`: `close` | `next_open`; `borrow_bps` 0–5000; `currency`: `local` | `USD`), fiyatları ölçüm para birimine çeviren ve motor seçeneklerini üreten yardımcılar.
- `POST /api/strategy/test` ve `POST /api/strategy/batch` isteğe bağlı `assumptions` alır (`tests/test_assumptions_api.py`):
  - `next_open`: sonuç, motorun açılış fiyatıyla hesabına eşit ve `close` sonucundan farklı. Açılış fiyatı olmayan günlerde önceki kapanış kullanılır ve not düşülür.
  - `borrow_bps`: açığa satan stratejide getiriyi düşürür; sadece alan stratejide etkisizdir.
  - `USD`: TRY varlık USD/TRY, EUR varlık EUR/USD kuruyla çevrilir; strateji kodu yine yerel fiyatı görür (pozisyonlar değişmez). Kur verisi yoksa Türkçe hata (tek sembolde 400, toplu testte o sembol `errors`'ta).
  - Geçersiz değer 422. Verilmezse eski davranış (kapanış, 0, yerel): var olan testler değişmeden geçer.
  - Cevapta `assumptions` ve `notes`.
- Ekran (`tests/tarayici/test_strateji_paneli.py`): "Varsayımlar" düğmesi ve penceresi (işlem zamanı, ödünç maliyeti, ölçüm para birimi); seçim tarayıcıda saklanır; özet başlığında görünür; hem "Test et" hem "Toplu test et" kullanır. Ekranın varsayılanı ertesi gün açılışı.

**Dokunulacak dosyalar:** `src/stratlab/web/assumptions.py` (yeni), `src/stratlab/web/app.py`, `src/stratlab/web/batch_api.py`, `src/stratlab/web/static/js/assumptions.js` (yeni), `strategy.js`, `strategy-batch.js`, `api.js`, `index.html`, `app.css`, testler.

**Kapsam dışı:** Nakit getirisi (faiz) seçeneği: G-115'teki veriyle. Araştırma ajanının değerlendirmesi (kapanışta işlem varsayar; ayrı karar). Saatlik veride test.

**Örnek girdi → çıktı:** `assumptions: {"execution": "next_open", "currency": "USD"}` + THYAO.IS → sonuç USD bazında, işlemler ertesi gün açılışından.

## [x] G-110: Sadeleştirme 2: ön yüzde `app.js`'yi bölmek ve ortak yardımcıları tek yere toplamak

**Yapan:** Claude (Yağız onayı, 06.12: sınırlı sadeleştirme turu). Ajan bu görevi almaz.

**Hedef:** Her web görevinin dokunduğu `app.js` (1026 satır) konu başına modüllere bölünsün; sayfa modüllerinde kopyalanmış yardımcılar tek yerde dursun. Ekranın davranışı değişmez.

**Bitme şartı (test):**
- Var olan bütün tarayıcı testleri (`tests/tarayici`) **değişmeden** geçer.
- `app.js` en fazla 550 satır. Yeni modüller: `state.js` (ortak durum), `dom.js` (`$`, `element`, `span`, `card`, durum mesajı), `indicator-panel.js` (grafikteki göstergeler ve ayar penceresi), `financials-view.js` (Finansallar sekmesi), `list-panel.js` (sağ paneldeki listeler).
- `$` ve `element` sadece `dom.js`'de tanımlı; `isMissing`, `percent`, `decimal`, `tone`, `isoDay` sadece `format.js`'de (`tests/test_web_frontend.py`).
- `format.js`'ye taşınan biçim fonksiyonlarının birim testleri (`tests/js/format.test.mjs`): `percent(0.123, true)` → `+%12,3`; `decimal(null)` → `–`; `tone(-1)` → `asagi`; `isoDay("2024-11-29")` → `29.11.2024`.
- Tarayıcı konsolunda hata yok (tarayıcı testleri bunu zaten sınar).

**Dokunulacak dosyalar:** `src/stratlab/web/static/js/` altındaki dosyalar, `tests/test_web_frontend.py`, `tests/js/format.test.mjs`.

**Kapsam dışı:** Davranış ya da görünüş değişikliği, `index.html`, `app.css`, sunucu tarafı. Tarayıcı sayfasındaki tek ondalıklı RSI biçimi ve fiyat biçimleri yerel kalır (farklı hane sayısı).

**Örnek girdi → çıktı:** `import { $, element } from './dom.js'` her sayfa modülünde aynı.

## Faiz ve reel getiri turu (2026-12-06, Yağız onayı: "şimdi sırayla devam et")

Sorun: ekrandaki testlerde boşta duran para faiz kazanmıyor ve Sharpe faiz düşülmeden ölçülüyor. Faiz yüksekken (TRY) bu, çoğu zaman nakitte duran stratejileri olduğundan kötü, Sharpe'ı ise olduğundan iyi gösterir. Çekirdekte karşılığı var (`run_backtest(cash_returns=…)`, `sharpe(cash_returns=…)`, `data/rates.py`; G-051, G-052); bu tur onu ekrandaki bütün testlere bağlar ve reel getiriyi toplu test, tarama ve geçmişe taşır. Sıra: G-119, G-120, G-121 (ajan; birbirinden bağımsız saf Python) → G-122 (Claude; API ve ekran).

## [x] G-119: Nakit getirisi serileri (`data/cash.py`)

**Hedef:** Bir test için iki günlük seri tek çağrıyla hazırlansın: boşta duran paranın kazandığı getiri (ölçüm para biriminde) ve Sharpe'ın ölçüleceği risksiz getiri. Faiz verisi eksikse sessizce 0 sayılmasın, not düşülsün.

**Bitme şartı (test):**
- Yeni modül `src/stratlab/data/cash.py`, tek dışa açık fonksiyon:
  `cash_series(index, asset_currency, measure_currency=None, usd_per_unit=None, rates_dir=None) -> dict`
  - Döner: `{"idle": pd.Series, "risk_free": pd.Series, "notes": list[str]}`; iki serinin indeksi `pd.DatetimeIndex(index)`, `NaN` yok.
  - `measure_currency` verilmezse `asset_currency` sayılır. `rates_dir` aynen `stratlab.data.rates.load_rates`'e geçer (`None` ise varsayılan klasör).
  - Yerel nakit getirisi = `stratlab.data.rates.daily_cash_returns(index, load_rates(asset_currency, rates_dir))` (yeniden yazma; bu iki fonksiyonu kullan).
  - Ölçüm parası varlığın parasıyla aynıysa: `idle` = `risk_free` = yerel nakit getirisi (`usd_per_unit` kullanılmaz).
  - Ölçüm parası `"USD"`, varlığın parası başka ise: `idle` = `(1 + yerel) × (usd_per_unit / usd_per_unit.shift(1)) − 1` (ilk gün 0); `risk_free` = USD'nin nakit getirisi (`daily_cash_returns(index, load_rates("USD", rates_dir))`). `usd_per_unit`: 1 birim yerel paranın dolar değeri, `index` ile aynı tarihlerde.
- Hatalar (`ValueError`):
  - ölçüm parası varlığın parası da `"USD"` de değilse → mesajda "USD";
  - çevrim gerekirken `usd_per_unit` verilmemişse, tarihleri `index` ile aynı değilse, `NaN` ya da pozitif olmayan değer içeriyorsa → mesajda "usd_per_unit".
- Notlar (önce varlığın parası, sonra ölçüm parası; aynı para bir kez; `index` boşsa not yok):
  - faiz dosyası yok ya da boş → `"{PARA} için faiz verisi yok; nakit getirisi 0 sayıldı."`
  - `index[0]` ilk faiz tarihinden önce → `"{PARA} faiz verisi {YYYY-AA-GG} tarihinde başlıyor; daha eski günlerde nakit getirisi 0 sayıldı."`
- Kendi testlerin `tests/test_cash.py`'de: aynı para; USD ölçümü (kur sabitken `idle` yerel getiriye eşit); her hata; iki not; boş indeks.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g119.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/stratlab/data/cash.py`, `tests/test_cash.py`

**Kapsam dışı:** `src/stratlab/data/rates.py` ve `veri/faiz/` (değişmez), `src/stratlab/web/` altındaki her şey, kur verisini okumak (kur dışarıdan verilir), enflasyon.

**Örnek girdi → çıktı:** TRY faizi %45, ardışık iki işlem günü → `cash_series(index, "TRY")["idle"].iloc[1]` = `1.45 ** (1/365) − 1`.

## [x] G-120: Tarama raporunda ve sonuç istatistiğinde Sharpe faize göre (`risk_free`)

**Hedef:** Parametre taraması ve sonuç geçmişi, Sharpe'ı risksiz getirinin üstündeki fazla getiriyle ölçebilsin; böylece çoğu zaman nakitte durup faiz toplayan kombinasyon "en iyi" görünmesin.

**Bitme şartı (test):**
- `src/stratlab/validation/code_sweep.py`: `sweep_report(..., risk_free: pd.Series | None = None)` (yeni, sonda, adla verilen parametre). `None` ise bütün çıktılar bugünküyle aynı.
- `risk_free` verilmişse (günlük risksiz getiri, `close` ile aynı tarihlerde):
  - tarihleri `close.index` ile aynı değilse ya da `NaN` içeriyorsa `ValueError` (mesajda "risk_free");
  - her kombinasyonun ve al-tut'un `sharpe` değeri `stratlab.metrics.equity_metrics(sermaye, risk_free)["sharpe"]` (yani `sharpe(sermaye, cash_returns=risk_free)`); `total_return` ve `max_drawdown` değişmez; sıralama ve `best` bu Sharpe'a göre;
  - deflated Sharpe: günlük getiri yerine günlük **fazla** getiri (`sermaye.pct_change().dropna() − risk_free`) kullanılır; hem kombinasyonların günlük Sharpe'larında (fazla getirinin ortalaması / getirinin standart sapması; `metrics.basic.sharpe` ile aynı payda — ajanın seçimi, 06.12'de kabul edildi, bkz. `KARARLAR.md`) hem `deflated_sharpe`'a verilen en iyi seride;
  - kayan pencere: eğitim Sharpe'ı `sharpe(sermaye.loc[eğitim], cash_returns=risk_free)`; `test_return` ve `bench_return` hesabı değişmez.
- `src/stratlab/results/history.py`: `daily_stats(equity, risk_free: pd.Series | None = None)`. Verilmişse dört istatistik (`sr_daily`, `skew`, `kurt`, `n_days`) fazla getiri serisinden (`equity.pct_change().dropna() − risk_free`) hesaplanır; `risk_free` getirinin bütün günlerini kapsamıyorsa ya da `NaN` içeriyorsa `ValueError` (mesajda "risk_free"). `None` döndüren koşullar aynı kalır (30 günden az ya da standart sapma ~0), fazla getiri üzerinden: hep nakitte duran sermaye için `None`.
- Kendi testlerin `tests/test_code_sweep_risk_free.py`'de: `risk_free=None` ile çıktının değişmediği; sıfırlardan oluşan `risk_free` ile Sharpe'ların aynı kaldığı; hatalar; `daily_stats`'ın iki hali.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g120.py` (parametreler eklenene kadar kendini atlar; görev bitince **atlanmadan** geçmeli).

**Dokunulacak dosyalar:** `src/stratlab/validation/code_sweep.py`, `src/stratlab/results/history.py`, `tests/test_code_sweep_risk_free.py`

**Kapsam dışı:** `src/stratlab/metrics/` (değişmez; `sharpe` ve `equity_metrics` zaten `cash_returns` alıyor), `src/stratlab/validation/dsr.py`, `record_result` ve `comparison` (değişmez), `src/stratlab/web/` altındaki her şey.

**Örnek girdi → çıktı:** günlük %0,06 faizde, on günde bir içeride olan kombinasyonun nominal Sharpe'ı 2,16, faize göre −0,22; hep içeride olanınki 1,73 ve 0,96 → `risk_free` ile `best` hep içeride olandır.

## [x] G-121: Portföy hesabında nakit getirisi (`run_portfolio`, `evaluate_candidate`)

**Hedef:** Toplu testin portföy özeti de boşta duran paraya faiz işletsin ve Sharpe'ı faize göre ölçsün (tek varlık motoru bunu zaten yapıyor).

**Bitme şartı (test):**
- `src/stratlab/engine/portfolio.py`: `run_portfolio(closes, weights, cost_bps=0.0, cash_returns: pd.Series | None = None)`.
  - `None` ise sonuç bugünküyle bit bit aynı.
  - Verilmişse: gün t (t ≥ 1) getirisine `(1 − Σ|w_{t−1}|) × cash_returns[t]` eklenir (açık pozisyon da sermaye kullanır: mutlak ağırlık). Maliyet hesabı ve çarpanların sırası değişmez.
  - `cash_returns` tarihleri `closes.index` ile aynı değilse ya da `NaN` içeriyorsa `ValueError` (mesajda "cash_returns").
  - Tek varlıklı portföy, aynı pozisyonlarla `run_backtest(close, positions, cost_bps, cash_returns=…)` (kapanışta işlem) ile aynı sermayeyi vermeli.
- `src/stratlab/research/evaluate.py`: `evaluate_candidate(frames, positions, cost_bps, cash_returns: pd.Series | None = None, risk_free: pd.Series | None = None)`.
  - İkisi de `None` ise çıktı bugünküyle aynı.
  - `cash_returns` (boştaki paranın getirisi) verilmişse dört `run_portfolio` çağrısının hepsine (strateji, eşit ağırlık, iki kat maliyetli ikisi) geçer.
  - Sharpe'ın ölçüldüğü seri: `risk_free` verilmişse o, verilmemişse `cash_returns`; `metrics` ve `benchmark` `equity_metrics(sermaye, o seri)` ile hesaplanır. (İkisi ayrı olabilir: dolar bazında ölçümde boştaki TL'nin dolar getirisi `cash_returns`, dolar faizi `risk_free`.)
  - `risk_free` sermayenin bütün günlerini kapsamıyorsa `sharpe`'ın `ValueError`'u çıkar.
  - `cash_returns` hizalanmış kapanışların (`align_closes(frames)`) tarihleriyle aynı olmalı; değilse `run_portfolio`'nun `ValueError`'u çıkar.
- Kendi testlerin `tests/test_portfolio_cash.py`'de: `None` ile değişmezlik; tam yatırımlı portföyde fark olmaması; hiç pozisyonsuz portföyün sermayesinin `(1 + cash_returns).cumprod()` olması; hatalar.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g121.py` (parametreler eklenene kadar kendini atlar; görev bitince **atlanmadan** geçmeli).

**Dokunulacak dosyalar:** `src/stratlab/engine/portfolio.py`, `src/stratlab/research/evaluate.py`, `tests/test_portfolio_cash.py`

**Kapsam dışı:** `src/stratlab/engine/backtest.py` ve `src/stratlab/metrics/` (değişmez), `src/stratlab/research/session.py` (araştırma ajanı şimdilik faizsiz çağırır), `src/stratlab/web/` altındaki her şey, ödünç maliyeti.

**Örnek girdi → çıktı:** ağırlıklar hep `{A: 0.5, B: 0}`, günlük nakit getirisi %0,05 → her gün getiriye `0.5 × 0.0005` eklenir.

## [x] G-122: Web: boştaki nakde faiz, Sharpe faize göre; reel getiri toplu test, tarama ve geçmişte

**Yapan:** Claude (Yağız onayı, 06.12: "şimdi sırayla devam et"). Ajan bu görevi almaz.

Önce G-119, G-120 ve G-121 bitmeli.

**Hedef:** Ekrandaki bütün testlerde (tek sembol, toplu test, tarama) boşta duran para faiz kazansın ve Sharpe faize göre ölçülsün; reel getiri toplu testte, taramada ve geçmiş sayfasında da görünsün.

**Bitme şartı (test):**
- Test varsayımlarına `cash` eklenir: `"none"` (eski davranış; API'nin varsayılanı) ya da `"rate"` (ekranın varsayılanı). `"rate"`: boştaki nakit varlığın para biriminin faizini kazanır (USD ölçümünde kurla çevrilir); Sharpe ölçüm para biriminin faizine göre ölçülür (`cash_series`, G-119).
- `/api/strategy/test`, `/api/strategy/batch` (satırlar ve portföy özeti, G-121) ve `/api/strategy/sweep` (G-120) bu varsayımı uygular; faiz verisi eksikse cevabın `notes` alanında yazar.
- Geçmişe yazılan istatistik (deflated Sharpe için) faize göre hesaplanır (`daily_stats(risk_free=…)`, G-120).
- Reel getiri: toplu testte sembol satırlarında ve portföy özetinde; taramada en iyi kombinasyon ve al-tut için; geçmiş kayıtlarında (`metrics.real_total_return`) ve geçmiş sayfasında sütun olarak. Veri eksikse boş kalır, nedeni not olur.
- Ekran: "⚙" penceresinde "Boştaki nakit: faiz kazanır / kazanmaz"; düğme etiketinde görünür; Sharpe kartının açıklamasında "faize göre" yazar.
- Tarayıcı testleri: varsayım değişince sonuç değişir; faiz verisi yokken not görünür; toplu test ve geçmiş tabloları yeni sütunla çalışır.

**Dokunulacak dosyalar:** `src/stratlab/web/assumptions.py`, `src/stratlab/web/app.py`, `src/stratlab/web/batch_api.py`, `src/stratlab/web/sweep_api.py`, `src/stratlab/web/history_api.py`, `src/stratlab/web/real_returns.py`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/static/js/assumptions.js`, `src/stratlab/web/static/js/strategy.js`, `src/stratlab/web/static/js/strategy-batch.js`, `src/stratlab/web/static/js/strategy-sweep.js`, `src/stratlab/web/static/js/history.js`, `tests/test_assumptions_api.py`, `tests/test_batch_api.py`, `tests/test_sweep_route.py`, `tests/test_history_api.py`, `tests/test_real_returns.py`, `tests/test_cash_assumption.py`, `tests/tarayici/test_strateji_paneli.py`, `src/stratlab/web/static/js/dom.js`, `src/stratlab/research/evaluate.py` ve `src/stratlab/results/history.py` (sadece modül açıklamaları)

**Kapsam dışı:** Faiz dosyalarını kendiliğinden güncellemek (`veri/faiz/` elle güncelleniyor); araştırma ajanının değerlendirmesi (`research/session.py`); reel Sharpe.

**Örnek girdi → çıktı:** TRY faizi %40 iken yılın yarısında nakitte duran strateji: `cash: "none"` ile o yarıda getiri 0; `cash: "rate"` ile yaklaşık +%18.

## [x] G-123: Yapay zeka araştırması ekrandaki testlerle aynı varsayımlarla; faizli ve faizsiz karşılaştırma

**Yapan:** Claude (Yağız onayı, 06.12: "bir faizli bir de faizsiz şekilde karşılaştırma seçeneği koyalım"). Ajan bu görevi almaz.

Önce G-122 bitmeli.

**Hedef:** Araştırma sayfası adayları strateji paneliyle aynı test varsayımlarıyla (işlem zamanı, para birimi, nakit faizi) değerlendirsin ve her adayın faizli ve faizsiz sonucu yan yana görülebilsin.

**Bitme şartı (test):**
- `/api/research/start` isteğinde `assumptions` (G-111/G-122 ile aynı model); verilmezse eski hesap (kapanışta işlem, faizsiz). Oturumla birlikte saklanır (`research_sessions.assumptions`; eski veritabanına sütun eklenir, eski oturumlarda boş kalır ve eski hesap kullanılır).
- Adayın sonucu toplu testin portföy özetiyle aynı hesaptan çıkar (`web/portfolio_measure.py`; toplu test de bunu kullanır): aynı kod, evren, maliyet ve varsayımla `metrics.total_return` ve `metrics.sharpe` eşittir.
- Her aday ayrıca öteki nakit varsayımıyla da ölçülür: `result.alt` (`cash`, `metrics`, `benchmark`, `stats`, `windows`, `cost`). Özet her aday için `alt_deflated_sharpe` ve `alt_decision` verir. Karşılaştırma ayrı deneme sayılmaz; "final testine hazır" kararı oturumun kendi varsayımına göre verilir.
- Final testi oturumun varsayımlarıyla yapılır ve o da `alt` içerir.
- Eksik faiz verisi ve portföy yaklaşımları sonucun `notes` alanında yazar.
- Ekran: araştırma ayarlarında "⚙ Varsayımlar" (strateji panelindeki pencereyi açar) ve seçimin özeti; durum satırında oturumun varsayımları; "Faizli ve faizsiz hesabı karşılaştır" kutusu (açıkken her adayın altında öteki hesabın satırı; seçim saklanır); aday ayrıntısında karşılaştırma ve notlar.

**Dokunulacak dosyalar:** `src/stratlab/web/portfolio_measure.py`, `src/stratlab/web/research_api.py`, `src/stratlab/web/batch_api.py`, `src/stratlab/research/session.py`, `src/stratlab/research/store.py`, `src/stratlab/web/static/index.html`, `src/stratlab/web/static/css/app.css`, `src/stratlab/web/static/js/research.js`, `src/stratlab/web/static/js/assumptions.js`, `tests/test_research_assumptions.py`, `tests/tarayici/test_arastirma.py`

**Kapsam dışı:** Modele verilen istek metni (`research/gemini.py`); adayların reel getirisi; portföy motorunda açılış fiyatı ve ödünç maliyeti.

**Örnek girdi → çıktı:** TRY faizi %40, "ortalama üstü" adayı: faizli hesapta toplam getiri faizsiz hesaptakinden yüksek (nakitteki günler faiz kazanır); "hep içeride" adayında getiri aynı, Sharpe faizli hesapta düşük.

## 11.12.2026'da taşınanlar (G-124 ve sonrası; `BACKLOG.md`'deki sırayla)

## [x] G-240: Tek testi hızlandırmak: Sharpe farkı testi, Monte Carlo ve işlem listesi (Yağız 11.12)

**Hedef:** "Test et" 20 yıllık günlük veride ~600 ms sürüyordu; 450 ms'si strateji değil üç yan hesaptı (Sharpe farkı testi 258 ms ve geçici ~260 MB bellek, Monte Carlo 167 ms, işlem listesi 25 ms). Üçü gün gün değil blok özetleriyle hesaplansın; sonuçlar aynı kalsın.

**Bitme şartı (test):** (`tests/test_tek_test_hizi.py`)
- Üç hesabın sonucu eski hesabın kopyasıyla aynı (göreli fark ≤ 1e-8; p değeri ve işlem listesi birebir)
- Sharpe farkı testi 20 yıllık seride 40 MB'tan az bellek ayırır (eski: ~260 MB)
- Monte Carlo aynı girdide eski hesaptan en az 5 kat hızlı
- İşlem listesi 20 yıllık seride gün başına okuma yapmaz (100'den az seri okuması; eski: ~11 bin)
- Sharpe farkı testinde tamamen düz örneklem (hep nakit) sayılmaz: eski kodda yuvarlama gürültüsü yüzünden sayılıyor, güven aralığının üst ucu 4e16 çıkabiliyordu

**Dokunulacak dosyalar:** `src/vela/validation/sharpe_test.py`, `src/vela/validation/monte_carlo.py`, `src/vela/ui/workshop.py`, `tests/test_tek_test_hizi.py`

**Kapsam dışı:** Yöntemler (örneklem sayısı, blok uzunluğu, tohum), sonuçların biçimi, arayüz, toplu test ve parametre taraması.

## [x] G-244: Parametre taramasını hızlandırmak: kayan pencere Sharpe'ları toplu (Yağız 11.12)

**Hedef:** Taramada her pencere × her kombinasyon için ayrı pandas Sharpe hesabı yapılıyordu (36 kombinasyon × 17 pencere = 612 çağrı, sürenin ~2/3'ü). Kombinasyonların getirileri tek tabloda tutulsun, pencere başına bir kez hesaplansın; seçilen parametreler ve getiriler aynı kalsın.

**Bitme şartı (test):** (`tests/test_tarama_hizi.py`)
- Kayan pencerede seçilen parametreler ve eğitim Sharpe'ları eski yöntemle aynı (nakit faizli, açığa satışlı ve sermayesi sıfıra inen adaylı durumlar dahil)
- 26 kombinasyon × 13 pencerede `sharpe()` pencere başına en fazla bir kez çağrılır (eski: 338 + 13)

**Dokunulacak dosyalar:** `src/vela/validation/walkforward.py` (G-241 walk-forward raporu birleşince hesap oraya taşındı), `tests/test_tarama_hizi.py`

**Kapsam dışı:** Kombinasyon başına backtest ve metrikler, deflated Sharpe, sağlamlık haritası, arayüz.

## [x] G-242: Küçük artıklar: kullanılmayan sabitler, dışa açık JS adları, üç kopya kod (Yağız 11.12)

**Hedef:** Ölü kod bekçisi sabitleri, `@property`'leri ve JS `export`'larını da denetlesin; bulduğu artıklar silinsin; üç yerde kopya olan kod tek yerde dursun.

**Bitme şartı (test):**
- `tests/test_olu_kod.py`: tanımı dışında kullanılmayan BÜYÜK_HARFLİ sabit ya da `@property` yok; hiçbir yerde kullanılmayan JS `export` yok
- `tests/test_download.py`: faiz, makro ve takvim güncellemeleri tek indirme yardımcısını (`data/download.py`) kullanır; yeniden deneme, hata mesajı ve başlıklar eskisi gibi
- Bütün eski testler geçer (parametre birleştirme `call_arguments`, dekoratör bulma `decorator_calls`)

**Dokunulacak dosyalar:** `src/vela/data/download.py` (yeni), `src/vela/data/{rates_fetch,macro_update,calendar_fetch,nightly}.py`, `src/vela/engine/risk.py`, `src/vela/strategies/{rules,python_strategy}.py`, `src/vela/indicators/{custom,formula}.py`, `src/vela/ui/saved_{strategies,indicators}.py`, `src/vela/web/assumptions.py`, `src/vela/web/static/js/drawings.js`, `tests/test_olu_kod.py`, `tests/test_download.py`, `tests/test_formula.py`

**Kapsam dışı:** Davranış değişikliği; `kur.bat` kurulum yolu ve Gemini ajanı dosyaları (Yağız 11.12: şimdilik kalsın).

## [x] G-245: Geleceğe bakma denetimi stratejiyi kesim başına bir kez çalıştırsın (Yağız 11.12)

**Yapan:** Claude. Ajan bu görevi almaz.

**Hedef:** Geleceğe bakma denetimi her kesimde stratejiyi iki kez çalıştırıyordu (önce sinyal, sonra pozisyon için). Sinyaller bir kez hesaplansın, pozisyon onlardan türetilsin; bulunan günler aynı kalsın.

**Bitme şartı (test):** (`tests/test_lookahead_hizi.py`)
- Varsayılan denetimde strateji en fazla 21 kez çalışır (eski: 43); kesim günleri verilince kesim sayısı kadar
- Geleceğe bakan ve bakmayan örnek stratejilerde bulunan günler eski denetimle aynı
- `positions_from(giriş, çıkış)` sonucu `positions()` ile aynı

**Dokunulacak dosyalar:** `src/vela/strategies/python_strategy.py`, `tests/test_lookahead_hizi.py`

**Kapsam dışı:** Kesim sayısı ve yerleri, gösterge denetimi (`indicators/custom.py`).

## [x] G-246: Karşılaştırma ve karma testinde kalan stratejilerin süreçleri önceden açılsın (Yağız 11.12)

**Yapan:** Claude. Ajan bu görevi almaz.

**Hedef:** Strateji karşılaştırma ve strateji karması her stratejiyi ayrı süreçte art arda çalıştırır; tek hazır süreç olduğundan ikinci ve sonraki her strateji yeni sürecin yüklenmesini (~0,4–0,8 sn) bekliyordu (istek süresinin %80–87'si). İstek, kalan strateji sayısı kadar (en çok 4) süreci aynı anda açtırsın. Yalıtım değişmesin: her iş yine kendi tek kullanımlık sürecinde.

**Bitme şartı (test):**
- `tests/test_sandbox.py`: `prewarm(3)` üç ayrı süreç bekletir, art arda üç iş bunları sırayla ve birer kez kullanır, sonra yine bir süreç bekler; bir işin izi sonrakine geçmez; sayı `MAX_WARM` ile sınırlı; `release_extra()` fazlaları kapatır; `VELA_HAZIR_SUREC=0` iken hiçbir şey açılmaz; ortam değişince eski süreçler iş almadan kapanır
- `tests/test_compare_api.py`, `tests/test_portfolio_api.py`: istek kalan strateji sayısıyla `prewarm` çağırır, bitince (yarıda kesilse de) fazla süreç kalmaz; sahte çalıştırıcıyla süreç açılmaz

**Dokunulacak dosyalar:** `src/vela/strategies/sandbox.py`, `src/vela/web/compare_api.py`, `src/vela/web/portfolio_api.py`, üç test dosyası

**Kapsam dışı:** Stratejileri aynı anda çalıştırmak (sıra ve deneme sayımı değişirdi), toplu test ve tarama (zaten tek süreç), açılış hızı.

**Örnek girdi → çıktı:** 8 stratejili karşılaştırma (4 çekirdek, sentetik 20 yıl): 4,1 sn → 1,9 sn; 3 strateji 1,30 → 0,81 sn; 4 kollu karma 2,4 → 1,3 sn.

## [x] G-127: Küçükler: reel getiri karşılaştırmada ve araştırmada, istekte test koşulları, yenilemede açık sayfa, çizim testleri

**Yapan:** Claude. Ajan bu görevi almaz.

**Hedef:** Önceki turlardan kalan dört küçük eksik kapansın.

**Bitme şartı (test):**
- Geçmiş sayfasının karşılaştırma tablosunda "Reel" ve "Al-tut reel" sütunları (`POST /api/history/compare` satırlarında `real_total_return`, `bench_real_total_return`; eski kayıtta `None`).
- Yapay zeka araştırmasında her adayın (ve final testinin) reel getirisi; enflasyon verisi yoksa `None` ve not (`tests/test_research_assumptions.py`).
- Modele verilen istekte oturumun test koşulları (işlem zamanı, nakit faizi, para birimi, maliyet) yazılır (`tests/test_research_gemini.py`).
- Sayfa yenilenince açık sayfa (araştırma, tarayıcı, geçmiş) geri gelir (`tests/tarayici/test_gecmis.py`).
- Çizim tarayıcı testleri tıklamadan önce tuvallerin de yerleşmesini bekler; ekran görüntüsü karşılaştırmasında sabit bekleme yok.

**Dokunulacak dosyalar:** `src/vela/web/history_api.py`, `src/vela/web/portfolio_measure.py`, `src/vela/web/assumptions.py`, `src/vela/web/research_api.py`, `src/vela/research/gemini.py`, `src/vela/web/static/js/app.js`, `src/vela/web/static/js/history.js`, `src/vela/web/static/js/research.js`, testler.

**Kapsam dışı:** `src/vela/results/history.py` (G-113 kabul testi satır alanlarını sabitler; reel getiri API'de eklenir).

**Örnek girdi → çıktı:** Geçmiş sayfasında "Araştırma" açıkken F5 → "Araştırma" sayfası açık kalır.

## [x] G-128: Faiz dosyalarının kendiliğinden güncellenmesi (FRED, BIS)

**Yapan:** Claude. Ajan bu görevi almaz. Önce G-124 bitmeli.

**Hedef:** `veri/faiz/` elle güncellenmesin: yeni politika faizi kararları kaynaklardan gelsin ve öneri olarak eklensin.

**Bitme şartı (test):**
- `python -m vela.data.rates_fetch`: EUR (FRED `ECBDFR`), USD (FRED `DFEDTARU`/`DFEDTARL` orta noktası), TRY (BIS `WS_CBPOL` `D.TR`); kaynaklar 06.12.2026'da GitHub makinesinden denendi. Var olan satırlar ve biçimleri değişmez; sadece son tarihten sonraki kararlar eklenir; kaynak son dosya gününde farklı değer verirse uyarı; boş, 45 günden eski ya da akla yatkın olmayan kaynak yazılmaz; bir paranın hatası diğerlerini durdurmaz (`tests/test_rates_fetch.py`, ağ yok).
- `makro-veri.yml` faizleri de indirir (her pazartesi ve ayın 20'si), öneriye `veri/faiz` de girer.

**Dokunulacak dosyalar:** `src/vela/data/rates_fetch.py`, `.github/workflows/makro-veri.yml`, `veri/faiz/README.md`, `tests/test_rates_fetch.py`.

**Kapsam dışı:** GBP faizi, geçmiş satırların kaynaktan yeniden yazılması, TCMB sitesinden okuma.

**Örnek girdi → çıktı:** dosyanın son satırı `2026-10-23,36.00`, BIS'te 2026-12-12'den 34,5 → `2026-12-12,34.50` eklenir.

## [x] G-129: Hazır stratejiler ve kural kurucu (web)

**Yapan:** Claude. Ajan bu görevi almaz. Önce G-126 bitmeli.

**Hedef:** Kod yazmadan strateji başlatılabilsin: beş klasik strateji menüden editöre, kural kurucu kurallardan koda.

**Bitme şartı (test):**
- `src/vela/strategies/templates.py`: beş şablon; her biri yerleşik stratejiyle (`ui.params.build_strategy`, varsayılan parametreler) aynı pozisyonları verir, geleceğe bakmaz (`tests/test_templates.py`).
- `GET /api/strategy/templates`, `POST /api/strategy/rules-code` (`web/builder_api.py`; hatalı kural 400/422) (`tests/test_builder_api.py`).
- Kod sekmesinde "Hazır stratejiler ▾" menüsü ve "Kural kurucu…" penceresi; kod editöre tarayıcının metin ekleme komutuyla yazılır (Ctrl+Z eski kodu getirir) (`tests/tarayici/test_strateji_kurma.py`).

**Dokunulacak dosyalar:** `src/vela/strategies/templates.py`, `src/vela/web/builder_api.py`, `src/vela/web/app.py`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/js/api.js`, `src/vela/web/static/js/strategy.js`, `src/vela/web/static/js/strategy-builder.js`, testler.

**Kapsam dışı:** Koddan kurallara geri çevirme; kural kurucuda NOT ve iç içe gruplar.

**Örnek girdi → çıktı:** "Hazır stratejiler ▾" → "RSI dönüşü (30/70)" → editörde `@strateji(ad="RSI dönüşü", …)`.

## [x] G-130: Stratejinin bugünkü durumu (web)

**Yapan:** Claude. Ajan bu görevi almaz. Önce G-125 bitmeli.

**Hedef:** Bir stratejinin (editördeki ya da kayıtlı) bir listenin her sembolünde şu an içeride mi, ne zamandan beri olduğu görülsün.

**Bitme şartı (test):**
- `POST /api/strategy/status` (`web/status_api.py`): bütün veri (final dönemi dahil) kullanılır; deneme sayılmaz, geçmişe yazılmaz; verisi olmayan sembol hata satırı olur (`tests/test_status_api.py`).
- Alt panelde "Durum" sekmesi: strateji ve liste seçimi, özet kartları, tablo (bugün değişenler üstte); satır grafiği açar (`tests/tarayici/test_strateji_kurma.py`).

**Dokunulacak dosyalar:** `src/vela/web/status_api.py`, `src/vela/web/app.py`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/js/api.js`, `src/vela/web/static/js/strategy.js`, `src/vela/web/static/js/strategy-status.js`, testler.

**Kapsam dışı:** Getiri ölçümü, bildirim, zamanlanmış takip.

**Örnek girdi → çıktı:** "Ortalama kesişimi" + Emtia → her sembolde Uzun / Nakit, başlangıç günü, girişten beri değişim.

## [x] G-131: Strateji karşılaştırması: strateji × sembol tablosu (web)

**Yapan:** Claude. Ajan bu görevi almaz.

**Hedef:** Eski Streamlit karşılaştırma sayfasının karşılığı: birkaç strateji aynı listede yan yana, her sembolde Sharpe farkı ve "kaç sembolde al-tut'u geçti".

**Bitme şartı (test):**
- Toplu test sekmesinde "Karşılaştır…" penceresi (editördeki kod, hazır ve kayıtlı stratejiler); seçilen her strateji var olan toplu test yoluyla çalışır (her biri Geçmiş'e yazılır, her strateji × sembol bir deneme); sonuç strateji × sembol tablosu (`tests/tarayici/test_strateji_kurma.py`).

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/js/strategy.js`, `src/vela/web/static/js/strategy-batch.js`, `src/vela/web/static/js/strategy-compare.js`, testler.

**Kapsam dışı:** Final dönemi (tek sembolde yapılır), strateji başına deflated Sharpe (toplu kayıtta günlük istatistik yok).

**Örnek girdi → çıktı:** Editördeki kod + MACD, Emtia → 2 sütunlu tablo; başlıkta "al-tut'tan iyi 3/6".

## [x] G-124: Faiz kararları dosyası için değişim noktaları ve birleştirme (`data/rates_update.py`)

**Hedef:** Günlük politika faizi serisi (FRED, BIS) `veri/faiz/<PARA>.csv` biçimine (sadece faizin değiştiği günler) çevrilsin ve var olan dosyaya güvenle eklensin. İndirme ve kaynak ayrıştırma Claude'da; bu görev sadece hesap.

**Bitme şartı (test):**
- Yeni modül `src/vela/data/rates_update.py`, üç dışa açık fonksiyon:
  - `change_points(daily: pd.Series) -> pd.DataFrame`: girdi tarih indeksli yıllık faiz (yüzde), `NaN` olabilir, sırasız olabilir. Çıktı sütunları `date` (metin, `YYYY-AA-GG`), `annual_pct` (float); indeks 0'dan başlar. `NaN` atılır, değerler 4 ondalığa yuvarlanır; ilk geçerli gün ve değerin bir önceki geçerli değerden farklı olduğu her gün bir satır. Boş ya da hepsi `NaN` girdi → aynı sütunlarla boş tablo. Aynı tarih iki kez → `ValueError` (mesajda "tarih").
  - `midpoint(upper: pd.Series, lower: pd.Series) -> pd.Series`: hedef aralığın orta noktası (Fed); iki serinin ortak günleri, `NaN` olan günler düşer.
  - `merge_rates(existing: pd.DataFrame, update: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]`: ikisi de `date,annual_pct`. Dosyadaki satırlar aynen kalır; kaynaktan sadece dosyanın son tarihinden **sonraki** satırlar eklenir ve bir önceki satırla aynı değeri taşıyan satır eklenmez (değişim noktası kalır). Kaynağın dosyanın son tarihindeki değeri (o güne kadarki son satır) dosyadaki son değerden farklıysa bir not: `"Kaynağın {tarih} değeri ({kaynak}) dosyadakinden ({dosya}) farklı."` (sayılar `:g` biçiminde). Kaynakta o güne kadar satır yoksa not yok. Dosya boşsa sonuç kaynağın değişim noktalarıdır. Girdiler değişmez.
- Kendi testlerin `tests/test_rates_update.py`'de: her fonksiyon, her kenar durumu.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g124.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/vela/data/rates_update.py`, `tests/test_rates_update.py`

**Kapsam dışı:** İnternetten indirme ve kaynak biçimlerini (CSV) okumak, `src/vela/data/rates.py`, `veri/faiz/` altındaki dosyalar, iş akışları, `src/vela/web/` altındaki her şey.

**Örnek girdi → çıktı:** dosya `2026-06-17,2.25`; kaynak `2026-06-17,2.25`, `2026-09-16,2.5`, `2026-12-10,2.5` → `2026-06-17,2.25`, `2026-09-16,2.5`; not yok.

## [x] G-125: Stratejinin bugünkü durumu (`results/status.py`)

**Hedef:** Bir stratejinin pozisyon serisinden "şu an içeride mi, ne zamandan beri, girişten bu yana ne oldu" özeti çıksın; izleme listesindeki her sembol için ekranda gösterilecek (API ve ekran Claude'da).

**Bitme şartı (test):**
- Yeni modül `src/vela/results/status.py`, iki dışa açık fonksiyon:
  - `position_status(positions: pd.Series, close: pd.Series) -> dict`: `positions` günlük 1 / 0 / −1 (int ya da float), `close` kapanış; ikisinin indeksi aynı. Döner (bütün değerler düz Python tipi: `str`, `int`, `float`, `bool`, `None`; numpy tipi yok):
    - `state`: son gündeki pozisyon: 1 → `"uzun"`, −1 → `"kisa"`, 0 → `"nakit"`.
    - `since`: son günle aynı pozisyondaki kesintisiz dönemin ilk günü (`YYYY-AA-GG`); `bars`: o dönemin gün sayısı (son gün dahil).
    - `previous_state`: o dönemden önceki pozisyonun adı; pozisyon hiç değişmediyse `None`.
    - `changed_today`: pozisyon son gün değiştiyse `True` (tek günlük seride `False`).
    - `last_date`: son gün.
    - `entry_price`: `state` uzun ya da kısa ise `since` günündeki kapanış, nakitte `None`. `change`: uzunda `son kapanış / entry_price − 1`, kısada bunun eksi işaretlisi, nakitte `None` (oran: 0,05 = %5). Kapanış `NaN` ise ikisi de `None`.
    - Hatalar (`ValueError`): boş seri (mesajda "boş"); indeksler aynı değil (mesajda "tarih"); 1, 0, −1 dışında değer (mesajda "pozisyon").
  - `summarize(rows: list[dict]) -> dict`: her satır `{"symbol", "status": <position_status çıktısı ya da None>, "error"?}`; döner `{"uzun", "kisa", "nakit", "changed_today", "errors"}` sayıları (`status` `None` ise hata sayılır).
- Kendi testlerin `tests/test_status.py`'de.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g125.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/vela/results/status.py`, `tests/test_status.py`

**Kapsam dışı:** Stratejiyi çalıştırmak (pozisyonlar dışarıdan gelir), `src/vela/forward/`, `src/vela/web/` altındaki her şey, işlem maliyeti, ertesi gün açılışı.

**Örnek girdi → çıktı:** pozisyonlar `[0, 0, 1, 1, 1, 1]`, kapanışlar `[100, 102, 101, 105, 110, 99]` → `state "uzun"`, `since` üçüncü gün, `bars 4`, `entry_price 101.0`, `change 99/101 − 1`.

## [x] G-126: Kural kurucudan Python strateji kodu (`strategies/rule_code.py`)

**Hedef:** Ekrandaki kural kurucu ("SMA(20) SMA(50)'yi yukarı keser" gibi) kod yazmadan strateji kursun; kurulan kurallar editöre giden, test, toplu test ve taramada aynen çalışan Python koduna çevrilsin.

**Bitme şartı (test):**
- Yeni modül `src/vela/strategies/rule_code.py`, tek dışa açık fonksiyon:
  `rules_to_code(name, entry, exit, entry_join="ve", exit_join="veya", direction="uzun") -> str`
  - `entry`, `exit`: kural sözlüklerinin listesi; biçim `vela.strategies.rules.rule_to_dict` çıktısı: `{"left": {"name", "params", "column"}, "op": ">" | "<" | "crosses_above" | "crosses_below", "right": <aynı biçimde gösterge> | sayı}`. `name == "close"` kapanış fiyatıdır (`f.close`); diğerleri gösterge kaydındaki adlar (`g.<ad>(...)`). Çok çıktılı göstergede `column` verilmezse ilk çıktı kullanılır (`rules.indicator_series` gibi).
  - Koşullar `entry_join` / `exit_join` ile birleşir: `"ve"` → `&`, `"veya"` → `|`. Her koşul `rules.rule_signal` ile aynı sonucu verir (kesişimler bir önceki günle karşılaştırılır; `NaN` → `False`).
  - Çıktı tek `@strateji(ad=..., parametreler={...}, yon=...)` fonksiyonu içeren kod: `vela.strategies.sandbox.check_code` ile geçer, `vela.strategies.python_strategy.compile_strategy` ile derlenir; `ad` ve `yon` aynen korunur (ad tırnak ve satır sonu içerebilir: güvenli yazılmalı, `json.dumps` gibi).
  - Parametreler: kuralda verilen her gösterge parametresi strateji parametresidir, adı `{gösterge}_{parametre}` (ör. `sma_window`); aynı ad başka bir tanım için gerekirse `_2`, `_3`… Aynı gösterge tanımı (aynı ad ve parametreler) tekrar geçerse aynı parametre ve aynı hesap kullanılır. Sayı olan sağ taraflar sırayla `esik_1`, `esik_2`… (önce giriş, sonra çıkış kuralları). Kuralda verilmeyen gösterge parametresi göstergenin varsayılanıyla hesaplanır ve parametre olmaz. `strategy.positions(prices, sma_window=10)` gibi geçersiz kılma çalışır.
  - Aynı girdi aynı kodu üretir.
  - Hatalar (`ValueError`): boş giriş listesi (mesajda "giriş"), boş çıkış listesi ("çıkış"), bilinmeyen işlem (mesajda işlemin kendisi), bilinmeyen gösterge (mesajda adı), göstergede olmayan çıktı (mesajda çıktı adı), bağlaç `ve` / `veya` dışında (mesajda verilen), yön `uzun` / `kisa` dışında (mesajda verilen), boş ad ("ad").
- Kendi testlerin `tests/test_rule_code.py`'de.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g126.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/vela/strategies/rule_code.py`, `tests/test_rule_code.py`

**Kapsam dışı:** `src/vela/strategies/rules.py`, `src/vela/strategies/python_strategy.py` ve `src/vela/strategies/sandbox.py` (değişmez), koddan kurallara geri çevirme, `src/vela/web/` altındaki her şey.

**Örnek girdi → çıktı:** giriş `sma(window=20) crosses_above sma(window=50)`, çıkış `sma(window=20) crosses_below sma(window=50)` → derlenen stratejinin pozisyonları `rules.rule_positions` ile aynı; `parametreler == {"sma_window": 20, "sma_window_2": 50}`.

## [x] G-132: Kendi göstergesini Python'la yazmak: derleme ve hesap (`indicators/custom.py`)

**Hedef:** Kullanıcı ekranda strateji gibi Python koduyla gösterge yazabilsin; bu modül kodu derler, hesaplar ve geleceğe bakmayı yakalar. Kodu ayrı süreçte çalıştırma, kayıt ve ekran Claude'da.

**Bitme şartı (test):**
- Yeni modül `src/vela/indicators/custom.py`:
  - `compile_indicator(code: str) -> CustomIndicator`. Kod tam bir fonksiyonu `@gosterge(ad: str, parametreler: dict | None = None, panel: "alt" | "fiyat" = "alt", seviyeler: list[float] | None = None)` ile işaretler; fonksiyon `(f, g, p)` alır (`vela.strategies.python_strategy.ProxyF`, `ProxyG` kullanılır; `p` parametrelerin isim alanı). Derleme ortamında `gosterge`, `pd`, `np` vardır (`python_strategy.compile_strategy` gibi).
  - Derleme hataları (`ValueError`): sözdizimi (mesajda "Sözdizimi hatası: satır N"), işaretli fonksiyon yok ("@gosterge"), birden çok ("Birden fazla"), `panel` geçersiz (mesajda verilen), ad boş ("ad"), parametre değeri sayı değil ya da `bool` ("parametre").
  - `CustomIndicator` (dataclass): `name`, `func`, `params` (dict), `panel`, `levels` (float tuple; verilmezse `()`).
  - `CustomIndicator.compute(prices, **params) -> pd.DataFrame`: dönüş `pd.Series` ise tek sütun `"deger"`; `dict[str, Series]` ise sözlük sırasıyla sütunlar (1–8 çıktı, adlar `^[a-z_][a-z0-9_]*$`). Her çıktı `prices` ile aynı indeks; `bool` seri 0.0/1.0 olur; sütunlar `float64`. Hatalar (`ValueError`): Series ya da sözlük değil ("Series"), indeks/uzunluk farklı ("fiyat verisi"), sayı değil ("sayı"), geçersiz çıktı adı (mesajda ad), 0 ya da 8'den çok çıktı ("çıktı"), fonksiyon hata verirse ("çalışırken"), bilinmeyen parametre ("Bilinmeyen parametre").
  - `CustomIndicator.param_specs() -> dict`: her parametre için `{"type": "int" | "float", "default", "min", "max", "step"}`; tür varsayılan değerin türü; `min < default < max`, `step > 0` (geniş sınırlar yeterli).
  - `lookahead_dates(indicator, prices, **params) -> list[pd.Timestamp]`: `python_strategy.lookahead_dates` gibi; verinin kısaltılmış hâllerinde (%30 … %100, 20 nokta) hesaplanan değerler bütün veriyle hesaplananlardan farklıysa o günler (NaN eşit sayılır, küçük kayan nokta farkı yok sayılır); kısaltılmış veride hata verirse kesimin son günü.
- Kendi testlerin `tests/test_custom_indicator.py`'de.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g132.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/vela/indicators/custom.py`, `tests/test_custom_indicator.py`

**Kapsam dışı:** `src/vela/strategies/sandbox.py`, `src/vela/strategies/python_strategy.py`, `src/vela/indicators/registry.py` (değişmez), kayıt dosyaları, `src/vela/web/` altındaki her şey.

**Örnek girdi → çıktı:** `@gosterge(ad="Yumuşak RSI", parametreler={"n": 14, "yumusatma": 3}, panel="alt", seviyeler=[30, 70])` + `return g.rsi(p.n).rolling(p.yumusatma).mean()` → tek sütun `deger`, `levels == (30.0, 70.0)`.

## [x] G-133: Alarmlar: kayıt ve tetiklenme (`ui/alarms.py`)

**Hedef:** Fiyat, koşul ve strateji alarmları saklansın; yeni fiyat verisinde hangi günlerde tetiklendikleri hesaplansın, olaylar listelensin. API, ekran ve kontrol zamanlaması Claude'da.

**Bitme şartı (test):**
- Yeni modül `src/vela/ui/alarms.py`. Kayıt tek JSON dosyasında: `VELA_ALARM_DOSYASI` ortam değişkeni, yoksa `veri/alarmlar.json` (`ui/watchlists.py` gibi). Alarm numaraları artarak gider, silinen numara tekrar kullanılmaz.
- `add_alarm(spec: dict, user: str = "ben", now: datetime | None = None) -> dict`. Ortak alanlar: `id`, `user`, `symbol`, `kind`, `note` (varsayılan `""`, en çok 200 karakter), `repeat` (`"her_sefer"` varsayılan ya da `"bir_kez"`), `active` (`True`), `created_at` (`now`, saniye hassasiyetinde ISO), `last_checked` (`None`). Türe göre: `"fiyat"` → `op` (`"ustune"` | `"altina"`), `level` (> 0, float); `"kosul"` → `formula` (tarayıcının formül dili, `vela.indicators.formula.parse_formula` ile doğrulanır; hatası `ValueError` olur); `"strateji"` → `strategy` (kayıtlı strateji dosya adı, boş olamaz). Fiyat alarmının anahtarları tam olarak: `id, user, symbol, kind, op, level, note, repeat, active, created_at, last_checked`.
- Doğrulama hataları (`ValueError`, kayıt yazılmaz): sembol yok ("sembol"), bilinmeyen tür (mesajda verilen), geçersiz `op` (mesajda verilen), seviye ≤ 0 ("seviye"), boş koşul ("koşul"), strateji yok ("strateji"), uzun not ("not"), geçersiz `repeat` (mesajda verilen).
- `list_alarms(user="ben")` (numara sırasıyla), `set_active(id, active) -> dict`, `delete_alarm(id)`; olmayan numara `KeyError`.
- `trigger_dates(alarm, prices, positions=None) -> list[str]`: tetiklenen günler (`YYYY-AA-GG`, artan). Fiyat: kapanış seviyenin üstüne (ya da altına) **geçtiği** gün (o gün koşul doğru, bir önceki gün yanlış; eşitlik geçmek sayılmaz). Koşul: formülün yanlıştan doğruya döndüğü gün (`formula.evaluate`). Strateji: `positions` değiştiği her gün (ilk gün sayılmaz); `positions` yoksa `ValueError` ("pozisyon"). Sadece `created_at` gününden **sonraki** ve `last_checked`'ten sonraki günler.
- `record_check(id, checked_date: str, triggers: list[str]) -> dict`: `last_checked` yazılır; her tetik için olay `{"alarm_id", "symbol", "date", "text": describe(alarm), "seen": False}`; `bir_kez` alarm tetiklendiyse `active=False`. Dosyada en yeni 200 olay tutulur.
- `list_events(user="ben", limit=50)` (tarihe göre en yeni önce), `unseen_count(user="ben")`, `mark_events_seen(user="ben")`.
- `describe(alarm) -> str`: `"THYAO.IS kapanışı 103 üstüne çıktı"`, `"THYAO.IS kapanışı 99.5 altına indi"` (seviye `:g`), `"AKBNK.IS: rsi(close, 14) < 30 doğru oldu"`, `"GARAN.IS: macd stratejisinin sinyali değişti"`.
- Kendi testlerin `tests/test_alarms.py`'de (yalnızca `tmp_path`).

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g133.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/vela/ui/alarms.py`, `tests/test_alarms.py`

**Kapsam dışı:** Fiyat indirmek, stratejiyi çalıştırmak (pozisyonlar dışarıdan gelir), bildirim göndermek, `src/vela/indicators/formula.py` (değişmez), `src/vela/web/` altındaki her şey.

**Örnek girdi → çıktı:** 3 Kasım'da kurulan "THYAO.IS 103 üstüne", kapanışlar 4–13 Kasım `99, 102, 105, 104, 98, 97, 103, 106` → `["2026-11-06", "2026-11-13"]`.

## [x] G-134: Piyasa özeti hesapları (`data/market_summary.py`)

**Hedef:** Piyasa özeti sayfası için dönem değişimleri, küçük grafik noktaları ve faiz özeti tek yerden hesaplansın. API ve sayfa Claude'da.

**Bitme şartı (test):**
- Yeni modül `src/vela/data/market_summary.py` (bütün dönüş değerleri düz Python tipi):
  - `period_changes(close: pd.Series) -> dict`: NaN atılır, tarihe göre sıralanır; boşsa `ValueError` ("boş"). Anahtarlar: `last`, `last_date` (`YYYY-AA-GG`), `"1g"` (bir önceki geçerli kapanışa göre), `"1h"` (7 takvim günü önce), `"1a"` (1 ay), `"3a"` (3 ay), `"ybb"` (önceki yılın 31 Aralık'ı), `"1y"` (1 yıl). Her dönem: `son / (hedef gün ya da öncesindeki son kapanış) − 1`; o güne kadar veri yoksa `None`. Ay ve yıl `pd.DateOffset` ile.
  - `sparkline(close, days=90, points=60) -> list[[str, float]]`: son `days` takvim gününün kapanışları, en çok `points` noktaya eşit aralıkla seyreltilir; son nokta her zaman son kapanış; tarihler artan; boş seri `[]`.
  - `rate_summary(rates: pd.Series, as_of=None) -> dict | None`: `rates` faiz kararları (tarih → yıllık %). `as_of` (verilmezse son karar) gününe kadar: `{"rate", "since" (son kararın günü), "previous" (bir önceki karar ya da None), "change" (rate − previous ya da None)}`; karar yoksa `None`.
- Kendi testlerin `tests/test_market_summary.py`'de.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g134.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/vela/data/market_summary.py`, `tests/test_market_summary.py`

**Kapsam dışı:** Veri indirmek, enflasyon (G-135), `src/vela/web/` altındaki her şey.

**Örnek girdi → çıktı:** faiz kararları `45 (2024-01-26), 50 (2024-03-22), 47.5 (2024-12-27)` → `{"rate": 47.5, "since": "2024-12-27", "previous": 50.0, "change": -2.5}`.

## [x] G-135: Dış serileri mum tarihlerine oturtmak (`data/external.py`)

**Hedef:** Politika faizi, yıllık enflasyon ve reel faiz grafiğin her mum gününde "o gün bilinen" değerle verilsin (geleceğe bakmadan). Grafikte alt panel (Claude) ve ileride strateji kodu bunu kullanacak.

**Bitme şartı (test):**
- Yeni modül `src/vela/data/external.py`:
  - `available() -> list[dict]`: `{"name", "title", "unit": "%"}`; adlar `faiz:TRY`, `faiz:EUR`, `faiz:USD`, `enflasyon:tufe_tr`, `enflasyon:cpi_us`, `enflasyon:cpi_de`, `enflasyon:cpi_uk`, `reel:TRY`, `reel:EUR`, `reel:USD`; başlıklar Türkçe.
  - `on_bars(name, index, rates_dir=None, macro_dir=None) -> pd.Series` (`float64`, verilen `index` ve sırasıyla):
    - `faiz:<PARA>`: o gün geçerli politika faizi (`vela.data.rates.load_rates`; karar günü dahil); ilk karardan önce NaN; dosya yoksa bütün seri NaN.
    - `enflasyon:<seri>`: o gün **yayımlanmış** son dönemin yıllık enflasyonu, yüzde: `(değer / 12 ay önceki dönemin değeri − 1) × 100` (`vela.data.macro.load_series`; `published` sütunu). Yayın yoksa ya da 12 ay önceki dönem yoksa NaN; dosya yoksa bütün seri NaN.
    - `reel:<PARA>`: `((1 + faiz/100) / (1 + enflasyon/100) − 1) × 100`; enflasyon serisi TRY → `tufe_tr`, EUR → `cpi_de`, USD → `cpi_us`; biri NaN ise NaN.
    - Bilinmeyen ad `ValueError` (mesajda ad); boş `index` boş seri.
- Kendi testlerin `tests/test_external.py`'de.

**Kabul testi (Claude yazdı, değiştirilemez):** `tests/kabul/test_kabul_g135.py`. Senin testlerin ayrıca yazılır; kodun bu dosyadaki testleri de geçmeli.

**Dokunulacak dosyalar:** `src/vela/data/external.py`, `tests/test_external.py`

**Kapsam dışı:** `src/vela/data/rates.py`, `src/vela/data/macro.py`, `veri/` altındaki dosyalar (değişmez), strateji koduna bağlamak, `src/vela/web/` altındaki her şey.

**Örnek girdi → çıktı:** TRY kararları `40 (2024-01-01)`, `50 (2024-03-15)` → 14 Mart'ta 40.0, 15 Mart'ta 50.0.

## [x] G-136: Veri sağlığı sayfası (`data/health.py`, Yağız 08.12)

**Hedef:** Bir listedeki sembollerin verisindeki sessiz hataları (veri yok, eski veri, eksik gün, sıfır/negatif fiyat, büyük sıçrama, donmuş hacim) uygulamada tek tabloda görmek.

**Bitme şartı (test):**
- Veri yoksa "hata" ve indirme hatası satırda; son mum 3 iş gününden eskiyse "uyari" (`tests/test_data_health.py`)
- Kapanış 0/negatifse "hata"; aynı borsadaki en az 3 eş işlem görürken eksik gün "uyari"; son bir yılda ±%40 hareket "uyari", eskisi "bilgi"
- `GET /api/data-health` `refresh=false` hiçbir şey indirmez, `refresh=true` önce indirir (`tests/test_data_health_api.py`)
- Piyasa bakışı → Veri sağlığı sayfası listeyi denetler, satırdan grafiğe geçer (`tests/tarayici/test_veri_sagligi.py`)

**Dokunulacak dosyalar:** `src/vela/data/health.py`, `src/vela/web/health_api.py`, `src/vela/web/app.py` (kayıt), `src/vela/web/static/{index.html,css/app.css,js/health.js,js/pages.js,js/api.js,js/app.js}`, testler

**Kapsam dışı:** Veriyi değiştirmek ya da otomatik düzeltmek (`data/quality.py` aynen kalır); gece veri hazırlama.

## [x] G-206: İleri test karnesinde zincir sayımı zincir karnesiyle aynı (Yağız 11.12)

**Yapan:** Claude. Ajan bu görevi almaz. Önce G-205 bitmeli.

**Hedef:** İleri test karnesi ile Nedensellik → Zincir karnesi aynı zincir için aynı sonucu gösterir.

**Bitme şartı (test):**
- `forward.scorecard.chain_summary` sonucu `chain_card.card` ile hesaplar: tek başına p < 0,05 ama düzeltmeden geçemeyen zincir "zayif" sayılır, "tutuyor" değil; tutma oranı düzeltmeden geçenlerden.
- `/api/karne/zincirler` karnenin şansla karşılaştırma özetini (`text`) verir; sayfa tabloda "Zayıf" sütununu ve özeti gösterir.

**Dokunulacak dosyalar:** `src/vela/forward/scorecard.py`, `src/vela/web/static/js/scorecard.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/en.json`, `tests/test_scorecard.py`

**Kapsam dışı:** Strateji satırlarının hükmü, `causal/forward.check`.

**Örnek girdi → çıktı:** 41 hükümlü zincirden biri p = 0,03 → Tutuyor 0, Zayıf 1.

## [x] G-205: Nedensellik zinciri karnesi: geçmiş ve ileri sonuç tek tabloda (Yağız 11.12)

**Yapan:** Claude. Ajan bu görevi almaz.

**Hedef:** İleri teste alınan her zincirin geçmişteki hükmü ile kayıttan sonraki sonucu tek tabloda, çoklu deneme düzeltmesiyle görünür; kullanıcının ve taramanın zincirleri de ileri teste eklenebilir.

**Bitme şartı (test):**
- `causal.chain_card.card(fdr_rows, forward_rows, today=...)` her ileri kayıt için bir satır verir: geçmiş hüküm (`verdict_now`, deneme numarasıyla eşlenir), geçen iş günü, olay sayısı, yol/taban oranı, p ve düzeltilmiş q.
- Sonuç: n < 30 → "erken"; yazıldığı yönde ve Benjamini-Hochberg q < 0,05 → "tutuyor"; tek başına p < 0,05 ama düzeltmeden geçemeyen → "zayif"; diğerleri "tutmuyor"; ölçülemeyen "hata".
- Özet: hükmü verilen zincirlerde tek başına tutma oranı, Wilson aralığı, şansla beklenen oran (α/2) ve tek yönlü binom p. Hükmü verilen zincir yoksa p yok.
- Geçmiş ve ileri: geçmişte "destekleniyor" olanlar ile diğerlerinin ileride tutma oranı; iki grupta da en az 10 hükümlü zincir yoksa test yapılmaz, metin bunu söyler.
- `GET /api/causal/chain-card` kartı verir; `POST /api/causal/forward` {trial_id} kayıttaki zinciri ileri teste ekler (ertesi iş gününden başlar), aynı zinciri ikinci kez eklemek 409, zinciri olmayan deneme 404.
- Arayüz: Kayıt bölümünde "Zincir karnesi" tablosu ve özet; Denemeler tablosunda izlenmeyen zincirlere "İleri teste ekle" düğmesi. Yeni metinler `en.json`'da.

**Dokunulacak dosyalar:** `src/vela/causal/chain_card.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/en.json`, `tests/test_causal_chain_card.py`, `tests/test_causal_api.py`, `tests/tarayici/test_nedensellik.py`

**Kapsam dışı:** İleri test karnesi sayfası (`forward/scorecard.py`), zincir ölçüm motoru (`chain.py`, `forward.check`), Gemini istemleri.

**Örnek girdi → çıktı:** 40 hükümlü zincirden biri p = 0,03 → tek başına "tutuyor", karnede "zayif" (q ≈ 1).

## [x] G-182: Strateji denemesini hızlandırmak: hazır bekleyen süreç (Yağız 11.12)

**Hedef:** Her strateji/gösterge denemesi yeni süreç açıp pandas'ı yeniden yüklediği için ~0,8 sn (Yağız'ın bilgisayarı) bekliyordu. Bir sonraki süreç önceden açılıp yüklemeyi yapsın; iş gelince hemen başlasın. Yalıtım aynı kalsın: her iş kendi sürecinde, süreç tek kullanımlık.

**Bitme şartı (test):** (`tests/test_sandbox.py`)
- İkinci çalıştırma bekleyen süreci kullanır; kullanılan süreç kapanır, yerine yenisi bekler
- Bir çalıştırmadaki kod değişikliği (modüle yazılan değer) sonrakinde görünmez
- Ortam değişkenleri değişince bekleyen süreç iş almadan kapatılır
- Zaman sınırı ve hata mesajları aynı çalışır; `VELA_HAZIR_SUREC=0` ile kapatılabilir

**Dokunulacak dosyalar:** `src/vela/strategies/sandbox.py`, `tests/test_sandbox.py`

**Kapsam dışı:** Kod denetimi (`check_code`), bellek/zaman sınırlarının değerleri, uygulama açılışı.

## [x] G-204: Finansallar: benzer şirketlerle karşılaştırma (Yağız 11.12)

**Yapan:** Claude. Önce G-203 bitmeli (oranları kullanır).

**Hedef:** Şirketin oranları aynı pazar ve sektördeki şirketlerle tek tabloda görülsün; kullanıcı başka hisse de ekleyebilsin.

**Bitme şartı (test):** (`tests/test_fundamentals.py`, `tests/tarayici/test_sahte_finansal.py`, `tests/tarayici/test_finansallar.py`)
- Benzerler: aynı pazar (NASDAQ ve NYSE tek pazar) ve sektördeki hisseler, en çok 10; elle en çok 5 sembol eklenir
- Satır sırası: şirketin kendisi, sektör benzerleri, eklenenler; okunamayanlar ayrı listede, şirketin kendisi okunamazsa 502
- Ortanca şirketin kendisi hariç, eksik değerler sayılmaz; para birimi karışıksa piyasa değeri ortancası yazılmaz
- Tablo "Karşılaştır" düğmesiyle indirilir; şirket adı o şirketin finansallarını açar; eklenen satır çıkarılabilir; hisse olmayan sembolde bölüm yok

**Dokunulacak dosyalar:** `src/vela/data/fundamentals.py`, `src/vela/web/app.py`, `src/vela/web/static/{index.html,css/app.css,js/api.js,js/financials-view.js,i18n/en.json}`, testler

**Kapsam dışı:** Eklenen sembollerin saklanması; sıralama/süzme; finansal verinin strateji formülünde kullanılması.

## [x] G-203: Finansallar: yeni oranlar, çeyreklikte son 4 çeyrek, büyüme (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Finansallar sekmesi şirketin değerlemesini, kârlılığını, büyümesini ve borçluluğunu tek bakışta göstersin; çeyreklik görünümde de oranlar dolsun.

**Bitme şartı (test):** (`tests/test_fundamentals.py`, `tests/tarayici/test_finansallar.py`, `tests/js/financials-view.test.mjs`)
- Yeni oranlar: brüt, FAVÖK ve esas faaliyet marjı, FD/FAVÖK, serbest nakit verimi, net borç/FAVÖK, hasılat ve net kâr büyümesi; kaynak F/K vermezse piyasa değeri / net kâr
- Çeyreklikte akış kalemleri son 4 çeyreğin toplamı (art arda 4 çeyrek yoksa boş), bilanço son çeyrek; büyüme son çeyreğin geçen yılın aynı çeyreğine göre
- Zarardan çıkışta büyüme ve eksi FAVÖK/zararda kat boş
- Kartlar 4 grupta (Değerleme, Kârlılık, Büyüme, Borçluluk); altında oranların dönem dayanağı yazılı
- Gelir tablosunda hasılat ve net kârın altında "Yıllık değişim" satırı; yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/data/fundamentals.py`, `src/vela/web/static/{index.html,css/app.css,js/financials-view.js,i18n/en.json}`, `tests/test_fundamentals.py`, `tests/tarayici/test_finansallar.py`, `tests/js/financials-view.test.mjs`

**Kapsam dışı:** Benzer şirket karşılaştırması (sonraki görev); finansal verinin strateji formülünde kullanılması; marj trendi grafiği.

## [x] G-276: Arayüz ayarları exe'de kalıcı (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Tema, dil, saat, göstergeler, çizim ayarları, walk-forward, varsayımlar, risk, seçili liste, strateji kodu gibi bütün `vela.*` ayarları (24 anahtar) Vela.exe kapanıp açılınca kaybolmasın.

**Bitme şartı (test):** (`tests/test_arayuz_ayarlari_api.py`, `tests/tarayici/test_kalici_ayarlar.py`)
- `GET/PUT /api/arayuz-ayarlari` (+ sayfa kapanışı için `POST`): `veri/arayuz_ayarlari.json`, tam liste yazılır; sadece `vela.*` metinleri; 2 MB üstü 413; başka siteden 403; bozuk dosya boş sayılır
- localStorage silinip sayfa yenilenince tema ve dil dosyadan geri gelir; silinen ayar dosyadan da silinir; eski tarayıcı ayarları ilk açılışta dosyaya yazılır
- Pencere `private_mode=False`, saklama veri klasöründe (`pencere/`)

**Dokunulacak dosyalar:** `src/vela/web/{ui_settings_api.py,app.py,masaustu.py}`, `src/vela/web/static/{index.html,js/kalici.js,i18n/en.json}`, `tests/{helpers.py,test_arayuz_ayarlari_api.py}`, `tests/tarayici/test_kalici_ayarlar.py`, `.gitignore`

**Kapsam dışı:** Yedeklemenin ayarları dosyadan okuması (sayfa zaten gönderiyor).

## [x] G-275: Rehber kullanımı anlatır; atölye ve tarama adımları; bir kez görünür (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Rehber uygulamanın nasıl kullanılacağını numaralı adımlarla anlatsın; parametre taraması, tarayıcı ve Strateji atölyesi (sonuç geçmişi, ileri test, yapay zeka araştırması, nedensellik) de girsin. Vela.exe'de her açılışta yeniden çıkmasın.

**Bitme şartı (test):** (`tests/tarayici/test_ilk_acilis_rehberi.py`, `tests/tarayici/test_dil.py`, `tests/test_rehber_api.py`)
- Rehber 9 adım; her adım bir öğeyi vurgular, öğe görünürdür; tarayıcı ve atölye adımlarında ilgili sayfa açılır, tarama adımında Tarama sekmesi
- Geri gelince grafik açılır; Bitir ya da Geç grafiğe döndürür
- localStorage silinse de (exe'nin gizli modu) rehber yeniden açılmaz: "görüldü" bilgisi `veri/rehber.json`'da (`GET /api/rehber`, `POST /api/rehber/goruldu`, sadece kendi sayfamızdan)
- English seçiliyken 9 adımda Türkçe harf yok

**Dokunulacak dosyalar:** `src/vela/web/{guide_api.py,app.py}`, `src/vela/web/static/{index.html,css/app.css,js/guide.js,i18n/en.json}`, `tests/{helpers.py,test_rehber_api.py}`, `tests/tarayici/{test_ilk_acilis_rehberi.py,test_dil.py}`, `.gitignore`

**Kapsam dışı:** Diğer `vela.*` ayarlarının (tema, dil…) exe'de kalıcı olması (ayrı görev); örnek veriyle otomatik test.

## [x] G-201: İlk açılış rehberi (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Yeni kullanıcı ilk açılışta 4 adımda Vela'nın ne olduğunu, veriyi, ilk stratejiyi ve ilk testi görsün.

**Bitme şartı (test):** (`tests/tarayici/test_ilk_acilis_rehberi.py`)
- İlk açılışta rehber görünür ("1 / 4"); ilk adımda "İşlem yapmaz" ve "yatırım tavsiyesi değildir" yazar
- Adım 2–4 sırayla sembol listesini, "Hazır stratejiler"i ve "Test et"i vurgular; Geri/İleri çalışır; son adımda "Bitir"
- Bitir, Geç ya da Escape kapatır, vurgu kalmaz; yenilemede rehber tekrar açılmaz
- Ayarlar → Rehber pencereyi kapatıp rehberi ilk adımdan açar

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,css/app.css,js/app.js,js/guide.js}`, `tests/tarayici/{conftest.py,sayfa.py,ekran_goruntusu.py,test_ayarlar.py,test_ilk_acilis_rehberi.py}`

**Kapsam dışı:** Örnek veriyle otomatik test çalıştırma; İngilizce metin (G-160 çevirisiyle gelir).

## [x] G-186: Yedekleme: kullanıcı verisi tek dosyaya yedeklenir ve geri yüklenir (Yağız 11.12, beta hazırlığı)

**Yapan:** Claude. Ajan bu görevi almaz. Önce G-185 bitmeli (Ayarlar düğmeleri ve klasör açma onu kullanır).

**Hedef:** Kullanıcı bilgisayar değiştirince ya da veri bozulunca stratejilerini, kağıt işlemlerini, alarmlarını ve ayarlarını kaybetmesin.

**Bitme şartı (test):** (`tests/test_backup.py`, `tests/tarayici/test_ayarlar.py`)
- Yedek (.zip) stratejiler, göstergeler, kağıt işlem, nedensellik kaydı, alarmlar, çizimler, izleme listeleri, ileri test günlüğü, deneme veritabanı ve `vela.*` arayüz ayarlarını içerir; anahtarlar ve kilit dosyaları girmez
- Geri yükleme yedekteki hâli koyar (sonradan eklenen strateji silinir, veritabanı eski satır sayısına döner); yedekte olmayan parça değişmez
- Geri yüklemeden önce şimdiki durum `…-geri-yukleme-oncesi.zip` olarak yedeklenir
- Manifest yok, başka uygulama, yeni biçim, `..`/mutlak yol, bilinmeyen dosya, bozuk zip, klasör dışı ad: reddedilir, hiçbir şey değişmez
- API: liste, yedek al, geri yükle, dosyadan ekle (geçersiz dosya kaydedilmez), klasörü aç; yazanlar sadece kendi sayfadan
- Ayarlar → Yedekleme: yedek al → strateji sil + ayar değiştir → geri yükle (onaylı) → ikisi de geri gelir

**Dokunulacak dosyalar:** `src/vela/web/backup.py`, `src/vela/web/app.py` (kayıt), `src/vela/web/static/{index.html,css/app.css,js/settings.js,js/api.js}`, `tests/helpers.py`, testler

**Kapsam dışı:** Fiyat verisinin yedeği, API anahtarlarının yedeği, zamanlanmış otomatik yedek, buluta yedek.

## [x] G-185: Hata kaydı: çökme ve hatalar bu bilgisayarda kaydedilir (Yağız 11.12, beta hazırlığı)

**Yapan:** Claude. Ajan bu görevi almaz.

**Hedef:** Beklenmeyen sunucu ve arayüz hataları kaybolmasın: bir dosyaya yazılsın, kullanıcı Ayarlar'da görüp kopyalayabilsin. Dışarı hiçbir şey gönderilmez.

**Bitme şartı (test):** (`tests/test_error_log.py`, `tests/tarayici/test_ayarlar.py`)
- Kayıt `veri/hatalar.jsonl` (`VELA_HATA_DOSYASI`); her satır zaman (UTC), kaynak, mesaj, ayrıntı, yer, sürüm; okuma en yeni önce, bozuk satır atlanır
- Dosya 512 KB'yi geçince en yeni kayıtlar kalır; uzun alanlar kesilir; anahtar/token/şifre değerleri `***`
- Yakalanmamış istek hatası yazılır ve 500 dönmeye devam eder; HTTPException yazılmaz
- İş parçacığı ve ana akış hataları yazılır; önceki kanca da çalışır; iki kez kurulum tek kayıt yazar
- `POST /api/hatalar` sadece kendi sayfadan ve dakikada en çok 30 kayıt; `GET /api/hatalar`, `/api/hatalar/metin`, `DELETE`, `POST /api/hatalar/klasor`
- Sayfadaki yakalanmamış JavaScript hatası kayda girer; Ayarlar → Hata kaydı satırında sayı, bölümde metin; Temizle boşaltır

**Dokunulacak dosyalar:** `src/vela/web/error_log.py`, `src/vela/web/app.py` (kayıt), `src/vela/web/static/{index.html,css/app.css,js/error-report.js,js/settings.js,js/api.js,js/app.js}`, `tests/helpers.py`, testler

**Kapsam dışı:** Dış hata toplama servisi (Sentry vb.; Yağız onayı gerekir), otomatik gönderme, `vela_gunluk.txt`'nin değişmesi.

## [x] G-200: Hazır strateji şablonları: 13 şablon, gruplar, kod yazmadan parametre formu (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Kod bilmeyen kullanıcı hazır bir stratejiyi seçip sayılarını formdan değiştirerek test edebilsin.

**Bitme şartı (test):** (`tests/test_templates.py`, `tests/test_builder_api.py`, `tests/tarayici/test_strateji_kurma.py`)
- 13 şablon (5 eski + EMA kesişimi, Supertrend, ADX trend filtresi, Parabolik SAR, Bollinger dönüşü, Stokastik dönüşü, Donchian kırılımı, Keltner kırılımı); ilk beşi yerleşik stratejiyle aynı pozisyonları verir
- Her şablonun grubu (Trend takibi, Ortalamaya dönüş, Momentum, Kırılım), "nasıl çalışır" ve "zayıf yanı" metni, parametre tanımları var; tanımlar koddaki sözlükle aynı
- Her şablon örnek veride hem içeride hem nakitte gün verir; gelecek sızıntısı yok
- `render_code(key, values)` yeni sayıları koda yazar; sınır dışı, bilinmeyen parametre ve bozuk sıra (ör. kısa ≥ uzun) Türkçe hata; `POST /api/strategy/template-code`
- Menü gruplu; şablon seçilince editörün üstünde form açılır; "Uygula ve test et" kodu yeni sayılarla yazıp testi çalıştırır; sınır dışı değer formda hata verir
- Metinlerde "tavsiye", "garanti", "al/sat sinyali" yok

**Dokunulacak dosyalar:** `src/vela/strategies/templates.py`, `src/vela/web/builder_api.py`, `src/vela/web/static/{index.html,css/app.css,js/api.js,js/strategy.js,js/strategy-builder.js}`, testler

**Kapsam dışı:** Kısa yönlü şablonlar; kural kurucunun değişmesi; ilk açılış rehberi (G-201).

## [x] G-173: Nedensellik ortak neden kontrolü (Yağız 11.12)

**Hedef:** Bir zincir için "bunu aslında ortak bir üçüncü neden mi üretiyor?" sorusu ölçülsün: adayın sert günleri çıkarılınca bağ sürüyor mu; adayları istenirse Gemini önersin (sonuç görmeden).

**Bitme şartı (test):** (`tests/test_causal_confound.py`, `tests/test_causal_api.py`, `tests/tarayici/test_nedensellik.py`)
- Ortak şokun ürettiği sahte zincirde hüküm "ortak neden olabilir"; gerçek zincir ilgisiz adayla "ilişki sürüyor"
- Sadece olay azaldığı için "ortak neden" denmez: fark temiz olaylarda en az yarı kalırsa "ilişki sürüyor"; yarıdan çok düşer ve adaylı olaylarda yol anlamlı sıksa (Fisher, α / (k+1)) "ortak neden olabilir", değilse "belirsiz"; hepsi birlikte de ayrıca ölçülür
- Seyrek değişen seri her günü sert saymaz; 7'den fazla aday ölçülmez ve bildirilir
- Olay 30'dan azsa "yetersiz"; zincir anlamlı değilse "zincir anlamlı değil"
- Aday bayrağı sadece o gün ve önceki gün hareketinden (ileriye bakmaz); `run_chain(exclude=…)` taban oranı değiştirmez
- Varsayılan adaylar (S&P 500, VIX, DXY, ABD 10Y) tabloda olan ve zincirde olmayanlar
- Gemini önerisi listedeki sütunlarla, en çok 3, gerekçeli; istemde sonuç yok; kontrol deneme kaydına girmez
- `POST /api/causal/confound` bulma ve doğrulama dönemini ayrı döndürür; zincir sekmesinde "Ortak nedeni kontrol et" düğmesi

**Dokunulacak dosyalar:** `src/vela/causal/{confound.py (yeni),chain.py}`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,js/api.js,js/causal.js}`, testler

**Kapsam dışı:** Ortak nedenin zincire eklenmesi ya da tarifin değiştirilmesi; kısmi korelasyon / regresyon modelleri.

## [x] G-171: İleri test karnesi (Yağız 11.12)

**Hedef:** İleri test sayfasının üstünde kağıt işlemlerin, GitHub'daki sabit stratejilerin ve nedensellik zincirlerinin gerçek zamanlı sonucu tek tabloda, belirsizliğiyle görünsün (Faz 6: "en az 3–6 ay" kanıt).

**Bitme şartı (test):** (`tests/test_scorecard.py`, `tests/tarayici/test_karne.py`)
- 63 iş gününden kısa kayıt "erken" kalır; 3 ve 6 aylık ilerleme yazılır
- Al-tut'tan belirgin iyi/kötü giden ayrılır, farksız olan "belirsiz"; al-tut'un kendisi hiç iyi/kötü değildir
- Hüküm alan satır sayısı arttıkça aralık genişler (Bonferroni); rastgele stratejide en az bir şans hükmü ≤ %8 (200 deneme × 5 satır)
- Kağıt satırı getirisi `paper.summary` ile, sabit strateji satırı `/api/forward` özetiyle aynı; isabet sadece pozisyondaki günlerden, Wilson aralığıyla
- Zincirler kaynağa göre sayılır, tutma oranı şans oranının (α/2) yanında; tablo kurulmadıysa ne yapılacağı yazar

**Dokunulacak dosyalar:** `src/vela/forward/scorecard.py` (yeni), `src/vela/web/scorecard_api.py` (yeni), `src/vela/web/app.py` (kayıt), `src/vela/web/static/{index.html,css/app.css,js/api.js,js/forward.js,js/paper.js,js/scorecard.js}`, testler

**Kapsam dışı:** `causal/*` dosyaları (nedensellik YZ karnesi G-169 ayrı); backtestle tutarlılık (kağıt ayrıntısında zaten var); karneyi dışa aktarma.

## [x] G-181: Vela.exe'yi küçültmek: DuckDB çıkar, pyarrow'un sadece Parquet parçaları (Yağız 11.12)

**Hedef:** Vela.exe'nin açılınca diske açtığı 237 MB'tan kullanılmayan parçalar çıksın: DuckDB (45 MB; tek kullanan `store.query`, uygulama çağırmıyordu) ve pyarrow'un Flight, S3/GCS/Azure/HDFS, ORC, C++ başlık ve `.lib` dosyaları (~35 MB). Ekranda hiçbir şey değişmez.

**Bitme şartı (test):** (`tests/test_masaustu.py`, `tests/test_store.py`)
- Derleme betiği `duckdb`'yi dışarıda bırakır ve `araclar/pyinstaller_hooks` kancasını verir
- Kanca Flight/S3/ORC/başlık/`.lib` dosyalarını almaz; Parquet, dataset, fs, compute parçalarını alır
- Kancanın almadığı modüller ve duckdb engellenince web uygulaması açılır ve Parquet yazıp okur
- `Vela.exe --test` Parquet yazıp okuyamazsa başarısız olur (Windows derlemesi denetler)

**Dokunulacak dosyalar:** `araclar/{exe_olustur.py,pyinstaller_hooks/hook-pyarrow.py (yeni)}`, `src/vela/web/masaustu.py`, `src/vela/data/store.py`, `requirements.txt`, testler

**Kapsam dışı:** Açılış süresinin kendisi (onefile yapısı), veri hattı, gece hazırlığı.

## [x] G-172: Nedensellik YZ karnesi (Yağız 11.12)

**Hedef:** Kayıt bölümünde kaynağa göre (Gemini, tarama, senin zincirin) kaç denemenin şans düzeltmesinden geçtiği, doğrulamada ve ileri testte tuttuğu görünsün; "Gemini taramadan iyi mi" sorusu sayıyla cevaplansın.

**Bitme şartı (test):** (`tests/test_causal_scorecard.py`, `tests/test_causal_api.py`, `tests/tarayici/test_nedensellik.py`)
- Her kaynak için: ölçülen zincir, ölçülemeyen (n < 30), taramanın taradığı tek adımlı aday sayısı (ayrı), düzeltmeden geçen ve oranı, bugün "destekleniyor" olan, ileri test durum sayıları
- Gemini ile tarama karşılaştırması tek yönlü Fisher testiyle; iki kaynakta da en az 20 ölçülen deneme yoksa karşılaştırma yapılmaz ve nedeni yazılır
- Kaynak bilinmeyen satır "diğer" sayılır; boş kayıtta bütün sayılar 0
- `GET /api/causal/scorecard` karneyi döndürür (tablo yoksa `forward_available: false`); Kayıt bölümünde karne tablosu görünür, ileri test ikinci kez ölçülmez

**Dokunulacak dosyalar:** `src/vela/causal/scorecard.py` (yeni), `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,js/api.js,js/causal.js}`, testler

**Kapsam dışı:** Doğrulama/ileri test sonucunu modele göstermek; ortak neden kontrolü (G-173); deneme kaydının biçimi.

## [x] G-180: Kullanılmayan kodu silmek ve ad kopyalarını birleştirmek (Yağız 11.12)

**Hedef:** Uygulamanın, iş akışlarının ve betiklerin hiç kullanmadığı, sadece kendi testlerinin çağırdığı kod silinsin; aynı işi yapan kopyalar tek fonksiyonda toplansın. Ekranda hiçbir şey değişmez.

**Bitme şartı (test):** (`tests/test_olu_kod.py`, `tests/test_symbols.py`)
- Her `src/vela` modülüne bir giriş noktasından (`vela.web`, iş akışlarının `python -m` modülleri, `.github` betikleri…) ulaşılır
- En üst düzeydeki her fonksiyon/sınıf `src/` kodunda ya da iş akışı/betiklerde kullanılır; istisnalar `IZINLI`'de nedeniyle
- `display_name`: listedeki ad, listede yoksa sembolün kendisi

**Dokunulacak dosyalar:** `src/vela/{validation/sweep.py (silinir),validation/walkforward.py,ui/workshop.py,ui/watchlists.py,forward/paper.py,indicators/formula.py,strategies/rules.py,strategies/builtin.py,engine/portfolio.py,data/macro.py,data/symbols.py,web/batch_api.py,web/status_api.py,web/forward_api.py}`, silinen kodun testleri, `tests/test_olu_kod.py` (yeni)

**Kapsam dışı:** Nedensellik (`causal/*`), veri hattı, gece hazırlığı, arşivler, iş akışları; `ui/compare.py` (gerçek veri iş akışı kullanıyor).

## [x] G-232: Tarihsel oynaklık geleceğe bakmasın; pivot/VWAP iri mumda çalışsın (11.12, G-200 incelemesi)

**Yapan:** Claude.

**Hedef:** (1) Tarihsel oynaklık gün içi grafikte yıllıklaştırmayı bütün seriden değil, o muma kadarki veriden bulsun. (2) Pivot aylık grafikte varsayılan (haftalık) dönemle boş kalmasın; VWAP haftalık grafikte haftalık dönemle her mumda sıfırlanmasın.

**Bitme şartı (test):** (`tests/test_gosterge_duzeltme.py`)
- Saatlik veride (ilk gün yarım) oynaklık, pivot: kesilmiş veri = bütün verinin başı (yarım günde kesilse de)
- Saatlik oynaklık biten günlerin mum sayısıyla yıllıklaşır (8 × 252); günlük değişmez (252)
- Aylık mumda haftalık pivot = önceki ayın pivotu; haftalık mumda haftalık VWAP ay içinde birikir
- Pivot ve VWAP aylık veride geleceğe bakmaz

**Dokunulacak dosyalar:** `src/vela/indicators/extra.py`, testler

**Kapsam dışı:** Sıkışma panelinde 0/1 çizgisinin ölçeği, dönemi seçenek listesiyle seçme.

## [x] G-230: Üçüncü gösterge paketi: 15 gösterge (Yağız 11.12, "ek paket")

**Yapan:** Claude.

**Hedef:** Grafik menüsünde ve strateji formülü/kodunda PPO, TRIX, Ultimate osilatör, Vortex, Chaikin osilatörü, Force endeksi, Choppiness, Ulcer endeksi, Coppock eğrisi, Fisher dönüşümü, Elder Ray, Connors RSI, ALMA, ZLEMA ve McGinley Dinamik kullanılabilsin.

**Bitme şartı (test):** (`tests/test_ek_gostergeler_3.py`, `tests/tarayici/test_gostergeler.py`, `tests/js/indicators.test.mjs`)
- 15 kayıt başlıklı, parametreleri sayı; varsayılan parametreyle son mumda sonlu değer verir; başlıkların İngilizcesi sözlükte
- Elle hesaplanan örnekler: PPO = yüzde MACD; TRIX düz seride 0; Ultimate kapanış tepede 100, dipte 0; Vortex düzenli yükselişte 1,5/0,5; Chaikin = A/D'nin EMA farkı; Force; Choppiness düz aralıkta 100, trendde 38,2 altı; Ulcer; Coppock (ROC sırası serbest); Fisher yükselişte pozitif, tetik bir mum geride, boşluktan sonra baştan; Elder Ray; Connors RSI üç parçası; ALMA ağırlıkları; ZLEMA doğruda gecikmesiz; McGinley ilk değer SMA, boş/0 kapanışta bozulmaz; Ultimate'te kısa < orta < uzun
- Formülde `crsi(3, 2, 100)`, `zlema(20)`, `vortex(column='vi_plus')` çalışır
- Geleceğe bakmama testi (`test_no_lookahead.py`) hepsini kendiliğinden kapsar
- Menüde gruplu; ALMA fiyat üstünde, Connors RSI ayrı panelde çizilir

**Dokunulacak dosyalar:** `src/vela/indicators/{extra.py,builtin.py}`, `src/vela/web/static/js/{indicator-panel.js,indicators.js}`, `src/vela/web/static/i18n/en.json`, testler

**Kapsam dışı:** Endekse göre göreli güç (ikinci sembolün fiyatı gerekir, G-231).

## [x] G-200: İkinci gösterge paketi: 10 gösterge (Yağız 11.12, "önerilen 10")

**Yapan:** Claude.

**Hedef:** Grafik menüsünde ve strateji formülü/kodunda VWAP, Pivot noktaları, Bollinger %B ve bant genişliği, Chandelier çıkışı, Sıkışma, Tarihsel oynaklık, KAMA, Z-skor, Doğrusal regresyon kanalı ve A/D çizgisi kullanılabilsin.

**Bitme şartı (test):** (`tests/test_ek_gostergeler_2.py`, `tests/tarayici/test_gostergeler.py`, `tests/js/indicators.test.mjs`)
- 11 kayıt (`vwap`, `pivot`, `bollinger_b`, `bollinger_width`, `chandelier`, `squeeze`, `hv`, `kama`, `zscore`, `linreg`, `ad`) başlıklı; varsayılan parametreyle son mumda değer verir
- Elle hesaplanan örnekler: VWAP haftalık/günlük sıfırlanır; pivot önceki **biten** haftadan; %B, genişlik, Z-skor, oynaklık, A/D formülleri; KAMA trendde yakın, gürültüde yavaş; regresyon kanalı doğruda kapanır
- Dönem kodu 0–3 dışında hata; formülde `vwap(1)`, `zscore(20)`, `squeeze(column='sikisma')` çalışır
- Geleceğe bakmama testi (`test_no_lookahead.py`) hepsini kendiliğinden kapsar
- Menüde gruplu (pivot "Destek ve direnç"); pivot fiyat üstünde, sıkışma ayrı panelde çizilir

**Dokunulacak dosyalar:** `src/vela/indicators/{extra.py,builtin.py}`, `src/vela/web/static/js/{indicator-panel.js,indicators.js}`, testler

**Kapsam dışı:** Ek paket (PPO, TRIX …), ZigZag ve ortalanmış DPO (geleceğe bakar), endekse göre göreli güç, seçenek listeli parametre (dönem şimdilik sayı kodu).

## [x] G-168: Gemini nedensellik önerisinde geri bildirim ve zorunlu JSON (Yağız 11.12)

**Hedef:** Gemini önceki turlarda neden reddedildiğini, hangi önerinin örneği yetersiz kaldığını ve hangi konuların zaten denendiğini görsün; cevabı JSON şemasıyla istensin. Boşa giden çağrı ve bozuk cevap azalsın.

**Bitme şartı (test):** (`tests/test_causal_feedback.py`)
- Reddedilen öneriler `oneri-redler.jsonl`'e yazılır; sonraki istemde nedenleriyle listelenir (en çok 10, en yeni)
- Bulma döneminde n < 30 olan önceki öneri istemde "örnek yetersiz" diye işaretlenir
- İstem bütün kaynaklardaki denemelerin konu özetini (neden → son adım, kaç deneme) verir; doğrulama p'si ve hüküm yine görünmez
- `GeminiProposer.ask(prompt, schema=...)` isteğe `responseMimeType: application/json` ve `responseJsonSchema` ekler; şemasız çağrıda eklenmez
- Model JSON modunu 400 ile reddederse aynı istek bir kez JSON modu olmadan tekrarlanır (sonraki çağrılarda da kapalı)
- İstekte `temperature` yok (Gemini 3 için önerilen varsayılan 1,0)
- `propose` ve `question.translate`, şema kabul eden `ask`'e şemayı verir; tek argümanlı `ask` aynen çalışır

**Dokunulacak dosyalar:** `src/vela/causal/{propose.py,question.py,loop.py}`, `src/vela/research/gemini.py`, `src/vela/web/causal_api.py`, `tests/test_causal_feedback.py`

**Kapsam dışı:** Doğrulama/ileri test sonucunu modele göstermek; çok turlu döngü; gizli ad modu; sert hareket etiketleme ve açıklama istemleri.

## [x] G-167: "Başlıkları güncelle" gizli arşivi ve KAP/NSM'yi okusun (Yağız 11.12)

**Hedef:** Nedensellik → Sert hareketler'deki "Başlıkları güncelle" sadece merkez bankası akışlarını değil, gizli `vela-veri` arşivinin tamamını (KAP, NSM, SEC dahil) ve KAP/NSM'yi doğrudan okusun; şirket bildirimleri o şirketin sert gününde aday başlık olsun.

**Bitme şartı (test):** (`tests/test_news_sync.py`, `tests/test_causal_api.py`, `tests/tarayici/test_nedensellik.py`)
- Anahtar varsa arşiv indirilir; satırlar kendi `first_seen_utc`'leriyle eklenir; aynı başlık tekrar eklenmez
- İleri tarihli, kimliği/bağlantısı/zamanı bozuk satır atlanır; başlık kısaltılır; sütunlar yanlışsa hata
- Anahtar yoksa ya da indirme düşerse resmi akışlar ve KAP/NSM yine okunur; durum ekranda tek satır
- KAP/NSM en fazla 30 dakikada bir okunur; okunamazsa "okundu" denmez
- Arşivden gelen KAP başlığı o hissenin sert gününde aday başlık olur

**Dokunulacak dosyalar:** `src/vela/data/news_sync.py` (yeni), `src/vela/web/{causal_api.py,app.py}`, `src/vela/web/static/{index.html,js/causal.js}`, `README.md`, testler

**Kapsam dışı:** Fiyat verisinin (`hizali.parquet`) indirilmesi, SEC'in doğrudan okunması (iletişimli ad ister), arşiv iş akışları (vela-veri).

## [x] G-166: Strateji çubuğunu sadeleştirme (Yağız 10.12)

**Hedef:** Strateji panelinin üst çubuğu 15 öğeden 7'ye insin, tek satırda kalsın; hiçbir özellik kaybolmasın.

**Bitme şartı (test):** (`tests/tarayici/test_sekme_ayarlari.py` ve güncellenen panel testleri)
- Sekmeler Kod, Sonuç, Kayıtlılar, Alarm, Durum, "Diğer ▾" (Toplu test, Tarama, Strateji karması, Karşılaştır…); İşlemler Sonuç'un içinde; Alarm Durum'un solunda kalır (G-165)
- Dönem, Maliyet, Varsayımlar, Risk "⚙ <özet> ▾" menüsünde; özet dönem, maliyet ve risk değişince güncellenir; test yapmayan sekmede menü yok
- Çubuk yüksekliği < 50 px (tek satır)

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,css/app.css,js/strategy.js}`, `tests/tarayici/{sayfa.py,test_sekme_ayarlari.py,test_strateji_paneli.py,test_risk_paneli.py,test_strateji_karsilastirma.py,test_portfoy_testi.py,test_rejim_bolgeleri.py,test_strateji_kurma.py}`

**Kapsam dışı:** Sekmelerin içerikleri.

## [x] G-165: Alarm grafiğin altındaki panele, "Portföy" sekmesinin adı "Strateji karması" (Yağız 10.12)

**Hedef:** Alarmlar ayrı sayfa olmasın; grafiğin altındaki panelde "Durum"un hemen solunda "Alarm" sekmesi olsun, tetiklenme sayısı sekmede görünsün. "Portföy" adı alım-satım platformu çağrıştırıyor (Vela değil): sekme ve içindeki yazılar "Strateji karması"/"Karma" olsun, araç aynı kalsın.

**Bitme şartı (test):** (`tests/tarayici/test_alarmlar_sayfasi.py`, `test_portfoy_testi.py`, `test_kaydirma_cubugu.py`)
- Üst çubukta "Alarmlar" düğmesi ve ayrı alarm sayfası yok; "Alarm" sekmesi "Durum"un hemen solunda, rozet sekmenin içinde
- Alarm kurma, aç/kapa, silme, kontrol, rozet eski testlerle aynı çalışır; grafik açık kalır
- Sekmenin adı "Strateji karması"; sekmede "Portföy" yazısı yok

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,css/app.css,js/alarms.js,js/pages.js,js/strategy.js,js/strategy-portfolio.js}`, `src/vela/web/portfolio_api.py` (iki hata/not metni), testler

**Kapsam dışı:** Alarm hesabı ve API'si; karma testinin hesabı; kod içi adlar (`portfoy`, `portfolio`); Toplu testteki "portföy özeti" yazısı.

## [x] G-164: Ayarlar → Tema (koyu/açık/sistem) ve satır satır Ayarlar listesi (Yağız 10.12)

**Hedef:** Ayarlar penceresi satır satır liste olsun (Tema, Dil, Saat, Veri, Hakkında, Çıkış; satır → bölüm, "‹" geri); Tema koyu, açık ya da sistemle aynı seçilsin, sayfa ve grafikler anında değişsin, seçim saklansın.

**Bitme şartı (test):** (`tests/tarayici/test_ayarlar.py`)
- Liste sırası Tema, Dil, Saat, Veri, Hakkında (Çıkış sadece masaüstünde); bölüm açılınca başlık bölüm adı, geri ile liste
- Açık temada sayfa zemini beyaz, grafik zemini açık; "Sistemle aynı" sistem değişince değişir; yenilemede seçim kalır

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,css/app.css,js/theme.js,js/settings.js,js/app.js,js/strategy.js,js/strategy-portfolio.js,js/research.js}`, testler

**Kapsam dışı:** Mum ve gösterge renkleri (iki temada da aynı), çizim renkleri.

## [x] G-170: Düzeltilmemiş (ham) kapanış: seviye kuralları geçmişte doğru ölçülsün (Yağız 11.12, altyapı taraması)

**Hedef:** Strateji kodu o gün işlem gören fiyatı görebilsin (`f.raw_close`): "fiyat 100 TL'yi geçerse" gibi kurallar eski yıllarda da ekrandaki fiyata baksın. Getiri ve göstergeler düzeltilmiş fiyatla kalır.

**Bitme şartı (test):** (`tests/test_raw_prices.py`, `.github/kontrol/test_sembol_kontrol.py`)
- Yahoo `auto_adjust=False` tablosundan düzeltilmiş OHLC eski hesapla aynı; `raw_close` = Close × sonraki bölünmelerin çarpımı
- `raw_close`'u olmayan eski önbellek bir kez baştan iner; ham fiyat vermeyen kaynakta sütun eklenmez (eski biçim)
- Depo, haftalık/aylık mumlar ve birim kırılması düzeltmesi `raw_close`'u taşır
- `f.raw_close` seviye kuralında ham fiyatı kullanır; yoksa düzeltilmiş kapanış; grafik JSON'u değişmez
- Gerçek veri: AAPL 2020-08-28 ve NVDA 2024-06-07'de ham/düzeltilmiş ≥ bölünme oranı (sembol kontrolü iş akışı)

**Dokunulacak dosyalar:** `src/vela/data/{loader.py,store.py,quality.py}`, `src/vela/strategies/python_strategy.py`, `src/vela/web/app.py` (`clean_candles`), `src/vela/research/gemini.py`, `src/vela/web/static/js/strategy.js`, `.github/kontrol/sembol_kontrol.py`, testler

**Kapsam dışı:** Gece veri tablosu (`nightly.py`), saatlik veri, grafikte ham fiyat gösterimi, tavan/taban kuralının ham fiyatla hesaplanması.

## [x] G-169: BIST tavan/taban kuralı (Yağız 11.12, altyapı taraması)

**Hedef:** Testte BIST hissesinin günlük ±%10 sınırı hesaba girsin: kapanışı tavanda kilitli günde alım, tabanda kilitli günde satım yapılamasın, işlem ertesi güne kalsın. Gerçek veride (BIST 100, 2000–2026) 20 günlük kırılımda yıllık getiri ortalama −0,7 puan, sert yükseliş takibinde −1,9 puan değişiyor.

**Bitme şartı (test):** (`tests/test_price_limits.py`)
- Kilitli gün: %9,5 ve üstü değişim + kapanış günün en yükseğinde (tavan) / en düşüğünde (taban); "next_open"da ertesi günün açılışı
- Engellenen işlem ertesi güne kalır; yön eşleşmiyorsa (tavanda satış) işlem olur
- Sadece BIST hissesi; endeks, ABD, emtia etkilenmez; sunucu varsayılanı eski davranış
- Tek test, toplu test, parametre taraması ve portföy özeti kuralı uygular ve not yazar

**Dokunulacak dosyalar:** `src/vela/engine/market_rules.py`, `src/vela/web/{assumptions.py,app.py,batch_api.py,sweep_api.py,portfolio_api.py,portfolio_measure.py}`, `src/vela/web/static/{index.html,js/assumptions.js}`, testler

**Kapsam dışı:** Kağıt işlem (ileri test) ve alarmlar; düzeltilmemiş fiyatla kesin sınır hesabı.

## [x] G-163: Ayarlar → Saat dilimi ve saat biçimi (Yağız 10.12)

**Hedef:** Takvim ve kayıt zamanlarındaki saatler seçilen saat diliminde (varsayılan: bilgisayarın saati) ve 24/12 saat biçiminde görünsün; seçim saklansın.

**Bitme şartı (test):** (`tests/tarayici/test_ayarlar.py`)
- 12:00 UTC: New York 24 saat "07:00", 12 saat "ÖÖ 07:00"; Tokyo "21:00"; sayfa yenilenince seçim kalır
- Takvim, sonuç geçmişi, kayıtlı stratejiler, kağıt işlem ve son güncelleme `clock.formatMoment` kullanır

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,js/clock.js,js/settings.js,js/calendar.js,js/history.js,js/strategy.js,js/paper.js}`, testler

**Kapsam dışı:** Günlük mum tarihleri (UTC gün), grafiğin saatlik ekseni (borsa saati).

## [x] G-162: Ayarlar → Veri: son güncelleme anı ve "Şimdi güncelle" (Yağız 10.12)

**Hedef:** Ayarlar penceresinde fiyat verisinin en son ne zaman güncellendiği görünsün; düğmeyle bu bilgisayarda kayıtlı bütün semboller taze olsa da yeniden indirilsin.

**Bitme şartı (test):** (`tests/test_veri_guncelleme_api.py`, `tests/test_loader_cache.py`, `tests/tarayici/test_ayarlar.py`)
- `GET /api/veri-guncelleme`: kayıtlı sembol sayısı, son yazma anı (ms), iş durumu; boş depoda 0 ve None
- `POST`: depodaki her sembol aynı gün içinde de kaynağa gider; hatalar sembolüyle listelenir; başka siteden 403
- `forget_latest_day`: önbellek aralığı son geçerli güne kısalır, sadece kuyruk yeniden indirilir
- Pencerede "Son güncelleme … · N sembol kayıtlı", düğmeyle "Güncelleniyor: k/N" → "Bitti: N/N"

**Dokunulacak dosyalar:** `src/vela/data/loader.py`, `src/vela/web/{data_refresh_api.py,app.py}`, `src/vela/web/static/{index.html,js/api.js,js/settings.js}`, testler

**Kapsam dışı:** Saatlik veri, finansallar, gece veri hazırlama (vela-veri).

## [x] G-161: Ayarlar → Hakkında: sürüm ve güncellemeleri denetle (Yağız 10.12)

**Hedef:** Ayarlar penceresinde kurulu sürüm görünsün; düğmeyle GitHub'da yeni Vela.exe sürümü olup olmadığı denetlensin.

**Bitme şartı (test):** (`tests/test_guncelleme_denetle.py`, `tests/tarayici/test_ayarlar.py`)
- Yeni sürüm "yeni" + etiket; aynı ya da daha eski sürüm "guncel"; GitHub'a ulaşılamazsa "ulasilamadi" (güncel denmez); kaynak kurulumda GitHub'a sorulmaz ("kaynak")
- `GET /api/guncelleme`; pencerede sürüm yazısı ve düğmeye basınca sonuç cümlesi

**Dokunulacak dosyalar:** `src/vela/web/{version.py,app.py}`, `src/vela/web/static/{index.html,css/app.css,js/app.js,js/api.js,js/settings.js}`, testler

**Kapsam dışı:** Uygulama içinden indirip kurmak (Vela.exe açılışta kendini günceller).

## [x] G-159: Ayarlar düğmesi ve penceresi: Çıkış, dil menüsü (Yağız 10.12)

**Hedef:** Üst çubuğun sağında ("özel çalışma alanı"nın sağı) içi boş dişli simgeli düğme bir Ayarlar penceresi açsın; pencerede dil menüsü ve masaüstü uygulamasını kapatan Çıkış düğmesi olsun.

**Bitme şartı (test):** (`tests/tarayici/test_ayarlar.py`, `tests/test_masaustu_cikis.py`)
- Düğme `.kullanici`'nin hemen sağında ve çubuğun sonunda; simge kontur (fill none, stroke 2), dişli + delik; dar ekranda da görünür
- Düğme pencereyi açar; Kapat ve Esc kapatır
- Çıkış tarayıcıda gizli; pywebview penceresinde görünür ve `api.cikis`'i çağırır; Python tarafı sunucuyu durdurup pencereyi kapatır
- Dil menüsü: Türkçe seçili, English seçilemez (çeviri G-160)

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,css/app.css,js/app.js,js/settings.js}`, `src/vela/web/masaustu.py`, testler

**Kapsam dışı:** Metinlerin çevirisi (G-160), başka ayarlar (tema, veri güncelleme, saat, hakkında: G-161…G-164).

## [x] G-160a: Çeviri altyapısı, dil seçimi, ana ekran ve Ayarlar

**Hedef:** `js/i18n.js` + `static/i18n/en.json`; English seçilebilir ve saklanır; index.html'nin bütün metinleri ve ana ekranın JS metinleri (grafik bilgisi, zaman dilimleri, listeler, göstergeler, çizimler, olay ve rejim işaretleri, varsayım özeti, Ayarlar) çevrili.

**Bitme şartı (test):** (`tests/test_ceviri.py`, `tests/tarayici/test_dil.py`)
- index.html'deki her görünen metin ve ipucu sözlükte; sözlükte tekrar eden anahtar ve Türkçe harfli çeviri yok; kalıp yer tutucuları tutarlı
- Türkçe varsayılan; English seçilince sayfa yeniden yüklenir, İngilizce açılır, yeniden açılışta da İngilizce, Türkçeye dönülür
- İngilizce ana ekranda (şirket adları hariç) Türkçe harfli yazı yok; mum bilgisi O H L C
- Sonradan yazılan ve değişkenli metin çevrilir; sözlükte olmayan olduğu gibi kalır; "Açık" temada Light

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,i18n/en.json,js/i18n.js,js/app.js,js/settings.js,js/drawings.js,js/dom.js}`, testler

**Kapsam dışı:** Strateji paneli sonuçları ve atölye sayfaları (G-160b), piyasa/takvim/finansallar/nedensellik (G-160c), sunucu mesajları ve sayı/tarih biçimi (G-160d).

## [x] G-160b: Strateji paneli ve atölye sayfalarının çevirisi

**Hedef:** Strateji paneli (sonuç, toplu test, tarama, karma, karşılaştırma, durum, kayıtlılar, alarm, kural kurucu, kendi göstergen), gösterge menüsü, hazır stratejiler ve atölye (sonuç geçmişi, ileri test, kağıt işlem, yapay zeka araştırması) İngilizcede Türkçe yazı göstermesin; bu ekranlara sunucudan gelen notlar ve hatalar da çevrilsin; grafik seri adları (Al-tut, Strateji, Karma) çevrilsin. Varsayılan dil tek ayar olsun (Yağız 11.12: ileride English varsayılan olabilir).

**Bitme şartı (test):** (`tests/tarayici/test_dil.py`, `tests/test_ceviri.py`)
- İngilizcede strateji testi, tarama ve karma çalıştırılınca, öbür sekmeler ve atölye sayfaları açılınca Türkçe harfli yazı kalmaz (şirket adları hariç); sonuç kartları İngilizce
- Gösterge menüsü ve hazır stratejiler İngilizce
- Varsayılan dil `DEFAULT_LANGUAGE`'da; index.html'deki ilk betik aynı değeri kullanır

**Dokunulacak dosyalar:** `static/i18n/en.json`, `static/index.html`, `js/{i18n.js,strategy.js,strategy-portfolio.js}`, testler

**Kapsam dışı:** G-160c, G-160d; varsayılan strateji örneklerinin Python kodu.

## [x] G-160c: Piyasa bakışı, takvim, finansallar ve veri sağlığı çevirisi

**Hedef:** Piyasa bakışı (genel bakış, tarayıcı, veri sağlığı), ekonomik takvim ve finansallar sekmesi İngilizcede Türkçe yazı göstermesin (şirket adları hariç); endeks/emtia/döviz/tahvil adları, takvim olayları ve bu sayfalara sunucudan gelen notlar çevrilsin; takvimde gün ve saat İngilizce biçimde.

**Bitme şartı (test):** (`tests/tarayici/test_dil.py`)
- Genel bakış ve tarayıcı: Türkçe harfli yazı kalmaz; dönem başlıkları 1D/1W/1M/3M/YTD/1Y; tarama sonucu İngilizce
- Veri sağlığı: denetim sonucu ve seviye ("Warning") İngilizce
- Ekonomik takvim: gün adları İngilizce (Mon…Sun), ay adları İngilizce, olay adları çevrili
- Finansallar: özet kartları, birim ("billion ₺"), çeyrek etiketi ("2025 Q2"), endeks mesajı İngilizce

**Dokunulacak dosyalar:** `static/i18n/en.json`, `js/{calendar.js,clock.js,financial-charts.js}`, testler

**Kapsam dışı:** Nedensellik sayfası (G-160e), G-160d.

## [x] G-160e: Nedensellik sayfasının çevirisi

**Hedef:** Strateji atölyesi → Nedensellik İngilizcede Türkçe yazı göstermesin: zincir kurucu, sonuç kartları ve tabloları, önce/sonra, ters vakalar, ortak neden, arama, sert hareketler, kayıt ve karne; bu sayfaya `vela.causal` ve `web/causal_api.py`'den gelen notlar ve hatalar. Gemini'nin yazdığı metinler (mekanizma, not) veridir; İngilizcede Gemini'den İngilizce cevap istenmesi ayrı karar.

**Bitme şartı (test):** `tests/tarayici/test_dil.py`: sahte tabloyla zincir testi, önce/sonra, ters vakalar, ortak neden, sert hareketler ve kayıt sekmesi İngilizcede açılınca Türkçe harfli yazı kalmaz (Gemini metni ve kullanıcının yazdığı etiket hariç).

**Dokunulacak dosyalar:** `static/i18n/en.json`, gerekirse `js/causal.js`, testler

**Kapsam dışı:** G-160d; Gemini istem metinleri.

## [x] G-160d: Sunucu mesajları ve İngilizce sayı/tarih biçimi

**Hedef:** Sunucudan gelen hata ve uyarı mesajları (G-160b'de çevrilen strateji/atölye mesajları dışındakiler) çevrilsin; İngilizcede sayılar 1,234.50 ve %4.8 → 4.8%, tarihler ve grafik ekseni İngilizce ay adlarıyla.

**Bitme şartı (test):** `tests/test_ceviri.py`: sunucudaki kullanıcıya dönen mesajların sözlükte karşılığı; `tests/tarayici/test_dil.py`: İngilizcede fiyat ve yüzde biçimi, eksende İngilizce ay adı; Türkçede biçim değişmez.

**Dokunulacak dosyalar:** `static/i18n/en.json`, `js/format.js`, `Intl` kullanan `js/*.js`, testler

**Kapsam dışı:** Varsayılan strateji örneklerinin Python kod yorumları.

## [x] G-215: Gemini'nin yazdığı metinler seçili dilde (Yağız 11.12)

**Hedef:** Arayüz English seçiliyken Gemini'nin ürettiği metinler (nedensellik önerisi ve sorudan zincir, ortak neden gerekçesi, "Gemini ile anlat", sert hareket/ters vaka gerekçesi, araştırma kod yorumu) İngilizce gelsin; Türkçede istek değişmesin.

**Bitme şartı (test):** (`tests/test_gemini_dil.py`, `tests/tarayici/test_dil.py`)
- English'te Gemini isteğinde İngilizce sistem talimatı var, istemde "Türkçe" talimatı kalmıyor; Türkçede istek aynen
- Sayfa English'te her sunucu isteğine `X-Vela-Dil: en` ekler, Türkçede eklemez; sunucu dili isteğin süresince taşır, bilinmeyen dil Türkçe
- "Gemini ile anlat" sayı denetimi İngilizce yazımı ("15.9%", "16 percent", "2,000") kabul eder, uydurma sayıyı yine reddeder

**Dokunulacak dosyalar:** `src/vela/research/gemini.py`, `src/vela/web/answer_language.py` (yeni), `src/vela/web/app.py`, `src/vela/causal/explain.py`, `js/i18n.js`, testler

**Kapsam dışı:** Üçüncü dil; Gemini'nin önceden yazıp kaydedilmiş Türkçe metinlerinin çevirisi.

## [x] G-158: İngiltere şirket bildirimleri (FCA NSM) başlık kaynağı (`data/nsm.py`, Yağız 10.12)

**Hedef:** İzlenen LSE hisselerinin FCA NSM bildirimleri haber arşivine başlık ve zaman olarak girsin; az istek; FCA kullanım şartları gereği bağlantı sadece ana sayfa; sert hareket ve ters vaka açıklamasında sadece o şirketin kendi hareketine aday olsun.

**Bitme şartı (test):** (`tests/test_nsm.py`)
- Sayfalar 36 saate inince durur, sayfalar arası bekleme var; NAV atlanır; şirket adı sadeleştirilip sembole eşlenir, aynı ada düşen iki hisse alınmaz
- Bağlantı ana sayfa; arşivde satırlar NSM numarasıyla (`key`) ayrılır, ikinci çalışma tekrar eklemez
- Biçimi bozuk cevap hata verir; başlık sadece kendi hissesine aday

**Dokunulacak dosyalar:** `src/vela/data/{nsm.py,news.py}`, testler; vela-veri `sirket-bildirimleri.yml`

**Kapsam dışı:** Bildirim metni, büyük yatırımcıların başka şirket hakkındaki bildirimleri (Form 8.3: bildiren şirket adıyla gelir), uygulamanın kendi "Başlıkları güncelle" düğmesi.

## [x] G-157: KAP şirket bildirimleri başlık kaynağı (`data/kap.py`, Yağız 10.12)

**Hedef:** İzlenen BIST hisselerinin KAP bildirimleri haber arşivine başlık, bağlantı ve zaman olarak girsin; KAP sık sorguyu engellediği için çalışma başına tek istek; sert hareket ve ters vaka açıklamasında sadece o şirketin kendi hareketine aday olsun.

**Bitme şartı (test):** (`tests/test_kap.py`)
- Tek istek (son 2 gün), sadece izlenen semboller, başlık "SEMBOL Konu: özet" (kısaltılmış), bağlantı `/tr/Bildirim/<no>`, İstanbul saati → UTC
- Liste olmayan cevap hata verir
- `kap` kaynağı kayıtlı, tür `sirket`, varsayılan okumada yok
- KAP başlığı (".IS" olmadan) sadece kendi hissesine aday; endekse ve başka hisseye değil

**Dokunulacak dosyalar:** `src/vela/data/{kap.py,news.py}`, `src/vela/causal/sharp.py`, testler; vela-veri `sirket-bildirimleri.yml`

**Kapsam dışı:** Bildirim metni ve ekleri, fon bildirimleri, uygulamanın kendi "Başlıkları güncelle" düğmesinde KAP.

## [x] G-156: İlişkiye rağmen ters giden hareketin sebebini arama (`causal/sharp.py`, `causal/chain.py`, Yağız 10.12)

**Hedef:** Zincir olayı oldu ama yol bir adımda koptuysa (düğüm beklenen yönün tersine gittiyse), kopan adımın penceresinde ne olduğunu göster: bilinen nedenler (takvim, faiz, sürücüler), öteki serilerin sert hareketleri, o aralığın başlıkları (isteğe bağlı Gemini etiketi). Hakem motor: bir etken o adımda kopan vakalarda, yolun tuttuğu vakaların aynı adımındaki pencerelerden belirgin daha sık değilse "sebep olabilir" denmez.

**Bitme şartı (test):** (`tests/test_causal_contrary.py`, `tests/test_causal_api.py`, `tests/tarayici/test_nedensellik.py`)
- `chain.path_cases` olay sayısı, tutan ve ilk adımda kopan vaka sayısı `run_chain` hunisiyle aynı
- C'yi ters yöne iten Z sıçraması olan yapay veride Z, 2. adımda "belirgin" (tutan vakalardan 2 kattan sık); Z ilgisizken belirgin etken yok
- İlişki yoksa sonuç bunu söyler
- Vakanın başlıkları kopan pencereye göre; model sadece adaylardan seçebilir; model hatası hükmü değiştirmez
- `/api/causal/contrary` çalışır, başka siteden istek reddedilir; sayfada "Sebebini ara" kartı çıkar

**Dokunulacak dosyalar:** `src/vela/causal/{sharp.py,chain.py}`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,js/causal.js,js/api.js}`, testler

**Kapsam dışı:** Sosyal medya kaynağı, KAP (sonraki iş), etkenin gerçekten neden olduğunu kanıtlamak.

## [x] G-154: "İlişki değişti mi" testinde kümelenme düzeltmesi (`causal/sharp.py`, Yağız 10.12)

**Hedef:** Önce/sonra iki oran testi, olaylar kümelendiğinde ve düğümler kalıcı olduğunda sahte "değişti" demesin (G-147'nin bu teste uygulanması).

**Bitme şartı (test):** (`tests/test_causal_sharp.py`)
- Değişim olmayan yapay veride (kümelenen olay, kalıcı iki faiz düğümü) 30 denemede "değişti" oranı ≤ %10 (düzeltmeden önce ~%33)
- Her dönemin `design_effect`'i sonuçta döner; gerçek kırılma yine "değişti", sabit ilişki "değişmedi"

**Dokunulacak dosyalar:** `src/vela/causal/sharp.py`, `tests/test_causal_sharp.py`

**Kapsam dışı:** Ayrım tarihinin veriden seçilmesi (notta uyarı var), arayüz.

## [x] G-153: Nedensellik soru kutusu, zincir şeması ve güçlü model seçeneği (`causal/question.py`, Yağız 10.12, yapay zeka 1. paket)

**Hedef:** Kullanıcı Türkçe soru yazar ("Petrol düşerse THYAO?"); Gemini bunu tek bir zincir tarifine çevirip zincir kurucuyu doldurur, kullanıcı "Test et" ile ölçer; sonuç kartında zincir oklu şema olarak görünür. İsteğe bağlı "Güçlü model (ücretli)" seçeneği ücretli anahtarla Pro sınıfı modeli kullanır.

**Bitme şartı (test):**
- Soruda adı ya da kodu geçen hisse (ör. THYAO) istemde ve kabul edilen sütunlarda bulunur, geçmeyen hisse bulunmaz (`tests/test_causal_question.py`)
- Çeviri geçerli ilk zinciri döndürür ve deneme kaydına hiçbir şey yazmaz; geçerli zincir yoksa nedenleriyle hata verir
- Güçlü model: istek sadece ücretli anahtar ve güçlü modelle gider; ücretli anahtar yoksa açık hata (`tests/test_research_gemini.py`)
- `POST /api/causal/question` tarifi ve mekanizmayı döndürür, `strong=true` güçlü istemciyi ister; öneri de `strong` alır (`tests/test_causal_api.py`)
- Sayfada soru zincir kurucuyu doldurur; test sonucunda her düğüm ve okta olasılık/n yazan şema çizilir; güçlü model kutusu varsayılan kapalı ve seçim saklanır (`tests/tarayici/test_nedensellik.py`)

**Dokunulacak dosyalar:** `src/vela/causal/question.py`, `src/vela/research/gemini.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,css/app.css,js/causal.js,js/api.js}`, `tests/test_causal_question.py`, `tests/test_research_gemini.py`, `tests/test_causal_api.py`, `tests/tarayici/{test_nedensellik.py,sunucu.py}`

**Kapsam dışı:** Sonucun sade dil açıklaması (G-154), otomatik araştırma döngüsü (G-155), başka yapay zeka sağlayıcısı.

## [x] G-154: Nedensellik sonucunun kısa özeti ve sade dil açıklaması (`causal/explain.py`, Yağız 10.12, yapay zeka 2. paket)

**Hedef:** Her zincir sonucunun altında motorun sayılarından yazılmış 2–4 cümlelik Türkçe özet çıksın (ücretsiz, her testte); "Gemini ile anlat" düğmesi daha ayrıntılı açıklama ister ama sayıları değiştiremez.

**Bitme şartı (test):** (`tests/test_causal_explain.py`, `tests/test_causal_api.py`, `tests/tarayici/test_nedensellik.py`)
- Özet yol olasılığını, taban oranı, olay sayısını (iki dönem) ve hükmü yazar; şanstan ayrılmayan adım varsa "en zayıf halka" olarak adıyla söylenir
- Sayı denetimi: motor sonucundaki sayıların yuvarlanmış hâlleri kabul, sonuçta olmayan bir sayı (ör. %73) red
- Gemini açıklaması sayı denetiminden geçerse döner; geçmezse metin gösterilmez ve uyumsuz sayılar yazılır; açıklama deneme sayılmaz
- `POST /api/causal/chain` ve öneri sonuçları `summary` taşır; `POST /api/causal/explain` `strong` alır
- Sayfada kartın altında özet görünür; "Gemini ile anlat" açıklamayı kartın altına yazar

**Dokunulacak dosyalar:** `src/vela/causal/explain.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/{js/causal.js,js/api.js,css/app.css}`, `tests/test_causal_explain.py`, `tests/test_causal_api.py`, `tests/tarayici/{test_nedensellik.py,sunucu.py}`

**Kapsam dışı:** Otomatik döngü (G-155), açıklamayı kaydetmek.

## [x] G-155: Nedensellik otomatik araştırma döngüsü (`causal/loop.py`, Yağız 10.12, yapay zeka 3. paket)

**Hedef:** Gemini öner → motor ölç → model sadece bulma dönemi sonuçlarını görüp yeniden önersin; tur tur, günlük tur sınırıyla; ücretsiz kota bitince ücretli anahtara geçiş varsayılan kapalı; isteğe bağlı hisse.

**Bitme şartı (test):** (`tests/test_causal_loop.py`, `tests/test_research_gemini.py`, `tests/test_causal_api.py`, `tests/tarayici/test_nedensellik.py`)
- Günlük tur sınırı (`VELA_DONGU_LIMIT`, varsayılan 10) aşılmaz; ertesi gün sıfırlanır; sınır dolunca tur çalışmaz ve model çağrılmaz
- İkinci turun isteminde birinci turun bulma p'si var; doğrulama p'si ve hüküm yok
- Her ölçülen öneri deneme kaydına (`gemini`) ve ileri kayda girer
- `GeminiProposer(paid_fallback=False)` ücretsiz kota bitince ücretli anahtara geçmez; uç nokta varsayılanı kapalı
- Hisse seçeneği kapalıyken istemde hisse yok, açıkken var
- Sayfada döngü seçilen tur sayısı kadar çalışır, her tur ayrı başlıkla yazılır, "Durdur" sonraki turu başlatmaz

**Dokunulacak dosyalar:** `src/vela/causal/loop.py`, `src/vela/research/gemini.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,css/app.css,js/causal.js,js/api.js}`, testler, `tests/tarayici/sunucu.py`

**Kapsam dışı:** Zamanlanmış (gece) çalışma, başka yapay zeka sağlayıcısı.

## [x] G-153: Veri tetikleyicisi: vela-veri işleri GitHub zamanlayıcısına bırakılmaz (`.github/kontrol/veri_tetik.py`, Yağız 10.12)

**Hedef:** Haber arşivi (saatlik), şirket bildirimleri (4 saatte bir) ve gece veri (hafta içi 22:37 UTC), GitHub'ın zamanlanmış çalışmaları atlamasına rağmen düzenli çalışsın; atlanan çalışma bir sonrakinde telafi edilsin.

**Bitme şartı (test):** (`.github/kontrol/test_veri_tetik.py`, `tests/test_is_akislari.py`)
- Aralıklı iş son başlangıçtan `every_minutes` sonra vadeli; günlük iş izinli günün son slotundan sonra başlamadıysa vadeli (gece kaçarsa sabah, cumartesi cuma slotuna bakar)
- Sadece vadeli işler varsayılan dalda başlatılır; bir işin API hatası diğerlerini durdurmaz; token yoksa uyarı, iş yeşil
- İş akışı sadece ana depoda çalışır

**Dokunulacak dosyalar:** `.github/kontrol/{veri_tetik,test_veri_tetik}.py`, `.github/workflows/veri-tetik.yml`

**Kapsam dışı:** vela-veri iş akışlarının içeriği, verinin kendisi.

## [x] G-152: ABD şirket bildirimleri (SEC EDGAR) başlık kaynağı (`data/sec_edgar.py`, Yağız 09.12)

**Hedef:** KAP'ın ABD karşılığı: izlenen ABD hisselerinin 8-K, 10-Q, 10-K, 6-K bildirimleri haber arşivine başlık, bağlantı ve zaman olarak girsin; sert hareket açıklamasında sadece o şirketin kendi hareketine aday olsun.

**Bitme şartı (test):** (`tests/test_sec_edgar.py`)
- Sembol dosyasındaki NYSE/NASDAQ hisseleri izlenir; SEC listesinde karşılığı olmayan sorulmaz; şirket listesi bir kez indirilir
- Sadece seçilen formlar ve son 30 gün; başlık maddelerden kurulur, bağlantı bildirime gider, metin yok; kabul zamanı New York saati sayılıp UTC'ye çevrilir
- Şirketlerin yarısı ya da fazlası okunamazsa hata; azı okunamazsa diğerleri gelir
- İletişim e-postası tanımlı değilse istek atılmaz (açık hata); istekler saniyede en çok 5
- Kaynak kayıtlı (`sirket`) ama varsayılan çalışmada yok (`--kaynak sec_edgar`); şirket bildirimi sadece kendi sütununun hareketinde aday

**Dokunulacak dosyalar:** `src/vela/data/{sec_edgar,news}.py`, `src/vela/causal/sharp.py`, `tests/test_sec_edgar.py`, `tests/{test_news,test_news_sources}.py` (varsayılan kaynak listesi); gizli `vela-veri`'de yeni iş akışı

**Kapsam dışı:** KAP, Avrupa kaynakları, bildirim metni, ekran.

## [x] G-151: Deneme ve ileri test kaydının sağlamlığı (`causal/trials.py`, Yağız 09.12, güçlendirme 5. parça)

**Hedef:** Deneme kaydı (`denemeler.jsonl`) ve ileri test kaydı (`ileri.jsonl`), yazarken kapanan program ya da aynı anda yazan işler yüzünden satır kaybetmesin, numara çakıştırmasın (FDR ailesi bu kayda dayanır).

**Bitme şartı (test):** (`tests/test_causal_register.py`)
- Son satırı yarım (satır sonu yok) kalmış dosyaya eklenen satır okunur; yarım satır `skipped` sayılır
- 8 iş parçacığı × 25 ekleme: 200 satır, numaralar 1–200 tekrarsız
- 3 süreç × 15 ekleme: numaralar 1–45 tekrarsız

**Dokunulacak dosyalar:** `src/vela/causal/trials.py`, `tests/test_causal_register.py`

**Kapsam dışı:** Kayıt biçimini değiştirmek, eski kayıtları onarmak, arayüz.

## [x] G-150: Nedensellik hesabını hızlandırma (`causal/step.py`, Yağız 09.12, güçlendirme 4. parça)

**Hedef:** Zincir testi ve sektör araması, sonuçları hiç değişmeden daha kısa sürsün.

**Bitme şartı (test):** (`tests/test_causal_step.py`)
- Hızlı kaydırma testi eski döngüyle 6 farklı yoğunluk/seyreltme durumunda birebir aynı sayıyı verir
- Olayların yarısının olay olduğu 7000 günde 1000 kaydırmalı `stats` < 0,3 sn (eskisi ~0,6 sn)
- Hızlı kümelenme katsayısı (FFT ile çift sayma) çiftler üzerinden doğrudan toplamla aynı

**Dokunulacak dosyalar:** `src/vela/causal/step.py`, `tests/test_causal_step.py`

**Kapsam dışı:** Paralel çalıştırma, önbellek, arayüz.

## [x] G-149: Haber kaynağı arayüzü (`data/news.py`, Yağız 09.12, güçlendirme 3. parça)

**Hedef:** KAP, sosyal medya gibi yeni bir başlık kaynağı tek bir `news.register(Source(...))` çağrısıyla eklenebilsin; arşiv, kaynak sağlığı ve sert hareket açıklaması onu kendiliğinden kullansın.

**Bitme şartı (test):** (`tests/test_news_sources.py`)
- Yerleşik kaynaklar `Source` (tür `resmi`, https RSS); kayıt aynı kodu, bilinmeyen türü, https olmayan adresi, adressiz ve okuyucusuz kaynağı reddeder
- Kendi okuyucusu olan kaynak (ör. JSON) arşive girer: başlık temizlenir, zaman UTC'ye çevrilir, fazla alan (gövde metni) ve http(s) olmayan bağlantı atılır; sağlık tablosunda görünür
- Okuyucusu hata veren kaynak diğerlerini durdurmaz
- Sert hareket adaylarında kaynak türü döner; sosyal medya kaynağı yoksa "veri yok", varsa not kalkar

**Dokunulacak dosyalar:** `src/vela/data/news.py`, `src/vela/causal/sharp.py`, `tests/test_news_sources.py`, `tests/test_news.py` (sözlük yerine alan erişimi)

**Kapsam dışı:** Gerçek KAP ya da sosyal medya okuyucusu (KAP sık sorguyu engelliyor; sosyal medya için lisans/erişim kararı Yağız'da), ekran.

## [x] G-148: Haber kaynağı sağlığı ve çalışma özeti (`data/news.py`, Yağız 09.12, güçlendirme 2. parça)

**Hedef:** Hata vermeden terk edilen ya da bozulan haber akışı (ör. TCMB PPK: son kayıt 2025-03) ve atlanan zamanlanmış çalışmalar görünür olsun.

**Bitme şartı (test):** (`tests/test_news.py`)
- Her kaynağın `max_quiet_days` sınırı var
- `source_health`: kaynak başına satır sayısı, en yeni başlık zamanı, sessiz gün sayısı, yayın zamanı olmayan pay, durum (`tamam` / `sessiz` / `kayıt yok`); arşivin ilk çalışmasında görülen zamansız satır eski akışı taze göstermez
- `--ozet` her çalışmada (yeni satır olmasa da) özeti ve kaynak sağlığını JSON'a yazar

**Dokunulacak dosyalar:** `src/vela/data/news.py`, `tests/test_news.py`; gizli `vela-veri` deposunda `haber-arsivi.yml` (saatlik, özet dosyası) ve `gece-veri.yml` (yedek zamanlama)

**Kapsam dışı:** Yeni haber kaynağı (3. parça: kaynak arayüzü), uygulama ekranı.

## [x] G-147: Nedensellik p-değerinde kümelenme düzeltmesi ve yanlış alarm testi (`causal/step.py`, Yağız 09.12, güçlendirme 1. parça)

**Hedef:** FDR'ye giren hızlı p-değeri (`p_analytic`), olaylar kümelendiğinde ve sonuç kalıcı olduğunda (faiz, enflasyon gibi dış seriler) sahte bağ bulmasın.

**Bitme şartı (test):** (`tests/test_causal_step.py`)
- Bağ olmayan yapay veride (15 günlük olay patlamaları, uzun artış/indirim dönemli faiz serisi) 60 denemede `p_analytic < 0,05` oranı ≤ %10 (düzeltmeden önce ~%35)
- `design_effect` her sonuçta döner; bağımsız sonuçta 1 ile 1,3 arası ve güçlü bağ yine p < 0,01 ile bulunur; kümelenmiş yapay veride > 2

**Dokunulacak dosyalar:** `src/vela/causal/step.py`, `src/vela/causal/trials.py` (sadece açıklama), `tests/test_causal_step.py`

**Kapsam dışı:** Kaydırma testinin hızı (4. parça), "ilişki değişti mi" iki oran testi, arayüz.

## [x] G-146: Strateji atölyesi → Nedensellik sekmesi (`web/causal_api.py`, `causal/workspace.py`, `js/causal.js`, Yağız 08.12, nedensellik 7. parça)

**Hedef:** Nedensellik motorunu uygulamadan kullanmak: veriyi bu bilgisayarda hazırlamak, zincir kurup test etmek, sektör araması, Gemini önerisi, sert hareketler ve deneme/ileri kayıt tablosu; varsayılan düzey sektör.

**Bitme şartı (test):** (`tests/test_causal_api.py`, `tests/tarayici/test_nedensellik.py`)
- Tablo yokken uç noktalar "Veriyi hazırla" der; kurulum bütün sembolleri önce indirir, okunamayanı atlayıp listeler, sektör serilerini ekler
- Sütun listesi varsayılan olarak hisse içermez; `stocks=true` ile içerir; kullanıcının zinciri hisse kullanabilir ve kayda "hipotez" olarak girer
- Arama sadece sektör adımı döndürür; Gemini istemi hisse içermez, öneri ileri kayda girer; sert hareketler en yeni üstte, sosyal medya "veri yok"; önce/sonra karşılaştırması
- Başka siteden gelen istek reddedilir
- Ekranda: tablo yoksa uyarı ve düğme kapalı; zincir testi kartı (bulma/doğrulama, şans düzeltmesi), Gemini önerisi, sert hareket tablosu, kayıt tabloları; sayfa grafiğin yerine açılır

**Dokunulacak dosyalar:** `src/vela/causal/{workspace,propose,sharp}.py`, `src/vela/web/{causal_api,app}.py`, `src/vela/web/static/{index.html,css/app.css,js/causal.js,js/api.js,js/pages.js,js/app.js}`, `tests/test_causal_api.py`, `tests/tarayici/{test_nedensellik.py,sunucu.py,sayfa.py,test_atolye.py}` (atölyenin dördüncü alt sayfası)

**Kapsam dışı:** Gizli depodan veri indirme (token); sosyal medya kaynağı.

## [x] G-145: Sert hareket açıklaması ve "ilişki değişti mi" kontrolü (`causal/sharp.py`, Yağız 08.12, nedensellik 6. parça)

**Hedef:** Bir endeks ya da sektörün kendi son bir yılındaki en uç %1–2'lik günlerini bulup her birini "bilinen neden (takvim, faiz, petrol, kur) / haber (başlık arşivinden, kaynak gösterilerek) / sosyal medya (veri yok) / açıklanamadı" diye etiketlemek; bir zincirin bir tarihten önce ve sonra değişip değişmediğini ölçmek.

**Bitme şartı (test):** (`tests/test_causal_sharp.py`)
- Sert hareket eşiği sadece geçmişten (son 252 gün); eklenen uç gün bulunur, sonraki veri önceki günlerin sonucunu değiştirmez
- Aynı gün takvim olayı, faiz değişikliği ya da petrol/kur sert hareketi (aynı gün ya da önceki gün) "bilinen neden" olarak, hangisi olduğuyla döner; serinin kendisi kendi nedeni sayılmaz
- Haber adayları önceki kapanıştan o günün kapanışına (borsanın saatine göre) yayımlanan başlıklardır; sonraki başlık aday değil
- Model etiketi sadece adaylar arasından başlık gösterebilir; listede olmayan numara atılır; başlık gösterilen hareket "haber" olur ve bağlantısı döner
- Arşiv başlamadan önceki hareketlerde "haber arşivi yok" notu; sosyal medya her zaman "veri yok"
- "İlişki değişti mi": bağı bir tarihte kopan zincirde "değişti", sabit zincirde "değişmedi", az örnekte "belirsiz"

**Dokunulacak dosyalar:** `src/vela/causal/sharp.py`, `tests/test_causal_sharp.py`

**Kapsam dışı:** Web sayfası (7. parça); sosyal medya kaynağı; haber metni (sadece başlık).

## [x] G-144: Gemini ile nedensellik zinciri önerisi ve ileri test kaydı (`causal/propose.py`, `causal/forward.py`, Yağız 08.12, nedensellik 5. parça)

**Hedef:** Gemini'nin (mevcut istemci, Claude API yok) mekanizmasıyla birlikte zincir önermesi; her önerinin istatistik motorunda ölçülüp deneme kaydına (FDR ailesine) girmesi; modelin geçmişi ezberlemiş olabileceği için önerilen zincirin ayrıca ileriye dönük kayda alınması ve sadece kayıttan sonraki olaylarla ölçülmesi.

**Bitme şartı (test):** (`tests/test_causal_propose.py`)
- İstemde sadece izinli sütunlar var (sektör, endeks/emtia/döviz/tahvil, dış seri, takvim olayı); hisse sütunu yok (açıkça istenmedikçe)
- İstemdeki geçmişte sadece bulma dönemi sonuçları var; doğrulama p-değeri ve hüküm modele gösterilmez
- Cevaptaki JSON zincirleri okunur; bilinmeyen sütun, hisse sütunu, 2–5 dışı adım, geçersiz gecikme/yön, mekanizması olmayan, aynı cevapta ya da kayıtta zaten denenmiş zincir nedeniyle reddedilir ve deneme sayılmaz
- Geçerli her öneri `gemini` kaynağıyla kayda girer (FDR ailesi büyür), sonuçta "model geçmişi görmüş olabilir" işareti ve mekanizma var
- Geçerli her öneri ileri test kaydına girer; başlangıç kayıttan sonraki iş günü; ileri ölçümde başlangıçtan önceki olaylar sayılmaz, az örnekte "bekliyor", gerçek bağda "tutuyor", bağsızda "tutmuyor"
- `GeminiProposer.ask` istemi gönderip metni döndürür (sahte bağlantıyla)

**Dokunulacak dosyalar:** `src/vela/causal/{propose,forward}.py`, `src/vela/research/gemini.py` (`ask`), `tests/test_causal_propose.py`

**Kapsam dışı:** Sert hareket etiketleme ve haber başlıkları (6. parça); "ilişki değişti mi" kontrolü (6. parça); web sayfası (7. parça); Claude API.

## [x] G-143: Sektör serileri ve sektör düzeyinde sınırlı zincir araması (`causal/sectors.py`, `causal/search.py`, Yağız 08.12, nedensellik 4. parça)

**Hedef:** Makro etkileri (petrol, faiz, kur) hisse yerine sektör düzeyinde ölçmek: aynı borsadaki aynı sektörün hisselerinden eşit ağırlıklı seri; verilen nedenden başlayıp en iyi sektör zincirlerini bulan dar bir arama; taranan her aday deneme sayılır.

**Bitme şartı (test):** (`tests/test_causal_sectors.py`, `tests/test_causal_step.py`)
- En az 2 üyesi olan sektörler listelenir; tek hisseli sektör yok
- Sektör serisi üyelerin eşit ağırlıklı günlük getirisinden kurulur; o gün fiyatı olmayan üye atlanır, hiçbir üye yoksa gün boş; hisse sütunları aynen kalır
- Sektör serisi tek adımda neden ve sonuç olabilir (`close:` gibi); kaydırmasız (normal yaklaşımı) p-değeri etkinin yönünü doğru verir ve her sonuçta `p_analytic` döner
- Arama yapay veride bağlı sektörü ilk sırada bulur, taranan aday sayısını doğru sayar, zincirleri ve tarama p-değerlerini kayda yazar; hisse sütunu hiç kullanmaz; sadece bulma döneminde tarar
- Taranan adayların p-değerleri FDR ailesine girer (300 taramanın yanında p=0,01 geçmez)

**Dokunulacak dosyalar:** `src/vela/causal/{sectors,search,step,trials}.py`, `tests/test_causal_sectors.py`, `tests/test_causal_step.py`, `tests/test_causal_trials.py`

**Kapsam dışı:** Gemini önerisi (5. parça); sert hareket kontrolü (6. parça); web sayfası (7. parça); tarihsel sektör üyeliği.

## [x] G-142: Nedensellik deneme kaydı, FDR düzeltmesi, bulma/doğrulama dönemi (`causal/trials.py`, Yağız 08.12, nedensellik 3. parça)

**Hedef:** Her denenen zinciri kaydetmek; bütün denemelerin p-değerlerini Benjamini-Hochberg ile birlikte düzeltmek; zinciri 2000–2017'de bulup 2018'den bugüne hiç değiştirmeden doğrulamak ve "destekleniyor / desteklenmiyor / belirsiz" hükmü vermek.

**Bitme şartı (test):** (`tests/test_causal_trials.py`)
- Benjamini-Hochberg bilinen örnekte doğru p-değerlerini geçirir, düzeltilmiş değerler 0–1 arasında ve sıra korunur; NaN sayılmaz
- Dönem veriyi değil olayları böler: 2018 verisi bulma dönemi sonucunu değiştirmez; eşik penceresi kesilmez
- Kayıt her denemeyi sayar ve dosyadan geri okunur (id, zaman, kaynak)
- Gerçek zincir "destekleniyor"; doğrulamada bağı kaybolan zincir "desteklenmiyor"; 40 bağsız deneme arasında p=0,03 olan zincir FDR'den geçemez; doğrulamada örnek azsa "belirsiz"
- Sonuç JSON'a uygun (NaN yok) ve "öngörü gücü nedensellik değildir" notu var

**Dokunulacak dosyalar:** `src/vela/causal/{chain,trials}.py`, `tests/test_causal_trials.py`

**Kapsam dışı:** Sektör serileri ve arama (4. parça); Gemini önerisi (5. parça); sert hareket kontrolü; web sayfası.

## [x] G-141: Nedensellik zinciri: 2–5 adım, üç okuma (`causal/chain.py`, Yağız 08.12, nedensellik 2. parça)

**Hedef:** "Petrol düştü → kur düştü → THY endeksten iyi gitti" gibi 2–5 adımlı bir zinciri hizalı tablodan üç okumayla ölçmek: adım adım, çarpım (Markov) ve doğrudan gözlenen yol; okumalar tutmuyorsa zinciri "şüpheli" işaretlemek.

**Bitme şartı (test):** (`tests/test_causal_chain.py`)
- Adım sayısı 2'den az ya da 5'ten çok ise hata
- Ara düğümün olayı önceki adımın sonucunun pencere sonuna taşınmış hâlidir ve geleceğe bakmaz (D'den sonraki veri değişince D'ye kadarki olaylar aynı)
- Gerçek (yöne bağlı) Markov zincirinde çarpım ile doğrudan okuma birbirine yakındır ve zincir şüpheli değildir; A'nın C'ye B'den geçmeyen ek yolu varsa doğrudan okuma çarpımdan yüksek çıkar ve zincir şüpheli olur
- Doğrudan okumada her aşamada yolda kalan olay sayısı azalarak gider; bağ yoksa p > 0,05; az örnekte okuma "yetersiz"
- Dış seri (faiz) düğüm olabilir (fark ölçülür); gecikmeler yol boyunca toplanır; sonuçta tarif ve "öngörü gücü nedensellik değildir" notu bulunur

**Dokunulacak dosyalar:** `src/vela/causal/{__init__,chain,step}.py`, `tests/test_causal_chain.py`

**Kapsam dışı:** Deneme sayacı ve FDR düzeltmesi, bulma/doğrulama dönemi (3. parça); sektör serileri ve arama (4. parça); yapay zeka önerisi; web sayfası.

## [x] G-140: Nedensellik tek adım motoru (`causal/step.py`, Yağız 08.12, nedensellik 1. parça)

**Hedef:** Hizalı tablodan "X olayı olduktan sonra a–b gün içinde Y ne yaptı" sorusunu olasılık, taban oran, örnek sayısı, güven aralığı ve şans p-değeriyle cevaplamak; 2–5 adımlı zincirlerin yapı taşı.

**Bitme şartı (test):** (`tests/test_causal_step.py`)
- Olay eşiği sadece geçmiş veriyle hesaplanır: D'den sonraki veri değişince D'ye kadarki olaylar aynı; ilk `window` gün boş
- Gecikme a < 1 reddedilir; sonuç D+a−1 → D+b getirisinin yönü; pencere sonu tatilse boş; `market` verilirse endeks getirisi çıkarılır
- Güçlü bağ (yapay veri) p < 0,01 ile bulunur; bağ yoksa p > 0,05; örtüşen pencereler iki kez sayılmaz; n < 30 "yetersiz"
- Wilson aralığı bilinen değerle aynı; kapanışlarda fiyat düzeyi olayı reddedilir

**Dokunulacak dosyalar:** `src/vela/causal/{__init__,step}.py`, `tests/test_causal_step.py`

**Kapsam dışı:** Zincir (2. parça), deneme sayacı ve FDR düzeltmesi, bulma/doğrulama dönemi (3. parça), otomatik arama, web sayfası.

## [x] G-139: Çoklu zaman dilimi: günlük grafikte ve stratejide haftalık/aylık değer (Yağız 08.12)

**Hedef:** Günlük grafikte haftalık (aylık) göstergeyi görmek; strateji kodunda ve kural kurucuda "haftalık trend yukarıyken" gibi koşul yazabilmek; gelecek verisi sızdırmadan.

**Bitme şartı (test):**
- Haftanın (ayın) değeri, dönem takvimde bittikten sonraki ilk günden itibaren görünür; kesilmiş veriyle hesap tam verideki aynı günlerle aynı (`tests/test_cok_zaman_dilimi.py`)
- `g.haftalik.sma(20)`, `g.aylik.rsi(14)`, `f.haftalik.close` çalışır ve geleceğe bakma denetimini geçer; kural kurucu `timeframe` alanıyla bunları yazar
- `GET /api/indicator?source_timeframe=1w` günlük mumlara haftalık değerleri yazar; grafikten büyük olmayan kaynak yok sayılır, bilinmeyen kaynak 400
- Gösterge ayarlarında "Zaman dilimi" seçimi (varsayılan "Grafikle aynı"), saklanır; kural kurucuda her seri için zaman dilimi (`tests/tarayici/test_gostergeler.py`, `test_strateji_kurma.py`)

**Dokunulacak dosyalar:** `src/vela/indicators/timeframe.py`, `src/vela/strategies/{python_strategy,rule_code}.py`, `src/vela/web/{app,builder_api}.py`, `src/vela/web/static/js/{api,indicators,indicator-panel,strategy-builder,strategy,timeframes}.js`, testler

**Kapsam dışı:** Kendi göstergesini grafikte başka zaman diliminde çizmek (kodunda `g.haftalik` yine kullanılabilir); formül dili; gelişen (bitmemiş) haftanın değeri.

## [x] G-137: Monte Carlo testi (`validation/monte_carlo.py`, Yağız 08.12, doğrulama aşaması)

**Hedef:** Tek testin sonucu işlemlerin şanslı bir sırasına mı dayanıyor görmek: işlem sırası karıştırılınca en büyük düşüşün dağılımı, işlemler yeniden örneklenince toplam getirinin dağılımı ve zarar olasılığı.

**Bitme şartı (test):**
- Sıra karıştırmada toplam getiri değişmez, gerçek düşüş `max_drawdown` ile aynı, yüzdelikler sıralı (`tests/test_monte_carlo.py`)
- Kazanç/kayıp sırayla dizilmişse "şanslı sıra" (≥%90 karıştırmada düşüş daha derin); kayıplar baştaysa değil
- Hepsi kazançsa zarar olasılığı 0, hepsi kayıpsa 1; aynı girdi aynı sonuç (sabit tohum); 10'dan az işlemde hesaplanmaz
- `/api/strategy/test` yanıtında `monte_carlo`, gerçek değerler metriklerle aynı; ekranda not ve Sonuç sekmesinde tablo (`tests/tarayici/test_strateji_paneli.py`)

**Dokunulacak dosyalar:** `src/vela/validation/monte_carlo.py`, `src/vela/metrics/trades.py` (işlem başlangıçları), `src/vela/web/app.py`, `src/vela/web/static/{index.html,js/strategy.js}`, testler

**Kapsam dışı:** Toplu test, portföy testi ve tarama (sonra eklenebilir); geçmişe yazmak; motoru değiştirmek.

## [x] G-138: Parametre sağlamlık haritası (`validation/robustness.py`, Yağız 08.12)

**Yapan:** Claude. Ajan bu görevi almaz.

**Hedef:** Parametre taramasında en iyi ayarın komşu değerlerde de çalışıp çalışmadığını (aşırı uyum) tek skorda ve ısı haritasında görmek.

**Bitme şartı (test):**
- Komşu: her parametrede ızgarada en çok bir adım uzak kombinasyon. Skor = komşuların en iyinin Sharpe'ını koruma oranının ortalaması (0–1'e kırpılır, hata veren komşu 0) × 100; ≥70 "sağlam", ≥40 "orta", altı "kırılgan"; en iyi Sharpe ≤ 0 ise 0; komşu yoksa skor yok (`tests/test_robustness.py`)
- Sağlam bölge: kendisi ve komşularının ortalama Sharpe'ı en yüksek kombinasyon; tek sivri tepe yerine plato seçilir
- Isı haritası: her parametre çifti için Sharpe tablosu, diğer parametreler en iyinin değerinde; tek parametrede tek satır; ızgarada olmayan ya da hata veren hücre boş
- `POST /api/strategy/sweep` yanıtında `robustness`; her kombinasyon yine bir deneme sayılır (`tests/test_robustness.py`)
- Tarama sekmesinde "Sağlamlık" kartı, ısı haritası (en iyi ve sağlam bölge işaretli) ve "Komşular" düğmesi (koddaki değerlerin ±%20 ve ±%40'ı) (`tests/js/sweep-grid.test.mjs`, `tests/tarayici/test_strateji_paneli.py`)

**Dokunulacak dosyalar:** `src/vela/validation/robustness.py`, `src/vela/web/sweep_api.py`, `src/vela/web/static/{index.html,css/app.css,js/strategy-sweep.js,js/sweep-grid.js}`, testler

**Kapsam dışı:** Hazır stratejilerin ızgaralı araştırması (`validation/sweep.py`), toplu testte sağlamlık, geçmiş kaydının alanları (`results/history.py`).

**Örnek girdi → çıktı:** `n=10,20,30` Sharpe 0,2 / 1,0 / 0,2 → en iyi n=20, skor 20 "kırılgan"; 0,9 / 1,0 / 0,9 → skor 90 "sağlam".

## [x] G-241: Walk-forward testi: ayarlı pencereler, birleşik test eğrisi, verim oranı (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Parametre taramasındaki basit kayan pencere (3 yıl eğitim → 1 yıl test, sadece getiri listesi) tam bir walk-forward testine dönsün: süreler ve pencere türü seçilsin, test dilimleri birleşik eğri olarak görülsün, aşırı uydurma sayıyla ve olasılıkla ölçülsün.

**Bitme şartı (test):** (`tests/test_walk_forward_report.py`, `tests/tarayici/test_strateji_paneli.py`)
- `walk_forward_splits(..., step_years, anchored)`: 2/2/2 adımla pencereler çakışmaz; genişleyen pencerede eğitim hep ilk yıldan başlar
- Başı/sonu yarım yıl olan dilim atlanır (eğitim %75, test %50 altı); sermaye 0'a inince rapor bozulmaz
- Seçim sadece eğitim verisine bakar: son test yılının fiyatları değişince seçilen parametreler aynı kalır
- Birleşik test eğrisi ilk eğitimin son gününde 1'den başlar, sadece test günlerini içerir, sonu pencere getirilerinin çarpımı
- Verim oranı = testteki yıllık getiri / eğitimdeki yıllık getirilerin ortalaması (eğitim ortalaması yıllık %1'in altındaysa yok)
- Al-tut'u yenme olasılığı tek yönlü binom (5/5 → 1/32); Sharpe farkı p değeri 0–1 arası; hep içeride olan aday al-tut ile aynı
- Tarama yolu `train_years` (1–10), `test_years` (1–3), `anchored` alır; sınır dışı 422; veri kısaysa not süreleri yazar
- Ekranda Eğitim/Test/pencere türü seçilir, istekte gider, saklanır; sonuçta pencere tablosu, grafik, "Verim oranı" kartı ve olasılık notları

**Dokunulacak dosyalar:** `src/vela/validation/{walkforward.py,code_sweep.py}`, `src/vela/web/sweep_api.py`, `src/vela/web/static/{index.html,css/app.css,js/strategy-sweep.js,i18n/en.json}`, `tests/test_walk_forward_report.py`, `tests/tarayici/test_strateji_paneli.py`, `tests/kabul/test_kabul_g112.py` (anahtar listesine yeni alanlar)

**Kapsam dışı:** Ayrı bir walk-forward sekmesi; araştırma ajanının (`research/evaluate.py`) pencereleri; tek testteki (Sonuç) metrikler.

## [x] G-243: Biten görevleri `BACKLOG.md`'den arşive taşımak (Yağız 11.12)

**Hedef:** `BACKLOG.md` 118 KB'tı ve 75 görevi bitmişti; her çalışmanın başında baştan okunuyordu. Biten 75 görev aynı sırayla `BACKLOG_ARSIV.md`'nin sonuna taşındı (118 KB → 14 KB). Açık alt maddesi olan görevler, başlıklar ve taslaklar yerinde kaldı.

**Bitme şartı:** Belge taşıma; program kodu değişmez (otomatik test yok). Taşınan metin birebir aynıdır.

**Dokunulacak dosyalar:** `BACKLOG.md`, `BACKLOG_ARSIV.md`

## [x] G-231: Endekse göre göreli güç göstergesi, 1. parça: grafik (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Hissenin endekse (ör. XU100, S&P 500) göre göreli gücü grafikte alt panel olarak ve formülde kullanılabilsin.

**Bitme şartı (test):**
- Göreli güç = hisse kapanışı / endeks kapanışı (aynı günler; endekste olmayan gün önceki endeks değeriyle), isteğe bağlı oran ortalaması
- Endeks sayı koduyla seçilir (parametreler sadece sayı); 0 = sembolün kendi piyasasının endeksi
- Testler gerçek Yahoo'ya gitmez; endeks fiyatı sahte kaynakla verilir; geleceğe bakmama testi geçer
- Endeks verisi yoksa değer boş, hata yok

**Dokunulacak dosyalar:** `src/vela/indicators/`, `src/vela/web/app.py` (gösterge API'si), `src/vela/web/static/js/indicator-panel.js`, `src/vela/web/static/i18n/en.json`, testler

**Kapsam dışı:** Birden çok endeksle aynı anda karşılaştırma.

## [x] G-352: Makro seriler grafikte ve formülde: işsizlik, büyüme, iş ve tüketici güveni (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Türkiye, ABD, Almanya ve Birleşik Krallık için işsizlik oranı, yıllık reel büyüme (GSYH), iş dünyası güveni ve tüketici güveni grafikte "Makro" grubunda alt panel olarak açılsın; formülde (`issizlik_tr() > 9`), kural kurucuda ve strateji kodunda (`g.buyume_us()`) kullanılsın. Değer yayın gününden itibaren görünür (geleceğe bakılmaz).

**Bitme şartı (test):** (`tests/test_makro_gostergeleri.py`, `tests/test_macro_update.py`, `tests/tarayici/test_gostergeler.py`)
- 16 seri `external.available()`'da ve gösterge olarak kayıtlı (alt panel, parametresiz); büyümede 0, güvende 100 çizgisi
- Değer sadece `published` gününden itibaren; büyüme = çeyreklik GSYH'nin 4 çeyrek öncesine göre % değişimi
- Veri kesilince geçmiş değerler değişmez; dosya yoksa seri boş
- Formül, kural kurucu, strateji kodu ve `/api/indicator` serileri kullanır
- İndirme: `<kurum>,<akış>,<sürüm>/<anahtar>` OECD kodu ve `2026-Q3` çeyreklik dönem okunur; karışık seri reddedilir
- Menüde "Makro" grubu 16 düğme; seçilince alt panel açılır; başlıklar `en.json`'da

**Dokunulacak dosyalar:** `src/vela/data/{external.py,macro_update.py}`, `src/vela/indicators/external_series.py`, `src/vela/web/static/{index.html,js/indicator-panel.js,i18n/en.json}`, `veri/makro/{seriler.csv,README.md,<16 yeni seri>.csv}`, `tests/test_makro_gostergeleri.py`, `tests/test_macro_update.py`, `tests/tarayici/test_gostergeler.py`

**Kapsam dışı:** Nedensellik aracında bu serileri aday yapmak (`causal/propose.py` önekleri); PMI (ücretsiz resmi kaynak yok, yerine OECD iş güveni); ilk açıklanan (revizyonsuz) değerler.

## [x] G-333: Oynaklığa göre pozisyon büyüklüğü (oynaklık hedefi) (Yağız 11.12)

**Yapan:** Claude. Ajan bu görevi almaz.

**Hedef:** Risk penceresinde yıllık oynaklık hedefi seçilir; pozisyon, son 20 mumun oynaklığına göre küçülür. Tek test, toplu test, karşılaştırma ve strateji karmasında çalışır. Sabit risk yüzdesi (işlem başına risk) zaten vardı.

**Bitme şartı (test):**
- `vol_scale` = min(1, hedef / `hist_vol`), ısınmada NaN; gelecekteki fiyat geçmiş boyutu değiştirmez.
- `apply_vol_target`: boyut girişte alınır, işlem içinde 10 puan ve üstü farkta güncellenir; ısınmada girilmez.
- İşlem başına riskle birlikte küçük boyut kullanılır; boş ayar eski sonucu verir.
- `/api/strategy/test`, `/api/strategy/batch`, `/api/strategy/portfolio` `risk.vol_target_pct`'yi uygular; 0 ve 200 üstü 422.
- Risk penceresinde alan; sonuçta "Ort. boyut", "Boyut güncelleme" ve not; seçim saklanır.

**Dokunulacak dosyalar:** `src/vela/engine/risk.py`, `src/vela/web/risk_settings.py`, `src/vela/web/static/js/risk.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/en.json`, `tests/test_oynaklik_hedefi*.py`, `tests/tarayici/test_oynaklik_hedefi_paneli.py`

**Kapsam dışı:** Hesap (portföy) düzeyinde oynaklık hedefi; kaldıraç (boyut 1'i geçmez).

**Örnek girdi → çıktı:** hedef %15, son 20 günün yıllık oynaklığı %30 → pozisyonun 0,5'i.

## [x] G-284: Nokta-zamanlı finansal veri katmanı (Yağız 11.12: "finansalları stratejide kullanmak çok önemli")

**Yapan:** Claude.

**Hedef:** Her finansal dönem sadece açıklandığı günden sonra görünsün; her güne o gün bilinen dönemlerden F/K, PD/DD, FD/FAVÖK, marjlar, ROE, borç/özkaynak ve yıllık büyüme yazılabilsin (stratejide kullanmanın ön şartı).

**Bitme şartı (test):** (`tests/test_fundamentals_pit.py`, `tests/test_fundamentals.py`)
- BIST açıklanma günü = yasal son gün (çeyrek 40, 6 ay 50, yıl 70 gün) + 10 gün tatil payı + 1; bilinen ek süre (2024 Ç1, Ç2) kullanılır
- Diğer piyasalar: dönem sonundan sonraki 120 gün içindeki ilk açıklama + 1 gün; açıklama yoksa çeyrek 90, yıl 120 gün
- Dönem açıklanma gününden bir gün önce görünmez, o gün görünür
- TTM = art arda 4 çeyrek; eksik çeyrekte boş; daha yeni yıllık tablo varsa o kullanılır; büyüme bir yıl öncesine göre
- Elle hesaplanmış F/K, PD/DD, FD/FAVÖK, marj, ROE, borç/özkaynak, büyüme
- Gelecekte açıklanacak dönemin rakamı değişince geçmiş günlerin değeri değişmez; fiyat kesilince ilk günler aynı
- Dönem sonundan sonra bölünme olunca F/K sıçramaz; zararda F/K boş
- Önbellek: ilk görülen rakam korunur, yeni dönem eklenir; ağsız okuma

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py` (yeni), `src/vela/data/fundamentals.py`, testler

**Kapsam dışı:** Formül/strateji/grafik bağlantısı (G-285), ABD için SEC'ten uzun geçmiş (G-286).

## [x] G-285: Finansal oranları formülde, stratejide ve grafikte kullanmak

**Yapan:** Claude (G-284 ile aynı öneride: ölü kod bekçisi kullanılmayan modülü tek başına kabul etmiyor).

**Hedef:** `fk() < 10`, `g.pddd()`, kural kurucu ve grafikte alt panel olarak G-284'ün günlük oranları kullanılabilsin; veri kapsamı test sonucunda açıkça yazılsın.

**Bitme şartı (test):**
- 9 gösterge (fk, pddd, fd_favok, net_marj, favok_marj, roe, borc_ozk, satis_buyume, kar_buyume) kayıtta; formülde ve strateji kodunda çalışır
- Kod/formül bu adları kullanıyorsa sembolün finansal verisi indirilir ve fiyat tablosuna eklenir; kullanmıyorsa ağ isteği yapılmaz
- Veri olmayan günde koşul sağlanmaz (NaN); sonuçta "finansal veri şu tarihten itibaren" uyarısı
- Haftalık/aylık mumda son değer; geleceğe bakmama testi geçer; İngilizce sözlük

**Bitme şartı testleri:** `tests/test_finansal_formul.py`

**Dokunulacak dosyalar:** `src/vela/indicators/`, `src/vela/web/app.py` ve test çalıştıran API'ler, `src/vela/scan/screener.py`, `src/vela/data/store.py`, `src/vela/web/static/`, `src/vela/research/gemini.py`, testler

**Kapsam dışı:** SEC kaynağı (G-286).

## [x] G-330: Rejime göre sonuç: yıllık getiri, en büyük düşüş, şans testi, "yetersiz" etiketi ve oynaklık ekseni (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Sonuç sekmesindeki "Piyasa rejimine göre" tablosu (07.12) farklı uzunluktaki rejimleri kıyaslanabilir göstersin, az günlü sonucu anlamlıymış gibi sunmasın ve stratejinin yüksek / düşük oynaklıkta nasıl çalıştığını da göstersin.

**Bitme şartı (test):** (`tests/test_regime.py`, `tests/test_regime_api.py`, `tests/tarayici/test_rejim_bolgeleri.py`)
- 63 günden az getiri günü olan rejimde `enough` yanlış; yıllık getiri ve p değeri yok; 63 ve üstünde yıllık = (1+toplam)^(252/gün) − 1
- En büyük düşüş sadece o rejimin günleri art arda eklenerek hesaplanır
- Şans testi (günlük fark getirisi, dairesel blok önyükleme, sabit tohum): belirgin farkta p < 0,01, gürültüde p > 0,05; strateji = al-tut ise p = 1; testli rejim sayısıyla Bonferroni
- Oynaklık rejimi: 20 günlük oynaklık geçmiş 252 günün ortancasının üstündeyse yüksek; ilk 271 gün rejimsiz; gelecekteki değişim geçmiş etiketi değiştirmez
- Tek test yanıtında `regimes.min_days`, satırlarda yeni alanlar, `regimes.volatility` (iki satır)
- Ekranda başlıkta "yıllık getiri", yeni sütunlar ("Maks. düşüş", "Şans testi": "p 0,01 · anlamlı" ya da "yetersiz") ve "Oynaklığa göre" tablosu; İngilizce karşılıkları

**Dokunulacak dosyalar:** `src/vela/metrics/regime.py`, `src/vela/web/regime_api.py`, `src/vela/web/static/{index.html,css/app.css,js/strategy.js,i18n/en.json}`, `tests/test_regime.py`, `tests/test_regime_api.py`, `tests/tarayici/test_rejim_bolgeleri.py`

**Kapsam dışı:** Toplu test, portföy ve karşılaştırma sayfalarına rejim sütunu; rejim kuralının eşiklerini değiştirmek.

## [x] G-371: Ek finansal oranlar formülde: ROA, brüt marj, serbest nakit akışı verimi, PEG, cari oran (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** G-285'teki 9 orana 5 oran eklensin; aynı nokta-zamanlı kurallarla (açıklandığı günden sonra) formülde, taramada ve grafikte kullanılsın.

**Bitme şartı (test):** (`tests/test_fundamentals_pit.py`)
- Elle hesaplanmış ROA, brüt marj, FCF verimi (piyasa değerine göre), PEG (F/K / yıllık kâr büyümesi %), cari oran
- Kâr küçülürse PEG boş; kalem yoksa ek oranlar boş
- Nakit akış tablosu ve dönen varlık / kısa vadeli yükümlülük satırları okunur
- Eski önbellek (yeni kalemler yok) günü dolmadan uzun geçmişle bir kez yeniden indirilir

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py`, `src/vela/data/fundamentals.py`, `src/vela/web/static/js/indicator-panel.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/en.json`, `tests/test_fundamentals_pit.py`, `tests/test_fundamentals.py`.

**Kapsam dışı:** Piotroski F ve Altman Z skorları (G-372); SEC kaynağına yeni etiketler (#337 birleşince).
## [x] G-375: İş Yatırım isteklerinde sınır ve hata ayrımı (11.12 inceleme bulguları, G-360'tan sonra)

**Yapan:** Claude.

**Hedef:** Site ~8 eş zamanlı istekten sonra cevap vermeyi kesiyor; tek HTTP hatası bütün BIST'i 10 dk durduruyordu; arka plan yenilemesi aynı şirketi iki kez indirebiliyordu.

**Bitme şartı (test):** (`tests/test_fundamentals.py`)
- HTTP hata kodu İş Yatırım'ı durdurmaz; bağlantı/zaman aşımı durdurur
- Yahoo'ya düşünce paralel şirket bilgisi isteği beklenmez
- Programın tamamında aynı anda en çok 6 İş Yatırım isteği
- Yıllık ve çeyreklik birlikte eskimişse şirket arka planda bir kez indirilir
- Nokta-zamanlı yükleme duraklamaya uyar ve hatayı hatırlar

**Dokunulacak dosyalar:** `src/vela/data/fundamentals.py`, `src/vela/data/fundamentals_pit.py`, `tests/test_fundamentals.py`.

## [x] G-373: BIST mali tablolarını gece indir (Yağız 11.12: "Gece indirme (vela-veri)")

**Yapan:** Claude.

**Hedef:** İş Yatırım yavaş ve dalgalı (11.12 ölçüm: istek 4–44 sn, bir turda yarısı 60 sn'de cevapsız). BIST mali tabloları gece gizli vela-veri'de 2007'den beri sabırla indirilsin, nokta-zamanlı kayıt olarak `bist-finansallar.json`'a yazılsın.

**Bitme şartı (test):** (`tests/test_finansal_gece.py`)
- İstek zaman aşımında ve yarım cevapta bekleyip tekrar dener, son denemede hatayı verir
- İlk indirme uzun geçmiş, sonra son yıllar; güncel sembol atlanır
- Okunamayan sembolün eski kaydı kalır, diğerleri sürer; hiçbiri gelmezse çıkış kodu 1
- Süre sınırı dolunca durur; kaydı olmayan semboller önce
- Listeden çıkan sembol dosyadan çıkar; sadece BIST hisseleri

**Dokunulacak dosyalar:** `src/vela/data/finansal_gece.py`, `src/vela/data/fundamentals_pit.py`, `tests/test_finansal_gece.py` (iş akışı vela-veri'de).

**Kapsam dışı:** vela-veri iş akışı (ayrı öneri, o depoda); Finansallar sekmesinin tabloları (sekme bugünkü gibi İş Yatırım/Yahoo).

## [x] G-374: Program gece hazırlanmış BIST kaydını okusun

**Yapan:** Claude.

**Hedef:** BIST hissesinde formül oranları önce vela-veri `kayit/finansallar` dalındaki `bist-finansallar.json`'dan gelsin (salt okunur anahtar `VELA_VERI_ANAHTARI`); gündüz İş Yatırım beklenmesin.

**Bitme şartı (test):** (`tests/test_finansal_gece.py`)
- Dosya en çok 12 saatte bir indirilir; anahtar yoksa istek yok; hata sonrası 1 saat denenmez
- Dosyadaki sembolde İş Yatırım ve Yahoo'ya hiç gidilmez
- Önbellek Yahoo'dan (kısa) geldiyse gece kaydı öne geçer

## [x] G-372: Piotroski F ve Altman Z skorları formülde ve taramada (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** `piotroski() >= 7`, `altman_z() < 1.81` gibi kurallar; her gün o gün açıklanmış dönemlerden (geleceğe bakmadan).

**Bitme şartı (test):** (`tests/test_fundamentals_pit.py`, `tests/test_fundamentals.py`)
- Elle hesaplanmış 9 puan; kötüleşen yılda 1 puan; önceki yıl yoksa ya da kalem eksikse (banka) boş
- Elle hesaplanmış Altman Z; açıklanmadan önce boş
- Esas faaliyet kârı, işletme nakit akışı, toplam yükümlülük, birikmiş kâr tablolardan okunur (İş Yatırım: 2OCE + 2OCF)

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py`, `src/vela/data/fundamentals.py`, `src/vela/indicators/fundamental_ratios.py`, `src/vela/web/static/js/indicator-panel.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/en.json`, testler.

## [x] G-287: Finansallar sekmesinde "Tüm geçmiş"; ABD hisselerinde tablolar SEC'ten (Yağız 11.12: "tamam")

**Yapan:** Claude.

**Hedef:** ABD hisselerinde sekme tabloları SEC'ten gelsin (iletişim bilgisi girilmişse; 2009'dan beri), "Tüm geçmiş" düğmesi bütün dönemleri göstersin. Varsayılan görünüm aynı kalır (son 5 yıl / 8 çeyrek, G-077).

**Bitme şartı (test):**
- `tests/test_fundamentals.py`: "Tüm geçmiş" 12 yılın hepsini verir, varsayılan görünüm 5 yıl, tek indirme. ABD hissesinde önce SEC denenir; SEC okunamazsa ya da iletişim bilgisi yoksa Yahoo kullanılır.
- `tests/test_sec_financials.py`: kayıtlar sekme tablolarına dönüşür (Yahoo satır adları, hisse başı kâr).
- `tests/test_web_api.py`: `tum=true` parametresi.
- `tests/tarayici/test_finansallar.py`: düğme istek gönderir ve geri döner.

## [x] G-530: İngilizcede Başlıklar sayfasının kaynak adları çevrilsin (özellik denetimi 12.12)

**Yapan:** Claude.

**Hedef:** Dil İngilizceyken Haberler → Başlıklar'daki Kaynak listesi ve tablodaki kaynak sütunu Türkçe kalıyordu ("TCMB PPK kararları", "KAP şirket bildirimleri …"). Adlar sunucudan (`vela.data.news.SOURCES`) gelir; sözlükte karşılıkları yoktu.

**Bitme şartı (test):**
- `tests/tarayici/test_dil.py`: İngilizcede Kaynak ve Tür listelerinde ve tablonun kaynak sütununda Türkçe harf yok; sayfada Türkçe yazı kalmaz.
- `tests/test_ceviri.py`: her haber kaynağının adı sözlükte var (yeni kaynak eklenince unutulmasın).

**Dokunulacak dosyalar:** `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Almanca sözlük (`de.json`, PR #368 açıkken ana dalda yok; o öneri bu 10 adı da eklemeli). Haber başlıkları (veridir, çevrilmez).

## [x] G-650: Tarayıcı: taramayı yazıyla tarif et, yapay zeka formüle çevirsin (Yağız 12.12: "tarayıcıda taramak istediğimiz şeyi koda dönüştürücek bi yapay zeka"; "strateji fikirleri ile aynı key i kullansın")
- **Hedef:** Tarayıcı'da "hacmi artan, RSI 30 altı bankalar" gibi bir yazı, denetlenmiş ve düzenlenebilir bir tarama formülüne (+ isteğe bağlı sektör ve evren) çevrilir.
- **Yapılan:** `scan/natural.py`: istem (formül dili, 122 gösterge, hazır koşullar, sektörler, evrenler), Gemini JSON cevabı, `check_formula`
  (ayrıştırma + mantıksal kök + fiyat göstergeliyse sahte tabloda hesap); geçersizse hata modele bir kez gösterilir, yine geçersizse 400.
  `POST /api/scan/natural`, `GET /api/scan/sectors`, `/api/scan?sector=`. Arayüzde "Formüle çevir" satırı ve "Bütün sektörler" süzgeci.
- **Dokunulacak dosyalar:** `src/vela/scan/natural.py` (yeni), `src/vela/web/scan_api.py`, `src/vela/web/app.py`, `static/index.html`, `static/js/scan-natural.js` (yeni), `static/js/scanner.js`, `static/js/api.js`, `static/i18n/en.json`, `de.json`, `tests/test_tarama_yapay_zeka.py` (yeni), `tests/tarayici/sunucu.py`, `tests/tarayici/test_tarayici.py`.
- **Bitme şartı:** `tests/test_tarama_yapay_zeka.py` (geçerli cevap, düzeltme turu, iki kez geçersiz → red, bilinmeyen sektör/evren atılır, API, sektör süzgeci), `tests/tarayici/test_tarayici.py` (yazı → formül → sektörle tarama; geçersiz formül kutuyu bozmaz).
- **Kapsam dışı:** formülde sektör fonksiyonu, birden çok sektör, otomatik tarama başlatma, gerçek Gemini ile kalite ölçümü.

## [x] G-620: Veri paketi, 1. parça: gece ham fiyatlı yıl dosyaları ve içerik listesi (Yağız 12.12: "grafik bilgilerini hep çekmektense indirme tarafına geçelim, server işine geçince oradan çekilebilsin")
- **Yapılan:** `data/pack.py`: gece fiyatlarından `paket/` klasörü: `fiyat-<yıl>.parquet` (bütün semboller, düzeltilmemiş OHLC float32 + hacim),
  `duzeltme.parquet` (sembol başına çarpan adımları: düzeltilmiş = ham × çarpan), `icerik.json` (dosya başına sha256, bayt, satır, içerik özeti).
  İçeriği değişmeyen dosya yazılmaz; temettüde sadece bu yılın ve düzeltme dosyası değişir. `nightly` ham kapanışı (`raw_close`) saklar;
  eski dosyada ham kapanış yoksa sembol bir kez baştan iner. vela-veri `gece-veri.yml` değişen dosyaları `veri-paketi` sürümüne yükler.
- **Dokunulacak dosyalar:** `src/vela/data/pack.py` (yeni), `src/vela/data/nightly.py`, `tests/test_pack.py` (yeni), `tests/test_nightly.py`; vela-veri `.github/workflows/gece-veri.yml`.
- **Bitme şartı:** `tests/test_pack.py` (geri kurma ≤ 2e-5, temettüde eski yıllar bayt bayt aynı, değişmeyen içerik yazılmaz, sha256 doğru), `tests/test_nightly.py` (G-620 testleri).
- **Kapsam dışı:** programın paketi okuması (G-621), finansallar (G-622), sunucu.

## [x] G-621: Veri paketi, 2. parça: program paketi indirir ve fiyatı önce oradan okur
- **Yapılan:** `data/pack_sync.py`: `sync` en çok 12 saatte bir (hata olursa 60 dk sonra) `veri-paketi` sürümünün içerik listesini
  indirir, sadece sha256'sı değişen dosyaları alır ve denetler (tutmazsa eski dosya kalır); anahtar `VELA_VERI_ANAHTARI`.
  `pack_first`: `load_prices` gerçek kaynakta önce paketten okur; paketin son gününden sonraki günler Yahoo'dan (son gün
  kapanışı 1e-4'ten fazla farklıysa hepsi Yahoo'dan), Yahoo okunamazsa paketteki günler. Paket `<depo>/paket` altında.
  Ayarlar → Veri: paket satırı (tarih, sembol, MB ya da "anahtar yok"); "Şimdi güncelle" paketi de hemen denetler.
- **Dokunulacak dosyalar:** `src/vela/data/pack_sync.py` (yeni), `src/vela/data/loader.py`, `src/vela/web/data_refresh_api.py`,
  `static/index.html`, `static/js/settings.js`, `static/i18n/en.json`, `static/i18n/de.json`, testler.
- **Bitme şartı:** `tests/test_pack_sync.py` (13 test), `tests/test_veri_guncelleme_api.py::test_status_includes_the_data_pack`,
  `tests/tarayici/test_ayarlar.py::test_data_section_shows_the_data_pack_state`.
- **Kapsam dışı:** finansallar (G-622), sunucu adresi.

## [x] G-622: Veri paketi, 3. parça: ABD ve diğer piyasaların finansalları gece indirilir
- **Yapılan:** `finansal_gece --piyasa abd|diger` (BIST aynı): kaynak programdakiyle aynı (`fundamentals_pit._default_source`:
  ABD SEC, okunamazsa Yahoo; diğerleri Yahoo + açıklama günleri), 7 günden yeni kayıt atlanır, süre sınırı, okunamayanın
  eski kaydı kalır. Çıktı `finansal-<piyasa>.json.gz` (aynı içerik aynı bayt) + `finansal-<piyasa>-icerik.json` (sha256).
  vela-veri `bist-finansal.yml`'ye `piyasalar` işi (abd, diger) eklendi: önceki dosyayı `veri-paketi` sürümünden alır, yükler.
  `pack_sync.sync` sürümdeki her `*-icerik.json`'u da eşitler; `fundamentals_pit.load` BIST dışında önce bu kaydı okur.
- **Dokunulacak dosyalar:** `src/vela/data/finansal_gece.py`, `src/vela/data/fundamentals_pit.py`, `src/vela/data/pack_sync.py`, `src/vela/data/pack.py`, `tests/test_finansal_paket.py` (yeni); vela-veri `.github/workflows/bist-finansal.yml`.
- **Bitme şartı:** `tests/test_finansal_paket.py` (8 test).
- **Kapsam dışı:** Finansallar sekmesinin tabloları (`fundamentals.get_financials`, 7 günlük önbellekle canlı kalır); BIST'in `kayit/finansallar` yolu.

## [x] G-570: Strateji fikirleri tek ya da birkaç hissede (Yağız 12.12: "strateji fikirleri hisseler içinde yapılabilsin")
- **Yapılan:** "Test edilecek semboller" kutusu Ayarlar'dan çıkıp her zaman görünür; listelerin yanında "Kendi seçimim":
  aramalı listeden hisse eklenir (en çok 50, tekrar yok, × ile çıkar). Seçim ve evren `vela.arastirma.*` ile saklanır.
  `POST /api/research/start` `symbols` alır (bilinmeyen sembol 400); oturum adı "THYAO.IS" ya da "A, B, C +2".
- **Dokunulacak dosyalar:** `web/research_api.py`, `static/index.html`, `static/js/research.js`, `static/js/research-symbols.js` (yeni), `static/css/app.css`, `static/i18n/en.json`, `static/i18n/de.json`, testler.
- **Bitme şartı:** `tests/test_research_api.py` (G-570 testleri), `tests/tarayici/test_arastirma.py::test_research_runs_on_picked_stocks_and_remembers_them`.
- **Kapsam dışı:** Çapraz test sayfası (zaten oturumun sembollerini keşif evreni sayar).

## [x] G-413: Görünen ad Adiutorius, 1. parça: uygulamanın içi (Yağız 12.12)
- **Neden:** "Vela" ABD'de finans yazılımında tescilli (Exegy, 5 USPTO kaydı). Yağız Adiutorius'u seçti: .com, .app ve GitHub adı boş.
- **Yapılan:** sayfa başlığı, üst çubuk, açılış ekranı, pencere başlığı, rehber, sürüm/güncelleme yazıları, alarm bildirimi,
  bağlantı mesajı, rapor başlığı, yedek hata mesajları, İngilizce çeviri ve README. Logo aynı.
- **Değişmeyen:** depo, Python paketi `vela`, ayar anahtarları `vela.`, `X-Vela-Dil` başlığı, yedekteki uygulama kimliği "Vela"
  (eski yedekler açılsın).
- **Dokunulacak dosyalar:** `static/index.html`, `static/js/*.js`, `static/i18n/en.json`, `web/masaustu.py`, `web/masaustu_guncelle.py`, `web/backup.py`, `README.md`, testler.
- **Bitme şartı:** `tests/test_adiutorius_adi.py` (sayfa, betikler ve çeviride görünen "Vela" yok; pencere, açılış, yedek mesajı yeni ad).

## [x] G-414: Görünen ad Adiutorius, 2. parça: Windows programı, kısayol ve klasörler

**Hedef:** Windows'ta program, kısayol ve klasörler Adiutorius adını taşır; kurulu eski Vela.exe kendiliğinden yeni ada geçer, veri kaybolmaz.

**Bitme şartı (test):**
- `exe_olustur.py` çıktısı `Adiutorius.exe`, simge aynı; `windows-exe.yml` sürüme geçiş için `Vela.exe` kopyasını da koyar (eski güncelleyici `Vela.exe` arar).
- Kurulu `Programs\Vela\Vela.exe` açılınca kendini `Programs\Adiutorius\Adiutorius.exe`'ye kurar, `Adiutorius.lnk` ekler, `Vela.lnk`'i siler.
- Veri klasörü `%LOCALAPPDATA%\Vela` → `Adiutorius` taşınır (varsa hiçbir şeye dokunulmaz); yedek klasörü "Adiutorius yedekleri".
- `kur.ps1`, `baslat.ps1`, `kisayol_olustur.ps1`, `kaldir.py`, `windows_benioku.txt` yeni ad; kaldırıcı eski adları da bilir.

**Dokunulacak dosyalar:** `araclar/*`, `src/vela/web/masaustu*.py`, `src/vela/web/backup.py`, `.github/workflows/windows-exe.yml`, `.github/workflows/windows-kurulum.yml`, testler.

**Kapsam dışı:** depo ve Python paketi adı; ayar anahtarları.

## [x] G-412: "Yapay zeka araştırması" sekmesinin adı "Strateji fikirleri" (Yağız 12.12)
- **Neden:** Yağız bu sayfanın nedensellik bulduğunu sandı; sayfa aslında yapay zekaya al-sat stratejisi yazdırıp test eder.
- **Yapılan:** sekme, sayfa başlığı, istek alanı ve düğme ("Fikir üret ve test et") yeniden adlandırıldı; istek alanının
  altına ne yaptığını ve neden-sonuç soruları için Nedensellik'i gösteren bir not eklendi. İç kimlikler (`arastirma`) aynı.
- **Dokunulacak dosyalar:** `static/index.html`, `static/js/research.js`, `static/js/guide.js`, `static/i18n/en.json`, testler.
- **Bitme şartı:** `tests/tarayici/test_atolye.py` (yeni ad, not metni, üst bölümde "araştırma" kelimesi yok), `test_dil.py`.

## [x] G-391: "Failed to fetch": ikinci pencere sunucusuz kalmasın (Yağız 11.12)
- **Neden:** Vela zaten açıkken ikinci kez açılınca yeni pencere ilk kopyanın sunucusunu kullanır; ilk kopya kapanınca
  pencerede her istek "Failed to fetch" veriyordu (Yağız'ın günlüğünde 11.12 21:25 iki açılış; 2 kullanıcıda da görüldü).
- **Yapılan:** pencere bekçisi (`masaustu.watch_server`): bağlı olunan portta art arda 2 kez kimse dinlemezse kendi
  sunucusunu boş portta başlatır ve pencereyi ona bağlar. Arayüz "Failed to fetch" yerine açık mesaj gösterir (`api.js`).
- **Dokunulacak dosyalar:** `src/vela/web/masaustu.py`, `src/vela/web/static/js/api.js`, `static/i18n/en.json`, testler.
- **Bitme şartı:** `tests/test_masaustu_bekci.py`, `tests/js/api.test.mjs`.

## [x] G-286: ABD hisseleri için SEC'ten uzun finansal geçmiş

**Yapan:** Claude. **Testler:** `tests/test_sec_financials.py`, `tests/test_fundamentals_pit.py`.

**Hedef:** NYSE/NASDAQ hisselerinde finansal oranlar 2009'dan itibaren, SEC'in gerçek başvuru (filed) tarihiyle hesaplansın.

**Bitme şartı (test):**
- SEC companyfacts → G-284 dönem kayıtları; açıklanma günü = filed + 1; ilk başvurulan rakam kullanılır (sonraki düzeltmeler değil)
- Çeyrek akımları 10-Q üç aylık değerlerden; Ç4 = yıl − 9 ay
- Testler SEC'e gitmez (sahte cevap)

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py`, `src/vela/data/sec_edgar.py`, testler

**Kapsam dışı:** Diğer piyasalar.

## [x] G-360: Hayatta kalma uyarısı ölçülen sapmayla ve belirgin (Yağız 11.12)

**Hedef:** Endeks listesiyle toplu test ve strateji karması bugünkü üyeleri geçmişe uyguladığında uyarı ölçülen sapmayı söylesin ve sıradan notlar arasında kaybolmasın.

**Bitme şartı (test):**
- Not S&P 500 ölçümünü (2006–2025, yılda ~5–7 puan, ~0,2 Sharpe, strateji−al-tut ~2 puan) yazar
- Toplu test ve karma cevabında `survivorship` alanı; kullanıcı listesinde yok
- Sayfada uyarı kutusunda bir kez görünür; İngilizce çevirisi var

**Dokunulacak dosyalar:** `src/vela/data/membership.py`, `src/vela/web/batch_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/static/js/strategy-batch.js`, `src/vela/web/static/js/strategy-portfolio.js`, `src/vela/web/static/i18n/en.json`, testler

**Kapsam dışı:** Geçmiş üyelik verisi (G-361, G-362).

## [x] G-361: S&P 500 listesi (Yağız 11.12)

**Hedef:** S&P 500 hazır liste olsun (geçmiş üyelik verisi en iyi bu endekste var).

**Bitme şartı (test):**
- `semboller.csv`'de bugünkü ~503 üye `SP500` etiketiyle, Türkçe sektörle; günlük endeks kontrolü listeyi okur ve akıl kontrolü (500–510)
- Toplu test ve karma sınırı listeyi ve eski üyelerini alır

**Dokunulacak dosyalar:** `veri/semboller.csv`, `.github/kontrol/endeks_guncelle.py`, `src/vela/ui/watchlists.py`, `src/vela/data/membership.py`, `src/vela/web/batch_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/static/js/lists.js`, `src/vela/web/static/i18n/en.json`, testler

**Kapsam dışı:** Nedensellik ve tarama ekranlarının sembol sınırları.

## [x] G-362: S&P 500 ve DAX geçmiş üyeliği (Yağız 11.12)

**Hedef:** S&P 500 (fja05680/sp500, 1996'dan beri) ve DAX 40 (Almanca Wikipedia değişiklik tablosu) giriş/çıkışları `endeks_degisiklikleri.csv`'ye; eski üyeler Yahoo'da verisi varsa katalogda etiketsiz satır.

**Bitme şartı (test):**
- Bu iki listede geçmiş kaydı başladıktan sonraki testte hayatta kalma notu yok; verisi olmayan eski üyeler sayıyla notta
- Sembol başına üyelik maskesi bilinen bir giriş ve çıkışta doğru

**Dokunulacak dosyalar:** `veri/endeks_degisiklikleri.csv`, `veri/semboller.csv`, `veri/semboller_kaynak.md`, `src/vela/data/membership.py`, `src/vela/web/batch_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/static/i18n/en.json`, `araclar/gecmis_uyelik.py` (tek seferlik dönüştürücü), testler

**Kapsam dışı:** FTSE 100, Nikkei 225, BIST, NASDAQ-100, S&P 100 (ücretsiz geçmiş kaynak yok).

## [x] G-310: Hacme göre kayma: az işlem gören hissede işlem maliyeti yüksek (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Maliyet piyasa başına sabitti (BIST hissesi 20 bps); küçük hissede gerçek makas çok daha geniş olduğu için sık işlem yapan stratejiler olduğundan iyi görünüyordu. Varsayımlara üçüncü seçenek gelsin; eski seçenekler ve varsayılan değişmesin.

**Bitme şartı (test):** (`tests/test_liquidity_cost.py`)
- Yarım makas tahmini Kyle-Obizhaeva kıyas hissesinde (σ %2, 40 milyon $/gün) 8,21 bps; 8 kat az hacim → 2 kat
- Kayma = max(piyasanın sabit kayması, tahmin), en çok 300 bps; büyük hissede eski değer; geçmiş 20 günden azsa sabit değer
- Geleceğe bakmaz: t gününden sonraki hacim değişince t ve öncesi aynı; hacim kur ile dolara çevrilir (Londra peni)
- `run_backtest` (kapanış ve açılış) ve `run_portfolio` günlük maliyet serisi alır; sabit seri eski sonucu bit bit verir
- `costs="liquidity"`: tek test, tarama, toplu test, portföy ve araştırmada çalışır; küçük hissede getiri düşer, büyük hissede "market" ile aynı; notta ortalama/en az/en çok bps; sonuçtaki `cost_bps` dönem ortalaması (sayı)

**Dokunulacak dosyalar:** `src/vela/engine/{market_rules.py,backtest.py,portfolio.py}`, `src/vela/web/{assumptions.py,app.py,sweep_api.py,batch_api.py,portfolio_api.py,portfolio_measure.py}`, `src/vela/research/evaluate.py`, `src/vela/web/static/{index.html,js/assumptions.js,js/strategy-batch.js,js/strategy-sweep.js,js/strategy-portfolio.js,i18n/en.json}`, `tests/test_liquidity_cost.py`

**Kapsam dışı:** Kendi emrinin fiyatı oynatması (emir büyüklüğü / hacim; Vela'da hesap büyüklüğü yok); varsayılanı değiştirmek; kağıt işlem ve ileri test.

## [x] G-340: Grafik ayarları: para birimi (TL / USD / EUR), grafik türü, renkler (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Soldaki "Grafik ayarları" düğmesi bir panel açsın: grafik TL, USD ya da EUR olarak (her mum kendi gününün kuruyla, bütün geçmiş) gösterilsin; grafik türü ve renkler değişsin; seçimler saklansın.

**Bitme şartı (test):** (`tests/test_grafik_para_birimi.py`, `tests/js/chart-settings.test.mjs`, `tests/tarayici/test_grafik_ayarlari.py`)
- `/api/candles?currency=USD`: her günlük mum o günün kur kapanışıyla; kur başlamadan önceki mumlar yok ve uyarıda yazar; eksik günde son bilinen kur, 4 günden eskiyse uyarı
- EUR, USD üzerinden; USD hisse TL'ye; Londra hissesi peni → sterlin → dolar; haftalık mum çevrilmiş günlüklerden; saatlik mum bir önceki günün kuruyla
- Geleceğe bakmaz: sonraki günlerin kuru değişince geçmiş mumlar aynı kalır; döviz kuru sembolü ve bilinmeyen para 400; parametresiz istek eskisi gibi
- Göstergeler çevrilmiş mumlardan; çizimler para birimine göre ayrı saklanır
- Heikin-Ashi önceki mumlardan; bozuk saklı ayar varsayılana döner; ekranda panel, para birimi, tür, renk, yeniden açılışta korunma, Varsayılana dön

**Dokunulacak dosyalar:** `src/vela/data/chart_currency.py`, `src/vela/web/app.py`, `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/{chart-settings.js,app.js,api.js,drawings.js,indicator-panel.js,state.js}`, testler.

**Kapsam dışı:** Strateji testinin para birimi (Test ayarlarındaki "yerel / USD" aynen), benchmark ve reel getiri (ayrı PR), fiyat alarmlarının çevrilmesi.

## [x] G-341: Strateji testinde TL / EUR ölçümü ve karşılaştırma seçimi (al-tut, endeks, mevduat faizi) (Yağız 11.12)

**Yapan:** Claude. Önce G-340 bitmeli.

**Hedef:** Test sonucu TL ve EUR olarak da ölçülsün (her gün o günün kuruyla); tek testte strateji al-tut yerine piyasanın endeksine ya da politika faizine karşı karşılaştırılabilsin. Reel getiri seçilen paranın enflasyonuyla.

**Bitme şartı (test):** (`tests/test_karsilastirma_olcutu.py`, `tests/tarayici/test_karsilastirma_secimi.py`)
- EUR ölçümü USD üzerinden (fiyat / USDTRY / EURUSD); USD hisse TL'de fiyat × USDTRY; TL hisse TL'de yerel ile aynı
- Karşılaştırma varsayılanı al-tut, varsayımlar sözlüğü değişmez (geçmiş kayıtları aynı); bilinmeyen değer 422
- "index": BIST 100 al-tut aynı maliyetle, ölçüm parasına çevrilmiş; strateji metrikleri değişmez; endeksin kendisinde al-tut kalır ve not
- "cash": politika faizinin bileşik getirisi; faiz verisi yoksa al-tut ve not
- Ekranda Test varsayımlarında para birimi TL/EUR ve Karşılaştırma; kartlar endeksin adıyla; seçim saklanır

**Dokunulacak dosyalar:** `src/vela/web/{assumptions.py,benchmarks.py,app.py,batch_api.py,portfolio_api.py,portfolio_measure.py}`, `src/vela/data/cash.py`, `src/vela/web/static/{index.html,i18n/en.json}`, `src/vela/web/static/js/{assumptions.js,strategy.js}`, testler.

**Kapsam dışı:** Toplu test, tarama ve karmada endeks/faiz karşılaştırması (al-tut kalır); kur riskinden korunma; mevduat stopajı.

## [x] G-360: Finansallar sekmesi hızlı açılsın (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Finansallar sekmesi BIST hissesinde 1 dakikaya varan beklemeden kurtulsun. 11.12 ölçüm (Yağız'ın bilgisayarı): Yahoo tabloları ~2 sn; İş Yatırım isteği ~10,5 sn ya da 40 sn'de cevapsız; BIST'te 7 istek sırayla (~70 sn), çeyreklik düğmesinde bir kez daha.

**Bitme şartı (test):** (`tests/test_fundamentals.py`, `tests/test_web_api.py`)
- İş Yatırım istekleri aynı anda gider: istek başı 0,3 sn bekleyen sahte kaynakla 7 istek 1 sn'den kısa sürer; banka biçiminde doğru grup
- Bir indirme yıllık ve çeyreklik kaydını birlikte yazar (çeyreklik için ikinci indirme yok); aynı şirket aynı anda bir kez indirilir
- Süresi geçmiş kayıt beklemeden `stale` ile döner, yenisi arka planda yazılır
- İş Yatırım zaman aşımında (20 sn) Yahoo'ya geçilir ve 10 dk boyunca denenmez; Yahoo'dan gelen BIST kaydı 1 gün saklanır

**Dokunulacak dosyalar:** `src/vela/data/fundamentals.py`, `src/vela/web/app.py`, `src/vela/web/static/js/financials-view.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Endeks/sektör/şirket tarayıcısı (ayrı thread), nokta-zamanlı veri (`fundamentals_pit.py`) kendi akışı.

## [x] G-380: Sektör gezgini: ülke → endeks/sektör → şirket (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Piyasa bakışı altında bir ülke seçilip endeksleri (alt endeksleriyle) ve sektörleri görülsün; sektör seçilince şirketler listelensin, satırdan grafik açılsın.

**Bitme şartı (test):** (`tests/test_gezgin.py`, `tests/tarayici/test_sektor_gezgini.py`)
- Beş ülke (Türkiye, ABD, Almanya, İngiltere, Japonya); ABD = NASDAQ + NYSE; her hisse tek ülkede
- Endeks üye sayısı ve alt endeks bağı (BIST 30 → BIST 100); üye listesi olmayan ülke endeksi (S&P 500, Dow, Russell) sadece grafik; sektör endeksi (XBANK) sektörün yanında; bilinmeyen yeni endeks etiketi de görünür
- Endeks seçilince sektörler o endeksin şirketleriyle sayılır; sektör seçilince şirketler; arama; seçim saklanır; satır ve "Grafik" düğmesi grafiği açar

**Dokunulacak dosyalar:** `src/vela/data/explorer.py`, `src/vela/web/app.py`, `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/{explorer.js,api.js,app.js,pages.js}`, testler.

**Kapsam dışı:** Sektör getirileri / ısı haritası, yeni sembol ya da endeks eklemek.

## [x] G-370: Nedensellik derin arama altyapısı: geniş aday havuzu, büyük hareket, ayrı şans düzeltmesi (Yağız 11.12)

**Yapan:** Claude. Üç parçalı işin ilki (G-371 sade zincir, G-372 derin arama ekranı).

**Hedef:** Arama sektörlerin dışına (endeks, emtia, döviz, tahvil, faiz, enflasyon, makro) ve 5 adıma kadar çıkabilsin, "büyük hareket" sonucunu ölçebilsin; binlerce aday taransa da elle yazılan zincirlerin hükmü bozulmasın ve şansla bulunan zincir desteklenmesin.

**Bitme şartı (test):** (`tests/test_causal_deep.py`)
- Büyük hareket (`tail`): sonuç serinin kendi geçmişinin en uç diliminde; eşik olay gününden sonraki veriyi okumaz; değişmeyen gün büyük hareket sayılmaz; zincir tarifinde taşınır
- `search.pool`: sektör + endeks + emtia + dış seriler (makro dahil), hisse ve takvim olayı yok
- `search.search(candidates, keep, family, conditional)`: `keep` işi sınırlar; koşullu taramada gerçek iki adımlı zincir ilk sırada, yol olay bitince durur, araya şansla giren halka desteklenmez
- Adlı aile ana aileyi etkilemez (ve tersi); doğrulama p'si ailenin bütün finalistleriyle birlikte düzeltilir; sonradan gelen finalistler eski hükmü düşürür
- Nadir yolda p normal yaklaşımı yerine tam binom

**Dokunulacak dosyalar:** `src/vela/causal/{step.py,chain.py,search.py,trials.py,propose.py}`, `tests/test_causal_deep.py`

**Kapsam dışı:** Arayüz ve API (G-371, G-372); hisse düzeyinde arama; oynaklık kümelenmesini yön bilgisinden ayırmak (G-372'de sonuçta etiket olarak).

## [x] G-371: Sade zincir: neden (ve istenirse hedef) seçilir, gerisini motor ve Gemini seçer (Yağız 11.12)

**Yapan:** Claude. Önce G-370 bitmeli.

**Hedef:** Zincir sekmesinde kullanıcı sadece nedeni (istersen hedefi) seçsin; yön, gecikme ve ara adımları motor bulma döneminde seçsin, Gemini mekanizması olan ara adımları önerip aday sayısını azaltsın. Eski ayrıntılı ayarlar "Gelişmiş" altında kalsın.

**Bitme şartı (test):**
- `POST /api/causal/auto` {cause, target?, gemini?}: en çok 5 zincir döner; hedef verilirse her zincir hedefte biter; taranan her aday ailede sayılır
- Gemini açıkken model sadece seri listesini görür (sonuç görmez), önerdiği seriler dışında aday taranmaz; model hata verirse bütün havuzla devam eder ve notta yazar
- Ekranda tek düğme; "Gelişmiş" kapalıyken adım satırları görünmez; yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/causal/{search.py,propose.py}`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,js/causal.js,css/app.css,i18n/en.json}`, testler.

**Kapsam dışı:** Arka plan işi ve ilerleme göstergesi (G-372).

## [x] G-372: Derin arama: 5 adıma kadar, büyük hareketler, arka planda (Yağız 11.12)

**Yapan:** Claude. Önce G-371 bitmeli.

**Hedef:** Bir nedenden başlayıp hem en güçlü ilişkileri hem nadir ve büyük hareketleri (Yağız'ın seçimi: ikisi birden) arayan, arka planda çalışan ve ilerlemesini gösteren derin arama; sonuçlar "aday" etiketiyle, ileri teste eklenebilir.

**Bitme şartı (test):**
- `POST /api/causal/deep` işi başlatır, `GET` ilerlemeyi (taranan aday, geçen süre) ve bitince sonucu verir; aynı anda tek iş
- Her arama iki geçiş (her hareket, büyük hareket), aile "derin"; sonuçta taranan aday sayısı, finalist sayısı ve hüküm sayıları
- Büyük hareket adımında karşı yön de aynı ölçüde arttıysa "oynaklık (yön bilgisi değil)" etiketi
- Ekranda ilerleme, sonuç tablosu, "İleri teste ekle"; yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/causal/{search.py,deep.py}`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,js/causal.js,css/app.css,i18n/en.json}`, testler.

**Kapsam dışı:** Hisse düzeyinde derin arama; birden çok nedeni sırayla tarayan toplu iş.

## [x] G-390: Faktör testi: listeyi finansal orana göre sırala, en iyi / en kötü N hisse (Yağız 11.12)

**Yapan:** Claude. Önce G-284, G-285 bitmeli.

**Hedef:** Bir listenin (endeks) hisseleri her ay/çeyrek/yıl başında o gün bilinen bir finansal orana (F/K, PD/DD, ROE …) göre sıralansın; en iyi ve en kötü N hisse eşit ağırlıkla tutulup listenin eşit ağırlıklısı ve piyasa endeksiyle karşılaştırılsın.

**Bitme şartı (test):** (`tests/test_factor.py`, `tests/test_factor_api.py`, `tests/tarayici/test_faktor_testi.py`)
- Dengeleme günü dönemin ilk işlem günü; sadece o gün üye ve oranı olan hisseler sıralanır; eşitlikte sembol adı
- Pozisyonlar iki dengeleme arasında kendi fiyatıyla büyür; maliyet sadece dengelemedeki alım-satımdan (sembol başına ve günlük maliyet dahil)
- Oran açıklanmadan test başlamaz (BIST yasal süre); endeks listesinde eski üye sadece üye olduğu günlerde seçilir; üyelik geçmişi yoksa uyarı
- "Düşük olan iyi" seçimi sıralamayı çevirir; USD ölçümü sıralamayı değiştirmez; yetersiz veri, bilinmeyen oran ve liste 400
- Dönemlerin kaçında en iyi N eşit ağırlıklıyı geçti ve yazı-tura olasılığı; ekranda Diğer → Faktör testi, İngilizcede Türkçe metin kalmaz

**Dokunulacak dosyalar:** `src/vela/engine/{factor.py,portfolio.py}`, `src/vela/web/{factor_api.py,app.py}`, `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/{strategy-factor.js,strategy.js,api.js}`, `tests/tarayici/sunucu.py`, testler.

**Kapsam dışı:** Uzun-kısa portföy, birden çok oranın birleşimi (bileşik skor), sektöre göre nötrleme, Piotroski/Altman ve ek oranlar (ayrı thread; `RATIOS`'a eklenince listede kendiliğinden görünür).

## [x] G-395: Strateji testinde tarih aralığını kullanıcı seçer; varsayılan dönemler ayarın altında yazar (Yağız 11.12)

**Yapan:** Claude.

**Hedef:** Test ayarlarında başlangıç ve bitiş tarihi seçilsin; altında seçili sembolün varsayılan geliştirme ve final (ayrılmış) dönemleri ve aşırı uyum uyarısı yazsın. Boş bırakılınca eski davranış.

**Bitme şartı (test):** (`tests/test_test_araligi.py`, `tests/tarayici/test_strateji_paneli.py`)
- Tarih verilmezse sonuç eskisiyle aynı; verilirse sonuç tam o günler arasında
- Geliştirmede bitiş sınırdan sonraysa sınırın öncesine, finalde başlangıç sınırdan önceyse sınıra kırpılır ve not yazılır (final sınırı G-045 değişmez)
- Ters aralık ve verisiz aralık 400; `GET /api/strategy/periods` sembolün iki dönemini verir, bilinmeyen sembol 404
- Ekranda not sembolün tarihleriyle görünür, menü ekrana sığar, "Tarihleri temizle" alanları boşaltır; yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/web/app.py`, `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/{strategy.js,api.js}`, testler.

- Yağız 11.12 (kart): "Final başlangıcı" alanı final sınırını taşır; varsayılandan sonraya alınınca sonuçta aşırı uyum uyarısı, geçmiş kaydında "final sınırı"; uyarı alanın hemen altında

**Kapsam dışı:** Toplu test, tarama, karşılaştırma ve portföy sekmelerinde tarih aralığı.

## [x] G-397: Nedensellik: veri tablosu yokken Neden/Hedef listelerinin neden boş olduğu açıkça yazsın (Yağız 12.12)

**Yapan:** Claude.

**Hedef:** Tablo hazırlanmamışken boş ve seçilemeyen listeler yerine büyük bir kutu sebebi (tablo yok; listeler haberden değil seriden gelir) ve "Veriyi hazırla" düğmesini, hazırlanırken ilerlemeyi göstersin.

**Bitme şartı (test):** (`tests/tarayici/test_nedensellik.py`)
- Tablo yokken `#nd-hazir-degil` görünür, "Neden ve Hedef" ve "haber" yazar; Neden, Hedef ve derin arama listeleri kapalı
- Büyük düğme hazırlamayı bir kez başlatır, ilerleme (300/1196) kutuda görünür; tablo bitince kutu kaybolur, listeler dolar ve açılır
- Liste isteği hata verirse durum satırında yazar (sessiz kalmaz); yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,css/app.css,i18n/en.json}`, `src/vela/web/static/js/causal.js`, testler.

**Kapsam dışı:** Tablonun otomatik hazırlanması, indirme aşamasında sembol sembol ilerleme.

## [x] G-398: Nedensellik: "En iyi zinciri bul" sonuçsuz bitince bunu açıkça söylesin (Yağız 12.12)

**Yapan:** Claude.

**Hedef:** Zincir çıkmayınca küçük gri not yerine açık kart (bulunamadı, taranan aday, olası sebep, ne denenir) ve hedef seçiliyse tek tuşla hedefsiz arama; iş bitince durum satırı "Bitti" yazsın.

**Bitme şartı (test):** (`tests/tarayici/test_nedensellik.py`)
- Boş sonuçta `.nd-bos` kartı "Zincir bulunamadı", taranan aday sayısı, yön ve Derin arama önerisini yazar; durum satırı "Bitti"
- "Hedefsiz yeniden ara" hedefi boşaltıp aramayı bir kez daha yapar; hedef yokken düğme çıkmaz; yeni metinler `en.json`'da

**Dokunulacak dosyalar:** `src/vela/web/static/{css/app.css,i18n/en.json}`, `src/vela/web/static/js/causal.js`, testler.

**Kapsam dışı:** Arama motorunun kendisi (eşikler, aday havuzu).

## [x] G-440: Temizlik turu 3: tekrar eden yardımcılar tek yere, ölü stil, açılışta çift fiyat isteği (Yağız 12.12)
- **Neden:** Yağız "programı optimize et ve gereksiz kısımları temizle" dedi. Ölçüm: sık kullanılan yollar zaten hızlı
  (25 yıllık veride grafik 13 ms, strateji testi 193 ms, sayfa açılışı 0,8 sn); kullanılmayan uç nokta, modül, HTML kimliği yok.
  Kalan gereksizlik kopyalanmış küçük yardımcılardı.
- **Yapılan:** 17 sayfadaki 18 aynı durum satırı fonksiyonu, 5 sayfadaki tablo mesaj satırı ve 2 formdaki alan gösterme fonksiyonu
  `static/js/dom.js`'e; `_metrics` (portföy + faktör) `web/portfolio_measure.summary_metrics`'e; `masaustu.bundle_dir`
  yerine `version.bundle_root`. Walk-forward'ın eski pencere listesi stili silindi. İzleme listesi açılışta ilk 10
  sembolün fiyatını iki kez soruyordu; cevabı beklenen sembol yeniden sorulmaz.
- **Dokunulacak dosyalar:** `static/js/*.js` (nedensellik hariç), `static/css/app.css`, `web/factor_api.py`,
  `web/portfolio_api.py`, `web/portfolio_measure.py`, `web/masaustu.py`, `web/version.py`, yeni testler.
- **Kapsam dışı:** `causal/*` ve `causal.js` (olay tabanlı nedensellik çalışması sürüyor), exe adı ve derleme (G-414), `tests/` altındaki mevcut testler.
- **Bitme şartı:** `tests/test_tekrar_kod.py` (aynı gövdeli Python/JS fonksiyonu yok), `tests/test_olu_css.py` (kullanılmayan
  stil sınıfı yok), `tests/tarayici/test_fiyat_istekleri.py` (açılışta her sembolün fiyatı bir kez sorulur).

## [x] G-420: Olay kütüphanesi: hizalı tablodan geçmiş olay listesi (Yağız 12.12)

**Yapan:** Claude.

**Hedef:** Faiz kararları, makro açıklamalar, takvim olayları ve sürücü serilerin sert hareketleri tek olay listesinde, tür koduyla ve tür başına geçmiş örnek sayısıyla okunabilsin.

**Bitme şartı (test):** (`tests/test_causal_events.py`)
- Faiz artırım/indirim değişim gününde, "sabit" karar günü olup o gün ve ertesi iş günü değişmeyince çıkar
- Makro olay yayın gününde, önceki yayımlanan değere göre yönle çıkar; `reel:` serileri olay sayılmaz
- Takvim bayrakları `takvim:<kod>` olur; sert hareket sadece sabit sürücü listesinde ve eşik sadece geçmişten
- Geleceğe bakmama: tablonun ilk N satırından çıkan liste, tam listenin o güne kadarki kısmıyla aynı
- Özet tür başına n, ilk/son tarih ve n ≥ 30 işaretini verir; `recent` son günleri yeniden eskiye verir
- `GET /api/causal/events`: tablo yokken 409, varken türler + son olaylar; geçersiz gün sayısı 400

**Dokunulacak dosyalar:** `src/vela/causal/events.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/i18n/en.json`, `tests/test_causal_events.py`.

**Kapsam dışı:** Arayüz, başlık sınıflaması, olay → hisse ölçümü, yeni veri kaynağı (BoE/BoJ faizi, GDELT).

**Örnek girdi → çıktı:** `events.library(panel)` → `date, type="faiz_artis:TRY", group="faiz", size=2.0, title="Politika faizi – Türkiye: artırım"`

## [x] G-421: Güncel durum: haberleri Gemini'nin Google aramasıyla bul, olay türüne çevir (Yağız 12.12)

**Yapan:** Claude. İlk taslak "arşivdeki başlıkları sınıfla" idi; ölçüm planı değiştirdi: 406 başlığın ~35'i faiz kararıyla ilgili, sadece 2'si kararın yönünü söylüyor. Yağız'ın seçimi (12.12 kart): Gemini + Google arama (ücretli anahtar).

**Hedef:** Bir hedef (hisse, endeks) için son günlerin haberleri Gemini'nin Google aramasıyla bulunup G-420'deki sabit tür listesine çevrilsin; her satır "YZ çıkarımı" olarak işaretli, kaynak bağlantılı ve türün geçmiş örnek sayısıyla dönsün; ölçülen (yapılandırılmış) güncel olaylar ayrı listede olsun.

**Bitme şartı (test):** (`tests/test_causal_situation.py`, `tests/test_research_gemini.py`)
- `events.catalog()`: kütüphanedeki her tür aynı kod ve başlıkla; ayrıca şirket, jeopolitik ve GBP/JPY faiz türleri
- Model sadece listedeki kodları ya da `diger`i döndürebilir; başka kod, gelecek ya da pencere dışı tarih, özetsiz satır reddedilir; en çok 8 satır; fazla alan (metin) atılır
- Arama bağlantı döndürmediyse hiçbir satır gösterilmez ("kaynaksız"); model ölçüm sonucu görmez
- Aynı hedef aynı gün bir kez aranır (önbellek), "yenile" yeniden arar; ertesi gün önbellek geçmez
- Aylık arama sayacı yapılan arama sayısı kadar artar; %80'de uyarı; sınır dolunca arama yapılmaz, ölçülen olaylar yine döner; hata veren arama sayılmaz; sınır dosyada saklanır, varsayılan `VELA_ARAMA_LIMIT` ya da 1000
- Gemini isteği: `google_search` aracı, sadece ücretli anahtar; ücretli anahtar yoksa açık hata; şema araçla reddedilirse düz istemle tekrar; sıradan isteklerde araç gönderilmez
- `POST /api/causal/situation`, `GET/POST /api/causal/situation/budget`

**Dokunulacak dosyalar:** `src/vela/causal/{events,situation}.py`, `src/vela/research/gemini.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Arayüz ve Ayarlar'daki sınır kutusu (G-424), olay → hedef ölçümü (G-422), zamanlanmış otomatik arama (yok; her arama kullanıcı isteğiyle).

## [x] G-422: Benzer olay ve benzer durum motoru (Yağız 12.12)

**Yapan:** Claude.

**Hedef:** "E türü olay olunca X ne yaptı" olaydan önceki kapanıştan 1, 5 ve 20 işlem günü sonrasına taban oranla, şans düzeltmesiyle ve n uyarısıyla ölçülsün; bugünkü duruma en çok benzeyen geçmiş günler bulunup sonrası gösterilsin ve bu yöntemin geçmişteki isabeti raporlansın.

**Bitme şartı (test):** (`tests/test_causal_analog.py`)
- Pencere olaydan önceki kapanışta başlar (elle hesap); çakışan pencereler seyreltilir; üç pencere tek ailede (p × 3)
- Gömülü +%3 / −%3 tepki "yukari" / "asagi" bulunur; n < 30 "yetersiz"; etkisiz seride 20 denemede en çok 2 yanlış alarm
- Ortanca getiri raporlanır (düzeltilmiş eski fiyatların uç getirisi sonucu bozmaz); katalogda olup geçmişi olmayan tür boş sonuç, bilinmeyen tür ya da hedef hata
- Benzer gün: komşular arası ≥ 20 iş günü, son 20 gün komşu olamaz, komşu hedefin işlem günü ve sonucu bilinen gündür; gömülü rejim etkisi bulunur; tablonun sonraki satırları sonucu değiştirmez
- Yöntem kontrolü: geçmiş tarihlerde o güne kadarki veriyle yön tahmini, isabet oranı "hep çoğunluk yönü"ne karşı; gürültüde "kanıt yok"; kısa geçmiş hata değil "yetersiz"
- `POST /api/causal/effect`, `POST /api/causal/analog`

**Dokunulacak dosyalar:** `src/vela/causal/analog.py` (yeni), `src/vela/web/causal_api.py`, testler.

**Kapsam dışı:** Arayüz (G-424), deneme kaydı ve hisse görünümü (G-423), ileri test (G-425).

## [x] G-423: Hisse görünümü: bir hisseyi etkileyen her şey tek listede

**Hedef:** Seçilen hisse için doğrudan etkiler (G-422) ve zincirler (deneme kaydında hedefi bu hisse olanlar) tek listede; belirginler önce, etki büyüklüğüne göre.

**Bitme şartı (test):**
- Doğrudan satır: olay türü, yön, olasılık, taban oran, n, hüküm, kalıcılık (`lasts`), "doğrudan" etiketi; zincir satırı: yol, bugünkü hüküm, "zincir" etiketi
- Bütün tür × pencere satırları tek şans düzeltmesi ailesinde (Benjamini-Hochberg); görünüm deneme kaydına hedef + gün başına bir kez, ayrı aileyle ("olay") yazılır, ana aileyi büyütmez
- 30'dan az örneği olan tür ölçülmez, "yetersiz" listesinde durur; hedefin kendi sert hareketi neden sayılmaz
- Görünüm yeni zincir aramaz; belirgin piyasa sürücülerini zincir nedeni olarak önerir (`suggested_causes`)

**Dokunulacak dosyalar:** `src/vela/causal/stock_view.py` (yeni), `src/vela/web/causal_api.py`, testler.

**Kapsam dışı:** Arayüz (G-424). Önce G-422 bitmeli.

## [x] G-424: Tek soru kutusu ve sade arayüz

**Hedef:** Nedensellik sayfası tek kutuyla açılsın: "TCMB faiz artırırsa THYAO ne olur?", "THYAO'yu ne etkiler?" ya da "Şu anki durum GARAN'ı nasıl etkiler?"; tarih, gecikme, zincir seçmek gerekmesin; eski sekmeler "Gelişmiş" altında.

**Bitme şartı (test):**
- Soru → kip (olay / hisse / durum) + hedef + olay türleri. Gemini sadece sınıflar (JSON şeması, katalog kodları dışına çıkamaz); cevap vermezse kural tabanlı çözüm kullanılır ve söylenir. Ekrandaki her sayı motorun ölçümüdür, model cevap metni yazmaz
- Olay kipi: en çok 3 olay türü hedefe karşı ölçülür; geçmişi olmayan ya da 30'dan az örnekli tür ölçülmez, öyle etiketlenir; ölçülen soru deneme kaydına yazılır
- Durum kipi: son 14 günün ölçülen olayları ve (kutu işaretliyse) `situation.run` ile haberden çıkarılanlar, hedefteki geçmiş etkileriyle; YZ çıkarımı satırlar işaretli ve kaynak bağlantılı; benzer günler yöntemi kendi geçmiş sınamasıyla birlikte gösterilir
- Haber araması varsayılan kapalı (ücretli); anahtar yoksa cevap yine gelir, hata cevabın içinde yazar
- Ayarlar'da aylık arama sınırı kutusu ve kullanılan/kalan sayacı; sınıra yaklaşınca uyarı (`/api/causal/situation/budget`)
- Yeni metinler `en.json`'da; tarayıcı testleri

**Dokunulacak dosyalar:** `src/vela/causal/ask.py` (yeni), `src/vela/web/static/**`, `src/vela/web/static/js/api.js`, `src/vela/web/app.py`, `src/vela/web/causal_api.py`, testler.

**Kapsam dışı:** Yeni ölçüm yöntemi. Cevabı Gemini'nin sade dille anlatması (sayı denetimiyle) ayrı görev olabilir.

## [x] G-425: Olay cevaplarını ileri teste otomatik yaz

**Hedef:** Belirgin çıkan her olay → hedef cevabı ileri test kaydına girsin; tahminlerin tutma durumu karnede ve Kayıt bölümünde görünsün.

**Bitme şartı (test):**
- Soru kutusunun belirgin (yukarı / aşağı) cevapları kendiliğinden `olay-ileri.jsonl`'a yazılır (olay kipi, hisse görünümü, güncel durum); "fark yok" ve "yetersiz" yazılmaz
- Başlangıç cevabın verildiği günün ertesi iş günüdür; aynı olay + hedef + pencere ikinci kez yazılmaz (ilk başlangıç kalır)
- Ölçümde sadece başlangıçtan sonraki olaylar sayılır; penceresi kapanmamış olay sayılmaz (`pending`), üst üste binen pencereler seyreltilir
- Durum: `tutuyor` (iddia yönünde tek yönlü tam binom p < 0,05, kayıt anındaki taban orana karşı), `tutmuyor` (en az 30 yeni olay ve fark belirgin değil), `bekliyor` (diğer); ölçülemeyen kayıt `hata`
- Karne `events` altında olay tahminlerini ayrı sayar (zincir kaynaklarına karışmaz); `GET /api/causal/event-forward` satırları verir
- Kayıt bölümünde "Olay tahminleri (ileri test)" tablosu, soru cevabında "izleniyor" notu; yeni metinler `en.json`'da; tarayıcı testleri

**Dokunulacak dosyalar:** `src/vela/causal/forward.py`, `src/vela/causal/scorecard.py`, `src/vela/causal/ask.py`, `src/vela/causal/step.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py`, `src/vela/web/static/**`, `src/vela/web/static/js/api.js`, testler.

**Kapsam dışı:** Yeni arayüz sayfası (mevcut Kayıt bölümüne tablo eklenir). Önce G-424 bitmeli.

## [x] G-426: Geçmiş olay kaynakları 1: BoE ve BoJ faiz geçmişi (Yağız'ın seçimi 12.12)

**Hedef:** Olay kütüphanesine BoE ve BoJ politika faizi geçmişi girsin: `faiz_artis|indirim|sabit:GBP|JPY` türleri ölçülebilsin.

**Bitme şartı (test):**
- `veri/faiz/GBP.csv`, `JPY.csv` BIS `WS_CBPOL` (`D.GB`, `D.JP`) serisinden; `rates_fetch` bunları da günceller (geçmiş 1999'dan istenir)
- Hizalı tabloda `faiz:GBP`, `faiz:JPY` sütunları; seçilebilen dış seri listesi (`external.available`) değişmez
- Olay kütüphanesi BoE / BoJ karar günleriyle (`olay:boe_faiz`, `olay:boj_faiz`) artırım, indirim ve sabit türlerini çıkarır; katalogda her tür bir kez
- LSE ve Tokyo serilerinde yerel faiz "ilgili neden" sayılır (`sharp.RELEVANT`)
- Ağ testlerde kullanılmaz (sahte kaynak)

**Dokunulacak dosyalar:** `veri/faiz/**`, `src/vela/data/rates_fetch.py`, `src/vela/data/external.py`, `src/vela/data/panel.py`, `src/vela/causal/events.py`, `src/vela/causal/sharp.py`, `.github/workflows/makro-veri.yml`, testler.

**Kapsam dışı:** BoE/BoJ faizinin grafik göstergesi olması; jeopolitik olaylar (G-427). Önce G-420 bitmeli.

## [x] G-427: Geçmiş olay kaynakları 2: jeopolitik risk endeksi (GPR) ile jeopolitik olay geçmişi (Yağız'ın seçimi 12.12)

**Hedef:** `jeopolitik:*` türlerinin geçmişi olsun: jeopolitik risk sıçraması günleri (toplam, eylem, tehdit ayrımıyla) olay kütüphanesine girsin.

**Bitme şartı (test):**
- `veri/jeopolitik/gpr.csv` Caldara-Iacoviello günlük GPR dosyasından kurulur (`python -m vela.data.gpr`; bağlantı sayfadan bulunur, bozuk ya da eski kaynak dosyayı yazmaz); kaynak ve atıf `veri/jeopolitik/README.md`'de
- Hizalı tabloda `jeopolitik:gpr`, `jeopolitik:gpr_eylem`, `jeopolitik:gpr_tehdit`: değer olayın olduğu iş gününe yazılır (gazete günü − 1) ve hafta gününe göre düzeltilir; düzeltme sadece geçmişe bakar. "O gün bilinen değer" değildir: seçilebilen sütun listesine girmez
- Olay günü = sütunun kendi son bir yılının en uç %2'lik günlük sıçraması (eşik sadece geçmişten): `jeopolitik:risk`, `jeopolitik:catisma` (eylem endeksi), `jeopolitik:tehdit`
- Gerçek dosyada bilinen şoklar (11 Eylül 2001, 7 Temmuz 2005, 3 Ocak 2020, 24 Şubat 2022, 13 Haziran 2025) kendi gününde olaydır ve hiçbir hafta günü olayların %40'ını taşımaz
- Cevapta bu türlerin geçmişinin vekil ölçü olduğu yazılır (olay kartı ve hisse görünümü; İngilizcesi de)
- Veri klasörü kurulu programla birlikte gelir (`exe_olustur.py`, `masaustu.py`)
- Ağ testlerde kullanılmaz (sahte kaynak)

**Dokunulacak dosyalar:** `veri/jeopolitik/**` (yeni), `src/vela/data/gpr.py` (yeni), `src/vela/data/download.py`, `src/vela/data/panel.py`, `src/vela/causal/events.py`, `src/vela/causal/ask.py`, `src/vela/causal/stock_view.py`, `src/vela/web/masaustu.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, `araclar/exe_olustur.py`, `.github/workflows/makro-veri.yml`, testler.

**Kapsam dışı:** Makale metni; GDELT (G-428). Önce G-426 bitmeli.

## [x] G-428: Geçmiş olay kaynakları 3: GDELT ile çatışma ve yaptırım olay günleri (Yağız'ın seçimi 12.12: GPR'den sonra)

**Hedef:** `jeopolitik:catisma` ve `jeopolitik:yaptirim` türlerinin geçmişi haber yoğunluğu yerine olay kayıtlarından gelsin (ülke ayrımıyla).

**Bitme şartı (test):**
- GDELT olay kayıtları günlük sayıya indirgenir (tür × ülke grubu); ham kayıt depoya girmez, sadece günlük özet dosyası
- Olay günü = günlük sayının kendi son bir yılının uç dilimi (eşik sadece geçmişten); kaynak ve atıf yazılır
- GPR'den gelen `jeopolitik:catisma` ile aynı günlerin örtüşme oranı raporlanır
- Ağ testlerde kullanılmaz (kayıtlı örnek dosya)

**Dokunulacak dosyalar:** `veri/jeopolitik/**`, `src/vela/data/gdelt.py` (yeni), `src/vela/data/panel.py`, `src/vela/causal/events.py`, `src/vela/causal/propose.py` (neden listesinde okunur ad, adım olamaz), `src/vela/web/static/i18n/en.json`, `de.json`, `.github/workflows/gdelt-veri.yml` (yeni), testler.

**Kapsam dışı:** Makale metni; GDELT'in ton / duygu ölçüleri. Önce Yağız'a indirme yolu sorulur (olay dosyaları 2013'ten beri onlarca GB; BigQuery onun Google hesabını ister). Önce G-427 bitmeli.

## [x] G-430: Testler: GitHub'da daha çok makine, testler arası sızıntı, seyrek sembol kontrolü (Yağız isteği 12.12)

**Hedef:** Testler daha kısa sürsün ve ara sıra düşen tarayıcı testleri düşmesin; gerçek kapsam azalmasın.

**Bitme şartı (test):**
- `VELA_TEST_PARCASI="i/n"` her testi tam bir parçaya koyar (`tests/test_test_parcalari.py`)
- Tarayıcı testinin sayfası kapanınca sunucudaki istekler bitmeden sonraki test başlamaz (risk paneli testi yük altında 40/40)
- Bütün testler geçer

**Dokunulacak dosyalar:** `tests/conftest.py`, `tests/helpers.py`, `tests/tarayici/conftest.py`, `tests/tarayici/sunucu.py`, `.github/workflows/test.yml`, `.github/workflows/sembol-kontrol.yml`, `.claude/skills/vela-calisma/SKILL.md`, iki yinelenen test.

**Kapsam dışı:** `src/**` (program kodu), kabul testleri, istatistik testlerinin deneme sayıları.

## [x] G-431: Tema uyumu, Strateji fikirleri kaydırma, rehberde ileri test kartı (Yağız 12.12)

**Hedef:** İki temada (koyu/açık) okunmayan yerler düzelsin; Strateji fikirlerinde uzun aday listesi son satıra kadar kaysın; ilk açılış rehberi ileri testin nasıl çalıştığını anlatsın.

**Bitme şartı (test):**
- İki temada tarama ısı haritası ve Finansallar çubuk grafiklerinde yazı/zemin karşıtlığı ≥ 3 (`test_tema_uyumu.py`)
- Grafik ayarlarındaki boş renk kutuları temanın rengini gösterir
- 20 denemelik araştırmada aday kolonu kayar, son satıra inilir; sağdaki grafik 150 px kalır (`test_arastirma.py`)
- Rehberde "İleri test nasıl çalışır?" kartı: üç kaynak, 63 iş günü, hükümler (TR + EN)

**Dokunulacak dosyalar:** `static/css/app.css`, `static/js/{chart-settings,guide,research}.js`, `static/i18n/en.json`, tarayıcı testleri.

**Kapsam dışı:** Çizim araçlarının kayıtlı renkleri (kullanıcının seçimi).

## [x] G-470: Bulunan haberler kalıcı kayda geçsin, 24 saat içinde yeniden aranmasın, arama zamanı görünsün (Yağız isteği 12.12)

**Hedef:** Haber aramasının bulduğu sonuç tarihle kayda geçsin: aynı hedef yeniden sorulunca arama ve token harcanmasın; cevabın ne kadar güncel olduğu görünsün.

**Bitme şartı (test):**
- Aynı hedef 24 saat içinde yeniden sorulunca arama yapılmaz (takvim günü değişse de); cevap aramanın zamanını taşır (`searched_at`). 24 saat dolunca ya da `refresh` ile yeniden aranır
- Yapılan her arama `haber-kayit.jsonl`'a eklenir (silinmez): aramanın zamanı, hedef, sorgular, kaynaklar; haber başına tür, başlık, tek cümlelik özet, haberin tarihi, kaynak adı. Haber metni saklanmaz. Hata veren ya da sınıra takılan arama yazılmaz
- `GET /api/causal/news-log`: tekilleştirilmiş haberler (ilk bulunma zamanı, kaç aramada bulunduğu), en yeni üstte
- Soru kutusu: cevapta "Arama zamanı" (yerel saat); kayıttan dönen cevapta "Yeniden ara" düğmesi (`/api/causal/ask` `refresh`); haber satırında özet görünür
- Kayıt bölümünde "Haber kaydı" tablosu; yeni metinlerin İngilizcesi
- Önceki sürümün önbellek dosyası o gün için okunmaya devam eder

**Dokunulacak dosyalar:** `src/vela/causal/situation.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py` (sahte arama parametresi), `src/vela/web/static/js/api.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, testler (`tests/tarayici/sunucu.py` dahil).

**Kapsam dışı:** Kayıttaki haberlerin olay kütüphanesine geçmiş olarak girmesi (önce yeterince kayıt birikmeli); soru sınıflamasının (ücretsiz anahtar) önbelleği; haber metni.

## [x] G-471: Olaydan sonra hareketin büyüklüğü de ölçülsün (Yağız seçimi 12.12)

**Hedef:** Olay tabanlı ölçüm yön yanında "olaydan sonra büyük hareket olasılığı"nı da versin: yönü değiştirmeyen ama hedefi oynatan olay (jeopolitik gerilim, faiz kararı, kur şoku) görünür olsun.

**Bitme şartı (test):**
- `analog.big_moves`: pencere hareketinin mutlak değeri, hedefin kendi son bir yılında bitmiş pencerelerinin en büyük %10'u içindeyse "büyük"; eşik geleceği okumaz (tablonun başı tek başına aynı sonucu verir), taban oran yaklaşık %10
- `analog.event_effect` cevabında `magnitude`: pencere başına büyük hareket sıklığı, taban oran, mutlak hareket ortancaları, p, hüküm ("buyuk" / "kucuk" / "fark yok" / "yetersiz"). Rastgele yönde şok "buyuk" bulunur ama yön "fark yok" kalır; oynak dönemde kümelenen olaylar yanlış alarm vermez; az örnek "yetersiz"
- Hisse görünümü: her türde `size` (hüküm, en güçlü pencere, kalıcılık); yön ve büyüklük satırları tek ailede düzeltilir; ilgisiz olaylarda yanlış alarm sınırı korunur
- Soru cevabı: olay kartında büyüklük hükmü ve cümlesi; güncel durum satırında büyüklük; "büyük hareket" tanımı ve oynaklık kümelenmesi uyarısı cevapta yazılı
- İleri test: belirgin büyüklük cevabı ayrı tahmin olarak yazılır (`measure` = "buyukluk"), yeni olaylarda büyük hareket sayılarak sınanır; eski kayıtlar yön sayılır
- Ekran: olay kartı, hisse görünümünde ayrı tablo, Kayıt tablosunda tahmin metni; yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/causal/analog.py`, `src/vela/causal/stock_view.py`, `src/vela/causal/ask.py`, `src/vela/causal/forward.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Olay gününü dışarıda bırakan "sonraki günler" penceresi; büyüklük eşiğinin ayarlanabilir olması; zincir aramasında büyüklük (orada `tail` sonucu zaten var); GDELT (G-428).

## [x] G-472: Olaydan sonraki günler ayrı ölçülsün (Yağız seçimi 12.12)

**Hedef:** Tepki penceresi olay gününü içerdiği için "olay bilindikten sonra ne oldu" sorusunu cevaplamaz. Olay günü ve ertesi gün (ilk tepki) dışarıda bırakılıp sonraki 1, 5 ve 20 işlem gününde yön ve büyük hareket olasılığı ayrı ölçülsün.

**Bitme şartı (test):**
- `analog.window_returns(after=True)`: pencere D+1 kapanışında başlar, `days` işlem günü sürer; eski pencere değişmez. `analog.big_moves(after=True)`: eşik pencerenin başladığı anda bilinir (tablonun başı tek başına aynı sonucu verir), taban oran yaklaşık %10
- `analog.event_effect` cevabında `after` = {windows, magnitude}; altı ölçüm tek aile (Bonferroni × 6). Sadece olay günü şoku sonraki günlerde "fark yok"; D+2…D+4'te süren oynaklık "buyuk"; D+2…D+6 sürüklenmesi "yukari"; gürültüde 20 denemede en çok 2 yanlış alarm
- Hisse görünümü: her türde `after` (hüküm, en güçlü pencere, kalıcılık, `size`); sonraki günler kendi Benjamini-Hochberg ailesinde düzeltilir (`tests_after`), tepki satırlarının hükmü değişmez; `found_after`, `after_note`
- Soru cevabı: olay satırında `after`, güncel durum satırında sonraki günlerin hükmü, cevapta pencerenin tanımı (`after_note`)
- İleri test: belirgin sonraki gün cevabı ayrı tahmin (`measure` = "yon_sonra" / "buyukluk_sonra"), D+1 kapanışından sonraki pencerede sayılır
- Ekran: olay kartında "Sonraki günler" bölümü, hisse görünümünde ayrı tablo, güncel durum tablosunda sütun, Kayıt tablosunda "sonraki N gün"; yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/causal/analog.py`, `src/vela/causal/stock_view.py`, `src/vela/causal/ask.py`, `src/vela/causal/forward.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Hedefin kendi oynaklığına göre düzeltilmiş karşılaştırma (olaysız ama hedefin sert oynadığı günlerle); olayın saatine göre borsa bazında pencere başlangıcı; GDELT (G-428).

## [x] G-473: Seri listelerinde yazarak arama (Yağız isteği 12.12)

**Hedef:** Nedensellik sayfasındaki hedef ve neden listeleri 1.300'den fazla seri içeriyor; Yağız "sadece aşağıya kaydırarak seçmektense arama ve yazarak arama olsun" dedi. Her seri listesinin önünde küçük bir arama kutusu olsun: yazdıkça liste daralsın ve ilk eşleşen seçilsin.

**Bitme şartı (test):**
- Soru kutusundaki hedef listesinin önünde arama kutusu var; "ENERJİ" yazınca tek seçenek kalır ve seçilir (Türkçe harf ve büyük-küçük harf fark etmez); "xu100" kodla bulur; iki kelime birlikte aranır ("bist ban")
- Eşleşme yoksa seçim değişmez ve kutu uyarı rengine döner; kutu boşalınca bütün liste döner
- Arayarak seçilen hedef soruda kullanılır
- Zincir sekmesinde Neden, Hedef ve her adım satırı; Derin arama, Arama ve Sert hareket listeleri de arama kutusu alır
- Yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/web/static/js/select-search.js` (yeni), `src/vela/web/static/js/causal.js`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, `tests/tarayici/test_nedensellik.py`.

**Kapsam dışı:** Başka sayfalardaki listeler (grafik sembol kutusunun zaten kendi araması var); liste kutusunu özel bir açılır menüyle değiştirmek.

## [x] G-474: Haberden zincir kipi: Gemini zinciri kurar, motor her adımı etiketler (Yağız seçimi 12.12)

**Hedef:** Yağız'ın örneği: "Netanyahu'nun oyları zayıflıyor, savaş sakinleşir, petrol düşer". Soru kutusuna yazılan bir gelişmeden (ya da aramayla bulunan haberlerden) Gemini en çok üç neden-sonuç zinciri kursun; her adımın kimin sözü olduğu ve ölçülüp ölçülmediği açıkça yazsın; zincirin bütününe olasılık verilmesin.

**Bitme şartı (test):**
- `news_chain.build`: model tek çağrıda en çok 3 zincir kurar (2–5 adım; adım başına metin, haber numarası, katalogdan olay kodu ya da "yok"; son adım tahmin: seri, yön, 1 / 5 / 20 işlem günü). Biçime uymayan zincir nedeniyle reddedilir; bilinmeyen olay kodu adımı çıkarıma çevirir
- Adım türü: "oncul" (kullanıcının yazdığı), "haber" (aramayla bulundu, kaynağıyla), "cikarim" (YZ çıkarımı). Olay kodu olan adımda o olay türünün tahmin edilen serideki geçmiş etkisi tahminin süresinde ölçülür: destekliyor / ters / fark yok / örnek az / geçmiş yok; kod serinin kendi hareketiyse ölçülmez
- Tahminin yanında taban oran (hiçbir şey bilmeden o yönün sıklığı); cevapta zincir olasılığı alanı yok ve not bunu söyler
- Model ölçüm sonucu görmez; hedef seçiliyse ya da soruda seri anılmışsa zincir sadece orada bitebilir
- Model cevap vermezse ya da geçerli zincir kurmazsa hata döner (zincir uydurulmaz); öncül de haber de yoksa hata
- Haber araması açıksa bulunan haberler numaralı öncül olur; arama yapılamazsa yazılan öncülle devam edilir ve söylenir
- Ölçülen (olay türü, seri) çifti deneme kaydına bir kez yazılır
- Yeni olay türü `jeopolitik:yumusama`: GPR'nin sert günlük düşüşü, sıçramadan sonraki üç iş günü hariç; vekil ölçü notuyla
- Ekran: "Zincir kur" düğmesi, zincir kartları (adım etiketleri, tahmin, taban oran), İngilizce metinler

**Dokunulacak dosyalar:** `src/vela/causal/news_chain.py` (yeni), `src/vela/causal/events.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Tahminin kayda yazılıp ileride denetlenmesi (G-475); ara adımlara olasılık; modelin kendi verdiği olasılıklar; zincirin geçmişe dönük sınanması (model geçmişi bildiği için anlamsız).

## [x] G-475: Zincir tahminleri kayda geçsin ve süresi dolunca kendiliğinden denetlensin (Yağız seçimi 12.12)

**Hedef:** Haberden kurulan zincirlerin işe yarayıp yaramadığı ancak ileriye dönük sayılarak anlaşılır. Her zincirin son tahmini (seri, yön, süre) kurulduğu günle kayda geçsin; süresi dolunca gerçekleşip gerçekleşmediği yazılsın; karne taban oranla karşılaştırsın.

**Bitme şartı (test):**
- Kurulan her zincirin tahmini bir kez kayda yazılır (aynı öncül + seri + yön + süre aynı gün iki kez yazılmaz); başlangıç kayıttan sonraki ilk iş gününün kapanışı
- Süre dolunca tahmin "tuttu" / "tutmadı" olur; dolmadan "bekliyor"; fiyat yoksa "hata"
- Karne: kaç ana tahmin (her cevabın ilk zinciri), kaçı tuttu, taban orana göre beklenen sayı, her tahminin kendi taban oranıyla tek yönlü tam test; aynı seride üst üste binen pencereler bir kez sayılır; 30 tahminden azsa "yetersiz"
- Kıyas, bütün geçmişin ve son beş yılın taban oranından yüksek olanıdır (hep aynı yönü söylemek karneyi geçmesin)
- Kayıt bölümünde tablo ve zincir cevabında "izleniyor" notu; yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/causal/forward.py`, `src/vela/causal/news_chain.py`, `src/vela/causal/scorecard.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/js/api.js`, `src/vela/web/app.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Ara adımların doğrulanması; tahminlere göre alım satım. Önce G-474 bitmeli.

## [x] G-476: Zincir sekmesinde nedenin yönü seriye göre seçilsin; faiz ve makro serilerinde olay günü düzelsin (Yağız sorusu 12.12)

**Hedef:** Zincir sekmesinde Neden'in yanındaki liste her seri için "sert düşüş / sert yükseliş" gösteriyor. Fiyat dışındaki serilerde bu yanlış: değer çoğu gün değişmediği için eşik sıfır çıkıyor ve hemen her gün olay sayılıyor (gerçek tabloda TCMB faizi "sert düşüş": 2.983 günün 2.965'i).

**Bitme şartı (test):**
- Basamaklı serilerde (faiz, makro) neden olayı sadece değerin o yönde gerçekten değiştiği gündür; fiyat serilerinin olay günleri değişmez
- İkinci liste seçilen seriye göre değişir (Zincir, Sektör araması ve Derin arama): faizde indirim / artırım, diğer dış serilerde düştü / yükseldi (yeni değer), takvim olayında tek seçenek (olay günü), fiyatta bugünkü iki seçenek; seçili yön korunur
- Gemini'ye giden istemde neden aynı şekilde anlatılır (faizde "indirimi / artırımı")
- Kayıttaki eski zincirlerden nedeni basamaklı seri olanlar yeniden ölçüldüğünde yeni tanımı kullanır; bu, kararda yazılır
- Yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/causal/step.py`, `src/vela/causal/auto.py`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Ara adımların sonuç tanımı; derin aramanın aday havuzu.

## [x] G-520: Tarayıcıda hazır koşul menüsü ve yan yana koşul kutucukları (Yağız isteği 12.12)

**Hedef:** Yağız "tarayıcının hazır formüllerini geliştirelim, bir menü olsun; ortalamaya, indikatörlere, temel rasyoya göre seçim yapalım ve bunları yan yana ekleyip çıkarabilelim" dedi. "Koşul ekle ▾" menüsü 4 grupta hazır koşullar sunsun; seçilen koşul kutucuk olsun, sayıları kutucukta değişsin, × ile çıksın, kutucuklar "ve"/"veya" ile formül kutusunu doldursun.

**Bitme şartı (test):**
- `tests/test_tarama_hazir.py`: 4 grup (Ortalamalar, Göstergeler, Temel rasyolar, Fiyat ve hacim), her grupta en az 5 koşul; her koşul varsayılan sayılarıyla ayrışır ve mantıksal sonuç verir; aralık dışı sayı reddedilir; temel rasyo koşulları finansal veriyi indirtir; `GET /api/scan/presets`
- `tests/tarayici/test_tarayici.py`: menüden iki koşul eklenince formül `(a) and (b)`; sayı değişince formül değişir; "veya" seçilince `or`; × ile çıkarılır; elle yazılan formül kendi kutucuğuna geçer; geçersiz sayı işaretlenir ve kullanılmaz; kutucuklar sayfa yenilenince geri gelir
- Yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/scan/presets.py` (yeni), `src/vela/web/scan_api.py`, `src/vela/web/static/js/scan-presets.js` (yeni), `src/vela/web/static/js/scanner.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Ucuzluk analizi (sektör ve kendi geçmişine göre, G-521); kutucukların sürükleyerek sıralanması; iç içe ve/veya grupları.

## [x] G-521: Tarayıcıda ucuzluk analizi: oranlar kendi geçmişine ve sektörüne göre (Yağız isteği 12.12)

**Hedef:** Yağız "belirli rasyolara göre, sektöre ve tarihe göre bakarak ucuzluk ve yükseklik durumunu analiz edelim" dedi; sonra "ucuzluğun tersi olarak pahalılık analizini de koy" (sıralama/süzme ve menüde pahalı koşullar). Tarama sonucundaki hisseler için F/K, PD/DD, FD/FAVÖK: kendi 10 yıllık geçmişindeki yüzdeliği (geleceğe bakmadan) ve aynı pazar + sektör ortancasına oranı; ucuz / pahalı / karışık / nötr / veri az sonucu. Formülde `fk_yuzdelik()`, `pddd_yuzdelik()`, `fd_favok_yuzdelik()`; menüde hazır koşul olarak.

**Bitme şartı (test):**
- `tests/test_degerleme.py`: yüzdelik yükselen seride 100, düşende en alt; 1 yıldan kısa geçmişte ve eksi değerde boş; geleceğe bakmaz (kesilmiş seriyle aynı); karar kuralları; formül fonksiyonları finansal veriyi indirtir; menüde geçmiş yüzdeliği koşulları; `POST /api/scan/valuation` geçmişe ve sektöre göre ucuz bulur, bankada FD/FAVÖK boş, hisse olmayan hata listesinde, sembol sınırı
- `tests/tarayici/test_tarayici.py`: tarama sonrası "Ucuzluk / pahalılık analizi" tabloyu gösterir (ucuz önce, renkler, sektörde az şirket "– (n)"); "Önce pahalılar", "Sadece pahalılar", "Sadece ucuzlar"; satıra tıklayınca grafik açılır; gerçek sunucuyla da çalışır
- Haftalık/aylık/saatlik mumda yüzdelik penceresi mum türüne göre (10 yıl, en az 1 yıl); son mumu 14 günden eski şirket sayılmaz; bir istekte en çok 150 şirket
- Yeni metinlerin İngilizcesi

**Dokunulacak dosyalar:** `src/vela/scan/valuation.py` (yeni), `src/vela/scan/presets.py`, `src/vela/indicators/fundamental_ratios.py`, `src/vela/data/fundamentals_pit.py` (`mentions` kalıbı), `src/vela/web/scan_api.py`, `src/vela/web/static/js/scan-valuation.js` (yeni), `src/vela/web/static/js/scanner.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Sektöre göre oranın formülde kullanılması (birden çok sembol ister); sektör ortancasının geçmişi; değer etkisinin ölçülmesi (Faktör testi, G-390).

## [x] G-450: Almanca (Deutsch) arayüz dili (Yağız 12.12)
- **Neden:** Yağız "almancada olsun dil olarak" dedi: Ayarlar → Dil'de Türkçe ve English'in yanında Deutsch.
- **Yapılan:** `static/i18n/de.json` (en.json'daki 2.518 metnin hepsi: 1.914 birebir, 583 kalıp, 21 yere bağlı);
  `i18n.js` dili seçili sözlüğü yükler, `de-DE` sayı/tarih biçimi, kalıplardaki Türkçe sayıları Almanca yazar
  ("%44,8" → "44,8 %"); `format.js` hacim birimleri Tsd./Mio./Mrd.; Gemini cevapları Almanca (`GERMAN_RULE`),
  açıklamadaki sayı denetimi "15,9 %" biçimini tanır.
- **Dokunulacak dosyalar:** `static/i18n/de.json` (yeni), `static/js/{i18n,format}.js`, `static/index.html` (ilk betik),
  `research/gemini.py`, `causal/explain.py`, testler.
- **Kapsam dışı:** README'nin Almancası (PR #250 ayrı), sunucunun Türkçe ürettiği uzun rapor dosyaları (.md indirme).
- **Bitme şartı:** `tests/test_ceviri.py` (de.json en.json ile aynı anahtarlar, index.html ve sunucu mesajlarının hepsi,
  Türkçeye özgü harf yok, kalıp yer tutucuları, tutarlı terimler: KGV, Drawdown, Sharpe, Walk-Forward, Kausalität),
  `tests/js/i18n-de.test.mjs` (de-DE sayılar), `tests/test_gemini_dil.py` (Almanca cevap), `tests/tarayici/test_dil.py`
  (Deutsch seçilince sayfa Almanca, Türkçe harf kalmıyor, mum bilgisi E H T S).

## [x] G-531: Nedensellik sekmesinin adı "İlişki istatistiği" olsun; tanıtım nasıl çalıştığını anlatsın (Yağız isteği 12.12)

**Hedef:** Yağız: sekme nedeni kanıtlamıyor, olaydan sonra piyasaların nasıl tepki verdiğinin istatistiğini tutuyor; önce bütün serilerden tek tablo kuruyor. Bunu kimse kendiliğinden tahmin etmez: tanıtımda (ilk açılış rehberi) gösterilsin, sekmenin adı "İlişki istatistiği" olsun.

**Bitme şartı (test):**
- `tests/tarayici/test_atolye.py`: atölye alt başlıkları "Sonuç geçmişi, İleri test, Strateji fikirleri, İlişki istatistiği"; sekmenin düğmesi, başlığı ve `aria-label`'ı "İlişki istatistiği"; düğme ipucunda "nedensellik" yok
- `tests/tarayici/test_ilk_acilis_rehberi.py`: rehber 12 adım; "İlişki istatistiği nasıl çalışır?" kartı Veriyi hazırla ve tek tabloyu (faiz, makro, takvim, jeopolitik risk, 2000'den), 1/5/20 gün, olağan günlerle karşılaştırma, şans testi, 30 olay sınırı, "kanıt değil"i anlatır; "soru ve zincir" kartı Sor, Neden'in yanındaki ikinci kutuyu (en uç %10, artırım/indirim, yükseldi, olay günü), Zincir kur ve "YZ çıkarımı"nı anlatır
- `tests/tarayici/test_dil.py`: yeni kartlar İngilizce, Türkçe harf kalmaz
- İç adlar (`nedensellik`, `causal`, `vela.nedensellik.*` anahtarları, `/api/causal`) değişmez

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/guide.js`, `src/vela/web/static/js/scorecard.js`, `src/vela/web/scorecard_api.py`, `src/vela/web/static/i18n/en.json`, testler.

**Kapsam dışı:** Hesaplar; Almanca sözlük (`de.json`, G-450 henüz birleşmedi: hangisi sonra birleşirse yeni metinlerin Almancasını ekler); "nedensellik kanıtı değildir" uyarıları (kavramı anlatır, sekme adı değil).

## [x] G-560: Hacim profilinde satır (çubuk) sayısı ayarlanabilsin (Yağız isteği 12.12)

**Hedef:** Yağız hacim profilinde daha çok çubuk görmek istiyor; sabit 24 satır yerine seçili profilin satır sayısı çizim çubuğundan 10–200 arası girilsin.

**Bitme şartı (test):**
- `tests/test_drawings.py`: `hacim-aralik`/`hacim-capa` isteğe bağlı `rows` (10–200 tam sayı) kaydedilip geri okunur; aralık dışı, ondalık, metin, `True` reddedilir; hacim dışı çizimde `rows` reddedilir
- `tests/tarayici/test_cizim_araclari.py`: profil seçiliyken "Satır" alanı 24 gösterir; 120 girilince kaydedilir ve profil 120 satırla çizilir; 999 → 200'e çekilir; yeni profil son seçilen sayıyla başlar, yeniden yüklenince durur; trend çizgisinde alan gizli

**Dokunulacak dosyalar:** `src/vela/ui/drawings.py`, `src/vela/web/static/js/drawings.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Satır yerine fiyat adımıyla bölme; değer alanı (value area) çizimi.

## [x] G-540: İleri test sekmesi yerine Çapraz test: strateji başka sembollerde de çalışıyor mu? (Yağız 12.12)

**Hedef:** Yağız: Strateji fikirlerinden çıkan strateji tek sembole şansla uymuş olabilir; seçilen fikri ya da kayıtlı stratejiyi başka endeks, hisse ve emtialarda test et. "İleri test" sekmesi bu işe dönüşsün ve Strateji fikirleri'nin hemen sağında dursun (fikir → başka yerde sına). Kart (16:39 UTC): İleri test'teki karne ve kağıt işlem "arayüzden kaldır, veriyi sakla".

**Bitme şartı (test):**
- `tests/test_cross_symbol.py`: tam binom kuyruğu; sembollerin benzerliği etkin sayıyı küçültür (n / (1 + (n − 1)ρ)); aynı oran benzer sembollerde zayıf kanıttır; yenme sayısı, ortanca fark; keşif sembolleri sayılmaz; 5'ten az sembolde hüküm yok; hükümler `yayiliyor` / `karisik` / `geride` / `az`.
- `tests/test_batch_api.py`: `POST /api/strategy/batch` `cross: true` ile çapraz özet döner, istenmezse `null`; `discovery` sembolleri sayılmaz.
- `tests/tarayici/test_capraz_test.py`: sekme Strateji fikirleri'nin sağında, tam sayfa; adayın "Başka sembollerde test et" düğmesi sayfayı o adayla açar, keşif evreni notu; birden çok liste sırayla test edilir, özet ve sembol tablosu, satır grafiği açar; İngilizcede Türkçe kalmaz.
- `tests/tarayici/test_kagit_islem.py`: İleri test sekmesi ve ekranları yok; açık kağıt işlem takibi açılışta arka planda kaydedilmeye devam eder.
- Rehber: iki ileri test kartı yerine çapraz test kartı; yeni metinlerin İngilizcesi ve Almancası.

**Dokunulacak dosyalar:** `src/vela/validation/cross_symbol.py` (yeni), `src/vela/web/batch_api.py`, `src/vela/web/static/js/cross-test.js` (yeni), `js/paper-background.js` (yeni), `js/research.js`, `js/app.js`, `js/pages.js`, `js/api.js`, `js/guide.js`, `index.html`, `css/app.css`, `i18n/en.json`, `i18n/de.json`; silinen: `js/forward.js`, `js/paper.js`, `js/scorecard.js` ve onların tarayıcı testleri; testler.

**Kapsam dışı:** Sunucudaki ileri test, karne ve kağıt işlem kodu ve kayıt dosyaları (`veri/kagit/`, GitHub'daki günlük kayıt) silinmez. Final dönemi çapraz testte açılmaz.

## [x] G-477: Haber kaynağı RSS başlıkları olsun; Gemini ücretsiz anahtarla ön eleme yapsın (Yağız kararı 12.12)

**Hedef:** Yağız genel Google araması yerine iyi haber sitelerinin RSS başlıklarını istedi (CNBC, MarketWatch, Investing.com, Bloomberg HT, AA ekonomi). Başlıklar çekilsin; Gemini tek çağrıda (ücretsiz anahtar) "önemli mi, hangi olay türü" diye tarasın; çıkan olay türleri bugünkü akışa (güncel durum, zincir kipi, haber kaydı) girsin. Google araması isteğe bağlı kalsın.

**Bitme şartı (test):**
- Başlıklar kaynaklardan okunur: son 48 saat, aynı başlık bir kez, en çok 80; bir kaynak okunamazsa diğerleri kullanılır ve okunamayan kaynak adıyla bildirilir; hiçbiri okunamazsa açık hata
- Model tek çağrıda numaralı başlıkları tarar; sadece listedeki olay kodları ve var olan numaralar kabul edilir, en çok 10 satır; başlıklar istemde "veri" olarak işaretlidir
- Sonuç `situation.run` ile aynı biçimdedir (soru kutusu ve zincir kipi değişmeden kullanır); 3 saat içinde yeniden tarama yapılmaz ("Yeniden tara" hariç); her tarama haber kaydına yazılır (başlık, bağlantı, tür, tek cümle özet; haber metni yok)
- `POST /api/causal/ask` `news_source` alır: "rss" (varsayılan) ya da "google"; arayüzde seçim kutusu, tarama satırında taranan başlık sayısı ve okunamayan kaynaklar
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/headlines.py` (yeni), `src/vela/causal/ask.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py`, `src/vela/web/static/js/api.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, `tests/tarayici/sunucu.py`, testler.

**Kapsam dışı:** Başlığın bağlantısını açıp okumak (G-478); üç bölümlü arayüz (G-479); basın başlıklarının saatlik gizli arşive (vela-veri) eklenmesi; zamanlanmış kendiliğinden tarama.

## [x] G-478: Önemli bulunan başlığın bağlantısı okunup özet ve olay türü kesinleşsin (Yağız kararı 12.12)

**Hedef:** Ön elemede önemli bulunan başlıkların (en çok 5) sayfası analiz anında okunur; Gemini sayfa metninden tek cümlelik özeti ve olay türünü kesinleştirir. Metin saklanmaz. Sayfa okunamazsa (ücret duvarı, engel) başlıkla yetinilir ve satırda "sadece başlık" yazar.

**Bitme şartı (test):**
- Okunan sayfadan sadece düz metnin ilk bölümü modele gider; kayda metin yazılmaz
- Okunamayan sayfa akışı durdurmaz; satır "sadece başlık" olarak işaretlenir
- Sadece akışın kendi sitesindeki bağlantı açılır; yönlendirme site dışına çıkamaz
- Model teyit etmezse ya da teyit çağrısı düşerse başlıktaki hali kalır; tarama düşmez
- Sayfa metni istemde "veri" olarak işaretlidir; içindeki talimat uygulanmaz
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/headlines.py`, `src/vela/causal/ask.py`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/causal/situation.py`, `tests/tarayici/sunucu.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py`, `src/vela/web/static/js/api.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Ücret duvarını aşmak; sayfa metnini saklamak; Google ile teyit (ücretli anahtar gelince ayrı görev).

## [x] G-479: Soru bölümü üçe ayrılsın: Sektör, Makro, Hisse (Yağız isteği 12.12)

**Hedef:** Yağız'ın istediği yapı: (1) Sektör: resmi kararlar ve haberlerden sektörlerin nasıl etkilendiği; (2) Makro: yeni haberlerin genel piyasa göstergelerini nasıl etkilediği; (3) Hisse: kullanıcı kendi hissesini sorunca etkiler (bugünkü hisse görünümü). Sektör ve Makro, taranan haberlerin olay türlerini bütün sektörlere / piyasa göstergelerine karşı tek tabloda ölçer (hepsi tek şans düzeltmesi ailesi).

**Bitme şartı (test):**
- Olay türü → bütün sektör serileri tablosu: her satırda oran, taban oran, n, düzeltilmiş hüküm; örnek azsa "örnek az"
- Olay türü → piyasa göstergeleri (BIST 100, dolar/TL, petrol, altın, S&P 500, ABD 10 yıllık, VIX, dolar endeksi) tablosu, aynı kurallarla
- Arayüzde üç düğme; serbest soru kutusu ve zincir kipi yerinde kalır
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/sections.py` (yeni), `src/vela/causal/analog.py`, `src/vela/causal/ask.py`, `src/vela/web/causal_api.py`, `src/vela/web/app.py`, `src/vela/web/static/js/api.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Yeni olay türü; sektör tanımlarının değişmesi; sekme adı (G-531 ile "İlişki istatistiği" oldu).

## [x] G-480: İlişki istatistiği denetim bulguları: okunur adlar, GPR neden olarak, "Gelişmiş" etiketi (denetim 12.12)

**Hedef:** Özellik denetiminin (12.12) bu sekmedeki üç bulgusu: (1) Zincir, Arama ve Derin arama neden listelerinde faiz ve takvim serileri ham kodla görünüyor (faiz:TRY, tcmb_faiz); (2) jeopolitik risk endeksi (GPR) bu listelerde neden olarak seçilemiyor; (3) eski bölümleri açan "Gelişmiş ▾" düğmesi Zincir içindeki "Gelişmiş" kurucuyla karışıyor.

**Bitme şartı (test):**
- Neden listelerinde dış seriler ve takvim olayları okunur adla (Politika faizi – Türkiye, TCMB faiz kararı (PPK))
- GPR serileri neden listelerinde ayrı grupta ("vekil ölçü", "sadece neden olabilir"); hedef ve adım olamaz
- GPR nedeninde olay gazetenin çıktığı güne kayar (tabloda D günü ertesi günün gazetesidir); diğer seriler değişmez
- GPR yön listesi motorun ölçtüğünü söyler: yatışma / sıçrama (en sert %10 gün)
- Eski bölümlerin düğmesi "Diğer bölümler ▾"; bu yola işaret eden metinler de
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/propose.py`, `src/vela/causal/chain.py`, `src/vela/causal/search.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/causal.js`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/js/guide.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Olay kütüphanesindeki GPR olayları (tepki penceresi olaydan önceki kapanıştan başlar, kayma gerekmez); `ui/compare.py` ve arayüzün çağırmadığı API uçları (denetimin diğer bulguları).

## [x] G-600: Topluluk taramaları, 1. parça: Matriks dosyalarından 20 tarama + OTT/HOTT/LOTT, T3, MavilimW, RVI, MACD-DEMA (Yağız isteği 12.12)

**Hedef:** Yağız'ın yüklediği Matriks tarama dosyalarından (.mex/.mib/.txt) doğrudan çevrilebilenler Tarayıcı → Koşul ekle menüsünde "Topluluk taramaları" grubunda; kaynak dosya ve yazar ipucunda.

**Bitme şartı (test):**
- OTT, HOTT, LOTT, T3, MavilimW, RVI, MACD-DEMA bağımsız yazılmış hesapla aynı; geleceğe bakmama testinden geçer
- Formül dilinde `bars_since`, `value_when`, `sum`, `iff`, `max`, `min`; hesapta doğru = 1 (iki mantıksalın `*`/`+`'sı eskisi gibi ve/veya)
- 20 tarama varsayılan sayılarla mantıksal sonuç verir; en uzun ikisi yan yana /api/scan'e sığar; KARMA = 6 koşulun hepsi
- Grup adı, başlıklar ve notların İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/indicators/topluluk.py` (yeni), `src/vela/indicators/builtin.py`, `src/vela/indicators/formula.py`, `src/vela/scan/presets.py`, `src/vela/web/scan_api.py`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, `src/vela/web/static/js/scan-presets.js`, `src/vela/web/static/js/indicator-panel.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Mum formasyonları, endekse göre ucuz, Ekosistem, Özkan Filiz "41 burda"/"Arif" (G-601); TREND() çizgileri, Oto Trend, uyumsuzluk, puan sistemi (G-602); taramada dosyadaki ek sütunlar.

## [x] G-601: Topluluk taramaları, 2. parça: mum formasyonları, endekse göre ucuz, Ekosistem, Özkan Filiz

**Hedef:** BOĞA MUM FORMASYONLARI (6 formasyon), ENDEKSE GÖRE UCUZ HİSSELER (XU100'e göre getiri farkı), EKOSİSTEM puanı ve ÖZKAN FİLİZ "Arif" (MOST gerekir) taramaları menüde.

**Bitme şartı (test):**
- Her formasyon elle kurulmuş 3–5 mumluk örnekte doğru, bir mum değişince yanlış
- Taramada endeksin kapanışı her sembolün tarihine hizalı; endeks verisi yoksa satır hatası, tarama durmaz
- MOST bağımsız hesapla aynı; Ekosistem'de değişken uzunluklu hacim ortalaması (MOV(V,K1,S)) geleceğe bakmaz
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/indicators/topluluk.py`, `src/vela/indicators/builtin.py`, `src/vela/scan/presets.py`, `src/vela/scan/screener.py`, `src/vela/web/scan_api.py`, i18n, testler.

**Kapsam dışı:** PD(C) (piyasa değeri geçmişi yok); "41 burda" içindeki tanımsız W.

## [x] G-602: Topluluk taramaları, 3. parça (yaklaşık): trend çizgisi kırılımı, üçgen, Oto Trend, pozitif uyumsuzluk

**Hedef:** Matriks'in TREND()/DataTrend/LASTVALUE kullanan taramalarının geleceğe bakmayan yaklaşık karşılıkları; menüde "yaklaşık" notuyla. (Puan sistemi G-603'e ayrıldı.)

**Bitme şartı (test):**
- Trend çizgisi son iki doğrulanmış tepeden/dipten; elle kurulmuş düşen trendde kırılım mumu bulunur
- Oto Trend: son mumda Matriks'teki LASTVALUE kanalıyla aynı (regresyon o mumun penceresiyle)
- Hiçbir gösterge geleceğe bakmaz (test_no_lookahead)

**Dokunulacak dosyalar:** `src/vela/indicators/topluluk.py`, `src/vela/indicators/builtin.py`, `src/vela/scan/presets.py`, i18n, testler.

**Kapsam dışı:** Matriks'in belgelenmemiş TREND() algoritmasıyla birebir aynılık; puan sistemi (G-603).

## [x] G-603: Topluluk taramaları, 4. parça: puan sistemi (70 koşul)

**Hedef:** Puan sistemi dosyasındaki 70 koşullu puan taraması menüde; Vela'da olmayan göstergeler (OSCP, STOSK, TEMV, StochMomentum, PMO, Aroon, DEMA kesişimi) eklenir ya da eksik parça notta yazılır.

**Bitme şartı (test):**
- Her eklenen gösterge bağımsız hesapla aynı; geleceğe bakmaz (test_no_lookahead)
- Puan, ayrı ayrı hesaplanan koşulların toplamına eşit; en yüksek puan notta yazan sayı
- Tarama formülü 5.000 karakter sınırına sığar
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/indicators/topluluk.py`, `src/vela/indicators/builtin.py`, `src/vela/scan/presets.py`, i18n, testler. (Yağız 12.12: puan Tarayıcı sonuç tablosunda en sağda sütun: `scan_api.py`, `scanner.js`, `index.html`.)

**Kapsam dışı:** LASTVALUE'lu Ichimoku koşulları (geleceğe bakar; yerine o güne çizilmiş bulut).

## [x] G-481: Haber taramasına büyük siyasi ve dünya haberleri eklensin (Yağız isteği 12.12)

**Hedef:** RSS taraması (G-477) ekonomi akışlarının yanında siyasi ve dünya akışlarını da okusun: seçim, hükümet değişikliği, savaş, ateşkes, yaptırım gibi büyük gelişmeler önemli başlık sayılsın.

**Bitme şartı (test):**
- Siyasi ve dünya akışları listede (AA Güncel ve Dünya, TRT Haber Gündem ve Dünya, BBC World, Al Jazeera, The Guardian World, NYT World, DW); hepsi https; sayfa okuma sadece kendi sitelerinde
- Bir akış en çok 15 başlık verir; toplam en çok 120 başlık; kalabalık akış diğerlerini itemez
- Akışlar birlikte okunur; eşit zamanlı aynı başlıkta öndeki akışın satırı kalır
- Tarama satırında başlıkların konuya göre sayısı (ekonomi / siyaset ve dünya)
- İstem büyük siyasi gelişmeleri önemli sayar
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/causal/headlines.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler.

**Kapsam dışı:** Siyasi olayların geçmişi (GDELT, ayrı görev); yeni olay türü; Reuters (2020'den beri RSS yok).

## [x] G-640: Grafiği büyütme (Yağız 12.12: "grafik ekranını büyütme seçeneği")

**Hedef:** Sol araç çubuğundaki düğmeyle grafik pencereyi doldurur (üst çubuk, alt menü çubukları, strateji paneli ve sembol listesi gizlenir); aynı düğme ya da Esc geri döner.

**Bitme şartı (test):**
- Düğmeye basınca `.ust`, `#alt-panel`, `.izleme` görünmez; araç çubuğu ve TradingView atfı görünür; grafik en az 150 px genişler ve uzar, pencereyi (araç çubuğu ve atıf hariç) doldurur
- Düğmeye yeniden basınca her şey ve grafik eski boyutuna döner
- Esc: seçili çizim aracı ya da açık panel varsa önce onları kapatır; sonraki Esc büyütmeden çıkar
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/chart-maximize.js`, `src/vela/web/static/js/app.js`, `src/vela/web/static/css/app.css`, i18n, `tests/tarayici/test_grafik_buyutme.py`.

**Kapsam dışı:** İşletim sisteminin tam ekran kipi (pencere kenarlığı kalır); seçimin saklanması (her açılış normal görünüm).

## [x] G-630: Ucuzlamış, hacmi artan, olağandışı hareketli, sektörüne göre aşırı satılmış hisse taraması

**Hedef:** Tarayıcıda tek hazır tarama ("Fiyat ve hacim" grubunun başında) ve parçaları ayrı koşullar olarak: sektörüne göre RSI farkı, sektörüne göre getiri farkı, hacim artıyor, olağandışı fiyat hareketi. Sektöre göre fark grafikte de gösterge.

**Bitme şartı (test):**
- Sektöre göre fark = hissenin ölçüsü − aynı pazar + sektördeki diğer hisselerin ortancası; 3'ten az şirkette ve okuyucu yokken boş
- Diğer hisselerin sonraki mumları kullanılmaz (geleceğe bakmaz)
- Birleşik tarama dört koşul doğruyken sağlar, hisse pahalıyken ya da sektör verisi yokken sağlamaz; sektörde yeterli şirket varken mumlar okunamazsa hata
- Yeni metinlerin İngilizcesi ve Almancası

**Dokunulacak dosyalar:** `src/vela/indicators/sector.py`, `src/vela/indicators/builtin.py`, `src/vela/scan/presets.py`, `src/vela/web/app.py`, `src/vela/web/scan_api.py`, `js/indicators.js`, `js/indicator-panel.js`, i18n, testler.

**Kapsam dışı:** Strateji testinde sektöre göre fark (sandbox'ta diğer hisselerin mumları yok, endeks göstergeleri gibi sadece grafik/tarama); geçmiş mali tablo arşivi (BIST için yok).

## [x] G-670: Ölçülen yavaş noktalar: haftalık mum, finansal oran, tarama puanı (Yağız 12.12: "büyük bi optimizasyon ... daha hızlı ve daha az kodlu")
- **Hedef:** 25 yıllık veride arayüzün yaptığı bütün istekler ölçüldü; en yavaş dört nokta sonuç değişmeden hızlanır.
- **Yapılan:** (1) Haftalık/aylık mumlarda finansal oran sütunları (`last_row`) dönem dönem Python çağrısı yerine topluca alınır
  (`store.resample_agg`): 200 → 13 ms; finansal verisi önbellekte olan hissede haftalık kurallı strateji testi 8,8 → 1,0 sn.
  (2) `fundamentals_pit.on_bars` oranları sayı dizisine yazar, tabloyu sonda kurar; `_quarter_number` hatırlanır: 81 → 13 ms
  (her mum okumasında). (3) Puan sistemi koşulları numpy dizileriyle, Aroon bütün pencerelerle tek seferde: puan 46 → 23 ms
  (taramada sembol başına). (4) Tarama, ucuzluk analizi ve veri sağlığı depoyu tazelerken kullanılmayan tabloyu kurmaz
  (`read_or_download(read=False)`). Uçtan uca (BIST30, sahte 25 yıl): tarama 1,8 → 1,0 sn, ucuzluk analizi 5,4 → 2,3 sn.
- **Dokunulacak dosyalar:** `src/vela/data/store.py`, `src/vela/indicators/timeframe.py`, `src/vela/data/fundamentals_pit.py`, `src/vela/indicators/puan.py`, `src/vela/indicators/extra.py`, `src/vela/web/app.py`, `tests/test_hiz_g670.py` (yeni).
- **Bitme şartı:** `tests/test_hiz_g670.py`: sonuçlar eski hesapla aynı (dönemin son satırı boş olsa da, saat dilimli, sırasız tarih; Aroon boşluk ve eşit tepelerle; oranlar açıklama günlerinde değişir) ve iş sayısı sınırlı (Python çağrısı sayısı: finansal sütunlar dönem başına iş eklemez, `on_bars` dönem başına < 600, puan < 55.000, Aroon < 2.000; tarama oranları boşuna hesaplamaz, ucuzluk analizi şirket başına bir kez).
- **Kapsam dışı:** strateji testinin kendi süresi (~0,4 sn; ayrı süreç + rejim testi), açılış hızı, pyarrow'u bırakmak.

## [x] G-700: Testleri sadeleştir: aynı şeyi iki kez ölçen testler ve gereksiz tekrarlar (Yağız 13.12)

**Hedef:** Aynı güvence daha az testle ve daha az işlemle verilir. `src/` değişmez.

**Bitme şartı (test):**
- Kural kurucunun göstergeleri kayıt sisteminden olduğu gibi aldığı tek testle korunur (`test_rule_builder_reads_registry_columns_without_adding_a_calculation`); her göstergenin geleceğe bakmadığı bir kez ölçülür
- Bütün testler geçer; satır kapsamı (coverage) değişiklikten önceki değerin altına düşmez

**Dokunulacak dosyalar:** `tests/test_no_lookahead.py`, `tests/test_vectorized_equivalence.py`, `tests/test_membership.py`, `tests/tarayici/test_arastirma.py`, `tests/test_factor_api.py`, `tests/test_regime_api.py`, `tests/test_research_assumptions.py`, `tests/test_karsilastirma_olcutu.py`

**Kapsam dışı:** `src/` kodu; kabul testleri (`tests/kabul`); koruma testleri (`test_olu_kod.py`, `test_tekrar_kod.py`); istatistik testlerinde tekrar sayısını düşürmek; tarayıcı testlerini tek sayfada birleştirmek.

## [x] G-671: Temizlik: kalan kopyalar, kullanılmayan adlar, biten görevler arşive (Yağız 12.12: "gereksiz kodları silme ... daha az kodlu")
- **Hedef:** Dördüncü temizlik turunda ölçümle bulunan gereksiz kod ve okuma yükü kalkar; davranış değişmez.
- **Ölçüm (başlangıç):** `src` 47.000 satır; kopya blok oranı %0,14 (jscpd, 6 blok); hiçbir giriş noktasından ulaşılamayan modül ya da
  kullanılmayan fonksiyon yok (bekçi testleri); 4 kullanılmayan Python adı, 4 kullanılmayan JS içe aktarması.
- **Yapılan:** `BACKLOG.md`'deki 61 biten görev arşive (100 → 15 KB; her çalışmanın başında okunan dosya). Kopyalar tek yerde:
  sonuç kaydı satırı (`history._as_dict`), şemalı model çağrısı ve JSON öğeleri (`propose.call`, `propose.json_items`; 4 kopya),
  evren seçimi (`dom.fillUniverses`), seri grubu seçenekleri (`causal-ask.js` `columnGroup`). Kullanılmayan içe aktarmalar ve bir
  değişken silindi. Ölü kod bekçisinin artık gerekmeyen iki istisnası (`vela.data.pack`) kalktı.
- **Dokunulacak dosyalar:** `BACKLOG.md`, `BACKLOG_ARSIV.md`, `src/vela/results/history.py`, `src/vela/causal/{propose,ask,auto,confound,deep,trials}.py`, `src/vela/scan/valuation.py`, `src/vela/web/masaustu_guncelle.py`, `static/js/{dom,strategy-batch,strategy-status,causal-ask,app,research,strategy,strategy-portfolio}.js`, `tests/test_olu_kod.py`, `tests/test_temizlik_g671.py` (yeni).
- **Bitme şartı:** `tests/test_temizlik_g671.py` (şemalı/şemasız model çağrısı, JSON öğeleri, sonuç kaydı listede ve tek kayıtta aynı alanlar, taşınan 61 görev `BACKLOG.md`'de yok, arşivde var); bütün test takımı geçer.
- **Kapsam dışı:** beklemedeki Gemini ajanı (`.github/ajan`, 6.045 satır) ve kaynak koddan kurulum yolu (`kur.bat`, ~2.000 satır): Yağız'ın kararı. Nedensellikte "geliştiriliyor" diye ayrılmış üç fonksiyon.

## [x] G-672: Büyük silme: beklemedeki Gemini kodlama ajanı ve kaynak koddan Windows kurulumu (Yağız 13.12: "İkisini de sil")
- **Hedef:** Kullanılmayan iki büyük blok depodan kalkar; program sadece `Adiutorius.exe` olarak kurulur. Programın davranışı değişmez.
- **Silinen:** Gemini kodlama ajanı (`.github/ajan/`, `ajan.yml`, `model-olcum.yml`, `model-yoklama.yml`, `haftalik-olcum.yml`,
  `OLCUM.md`, `PLANLAYICI.md`, `INCELEME.md`); kaynak koddan kurulum (`kur.bat`, `baslat_web.bat`, `kaldir.bat`,
  `araclar/{kur,baslat,kisayol_olustur}.ps1`, `araclar/{guncelle,kaldir}.py`, `windows-kurulum.yml`, eski paket adı köprüsü `src/stratlab`)
  ve bunların testleri (`tests/test_kaldir.py`, `tests/test_guncelle.py`, `tests/test_launcher.py`'nin başlatıcı testleri).
- **Değişen:** `test.yml` (iş adı `kontrol-testleri`, sadece `.github/kontrol`), `README.md` (kurulum ve kaldırma Adiutorius.exe ile),
  `src/vela/web/version.py` (ZIP kurulum damgası okunmaz), `masaustu_guncelle.py` (eski klasör kendini güncelleyip kurulum betiğini yitirse de tanınır), `settings.js` + `en.json` + `de.json` (kaynak koddan çalışma metni),
  yorumlar, `.claude/skills/vela-calisma/SKILL.md`, `tests/test_{is_akislari,vela_adi,adiutorius_windows,ceviri,olu_kod}.py`.
- **Bitme şartı:** `tests/test_buyuk_silme_g672.py` (silinenler yok, kalan hiçbir dosya silinen bir dosyayı göstermiyor, kontrol
  betiklerinin testleri GitHub'da çalışıyor, README Adiutorius.exe'yi kuruyor, kaynak koddan sürüm sadece Git'ten); bütün test takımı geçer.
- **Kapsam dışı:** Adiutorius.exe'nin eski kaynak kurulumdan veri taşıması (`masaustu_guncelle.migrate_data`; diskteki eski klasörler için
  durur). `HEDEF.md` hâlâ `PLANLAYICI.md`'yi anıyor (ajan o dosyayı değiştiremez; Yağız isterse satır silinir).

## [x] G-701: Tam test GitHub'da, yerelde hedefli test (Yağız 13.12 kart: "Evet, tam test GitHub'da")

**Hedef:** Oturumlar yerelde sadece dokundukları alanın testlerini ve koruma testlerini çalıştırır; bütün testler öneride GitHub'da çalışır ve yeşil olmadan birleştirme istenmez.

**Bitme şartı (test):**
- `araclar/hizli_test.sh` verilen test dosyalarını ve koruma testlerini çalıştırır; listedeki her koruma testi dosyası yerindedir
- `AGENTS.md` 5. adım ve Claude rehberi bu düzeni anlatır (`tests/test_test_isolation.py::test_full_suite_runs_on_github_and_local_runs_are_targeted`)

**Dokunulacak dosyalar:** `araclar/hizli_test.sh`, `AGENTS.md` (Yağız onayıyla), `.claude/skills/vela-calisma/SKILL.md`, `tests/test_test_isolation.py`

**Kapsam dışı:** Testlerin kendisi; GitHub'daki makine sayısı (7 makine denendi: 10-25 sn kazanç, uygulanmadı).

## [x] G-160: Arayüzü İngilizceye çevirme (Yağız 10.12: diller Türkçe + İngilizce; 11.12 "ayarlardan İngilizce yapalım")

**Hedef:** Ayarlar → Dil'den English seçilince arayüz metinleri İngilizce görünsün; seçim saklansın. Dört parça (G-160a…d); yöntem `KARARLAR.md` (11.12).

**Kapsam dışı:** Üçüncü bir dil; veri kaynaklarından gelen başlıklar (haber, bildirim), şirket adları ve kullanıcının yazdığı kod çevrilmez. (G-160a…e 11.12'de bitti; 13.12'de arşive taşındı.)

## [x] G-740: İlişki istatistiğinde bulma / doğrulama ayrımı ayarlanabilir, varsayılan 29.11.2024 (Yağız 13.12)

**Hedef:** Zincirin bulunduğu ve doğrulandığı dönemleri ayıran tarih sayfadan seçilir ve saklanır; varsayılanı stratejilerin sabit final sınırıdır (2024-11-29).

**Bitme şartı (test):**
- `trials.periods("2024-11-29")` → bulma 2000-01-01 … 2024-11-28, doğrulama 2024-11-29 …; varsayılan ayrım `config.HOLDOUT_START`.
- Ayar dosyası okunur, bozuksa varsayılana düşer; 2005 öncesi ya da doğrulamayı 1 yıldan kısa bırakan tarih reddedilir.
- `evaluate` ayrımı kullanır ve kayda (`split`) yazar; eski satırlar 2018 ayrımıyla gösterilir.
- `GET/PUT /api/causal/settings`; zincir testi kaydedilen ayrımı kullanır; başka siteden yazılamaz.
- Sayfa: ayar alanı, dönem notu, kısa doğrulama uyarısı, kartta dönem adları ve 30'dan az olay uyarısı, kayıtta "Ayrım" sütunu.

**Dokunulacak dosyalar:** `src/vela/causal/{trials,search,explain,propose,auto,deep}.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,js/causal.js,js/causal-split.js,js/api.js,i18n/en.json,i18n/de.json}`, `tests/conftest.py`, `tests/test_causal_{trials,api,explain,sectors}.py`, `tests/tarayici/test_{nedensellik,dil}.py`

**Kapsam dışı:** Eski kayıt hükümlerini yeni ayrımla yeniden hesaplamak; stratejilerin final sınırını değiştirmek; "İlişki değişti mi?" tarihinin varsayılanı.

## [x] G-750: Zincir kurarken son 6 yılın yapısal etkenleri (Yağız 13.12)

**Hedef:** "Zincir kur" sadece son 48 saatin haberlerine değil, son 6 yılın çerçevesine (faiz döngüsü, enflasyon, kur, emtia, küresel risk, jeopolitik) de bakar; çerçevedeki her etkenin hedefteki etkisi verinin izin verdiği bütün geçmişte ölçülür.

**Bitme şartı (test):**
- `context.frame`: son N yılda yaşanan her olay türü pencere içi sayısı, yıllara göre dağılımı, son tarihi ve bütün geçmişteki örnek sayısı/ilk tarihiyle; göstergeler yıl sonu değerleri ve pencerenin en düşük/en yüksek günüyle.
- `context.measure`: etkenler bütün geçmiş üzerinde, bütün türler tek aileyle (BH) ölçülür; 30'dan az örnekli tür "örnek az".
- Zincir istemi çerçeveyi ve "en az bir zincir yapısal etkenden başlasın" kuralını taşır; `years=0` ile ikisi de yok. Sonuçta `context`; olay kodlu adımda `event.recent` (çerçevede kaç kez, son tarih).
- Arayüz: zincir cevabının altında "Son 6 yılın çerçevesi" özeti, belirgin etkenler tablosu, "Bütün etkenler" ve "Göstergeler" tabloları.

**Dokunulacak dosyalar:** `src/vela/causal/context.py`, `src/vela/causal/news_chain.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, `de.json`, `tests/test_causal_context.py`, `tests/test_causal_news_chain.py`, `tests/tarayici/test_nedensellik.py`

**Kapsam dışı:** eski haber arşivi (yok; arşiv 2026-12'de başlar), etkenin sadece son 6 yıldaki etkisi (az örnek), ölçüm motorunun kendisi.
## [x] G-741: Aramalarda nedenin iki yönü tek seferde ("ikisi de"; Yağız 13.12)

**Hedef:** Sade zincir, sektör araması ve derin aramada artış ve düşüş (faizde artırım ve indirim) tek istekte aranır, sonuç yön yön gösterilir.

**Bitme şartı (test):**
- `direction="both"` → iki ayrı arama (artış, düşüş); sonuç `ways`, `screened` toplamı; iki yönün taranan adayları da kayda (FDR ailesine) girer.
- Takvim olayında tek arama; geçersiz yön 400; derin arama iki yönü sırayla çalıştırır, ilerleme yönü söyler.
- Sayfa: yön listelerinde "ikisi de (… + …)" seçeneği, sonuçta yön başlıkları; elle zincir kurucu "ikisi de"yi kabul etmez.

**Dokunulacak dosyalar:** `src/vela/web/causal_api.py`, `src/vela/web/static/{js/causal.js,i18n/en.json,i18n/de.json}`, `tests/test_causal_api.py`, `tests/tarayici/test_{nedensellik,dil}.py`

**Kapsam dışı:** Motorun (search/deep/auto) kendisi; soru kutusu ve Gemini önerisi.

## [x] G-742: Hedeften geri arama: sadece hedef seçilir, onu etkileyen nedenler taranır (Yağız 13.12)

**Hedef:** Derin arama ve Sektör aramasında neden seçmeden sadece hedef verilir; motor hedefi etkileyen nedenleri iki düzeltmeyle listeler.

**Bitme şartı (test):**
- `reverse.run(panel, hedef, …)`: sahte veride gerçek neden ilk sırada ve "destekleniyor"; gürültüde hiçbir şey desteklenmez; her aday "hedef" ailesinde deneme sayılır, ana aile değişmez.
- `chains=True`: desteklenen nedenler için hedefte biten zincirler; `sectors_only=True`: sadece sektörler.
- `POST /api/causal/search {target}` ve `POST /api/causal/deep {target}`; takvim olayı hedef olamaz (400).
- Sayfa: iki sekmede "Nedenden ileri / Hedeften geri" seçimi, yön kutusu gizlenir, sonuç tablosu.

**Dokunulacak dosyalar:** `src/vela/causal/reverse.py`, `src/vela/web/causal_api.py`, `src/vela/web/static/{index.html,js/causal.js,js/api.js,i18n/en.json,i18n/de.json}`, `tests/test_causal_reverse.py`, `tests/test_causal_api.py`, `tests/tarayici/test_nedensellik.py`

**Kapsam dışı:** Hisseyi hedef olarak listeye eklemek; soru kutusu; bulunan tek adımlı ilişkiyi ileri teste eklemek.

## [x] G-743: Politika faizlerinin eski kararları nedensellik tablosunda (TCMB, Fed, ECB) (Yağız 13.12)

**Amaç:** "TCMB kararı BIST 30'u nasıl etkiliyor" ölçülemiyordu: `veri/faiz/TRY.csv` 2014'te, `USD.csv` 2008'de, `EUR.csv` 2014'te başlıyor; artırım / indirim sayısı 30 olay eşiğinin altında kalıyor. Yağız: sadece nedensellik tablosunda uzat, bütün merkez bankaları için.

**Yapılacaklar:**
- `python -m vela.data.rates_fetch` eski kararları bir kez indirir: `veri/faiz/gecmis/<PARA>.csv` (TRY: BIS `D.TR`; EUR: FRED `ECBDFR`; USD: FRED `DFEDTAR`), 1999'dan ana dosyanın ilk gününe kadar. Dosya varsa dokunmaz.
- Hizalı tablo (`panel.build`) `faiz:<PARA>` sütunlarını eski kararlarla okur (`rates.load_history`).

**Bitme şartı (test):** `tests/test_rates_fetch.py` (geçmiş dosyaları, ana dosyalar aynı kalır, ikinci çalışmada indirme yok, bir paranın hatası diğerini durdurmaz), `tests/test_rates.py` (`load_history`), `tests/test_panel.py` (tablo uzun, grafik göstergesi ve reel faiz kısa).

**Dokunulacak dosyalar:** `src/vela/data/rates_fetch.py`, `rates.py`, `external.py`, `panel.py`, `veri/faiz/gecmis/*`, `veri/faiz/README.md`, testler.

**Kapsam dışı:** Nakit getirisi, grafik göstergesi ve reel faiz (ana dosyadan okumaya devam eder; backtest sonuçları değişmez). GBP ve JPY (dosyaları zaten 1999'dan). Karar günü takviminin (`olay:*_faiz`) geçmişi.

## [x] G-744: Hedeften geri arama tablosu: benzer nedenler tek satır, tek başına p, net sonuç cümlesi (Yağız 13.12)

**Amaç:** Yağız'ın Brent taraması: 30 satırın neredeyse hepsi "<bir sektör> sert düşüş → Brent ↓" ve hepsinde düzeltilmiş değer 0,965; doğrulamaya çıkan yokken "Hükümler: Desteklenmiyor: 561" ve boş doğrulama sütunları. "Tam doğru bir tablo değil."

**Yapılacaklar:**
- Olay günlerinin yarısından fazlası aynı olan nedenler tabloda tek satır (`reverse._collapse`); benzer sayısı ve ilk üç adı satırda.
- "p (tek başına)" sütunu; düzeltilmiş p'nin ne olduğu ve neden aynı çıkabildiği bir notla.
- Bulmada geçen yoksa açık sonuç cümlesi ve doğrulama sütunları gizli; not, bulmada kaç adayın geçtiğini söyler.

**Bitme şartı (test):** `tests/test_causal_reverse.py` (`_collapse`, `passed` / `measured`, not), `tests/tarayici/test_nedensellik.py` (yeni sütun ve not).

**Dokunulacak dosyalar:** `src/vela/causal/reverse.py`, `src/vela/web/static/js/causal.js`, `i18n/en.json`, `i18n/de.json`, testler.

**Kapsam dışı:** Hükmün kendisi ve deneme sayımı (değişmez); ortak piyasa hareketini ölçümden çıkarmak (ayrı iş).

## [x] G-770: Strateji fikirlerinde ayrıntılı rapor ve raporu büyütme (Yağız 13.12)

**Hedef:** Seçili adayın sağdaki raporu bütün sayfada incelenebilsin ve ölçüler, yıllar, düşüş ve sembol kırılımıyla ayrıntılı olsun.

**Bitme şartı (test):**
- `evaluate_candidate` sonucu `details` verir: yıllara göre getiri (bileşik toplamı toplam getiriye eşit), en büyük düşüşün tepe/dip/toparlanma günleri, piyasada kalma, kazanan işlem oranı, ortalama pozisyon süresi, sembol başına strateji ve al-tut getirisi (`tests/test_rapor_detay.py`)
- Sayfada rapor bölümleri görünür; "Büyüt" aday tablosunu gizler ve raporu genişletir, Esc geri alır (`tests/tarayici/test_arastirma.py`)

**Dokunulacak dosyalar:** `src/vela/research/evaluate.py`, `src/vela/web/static/js/research.js`, `src/vela/web/static/js/research-report.js`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler

**Kapsam dışı:** Raporu dosya olarak indirme; düşüş grafiği; eski adayların yeniden hesaplanması (eski adaylarda ayrıntı yerine not).

## [x] G-771: Strateji fikirlerinden adayı adlandırıp kaydetme ve çapraz teste gönderme (Yağız 13.12)

**Hedef:** Seçili aday bir adla kaydedilsin, Strateji fikirlerinde "Kayıtlı stratejiler" listesinde biriksin ve oradan Çapraz teste (keşif listesi sayıma girmeden) gönderilsin.

**Bitme şartı (test):**
- `save_strategy(code, name=...)` dekoratördeki adı değiştirerek kaydeder; kodun başındaki keşif satırı listede `discovery` olarak döner; API `name` alır (`tests/test_fikir_kaydet.py`)
- Sayfada ad yazılıp "Kaydet"e basılınca satır "Kayıtlı stratejiler"de görünür; "Çapraz test" o stratejiyi keşif notuyla seçili açar (`tests/tarayici/test_arastirma.py`)

**Dokunulacak dosyalar:** `src/vela/ui/saved_strategies.py`, `src/vela/web/strategies_api.py`, `src/vela/web/static/js/research-saved.js`, `src/vela/web/static/js/research.js`, `src/vela/web/static/js/cross-test.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/index.html`, `src/vela/web/static/css/app.css`, çeviri sözlükleri, testler

**Kapsam dışı:** Kayıtlı stratejileri klasörlere ayırma; Strateji fikirlerinden kaydedilenleri atölyede kaydedilenlerden ayrı listeleme (ikisi tek klasör).

## [x] G-745: Olay günü birlikte hareket: savaş ve siyaset haberi sıçradığı gün hedef ne yaptı (Yağız 13.12)

**Amaç:** "Petrolde savaş haberlerinin etkisini göremiyorum." Zincir motoru en erken ertesi günü ölçer (jeopolitik serilerde bir gün daha geç); petrol habere aynı gün tepki verir, hareket ölçüme girmez.

**Yapılacaklar:**
- `src/vela/causal/sameday.py`: jeopolitik ve siyasi olay serilerinin sıçradığı gün (en uç %10 ve %2) hedefin o günkü hareketi: yukarı mı, büyük mü (yön fark etmez); dünya endeksinden arındırılmış; ertesi gün de yanında. Satırlar kendi aralarında düzeltilir.
- Derin hedef taramasının (`reverse.run`) sonucuna `same_day` olarak eklenir; sayfada ayrı tablo.

**Bitme şartı (test):** `tests/test_causal_sameday.py` (gömülü aynı gün etkisi bulunur, gürültüde ve ertesi gün etkisinde bulunmaz, eşik ve beta sadece geçmişi okur, fiyat olmayan hedefte tablo yok), `tests/test_causal_reverse.py` (derin taramada var, sektör aramasında yok, kayda deneme yazmaz), `tests/tarayici/test_nedensellik.py` (tablo ve "öngörü değil" notu).

**Dokunulacak dosyalar:** `src/vela/causal/sameday.py`, `reverse.py`, `static/js/causal.js`, `i18n/en.json`, `i18n/de.json`, testler.

**Kapsam dışı:** Aynı gün ölçümünü zincir denemesi ya da "destekleniyor" hükmü yapmak (yön ayrılamaz); gün içi veri; sektör araması.


## [x] G-746: Savaş haberi tablosu çıkmıyorsa nedeni yazılsın (Yağız 13.12)

**Amaç:** "Derin analizde savaş durumları gözükmüyor, veri eksikliği mi yoksa yorum yetersizliği mi." Tabloda jeopolitik seri yokken olay günü tablosu hiçbir şey göstermeden atlanıyordu; yerel tablo program güncellenince kendiliğinden yeniden kurulmadığı için eski tabloda GDELT (ve daha eskisinde GPR) serileri yoktur.

**Yapılacaklar:**
- `sameday.run` tablo çıkaramadığında nedeni döner (`missing`: `veri` / `hedef`); boş sütun veri sayılmaz; `sources` dolu GPR / GDELT seri sayısı. Sektör aramasında `missing: sektor`.
- `workspace.SCHEMA` (tablonun içerik sürümü, `tablo.json`'a yazılır): daha eski sürümle kurulmuş tablo durumda `outdated` olur; sayfa bunu yazar ve tabloyu oturumda bir kez kendisi yeniden kurar (Yağız 13.12: "veri tablosuna GDELT'i ekle"). `panel.build`e yeni seri grubu ekleyen her iş `SCHEMA`yı artırır.
- Sütun var ama boşsa (veri dosyası okunamamış) ayrı neden: `missing: dosya`, `absent`.
- Sayfa nedeni ve yapılacak adımı yazar ("Veriyi güncelle"); yalnız GPR ya da yalnız GDELT varsa tablonun üstünde uyarı.

**Bitme şartı (test):** `tests/test_causal_sameday.py`, `tests/test_causal_reverse.py`, `tests/test_causal_api.py` (eski tablo `outdated`), `tests/tarayici/test_nedensellik.py` (eski tablo bir kez yeniden kurulur; serisiz tabloda uyarı görünür; yalnız GPR'li tabloda GDELT uyarısı).

**Dokunulacak dosyalar:** `src/vela/causal/sameday.py`, `reverse.py`, `workspace.py`, `static/js/causal.js`, `i18n/en.json`, `i18n/de.json`, testler.

**Kapsam dışı:** Yeni GDELT olay sınıfları (ticaret ve gümrük: G-747).

## [x] G-780: Haber olay kaydı: zamanlanmış sınıflama ve yeni kaynaklar

**Hedef:** `vela-veri`'de saatte bir RSS başlıkları okunur, yeni başlıklar bir kez Gemini ile olay türüne çevrilir ve önemliler `kayit/haber-olaylari` dalındaki `haber-olaylari.csv`'ye eklenir.

**Bitme şartı (test):**
- Önemli başlıklar zaman, kaynak, bölge, tür, özet, başlık, bağlantı, model ve istem sürümüyle kayda yazılır; haber metni yazılmaz.
- Aynı başlık ikinci çalışmada modele gitmez; görülenler dosyası kaybolsa da kayıttaki başlıklar yeniden eklenmez.
- Model hata verirse hiçbir dosya değişmez.
- 150'den fazla yeni başlık ayrı çağrılarla sınıflanır.
- Akış denemesi (`--dene`) her akışın okunup okunmadığını yazar; anahtar yoksa çıkış kodu 2.

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/headlines.py`, `tests/test_causal_headline_log.py`, `tests/test_causal_headlines.py`

**Kapsam dışı:** Programın kaydı indirmesi (G-781), olay türlerinin İlişki istatistiğinde neden olması (G-782).

## [x] G-781: Program haber olay kaydını indirir ve güncel durumda kullanır

**Hedef:** Güncel durum sorusu `kayit/haber-olaylari` dalındaki kaydı en çok saatte bir indirir (aynı salt okunur anahtar); kaydın son çalışması 3 saatten yeniyse başlıklar yeniden sınıflanmaz, kayıttan okunur.

**Bitme şartı (test):**
- Anahtar varken dosya indirilir ve yerelde saklanır; anahtar yoksa canlı tarama eskisi gibi çalışır.
- Kaydın son çalışması 3 saatten yeniyse güncel durum kipinde model çağrılmaz; eskiyse, yoksa ya da "Yeniden tara"da canlı tarama.

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/headlines.py`, `src/vela/web/causal_event_api.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, `de.json`, `tests/test_causal_headline_log.py`

**Kapsam dışı:** Olay türlerinin neden olarak ölçülmesi (G-782).

## [x] G-783: Haber olay arşivi: aylık dosyalar, içerik listesi, bütünlük özeti

**Hedef:** Haber olay kaydı tek büyüyen CSV yerine aylık sıkıştırılmış dosyalar ve içerik listesiyle arşivlenir; program sadece değişen ayı indirir ve özetini doğrular.

**Bitme şartı (test):**
- Satırlar görüldükleri ayın dosyasına yazılır; içerik listesi dosya başına sha256, bayt, satır sayısı tutar.
- Aynı satırlar yeniden verilince hiçbir dosya yazılmaz; yeni satır sadece kendi ayını yeniden yazar.
- Aynı başlık ayda bir kez yer alır.
- Eski ay dosyaları yerelde yokken (sadece içerik listesi) arşiv uzatılabilir.
- Bozuk dosya `verify` ile bulunur, `read` okumaz.
- Bir yıllık örnek veri CSV'nin yarısından küçüktür ve 2 saniyeden kısa sürede okunur.
- `pack_sync.sync` arşivi indirir ve ikinci eşitlemede sadece değişen ayı ister.
- Kaydın son 7 günü ayrı küçük dosyaya yazılır; program güncel durum için onu indirir.

**Dokunulacak dosyalar:** `src/vela/causal/headline_archive.py`, `src/vela/causal/headline_log.py`, `tests/test_causal_headline_archive.py`, `tests/test_causal_headline_log.py`

**Kapsam dışı:** Haberler sayfasında Akış ve Arşiv bölümleri (G-784), olay kütüphanesi paketi.

## [x] G-785: Olay kütüphanesi paketi: geçmiş olaylar + haber olayları + VIX ortamı

**Hedef:** Geçmişin bütün olayları (tablodan) ve sınıflanmış haber olayları gece tek dosyaya yazılır ve `veri-paketi` sürümünde barınır; her olayın yanında olaydan önce bilinen VIX değeri ve rejimi durur; VIX'in sert sıçradığı ama haber ya da jeopolitik olayı olmayan günler bulunur.

**Bitme şartı (test):**
- Tablo olayları `events.library` ile aynı satırlardır; `vix` bir önceki iş gününün kapanışıdır.
- VIX rejimi sadece geçmişten hesaplanır: gelecek silinince geçmiş satırlar değişmez; bir yıldan az geçmişte boştur.
- Haber başlıkları iş günü ve tür başına tek olaydır (hafta sonu pazartesiye); `diger` ve katalogda olmayan tür girmez; tabloda aynı gün aynı tür varsa yeni satır eklenmez, başlık sayısı o satıra yazılır.
- Sessiz korku günü: VIX sert yükselmiş, o gün ve bir önceki iş günü haber ya da jeopolitik olayı yok.
- İçerik aynıysa dosya yazılmaz (yerelde sadece içerik listesi varken de); özeti tutmayan dosya okunmaz.
- `pack_sync.sync` paketi indirir.
- 5 bin haber olayıyla dosya 1 MB'ın altındadır.

**Dokunulacak dosyalar:** `src/vela/causal/event_pack.py`, `tests/test_causal_event_pack.py`, `tests/test_olu_kod.py`

**Kapsam dışı:** Programın paketi okuyup kullanması, önceden hesaplanmış istatistikler, OVX ve MOVE gibi ek korku ölçüleri.

## [x] G-786: Haber kaydında iki katman: bütün başlıklar genel kayıtta, önemliler önemli kayıtta

**Hedef:** Taranan her başlık temel etiketleriyle (tür, bölge, konu, önemli mi) saklanır; önemli bulunanlar eskisi gibi özetleriyle ayrı kayıtta durur ve ayrıntılı ikinci geçişin girdisi olur.

**Bitme şartı (test):**
- Her başlık genel kayda (`haber-basliklar-YYYY-AA.csv`) bir kez girer; önemli kayıt sadece önemlileri tutar.
- Modelin satır dönmediği başlık türsüz saklanır ve yeniden sorulmaz; hiç geçerli satır olmayan cevapta hiçbir dosya yazılmaz.
- Bir çağrıda en çok `MAX_ITEMS` başlık önemli sayılır; fazlası genel kayıtta kalır. Özeti boş önemli başlığın özeti başlığıdır.
- Genel kayıt ilk başlarken akıştaki başlıklar bir kez yeniden sınıflanır, önemli kaydın eski satırları kopyalanır.
- Arşiv bütün başlıkları tutar; `important` sütunu olmayan eski dosya önemli sayılır; `read(important=True)` sadece önemlileri verir.
- Olay kütüphanesi sadece önemli başlıkları olay sayar.

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/headline_archive.py`, `src/vela/causal/event_pack.py`, ilgili testler

**Kapsam dışı:** Önemli konular için ayrıntılı ikinci geçiş (aktör, yön, büyüklük, etkilenen varlık); Haberler sayfası (G-784).

## [x] G-788: Tarama: çıktı sınırında kesilen model cevabı

**Amaç:** İki katmanlı ilk gerçek tarama "model cevabında hiçbir geçerli satır yok" ile düştü (13.12). Gerçek çalışmada ölçülen neden: bitiş nedeni `MAX_TOKENS`; düşünme 5.865 + cevap 2.312 belirteç = 8.192 sınırı. 100 başlığın cevabı sığmıyor.

**Bitme şartı (test):**
- Başlık kaydı Gemini'den çıktı sınırını `OUTPUT_TOKENS` (≥ 32768) ve düşünme düzeyini `low` ister; diğer kullanımların isteği değişmez.
- Düşünme düzeyini reddeden model (HTTP 400) düzeysiz yeniden sorulur.
- Hiç geçerli satır dönmeyen grup ikiye bölünüp yeniden sorulur; yarılar `MIN_BATCH`'ten küçük kalacaksa hata, hiçbir dosya yazılmaz.
- Hata olursa özet son cevabın bitiş nedenini ve belirteç sayılarını (`answer`) içerir.

**Dokunulacak dosyalar:** `src/vela/research/gemini.py`, `src/vela/causal/headline_log.py`, ilgili testler

**Kapsam dışı:** İstem ve sınıflama kuralları; canlı tarama (`headlines.run`).

## [x] G-791: Onaylanan haber olay türleri (21 yeni tür) ve saklanan başlıkların yeniden sınıflanması

**Amaç:** Yağız (13.12): "önemli olayları bir listeleyelim: seçimler, savaşlar, tutuklamalar, borsa üstünde etkili olanlar; sonra bunları sınıflandıralım." İlk gerçek taramada önemli başlıkların %37'si "diğer" türüne düştü (tür listesinde ticaret anlaşması, zirve, afet, bütçe gibi konular yoktu). Önerilen 21 türü kartla onayladı.

**Bitme şartı (test):**
- Katalogda onaylanan 21 tür vardır (siyaset 6, jeopolitik:teror, ticaret 2, politika 3, finans 3, enerji 1, afet 3, şirket 2); `jeopolitik:secim` yoktur; başlıkların İngilizce ve Almanca çevirisi sözlüktedir.
- Haber sınıflaması `events.news_catalog()` kodlarını kullanır: endeks sıçraması ve GDELT'in bölgeli türleri istemde yoktur.
- Genel kayıttaki eski istem sürümü satırlar tarama sırasında yerinde yeniden sınıflanır (görülme zamanı, tarih, başlık, bağlantı değişmez); çalışma başına ve yaşa göre sınırlıdır; önemli kayıt ve arşiv genel kaydı izler; model hatası yeni başlıkların kaydını durdurmaz.
- Tarihsiz kaynağın ilk görülen listesi kayda girmez, sonradan eklenen başlık girer; eski sürümlerde kayda girmiş ilk listeler yeniden sınıflamada çıkarılır.

**Dokunulacak dosyalar:** `src/vela/causal/events.py`, `src/vela/causal/headline_log.py`, `src/vela/causal/headline_archive.py`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, ilgili testler

**Kapsam dışı:** Aynı olayın başlıklarını birleştirme (sonraki iş); haber türlerinin bölgeyle GDELT geçmişine bağlanması; geçmiş olay arşivleri (UCDP, POLECAT, Wikipedia).

## [x] G-787: Önceden hesaplanmış olay etkileri tablosu (her olay türü × her seri)

**Amaç:** Yağız (13.12): "ilişki istatistiği kısmı için büyük kısmını önceden arşivlemiş ve tamamlamış olalım; çok derin aramalar sadece spesifik hisse düzeyinde istenince yapılır". Her olay türü × her fiyat serisi için olay etkisi ölçümü ayda bir GitHub'da hesaplanır ve `veri-paketi` sürümüne yazılır.

**Bitme şartı (test):**
- En az `step.MIN_SAMPLE` örneği olan her tür, tablodaki her fiyat serisine karşı ölçülür; serinin kendi sert hareketi neden sayılmaz.
- Sayılar `analog.event_effect(permutations=0)` ile aynıdır (oran, taban oran, fark, ortanca, ham p).
- Birden çok süreçle ölçüm tek süreçle aynı tabloyu verir.
- Yazılan dosyalar içerik listesindeki özetle doğrulanır; bozuk dosya okunmaz; içerik aynıysa yeniden yazılmaz.
- `pack_sync.sync` paketi kendiliğinden indirir.

**Dokunulacak dosyalar:** `src/vela/causal/effect_pack.py`, `tests/test_causal_effect_pack.py`, `tests/test_olu_kod.py`

**Kapsam dışı:** Programın tabloyu okuyup göstermesi; VIX rejimine göre koşullu ölçüm; haber olay türleri (yeterli geçmiş birikince).

## [x] G-795: Saatlik başlık arşivi 4 saatlik haber olay kaydı işine katılır (Yağız 13.12)

**Amaç:** Gizli `vela-veri` deposunun GitHub Actions kullanımını aylık 2.000 dk ücretsiz sınırın altına çekmek. Saatlik `haber-arsivi.yml` (son 2 günde ~25 çalışma/gün ≈ 750 dk/ay) kaldırılır; aynı adımlar 4 saatlik `haber-olaylari.yml`'in sonunda çalışır. `kayit/haberler` dalı ve `haberler.csv` biçimi aynı kalır ("Başlıkları güncelle", G-167).

**Bitme şartı (test):**
- Veri tetikleyicisi `haber-arsivi.yml`'i artık başlatmaz; `haber-olaylari.yml`'i de başlatmaz (kendi yedek zamanlaması var).
- vela-veri'de değiştirilen iş akışı öneri dalında elle çalıştırılır ve `kayit/haberler` dalına yazar.

**Dokunulacak dosyalar:** `.github/kontrol/veri_tetik.py`, `.github/kontrol/test_veri_tetik.py`, `src/vela/data/news_sync.py` (sadece açıklama); vela-veri: `haber-arsivi.yml` (silinir), `haber-olaylari.yml`, `sirket-bildirimleri.yml` (açıklama), `README.md`

**Kapsam dışı:** 4 saati 6'ya çekmek ya da sunucuya geçmek (Yağız'ın yedek planı, sorun sürerse).

## [x] G-747: GDELT ticaret ve ekonomik baskı olayları (Yağız 13.12)

**Amaç:** "GDELT ticaret ve gümrük olayları: ticaret savaşlarını ölçmek için, bu sistemleri ekle." Var olan GDELT serileri olayın yerine bakar; ticaret gerilimi iki ülke arasındadır.

**Yapılacaklar:**
- `data/gdelt.py`: `TRADE_CLASSES` (baskı 163 + 1312, gevşeme 085, işbirliği 061) × `PAIRS` (ABD–herkes, ABD–Çin, ABD–AB, Türkiye–herkes; olayın iki tarafının ülkesi). Dosyada `cift_*` sütunları, tabloda `jeopolitik:gdelt_ticaret_<sınıf>_<çift>` (8 seri; günde ortalama 2 olaydan seyrek 4 seri tabloya girmez, `SPARSE`).
- Eski biçimli dosya okunur (ticaret serileri boş), üstüne eklenmez; `bicim` komutu; `gdelt-veri.yml` sütunlar eksikse bütün yılları yeniden doldurur.
- Neden listesi (`propose.POLITICAL`) ve olay türleri (`events`) yeni serileri tanır; `workspace.SCHEMA` 3 (yerel tablo yeniden kurulur).

**Bitme şartı (test):** `tests/test_gdelt.py` (çift sayımı, tablo payı, eski dosya, `bicim`; depodaki dosya yeni sütunları taşır).

**Dokunulacak dosyalar:** `src/vela/data/gdelt.py`, `causal/events.py`, `causal/propose.py`, `causal/workspace.py`, `.github/workflows/gdelt-veri.yml`, `veri/jeopolitik/gdelt.csv` (iş akışı yazar), `veri/jeopolitik/README.md`, testler.

**Kapsam dışı:** Gümrük vergisini yaptırımdan ayırmak (CAMEO'da kodu yok; GKG tema dosyaları gerekir, terabaytlarca indirme).

## [x] G-792: Aynı olayın başlıkları tek olay kimliği alır

**Amaç:** Yağız (13.12): "önemli olayları listeleyelim, sınıflandıralım ve aynı olanları birleştirelim." Aynı olay onlarca başlıkla geliyor (Sırbistan'daki patlama: 2 günde 44 başlık, 18 kaynak); kayıtta hangi başlıkların aynı olayı anlattığı yazmıyordu, günlerce süren olay kütüphanede her gün yeni olay sayılıyordu.

**Bitme şartı (test):**
- Model her başlığa olay anahtarı da yazar; istemde açık olaylar listelenir; kısa anahtar biçiminde olmayan değer saklanmaz.
- Aynı anahtarı alan başlıklar kayıtta (genel ve önemli) aynı olay kimliğini taşır (`YYYYAAGG-anahtar`); sonraki taramada gelen başlık açık olaya katılır; günlerce görülmeyen ya da ömrü dolan olayın anahtarı yeni olay açar.
- Eski satırlar yeniden sınıflanırken olaylarını alır ve yeni başlıklarla aynı olayı paylaşır; etiketi korunan satırın olayı da korunur.
- Olay kütüphanesi kimlikli başlıkları olayın ilk gününe ve çoğunluk türüne yazar; `event` sütunu olmayan eski arşiv dosyası boş kimlikle okunur.

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/event_pack.py`, `src/vela/causal/headline_archive.py`, ilgili testler

**Kapsam dışı:** Programda olayların tek satırda gösterilmesi (Haberler "Akış"); olay düzeyinde önem ve özet; haber türlerinin bölgeyle GDELT geçmişine bağlanması; geçmiş olay arşivleri.

## [x] G-796: Haber taramasını veri tetikleyicisi başlatır (13.12)

**Amaç:** 4 saatlik haber olay kaydı (`haber-olaylari.yml`, gizli `vela-veri`) G-795'te kendi zamanlamasına bırakılmıştı. GitHub zamanlayıcısı işi oluşturulduğu 16:04 UTC'den 21:41'e kadar hiç başlatmadı (17:53 ve 20:23 atlandı); aynı gün `bist-finansal.yml`'in zamanlanmış çalışmaları 13-15 saat geç başladı. Tarama ve ona bağlı resmi kurum başlık arşivi elle başlatılmadıkça güncellenmiyordu.

**Bitme şartı (test):**
- Veri tetikleyicisi `haber-olaylari.yml`'i son başlangıcından 230 dk sonra başlatır; daha yeni bir başlangıç (zamanlayıcı ya da elle) varsa bekler.
- vela-veri'de değiştirilen iş akışı öneri dalında elle çalıştırılır ve yeşil biter.

**Dokunulacak dosyalar:** `.github/kontrol/veri_tetik.py`, `.github/kontrol/test_veri_tetik.py`; vela-veri: `.github/workflows/haber-olaylari.yml` (yedek zamanlama satırı ve "yedek çalışma gerekli mi" adımı kalkar; günde iki yedek zamanlama kalır).

**Kapsam dışı:** Tetikleyici durursa uyarı vermek; taramayı 6 saate çekmek (Yağız'ın yedek planı).

## [x] G-797: UCDP çatışma kayıtlarından günlük can kaybı (geçmiş olay arşivi) (13.12)

**Amaç:** Yağız (13.12): geçmiş olay arşivleri olay kütüphanesine eklensin (UCDP, POLECAT/ICEWS, Wikipedia güncel olaylar; ACLED değil). İlki UCDP: 1989'dan beri insan eliyle kodlanmış ölümlü çatışma olayları (CC BY 4.0). Olay kütüphanesinde çatışma geçmişi şimdiye kadar sadece GPR (gazete sayımı) ve GDELT'ten (2015'ten beri, makine kodlaması) geliyordu.

**Bitme şartı (test):**
- Kaynak sayfasından en yeni kesin dosya ve aday dosyalar bulunur; kayıtlar son olası gününe yazılır, tarihi haftadan belirsiz kayıt alınmaz; aday dosyadan sadece kesin dosyadan sonra başlayan olaylar eklenir.
- Dosya her takvim günü ve kapsam (dünya, Türkiye, Orta Doğu, Rusya–Ukrayna) için olay sayısı ve can kaybı taşır; seri bir olayın başladığı son günde biter; bozuk, kısa ya da eski kaynak dosyayı değiştirmez.
- Hizalı tabloya günlük ortalama can kaybı girer (hafta sonu pazartesiye; dosyanın bittiği günden sonrası boş); seyrek Türkiye serisi tabloya girmez.
- Olay kütüphanesi serinin uç günlük sıçramalarını `jeopolitik:can_kaybi_<kapsam>` olayı yapar (günlük can kaybı 10'dan azsa değil); bu türler haber sınıflamasına, zincirde neden adaylarına ve aynı gün ölçümüne girmez.
- Depodaki gerçek dosya tutarlıdır (gün atlanmamış, bilinen günler yerinde, son ay eksik günlerle bitmiyor).

**Dokunulacak dosyalar:** `src/vela/data/ucdp.py` (yeni), `src/vela/data/panel.py`, `src/vela/causal/events.py`, `src/vela/causal/sameday.py`, `src/vela/causal/workspace.py`, `src/vela/web/static/i18n/*.json`, `.github/workflows/makro-veri.yml`, `veri/jeopolitik/ucdp.csv` (yeni), `veri/jeopolitik/README.md`, ilgili testler

**Kapsam dışı:** POLECAT/ICEWS ve Wikipedia güncel olaylar arşivleri; UCDP'nin "olay günü birlikte hareket" ölçümüne girmesi; ülke düzeyinde seriler; haber türlerinin bölgeyle bu geçmişe bağlanması.

## [x] G-798: Wikipedia "Güncel olaylar" sayfalarından sınıflanmış olay kaydı (Yağız 13.12)

**Amaç:** Yağız'ın onayladığı geçmiş olay arşivlerinin ikincisi (UCDP'den sonra). Haber olay kaydı 13.12.2026'da başladı; nadir olay türlerinin (darbe, temerrüt, seçim, banka batması) geçmişi yok. Wikipedia'nın günlük "Güncel olaylar" sayfaları 2002'den beri elle derlenmiş, tarihli olay cümleleri verir.

**Yapılanlar:**
- `data/wiki_events.py`: sayfaları MediaWiki API'sinden toplu okur (istek başına 50 sayfa), maddelere ayırır (`{day, category, topics, text, links, sources}`), ölçer (`olc`). Ölçüm (13.12): 2002-01-01 … 2026-12-12 arasında 8.967 sayfa, 121.020 madde (2005'ten 115.717; 2015'ten 66.825), yaklaşık 20 milyon karakter.
- `causal/wiki_log.py`: her günün maddelerini **bir kez** haber olay türlerine (tür, bölge, önemli mi) çevirir; yıllık `wiki-olaylar-YYYY.parquet` dosyaları ve `wiki-olaylar-liste.json` (özetler, kayıttaki günler, kaydın ilk günü). Çağrı sayısı ve süre sınırı, 4 eşzamanlı çağrı, 40 çağrıda bir kayıt, 3 hatada durma; kayıttaki gün yeniden sorulmaz.
- vela-veri: `wiki-olaylar.yml` (elle başlatılan ilk doldurma ve haftalık ek; kayıt `veri-paketi` sürümünde).

**Bitme şartı (test):** `tests/test_wiki_events.py` (14), `tests/test_causal_wiki_log.py` (21): sayfa biçimleri (başlıklı, başlıksız, konu başlığı, şablon, HTML varlığı), toplu okuma ve devam cevabı; istem ve cevap, günün bir kez sınıflanması, yerleşmemiş günlerin beklemesi, çağrı ve süre sınırı, hata veren çağrının günlerinin beklemesi, kapsamın hatırlanması, büyük ölçüde eksik cevabın reddi, özeti tutmayan dosyanın reddi ve listeden ileride kalan yıl dosyasının onarımı.

**Dokunulacak dosyalar:** `src/vela/data/wiki_events.py`, `src/vela/causal/wiki_log.py`, `.github/workflows/wiki-olaylar.yml` (ölçüm), testler, `tests/test_olu_kod.py` (izinli modül); vela-veri `.github/workflows/wiki-olaylar.yml`.

**Kapsam dışı:** Kaydın olay kütüphanesine girmesi (G-799); maddelerin programda gösterilmesi; 2002–2004 (fiyat geçmişinin çoğu 2005'te başlar).

## [x] G-800: Gemini kullanılamazken haber taraması hemen durur ve başlıkları bekletir (18.12)

**Amaç:** 16.12 01:23 UTC'den beri 4 saatlik haber taraması her çalışmada hata veriyor. Neden (18.12, gizli depoda anahtarla tek istek): Gemini projesinin aylık harcama sınırı dolmuş; her model HTTP 429 ve "Your project has exceeded its monthly spending cap" döner, ayrıntı alanı yoktur. İstemci bunu dakikalık kota sanıp 8 kez 62 sn bekliyordu (çalışma başına yaklaşık 10 dk, günde yaklaşık 60 Actions dakikası) ve sonunda "Gemini birkaç denemede cevap vermedi" diyordu. Bu sürede başlıklar sınıflanmadı; akıştan düşenler kayboldu.

**Yapılanlar:**
- `research/gemini.py`: 429 cevabında harcama sınırı geçiyorsa (`CAP_WORDS`) beklenmez; sınır projenin olduğu için aynı anahtarın kalan modelleri de denenmez, başka anahtar varsa ona geçilir, yoksa `QuotaExhausted` ("aylık harcama sınırı doldu").
- `causal/headline_log.py`: model kullanılamıyorsa (`update(unavailable=...)`; gerçek çalışmada `QuotaExhausted` ve art arda denemelerde cevap alınamayınca `Unreachable`) model çalışmada bir kez denenir, sınıflanamayan yeni başlıklar genel kayda bekleyen olarak yazılır (`prompt_version` = `WAITING`) ve görülmüş sayılır. Model dönünce eski sürüm satırlarını yeniden sınıflayan yol (`_reclassify`) onları ilk görülme zamanlarıyla sınıflar. Özette `waiting` ve `model_error`; iş kırmızı biter, dosyalar yine kaydedilir.

**Bitme şartı (test):** `tests/test_research_gemini.py` (3 yeni): sınır cevabında tek istek ve bekleme yok; öteki anahtara geçiş; art arda cevapsız denemelerin ayrı hata türü. `tests/test_causal_headline_log.py` (7 yeni): üçüncü takvim ayındaki bekleyenin sınıflanması, başlıkların beklemesi ve sonradan sınıflanması, çalışma başına tek deneme ve tek kayıt, sınırdan önce sınıflanan grupların korunması, öteki hataların eski kuralda kalması, gerçek istemciyle uçtan uca (tek istek, arşive giriş), işin kırmızı kalması.

**Dokunulacak dosyalar:** `src/vela/research/gemini.py`, `src/vela/causal/headline_log.py`, testleri. Ek (görev dışı, testler yeşil olsun diye): `src/vela/data/finansal_gece.py`. Güncelleme zamanı `load`'ın yazdığı gerçek saat yerine çalışmanın saati (`now`) oldu; `tests/test_finansal_gece.py`'nin iki testi 18.12.2026'dan beri ana dalda da düşüyordu (test 25.12.2026'yı "sonra" sayıyor, kayıt gerçek saatle damgalanınca 7 günden yeni görünüyordu).

**Kapsam dışı:** Sınırın yükseltilmesi (Yağız, AI Studio); 16–18.12 arasında akıştan düşmüş başlıklar (geri getirilemez); Wikipedia kaydında bekletme (günler zaten kayıtta olmadığı için sonraki çalışmada yeniden sorulur).

## [x] G-801: POLECAT olay kayıtlarından günlük siyasi olay sayıları olay kütüphanesinde (Yağız 13.12)

**Amaç:** Yağız'ın onayladığı geçmiş olay arşivlerinin üçüncüsü (UCDP ve Wikipedia'dan sonra). Lisans denetimi: ICEWS ticari kullanıma kapalı (alınmadı); POLECAT CC0 ama 2024 ortasında donmuş. Yağız'ın kararı (13.12, kart): "Yine de ekle (2018–2024)".

**Yapılanlar:**
- `data/polecat.py`: Harvard Dataverse'teki yedi yıl dosyasını (1,2 GB) okur, olayları tekilleştirir, günlük sayıları `veri/jeopolitik/polecat.csv`'ye yazar (2018-01-01 … 2024-06-29; 2.231.756 olay, 1.728.039'u İngilizce; 6 sınıf × 4 kapsam, sadece İngilizce olaylar sayılır).
- Hizalı tabloda altı seri (`jeopolitik:polecat_<sınıf>_<kapsam>`, binde pay; tablo sürümü 5) ve olay kütüphanesinde altı tür (`jeopolitik:polecat_…`, başlıkta "(POLECAT)"): çatışma (dünya, Orta Doğu, Rusya–Ukrayna), protesto (dünya, Orta Doğu), baskı (Rusya–Ukrayna). Gerçek dosyadan 222 olay günü (tür başına 34–40).
- Olay günü birlikte hareket ölçümüne ve zincir aramasının neden listesine girmez (kayıt donmuş); haber sınıflamasının türü değildir.
- `polecat-veri.yml`: dosyayı kaynaktan yeniden kurar, ölçer ve depodaki dosyayla karşılaştırır (modül değişince öneride).

**Bitme şartı (test):** `tests/test_polecat.py` (8): satır okuma, yıl dosyaları arasında tekillik, kapsam ve sınıf sayıları (İngilizce, mahkûmiyet hariç), dosyanın kurulması ve ölçümü, bozuk kaynakta yazmama, payların hafta sonuyla birlikte hesaplanması ve az olaylı satırın boş kalması, seçilmiş altı seri, depodaki dosyanın tutarlılığı. `tests/test_panel.py`, `tests/test_causal_events.py`, `tests/test_causal_sameday.py`, `tests/test_causal_propose.py`: tabloya giriş, olaylar ve vekil notu, aynı gün ölçümüne ve neden listesine girmeme.

**Dokunulacak dosyalar:** `src/vela/data/polecat.py`, `src/vela/data/panel.py`, `src/vela/causal/events.py`, `src/vela/causal/sameday.py`, `src/vela/causal/workspace.py` (tablo sürümü), `veri/jeopolitik/polecat.csv`, `veri/jeopolitik/README.md`, `.github/workflows/polecat-veri.yml`, iki sözlük, testler.

**Kapsam dışı:** Elenen 18 seri (dosyada durur); öteki dillerdeki olaylar; haber türlerinin bölgeyle bu geçmişe bağlanması; POLECAT ile GDELT sıçramalarının tek "doğrulanmış olay" türünde birleştirilmesi.

## [x] G-784: Haberler sayfasında Akış ve Arşiv bölümleri (Yağız 13.12)

_18.12: "Haber arşivi" sekmesi olarak yapıldı; en yeni üstte olduğu ve "Sadece önemli" süzgeci olduğu için ayrı "Akış" bölümü gerekmedi. Yağız 18.12: satırın içi (özet, aynı olayın başlıkları) şimdilik açılmaz._

**Hedef:** Haberler sayfasında "Akış" bölümü sınıflanmış haberleri en yeniden eskiye gösterir; "Başlıklar" bölümü arşiv olur ve bütün haber olay arşivine (`headline_archive.read`) tarih, bölge, olay türü, kaynak ve kelime süzgeciyle ulaşılır. Bölüm günde bir kendiliğinden, ayrıca düğmeyle yenilenir.

**Bitme şartı (test):**
- Akış en yeni satırı üstte gösterir; süzgeçler satır sayısını değiştirir (tarayıcı testi).
- Arşiv yokken sayfa nedenini yazar (anahtar yok / henüz indirilmedi).

**Dokunulacak dosyalar:** `src/vela/web/news_api.py`, haber sayfasının JS ve HTML dosyaları, ilgili testler

**Kapsam dışı:** Olay türlerinin neden olarak ölçülmesi (G-782).

## [x] G-802: Haber arşivinde tarama sağlığı: kaynak durumu, boşluk kaydı, geri okuma, küçülme koruması (Yağız 18.12)

**Amaç:** Yağız 18.12: bozuk ya da sessiz akış kendiliğinden yakalansın; "arşivde eksilme, artma, birleştirme dışında eklememiz gereken bir şey varsa yapalım". Kayıt dalındaki 40 tarama özetinden ölçülen: Middle East Eye okunabilen 21 taramanın 13'ünde düştü ama hiçbir yerde "sürekli bozuk" görünmedi; tarama 16.12 01:32 – 18.12 11:37 arası 16 kez hata verdi ve 18.12 12:23 taraması sadece 48 saat geriye okudu (15.12 23:01 – 16.12 12:23 arası hiç yok; dönemin tamamında beklenen yaklaşık 4.860 başlığın 1.453'ü var). Bu dönem hiçbir dosyada işaretli değildi.

**Yapılanlar:**
- `causal/scan_health.py` (yeni): kaynak başına okuma geçmişi ve durum (`hata`: 24 saattir okunamıyor; `aksak`: son 30 okumanın en az üçte biri hatalı; `sessiz`: sınırından uzun süredir yeni başlık yok; `tasma`: dolu liste iki tarama arasında tümüyle yenileniyor), boşluk kaydı (15–18.12 kesintisi elle yazılı; 12 saati aşan her ara eklenir), tarama günlüğü (çalışma başına satır).
- `causal/headlines.py`: `collect` kaynak başına okuma raporu verir ve pencere parametre alır.
- `causal/headline_log.py`: tamamlanan tarama durumu ve boşluğu yazar (özette `health`, `gaps`, `gap`, `window_hours`); önceki tamamlanan taramadan beri 24 saatten uzun süre geçtiyse pencere "kesinti + 24 saat"e genişler (en çok 14 gün) ve yüklenen genel kayıttaki başlıklar da görülmüş sayılır; `--pencere` elle geri okuma; her çalışma günlüğe yazılır.
- `causal/headline_archive.py`: içerik listesinde `status` anahtarı (sorunlu kaynaklar, boşluklar; program veri paketiyle indirir); `allow_shrink` verilince bir ay listedekinden fazla küçülecekse hiçbir dosya yazılmaz (`Shrunk`), iş kırmızı biter; izin, kayıttan bilerek çıkarılan ve henüz arşive işlenmemiş satır sayısıdır (durum dosyasında `drops`); `--kucult` bilerek küçültme.

**Bitme şartı (test):** `tests/test_causal_scan_health.py` (11 yeni): dört durumun kuralları ve sınırları, sorun listesi, durum dosyası, boşluk kaydı, günlük, program özeti. `tests/test_causal_headlines.py` (1): okuma raporu ve geniş pencere. `tests/test_causal_headline_log.py` (6): sürekli okunamayan akışın özete çıkması, basın ve resmi kaynak sessizlik sınırı, beş günlük aradan sonra geri okuma + boşluk satırı + çift kayıt olmaması, elle pencere, `main`'in günlüğü, pencereyi ve küçülme korumasını uygulaması, bilerek çıkarılan satır izninin arşiv yazılana kadar taşınması. `tests/test_causal_headline_archive.py` (3): küçülme koruması, `status` anahtarının programa ulaşması, zamanlanmış arşivin durumu yazması.

**Dokunulacak dosyalar:** `src/vela/causal/scan_health.py`, `src/vela/causal/headlines.py`, `src/vela/causal/headline_log.py`, `src/vela/causal/headline_archive.py`, testleri; gizli depoda `haber-olaylari.yml` (yeni dosyaların kaydı, `pencere` ve `kucult` girdileri).

**Kapsam dışı:** Durumun programda gösterilmesi (G-803); istatistiklerin boşluk günlerini ayırması (G-804); arşivin GitHub dışında ikinci kopyası (gerekçe `KARARLAR.md`); Wikipedia kaydının ikinci kopyası (doldurma sırasında).

## [x] G-805: Strateji fikirleri endeksin kendisinde test edilebilir

**Hedef:** "Test edilecek semboller" kutusunda ayrı bir "Endeksin kendisi (tek sembol)" grubu vardır; seçilince fikirler listenin hisseleri yerine endeksin kendisinde (NASDAQ100 → ^NDX, BIST30 → XU030.IS …) test edilir ve al-tut endeksi alıp tutmaktır (Yağız 18.12: "endeks için denediğimiz ayrı bi yer olsun seçenek olsun").

**Bitme şartı (test):**
- `GET /api/research/universes` her listenin endeksini verir (`index`; endeksi olmayan listede None).
- `POST /api/research/start` `on_index: true` ile sadece endeks sembolünü test eder; oturum adı "NASDAQ100 endeksi (^NDX)"; endeksi olmayan listede 400.
- Sayfada ayrı grup, seçilince not görünür, seçim saklanır; varsayılan (BIST30 hisseleri) değişmez.

**Dokunulacak dosyalar:** `src/vela/web/research_api.py`, `src/vela/web/static/js/research-symbols.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/{en,de}.json`, `tests/test_research_api.py`, `tests/tarayici/test_arastirma.py`

**Kapsam dışı:** ETF'ler (QQQ, SPY: sembol listesinde yok), temettü dahil (toplam getiri) endeks, S&P 100 endeksi (^OEX listede yok).

## [x] G-806: Strateji fikirleri varlık türüne göre sabit sepette test edilir

**Hedef:** "Test edilecek semboller" kutusunda "Varlık türüne göre (sabit sepet)" grubu vardır: Endeksler, Emtialar, Vadeliler. Sepetler sabittir; bugünkü endeks üyelerini geçmişe taşıma yanılgısı (2000'de endekste olmayan NVDA'nın baştan sayılması) yoktur. Hisse listesi seçiliyken bu iyimserlik yazılır (Yağız 18.12: "endeks içine değil de bu tabloyu hisse, endeks, emtia ve vadeliler bazlı test etmeli").

**Bitme şartı (test):**
- `GET /api/research/asset-types` üç sepeti verir; Endeksler'de VIX, dolar endeksi ve `=F` yok; Vadeliler'de sadece `=F` (emtia + ES/NQ/YM/RTY).
- `GET /api/research/universes` her liste için `stocks` verir.
- `POST /api/research/start` `asset_type` ile sepetin tamamını test eder; oturum adı "Endeksler (N sembol)"; bilinmeyen tür 400.
- Sayfada ayrı grup; hisse listesinde NVDA uyarısı, sepette vade notu; seçim saklanır.

**Dokunulacak dosyalar:** `src/vela/web/research_api.py`, `src/vela/web/static/js/research-symbols.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/{en,de}.json`, `veri/semboller.csv` (ES=F, NQ=F, YM=F, RTY=F), `tests/test_research_api.py`, `tests/tarayici/test_arastirma.py`

**Kapsam dışı:** Vade geçişi düzeltilmiş (back-adjusted) vadeli serileri, kaldıraç/teminat hesabı, döviz sepeti, geçmiş üyelikle (point-in-time) hisse listesi.

## [x] G-807: Kayıtlı stratejiyi sanal portföyde takibe al

**Hedef:** Strateji fikirleri → Kayıtlı stratejiler tablosundan bir strateji tek düğmeyle kağıt işlem kaydına girer ve açık takiplerin sonucu aynı sayfada görünür.

**Bitme şartı (test):**
- `POST /api/paper` `{"strategy", "discovery": true}` stratejiyi kodundaki keşif listesiyle takibe alır; keşif listesi yoksa 400
- Aynı strateji aynı listede açık takipteyse 409; başka listede ya da durdurulduktan sonra yeniden alınabilir
- `paper.summary` aynı kayıtlı günlerde al-tut getirisini (`bench_return`) verir; kayıt yokken `None`
- Tarayıcı: satırdaki "Takibe al" → tablonun altındaki özette başlangıç, liste, gün, getiri, al-tut, fark; "Durdur" takibi kapatır

**Dokunulacak dosyalar:** `src/vela/forward/paper.py`, `src/vela/web/paper_api.py`, `src/vela/web/static/js/research-saved.js`, `src/vela/web/static/js/research.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/*.json`, `tests/test_paper.py`, `tests/tarayici/test_kagit_islem.py`

**Kapsam dışı:** 12.12'de kaldırılan İleri test / kağıt işlem ekranını geri getirmek; takip ayrıntı sayfası.

**Örnek girdi → çıktı:** "Takibe al" (keşif listesi Emtia) → özet satırı `Keşifli · Emtia · 02.11.2026 · 0 · – · – · –`

## [x] G-808: Yapay zekâ denemesinin maliyetini ölç

**Hedef:** Her araştırma oturumunun model isteği sayısı ve tahmini USD maliyeti, cevaplardaki belirteç sayılarından hesaplanıp görünür.

**Bitme şartı (test):**
- `GeminiProposer` her cevabın `usageMetadata`'sından girdi, çıktı ve düşünme belirteçlerini model bazında toplar (sahte cevapla)
- Fiyat tablosu tek yerde (model → 1 milyon belirteç başına USD; kaynak ve tarih yorumda); tabloda olmayan model için maliyet `None` ("bilinmiyor"), ücretsiz anahtarla yapılan istek 0
- Toplamlar oturum kaydına yazılır; Strateji fikirleri durum satırında "Model istekleri N · tahmini ≈ X ¢" görünür (tarayıcı testi)

**Dokunulacak dosyalar:** `src/vela/research/cost.py` (yeni, fiyat tablosu), `src/vela/research/gemini.py`, `src/vela/research/session.py`, `src/vela/research/store.py`, `src/vela/web/static/js/research.js`, i18n, `tests/tarayici/sunucu.py`, testler

**Kapsam dışı:** İstek sayısını azaltmak (G-811); haber taramasının maliyeti.

**Örnek girdi → çıktı:** 2 istek, gemini-3.8-flash, 10 000 girdi + 4 000 çıktı belirteci → "Model istekleri 2 · tahmini ≈ X ¢" (X tablodan)

## [x] G-809: Yapay zekâsız aday kaynağı: hazır şablon taraması

**Hedef:** Dil modeli çağırmayan bir öneren, hazır şablonların (13; istekte 14 yazıyordu) parametre varyasyonlarını aday olarak üretir.

**Bitme şartı (test):**
- `research/template_scan.py` `Proposer` arayüzünü uygular; her parametre için alt sınır–varsayılan ortası, varsayılan, varsayılan–üst sınır ortası: en çok 3 değer, hepsi sınırların içinde
- Geçersiz kombinasyon (kısa ortalama ≥ uzun ortalama vb.) ve tekrar üretilmez
- Değerlendirme, deneme sayımı (`source` "sablon") ve final kuralı mevcut sistemle aynı
- 40 adaylık oturum hiç ağ isteği yapmadan biter (ağ engellenmiş testte)

**Dokunulacak dosyalar:** `src/vela/research/template_scan.py`, `src/vela/research/session.py`, `src/vela/research/store.py` (oturumun `source` sütunu), `src/vela/web/research_api.py` (`source: "sablon"`; ölü kod testi modülün bir giriş noktasından kullanılmasını ister), `tests/test_sablon_taramasi.py`, `tests/test_research_api.py`

**Kapsam dışı:** Formda seçim (G-810).

**Örnek girdi → çıktı:** `TemplateProposer().propose("", [], 5)` → 5 geçerli, birbirinden farklı şablon kodu

## [x] G-810: Strateji fikirleri formunda aday kaynağı seçimi

**Hedef:** Kullanıcı "Yapay zekâ (Gemini)" ile "Yapay zekâsız: hazır şablonlar (ücretsiz)" arasında seçer. Önce G-809 bitmeli.

**Bitme şartı (test):**
- Şablon seçiliyken Gemini anahtarı istenmez; oturum anahtarsız başlar ve biter
- Aday tablosunda her adayın kaynağı etiketle görünür
- Seçim saklanır (sayfa yenilenince aynı kalır)

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/research.js`, `src/vela/web/static/css/app.css` (etiket), i18n, `tests/tarayici/test_arastirma.py` (sunucu tarafı `source: "sablon"` G-809'da geldi)

**Kapsam dışı:** Yeni ekran.

**Örnek girdi → çıktı:** Kaynak "hazır şablonlar", anahtar yok → oturum "bitti", adaylar "Şablon" etiketli

## [x] G-811: Yapay zekâ oturumunda istek sayısını azalt

**Hedef:** 40 adaylık bir oturum 8 yerine en çok 4 model isteğiyle biter; hiçbir aday kaybolmaz. Önce G-808 bitmeli.

**Bitme şartı (test):**
- İstek başına aday sayısı varsayılan 10, 5–10 arası ayarlanabilir
- Önerme isteğinde düşünme düzeyi "low"; reddeden modelde düzeysiz
- Cevap çıktı sınırına takılırsa (`finishReason` MAX_TOKENS) grup ikiye bölünüp yeniden sorulur (G-788 yöntemi); aday kaybolmaz
- 40 adaylık oturum sahte modelle en çok 4 istek
- Durum satırında hatalı aday oranı (karşılaştırma için)
- Gerçek oturum ölçümü G-812'ye ayrıldı (Yağız'ın anahtarı ve bilgisayarı gerekir)

**Dokunulacak dosyalar:** `src/vela/research/gemini.py`, `src/vela/research/session.py`, `src/vela/web/research_api.py`, `src/vela/web/static/js/research.js`, `src/vela/web/static/index.html`, i18n, `tests/test_istek_azaltma.py`, `tests/test_research_api.py`, `tests/tarayici/test_arastirma.py`, `ILERLEME.md`

**Kapsam dışı:** Haber taramasının istekleri.

**Örnek girdi → çıktı:** bütçe 40, istek başına 10 → 4 istek

## [x] G-813: Haber taraması ve Wikipedia kaydı ayrı Gemini anahtarıyla çalışır; aylık harcama tahmini ve %80 uyarısı (Yağız 18.12)

**Hedef:** Haber taraması ve Wikipedia olay kaydı, strateji fikirlerinden ayrı bir Google projesinin anahtarını kullanır (anahtarı Yağız açar, koda yazılmaz); her çalışmanın belirteç sayısından ayın tahmini harcaması çıkar ve sınırın %80'ine gelince iş kırmızı biter.

**Bitme şartı (test):**
- Çalışmanın belirteçleri (istek, girdi, çıktı, düşünme) ve tahmini maliyeti deftere satır olarak eklenir; maliyet anahtarın adı ne olursa olsun ücretli fiyatla hesaplanır; Wikipedia işinde bütün işçilerin belirteçleri toplanır
- Ayın toplamı iki işin defterinden hesaplanır; başka ayın satırı sayılmaz; olmayan defter atlanır
- Tahmin sınırın %80'ine ulaşınca özet uyarı taşır ve iş kırmızı biter (dosyalar yine yazılır); altında ya da sınır verilmemişken uyarı yoktur
- Fiyatı tabloda olmayan model sıfır sayılmaz: uyarı çıkar; fiyat eklenince eski satırlar da fiyatlanır
- Anahtar yokken haber taraması akışları yine okur, başlıkları bekleyen olarak saklar ve kırmızı biter (çıkış kodu 2)

**Dokunulacak dosyalar:** `src/vela/research/spend.py` (yeni), `src/vela/causal/headline_log.py`, `src/vela/causal/wiki_log.py`, `tests/test_research_spend.py` (yeni), `tests/test_causal_headline_log.py`, `tests/test_causal_wiki_log.py`, `BACKLOG.md`, `KARARLAR.md`, `ILERLEME.md`; vela-veri: `haber-olaylari.yml`, `wiki-olaylar.yml`

**Kapsam dışı:** Batch ve Flex (G-814, G-815); anahtarın ve Google'daki sınırın açılması (Yağız); strateji fikirlerinin anahtarı (değişmez).

**Örnek girdi → çıktı:** ayın defteri 8 $, sınır 10 $ → özet `spend.warning` "… 8.00 $, sınır 10.00 $ (%80) …", çıkış kodu 1

## [x] G-814: Haber taraması Flex katmanında çalışır (Yağız 18.12)

**Hedef:** 4 saatlik haber taramasının istekleri Gemini'nin Flex katmanında gider (Yağız'ın notu: yarı fiyat, cevap dakikalar içinde; `service_tier`). Alanın doğru değeri ve destekleyen modeller işe başlarken resmi belgeden doğrulanır. Önce G-813 bitmeli.

**Bitme şartı (test):**
- Haber taramasının isteğinde katman alanı vardır; strateji fikirlerinin isteklerinde yoktur (`tests/test_research_gemini.py::test_flex_tier_is_sent_only_when_asked_and_gets_a_longer_wait`, `tests/test_causal_headline_log.py::test_main_runs_the_scan_on_the_asked_tier_with_a_time_budget_and_reports_both`)
- Flex isteği reddedilirse tam fiyatlı istek gönderilmez: kalan başlıklar bekleyen olarak yazılır (G-800) ve neden özete girer (`test_refused_flex_request_is_retried_a_few_times_and_never_sent_at_full_price`, `test_flex_answer_that_does_not_arrive_in_time_is_not_asked_again`, `test_model_that_refuses_the_flex_tier_is_skipped_not_asked_without_it`, `tests/test_causal_headline_log.py::test_refused_flex_scan_sends_no_full_price_request_and_the_headlines_wait`)
- Özet ve harcama defteri satırı katmanı ve belirteç sayılarını taşır; maliyet katmanın fiyat çarpanıyla hesaplanır (çarpan fiyat tablosunda, kaynağıyla) (`tests/test_research_spend.py::test_tier_factor_is_in_the_price_table_with_its_source`, `::test_rows_keep_the_tier_of_the_requests_and_price_them_with_its_factor`)
- Ek (Actions dakikası için): bir taramada modele ayrılan süre sınırlıdır; her isteğin bekleme süresi kalanla sınırlanır, süre dolunca istek gönderilmez (`test_time_budget_bounds_every_wait_and_stops_new_requests_when_it_runs_out`)

**Dokunulacak dosyalar:** `src/vela/research/gemini.py`, `src/vela/research/cost.py`, `src/vela/research/spend.py`, `src/vela/causal/headline_log.py`, `src/vela/causal/scan_health.py` (tarama günlüğüne iki sütun), ilgili testler; vela-veri: `haber-olaylari.yml`

**Kapsam dışı:** Batch (G-815); Wikipedia kaydı.

**Örnek girdi → çıktı:** `python -m vela.causal.headline_log --klasor kayit --katman flex`, Flex üç denemede 503 → özet `waiting` > 0, `model_error` "Unreachable: Flex katmanı isteği kabul etmedi (HTTP 503); tam fiyata düşülmedi, iş bekliyor.", `tier` "flex", çıkış kodu 1

## [x] G-815: Wikipedia doldurması Batch API ile sınıflanır (Yağız 18.12)

**Hedef:** Wikipedia kaydının doldurması (2005'ten bugüne ≈ 1.160 istek) Gemini Batch API ile yapılır (Yağız'ın notu: yarı fiyat, sonuç en geç 24 saatte): bir çalışma işleri gönderir, sonraki çalışmalar cevapları toplar. Görev boyu yüzünden bekleyen başlıkların batch'i G-821'e ayrıldı. Önce G-813 bitmeli.

**Bitme şartı (test):**
- Gönderilen batch işinin adı ve kapsadığı günler kaydın yanındaki dosyaya yazılır; cevap gelmeden yeniden çalışan iş (batch ya da eşzamanlı) aynı günleri ikinci kez göndermez (`tests/test_causal_wiki_log.py::test_submitted_batch_job_is_recorded_and_its_days_are_not_asked_again`, `::test_batch_jobs_are_small_and_a_run_sends_at_most_the_asked_number`, `::test_refused_submission_leaves_the_days_waiting_and_says_why`)
- Cevap toplanırken mevcut kurallar aynen geçerlidir: özeti tutmayan dosya reddedilir, kayıttaki gün yeniden sorulmaz, etiketsiz oranı %10'u geçen gün yazılmaz ve yeniden gönderilir (en çok 2 kez) (`::test_batch_answers_are_stored_by_the_same_rules_and_the_job_leaves_the_list`, `::test_group_with_too_many_unlabelled_items_is_not_stored_and_is_sent_again_a_limited_number_of_times`, `::test_failed_tries_are_counted_per_day_so_regrouping_does_not_reset_or_spread_them`, `::test_answer_for_a_page_that_changed_after_sending_is_dropped`)
- Yarıda kalan batch işinde (kısmen tamamlanan, süresi dolan, iptal edilen, durumu okunamayan) tamamlanan satırlar yazılır, kalanı yeniden gönderilir (`::test_dead_or_partial_batch_job_keeps_what_finished_and_the_rest_is_sent_again`, `::test_job_whose_status_or_pages_cannot_be_read_stays_in_the_list_and_is_billed_once`)
- Harcama defteri satırı katmanı "batch" ve o katmanın fiyat çarpanını taşır (`::test_main_in_batch_mode_collects_then_sends_and_records_the_spend_at_the_batch_price`, `tests/test_research_batch.py::test_tokens_of_answered_requests_are_priced_at_the_batch_factor`)
- Batch istemcisi belgedeki iki cevap biçimini ve sonuç dosyasını okur; reddedilen gönderimi adlandırır, yeniden denemez (`tests/test_research_batch.py`, 13 test)

**Dokunulacak dosyalar:** `src/vela/research/batch.py` (yeni), `src/vela/research/gemini.py` (istek gövdesi ortak işleve alındı), `src/vela/research/cost.py`, `src/vela/causal/wiki_log.py`, `tests/test_research_batch.py` (yeni), `tests/test_causal_wiki_log.py`, `tests/test_olu_kod.py` (izin satırı); vela-veri: `wiki-olaylar.yml`

**Kapsam dışı:** Bekleyen başlıklar (G-821); 4 saatlik canlı tarama (G-814); nadir türlere ikinci soru (G-818).

**Örnek girdi → çıktı:** `python -m vela.causal.wiki_log --klasor wiki --batch gonder --bas 2005-01-01` → özet `sent.jobs` 24, `sent.requests` ≈ 1.160; ertesi gün `--batch topla` → `collected.jobs` 24, yıl dosyaları yazılır, defter satırı `tier` "batch"

## [x] G-821: Bekleyen ve eski sürüm başlıklar Batch API ile yeniden sınıflanır (Yağız 18.12)

**Hedef:** Haber taramasında bekleyen (G-800) ve eski istem sürümünde kalan başlıklar canlı isteklerle değil Gemini Batch API ile sınıflanır (yarı fiyat): bir tarama işi gönderir, sonraki taramalar cevabı toplar. Yeni başlıklar Flex'te kalır (G-814). Önce G-815 bitmeli (batch istemcisi `research.batch`).

**Bitme şartı (test):**
- Gönderilen işin adı ve kapsadığı satırlar kayıt dalındaki bir dosyaya yazılır; cevap gelmeden çalışan tarama aynı satırları ne batch'e ne canlı isteğe gönderir (`tests/test_causal_headline_log.py::test_waiting_headlines_go_to_a_batch_job_and_are_asked_neither_live_nor_twice`, `::test_large_backlog_is_split_into_jobs_and_a_scan_sends_a_limited_number`)
- Cevap toplanırken satırlar canlı yoldaki kurallarla yazılır (tür listesi, olay anahtarı, istem sürümü); cevabı gelmeyen ya da ölen işin satırları bekleyen olarak kalır ve yeniden gönderilir (`::test_batch_answers_are_written_by_the_live_rules_and_counted_once`, `::test_dead_batch_job_leaves_the_rows_waiting_and_they_are_sent_again`, `::test_answer_to_an_older_prompt_version_is_dropped_and_the_rows_are_sent_again`, `::test_rows_left_unanswered_twice_by_batch_are_asked_live`)
- Batch gönderimi reddedilirse (sıra dolu, harcama sınırı) tam fiyatlı ya da Flex istek gönderilmez; satırlar bekler ve neden özete girer (`::test_refused_batch_submission_sends_no_live_request_and_says_why`, `::test_unreadable_batch_list_stops_reclassification_but_not_the_scan`)
- İş listesi taramayı ve satırları kilitlemez: adı bozulmuş iş ölü sayılır ve satırları yeniden gönderilir; satırları bu arada sınıflanmış iş sessizce listeden çıkar; Batch servisine ulaşılamıyorsa tarama bir kez dener, yeni iş göndermez (`::test_job_with_a_name_that_can_never_be_read_is_dropped_and_its_rows_are_sent_again`, `::test_job_whose_rows_were_classified_meanwhile_is_dropped_quietly`, `::test_unreachable_batch_service_is_asked_once_per_scan_and_nothing_is_sent`, `tests/test_research_batch.py::test_bad_job_name_has_its_own_error_type_but_an_unparsable_status_does_not`; Wikipedia kaydında aynısı: `tests/test_causal_wiki_log.py::test_job_with_a_name_that_can_never_be_read_is_dropped_and_its_days_are_sent_again`, `::test_unreachable_batch_service_is_asked_once_per_run`)
- Harcama defteri satırı katmanı "batch" taşır; özet gönderilen, toplanan ve bekleyen satır sayısını yazar (`::test_main_sends_waiting_headlines_to_batch_when_asked_and_bills_them_at_the_batch_price`)

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `tests/test_causal_headline_log.py`, `tests/test_causal_wiki_log.py` (sahte batch istemcisine `model` seçeneği), `tests/test_olu_kod.py` (`vela.research.batch` izni kalktı); kod incelemesinden sonra `src/vela/research/batch.py` (`BadName`), `src/vela/causal/wiki_log.py` (bozuk adlı iş, ulaşılamayan servis), `tests/test_research_batch.py`; vela-veri: `haber-olaylari.yml` (iş listesi dosyası "Kaydet" adımına, `HABER_BEKLEYEN`)

**Kapsam dışı:** Yeni başlıkların sınıflanması (Flex, G-814); Wikipedia kaydı (G-815); ön filtre (G-816).

**Örnek girdi → çıktı:** 1.735 bekleyen başlıkla `python -m vela.causal.headline_log --klasor kayit --katman flex --bekleyen batch` → özet `batch.sent` 1.735, `stale` 1.735; cevap geldikten sonraki tarama → `batch.collected` 1.735, `reclassified` 1.735, `stale` 0

## [x] G-816: Açıkça ilgisiz başlıklar modele gönderilmez (ön filtre) (Yağız 18.12)

**Hedef:** Spor, magazin, hava durumu, yaşam tarzı ve kültür-sanat başlıkları modele gitmez; kayıtta türsüz ve "elendi (filtre)" işaretiyle durur (silinmez; G-786'daki "her başlık genel kayıtta" kuralı bozulmaz). Wikipedia maddeleri görev boyu yüzünden G-822'ye ayrıldı.

**Bitme şartı (test):**
- Elenen başlık genel kayda girer, türü boştur, işareti "elendi (filtre)"dir; modele giden istemde ve önemli kayıtta yoktur (`tests/test_causal_headline_log.py::test_filtered_headline_is_stored_untyped_with_the_mark_and_never_reaches_the_model`); bekleyen ve eski sürüm satırlar da yeniden sorulmadan önce süzülür, canlı yolda ve batch'te (`::test_waiting_and_old_version_rows_are_filtered_before_they_are_asked_again`)
- Kurallar tek dosyadadır (`veri/haber/on_filtre.csv`): bağlantının bölüm adı ve başlıktaki anahtar kelime; biçime uymayan kural reddedilir (`tests/test_causal_prefilter.py::test_url_section_and_title_keyword_name_the_topic_and_other_headlines_pass`, `::test_rule_file_with_an_unknown_topic_or_field_or_an_unfolded_pattern_is_refused`, `::test_repo_rule_file_covers_the_five_topics_and_lets_market_news_through`); kural dosyası okunamıyorsa tarama filtresiz sürer ve kırmızı biter (`tests/test_causal_headline_log.py::test_main_scans_without_the_filter_and_turns_red_when_the_rule_file_cannot_be_read`)
- Ölçüm komutu, filtrenin mevcut kayıtta eleyeceği satır oranını ve modelin "önemli" dediklerinden eleyeceği oranı verir; ikincisi %1'i geçerse kırmızı biter (`::test_measure_gives_the_share_of_all_rows_and_of_the_rows_the_model_called_important`, `tests/test_causal_headline_log.py::test_main_filters_with_the_repo_rules_and_can_measure_them_on_the_record`). Gerçek arşivde (19.12, 7.488 satır): elenen 255 satır (%3,4); modelin önemli dediği 1.752 başlıktan 3'ü (%0,17)

**Dokunulacak dosyalar:** `src/vela/causal/prefilter.py` (yeni), `veri/haber/on_filtre.csv` (yeni), `src/vela/causal/headline_log.py`, `tests/test_causal_prefilter.py` (yeni), `tests/test_causal_headline_log.py`

**Kapsam dışı:** Wikipedia maddeleri (G-822); istemin değişmesi (G-817); elenenlerin programda gösterilmesi.

**Örnek girdi → çıktı:** `prefilter.category("x", "https://www.aa.com.tr/tr/spor/super-lig/123")` → `"spor"`; `python -m vela.causal.headline_log --klasor kayit --filtre-olc` → `{"rows": 7488, "filtered": 255, "share": 0.0341, "important": 1752, "important_filtered": 3, "important_share": 0.0017, "ok": true, …}`

## [x] G-822: Wikipedia maddelerinde ön filtre: 2010 sonrası konu başlığı, eskilerde anahtar kelime

**Hedef:** Wikipedia kaydında spor ve kültür-sanat maddeleri modele gitmez (2010 ve sonrasında sayfanın konu başlığıyla, başlıksız eski maddelerde `veri/haber/on_filtre.csv`'deki anahtar kelimelerle); madde kayıtta türsüz ve "elendi (filtre)" işaretiyle durur. G-816'dan ayrıldı (görev boyu); Wikipedia doldurmasından (Yağız'ın 6. adımı) önce bitmeli.

**Bitme şartı (test):**
- Konu başlığı kural dosyasında olan madde (alan `wiki`: "Sports", "Arts and culture") isteme girmez; kayda türsüz, önemsiz ve `prefilter.MARK` işaretiyle, sayfadaki sırası bozulmadan yazılır (`tests/test_causal_wiki_log.py::test_items_under_a_sport_or_culture_heading_are_stored_with_the_mark_and_not_asked`); `wiki` kuralı başlığın tamamıyla eşleşir ve haber başlığına uygulanmaz (`tests/test_causal_prefilter.py::test_wikipedia_heading_rule_matches_the_whole_heading_only`)
- Başlıksız madde (eski sayfalar) kural dosyasındaki `baslik` kalıplarıyla elenir, sadece spor ve kültür-sanat kalıplarıyla (hava kalıbı kasırga haberini elemesin); başlığı olan madde sadece başlığına göre değerlendirilir (`tests/test_causal_wiki_log.py::test_item_without_a_heading_is_filtered_by_the_keyword_list`)
- Eşzamanlı yol ve batch yolu aynı maddeleri eler; batch'te sorulmayan maddelerin sırası iş listesine yazılır (`skipped`): kural dosyası gönderimle toplama arasında değişse de parası ödenmiş cevap atılmaz, gönderilen maddelere yazılır (`::test_batch_path_filters_the_same_items_and_writes_the_answer_to_the_items_that_were_asked`). Görev yazılırken düşünülen "özet sadece sorulan maddeleri kapsar, kural değişirse gün yeniden gönderilir" yolu kod incelemesinde bırakıldı (parası ödenmiş satır yeniden sorulmasın)
- Bütün maddeleri elenen gün model çağrısı olmadan yazılır; batch isteği olarak gönderilmez (`::test_day_whose_items_are_all_filtered_needs_no_model_call_and_is_not_sent_as_a_batch_request`)
- Kural dosyası okunamıyorsa iş hiçbir şey sormadan ve toplamadan kırmızı biter (`::test_main_does_nothing_when_the_filter_rules_cannot_be_read`)
- Elenen madde sayısı çalışma özetlerinde `filtered` olarak görünür (eşzamanlı ve batch toplama). Görev yazılırken istenen "`--bekleyen` çıktısı elenecek madde sayısını da verir" maddesi uygulanmadı: o çıktıyı tam sözlük olarak karşılaştıran eski testler değişmesin diye sayı özetlere yazıldı; `--bekleyen` çağrı sayısını filtreye göre verir

**Dokunulacak dosyalar:** `src/vela/causal/wiki_log.py`, `src/vela/causal/prefilter.py`, `veri/haber/on_filtre.csv`, `tests/test_causal_wiki_log.py`, `tests/test_causal_prefilter.py`

**Kapsam dışı:** Haber başlıkları (G-816); istemin değişmesi (G-817); gerçek kayıtta ölçüm (doldurmadan önce kayıt yok: oran ilk doldurma çalışmasının özetinden `ILERLEME.md`'ye yazılır).

**Örnek girdi → çıktı:** 2024 sayfasında ";Sports" altındaki 2 madde + ";Arts and culture" altındaki 1 madde + başka başlıklardaki 7 madde → istemde 7 madde; kayıtta 10 satır, 3'ünün `model` sütunu "elendi (filtre)"; özet `"filtered": 3`

## [x] G-812: Gerçek oturumda istek azaltmanın maliyetini ve kalitesini ölç

**Hedef:** G-811'in gerçek etkisi (maliyet ve hatalı aday oranı) Yağız'ın anahtarıyla iki gerçek oturumda ölçülüp yazılır. Önce G-808 ve G-811 bitmeli.

**Bitme şartı (test):**
- Aynı istek, liste ve 40 bütçeyle iki oturum: "İstek başına" 5 (eski) ve 10 (yeni); her birinin durum satırındaki model isteği, tahmini maliyet ve hatalı aday sayısı `ILERLEME.md`'ye yazılır
- `tests/test_istek_azaltma.py` yeşil kalır (40 aday ≤ 4 istek)

**Dokunulacak dosyalar:** `ILERLEME.md` (gerekirse `KARARLAR.md`: varsayılan 10 kalsın mı)

**Kapsam dışı:** Kod değişikliği (sonuç kötüyse ayrı görev).

**Örnek girdi → çıktı:** 5/istek → "Model istekleri 8 · ≈ X ¢ · hatalı 3/43"; 10/istek → "4 · ≈ Y ¢ · hatalı k/m"

## [x] G-817: Sabit test setiyle tür doğruluğu ölçülür

**Hedef:** 300 haber başlığı ve 200 Wikipedia maddesinden sabit, etiketli bir test seti vardır (etiket Claude'un; emin olmadıkları Yağız'a soruldu); her istem sürümünün tür doğruluğu bu setle ölçülür ve yeni istem en az eskisi kadar doğru değilse komut kırmızı biter. Görev bölündü: yeni türler ve istem düzeltmeleri G-823.

**Bitme şartı (test):** (`tests/test_causal_accuracy.py`)
- Ölçüm bir istem sürümü için tam ve doğru cevap sayısını ve en çok karışan tür çiftlerini verir (sahte modelle): `test_score_counts_exact_and_accepted_answers_and_lists_the_most_confused_pairs`, `test_headlines_are_asked_with_the_scan_prompt_and_scored`, `test_wikipedia_items_are_asked_with_the_record_prompt_and_scored`
- Kayıttaki eski sürüm model çağrılmadan ölçülür: `test_stored_version_is_scored_from_its_column_without_a_model`, `test_main_with_the_old_flag_scores_stored_versions_only`
- Yeni sürüm eskisinden düşükse sonuç olumsuzdur ve komut 1 ile biter; her ölçüm deftere yazılır, etiket düzeltilince eski ölçümle karşılaştırılmaz: `test_new_version_below_the_stored_old_version_is_not_ok`, `test_each_measurement_is_kept_and_later_versions_are_compared_with_the_best_earlier_one`, `test_earlier_results_are_not_compared_after_a_label_is_corrected`, `test_main_exits_1_when_a_set_is_below_its_best_earlier_version_and_writes_results_and_spend`
- Bozuk set reddedilir, katalogda olmayan kod bildirilir, anahtar yokken çıkış 2: `test_set_with_a_repeated_id_or_an_unlabelled_row_is_rejected`, `test_codes_of_the_set_that_the_catalog_lacks_are_reported`, `test_main_without_a_key_prints_the_stored_versions_and_exits_2`
- Set gizli depoda durur (vela-veri `test-seti/`; başlıklar gizli veridir); testlerdeki başlıklar uydurmadır

**Dokunulacak dosyalar:** `src/vela/causal/accuracy.py` (yeni), `tests/test_causal_accuracy.py` (yeni), `tests/test_olu_kod.py` (yeni komut satırı modülü izinli listeye); vela-veri: `test-seti/`, `.github/workflows/tur-dogrulugu.yml`

**Kapsam dışı:** Tür listesinin ve istemlerin değişmesi (G-823); nadir türlere ikinci soru (G-818).

**Örnek girdi → çıktı:** `python -m vela.causal.accuracy --set test-seti --eski` → `haber`: 300 satır, 4. sürüm tam 147, doğru 204 (`share` 0.68), en çok karışan çift `afet:siber` → `afet:kaza` (7)

## [x] G-823: Siber saldırı ve beklenti türleri eklenir; bilinen karışıklıklar istemde düzeltilir

**Hedef:** Haber türlerine iki tür eklenir (Yağız 19.12, kartla: `afet:siber` siber saldırı ya da veri sızıntısı; `yorum:beklenti` beklenti, tahmin ya da yorum) ve iki istem (başlık, Wikipedia) test setinde görülen karışıklıkları kuralla ve örnekle düzeltir. Önce G-817 bitmeli.

**Bitme şartı (test):**
- Haber kataloğunda iki yeni tür vardır; `afet:kaza` başlığında siber saldırı geçmez: `tests/test_causal_events.py::test_catalog_has_the_cyber_attack_and_expectation_types`; başlıkları iki sözlükte çevrilidir (`tests/test_ceviri.py::test_every_news_event_type_title_is_translated`, mevcut test). Yeni türü bilmeyen eski program o satırı atlar (mevcut davranış ve test: `tests/test_causal_headline_log.py::test_fresh_stored_log_is_used_without_calling_the_model`)
- İki istemde şu kurallar örnekle yazılıdır: olağanüstü hâlin kalkması darbe değildir; siber saldırı kaza değildir; tahmin ve beklenti başlığı konunun makro ya da karar kodunu almaz; makro kodu sadece adı geçen ülkenin kendi verisi ya da kararı içindir; şirketin temerrüdü ülke temerrüdü değildir: `tests/test_causal_headline_log.py::test_prompt_states_the_rules_for_the_known_confusions`, `tests/test_causal_wiki_log.py::test_prompt_states_the_same_type_rules_as_the_headline_prompt`
- İstem sürümleri artar (başlık 5, Wikipedia 2; aynı iki test); eski sürüm başlıklar mevcut yeniden sınıflama yoluyla (G-791, G-821; mevcut testler) yeni sürüme geçer

**Dokunulacak dosyalar:** `src/vela/causal/events.py`, `src/vela/causal/headline_log.py`, `src/vela/causal/wiki_log.py`, `src/vela/web/static/i18n/en.json`, `de.json` (tür başlıklarının çevirisi), ilgili testler

**Kapsam dışı:** Nadir türlere ikinci soru (G-818). Yeni istemin gerçek ölçümü görev değil, çalıştırmadır: anahtar gelince doldurmanın ilk adımıdır (`python -m vela.causal.accuracy`; eskisinden düşükse istem geri alınır, iki sayı `KARARLAR.md`'ye yazılır).

## [x] G-818: Nadir türler ikinci kez sorulur; cevaplar uyuşmazsa "belirsiz" (eşzamanlı yollar)

**Hedef:** Modelin nadir türlerden birini (darbe, temerrüt, banka batması, hükümet değişikliği) verdiği satırlar, yalnız o satırlar için hemen ikinci kez sorulur; iki cevap uyuşmazsa tür "belirsiz" yazılır. Bu parça eşzamanlı yolları kapsar: 4 saatlik tarama, canlı yeniden sınıflama, Wikipedia kaydının haftalık çalışması ve doğruluk ölçümü. Batch yolları G-824 ve G-825'tedir. Önce G-815 ve G-817 bitmeli.

**Bitme şartı (test):**
- İkinci istek yalnız nadir tür alan satırları taşır; böyle satır yoksa ek istek gitmez (`test_only_headlines_with_a_rare_type_are_asked_a_second_time`, `test_items_with_a_rare_type_are_asked_twice_and_a_different_second_answer_is_stored_as_unsure`)
- İki cevap aynıysa tür kalır; farklıysa "belirsiz" yazılır, satır o nadir türle olay sayılmaz ve yeniden sorulmaz (`test_headline_whose_two_answers_differ_is_stored_as_unsure_and_is_not_an_event`)
- İkinci soru cevapsız kalırsa nadir tür alan başlıklar bekler, ilk cevabın öteki satırları yazılır; yeniden sınıflamada eski satır değişmez (`test_rare_headlines_wait_when_the_second_question_fails_and_the_other_answers_are_kept`, `test_old_row_keeps_its_state_when_the_second_question_fails_during_reclassification`); Wikipedia'da o günler yazılmaz (`test_days_are_not_written_when_the_second_question_fails`)
- İkinci cevapta satırı bulunmayan başlık ya da madde "belirsiz" yazılmaz: başlık bekler, Wikipedia günü yeniden sorulur (`test_rare_headline_missing_from_the_second_answer_waits_instead_of_becoming_unsure`, `test_item_missing_from_the_second_answer_is_not_stored_as_unsure`)
- Doğruluk ölçümü de ikinci soruyu sorar; cevapsız kalırsa ölçüm hata verir (`test_headlines_are_asked_with_the_scan_prompt_and_scored`, `test_headline_measurement_fails_when_the_second_question_gets_no_answer`)
- Haber arşivi "belirsiz" satırı kendi adıyla listeler ve süzer (`test_unsure_rows_are_listed_and_filtered_under_their_own_title`)

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/wiki_log.py`, `src/vela/causal/events.py`, `src/vela/causal/accuracy.py`, `src/vela/web/news_api.py`, `src/vela/web/static/i18n/en.json`, `de.json`, ilgili testler

**Kapsam dışı:** Nadir tür listesinin genişletilmesi. Batch yolları (G-824, G-825).

## [x] G-820: Haber taraması dış zamanlayıcıdan da başlar; 6 saat tarama yoksa bildirim gelir

**Hedef:** Haber işi GitHub dışındaki ücretsiz bir zamanlayıcıdan (cron-job.org gibi) GitHub API'si üzerinden de başlatılabilir; anahtar yalnız bu işi başlatabilen en dar yetkidedir (kurulum Yağız'la adım adım). 6 saattir tamamlanmış tarama yoksa bildirim gelir (e-posta ya da Telegram; Yağız seçer).

**Bitme şartı (test):**
- Gözcü, son tamamlanan taramanın zamanı 6 saatten eskiyse bildirim gönderir, yeniyse göndermez (sahte göndericiyle); aynı kesinti için yeniden göndermez
- Kurulum adımları ve anahtarın yetkisi belgede yazılıdır; anahtar hiçbir dosyada yoktur

**Dokunulacak dosyalar:** `.github/kontrol/` (gözcü ve testi), ilgili iş akışı, belge; vela-veri iş akışı gerekirse

**Kapsam dışı:** Taramanın sunucuya taşınması.

## [x] G-824: Bekleyen başlıkların batch yolunda nadir türler ikinci kez sorulur

**Hedef:** Batch ile yeniden sınıflanan başlıklarda (G-821) nadir tür alan satır yazılmadan önce ikinci kez sorulur; iki cevap uyuşmazsa tür "belirsiz" yazılır. Önce G-818 bitmeli. Wikipedia doldurmasından ve bekleyen başlıkların sınıflanmasından önce bitmeli.

**Bitme şartı (test):**
- Batch cevabında nadir tür alan satır o turda yazılmaz; ilk cevabı iş listesinde (`haber-batch.json`) saklanır ve satır sıradaki işle yeniden sorulur; nadir tür almayan satırlar ilk cevapla yazılır ve yeniden sorulmaz (`test_batch_answer_with_a_rare_type_is_held_and_only_that_row_is_asked_again`)
- İkinci cevap aynı türü verirse satır o türle, farklıysa "belirsiz" türüyle yazılır; üçüncü kez sorulmaz (`test_second_batch_answer_confirms_the_rare_type_or_the_row_is_stored_as_unsure`)
- Kayıt yazılmadan kesilen taramadan sonra aynı işin yeniden okunan cevabı ikinci cevap sayılmaz (`test_first_answer_read_again_after_an_interrupted_scan_does_not_count_as_the_second_answer`)
- İkinci cevapta satırı yoksa "belirsiz" yazılmaz, satır yeniden sorulur (`test_second_batch_answer_without_that_row_is_not_a_contradiction_and_the_row_is_asked_again`); ikinci cevabı `BATCH_TRIES` kez gelmeyen satır canlı yola düşer, orada G-818'in kuralı geçerlidir (`test_row_whose_second_batch_answer_never_comes_is_asked_live_by_the_live_rule`)
- İstem sürümü değişirse eski sürümün ilk cevabı unutulur (`test_first_answer_of_an_older_prompt_version_is_forgotten`)

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `tests/test_causal_headline_log.py`

**Kapsam dışı:** Wikipedia batch yolu (G-825). Aynı iş içindeki isteklerin birbirinin yeni olayını görmemesi (bilinen sınır, G-821).

## [x] G-825: Wikipedia batch yolunda nadir türler aynı akışın devamında ikinci kez sorulur

**Hedef:** Wikipedia doldurmasında (batch, G-815) nadir tür alan maddeler elle ayrı adım olmadan ikinci kez sorulur; iki cevap uyuşmazsa günün kaydındaki tür "belirsiz" kalır. Önce G-818 bitmeli. Wikipedia doldurmasından önce bitmeli.

**Bitme şartı (test):**
- Toplanan cevapta nadir tür alan madde varsa gün ilk cevapla yazılır, o maddeler onaylanana dek "belirsiz" durur ve iş listesine (`wiki-olaylar-batch.json`, `second`) girer; aynı çalışmanın gönderim adımı yalnız o maddeleri ikinci tur işi olarak yollar; bekleyen ikinci tur yeniden gönderilmez, eşzamanlı çalışma günü yeniden sormaz (`test_rare_items_of_a_collected_day_are_unsure_until_confirmed_and_go_out_as_a_second_round_job`)
- İkinci tur toplandığında aynı türü alan madde o türle yeniden yazılır, başka tür alan "belirsiz" kalır; günün öteki satırları değişmez, sayfa okunmaz, üçüncü kez sorulmaz (`test_second_round_answer_confirms_the_type_or_leaves_the_item_unsure_and_other_rows_do_not_change`)
- İkinci tur cevabında satırı olmayan madde beklemeye devam eder ve yalnız o yeniden gönderilir (`test_item_missing_from_the_second_round_answer_stays_pending_and_only_it_is_sent_again`); ikinci tur `BATCH_TRIES` kez sonuçsuz kalırsa gün `stuck_days` sayılır (iş kırmızı biter) ve onaylanmamış nadir tür kayda girmez (`test_second_round_without_a_usable_answer_is_sent_again_a_limited_number_of_times`)
- Ölen ikinci tur işi sayaç artmadan yeniden gönderilir (`test_dead_second_round_job_is_sent_again_without_counting_against_the_day`); kayıt yazıldıktan sonra kesilen toplama yeniden çalışınca kayıt aynı kalır (`test_second_round_collected_twice_after_an_interruption_gives_the_same_record`)

**Dokunulacak dosyalar:** `src/vela/causal/wiki_log.py`, `tests/test_causal_wiki_log.py`

**Kapsam dışı:** Başlıkların batch yolu (G-824).

## [x] G-819: Önem kuralı: aynı olayı en az N kuruluş yazdıysa olay önemlidir

**Hedef:** Aynı olay anahtarını en az N farklı kuruluş yazdıysa olay önemli sayılır; modelin kendi önem işareti ayrı sütunda kalır ve iki yöntemin uyuşması ölçülür.

**Bitme şartı (test):**
- Aynı kuruluşun farklı akışları (AA Ekonomi, Güncel, Dünya) tek kuruluş sayılır; eşleme tek yerdedir
- Kayıtta iki ayrı alan vardır (modelin işareti, kaynak sayısı kuralı); arşiv biçimi sadece eklemeyle genişler, okuyan taraf (Haber arşivi sekmesi) bozulmaz
- Ölçüm komutu N = 2, 3, 4 için önemli olay sayısını ve modelin işaretiyle uyuşma oranını verir; seçilen N `KARARLAR.md`'de
- Wikipedia kaydına uygulanmaz (orada tür ve bölge kullanılır, G-798)

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/headline_archive.py`, `src/vela/causal/headlines.py`, ilgili testler

**Kapsam dışı:** Bölgeye göre ayrı eşik (bilinen sınır, `KARARLAR.md`).

## [x] G-827: "Kendi seçimim" sembol listesi varlık türüne göre gruplu

**Hedef:** Strateji fikirlerinde tek bir hisse, vadeli, endeks, emtia ya da dövizi aramayla seçmek kolaylaşsın.

**Bitme şartı (test):**
- Sembol kutusunda gruplar: Hisseler, Vadeliler (`=F`), Endeksler, Emtialar, Döviz, Diğer; `CL=F` Vadeliler grubunda, `THYAO.IS` Hisselerde
- Seçenek adı "Kendi seçimim (hisse, vadeli, endeks, emtia…)"; seçilen vadeliyle araştırma başlatma isteği `symbols: ["CL=F"]` taşır

**Dokunulacak dosyalar:** `src/vela/web/static/js/research-symbols.js`, `tests/tarayici/`

**Kapsam dışı:** Sunucu tarafı (seçilen sembol zaten herhangi bir sembol olabilir).

## [x] G-828: Strateji fikirlerinde "Kendi yazdığım strateji" aday kaynağı (yapay zekâsız)

**Hedef:** Kullanıcı kendi Python stratejisini yazar ya da kayıtlı stratejisini yükler; seçilen sembollerde aynı değerlendirme (geliştirme dönemi, şans düzeltmesi, rapor, kaydet, final, çapraz test) uygulanır.

**Bitme şartı (test):**
- `POST /api/research/start` `source: "kendi"` + `code` → tek adaylı oturum; kod boşsa ya da denetimden geçmiyorsa 400; deneme kaynağı "kendi"
- Sayfada kaynak "Kendi yazdığım strateji" seçilince kod alanı ve "Kayıtlı stratejiden yükle" görünür; başlatınca aday tabloda "Kendi" etiketiyle çıkar

**Dokunulacak dosyalar:** `src/vela/research/own_code.py` (yeni), `src/vela/web/research_api.py`, `src/vela/research/session.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/research.js`, `src/vela/web/static/css/app.css`, testler

**Kapsam dışı:** Kural kurucu ya da formülle yazım (grafik altındaki strateji panelinde zaten var).

## [x] G-829: Parametre arama motoru: kayıtlı stratejinin parametreleri aralıklarla çok sembolde denenir

**Hedef:** Strateji kodundaki `parametreler={...}` değerleri başlangıç:bitiş:adım aralıklarıyla değiştirilip her kombinasyon araştırma oturumunda bir aday olarak değerlendirilir.

**Bitme şartı (test):**
- `code_params(kod)` sayı parametrelerini okur; `with_params(kod, {"hizli": 20})` sadece o değeri değiştirir (yorumlar korunur)
- `POST /api/research/start` `source: "parametre"`, `code`, `ranges` → kombinasyon sayısı kadar aday (en çok 200; fazlası 400), deneme kaynağı "parametre"
- Bilinmeyen parametre adı ya da adım ≤ 0 → 400

**Dokunulacak dosyalar:** `src/vela/research/param_grid.py` (yeni), `src/vela/web/research_api.py`, `src/vela/research/session.py`, testler

**Kapsam dışı:** Arayüz (G-830).

## [x] G-830: "Parametre arama" sekmesi (Strateji fikirleri ile Çapraz test arasında)

**Hedef:** Kayıtlı strateji seçilir, her sayı parametresi için başlangıç/bitiş/adım yazılır, semboller seçilir; sonuçlar parametre sütunlarıyla sıralı tabloda görünür, seçili kombinasyonun raporu Strateji fikirlerinde açılır.

**Bitme şartı (test):**
- Atölye sekmelerinde sıra: Sonuç geçmişi, Strateji fikirleri, Parametre arama, Çapraz test, İlişki istatistiği
- Strateji seçilince parametre satırları koddan dolar; kombinasyon sayısı yazılır; 200'ü geçince Başlat kapalı
- Başlatınca tablo her kombinasyonu parametre değerleriyle gösterir; satırdaki "Raporu aç" Strateji fikirlerinde o adayı seçer

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/param-search.js` (yeni), `src/vela/web/static/js/research-symbols.js`, `src/vela/web/static/js/research.js`, `src/vela/web/static/js/pages.js`, `src/vela/web/static/js/app.js`, `src/vela/web/static/css/app.css`, rehber/çeviri dosyaları, testler

**Kapsam dışı:** Kayan pencere (walk-forward) ve sağlamlık haritası (grafik altındaki Tarama'da var).

## [x] G-840: Faktör testi sonucu hangi veriyle yapıldığını ve veri imzasını gösterir

**Hedef:** İki bilgisayarda aynı ayarla farklı sonuç çıkınca nedeni (veri anahtarı yok, Yahoo'ya düşen finansallar, farklı fiyat) ekranda görünür.

**Bitme şartı (test):**
- Cevapta `veri`: finansal kaynak sayıları, Yahoo'dan gelen ve finansalı olmayan hisseler, paket/anahtar durumu, 8 harflik fiyat ve oran imzası; aynı veride iki çalıştırmanın imzası aynı.
- Fiyat değişince fiyat imzası değişir, oran imzası (ROE) değişmez.
- Anahtar yoksa ve Yahoo'ya düşen hisse varsa not yazılır; sekmede "Finansal veri kaynağı" ve "Veri imzası" satırları görünür.

**Dokunulacak dosyalar:** `src/vela/web/factor_api.py`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, `tests/test_factor_api.py`, `tests/tarayici/test_faktor_testi.py`

**Kapsam dışı:** Veri anahtarını ikinci kullanıcıya dağıtmak; tarih seçimi (G-841).

## [x] G-841: Faktör testinde başlangıç ve bitiş tarihi seçilir

**Hedef:** Faktör testi verinin başından final sınırına kadar sabit değil, kullanıcının seçtiği tarih aralığında çalışır.

**Bitme şartı (test):**
- `POST /api/strategy/factor` `start`/`end` alır; sonuç bu aralıkta başlar ve biter; final sınırını geçen bitiş final dönemi açmaz (400 ya da sınıra kırpılır ve not yazılır).
- Sekmede Başlangıç/Bitiş alanları var; boş bırakılınca eski davranış.

**Dokunulacak dosyalar:** `src/vela/web/factor_api.py`, `src/vela/web/static/js/strategy-factor.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, `tests/test_factor_api.py`, `tests/tarayici/test_faktor_testi.py`

**Kapsam dışı:** Diğer testlerin tarih ayarı (Test ayarları, G-395).

## [x] G-842: "Strateji fikirleri" sekmesinin adı "Geriye dönük test" olur (Yağız 19.12: "strateji fikirlerinin adını geriye dönük test backtest")

**Hedef:** Sekme düğmesi, sayfa adı, rehber ve ipuçlarında görünen ad "Geriye dönük test" (EN/DE "Backtest"). İç adlar (`arastirma`, `/api/research`, `vela.arastirma.*`) değişmez.

**Bitme şartı (test):** `tests/test_geriye_donuk_test_adi.py`: html/js görünen metinlerinde "Strateji fikir" kalmaz; düğme ve bölüm adı "Geriye dönük test"; en/de sözlükte "Backtest".

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/{cross-test,param-search,guide}.js`, `src/vela/web/static/i18n/{en,de}.json`, `README.md`, ilgili tarayıcı testleri.

**Kapsam dışı:** "Fikir üret ve test et" düğmesi, iç adlar, eski ekran görüntüleri.

## [x] G-850: Faktör testinde bugünkü sıralama (geriye dönük olmayan sonuç)

**Hedef:** Yağız 19.12: "daha çok güncel olana göre sonuç istiyorum, geriye dönük olmasın". Listenin bugünkü hisseleri seçilen orana göre bugünkü değerle sıralanır; geçmiş testi ayrı düğmede kalır.

**Bitme şartı (test):**
- `POST /api/factor/current` listenin bugünkü üyelerini son gündeki orana göre iyiden kötüye sıralar (sıra, oran, son fiyat, gün, oranın dayandığı son bilanço dönemi), en iyi ve en kötü N'i döner; deneme sayılmaz.
- Oranı olmayan ve son verisi 10 günden eski hisse sıralanmaz, nedeniyle `missing`'de listelenir; veri kaynağı ve imza (G-840) döner.
- Sekmede "▶ Bugünkü sıralama" düğmesi tabloyu gösterir, geçmiş testi çalıştırmaz.

**Dokunulacak dosyalar:** `src/vela/web/factor_api.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/strategy-factor.js`, `src/vela/web/static/js/api.js`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, `tests/test_factor_api.py`, `tests/tarayici/test_faktor_testi.py`

**Kapsam dışı:** Geçmiş testinin kaldırılması.
## [x] G-844: Grafik altındaki Tarama sekmesi kalkar; ısı haritası ve sağlam bölge Parametre aramaya taşınır (Yağız 19.12)

**Hedef:** Aynı işi yapan iki araç yerine tek araç: strateji panelindeki "Tarama" sekmesi kalkar; sağlamlık haritası (ısı haritası, en iyi çerçeve, sağlam bölge ◆, skor) atölyedeki Parametre aramada görünür; 3'ten az işlemli kombinasyon "İşlem yok" yazar ve en iyi sayılmaz.

**Bitme şartı (test):**
- `param_map` iki değişen parametrede 3×3 ısı haritası, en iyi ve sağlam bölge verir; sabit parametre eksen olmaz
- 0 işlemli ve Sharpe'ı en yüksek kombinasyon en iyi seçilmez, haritada değeri boş, `few_trades` listesinde
- Parametre aramanın cevabında `param_map` ve her adayda `few_trades`
- Sayfada ısı haritası 9 hücre, bir en iyi çerçeve; işlemsiz satırlar "İşlem yok", en altta; haritada "işlem yok"
- Strateji panelinde `param` sekmesi ve `#alt-param` yok; rehberin parametre adımı Parametre aramayı açar; İngilizcede Türkçe yazı kalmaz

**Dokunulacak dosyalar:** `src/vela/research/param_map.py`, `src/vela/web/research_api.py`, `src/vela/web/static/{index.html,css/app.css,i18n/*.json}`, `js/{param-map,param-search,strategy,guide,api}.js`, testler

**Kapsam dışı:** Sunucudaki `/api/strategy/sweep` yolu ve testleri (pazar kuralları, nakit faizi, maliyet testleri onu kullanıyor) durur. Eski taramanın "eğitimde seç, sonraki yılda test et" walk-forward'u taşınmadı (adayların yıllık "Kayan pencere" sütunu duruyor).

## [x] G-851: Faktör testi Piyasa bakışında, Tarayıcı'nın sağında

**Hedef:** Yağız 19.12: "faktör testini piyasa bakışında tarayıcının sağına almak istiyorum". Faktör testi strateji panelinin "Diğer" menüsünden çıkar, Piyasa bakışı şeridinde Tarayıcı'nın sağında ayrı sayfa olur.

**Bitme şartı (test):**
- Piyasa bakışı şeridinde `sayfa-faktor` düğmesi `sayfa-tarayici`'nin hemen sağında; sayfa açılınca grafik gizlenir, "← Grafik" geri döner.
- Strateji panelinin "Diğer" menüsünde `faktor` sekmesi yok; faktör testinin bütün eski tarayıcı testleri yeni yerde geçer.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/{pages,strategy,strategy-factor}.js`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/{en,de}.json`, `tests/tarayici/{test_faktor_testi,test_parametre_arama,test_sekme_ayarlari}.py`

**Kapsam dışı:** Faktör testinin hesapları; maliyet ve varsayımlar hâlâ strateji panelinin "Test ayarları"ndan okunur.

## [x] G-852: Alarm düğmesi grafiğin sol araç çubuğunda, "H"nin yerinde; H işaretleri kalkar

**Hedef:** Yağız 19.12: "alarm sol kısımdaki h yerine geçicek, bildirim tuşu yerine grafikteki sol kısıma geçsin". Alarm, strateji panelinin sekme çubuğundan çıkar; grafiğin sol araç çubuğunda "H" (şirket bildirimleri) düğmesinin durduğu yere zil simgeli düğme olur. Ekran görüntüsünde Yağız H için "şu özellik kalksın" dedi: H düğmesi ve grafikteki şirket bildirimi işaretleri kalkar (Haberler → Başlıklar sayfası durur). Alarm içeriği eskisi gibi grafiğin altındaki panelde açılır; tetiklenme sayısı düğmenin köşesinde.

**Bitme şartı (test):**
- `#sekme-alarm` `#cizim-araclari` içinde, `#olay-isaretleri`'nin hemen altında; `#haber-isaretleri` yok, eski açık seçimle de grafikte H işareti çıkmaz ve `/api/news` istenmez; `.alt-sekmeler`'de Alarm yok; rozet düğmenin içinde.
- Grafik büyütülmüşken Alarm düğmesi büyütmeyi kapatır ve alarm panelini açar; başka sekmeye geçince düğme basılı görünmez.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `src/vela/web/static/js/{alarms,strategy,events,app}.js`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/{en,de}.json`, `tests/tarayici/{test_alarmlar_sayfasi,test_sekme_ayarlari,test_basliklar}.py`

**Kapsam dışı:** Alarm hesapları ve sunucu tarafı; Başlıklar sayfası ve `/api/news`.
## [x] G-860: Geriye dönük test Gemini anahtarı olmadan da açık

**Hedef:** Yağız 19.12: "başkasında gemini keyinden dolayı geriye dönük test çalışmıyor; sadece gemini için olan kısım kilitli olsun, kalanları açık olsun; ismi yapay zekasız denmesin: kendi stratejini yaz, kalıplarla backtest ve yapay zekayla olsun; seçenekler açılmıyor". Aday kaynağı açılır kutu yerine üç görünür düğme; anahtar yoksa sadece "Yapay zekayla" kilitli.

**Bitme şartı (test):**
- Sayfada üç düğme: "Kendi stratejini yaz", "Kalıplarla backtest", "Yapay zekayla"; sayfada "yapay zekâsız" yazmaz
- Anahtar yokken "Yapay zekayla" kilitli, öbür ikisi açık; kayıtlı seçim Gemini olsa da "Kalıplarla backtest" seçili gelir; not anahtar dosyasını ve anahtarsız seçenekleri söyler; kalıplarla test anahtarsız biter

**Dokunulacak dosyalar:** `src/vela/web/static/{index.html,css/app.css,i18n/*.json}`, `js/{research,guide}.js`, `src/vela/research/{own_code,param_grid,template_scan}.py` (durum satırındaki model adı), testler

**Kapsam dışı:** Sunucu tarafı; Gemini kaynağının kendisi.

## [x] G-871: Faktör testinin bugünkü sıralamasında oranın girdileri görünür

**Hedef:** Yağız 19.12: "girdileri de gösterelim, PD/DD oranındaki defter değeri gibi; öbür seçeneklerde de". Bugünkü sıralama tablosunda her hissenin satırında seçilen oranın hesaplandığı kalemler (ör. PD/DD → piyasa değeri ve defter değeri) yazar; bütün oranlar için.

**Bitme şartı (test):**
- `POST /api/factor/current` satırlarında `inputs` [{key, title, value}]; PD/DD için piyasa değeri ve özkaynak; her oranın girdi listesi tanımlı.
- Tarayıcıda tabloda "Girdiler" sütunu; ROE satırında net kâr ve defter değeri yazar.

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py`, `src/vela/web/{app,factor_api}.py`, `src/vela/web/static/index.html`, `src/vela/web/static/js/strategy-factor.js`, `src/vela/web/static/css/app.css`, `src/vela/web/static/i18n/{en,de}.json`, `tests/test_factor_api.py`, `tests/tarayici/test_faktor_testi.py`

**Kapsam dışı:** Geçmiş testi (backtest) tabloları; oranların hesabı değişmez.

## [x] G-880: Veri anahtarı Ayarlar → Veri'den girilir

**Hedef:** Yağız 19.12: "paylaşılabilir şekilde güncelleyelim, imza gerektirmesin". Arkadaşın bilgisayarı da aynı gizli veri paketini kullansın: salt okunur veri anahtarı `anahtarlar.env` elle düzenlenmeden Ayarlar → Veri'ye yapıştırılır, GitHub'a sorularak denetlenir, kaydedilince paket hemen iner; anahtar yokken açık uyarı görünür.

**Bitme şartı (test):**
- `POST /api/veri-anahtari`: biçimi bozuk anahtar GitHub'a sorulmadan reddedilir; GitHub 401/403/404 ya da ağ hatasında kaydedilmez ve nedeni Türkçe yazar; geçerli anahtar `anahtarlar.env`'e yazılır (öbür satırlar kalır), cevapta dönmez, paket eşitlemesi başlar. `DELETE` sadece bu satırı siler. Başka siteden istek 403.
- Tarayıcıda: anahtar yokken uyarı görünür; yanlış anahtar hata yazar; doğru anahtar kaydedilir, kutu boşalır, uyarı gizlenir, "Anahtarı sil" görünür; silince uyarı geri gelir.

**Dokunulacak dosyalar:** `src/vela/research/keys.py`, `src/vela/data/pack_sync.py`, `src/vela/web/data_refresh_api.py`, `src/vela/web/static/{index.html,css/app.css,i18n/en.json,i18n/de.json}`, `src/vela/web/static/js/{api,settings}.js`, `tests/test_veri_anahtari.py`, `tests/tarayici/test_ayarlar.py`, `README.md`

**Kapsam dışı:** Anahtarın kendisi (Yağız GitHub'da oluşturur, koda/depoya yazılmaz); anahtar yokken canlı kaynağa düşüşün davranışı (ayrı karar).

## [x] G-799: Wikipedia olay kaydı olay kütüphanesine girer

**Hedef:** Gizli depodaki Wikipedia olay kaydı (`causal.wiki_log`, 2005'ten bugüne sınıflanmış maddeler) gece işinde okunur ve haber olay türlerinin geçmişi olarak olay kütüphanesine yazılır: nadir türler (darbe, temerrüt, banka batması, seçim) günlük haberden 30 örneğe yıllarca ulaşmaz, bu kayıt 20 yıllık geçmiş verir.

**Bitme şartı (test):**
- Bir tür × bölge için olay günü, o gün o türde en az bir maddesi olan gündür; aynı konu başlığı altındaki ardışık günler tek olaydır (ilk gün). Hafta sonu maddesi pazartesiye yazılır.
- `important` tek başına süzgeç değildir: kural tür, bölge ve konu başlığıyla kurulur (gerekçe `KARARLAR.md`, G-798).
- Kayıt yoksa ya da özeti tutmuyorsa gece işi durmaz; kütüphane bu türler olmadan yazılır.

**Dokunulacak dosyalar:** `src/vela/causal/event_pack.py`, `src/vela/causal/events.py`, vela-veri `gece-veri.yml`, ilgili testler

**Kapsam dışı:** Maddelerin programda gösterilmesi (CC BY-SA 4.0: kaynak ve gün sayfası bağlantısı gerekir); haber kaydıyla aynı olayın eşleştirilmesi.

## [x] G-803: Haber arşivi sekmesi tarama durumunu gösterir

**Hedef:** Haberler → "Haber arşivi" sekmesi, arşivin içerik listesindeki tarama durumunu (`haber-olaylari-icerik.json` → `status`, G-802) gösterir: sorunlu kaynaklar (okunamıyor, aksıyor, sessiz, taşıyor; ne zamandan beri) ve kaydın eksik olduğu dönemler. Sorun yoksa hiçbir şey görünmez.

**Bitme şartı (test):**
- `GET /api/news/archive` cevabında `status` vardır (`feeds`, `gaps`); içerik listesinde anahtar yoksa ikisi de boş listedir.
- Sorunlu kaynak ya da boşluk varken sekmede uyarı satırı görünür, yokken görünmez (tarayıcı testi); metinler iki sözlükte de vardır.

**Dokunulacak dosyalar:** `src/vela/web/news_api.py`, `src/vela/web/static/js/news-archive.js`, `src/vela/web/static/index.html`, iki sözlük, ilgili testler

**Kapsam dışı:** Durumun hesaplanması (`causal/scan_health.py`); kaynak adreslerinin düzeltilmesi.

## [x] G-826: Haber arşivi sekmesi kuruluş sayısını gösterir ve "en az N kuruluş" süzgeci sunar

**Hedef:** Haber arşivi sekmesinde başlığın olayını kaç kuruluşun yazdığı görünür ve liste önem kuralına (`headline_log.IMPORTANT_ORGS`) göre süzülebilir; modelin "önemli" süzgeci ayrı kalır.

**Bitme şartı (test):**
- `/api/news/archive` satırında kuruluş sayısı vardır; `wide=1` sadece olayı en az `IMPORTANT_ORGS` kuruluşun yazdığı başlıkları döner, `important=1` ile birlikte verilince ikisini de sağlayanları
- Sekmede süzgeç kutusu vardır, varsayılan kapalıdır ve seçim saklanır (tarayıcı testi)
- Kuruluş sayısı sütunundan önce yazılmış arşiv dosyasında süzgeç boş liste döner, hata vermez

**Dokunulacak dosyalar:** `src/vela/web/news_api.py`, Haber arşivi sekmesinin sayfa dosyaları, ilgili testler

**Kapsam dışı:** Grafik işaretlerinin, olay paketinin ve canlı haber akışının kurala geçmesi (Yağız'ın kararı gerekir; iki yöntemin ölçümü `KARARLAR.md`, 19.12, G-819).

## [x] G-782: Haber olay türleri İlişki istatistiğinde neden olur

**Hedef:** Kayıttaki olay türleri hizalı tabloya `haber:<tür>` sütunu olarak girer (iş günü başına satır sayısı, hafta sonu pazartesiye) ve olay kütüphanesinde neden olarak seçilebilir; en az `step.MIN_SAMPLE` günü olan tür gösterilir.

**Bitme şartı (test):**
- Yeterli günü olmayan tür listede yoktur; olan tür vardır.
- Satır sadece yayın gününe ya da sonrasına düşer (geleceğe bakmama testi).

**Dokunulacak dosyalar:** `src/vela/data/panel.py`, `src/vela/causal/events.py`, ilgili testler

**Kapsam dışı:** Eski haberlerin geriye dönük toplanması.

## [x] G-804: Olay istatistikleri kaydın eksik olduğu günleri ayırır

**Hedef:** Haber olay kaydından gün başına olay sayan her hesap (aylık olay etkileri tablosu, G-782 sütunları) boşluk kaydındaki (`haber-bosluklar.csv`, `scan_health.gaps`) günleri "olay yok" saymaz: o günler boş bırakılır ve çıktıda kaç günün ayrıldığı yazılır.

**Bitme şartı (test):**
- Boşluk aralığına düşen iş günü sayıma 0 olarak değil boş olarak girer; aralık dışındaki günler değişmez.
- Boşluk kaydı yoksa hesap eskisi gibi çalışır.

**Dokunulacak dosyalar:** `src/vela/causal/effect_pack.py`, `src/vela/data/panel.py`, ilgili testler

**Kapsam dışı:** Eksik başlıkların başka kaynaktan tamamlanması.

## [x] G-881: Vekilli türlerin haber geçmişi ayrı türdür

**Hedef:** Çatışma, tehdit, yumuşama ve yaptırımda vekil tür (GPR/GDELT) olduğu gibi kalır; haber ve Wikipedia olayları `jeopolitik:<kod>_haber` türüne ("… (Wikipedia ve haber)") yazılır. İki geçmiş karışmaz, İlişki istatistiğinde ikisi de seçilebilir (Yağız 19.12, önerilen seçenek).

**Bitme şartı (test):**
- `haber:jeopolitik:<kod>` sütunu ayrı türde olay üretir; vekil türün olayları değişmez; notu haber notudur.
- Haber sınıflaması temel kodu kullanır (`_haber` kodu sınıflama listesinde yok).
- Başlıklar iki sözlükte var.

**Dokunulacak dosyalar:** `src/vela/causal/events.py`, `src/vela/causal/workspace.py` (tablo sürümü 8), `src/vela/web/static/i18n/{en,de}.json`, ilgili testler

**Kapsam dışı:** Vekil serilerin değiştirilmesi ya da kaldırılması.

## [x] G-882: Veri karnesi: hizalanmış tablonun her sütunu için kapsam ve zamanlama

**Hedef:** İstatistik testlerine giren her serinin nereden başladığı, ne kadar eksik olduğu, ne kadar eski kaldığı,
şüpheli gün sayısı ve hangi zamanlama kuralıyla hizalandığı tek bir raporda görünsün; sonraki işler bu rakamlarla ölçülsün.

**Bitme şartı (test):**
- `readiness.card(panel)` her sütun için bir satır verir: ilk/son dolu gün, aralıktaki iş günü, eksik gün ve payı, en uzun boşluk, son değerden tablo sonuna iş günü (bayatlık), zamanlama kuralı, seviye
- Kapanış sütununda ardışık iki işlem günü arasında ×3'ten büyük ya da 1/3'ten küçük hareket şüpheli gün sayılır; tahvil getirisi serilerinde (^IRX, ^TNX…) bu ölçülmez
- Kapanış sütununda 10 iş gününden uzun boşluk (bayram ve uzun tatiller 5–6 gün), %15'ten fazla eksik ya da 10 iş gününden fazla bayatlık "uyari"; sonu bilinen seriler (POLECAT, UCDP) bayatlıkta "bilgi"; sorunsuz sütun "tamam"
- Tamamen boş sütun "uyari" ve satırı yine vardır
- Gece işi (`nightly.prepare`) `veri-karnesi.json` yazar, özete seviye sayılarını ve en kötü 10 sütunu koyar; karne uyarısı iş akışını kırmızı yapmaz
- `python -m vela.data.readiness <hizali.parquet>` uyarılı sütunları yazdırır

**Dokunulacak dosyalar:** `src/vela/data/readiness.py` (yeni), `src/vela/data/nightly.py`, `tests/test_readiness.py` (yeni), `tests/test_nightly.py`, `tests/test_olu_kod.py` (izin satırı)

**Kapsam dışı:** Programda karne ekranı; şüpheli günleri testlerden çıkarmak (G-884); Wikipedia yıllık kayması (G-883).

**Örnek girdi → çıktı:** `card(panel)` → `[{"column": "close:AAA", "first": "2020-01-01", "missing_share": 0.02, "longest_gap": 3, "stale": 0, "suspicious": 0, "level": "tamam", ...}]`

## [x] G-883: Olay etkisinde dönem tabanı: olay günleri belli yıllarda yoğunsa uyarı

**Hedef:** Olay → hedef ölçümünde (İlişki istatistiği) olay günleri belli yıllarda yoğunsa (Wikipedia kaydı yıldan yıla 3.000–8.400 madde) taban oranın dönem payı görünsün; test ve hüküm değişmesin.

**Bitme şartı (test):**
- `analog.year_matched_base(outcome, chosen)` her olayın kendi yılındaki taban oranını olay sayısıyla ağırlıklı ortalar (elle hesaplı örnek) ve istenirse standart hatasını verir
- `event_effect` her penceresinde (yön ve büyüklük) `base_year`, `era_shift` = base_year − base_rate ve `era_warning` verir
- Olaylar hedefin hep yükseldiği yıllarda yoğunsa `era_warning` doğru ve `base_year` tabandan en az 20 puan yüksek
- Yıllara dağılmış rastgele olayda yanlış alarm ≤ %10 (20 tohum × 3 pencere)
- Soru kartında uyarı cümlesi görünür (tarayıcı testi); İngilizce ve Almanca çevirisi var

**Dokunulacak dosyalar:** `src/vela/causal/analog.py`, `src/vela/web/static/js/causal-ask.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, `tests/test_causal_analog.py`, `tests/tarayici/test_nedensellik.py`

**Kapsam dışı:** Testin ya da hükmün tabanını değiştirmek; gece hesaplanan olay etkileri paketi (`effect_pack`); hisse görünümü ve bölüm tablolarında ayrı sütun.

**Örnek girdi → çıktı:** `event_effect(...)["windows"][1]` → `{..., "base_rate": 0.58, "base_year": 0.61, "era_shift": 0.03, "era_warning": True}`

## [x] G-884: Hatalı kapanışlar (sıçrayıp dönen, bozuk dönem) hizalanmış tabloda boş

**Hedef:** Veri hatası olduğu belli kapanışlar (tek günlük ×3 sıçrayıp ertesi gün dönen; kısa sürede çok sayıda sıçrama olan bozuk dönem) getiri ve olay istatistiğine girmesin; gerçek olabilecek kalıcı sıçramalar kalsın.

**Bitme şartı (test):**
- Bir günde ×3'ten büyük sıçrayıp ertesi işlem günü geri dönen kapanış tabloda boş; diğer günler aynı
- Kalıcı tek sıçrama (ör. ÷6,8 ve öyle kalan) boşaltılmaz
- 60 işlem günü içinde en az 3 sıçrama varsa ilk sıçramadan sonuncusuna kadar her gün boş; kalan getirilerde sıçrama yok
- Tahvil getirileri (^IRX…) boşaltılmaz
- Gece özeti `panel.blanked` sembol başına boş gün sayısını, raporu "Hatalı kapanış" satırını verir
- Geleceğe bakmama kuralının bu tek istisnası tablo belgesinde yazılı; program tabloyu yeniden kurar (SCHEMA 9)

**Dokunulacak dosyalar:** `src/vela/data/panel.py`, `src/vela/data/nightly.py`, `src/vela/data/readiness.py`, `src/vela/causal/workspace.py`, `tests/test_panel.py`, `tests/test_nightly.py`

**Kapsam dışı:** Depodaki fiyatları ya da strateji testinin verisini değiştirmek (`quality.clean_prices`); kalıcı sıçramaları düzeltmek.

**Örnek girdi → çıktı:** `bad_days([100, 101, 102, 510, 103])` → `[4. gün]`

## [x] G-888: [gemini] JavaScript kapalıyken uyarı metni göster (`<noscript>`)

**Hedef:** `index.html` JavaScript kapalı tarayıcıda boş sayfa yerine "Adiutorius için JavaScript gerekir" uyarısını gösterir; metin yalnız İngilizcedir (Yağız 20.12: üç dil yerine tek İngilizce satır).

**Bitme şartı (test):**
- `tests/test_noscript_uyarisi.py` (yeni): `index.html` içinde `<body>` içinde tam bir `<noscript>…</noscript>` bloğu var; blok JavaScript kapalıyken çeviri betiği çalışmayacağı için **statik** tek İngilizce satır içerir ("Adiutorius" ve "JavaScript" geçer; Türkçe/Almanca satır yok).
- Mevcut `tests/test_ceviri.py` yeşil kalır. `<noscript>` içindeki her satır `translate="no"` taşıyan bir öğede (ör. `<p translate="no">`) durur; böylece sözlük değişmez.
- Önce test yazılıp başarısız görülür. `bash araclar/hizli_test.sh tests/test_noscript_uyarisi.py tests/test_ceviri.py tests/test_adiutorius_adi.py` yeşil.

**Dokunulacak dosyalar:** `src/vela/web/static/index.html`, `tests/test_noscript_uyarisi.py`

**Kapsam dışı:** CSS dosyaları, JS dosyaları, sayfanın başka bölümleri. Metin tek cümle olur; `<noscript>` içinde etiket (div, p) kullanılacaksa yeni sınıf adı verilmez (`tests/test_olu_css.py` sınıf bekçisi). Açılışta `<html lang>` ve `<title>` değişmez.

**Örnek girdi → çıktı:** Tek `<p translate="no">` satırı: "Adiutorius needs JavaScript to be enabled in the browser." ("Vela" yazılmaz.)

## [x] G-885: Araştırma adaylarında şans testi (Romano-Wolf), 1. parça

**Hedef:** Strateji fikirleri ve Parametre aramadaki karar, bütün adayları birlikte ölçen ve stratejiyi aynı piyasa riskindeki al-tut'la kıyaslayan şans testiyle verilir (deflated Sharpe yerine).

**Bitme şartı (test):**
- Avantajsız rastgele veride en az bir adayın yanlış geçme oranı ~%5'i aşmaz; içine avantaj gömülen veride o aday bulunur
- Aynı denemenin kopyaları çıtayı yükseltmez, bağımsız yeni denemeler yükseltir
- Piyasa riski ve nakit faizi beceri sayılmaz
- Eski adaylar kayıtlı eğrilerinden bir kez hesaplanır, kod yeniden çalışmaz; süren oturumda karar beklenir

**Dokunulacak dosyalar:** `src/vela/validation/luck.py`, `src/vela/research/`, `src/vela/web/research_api.py`, `src/vela/web/static/`, `tests/test_luck.py`, `tests/test_research_chance.py`

**Kapsam dışı:** Öteki test ekranları (G-960), İlişki istatistiği.

## [x] G-950: Enflasyon muhasebesi kullanmayan BIST şirketinin büyütülmüş yıllığı düzeltilir

**Hedef:** THYAO, EREGL, PGSUS gibi enflasyon muhasebesi kullanmayan şirketlerde yıllık ve 4. çeyrek rakamları şirketin açıkladığı rakam olur (Yağız 22.12, kart: "Hepsini sırayla düzelt"; 4 adımın 1.si).

**Bitme şartı (test):** `tests/test_fundamentals.py`
- Dönem başı nakdi 3, 6 ve 9 ayda aynı olan şirkette 2024 ve 2025 yıllığı, 4. çeyreği ve bilançosu katsayısız gelir; ödenmiş sermaye değişmez.
- Sonraki yılın çeyreği yoksa katsayı yıl içinden, çeyreği olmayan eski yılda sonraki yıldan bulunur.
- Dönem başı nakdi her çeyrek büyüyen (enflasyon muhasebesi kullanan) şirketin rakamı değişmez.
- Tek ara dönemi olan şirketin rakamı değişmez.

**Dokunulacak dosyalar:** `src/vela/data/fundamentals.py`, `src/vela/data/fundamentals_pit.py`, `tests/test_fundamentals.py`

**Kapsam dışı:** Çeyreklerin aynı ayın parasına çevrilmesi (2. adım), geçmiş testlerde o günkü para (3. adım), bankaların ayrı sıralanması (4. adım).

**Örnek girdi → çıktı:** THYAO 2025: 12 ay satışı 1.187.816 mn, 1. çeyrek 2026 dönem başı nakdi 83.183, 2025 sonu nakdi 103.411 → katsayı 1,24317 → satış 955.472 mn.

## [x] G-951: BIST finansallarında aynı ayın parası (çeyrekler, son 12 ay, geçmiş testler)

**Hedef:** Enflasyon muhasebesi yapan BIST şirketinde çeyrek, son 12 ay toplamı, büyüme ve geçmiş test oranları aynı ayın parasıyla hesaplanır (Yağız 22.12, kart: "Hepsini sırayla düzelt"; 2. ve 3. adım birlikte, çünkü ikisi de kayda yazılan para ayına dayanıyor).

**Bitme şartı (test):** `tests/test_money_month.py`
- Çeyrek = birikim − önceki birikim × TÜFE oranı; kendi parasıyla hep 100 satan şirkette her çeyrek 100 çıkar.
- Son 12 ay, açıklanan birikimlerden elle bulunan toplamla aynıdır.
- Geçmiş bir gün, o gün bilinen son dönemin parasını görür (Mart 2026 → Aralık 2025 parası).
- Enflasyon muhasebesi yapmayan şirkette, bankada ve yabancı hissede hiçbir rakam çevrilmez.
- Sonraki yılın raporu eski kaydın boş kalemini eski kaydın parasıyla doldurur.
- Finansallar sekmesinde bütün sütunlar son dönemin parasıyladır.

**Dokunulacak dosyalar:** `src/vela/data/money_month.py` (yeni), `src/vela/data/fundamentals.py`, `src/vela/data/fundamentals_pit.py`, `src/vela/web/static/js/financials-view.js`, `css/app.css`, `i18n/*.json`, testler

**Kapsam dışı:** Bankaların faktör sıralamasında ayrılması (G-952), sigorta şirketleri (ölçülmedi).

**Örnek girdi → çıktı:** BİM 2026/Ç3 satışı 270,8 → 245,7 milyar (açıklanan 245,7).

## [x] G-970: Kendi kodunla gün içi, gecelik ve açılış stratejisi (Yağız 22.12)

**Hedef:** Kullanıcının kendi yazdığı strateji açılışta, gün içinde (açılış → kapanış) ve gecelik (kapanış → açılış) işlem yapabilsin; hazır kalıplar ve yapay zeka bölümü değişmesin.

**Bitme şartı (test):**
- `@strateji(..., zaman="gun_ici" | "gecelik" | "acilis")` elle hesaplanan sonuçları verir; maliyet her alım ve satımda düşülür
- Açılışta karar veren kod o günün en yüksek, en düşük, kapanış ve hacmini okuyamaz; `f.dun` / `g.dun` dünkü değerdir
- Açılışı eksik ya da kopya olan günde işlem yapılmaz
- Geriye dönük test (kendi kodu, final), Parametre arama ve tek sembol testi çalışır; kapanış pozisyonu varsayan bölümler açık mesajla reddeder
- Hazır örneklerin hepsi çalışır ve geleceğe bakmaz

**Dokunulacak dosyalar:** `src/vela/engine/sessions.py`, `src/vela/strategies/python_strategy.py`, `src/vela/strategies/sandbox.py`, `src/vela/research/evaluate.py`, `src/vela/web/portfolio_measure.py`, `src/vela/web/strategy_test_api.py`, `src/vela/web/static/js/own-code-examples.js`, testler

**Kapsam dışı:** Saatlik veriyle strateji testi (Yahoo saatlik veriyi 730 gün verir; tamamı final dönemine düşer), çapraz test, toplu test, takip ve alarmda bu zamanlar.

**Örnek girdi → çıktı:** açılış 95, kapanış 98, `gun_ici` → o günün getirisi 98/95 − 1

## [x] G-952: BIST bankaları faktör sıralamasında ayrı

**Hedef:** Karışık bir BIST listesinde bankalar kendi aralarında sıralanır; enflasyon muhasebesi yapan şirketlerle doğrudan karşılaştırılmaz (Yağız 22.12, kart: "Hepsini sırayla düzelt", 4. adım).

**Bitme şartı (test):** `tests/test_factor.py`, `tests/test_score.py`, `tests/test_factor_api.py`
- İki grup kendi içinde sıralanır, yüzdelik yerle birleşir; her grup listede payı kadar yer alır.
- Puanlamada sektörü küçük olan sanayi hissesinin temel puanı bankalardan etkilenmez; teknik puan ortaktır.
- Bugünkü sıralama ve portföy testi notta banka ve diğer hisse sayısını yazar; sadece bankalardan oluşan listede ayırma yoktur.

**Dokunulacak dosyalar:** `src/vela/engine/factor.py`, `src/vela/engine/score.py`, `src/vela/web/factor_api.py`, `src/vela/web/score_api.py`, `static/js/strategy-factor.js`, `i18n/*.json`, testler

**Kapsam dışı:** THYAO gibi 9 şirketin nominal büyümesi, sigorta şirketleri, BIST dışı bankalar.

**Örnek girdi → çıktı:** 2 ucuz banka + 8 hisse, en iyi 3 → önce B1, B2, S0; şimdi S0, S1, B1.



## [x] G-990: BIST hisselerinin 2012 öncesi fiyatı ve yanlış ham kapanışı İş Yatırım'dan (Yağız 22.12)

**Hedef:** Yahoo'nun 2010 öncesi BIST hisse fiyatları bozuk (23 hissede sıfır ya da eksi; endeksle uyumu 0,26–0,82). Veri paketi ve hizalı tablo bu günleri İş Yatırım'dan alsın. Yahoo'nun ham kapanışı 18 hissede yıllarca sabit bir katsayıyla yanlış (CCOLA 2024 öncesi 11 kat): F/K ve piyasa değeri geçmişi bozuk; o da düzelsin.

**Bitme şartı (test):**
- 2012 öncesi günler İş Yatırım'dan, Yahoo'nun ölçeğinde; birleşme gününde fiyat ve hacim sıçramaz
- Ortak gün azsa ya da iki kaynağın oranı sabit değilse Yahoo tablosu aynen kalır
- Ham kapanıştaki kalıcı katsayı hatası parça parça düzelir; günlük küçük fark düzeltilmez
- İş Yatırım'ın dört basamağa yuvarlı kapanışı ham kapanıştan yeniden hesaplanır
- Gece dosyası (`fiyatlar.parquet`) Yahoo'nun verdiği gibi kalır; paket ve `hizali.parquet` birleştirilmiş fiyatı taşır
- Paketten sonra temettü olunca program bozuk geçmişe dönmez
- Kullanıcının bilgisayarındaki eski önbellek bir kez yenilenir
- İndirme sadece eksik ve çok eskimiş hisseleri ister; süre sınırı ve hata geceyi durdurmaz

**Dokunulacak dosyalar:** `src/vela/data/old_prices.py`, `src/vela/data/nightly.py`, `src/vela/data/pack.py`, `src/vela/data/pack_sync.py`, `src/vela/data/loader.py`, `tests/test_old_prices.py`

**Kapsam dışı:** Veri anahtarı olmayan kullanıcı (Yahoo'yu doğrudan okur); borsadan çıkan hisseler.

**Örnek girdi → çıktı:** TSKB 2005'ten bugüne 55,6 kat (Yahoo) → 159,5 kat (İş Yatırım ile).


## [x] G-992: Faiz verisinde FRED kapalıyken yedek kaynak (ECB, BIS)

**Hedef:** FRED, GitHub makinelerine zaman zaman 403 veriyor (19–21.12); USD ve EUR politika faizi o günlerde güncellenmiyor. FRED cevap vermezse aynı seri asıl kaynağından okunsun.

**Bitme şartı (test):**
- FRED hata verince EUR mevduat faizi ECB'den, USD hedef aralığının ortası BIS'ten okunur
- FRED cevap verirken yedeğe gidilmez
- İkisi de cevap vermezse eskisi gibi hata bildirilir, eldeki dosya bozulmaz

**Dokunulacak dosyalar:** `src/vela/data/rates_fetch.py`, `tests/test_rates_fetch.py`, `veri/faiz/README.md`

**Kapsam dışı:** ABD enflasyonunun (cpi_us) yedeği; İlişki istatistiği.

**Örnek girdi → çıktı:** FRED 403 → `EUR.csv` ECB `FM/D.U2.EUR.4F.KR.DFR.LEV` serisiyle güncellenir.

## [x] G-1000: Strateji testi hızlansın (6. sadeleştirme ve hız turu, 1. parça)

**Hedef:** Strateji testinin hesap dışı süresi azalsın, sonuç değişmesin (Yağız 22.12: "optimizasyon ve ölü kodları temizleme").

**Bitme şartı (test):** `tests/test_macro.py`, `tests/test_hiz_g1000.py`
- Değişmeyen makro seri dosyası bir kez okunur; yeniden yazılan ya da silinen dosya bellekten verilmez.
- Rejim tablosunun şans olasılığı tam sayılarla yapılan kesin hesapla aynıdır (birkaç gün farklı seriler dahil) ve 25 yıllık seride 20 MB'tan az bellek kullanır.

**Dokunulacak dosyalar:** `src/vela/data/macro.py`, `src/vela/metrics/regime.py`, testler

**Kapsam dışı:** Finansal oranların her istekte yeniden hesaplanması (G-1002).

## [x] G-953: BIST'te büyüme herkes için enflasyondan arındırılmış

**Hedef:** Enflasyon muhasebesi yapmayan BIST şirketlerinin (THYAO gibi 9 şirket, bankalar, sigortalar) satış ve kâr büyümesi, yapanlarınkiyle aynı temelde hesaplanır (Yağız 22.12, kart: "Hepsini sırayla düzelt"; koordinatör 22.12: açık kalan noktalar).

**Bitme şartı (test):** `tests/test_money_month.py`
- Satışı 100'den 150'ye çıkan şirkette TÜFE %25 ise büyüme %50 değil %20; akım ve bilanço rakamları nominal kalır.
- Yabancı hissede, tablosu lira olmayan şirkette ve 2022 öncesinde büyüme değişmez.
- Bugünkü sıralamada gösterilen iki girdi, gösterilen büyümeyi verir.
- Finansallar sekmesinde büyüme arındırılır ve not yazar.
- Eski sürüm kayıt (yenilenene kadar) ikinci kez arındırılmaz.

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py`, `src/vela/data/fundamentals.py`, `static/js/financials-view.js`, `i18n/*.json`, testler

**Kapsam dışı:** Sigortaların faktör sıralamasında ayrılması (listede 3 şirket).

**Örnek girdi → çıktı:** THYAO son 12 ay satış büyümesi %40,9 → %7,6.

## [x] G-991: 2005 öncesi döviz kurları ECB'den (Yağız 22.12)

**Hedef:** Yahoo'da USDTRY ve EURTRY 2005'te, EURUSD ve GBPUSD Aralık 2003'te başlıyor; GBPTRY'nin eski günleri eski lira ve 617 iş günü boş. Bu yüzden USD ile ölçülen BIST testi 2005'ten önceye gidemiyor. Eksik günler Avrupa Merkez Bankası'nın günlük kurlarından tamamlansın.

**Bitme şartı (test):**
- Beş kur 2000'den başlar, çapraz hesap doğru, TRY baştan yeni lira
- GBPTRY'nin eski liralı günleri yenileriyle değişir; Yahoo'nun güvenilir günleri aynı kalır
- Yahoo ile %5'ten çok ayrışan kaynak kullanılmaz
- Kurlar bir kez iner; ECB hatası hisselerin indirilmesini durdurmaz

**Dokunulacak dosyalar:** `src/vela/data/old_prices.py`, `src/vela/data/nightly.py`, `tests/test_old_prices.py`

**Kapsam dışı:** Veri anahtarı olmayan kullanıcı; 2005 sonrası kur; 2000 öncesi.

**Örnek girdi → çıktı:** 2000-05-02 USDTRY: boş → ECB'nin euro/TL ve euro/dolar kurundan yaklaşık 0,61.

## [x] G-1001: Ekrandan çağrılmayan eski tarama silinsin (6. sadeleştirme ve hız turu, 2. parça)

**Hedef:** Grafik altındaki eski parametre taramasının (G-112, ekranı G-844'te kalktı) sunucu kodu silinir.

**Bitme şartı (test):** `tests/test_olu_kod.py`
- Sayfanın çağırmadığı `/api` yolu kalmaz; bilerek duranlar nedeniyle `IZINLI_YOLLAR`'dadır.

**Dokunulacak dosyalar:** `web/sweep_api.py`, `validation/code_sweep.py`, `validation/walkforward.py`, `validation/dsr.py`, `strategies/sandbox.py`, testler

**Kapsam dışı:** İleri test karnesi (`/api/karne`, `/api/forward`), ilişki istatistiği yolları.

## [x] G-995: BIST 30 ve BIST 100'ün geçmiş üyeleri (Yağız 22.12)

**Hedef:** BIST testleri bugünkü üyelerle yapılıyordu; endeksten düşen ve kapanan şirketler yoktu. Eşit ağırlıkta bugünkü liste, o günkü üyelere göre yılda ~7 puan fazla gösteriyordu.

**Bitme şartı (test):** `tests/test_membership.py`, `tests/test_old_prices.py`, `tests/test_kap.py`, `tests/test_finansal_gece.py`
- 2000-04'ten beri her ayın başında BIST 30'da 30, BIST 100'de 100 üye vardır; bilinen değişiklikler (Enerjisa, MLP Sağlık) KAP'taki gününde olur
- Eski üyelerin hepsi katalogdadır (İttifak Holding hariç: fiyatı yok); borsadan çıkmış 42 hisse Yahoo'ya, KAP'a ve bilanço kaynağına sorulmaz, fiyatı İş Yatırım geçmişinden gelir
- 2017-07-01'den önce başlayan test, üyeliğin tahmin olduğunu söyler
- Eski üyeler ilişki istatistiğinin hizalanmış tablosuna girmez

**Dokunulacak dosyalar:** `veri/endeks_degisiklikleri.csv`, `veri/semboller.csv`, `veri/semboller_kaynak.md`, `src/vela/data/membership.py`, `src/vela/data/symbols.py`, `src/vela/data/old_prices.py`, `src/vela/data/nightly.py`, `src/vela/data/pack_sync.py`, `src/vela/data/kap.py`, `src/vela/data/finansal_gece.py`, `src/vela/web/universe.py`, `src/vela/web/static/i18n/*.json`, `.github/kontrol/sembol_kontrol.py`, testler, `src/vela/causal/sectors.py` (davranış aynı kalsın diye)

**Kapsam dışı:** İlişki istatistiği; MDAX, NASDAQ-100, FTSE ve Nikkei'nin geçmişi; eski üyelerin bilançolarının gece hazırlanması (program istenince indirir).

**Örnek girdi → çıktı:** BIST 100 eşit ağırlık 2006–2026: bugünkü üyeler yılda %29,8 → o günkü üyeler %22,3 (XU100 %17,1, temettüsüz).

## [x] G-1002: Finansal oranların dönem özetleri bellekte (6. sadeleştirme ve hız turu, 3. parça)

**Hedef:** Puanlama, faktör testi ve toplu test, hisse başına dönem özetlerini her istekte baştan hesaplamaz; sonuç değişmez.

**Bitme şartı (test):** `tests/test_oran_bellegi.py`
- Aynı kayıtla ikinci istek dönem özeti hesaplamaz; yeni fiyatla oranlar yeni çıkar.
- Düzeltilen kayıt, yeni TÜFE dosyası ve arındırma ayarı eski özeti kullanmaz.

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py`, `src/vela/data/money_month.py`, testler

**Kapsam dışı:** Oranların tanımı.

## [x] G-993: Yahoo'nun hatalı kur günleri ECB ile düzelsin (Yağız 22.12)

**Hedef:** Yahoo'nun kurlarında tek günlük yanlış kapanışlar var (EURUSD 2008-12-08: 1,27 → 1,49 → 1,29) ve dört günün en yüksek/en düşüğü imkânsız (GBPTRY 280,54). Bunlar testlerde sahte kâr, zarar ve stop üretir. ECB'nin günlük kurlarıyla düzelsin; USDCHF, USDCAD ve AUDUSD de 2000'e uzasın.

**Bitme şartı (test):**
- ECB'nin önceki, aynı ve sonraki gününün aralığından %5'ten çok ayrılan kapanış ECB'den gelir; öteki günler aynı kalır
- Gerçek büyük hareketler ve henüz sonraki ECB günü olmayan gün değişmez; kaynaklar sürekli ayrışıyorsa hiçbir gün değişmez
- %20'den uzak en yüksek/en düşük mumun gövdesine çekilir
- Program paketi canlı günlerle birleştirirken düzeltilmiş kur günleri kalır
- Kurlar haftada bir tek istekle yenilenir; eksik cevap saklananın yerine geçmez

**Dokunulacak dosyalar:** `src/vela/data/old_prices.py`, `src/vela/data/pack_sync.py`, `tests/test_old_prices.py`

**Kapsam dışı:** Veri anahtarı olmayan kullanıcı; %2–3'lük küçük hatalar (gerçek hareketten ayrılamıyor); emtia ve endeksler.

**Örnek girdi → çıktı:** 2008-12-08 EURUSD kapanışı 1,4918 → 1,2854.

## [x] G-997: Alman şirketlerinin uzun mali geçmişi

**Hedef:** DAX şirketlerinde F/K, PD/DD, ROE, büyüme gibi kurallar son 4 yılda değil, yaklaşık 2000'den beri denenebilsin (Yağız 22.12: "veri çekebileceğimiz başka yerler", 23.12: "DAX'a odaklanalım").

**Bitme şartı (test):**
- ariva.de sayfasından yıllık kalemler okunur; çeyrekler, boş ve sıfır hücreler alınmaz; "1997/1998" mali yılı 1998'de biter
- Yahoo'nun yılları değişmez, sadece öncesi eklenir; açıklanma günü dönem sonu + 120 gün
- İki kaynağın ortak yıllarında tutmayan kalem o şirkette hiç alınmaz
- Pay sayısı iki yoldan hesaplanır; ayrıldıkları yıldan öncesi boş kalır
- Gece işi her şirketi bir kez okur; hata Yahoo'nun kaydını bozmaz ve sonraki gece yeniden denenir

**Dokunulacak dosyalar:** `src/vela/data/german_history.py`, `src/vela/data/finansal_gece.py`, `src/vela/data/fundamentals_pit.py`, `tests/test_alman_gecmisi.py`

**Kapsam dışı:** Çeyrekler, Linde (2018 öncesi Praxair), Almanya dışındaki şirketler, programdan ariva.de'ye istek.

**Örnek girdi → çıktı:** SAP.DE → ilk yıl 2022 yerine 1996; Haziran 2010 F/K'sı 25.

## [x] G-994: Albaraka'nın (ALBRK) bilançosu okunsun (Yağız 22.12)

**Hedef:** BIST 100'de İş Yatırım tablosu okunamayan tek şirket Albaraka'ydı ("tablo biçimi tanınmadı"): katılım bankalarının kalem kodları mevduat bankalarından farklı. Tablolar, oranlar ve ayrıntılı kalemler onun için de gelsin.

**Bitme şartı (test):**
- Katılım bankası biçimi kendi kodlarıyla tanınır; varlık, yükümlülük, özkaynak, borç, gelir, net kâr, pay sayısı doğru kalemden gelir
- Çeyrek birikimden hesaplanır; ayrıntılı görünümde "Mevduat" yerine "Toplanan fonlar" yazar; yeni adların İngilizcesi ve Almancası var

**Dokunulacak dosyalar:** `src/vela/data/fundamentals.py`, `src/vela/data/financial_items.py`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, `tests/test_fundamentals.py`

**Kapsam dışı:** Banka ve sigorta biçimleri; BIST 100 dışındaki katılım bankaları.

**Örnek girdi → çıktı:** ALBRK 2025 yıllık: hata → net kâr 15,0 milyar TL, özkaynak 28,7 milyar TL.

## [x] G-1010: Takibin yanında kanıt için gereken süre (Yağız 23.12)

**Hedef:** Kullanıcı sanal portföydeki kısa sonucun ne zaman kanıt sayılacağını görsün.

**Bitme şartı (test):**
- Süre ve 6 aylık olasılık elle hesapla aynı (7,85 yıl, %10,5); birlikte izlenen takip arttıkça uzar
- Yapay kayıtta karnenin hükmü bu olasılıklarla "iyi" çıkar
- `/api/paper` ve `/api/karne` süreyi verir; takip tablosunda "Süre / gereken" sütunu ve açıklaması var

**Dokunulacak dosyalar:** `src/vela/forward/scorecard.py`, `src/vela/web/paper_api.py`, `src/vela/web/static/js/research-saved.js`, `src/vela/web/static/index.html`, çeviriler, testler

**Kapsam dışı:** Karne ekranını geri getirmek; hüküm kuralını değiştirmek.

## [x] G-1013: Kalite puanına brüt kâr / toplam varlık (Yağız 23.12)

**Hedef:** 69 puanın kalite grubuna dördüncü ölçü olarak brüt kâr / toplam varlık girsin.

**Bitme şartı (test):**
- Oran elle hesapla aynı; brüt kâr yoksa ya da satıştan büyükse boş
- Ölçü kalitenin dörtte biridir; brüt kârı olmayan şirket ceza almaz; finans ve sağlık hizmetleri şirketinde kullanılmaz ve nedeni yazılır
- Puan tablosunda yüzde olarak görünür; İngilizce sayfada Türkçe metin kalmaz

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py`, `src/vela/engine/score.py`, `src/vela/indicators/timeframe.py`, `src/vela/web/score_api.py`, `veri/semboller.csv`, `src/vela/web/static/js/factor-score.js`, `src/vela/web/static/js/indicator-panel.js`, `src/vela/web/static/index.html`, çeviriler, testler

**Kapsam dışı:** Grup ağırlıkları; geçmiş puan testini tekrarlamak; SEC brüt kâr hesabını düzeltmek.

## [x] G-1011: Parametre aramada bütün ayarların ortalaması (Yağız 23.12)

**Hedef:** En iyi ayarın yanında bütün ayarların ortalaması ve al-tut görünsün.

**Bitme şartı (test):**
- Ortalama, en iyi ve al-tut'u geçen ayar sayısı elle hesapla aynı; hatalı ve 3'ten az işlemli ayar girmez
- Çok adaylı (kısaltılmış) oturumda da aynı sonuç gelir; sayfada üç satırlık tablo görünür

**Dokunulacak dosyalar:** `src/vela/research/param_map.py`, `src/vela/web/research_api.py`, `src/vela/web/static/js/param-map.js`, `src/vela/web/static/js/param-search.js`, çeviriler, testler

**Kapsam dışı:** Ayarları birlikte kullanan portföy; sıralamayı ya da kararı değiştirmek.

## [x] G-996: DAX'ın eski üyeleri ve Linde'nin yanlış fiyatı (Yağız 23.12)

**Hedef:** DAX testlerinde Wirecard, Covestro ve eski Metro eksikti (fiyat sembolü bilinmiyordu); `LIN.DE`'nin 2018-10-29'dan önceki Yahoo verisi başka şirketin bozuk serisi ve testlere bir günde %93 sahte kazanç koyuyordu.

**Bitme şartı (test):** `tests/test_dax_eski_uyeler.py`
- Kodun başka şirkete ait ya da donuk ilk günleri indirmede, eski önbellekte ve gece dosyasında atılır; öteki semboller değişmez
- Wirecard, Covestro, eski Metro, KarstadtQuelle ve Linde plc üye oldukları günlerde sayılır ve fiyat sembolleri katalogdadır
- 2018-10-31'den beri fiyatı olmayan DAX üyesi yoktur

**Dokunulacak dosyalar:** `src/vela/data/loader.py`, `src/vela/data/nightly.py`, `src/vela/data/rates.py`, `src/vela/engine/market_rules.py`, `.github/kontrol/bilinen_sorunlar.csv`, `veri/semboller.csv`, `veri/endeks_degisiklikleri.csv`, `veri/semboller_kaynak.md`, testler

**Kapsam dışı:** 2012 öncesinin öteki eksik üyeleri (ücretsiz kaynakta yok); Alman bilançoları (ayrı görev).

**Örnek girdi → çıktı:** DAX üyeleri eşit ağırlık 2010–2026: yılda %8,6 → %7,8 (Wirecard'ın batışı dahil, sahte Linde kazancı hariç).

## [x] G-1012: En iyi 5 işlem olmadan getiri (Yağız 23.12)

**Hedef:** Sonucun birkaç işleme dayanıp dayanmadığı tek testte ve aday raporunda görünsün.

**Bitme şartı (test):**
- En çok kazandıran işlemler elle hesapla aynı seçilir; zarar eden işlem çıkarılmaz; açığa satış ve eksik fiyat çalışır
- Tek testin sayısı, o günler nakde çevrilip motor yeniden çalıştırılınca aynı çıkar; gün içi stratejide de
- 5 ve daha az işlemde sayı yerine uyarı

**Dokunulacak dosyalar:** `src/vela/metrics/trades.py`, `src/vela/research/evaluate.py`, `src/vela/web/strategy_test_api.py`, `src/vela/web/static/js/best-trades.js`, `src/vela/web/static/js/strategy.js`, `src/vela/web/static/js/research-report.js`, çeviriler, testler

**Kapsam dışı:** Portföy, toplu test ve faktör testi ekranları.

### Atölyenin ölçümü ve eski veri (Yağız 23.12, kart: "Ölçümü düzelt, eski veriyi ekle")

## [x] G-1030: OECD güven serileri strateji testinde kullanılamaz

**Hedef:** Geçmiş değerleri sonradan değişen 8 güven serisi (`is_guveni_*`, `tuketici_guveni_*`) hiçbir strateji testinde kullanılamaz; bunları kullanmış eski adaylar geçersiz görünür.

**Bitme şartı (test):**
- Bu serilerden birini kullanan kod, formül ve kural stratejisi nedenini söyleyen hata verir; grafik ve grafik formülü çalışmayı sürdürür
- Kayıtlı eski adayın kararı "geleceğe bakıyor" olur, final dönemi sunucuda da açılmaz, ayrıntıda nedeni yazar
- Alarm ve süren takipler (bugünün sinyali) çalışmayı sürdürür; bu serilerle yeni takip başlamaz
- Parametre arama haritası geçersiz adayları saymaz
- Yapay zekânın gösterge listesinde ve kural kurucuda bu seriler yok

**Dokunulacak dosyalar:** `src/vela/indicators/external_series.py`, `src/vela/strategies/sandbox.py`, `src/vela/strategies/formula_strategy.py`, `src/vela/strategies/rules.py`, `src/vela/research/gemini.py`, `src/vela/research/session.py`, `src/vela/research/param_map.py`, `src/vela/web/alarms_api.py`, `src/vela/web/paper_api.py`, `src/vela/web/static/js/indicators.js`, `src/vela/web/static/js/research.js`, `src/vela/web/static/i18n/en.json`, `src/vela/web/static/i18n/de.json`, testler

**Kapsam dışı:** İlişki istatistiği (`src/vela/causal/`); yerine geçecek veri (G-1034).

**Örnek girdi → çıktı:** `g.tuketici_guveni_de() > 100` → "tuketici_guveni_de strateji testinde kullanılamaz: …".

## [x] G-1160: Toplu ve çapraz testte al-tut da sadece üyelik günlerinde ölçülsün

**Hedef:** Endeks listesinde strateji ile al-tut aynı günleri karşılaştırsın (hata avı 3. tur, bulgu 1).

**Bitme şartı (test):**
- Her gün alımda kalan strateji DAX 40, BIST 30 gibi listede her satırda al-tut'la aynıdır: fark 0, "yendi" 0, çapraz test "karışık"
- Endeksten çıktığı gün taban kilitli hisseyi al-tut da ertesi gün satar
- Kendi listende sonuç değişmez

**Dokunulacak dosyalar:** `src/vela/web/batch_api.py`, `src/vela/validation/cross_symbol.py`, `static/js/cross-test.js`, çeviriler, `tests/test_membership.py`, `tests/test_cross_symbol.py`

**Kapsam dışı:** Portföy özeti (zaten doğru), geçmişe yazılmış toplu test sonuçları.

**Örnek:** 2018'de endekse giren hisse 2000–2018 arasında 100 kat yükseldiyse o yükseliş artık al-tut'a yazılmaz.

## [x] G-1038: Endeks ve emtiada açığa satışın teminatı da faiz kazansın

**Hedef:** Açığa satan endeks stratejisi, teminatı faizde duran vadeli satış gibi ölçülsün (Yağız 23.12: "vadeli olanlarıda işin içine kat").

**Bitme şartı (test):**
- Kısa pozisyon, adedi sabit ve her gün hesaplaşan bağımsız vadeli hesabıyla yılda 0,2 puandan az ayrışır
- Alım pozisyonları, hisse ve faizsiz hesap bit bit aynıdır
- Tek test, toplu test, strateji karması ve atölye aynı sonucu verir; hep açıkta durmanın şans testinde avantajı ~0'dır

**Dokunulacak dosyalar:** `src/vela/engine/{backtest,portfolio}.py`, `src/vela/metrics/trades.py`, `src/vela/research/evaluate.py`, `src/vela/data/symbols.py`, `src/vela/web/{assumptions,portfolio_measure,strategy_test_api,batch_api,portfolio_api}.py`, `src/vela/ui/logic.py`, çeviriler, `tests/test_short_interest.py`

**Kapsam dışı:** Hissenin satış tutarı faizi ve ödünç maliyeti, döviz, fiyat endeksine temettü eklemek, sanal portföy.

**Örnek:** Fiyat hiç oynamaz, faiz %4: −1'de duran DAX yılda ~%8 kazanır (eskiden %0).

## [x] G-1161: Karşılaştırma endekslerinin 2000 öncesi yılları ve "Eksik veri" uyarısı

**Hedef:** S&P 500'e göre göreli güç kullanan strateji 1995'ten koşulunca 2000'e kadar sessizce nakitte kalmasın.

**Bitme şartı (test):**
- ^GSPC, ^FTSE ve ^N225 1985-10-01'den gelir; o yıllarda dolar, sterlin ve yen nakdinin faizi de vardır
- Göstergenin okuduğu endeks ya da makro seri testten 30 günden geç başlıyorsa tek test, toplu test, karma, karşılaştırma, çapraz test, atölye ve Parametre arama "Eksik veri" uyarısı gösterir
- Başlangıç günü serinin ilk gününden sonraysa uyarı çıkmaz; nedensellik tablosu değişmez

**Dokunulacak dosyalar:** `src/vela/data/{history,rates_fetch}.py`, `src/vela/indicators/{coverage,relative,external_series}.py`, `src/vela/strategies/sandbox.py`, `src/vela/research/{session,store}.py`, `src/vela/web/{strategy_test,batch,portfolio,research}_api.py`, sayfa dosyaları, çeviriler, `veri/faiz/gecmis/{GBP,JPY}.csv`, `tests/test_late_series.py`

**Kapsam dışı:** BIST 100'ün 2000 öncesi (Yahoo'da 1997, TL faizi 2002'den), finansal oranların geç başlaması, temettülü endeksler.

**Örnek:** Test 02.01.1995'te, işsizlik verisi 2005'te başlıyorsa: "Eksik veri: İşsizlik oranı – Türkiye serisi … gününde başlıyor".

## [x] G-1037: Atölyede isteğe bağlı başlangıç günü

**Hedef:** Testler seçilen günden (ör. 1995) ölçülebilsin (Yağız 23.12: "internetin oldugu zamandan itibaren testleri gerçekleştir").

**Bitme şartı (test):**
- Al-tut, şans testi kaydı, kayan pencere ve eğri o günden başlar; gösterge önceki veriyle hazırdır
- Gün oturumda saklanır, "Dönem" ve "Başlangıç günü" satırında görünür; final gününden sonrası reddedilir
- Boşken sonuçlar aynıdır

**Dokunulacak dosyalar:** `src/vela/research/{session,store}.py`, `src/vela/web/research_api.py`, `static/index.html`, `static/js/{research,param-search}.js`, çeviriler, `tests/test_research_start.py`, `tests/tarayici/test_arastirma_kaynak.py`

**Kapsam dışı:** Çapraz test ve toplu test; bitiş günü.

## [x] G-1036: "Kendi stratejini yaz"da Ayarlar menüsü ekrandan taşmaz

**Hedef:** Geriye dönük test sayfasında hangi kaynak seçili olursa olsun Ayarlar menüsü bütünüyle ekranda açılır; "Varsayımlar" düğmesine ulaşılır.

**Bitme şartı (test):**
- 1024 ve 1400 piksel genişlikte üç kaynakta da menü ekranın içinde kalır ve "Varsayımlar" tıklanabilir

**Dokunulacak dosyalar:** `src/vela/web/static/css/app.css`, `tests/tarayici/test_arastirma_kaynak.py`

**Kapsam dışı:** Menünün içeriği ve öteki sayfalar.

**Örnek girdi → çıktı:** 1024 piksel, "Kendi stratejini yaz": menünün sol kenarı önce −524, şimdi 0'ın sağında.

## [x] G-1035: Eski sürümden kalan DAX dosyası testi sessizce 2000'den başlatmaz

**Hedef:** 2000 öncesi verisi olan endeksin (DAX, NASDAQ-100) kayıtlı dosyası o yılları taşımıyorsa, yeni yazılmış olsa bile hemen tazelenir; tazelenemezse ekranda söylenir.

**Bitme şartı (test):**
- 2000'den başlayan taze dosya ilk açılışta 1987'ye uzar; uzamış dosya 6 saat yeniden indirilmez
- Eski yıllar indirilemezse grafikte ve testlerde veri uyarısı çıkar; atölyede oturumun durumunda "Eksik veri" satırı görünür
- Kaynak en çok 10 dakikada bir yeniden denenir

**Dokunulacak dosyalar:** `src/vela/web/app.py`, `src/vela/data/history.py`, `src/vela/web/research_api.py`, `src/vela/web/static/js/research.js`, çeviriler, `tests/test_research_api.py`

**Kapsam dışı:** Tazelik süresi (6 saat) ve öteki semboller.

**Örnek girdi → çıktı:** 1 saat önce eski sürümle yazılmış ^GDAXI dosyası: önce 2000-01-03'ten, şimdi 1987-12-30'dan.

## [x] G-1033: DAX ve NASDAQ-100 testleri 2000 öncesini de kullanır

**Hedef:** DAX (1987'den) ve NASDAQ-100 (1985'ten) endekslerinin fiyatı ve o yılların faizi programa gelir; atölyede bu endekslerin testi daha uzun geçmişle yapılır.

**Bitme şartı (test):**
- DAX 1987-12-30'dan, NASDAQ-100 1985-10-01'den indirilir; öteki semboller 2000'den. 2000'den başlayan kayıt bir kez uzar (gece işi, program deposu)
- Veri paketi eski yılları henüz taşımıyorsa o yıllar Yahoo'dan gelir; Yahoo kapalıysa hata yutulmaz, sonra yeniden denenir
- Sepette ya da listede bütün semboller eskiden başlamıyorsa test 2000'de başlar
- 2000'den ölçülmüş hazır kalıplar uzun geçmişle yeniden denenebilir
- 1999 öncesi faiz: euro için Almanya (BIS D.DE), dolar için BIS D.US; var olan satırlar değişmez
- `g.faiz_*` ve `g.reel_*` göstergeleri de eski kararları okur (euroda 2014, dolarda 2008 öncesi boştu); nedensellik tablosu değişmez
- 2000'den ölçülmüş adayın final testi 2000'den başlayan geçmişle yapılır; sayfadaki "Dönem" gerçekten ölçülen dönemdir
- Örnek kodda not: haftalık ve aylık değerler her güne yazılır, `.shift` gün sayar

**Dokunulacak dosyalar:** `src/vela/data/history.py` (yeni), `src/vela/data/nightly.py`, `src/vela/data/pack_sync.py`, `src/vela/data/rates_fetch.py`, `src/vela/data/external.py`, `src/vela/indicators/external_series.py`, `src/vela/research/store.py`, `src/vela/web/` (`app.py`, `assumptions.py`, `universe.py`, `research_api.py`, `batch_api.py`, `portfolio_api.py`, `factor_api.py`, `static/js/research-symbols.js`, `static/js/strategy.js`), çeviriler, `veri/faiz/`, testler

**Kapsam dışı:** Hizalı tablo (nedensellik) 2000'de başlar; öteki endeksler; DAX'ın 1993 öncesi gün içi fiyatları (kaynakta yok).

**Örnek girdi → çıktı:** DAX endeksi, geliştirme dönemi: önce 2000-01-03 – 2024-11-28, şimdi 1987-12-30 – 2024-11-28.

## [x] G-1032: Endeks listesinde yapılan araştırma ve al-tut o günün üyeleriyle ölçülür

**Hedef:** Strateji atölyesinde hisse listesi (ör. DAX 40, S&P 500) seçilince her hisse sadece endekste olduğu günlerde pozisyon alır; endeksten çıkmış şirketler de teste girer; al-tut da her gün o günün üyelerine eşit dağıtılır.

**Bitme şartı (test):**
- Endekse sonradan giren hissenin girişten önceki yükselişi ne stratejiye ne al-tut'a yazılır; fiyatı biten eski üye payda tutmaz
- Araştırma oturumu eski üyeleri ayrı saklar; keşif listesi bugünkü üyeler olarak kalır; toplu testle aynı sayı çıkar
- Bu kuraldan önceki oturumların hesabı (final testi dahil) değişmez; hazır kalıplar yeni kuralla yeniden denenebilir
- Toplu test ve strateji karmasının al-tut'u da o günün üyeleriyle
- Seçim kutusunun altında üyelik geçmişi olan listede (DAX 40, S&P 500) doğru açıklama; DAX ve MDAX endeksinde "temettüler dahil"
- Tabanda kilitli günde endeksten çıkan hisse satılana kadar hesapta kalır; raporun sembol satırları da üyelik günlerini ölçer
- Keşifte denenen eski üyeler çapraz testte sayılmaz (kayıtlı stratejide ayrı satır), kâğıt işlem takibine girmez
- Süre tahmini eski üyeleri sayar; araştırma sembolleri birlikte ve sınırda bekleyerek indirir

**Dokunulacak dosyalar:** `src/vela/research/evaluate.py`, `src/vela/research/store.py`, `src/vela/web/universe.py`, `src/vela/web/research_api.py`, `src/vela/web/portfolio_measure.py`, `src/vela/web/batch_api.py`, `src/vela/web/portfolio_api.py`, `src/vela/web/app.py`, `src/vela/ui/saved_strategies.py`, `src/vela/web/static/js/` (`research-symbols`, `research-saved`, `research-report`, `cross-test`), çeviriler, testler

**Kapsam dışı:** Üyelik geçmişi olmayan listeler (G-995); fiyatı bulunamayan eski üyeler.

**Örnek girdi → çıktı:** Eşit ağırlık, 2000–2024, maliyetsiz: DAX 40 yılda %11,2 → %5,7; S&P 500 %18,0 → %12,3.

## [x] G-1031: 2014 (euro), 2008 (dolar) ve 2014 (TL) öncesindeki faiz boştaki paraya sayılır

**Hedef:** Geçmişe dönük testte boştaki para, `veri/faiz/gecmis/` dosyalarındaki eski kararların faizini de kazanır (euro ve dolar 1999'dan, TL 2002'den).

**Bitme şartı (test):**
- Euro ve dolarla 2000'de başlayan testte "faiz verisi … tarihinde başlıyor" notu çıkmaz; 2001'de nakit euroda %3'ten, dolarda %1,5'ten fazla kazandırır
- Ana dosyanın başladığı günden sonraki getiri değişmez
- Önceden hesaplanmış adayın şans testi, eğrisindeki eski nakit hesabıyla yapılır
- "Mevduat" karşılaştırması da eski yılları kapsar

**Dokunulacak dosyalar:** `src/vela/data/cash.py`, `src/vela/data/rates.py`, `src/vela/ui/logic.py`, `src/vela/web/benchmarks.py`, `src/vela/web/portfolio_measure.py`, `src/vela/web/research_api.py`, `veri/faiz/README.md`, testler

**Kapsam dışı:** Faiz göstergeleri (`faiz_eur` …) ve reel faiz; kayıtlı eski sonuçları yeniden hesaplamak.

**Örnek girdi → çıktı:** DAX'ta 215 hazır kalıp: yıllık getiri ortanca +0,46 puan; NASDAQ-100'de +0,64 puan.

## [x] G-1050: Yeni başlıklar da batch işiyle sınıflansın (Yağız 23.12)

**Hedef:** Tarama canlı istek yanıtı beklediği için kırmızı bitmesin; yeni başlıklar bekleyen satırlarla aynı yoldan, yarı fiyatla sınıflansın.

**Bitme şartı (test):**
- `--bekleyen batch` taramasında yeni başlıklar canlı istek olmadan aynı taramanın batch işine girer; sonraki tarama cevabı toplar
- Ön filtrenin elediği başlık işe girmez; gönderim reddedilirse ya da iş listesi bozuksa başlıklar bekler, kaybolmaz
- `--yeni canli` eski canlı yola döndürür

**Dokunulacak dosyalar:** `src/vela/causal/headline_log.py`, `src/vela/causal/scan_health.py`, testler

**Kapsam dışı:** `vela-veri` iş akışı; batch işinin boyutu; model ve istem.

## [x] G-1051: Haber sayfaları eskiyse kendiliğinden güncellensin (Yağız 23.12)

**Hedef:** Başlıklar ve Haber arşivi düğmeye basmadan güncel olsun.

**Bitme şartı (test):**
- 4 saatten eski başlık listesi sayfa açılınca güncellenir; hiç güncellenmemiş liste güncellenmez
- 4 saatten eski arşivde sayfa açılınca sadece haber dosyaları iner; fiyat paketi ve onun denetim zamanı değişmez
- Güncel arşivde ya da anahtar ve giriş yokken indirme denenmez

**Dokunulacak dosyalar:** `src/vela/web/news_api.py`, `src/vela/data/news_sync.py`, `src/vela/data/pack_sync.py`, `src/vela/web/static/js/{api,news,news-archive}.js`, testler

**Kapsam dışı:** "Arşivi güncelle" düğmesinin davranışı; fiyat paketinin eşitleme sıklığı.

## [x] G-1052: "Sınıflanmadı" yerine "Elendi" ve "Bekliyor" ayrı görünsün (Yağız 23.12)

**Hedef:** Arşivde bilerek elenen satır, henüz sınıflanmamış satırdan ayırt edilsin.

**Bitme şartı (test):**
- Ön filtrenin elediği satır "Elendi", bekleyen satır "Bekliyor" etiketiyle döner; diğer türsüz satır "Sınıflanmadı" kalır

**Dokunulacak dosyalar:** `src/vela/web/news_api.py`, çeviriler, testler

**Kapsam dışı:** Arşiv dosyalarının biçimi.

## [x] G-233: Endekse göre göreli güç, 2. parça: strateji testi, formül ve kural kurucu (Yağız 11.12)

**Hedef:** `goreli_guc` strateji testinde (kod, formül, kural kurucu) da değer versin. Şimdi endeks mumları sadece grafik isteğinde okunuyor; strateji kodu ayrı süreçte çalıştığı için değer boş kalıyor, kural kurucuda gizli.

**Bitme şartı (test):**
- Strateji testi isteği endeksin günlük mumlarını da okur ve strateji sürecine verir; `goreli_guc(0, 20) > 0` formülü sahte veride işlem üretir
- Kural kurucuda `goreli_guc` seçilebilir (`CHART_ONLY_INDICATORS`'tan çıkar)
- Geleceğe bakmama testi endeks verisiyle geçer

**Dokunulacak dosyalar:** `src/vela/web/app.py`, `src/vela/strategies/sandbox.py`, `src/vela/indicators/relative.py`, `src/vela/web/static/js/indicators.js`, testler

**Kapsam dışı:** Toplu test ve tarayıcıda göreli güç.

(23.12: G-1071 ile yapıldı.)

## [x] G-1071: Endeks ve sektör göstergeleri strateji testinde boş kalmasın (Yağız 23.12)

**Hedef:** `goreli_guc`, `endeks_fark`, `sektor_rsi_fark` ve `sektor_getiri_fark` kendi kod testinde grafikteki değerin aynısını versin; veri yoksa sessizce boş kalmak yerine nedenini yazsın.

**Bitme şartı (test):**
- Dört gösterge de testte işlem üretir; değerler grafiktekiyle aynıdır
- Endeksin ve sektör hisselerinin test bitişinden sonraki mumları strateji sürecine verilmez
- Endeks okunamazsa ya da sektörde 3'ten az hisse varsa test açık bir hata verir
- Haftalık ve aylık değer sektörün ve endeksin aynı dilimdeki mumlarıyla hesaplanır; 25 yıllık veri bellek sınırına sığar
- Takip kaydı endeksin ve sektörün o günkü kapanışı gelmeden yazılmaz
- Dördü de kural kurucuda seçilebilir

**Dokunulacak dosyalar:** `src/vela/indicators/{companions,relative,sector,timeframe}.py`, `src/vela/strategies/sandbox.py`, `src/vela/web/{strategy_test,alarms,batch,portfolio,status,research,paper}_api.py`, `src/vela/web/static/js/{indicators,strategy-builder}.js`, testler

**Kapsam dışı:** Hisse seçimi (faktör) formülü; göstergelerin hesabı.

## [x] G-1074: Küçük borç etiketi asıl borcun yerine geçmesin (Yağız 23.12)

**Hedef:** Aynı raporda hem küçük bir borç kalemi hem bilançodaki uzun vadeli borç varsa asıl borç kullanılsın (Marriott 17,7 yerine 1,1 milyar $).

**Bitme şartı (test):**
- Aynı gün verilen etiket gruplarından biri seçilenin iki katını aşıyorsa o kullanılır; finansal kiralama iki kez sayılmaz
- Tutarlar yakınsa seçim değişmez

**Dokunulacak dosyalar:** `src/vela/data/sec_financials.py`, `tests/test_sec_financials.py`

**Kapsam dışı:** Eksik uzun vadeli borcu başka kaynaktan tamamlamak.

## [x] G-1073: Uzun vadeli borcu okunamayan ABD şirketi borçsuz görünmesin (Yağız 23.12)

**Hedef:** SEC'te sadece kısa vadeli borç etiketi bulunan dönemde o parça bütün borç sanılmasın (Chevron 33,5 yerine 0,7 milyar $).

**Bitme şartı (test):**
- Uzun vadeli kısmı bulunmayan dönemde borç boş kalır ve dönem `debt_unknown` işaretlenir; hiç borç etiketi olmayan şirket borçsuz sayılmaya devam eder
- Borcu boş SEC döneminde en çok 380 gün önceki tam borç kullanılır, daha eskisi kullanılmaz
- Kısa ve uzun kısmı ayrı etiket ailelerinde olan borç toplanır
- Eski kuralın yazdığı eksik borç yenilemede ya da eski gece paketinden geri gelmez

**Dokunulacak dosyalar:** `src/vela/data/{sec_financials,fundamentals_pit}.py`, `tests/test_sec_financials.py`

**Kapsam dışı:** Eksik uzun vadeli borcu başka kaynaktan tamamlamak.

## [x] G-1072: ABD ve Avrupa borcu aynı tanımla (Yağız 23.12)

**Hedef:** ABD şirketlerinin borcu (SEC), Avrupa ve Yahoo rakamları gibi kiralama yükümlülüklerini de içersin; borç/özkaynak ülkeler arasında karşılaştırılabilsin.

**Bitme şartı (test):**
- Microsoft'un 30.06.2025 borcu 10-K rakamlarıyla 112.184 milyon $ çıkar (önce 43.151)
- Finansal kiralamayı zaten içeren etikette iki kez sayılmaz; sadece kiralaması bilinen şirkette borç boş kalır
- FD/FAVÖK ve Piotroski faaliyet kiralaması olmadan hesaplanır, değişmez
- Sonradan verilen kiralama rakamı önceden görünmez; sadece yıllık raporda verilen rakam çeyreklere taşınır

**Dokunulacak dosyalar:** `src/vela/data/{sec_financials,fundamentals,fundamentals_pit}.py`, `src/vela/web/static/js/financials-view.js`, çeviriler, `tests/test_sec_financials.py`

**Kapsam dışı:** BIST kalemleri; puanın ağırlıkları.

## [x] G-1130: Programda üye olma, veri paketi onayla (Yağız 23.12)

**Hedef:** Arkadaşlar programdan kendileri üye olsun; gizli veri paketi yalnız onaylanan hesaba insin.

**Bitme şartı (test):**
- Ayarlar → Hesap'ta üye olunur ve giriş yapılmış olur; hatalar (kayıtlı e-posta, kısa şifre, kapalı kayıt) nedeniyle yazılır
- Onaysız hesap `veri` işlevinden hiçbir dosya alamaz; onay okunamazsa da alamaz; depoya istek gitmez
- Kimse kendini onaylayamaz ve başkasının üyeliğini göremez; tablodan önceki hesaplar onaylı kalır, dosya yeniden çalışınca kimse onaylanmaz
- Onay bekleyen kodunu görür; onaylanınca paket beklemeden iner

**Dokunulacak dosyalar:** `bulut/{002_uyeler.sql,veri.ts,KURULUM.md}`, `src/vela/sync/account.py`, `src/vela/web/account_api.py`, `src/vela/web/static/{index.html,js/account.js,js/api.js}`, çeviriler, testler

**Kapsam dışı:** E-postayla şifre yenileme, Google ile giriş, yönetici ekranı.

## [x] G-1070: Açığa satışta satılan adet sabit kalsın (Yağız 23.12)

**Hedef:** Açığa satan testin toplam getirisi kendi işlem listesiyle ve bağımsız araçlarla aynı olsun.

**Bitme şartı (test):**
- Hedef pozisyon değişmedikçe adet değişmez, işlem ve maliyet oluşmaz; çıkışta gerçek büyüklük kadar maliyet ödenir
- Motor (kapanış ve ertesi açılış) nakit ve adet tutan bağımsız hesapla aynı sermayeyi verir
- Maliyetsiz toplam getiri işlem listesinin çarpımına eşittir; tek sembollü portföy, sanal portföy ve kazanan işlem oranı aynı kuralı kullanır
- Zarar sermayeyi aşarsa sermaye 0'da kalır; sadece alım yapan testler bit bit aynıdır

**Dokunulacak dosyalar:** `src/vela/engine/{shorting,backtest,portfolio}.py`, `src/vela/metrics/trades.py`, `src/vela/research/evaluate.py`, `src/vela/forward/{paper,journal,scorecard}.py`, `src/vela/web/{strategy_test,batch,portfolio}_api.py`, testler

**Kapsam dışı:** Çok sembollü portföyün günlük dengelemesi; 0 ile 1 arasındaki alım pozisyonları.

## [x] G-1040: Sayfalar ana ekran gibi gelsin, butonlar tepki versin

**Hedef:** Alt sayfalar ana ekrandaki gelme animasyonuyla açılır; butonlar üzerine gelince ve basınca görünür tepki verir (Yağız 23.12).

**Bitme şartı (test):**
- Açılan sayfanın parçaları `adiPanelAc`, alt başlık `adiBarAc`, sekme içeriği `adiGorunurAc` animasyonuyla gelir; hareket azaltma ayarında hiçbiri oynamaz.
- Buton üzerine gelince kalkar ve gölgelenir, basınca çöker; seçili buton üzerine gelince rengini korur.

**Dokunulacak dosyalar:** `src/vela/web/static/css/app.css`, `tests/tarayici/test_gecisler.py`

**Kapsam dışı:** Yerleşim, buton adları, grafik ve çizimler.

## [x] G-1080: Yavaş göstergeler mum başına Python işi yapmasın (7. hız turu, 1. parça)

**Hedef:** Topluluk taramalarının ve ağırlıklı ortalamaların süresi azalsın, sonuç değişmesin (Yağız 23.12: "optimizasyon çalışması"). 25 yıllık veride 124 göstergenin süresinin yarısından fazlası bu sekiz hesaptaydı.

**Bitme şartı (test):** `tests/test_hiz_g1080.py`
- Ağırlıklı ortalama (WMA, ALMA; Hull ve Coppock dahil), regresyon kanalı, Fisher, tepe/dip arama, trend çizgisi ve pozitif uyumsuzluk eski mum mum hesapla son basamağa kadar aynıdır (boş, sonsuz, kısa, kuruşa yuvarlı ve hiç oynamayan veri dahil); tam sayı olmayan pencere yine reddedilir.
- Oto Trend'in kırılım işaretleri eskisiyle aynıdır; çizgileri 12 basamağa kadar aynıdır, kapanışın çizgiye değdiği mumlarda son basamağa kadar.
- 25 yıllık veride Python çağrısı: WMA ve ALMA 400'den, Hull ve regresyon kanalı 1.500'den, tepe/dip arama 200'den, pozitif uyumsuzluk 1.000'den, Oto Trend 5.000'den, trend çizgisi 20.000'den az (eski: 13.000 – 177.000).

**Dokunulacak dosyalar:** `src/vela/indicators/extra.py`, `src/vela/indicators/topluluk_yaklasik.py`, `tests/test_hiz_g1080.py`

**Kapsam dışı:** Formülde aynı göstergenin tekrar hesaplanması; öteki göstergeler (her biri mum başına iş yapmıyor ya da süresi 40 ms'nin altında).

## [x] G-982 (1/3): Alarmlar hesapla eşitlenir (Yağız 20.12 hesap planı, 6. adım)

**Hedef:** Girişli hesapta alarmların kurulması, silinmesi ve açılıp kapanması bütün bilgisayarlara gider. Yeni bilgisayar geçmiş günler için çalmaz. Eşitleme durum dosyası bozulunca gönderilmemiş değişiklik kaybolmaz.

**Bitme şartı (test):** `tests/test_alarm_esitleme.py`, `tests/tarayici/test_hesap_esitleme.py::test_arrived_alarm_appears_in_the_open_tab`

**Kapsam dışı:** Kendi göstergeler (2/3) ve stratejiler (3/3): gelen kod çalışmadan önce onay ister.

## [x] G-982 (2/3): Kendi göstergeler hesapla eşitlenir (Yağız 20.12 hesap planı, 6. adım)

**Hedef:** Girişli hesapta kendi göstergeler bütün bilgisayarlara gider. Gelen kod kullanıcı görüp eklemeden çalışmaz.

**Bitme şartı (test):** `tests/test_gosterge_esitleme.py`, `tests/tarayici/test_hesap_esitleme.py::test_incoming_indicator_is_shown_and_runs_only_after_it_is_added`

**Kapsam dışı:** Stratejiler (3/3); "hep kabul et" seçeneği.

## [x] G-982 (3/3): Stratejiler hesapla eşitlenir (Yağız 20.12 hesap planı, 6. adım)

**Hedef:** Girişli hesapta kayıtlı stratejiler bütün bilgisayarlara gider. Gelen kod kullanıcı görüp eklemeden kaydedilmez ve çalışmaz.

**Bitme şartı (test):** `tests/test_strateji_esitleme.py`, `tests/tarayici/test_hesap_esitleme.py::test_incoming_strategy_appears_in_the_saved_list_after_it_is_added`

**Kapsam dışı:** Eski formül kartları, sanal takip kayıtları, kaydedilmemiş kod taslağı.

## [x] G-1053: SEC başlık saatleri doğru olsun, eski kayıtlar dahil (Yağız 23.12)

**Hedef:** SEC bildiriminin zamanı kaynağın verdiği UTC zamanıdır (New York saati sayılmaz); yanlış yazılmış satır yeniden okununca düzelir, bu bilgisayara da arşivden gelir.

**Bitme şartı (test):** `tests/test_sec_edgar.py`, `tests/test_news.py`, `tests/test_news_sync.py`.

**Kapsam dışı:** başka kaynakların satırları; `vela-veri` iş akışı.

## [x] G-1054: Tür süzgeci İngilizce ve Almancada tam çevrilsin (Yağız 23.12)

**Hedef:** Haber arşivi tür listesinde parantezli adlar ("Elendi (spor, …)") yarım kalmaz.

**Bitme şartı (test):** `tests/tarayici/test_basliklar.py::test_archive_type_list_is_fully_translated_in_english`.

## [x] G-1120: Testleri elden geçir: aynı işi iki kez yapan testler birleşsin, gereksizler silinsin (Yağız 23.12)

**Hedef:** Aynı çağrının sonucu tek testte, bütün beklentileriyle ölçülür; başka testin zayıf ikizi olan ve bitmiş geçişi bekleyen testler kalkar (Yağız 23.12: "aynı işlemin sonucuyla ölç, gereksiz bulduklarını sil").

**Bitme şartı (test):**
- Tarayıcı dışı testlerin kapsadığı satır sayısı düşmez (ölçüm: 31.186 → 31.185; eksilen tek satır zamanlamaya bağlı bir yarış dalı)
- Küçük listeye geçen toplu testler, toplu test koduna konan beş ayrı hatayı (tavan/taban satırda ve özette, satır ve portföy maliyeti, açığa satış kısıtı) yakalar
- Bütün testler geçer; koruma testleri değişmedi

**Dokunulacak dosyalar:** `tests/**` (30 dosya), `BACKLOG_ARSIV.md`, `ILERLEME.md`, `KARARLAR.md`

**Kapsam dışı:** `src/**`; istatistik testlerinin deneme sayıları; tarayıcı testlerinin birleştirilmesi; süreç yaşam döngüsü testleri (`test_sandbox.py`).

## [x] G-1121: Ayrım tarihi ayarı yarım dosya bırakmasın; sayfa testi iki kez kaydetmesin (23.12)

**Hedef:** İlişki istatistiğindeki bulma/doğrulama ayrımı kaydedilirken dosyayı okuyan boş ya da yarım içerik görmez; ana daldaki ara sıra düşen sayfa testi sağlamdır.

**Bitme şartı (test):**
- Yeni ayar eskisinin yerine konmadan hemen önce eski ayar eksiksiz okunur; geçici dosya kalmaz (`tests/test_causal_trials.py`)
- Sayfa testi tarih başına tek kayıt isteği gönderir ve cevabı bekler

**Dokunulacak dosyalar:** `src/vela/causal/trials.py` (sadece `save_split`'in yazma satırı), `tests/test_causal_trials.py`, `tests/tarayici/test_nedensellik.py`

**Kapsam dışı:** Nedensellik hesabı; diğer dosyaların yazımı (`causal/loop.py` kota dosyası da doğrudan yazıyor).

## [x] G-1081: "Şimdi güncelle" sembol başına 27 yılı yeniden okuyup yazmasın (7. hız turu, 2. parça)

**Hedef:** Ayarlar → Veri → "Şimdi güncelle" aynı dosyaları yaklaşık 5 kat kısa sürede üretsin (Yağız 23.12: "böyle bi yavaşlık olamaz"; bilgisayarında 1.204 sembol 10 dk 6 sn, sembol başına 0,40 sn bizim işlememiz).

**Bitme şartı (test):** `tests/test_hiz_g1081.py`
- Paket: son günler istenirken sembolün yalnız o yılın dosyası (pakette o yıldan üç gün yoksa önceki yıl da) ve düzeltme dosyası okunur (önce 27 yıl dosyası); `pack_first` 16 durumda bütün paketi okuyan eski kodla aynı tabloyu verir ve kaynağa aynı istekleri yapar.
- Önbellek yazma: 18 durumda dosya baştan yazılmış hâliyle bayt bayt aynıdır; yeni günde en çok 8 satır biçimlenir (önce 7.000), değişiklik yoksa dosyaya dokunulmaz; sekiz adımlık güncelleme sırasında dönen tablo, dosya ve kayıt eski yolla aynıdır.
- Önbellek okuma: Arrow okuyucusunun tablosu pandas'ınkiyle bit bit aynıdır (18 düz dosya, 30.000'den çok rastgele sayı, 33 bozuk ya da yabancı dosya; hata da aynı); 7.000 satırda 400'den az Python çağrısı.
- Haftalık/aylık mum: 20 veri türünde eski sonuçla son basamağa kadar aynı; takvim dönemi kurma sayısı 2 → 0.
- Durum sorgusu: iş sürerken 20 sorguda depo dosyalarına en çok 2 kez bakılır; iş bitince yeniden bakılır.
- "Dosya kullanımda": yerine koyma 0,05–0,8 sn aralıklarla 5 kez yeniden denenir (toplam 1,55 sn), sonra hata verir ve eski dosya kalır; gerçek izin hatası, salt okunur ya da olmayan hedef beklenmez; beklerken hesap sırası bırakılır. İş sonunda dosyası meşgul semboller bir kez daha denenir, başka hatalar denenmez; 100'den çok sembol aynı hatayı verdiyse hiçbiri denenmez.
- Kayıt dosyası (`.json`) tek seferde yerine konur: yazma yarıda kalırsa eski kayıt durur.
- Dört işçi Yahoo'yu aynı anda bekler; hesap ve dosya yazma aynı anda en çok bir sembolde yapılır; bölünme geçmişi isteği de sıra bırakılarak beklenir.
- Baştan sona: paket ve sahte Yahoo ile dört güncellemede önbellek dosyaları bayt bayt, depo dosyalarının tabloları ve işaretleri eski yolla aynıdır.

**Dokunulacak dosyalar:** `src/vela/data/loader.py`, `src/vela/data/pack.py`, `src/vela/data/pack_sync.py`, `src/vela/data/store.py`, `src/vela/data/atomic.py`, `src/vela/data/yahoo_errors.py`, `src/vela/data/turn.py` (yeni), `src/vela/web/data_refresh_api.py`, `src/vela/web/app.py` (`force_download`), `tests/test_hiz_g1081.py`, `tests/test_loader_cache.py` (okuma sayacı yeni okuyucuya bağlandı)

**Kapsam dışı:** Yahoo'ya toplu sorma (sonucun tek tek sormakla aynı olduğu ancak gerçek Yahoo ile gösterilebilir; ayrı görev); depo dosyalarının (Parquet) yazımı; işçi sayısı (4 kalır: Yahoo istek sınırı).

## [x] G-1100: Vergi ve yıllık fon gideri sonrası getiri (tek strateji testi; varsayılan kapalı) (23.12)

**Hedef:** Tek strateji testinde istenirse sermaye kazancı vergisi ve yıllık fon gideri düşüldükten sonra stratejinin ve karşılaştırmanın getirisi ayrıca yazılır; ana sonuç değişmez.

**Bitme şartı (test):**
- Oranlar 0 iken ya da `tax` gönderilmeyince yanıt eskisiyle aynıdır, `after_costs` boştur; sayfa `tax` göndermez (`tests/test_tax_api.py`, `tests/tarayici/test_strateji_paneli.py`)
- Kazanç satılınca vergilenir, satılmayan kazanç yalnız dönem sonu değerinde; muaf pay vergiyi azaltır; zarar sonraki yıla taşınır; aynı yıl sonradan gelen zarar kesilen vergiyi geri getirir; yarım satış kazancın yarısını gerçekleştirir; nakit faizi tam vergilenir; fon gideri yalnız alım pozisyonunda düşülür (her biri ayrı test, `tests/test_tax.py`)
- Açıkken ana metrikler aynı kalır; `after_costs` motorun bağımsız hesabıyla aynıdır, not yazılır, oranlar geçmiş kaydında durur; sınır dışı oran 422
- Varsayımlar penceresinde üç kutu; seçim hatırlanır, sınır dışı değer pencereyi kapatmaz

**Dokunulacak dosyalar:** `src/vela/engine/tax.py`, `src/vela/web/tax_settings.py`, `src/vela/web/strategy_test_api.py`, `src/vela/web/static/js/assumptions.js`, `src/vela/web/static/js/strategy.js`, `src/vela/web/static/index.html`, `src/vela/web/static/i18n/*.json`, testler

**Kapsam dışı:** Toplu test, portföy, faktör testi, karşılaştırma ve araştırma oturumu (G-1101); ülkeye göre hazır oranlar; yıllık vergisiz tutar ve Vorabpauschale.

## [x] G-1220: Kodla kaldıraç, vadeli, teminat ve vade geçişi (23.12)

**Hedef:** Kendi stratejini yaz kutusunda kod `spot` ve `vadeli` katmanları döndürebilsin; kaldıraç, teminat çağrısı ve vade geçişi maliyeti aynı hesapta ölçülsün.

**Bitme şartı (test):** `tests/test_layers.py`, `tests/test_layered_code.py`, `tests/test_layers_api.py`
- Tam spot ve -1 vadeli, `run_backtest` ile aynı sonucu verir; katkıların toplamı getiridir; eski stratejilerin cevabı değişmez
- Teminat yetmeyince pozisyon küçülür ve raporda yazar; sermaye bitince hesap 0'da kalır; geleceğe bakan katman yakalanır
- Kendi kod, Parametre arama ve tek test ölçer; öteki ekranlar açık hata verir

**Dokunulacak dosyalar:** `src/vela/engine/layers.py`, `src/vela/research/layered.py`, `src/vela/research/evaluate.py`, `src/vela/research/session.py`, `src/vela/strategies/python_strategy.py`, `src/vela/strategies/sandbox.py`, `src/vela/web/layered_measure.py`, `src/vela/web/portfolio_measure.py`, `src/vela/web/research_api.py`, `src/vela/web/strategy_test_api.py`, testler

**Kapsam dışı:** Hazır kalıplar, toplu ve çapraz test, sanal takip, gün içi teminat çağrısı.

## [x] G-1221: Kodla opsiyon, tahmini primle (23.12)

**Hedef:** `opsiyon` katmanı oynaklık endeksi ve faizden hesaplanan tahmini primle ölçülsün; ekranda tahmin olduğu ve hatası yazsın.

**Bitme şartı (test):** `tests/test_options.py`, `tests/test_layers.py`, `tests/test_layers_api.py`
- Prim alım satım paritesini sağlar, vade sonunda içsel değere iner; DAX dünkü VIX'i kullanır; oynaklık yoksa opsiyon alınmaz ve uyarı yazar

**Dokunulacak dosyalar:** `src/vela/engine/options.py`, `src/vela/data/option_vol.py`, testler

**Kapsam dışı:** Gerçek opsiyon fiyatı satın almak.

## [x] G-1222: Katman raporu, örnek kodlar ve rehber (23.12)

**Hedef:** Sonuçta her katmanın yılda ne kattığı, maliyeti ve teminat çağrıları görünsün; altı örnek kod ve rehber başlığı öğretsin.

**Bitme şartı (test):** `tests/test_own_code_examples.py`, `tests/tarayici/test_arastirma_kaynak.py`
- Her örnek kod çalışır ve geleceğe bakmaz; katman tablosu atölyede ve tek testte çizilir, katmansız kodda görünmez

**Dokunulacak dosyalar:** `src/vela/web/static/` (`js/layer-report.js`, `js/own-code-examples.js`, `js/research.js`, `js/research-report.js`, `js/strategy.js`, `js/guide-topics.js`, `css/app.css`, `index.html`, `i18n/`), testler

**Kapsam dışı:** Hazır kalıplara vadeli ya da opsiyon eklemek.

## [x] G-1102: BIST tavan/taban sınırı tarihe göre (23.12)

**Hedef:** Tavan/taban kuralı her günü o gün geçerli sınıra göre değerlendirir: günlük sınırın %20 olduğu yıllarda %10'luk hareket kilit sayılmaz.

**Bitme şartı (test):**
- 30.11.2015 – 12.03.2020 arasında günün ucunda kapanan %10'luk hareket kilit değildir; 13.03.2020'den itibaren kilittir (`tests/test_price_limits.py`)
- Aynı yıllarda %20'lik hareket kilittir, %18,5'lik değildir
- 27.11.2015 ve öncesinde eski yaklaşım (%9,5) aynen kalır
- "Ertesi gün" işlemlerinde işlemin yapıldığı günün sınırı geçerlidir (12.03.2020 sinyali, 13.03.2020 işlemi)

**Dokunulacak dosyalar:** `src/vela/engine/market_rules.py`, `src/vela/web/assumptions.py` (açıklama metni), `src/vela/web/static/index.html` ve `i18n/*.json` (açıklama metni), `tests/test_price_limits.py`, `tests/test_membership.py` (iki testin tarihi/oranı)

**Kapsam dışı:** 2015 öncesi seans kuralını gün içi veriyle modellemek; devre kesici; BIST dışı piyasalar; kayıtlı eski sonuçları yeniden hesaplamak.

## [x] G-1082: Hisseleri toplu okuyan havuzlar hesabı sırayla yapsın (7. hız turu, 3. parça)

**Hedef:** Puan sıralaması, faktör testi, bugünkü faktör sıralaması, değerleme taraması ve günün ilk taraması aynı sonucu yaklaşık yarı sürede versin: iş parçacıkları aynı anda en çok bir sembolün hesabını yapar, ağ beklemelerini birlikte geçirir.

**Bitme şartı (test):** `tests/test_hiz_g1082.py`
- Sıra (`data/turn.py`): havuza verilen 24 iş aynı anda en çok 1 iş parçacığında hesap yapar (sırasız havuzda 1'den çok), sonuçlar ve sıraları aynıdır; hata veren iş sırayı bırakır; ayrı işlerin sırası ayrıdır.
- Bekleme: sıra içindeki dört işçi aynı bekleme noktasına birlikte varır; boş kilit için sıra bırakılmaz (sıra 1 kez alınır), dolu kilit beklenirken bırakılır, süre dolunca geri alınır.
- Kilitlenme yok: sıra geri alınamazsa iş parçacığı sırasız sürer; kilit sırası ters düşen iki iş parçacığı da biter.
- `load_development` (8 işçi, 16 sembol) ve `load_current` (8 işçi): aynı anda hesap yapan en çok 1; okunan veri, atlananlar ve sıra tek işçiyle aynı; kaydı olmayan şirketlerin finansal kaynağı işçilerce birlikte beklenir.
- Aynı şirketin kaydını başka bir istek kaynaktan yenilerken öbür üç şirket beklemeden okunur.
- BIST'in gece hazırlanan finansal dosyası indirilirken sıra tutulmaz; indirmeyi bekleyen ikinci işçi 0,5 sn'den kısa sürede cevabını alır.
- Değerleme taraması: aynı anda hesap yapan en çok 1, cevap tek işçili taramayla aynı; dört işçi finansal kaynağı birlikte bekler.
- Günün ilk taraması: eskimiş semboller aynı anda indirilir (1'den çok, en çok `PREFETCH_WORKERS`), inen veri aynı anda en çok 1 iş parçacığında işlenir; başka isteğin indirdiği sembol öbürlerini bekletmez ve iki kez inmez.

**Dokunulacak dosyalar:** `src/vela/data/turn.py`, `src/vela/data/fundamentals_pit.py` (`load`, `_load`: kaynak ve kilit beklemesi), `src/vela/data/loader.py` (verilen kaynak beklemesi), `src/vela/data/finansal_gece.py` (`prepared`: hazır dosyanın indirilmesi), `src/vela/web/universe.py`, `src/vela/web/factor_api.py`, `src/vela/web/scan_api.py`, `src/vela/web/app.py` (`read_or_download`, `prefetch_daily`), `tests/test_hiz_g1082.py`

**Kapsam dışı:** Havuzları kaldırmak ya da işçi sayılarını değiştirmek (ağ beklemesi için gerekli); 69 puanın geçmiş hesabı (ayrı görev); nedensellik kodundaki havuzlar; gece işleri ve haber toplama havuzları (ağ ağırlıklı).

## [x] G-1083: 69 puanın geçmişi bütün günler için tek seferde hesaplansın (7. hız turu, 4. parça)

**Hedef:** Puan geçmiş testi (Faktör testi → 69 puan) aynı sonucu çok daha kısa sürede versin: her dengeleme günü için ayrı günlük puan tablosu kurmak yerine bütün günler tek tabloda puanlanır. Ölçüm (BIST30, 167 dengeleme günü, 90 hisse, sıcak istek): istek 14,6 → 2,3 sn; içindeki puan hesabı 13,2 sn → 0,06 sn.

**Bitme şartı (test):** `tests/test_hiz_g1083.py`
- Geçmiş puanlar (toplam, temel, teknik) eski yolla son basamağa kadar aynı: 60 rastgele liste (eksik veri, eşit değerler, zarar edenler, olanaksız PD/DD, kimsenin üye olmadığı günler, bilinmeyen / finans / sağlık sektörleri, ayrı tutulan bankalar), 3 uzun ve geniş liste, 17 sınır durumu; gün ve sembol sırası verildiği gibi kalır.
- Günlük tablo (`score_table`, bugünkü puan sıralaması) eski günlük tabloyla son basamağa kadar aynı (30 rastgele listenin her günü); girdilerini değiştirmez, satır sırasını korur; boş liste boş tablo verir.
- Yapılan iş: geçmiş hesabında günlük tablo hiç kurulmaz (önce gün başına 1); gün sayısı 8 katına çıkınca Python işi artmaz (1,2 katın altında) ve 20 günde eski yolun 1/20'sinden azdır.
- Uygulama üzerinden: puan geçmiş testinin üç parçasının (toplam, temel, teknik) cevabı eski yolla aynı.

**Dokunulacak dosyalar:** `src/vela/engine/score.py`, `tests/test_hiz_g1083.py`, `BACKLOG_ARSIV.md`, `ILERLEME.md`, `KARARLAR.md`.

**Kapsam dışı:** Puanlama kuralı ve ağırlıklar (sonuç değişmez); ölçülerin hazırlanması (`measures_on`) ve liste okuma (G-1082); nedensellik kodu.

## [x] G-1162: Testlerin varsayılan başlangıcı 01.01.1995

**Hedef:** Başlangıç günü seçilmeyen test, verisi 1985-1987'den başlayan endekslerde 01.01.1995'ten ölçülsün; eski yıllar sadece göstergeleri ısıtsın, istenirse elle açılsın (Yağız 23.12).

**Bitme şartı (test):** `tests/test_default_start.py`
- Tek test, karşılaştırma, toplu ve çapraz test, strateji karması ve atölye ^GDAXI'de 1995'in ilk iş gününden başlar; al-tut aynı günden; 200 günlük ortalama ilk günden hazırdır; toplu testin satırı tek testle aynıdır (zarar kes ve oynaklık hedefiyle de).
- 1987 yazılınca 1987'den başlar; bitiş ya da final sınırı 1995'ten önceyse varsayılan uygulanmaz.
- Öteki semboller, karışık liste ve kur çevrimli ölçüm değişmez.
- Günü boş eski oturumun sonucu ve dönemi değişmez; 1995'ten denenmiş sayılmaz; iki dönemin denemeleri aynı şans testinde ölçülür.
- Ekran: `tests/tarayici/test_strateji_paneli.py` (Test ayarları verinin eski ilk gününü yazar).

**Dokunulacak dosyalar:** `src/vela/data/history.py`, `src/vela/web/` (`universe.py`, `strategy_test_api.py`, `batch_api.py`, `portfolio_api.py`, `research_api.py`), `static/index.html`, `static/js/` (`strategy.js`, `cross-test.js`, `dom.js`), `static/i18n/`, ilgili testler.

**Kapsam dışı:** Şans testinin yöntemi; kayıtlı sonuçları yeniden hesaplamak; toplu ve çapraz teste başlangıç alanı eklemek; nedensellik kodu.

**Örnek:** DAX'ta gün yazmadan yapılan test 02.01.1995'te başlar ve notta bunu yazar; Başlangıç'a 30.12.1987 yazılınca bütün geçmiş ölçülür.

## [x] G-1084: Finansal oran sütunları mum tablosuna tek seferde eklensin (7. hız turu, 5. parça)

**Hedef:** Liste okuyan istekler (puan sıralaması, faktör testi, değerleme taraması, puan geçmiş testi, toplu test) aynı sonucu daha kısa sürede versin: `fundamentals_pit.attach` 17 oran sütununu tabloya tek tek yazmak yerine tek seferde ekler. Ölçüm (25 yıllık günlük tablo): sembol başına 4,7 → 0,6 ms; 90 hisseli listenin okunması 1,5 → 0,7–0,9 sn; puan sıralaması 1,7 → 1,3 sn, değerleme taraması 1,3 → 1,0 sn.

**Bitme şartı (test):** `tests/test_hiz_g1084.py`
- Sonuç eski yolla (tablonun kopyası + sütun sütun yazma) son basamağa kadar aynı: değerler, sütun sırası, indeks, tipler, tablo notları (`attrs`); 9 tablo türünde (notlu / notsuz, farklı sütun sırası, tam sayı hacim, tekrarlı gün, sırasız, kısa, ham kapanışsız, saat dilimli). Verilen tablo değişmez.
- Sonuç verilen tablodan bağımsızdır: birine yazmak öbürünü, notlar dahil, değiştirmez.
- Yapılan iş: oran sütunları tabloya tek tek yazılmaz (0 yazma; önce 17).
- Tabloda oran sütunu zaten varsa eski yoldaki gibi yerinde güncellenir; hisse olmayan, kaydı olmayan sembolde ve boş tabloda tablo olduğu gibi döner.
- Uygulama üzerinden: puan sıralamasının cevabı eski yolla aynı.

**Dokunulacak dosyalar:** `src/vela/data/fundamentals_pit.py` (`attach`, `_with_ratios`), `tests/test_hiz_g1084.py`, `BACKLOG_ARSIV.md`, `ILERLEME.md`.

**Kapsam dışı:** Oranların hesabı (`on_bars`), mum temizliği (`clean_candles`), nedensellik kodu.

## [x] G-1085: Tavan/taban kuralı sayı dizileriyle hesaplansın, günler yalnız engel varsa yürünsün (7. hız turu, 6. parça)

**Hedef:** BIST hisselerinde strateji testi, toplu test, çapraz test ve portföy aynı sonucu daha kısa sürede versin. Ölçüm (BIST30 listesi, 90 hisse, 25 yıl, sıcak toplu test 3,3 sn): kilitli günler her hisse için dört kez, çağrı başına 3,2 ms'de hesaplanıyordu (toplam 0,8 sn); ardından hiçbir işlem kilitli güne denk gelmese de bütün günler Python döngüsüyle yürünüyordu. Yeni: çağrı başına 0,25–0,45 ms; günler yalnız ilk engelden sonra yürünür.

**Bitme şartı (test):** `tests/test_hiz_g1085.py`
- Kilitli günler (`locked_days`) eski yolla aynı: dört işlem yöntemi × 12 rastgele fiyat tablosu (±%9,5 / %10 / %19 / %20 günleri, 2015 ve 2020 sınır değişikliklerinin iki yanı, sıfır ve boş açılış, boş kapanış) ve 11 sınır durumu (boş, tek gün, tam sayı fiyat, sıfır kapanış, açılışı ve en düşüğü sıfır gün, her gün tavan / taban …).
- Yapılan iş: kilitli gün hesabında Python işi eski yolun beşte birinden az (ölçüm: onda biri).
- Gerçekleşen pozisyonlar ve engellenen gün sayısı (`block_locked_trades`) eski gün gün yürüyüşle aynı: 40 rastgele durum (boş hedefler dahil) ve gün aralığı farklı 5 durum; sonuç verilen pozisyonlarla bellek paylaşmaz.
- Hiç kilitli gün yoksa ya da hiçbir alım / satım kilitli güne denk gelmiyorsa günler yürünmez (0 yürüyüş; önce her çağrıda bütün günler); engel varsa yürüyüş ilk engel gününden başlar.
- `restrict_price_limits` sonucu ve notu eski hesapla aynı (dört yöntem × 8 durum); sınırı olmayan piyasada pozisyonlar olduğu gibi döner.

**Dokunulacak dosyalar:** `src/vela/engine/market_rules.py` (`locked_days`, `block_locked_trades`, `_walk_days`, `limit_moves`), `tests/test_hiz_g1085.py`, `BACKLOG_ARSIV.md`, `ILERLEME.md`.

**Kapsam dışı:** Kuralın kendisi (eşikler, tarihler, kilit tanımı değişmez); seans kuralları (`engine/sessions.py`); kilitli günlerin hisse başına bir kez hesaplanıp saklanması (gerek kalmadı).

## [x] G-1240: Düz mumlu eski yıllarda uyarı

**Hedef:** ^GDAXI 1988–1993 ve ^N225 1985–1988 mumlarında dört fiyat aynı (kaynakta yalnız kapanış var). Test bu günleri ya da ondan önceki bir yıllık ısınmada kullanırsa sonuç sayfası uyarsın.

**Bitme şartı (test):** `tests/test_eski_mum_faktor.py` (G-1240 bölümü)
- En az 60 günlük kesintisiz düz dizi ölçüm döneminde ya da önceki bir yılda varsa "Eksik veri:" uyarısı çıkar; kısa diziler (tavan serisi, az işlem) uyarı vermez.
- Tek test, toplu test, strateji karması ve atölye uyarır; varsayılan başlangıçta (1995) uyarı yok.

**Dokunulacak dosyalar:** `src/vela/indicators/coverage.py`, `src/vela/research/session.py`, `src/vela/web/` (`strategy_test_api.py`, `batch_api.py`, `portfolio_api.py`), `static/i18n/`.

**Kapsam dışı:** Eski mumları silmek ya da uydurmak; kayıtlı sonuçları yeniden hesaplamak.

## [x] G-1241: BIST'te serbest nakit akışı tek tanımla

**Hedef:** İş Yatırım tablosunda serbest nakit akışı = işletme nakdi + yatırım harcaması (öteki kaynaklar gibi). İş Yatırım'ın kendi satırı (4CB) vadeli mevduatı ve finansal yatırımı da sayıyordu.

**Bitme şartı (test):** `tests/test_eski_mum_faktor.py` (G-1241 bölümü)
- THYAO 2025 örneği 4C + 4CAI verir; harcama satırı yoksa 4C.
- Eski tanımla yazılmış BIST kaydı eksik sayılır (gece işi bir kez baştan indirir); yeni kayıt sayılmaz.

**Dokunulacak dosyalar:** `src/vela/data/fundamentals.py`, `src/vela/data/fundamentals_pit.py`.

**Kapsam dışı:** vela-veri işini elle çalıştırmak.

## [x] G-1242: Tablosu başka para biriminde olan şirkette piyasa değeri günün kuruyla çevrilsin

**Hedef:** SHEL, AZN, HSBA, QIA gibi şirketler F/K, PD/DD, FD/FAVÖK ve fcf_verim sıralamasına girsin; giremeyenin gerçek nedeni yazılsın.

**Bitme şartı (test):** `tests/test_eski_mum_faktor.py` (G-1242 bölümü)
- Her mum o güne kadarki son kurla çevrilir; sonraki günlerin kuru değişince oran değişmez; kur yoksa oran boştur.
- Aynı para biriminde kur okunmaz; oran geçmişi, girdiler ve tablo aynı değeri verir; eksik nedeni doğrudur.
- Finansallar kartı piyasa değerini nakit akışıyla aynı para biriminde böler.

**Dokunulacak dosyalar:** `src/vela/data/` (`fundamentals_pit.py`, `fundamentals.py`, `chart_currency.py`, `ratio_history.py`), `src/vela/web/` (`app.py`, `company_api.py`, `factor_api.py`), `static/i18n/`.

**Kapsam dışı:** Uygulamada kuru olmayan para birimleri (BGEO: lari).

## [x] G-1243: Finans şirketlerinde fcf_verim boş; geciken nakit akışı

**Hedef:** Banka, sigorta, varlık yönetimi ve bunları konsolide eden holdinglerde fcf_verim hesaplanmasın. Son çeyreğin nakit akışı henüz gelmemiş şirkette (ADS, IFX, G24) bilinen en yeni yıl kullanılsın.

**Bitme şartı (test):** `tests/test_eski_mum_faktor.py` (G-1243 bölümü)
- Finans şirketinde oran boş, öteki oranlar durur; nedeni yazılır; kart da boştur.
- Nakit akışı en çok 3 çeyrek geriden alınır ve yalnız açıklanmış dönemlerden.

**Dokunulacak dosyalar:** `src/vela/data/` (`symbols.py`, `fundamentals_pit.py`, `fundamentals.py`), `src/vela/engine/score.py`.

**Kapsam dışı:** Bankalar için ayrı bir nakit ölçüsü.

## [x] G-1244: Arayüz avı 3. turun küçükleri

**Hedef:** Temettü verimi, saatlik mumlar, TCMB tarihleri ve birimler doğru görünsün.

**Bitme şartı (test):** `tests/test_eski_mum_faktor.py` (G-1244 bölümü), `tests/tarayici/test_finansallar.py`
- Kaynağın temettü verimi güvenilmezse (Londra, 0) son 12 ayın temettüsü / son kapanış yazılır.
- Saatlik mumlar günlüklerle aynı temettü düzeltmesindedir; günün aralığının %2'den fazla dışına taşan fitil kırpılır.
- TCMB akışında Türkçe ay adları okunur, boş kalmış tarih doldurulur; saati bilinmeyen başlık "≈" ile gösterilir.
- Yahoo'da FAVÖK satırı yoksa normalleştirilmiş FAVÖK kullanılır.

**Dokunulacak dosyalar:** `src/vela/data/` (`corporate_actions.py`, `fundamentals.py`, `intraday.py`, `news.py`), `src/vela/web/` (`app.py`, `news_api.py`), `static/js/`, `static/index.html`, `static/i18n/`.

**Kapsam dışı:** Hisse başı kârın bedelsize göre düzeltilmesi; FCA bağlantıları (kullanım şartı ana sayfaya izin veriyor); alarmın yerel saatli `created_at` alanı (kuruluş günü yerel güne göre kullanılıyor).

## [x] G-1087: Mum temizliği temiz tabloda boşuna kopya çıkarmasın (7. hız turu, 7. parça)

**Hedef:** Liste okuyan istekler (puan sıralaması, faktör testi, puan geçmiş testi) ve her grafik / gösterge isteği aynı mumları daha kısa sürede alsın. Ölçüm (BIST30 listesi, 90 hisse, 25 yıl): `clean_candles` her sembolde tabloyu etiketle seçiyor, sonra tekrar süzgeci, sıralama, sonsuz değer değiştirme, boş satır atma ve hacim yazma adımlarının hepsini koşulsuz çalıştırıyordu (çağrı başına 2,6 ms); depodaki tablo ise neredeyse her zaman zaten temiz. Her adım sadece gerekince çalışır, sütunlar konumla seçilir: 0,6 ms.

**Bitme şartı (test):** `tests/test_hiz_g1087.py`
- Sonuç eski koşulsuz yolla son basamağa kadar aynı (değerler, sütun sırası, tipler, indeksin saat dilimi / birimi / adı / sıklığı, tablo notları): 29 tablo türü (temiz, oransız, sütun sırası farklı, tam sayı / küçük ondalık / nesne tipli, saat dilimli, metin indeksli, tekrarlı, sırasız, sıralı ama tekrarlı, boş ve sonsuz fiyat / oran / hacim, tek satır, boş tablo …) ve 80 rastgele kirli tablo; verilen tablo değişmez.
- Sonuç verilen tablodan ve aynı tablonun öbür temizliğinden bağımsız (birine yazmak ötekini değiştirmez).
- Uygulamada oluşmayan 12 tablo (aynı adlı iki sütun, iki katlı sütun adları, eksik fiyat / hacim, metin fiyat, tarih olmayan indeks …) eski yolla aynı sonucu ya da aynı tür hatayı verir.
- Temiz tabloda altı pahalı adımın hiçbiri çalışmaz (0; önce 6); kirli tabloda yalnız gereken adımlar çalışır; Python işi eski yolun üçte birinden az (ölçüm: altıda biri).
- Düzeltmeler eskisi gibi: aynı günün sonuncusu kalır ve günler sıralanır; boş ya da sonsuz fiyatlı satır atılır, sonsuz oran boş olur; boş ya da sonsuz hacim 0 olur; sadece mum ve oran sütunları sabit sırada kalır, hacim yoksa hata.
- Uygulama üzerinden: günlük ve haftalık mum cevapları ile puan sıralaması eski yolla aynı.
- Hazır göstergelerin hepsi (125) temizlenmiş tabloda eski yolun tablosundakiyle aynı çıktıyı verir (temiz, oransız tabloda sonuç bellekte tek parçadır; tablonun bütün sayı dizisi salt okunur görünümdür, sütun dizileri eskiden de öyleydi).

**Dokunulacak dosyalar:** `src/vela/web/candles.py` (`clean_candles`), `tests/test_hiz_g1087.py`, `BACKLOG_ARSIV.md`, `ILERLEME.md`.

**Kapsam dışı:** Temizlik kuralının kendisi (hangi satırın atıldığı, hangi değerin dolduğu değişmez); depodaki dosyanın temizliği (`data.quality`); temizlenmiş tablonun istekler arasında saklanması; mumların JSON'a çevrilmesi.

## [x] G-1088: Puan geçmiş testinde hissenin ölçüleri günlere tek seferde hizalansın (7. hız turu, 8. parça)

**Hedef:** Puan geçmiş testi (`puan_toplam`, `puan_temel`, `puan_teknik`) aynı sonucu daha kısa sürede versin. Ölçüm (BIST30 listesi, 90 hisse, 167 sıralama günü): `measures_on` her hisse için dokuz ölçü sütununu günlere ayrı ayrı hizalıyor, momentumu bütün günler için hesaplıyordu (hisse başına 2,5 ms; isteğin 1,8 sn'sinin 0,28 sn'si). Günler tabloya bir kez hizalanır, ölçüler o satırlardan okunur: 0,8 ms.

**Bitme şartı (test):** `tests/test_hiz_g1088.py`
- Sonuç eski yolla son basamağa kadar aynı (değerler, sütunlar ve sırası, tipler, gün indeksi): 21 durum (dolu / eksik / hiç oran sütunu, arada ve sonda boş kapanış, kısa geçmiş, tam bir yıllık geçmiş, tek satır, boş tablo, boş gün listesi, tablodan önceki ve sonraki günler, her gün, tam sayı ve nesne tipli oran …) ve 60 rastgele tablo; verilen tablo değişmez; başka ön ekle de aynı.
- Sonuç tabloyla bellek paylaşmaz.
- Günlere hizalama hisse başına en çok iki kez yapılır (önce ölçü sayısı + 2).
- Sonraki günlere bakılmaz: bir günden sonraki fiyat ve oranlar değişince o güne kadarki satırlar değişmez; işlem olmayan gün son işlem gününün değerini alır, tablodan önceki günler boştur.
- Uygulamada oluşmayan 10 tablo (sırasız, tekrarlı günlü, kapanışsız, metin oranlı, saat dilimli günler …) eski yolla aynı sonucu ya da aynı tür hatayı verir.
- Uygulama üzerinden: üç puanın geçmiş testi cevabı eski yolla aynı.

**Dokunulacak dosyalar:** `src/vela/engine/score.py` (`measures_on`, `_rows_on`), `tests/test_hiz_g1088.py`, `BACKLOG_ARSIV.md`, `ILERLEME.md`.

**Kapsam dışı:** Puan kuralı ve ölçülerin tanımı (momentum 12-1, ağırlıklar değişmez); `score_history` (G-1083); liste okuma (G-1084, G-1087); ölçülerin istekler arasında saklanması.

## [x] G-1280: Kodda verilen oynaklıkla opsiyon primi doğru hesaplansın

**Hedef:** `oynaklik=g.hv(30)` ile hesaplanan prim, oynaklık endeksiyle hesaplanana denk olur.

**Bitme şartı (test):**
- Kodda verilen oynaklıkla sonuç, oynaklık endeksi 1,15 · o oynaklık olan testle aynıdır (satım, başa baş, alım satışı)
- Rapor hissede S&P 500 karşılaştırmasını yazmaz; düzeltmeyi ve denetlenmediğini yazar

**Dokunulacak dosyalar:** `src/vela/engine/options.py`, `src/vela/engine/layers.py`, `src/vela/web/layered_measure.py`, `src/vela/web/static/` (açıklama, çeviri), testler

## [x] G-1281: Katmanlı işlemin getirisi kazanılan para olsun

**Hedef:** İşlem satırındaki getiri ve isabet, işlem boyunca kazanılan paranın girişteki sermayeye oranından hesaplanır.

**Bitme şartı (test):**
- Sürekli tutulan 5 kat vadelide işlem getirisi toplam getiriye eşittir; para kaybedildiyse isabet 0

**Dokunulacak dosyalar:** `src/vela/engine/layers.py`, testler

## [x] G-1282: DAX prim notu denetleneni yazsın

**Hedef:** DAX testinde prim notu gerçek opsiyon fiyatıyla karşılaştırılmadığını söyler.

**Bitme şartı (test):**
- S&P 500 ve NASDAQ-100'de karşılaştırma notu, DAX'ta "karşılaştırılmadı" notu çıkar

**Dokunulacak dosyalar:** `src/vela/web/layered_measure.py`, `src/vela/data/option_vol.py`, testler

## [x] G-1283: Takip ve alarm çalıştıramayacağı stratejiyi baştan reddetsin

**Hedef:** Katmanlı strateji sanal takibe ve alarma, açılışta işlem yapan strateji alarma eklenirken nedeniyle reddedilir.

**Bitme şartı (test):**
- `POST /api/paper` ve `POST /api/alarms` 400 ve neden döner

**Dokunulacak dosyalar:** `src/vela/ui/saved_strategies.py`, `src/vela/web/paper_api.py`, `src/vela/web/alarms_api.py`, `src/vela/strategies/sandbox.py`, testler

## [x] G-1284: Katmanlı testte Monte Carlo katman işlemlerini kullansın

**Hedef:** Spot her gün tutulurken de Monte Carlo opsiyon ve vadeli işlemlerinden kurulur.

**Bitme şartı (test):**
- "Yaka" kodunda Monte Carlo dolu gelir; tek spot katmanında blok sayısı düz stratejiyle aynıdır

**Dokunulacak dosyalar:** `src/vela/validation/monte_carlo.py`, `src/vela/web/strategy_test_api.py`, testler

## [x] G-1285: Tatil sonrası ilk gün kurulan alarm o günün kapanışını izlesin

**Hedef:** Alarm, piyasa o gün kapanmadan kurulduysa araya tatil girse de o günün kapanışına bakar.

**Bitme şartı (test):**
- 28.12.2026 DAX ve 19.01.2027 ABD örneklerinde alarm çalar
- Kurulurken veri eskiyse sonradan gelen eski günler çalmaz
- Eski veriyle yapılan kontrol son kontrol gününü geri çekmez

**Dokunulacak dosyalar:** `src/vela/web/alarms_api.py`, `src/vela/ui/alarms.py`, testler

## [x] G-1086: Toplu strateji testinde üyelik maskesi, getiri ölçüleri ve sembol sorgusu hızlansın (7. hız turu, 9. parça)

**Hedef:** Toplu strateji testi (`/api/strategy/batch`) ve aynı işlevleri kullanan öteki testler aynı sonucu daha kısa sürede versin. Ölçüm (BIST30 listesi, eski üyelerle 90 hisse, sıcak, 2,3–3,0 sn): (1) üyelik maskesi her hisse için bütün kayıt tablosunu süzüyor ve her kaydı günlük seriye tablo işlemiyle yazıyordu (BIST30 139 ms, S&P 500 1,4 sn); (2) `equity_metrics` günlük getiriyi ve standart sapmayı iki kez hesaplıyor, nakit getirisini etiketle hizalıyordu (çağrı başına 1,0 ms; hisse başına iki çağrı); (3) `get_symbol` ve kardeşleri her çağrıda sembol dosyasının durumunu 8 kez soruyordu (istek başına 1.774 çağrı, çağrı başına 26 µs).

**Bitme şartı (test):**
- `tests/test_hiz_g1086.py` (üyelik, 77 test): maske eski yolla aynı (dört endeksin bütün sembolleri, 12 gün listesi, kaydı olmayan sembol, sırasız ve aynı günlü kayıtlar, 120 rastgele tablo; tekil yol ve liste yolu); dosyadan okunan tabloda oluşmayan 13 kayıt tablosu (tanımsız değişiklik türü, metin ya da nesne tipli gün, birimi farklı ve çok uzak yıllar) eski yolla aynı maskeyi ya da aynı tür hatayı verir; günlük maskeye tablo işlemiyle yazılmaz ve günler pandas ile karşılaştırılmaz (0; önce kayıt sayısı kadar); kayıt tablosu liste başına bir kez süzülür (3 karşılaştırma; önce sembol başına 2); endeks listesinde toplu test ve faktör testi cevabı eski yolla aynı.
- `tests/test_hiz_g1086_olculer.py` (ölçüler, 357 test): beş ölçü eski yolla bit bit aynı (240 rastgele eğri; nakitsiz, aynı günlü ve eşit günlü nakitle); 51 olağan dışı girdi (kısa, sabit, boş değerli, sıfıra inen, eksi, sonsuz, taşan oran, tam sayı ve nesne tipli eğri, tekrarlı ve sırasız günler, günleri farklı / eksik / boş değerli nakit, seri olmayan girdi) aynı sonucu ya da aynı hatayı ve aynı uyarıları verir; temiz eğride pandas adımı çalışmaz (önce en az 12); girdiler değişmez; toplu test cevabı eski yolla aynı.
- `tests/test_hiz_g1086_sembol.py` (sembol dosyası, 31 test): cevaplar eski yolla aynı (varsayılan dosya, ortam değişkeni, metin ve yol nesnesi, göreli yol, kısayol); dosya yoksa aynı hata; güncellenen liste bir sonraki çağrıda görünür (yeniden yazma, yerine koyma, yalnız zamanın ya da yalnız boyutun değişmesi, kısayolun başka dosyaya çevrilmesi, çalışma klasörünün ve ortam değişkeninin değişmesi); çağrı başına tek dosya durumu sorgusu (önce en az 2); değişmeyen dosya yeniden okunmaz.

**Dokunulacak dosyalar:** `src/vela/data/membership.py` (`records_of`, `member_mask`), `src/vela/web/universe.py`, `src/vela/web/factor_api.py` (üyelik satırı), `src/vela/metrics/__init__.py` (`equity_metrics`, `_clean_curve_metrics`), `src/vela/data/symbols.py` (`_file_state`, `_cached`), üç test dosyası, `BACKLOG_ARSIV.md`, `ILERLEME.md`.

**Kapsam dışı:** Ölçülerin tanımı (252 gün, Sharpe'ın paydası, n − 1); üyelik kuralı; sembol dosyasının biçimi; `run_backtest` ve tavan/taban kuralı (G-1085); portföy özeti; nedensellik kodu.

**Not:** Sembol dosyasının bellek anahtarı artık yolun gerçek adı yerine tam yol ve dosya kimliğidir (cihaz ve dosya numarası). Dosya kimliği vermeyen disklerde kısayol aynı boyutlu ve aynı değişme zamanlı başka bir dosyaya çevrilirse fark edilmez; uygulama kısayol kullanmaz. Ölçülerin kısa yolu pandas'ın toplam / sayı ve (ortalama − değer)² / (n − 1) hesabını izler: pandas sürümü bunu değiştirirse bit bit eşitlik testleri düşer ve kısa yol ona göre düzeltilir.

## [x] G-1355…G-1358: Varsayılan dil İngilizce

**Hedef:** Yeni kullanıcı programı, kurulum/güncelleme/kaldırma kutularını ve indirme metinlerini İngilizce görür; seçilmiş ya da eskiden beri kullanılan dil korunur.

**Bitme şartı (test):** `tests/test_varsayilan_dil.py`, `tests/tarayici/test_ilk_dil.py`

**Kapsam dışı:** Giriş kapısı sayfası (#655), velmast.com, hazır kodların içindeki Türkçe yorumlar.

## [x] G-1359: Hazır kodların yorumları sayfanın dilinde

**Hedef:** İngilizce ve Almanca arayüzde hazır kodların yorum satırları o dilde görünür.

**Bitme şartı (test):** `tests/test_kod_yorumlari.py`

**Kapsam dışı:** Kod içindeki adlar ve değişkenler, kayıtlı kodlar.

## [x] G-1365…G-1374: Arayüz avındaki hatalar

**Hedef:** 23.12 gecesi programın ekranı kullanılarak bulunan hatalar (bulgular-10) düzelsin.

**Bitme şartı (test):**
- G-1365 `tests/test_layers_api.py`: katmanlı kodun işlem zamanı (kapanış ya da ertesi kapanış) sonuç geçmişine seçildiği gibi yazılır ve geri gönderilince aynı kalır.
- G-1366 `tests/test_research.py`, `tests/js/history-exams.test.mjs`: al-tut'la eşit pencere kazanılmış sayılmaz; hesap artığı (1e-9 altı) sonucu değiştirmez; kayıtlı denemelerin sayımı okunurken düzelir, kayıt değişmez; eşit sayısı ayrıca yazar.
- G-1367 `tests/test_layers.py`: oynaklık kesir (0.2) yazılırsa ve sayı boşsa (NaN) anlaşılır hata çıkar.
- G-1368 `tests/test_ceviri.py`: sunucunun ürettiği adlar, notlar ve hatalar İngilizce ve Almancada tam çevrilir; "{}" içeren anahtar `patterns`te durur.
- G-1369 `tests/test_eski_mum_faktor.py`, `tests/test_corporate_actions.py`, `tests/tarayici/test_finansallar.py`: eski kayıttaki fiyatlı oranlar boş görünür, yeni kayıt inince sayfa kendiliğinden değişir; temettü verimi olmayan eski kayıt hemen yenilenir.
- G-1370 `tests/tarayici/test_basliklar.py`: Haber arşivi başlığı Almanca ve İngilizcede 1280 ve 1024 genişlikte taşmaz.
- G-1371 `tests/test_kaldirma.py`: kaldırma sorusunda hazır seçili düğme İptal.
- G-1372 `tests/test_layers_api.py`, `tests/tarayici/test_strateji_paneli.py`: al-tut'un yıllık getirisi ve oynaklığı tabloda yazar.
- G-1373 `tests/tarayici/test_arastirma_kaynak.py`: opsiyon örneği seçilince öteki sembollerde ne gerektiği yazar.
- G-1374 `tests/test_formula.py`, `tests/js/lists.test.mjs`: "2–2 argüman" yerine "2 argüman"; büyük-küçük harfi farklı liste adı yeni ad sayılmaz.

**Kapsam dışı:** Finansallar karşılaştırma kutusunun rengi (G-1360…G-1364), hazır kodların açıklamaları (G-1359), takvim verisi, sonuç geçmişi tablosunun genişliği.

## [x] G-1430: Strateji karması grafik ekranından Strateji atölyesine

**Hedef:** Grafik ekranı sadeleşsin; karma testi atölyede aynı işlevle dursun (Yağız, 24.12).

**Bitme şartı (test):** `tests/tarayici/test_portfoy_testi.py`: grafik altında sekme yok, atölyede "Strateji karması" sayfası var; maliyet, varsayım ve risk sayfadan seçilir.

**Kapsam dışı:** Karma testinin hesabı (`portfolio_api.py`).

## [x] G-1410…G-1412: Gün içinde gerçekleşen stop, kâr al ve limit emir (Yağız 24.12)

**Hedef:** Zarar kes, kâr al, takip eden stop ve limitli giriş gün içindeki fiyatla ölçülür; strateji kodunda `emir(...)` ile ve Risk penceresinde.

**Bitme şartı (test):**
- G-1410 `tests/test_orders.py`: dolum fiyatları (seviye, boşluk, aynı gün iki seviye, limit, takip eden stop, tavan/taban, güvenilmez açılış) elle hesaplanan değerlere eşit; emir hiç çalışmazsa sonuç eski motorla aynı.
- G-1411 `tests/test_orders_api.py`, `tests/test_own_code_examples.py`: `emir(...)` tek testte, atölyede, parametre aramada ve finalde aynı sonucu verir; kâğıt takip, alarm ve strateji karması nedenini söyleyerek reddeder.
- G-1412 `tests/test_orders_api.py`, `tests/tarayici/test_risk_paneli.py`, `tests/test_ceviri.py`: Risk penceresindeki seçim koddaki emirle aynı sonucu verir; toplu ve çapraz testte çalışır; emir seçilmeyen test değişmez.

**Kapsam dışı:** Strateji karmasında emirler, saatlik veri, hazır kalıplar ve yapay zeka adayları, iki kademeli çıkış.

## [x] G-1450…G-1452: Gün içi emirler strateji karmasında, sanal portföyde ve alarmlarda (Yağız 24.12)

**Hedef:** `emir(...)` (zarar kes, kâr al, takip eden stop, limitli giriş) üç bölümde de çalışır; aynı strateji her yerde aynı sonucu verir.

**Bitme şartı (test):**
- G-1450 `tests/test_orders_portfolio.py`, `tests/tarayici/test_portfoy_testi.py`: karmadaki emirli kol tek testteki sonucu verir; Risk penceresindeki emirler karmada da çalışır; emirsiz karma değişmez.
- G-1451 `tests/test_orders_live.py`, `tests/tarayici/test_kagit_islem.py`: gün gün yazılan kayıt aynı günden başlayan geçmiş testle aynı; dolan emir fiyatı ve nedeniyle listelenir; eski kayıt dosyası satırları değişmeden yeni sütunu alır.
- G-1452 `tests/test_orders_live.py`, `tests/tarayici/test_dil.py`: alarm girişte ve limit emri konurken seviyeleri, gün içinde çalışan emri kapanıştan sonra bir kez haber verir; metin İngilizce ve Almancada çevrilir.

**Kapsam dışı:** Canlı (gün içi) uyarı, aracı kuruma emir, Risk penceresindeki emirleri stratejiyle kaydetmek.

## [x] G-1535: TCMB haberlerinin yayın saati (G-1244'ün işe yaramayan parçası)

**Hedef:** TCMB'nin iki akışındaki her haber gerçek yayın saatini (UTC) alır; kayıtlı boş ve 3 saat geç yazılmış satırlar kendiliğinden düzelir.

**Bitme şartı (test):** `tests/test_eski_mum_faktor.py`: gerçek akışın biçimi (`11 Ara 2025 14:00:00`, dilimsiz) Türkiye saati sayılır; saati girilmemiş (`00:00:00`) haber gerçekte çıktığından erken bilinmez; başka kaynağın dilimsiz zamanı boş kalır.

**Kapsam dışı:** Haber olay kaydının eski satırları.

## [x] G-1290: Liste testlerinde tavan/taban kilidi, sembol kırılımı ve okunmayan bölümler hızlansın (7. hız turu, 10. parça)

**Hedef:** Toplu strateji testi (`/api/strategy/batch`), atölyenin liste değerlendirmesi ve tek sembol testi aynı sonucu daha kısa sürede versin. Ölçüm (25.12, gerçek eski kod ile yeni kod ayrı süreçlerde, cevaplar bit bit aynı): atölyenin liste değerlendirmesi 90 sembolde 898 → 540 ms (üyelikle), 801 → 450 ms (faizle), 300 sembolde 2,98 → 1,85 sn; toplu test (BIST30, 90 hisse) 2,27 → 2,04 sn, zarar kes kuralıyla 2,87 → 2,43 sn, azami düşüş sınırıyla 2,69 → 2,41 sn. Dört değişiklik: (1) tavan/taban kilitli günleri aynı fiyatlar için bir kez hesaplanır (toplu testte sembol başına dört kez, tek testte iki-üç kez hesaplanıyordu); (2) sembol kırılımı ve üyelikli al-tut getirisi sayı dizileriyle hesaplanır (sembol başına on iki tablo işlemi yerine bir); (3) `evaluate_candidate(skip=…)`: çağıranın okumadığı bölümler hesaplanmaz (toplu test pencereleri, iki kat maliyeti ve fazla getiri ölçülerini; risk kuralsız karşılaştırma ölçüler dışındaki her şeyi; atölyenin öteki nakit varsayımıyla karşılaştırması ayrıntıları, eğrileri ve en iyi işlemleri okumaz); (4) toplu test azami düşüş sınırı aşıldığında portföyü iki kez değerlendirmez (ilk sonuç atılıyordu).

**Bitme şartı (test):**
- `tests/test_hiz_g1290.py` (kilit, 19 test): `locks` sözlüğüyle pozisyonlar ve not sözlüksüz çağrıyla aynı (dört işlem anı); kilitli günler işlem anı başına bir kez hesaplanır, işlem anları birbirinin kilidini kullanmaz; sınırı olmayan piyasada ve boş pozisyonda hesap yapılmaz; uygulama üzerinden toplu test (endeks listesinde üyelik al-tut'uyla da) ve tek sembol testi (risk kuralıyla da) cevapları eski yolla aynı, hesap sayısı toplu testte sembol başına işlem anı sayısı kadar, tek testte bir.
- `tests/test_hiz_g1290_kirilim.py` (kırılım, 329 test): satırlar dosyada dondurulan eski hesapla bit bit aynı (16 pozisyon türü × 4 üyelik türü; boşta nakitsiz, tek faiz serisiyle, sembol başına faiz tablosuyla, açık faizi sayılan sembollerle); 30 olağan dışı kırılım girdisi, 24 olağan dışı al-tut girdisi ve 17 olağan dışı faiz girdisinde sonuç ya da hata (türü, metni, uyarılar) eskisiyle aynı; biten sermayeyi faiz geri getirmez; temiz girdide sembol başına tablo işlemi yapılmaz, açığa satış oranı sadece açığa satış varsa hesaplanır; atölyede endeks listesindeki test sonucu eski yolla aynı.
- `tests/test_hiz_g1290_bolumler.py` (bölümler, 22 test): `skip` verilen sonuç tam sonucun o bölümler çıkarılmış hâliyle bit bit aynı (uygulamanın gerçek çağrıları: düz liste, endeks üyeliği, açılışla işlem, gün içi emirler, katmanlı strateji, sembol başına maliyet; tek tek, ikişerli ve sekiz alt küme); bölümlerin sırası sabit; bilinmeyen ad reddedilir; atlanan bölümün işi yapılmaz; toplu test (risk kuralıyla, kuralsız, emirli) ve atölye testi cevapları eski yolla aynı, toplu test kırılımı bir kez hesaplar (risk kuralıyla önce iki ya da üç); azami düşüş sınırı aşıldığında portföy bir kez, sınırdan sonra nakitte kalan pozisyonlarla değerlendirilir; yarım günlük adımlarla ölçülen stratejide ayrıntılar güne çevrilmiş kalır.

**Dokunulacak dosyalar:** `src/vela/engine/market_rules.py` (`restrict_price_limits`), `src/vela/web/assumptions.py` (`limited_positions`), `src/vela/research/evaluate.py` (`symbol_breakdown`, `buy_hold_return`, `evaluate_candidate`, `SKIPPABLE`), `src/vela/web/batch_api.py`, `src/vela/web/portfolio_measure.py`, `src/vela/web/strategy_test_api.py`, üç test dosyası, `BACKLOG_ARSIV.md`, `ILERLEME.md`.

**Kapsam dışı:** Tavan/taban kuralı, kırılımın ve bölümlerin tanımı, boşta nakit kuralı (G-1403), gün içi emirler (G-1411); tek sembol testinin çekirdeği `run_backtest` (ayrı görev); portföy testi (`portfolio_api`); nedensellik kodu.

**Not:** Kırılımın kısa yolu düz ondalık fiyat sütununda ve fiyat günleriyle aynı günlerde, boşluksuz sayı pozisyonlarında çalışır; öteki girdiler (nesne türü, 32 bit, günleri farklı ya da boşluklu pozisyon) eski tablo işlemleriyle hesaplanır. Bozma denemelerinin sonucu öneri açıklamasındadır.

## [x] G-1530…G-1534 · Tam denemedeki beş bulgu (Yağız 25.12, bulgular-13)

- G-1530: VIX, getiri eğrisi ve başka saat dilimindeki endeks haftalık ve aylık mumda bir dönem geriden geliyordu; artık günlük kapanıştan okunur, gecikme bir gündür. Aynı saat diliminde de endeks hisseden bir gün ilerideyse önceki dönem yazılmıyor.
- G-1531: karma ve toplu test 2000 öncesi fiyatları atmaz; ölçüm 2000'de başlar, eski yıllar göstergeleri ısıtır ve notta yazar.
- G-1532: karmada hiçbir sembolü çalışmayan stratejinin nedeni yazar.
- G-1533: karma ve faktör eğrisinin sayıları ve logosu öteki eğrilerle aynı.
- G-1534: ilişki istatistiği kaydında hüküm zincirin yanında, uzun notlar alt satıra geçer.
- Testler: `tests/test_ust_dilim_seriler.py`, `tests/test_karma_eski_yillar.py`, `tests/tarayici/test_tam_deneme_bulgulari.py`.
- Kalan: Strateji fikirleri ve Parametre arama karışık listede 2000 öncesini hâlâ atıyor (kayıtlı denemelerle karşılaştırma bozulmasın diye ayrı karar).

## [x] G-1350, G-1351, G-1352, G-1353 · Kiralık sunucuyu tek komutla kurma, kişi diski, gece bakımı (Yağız 24.12)

**Amaç:** Temiz Ubuntu sunucuda `bulut/site/kur.sh` her şeyi kurar: Docker, güvenlik duvarı, anahtarla SSH, kapı, tünel, kutu açma görevi. Kişinin klasörü 5 GB'ı aşamaz. Sunucu veri paketini kendisi indirir; her gece son sürümü dener, kutuları yedekleyip yeniler.
**Bitme şartı:** `tests/test_sunucu_kurulum.py`, `tests/test_kutu_acma.py`.
**Dokunulacak dosyalar:** `bulut/site/`, `src/vela/data/pack_sync.py` (sunucunun indirme komutu), testler.
**Kapsam dışı:** sunucuyu kiralama, Supabase'de SQL çalıştırma, yedeği başka yere kopyalama, hata olunca haber verme.

## [x] G-1325, G-1326, G-1327 · Site izni, kutuda kalıcı oturum, kutu açma görevi (Yağız 23.12)

**Amaç:** Yönetenin panelde `site` işaretini verdiği kişi girer; kutusu ilk girişte sunucudaki görevle açılır (en çok 8, fazlası "Yer yok" sayfasını görür) ve kendiliğinden aynı hesaba bağlanır; bağ, kutu yeniden başlayınca da sürer.
**Bitme şartı:** `tests/test_bulut_site.py`, `tests/test_site_oturumu.py`, `tests/test_kapi.py`, `tests/test_kutu_acma.py`, `tests/tarayici/test_kapi_sayfasi.py`.
**Dokunulacak dosyalar:** `bulut/003_site.sql`, `bulut/KURULUM.md`, `bulut/site/`, `src/vela/gate/`, `src/vela/sync/account.py`, `src/vela/web/account_api.py`, `web/static/i18n`, testler.
**Kapsam dışı:** kişi klasörünün 5 GB kotası (sunucu kurulumu), kutuyu kendiliğinden silme ya da uyutma, gece güncellemesi, şifre sıfırlama.

## [x] G-1315 · Kapı: siteye hesapla giriş ve kişinin kendi kutusuna iletme (23.12)

**Amaç:** Tek adrese gelen kişi hesabıyla girer ya da üye olur; site izni varsa yalnız kendi kutusuna ulaşır, yoksa onay kodunu görür. Kapı ayrı servistir (`python -m vela.gate`), Docker'a erişmez.
**Bitme şartı:** `tests/test_kapi.py`, `tests/tarayici/test_kapi_sayfasi.py`.
**Dokunulacak dosyalar:** `src/vela/gate/`, `src/vela/sync/account.py`, `web/static/` (index.html, js/kalici.js, i18n), `bulut/site/`, testler.
**Kapsam dışı:** `site` sütunu ve `site_izni` işlevi, kutu açma görevi, kutunun hesaba kendiliğinden bağlanması, şifre sıfırlama.

## [x] G-1500…G-1502 · Piyasa genişliği ve yeni bilgi veren göstergeler (Yağız 24.12)

**Hedef:** Grafikte, formülde ve strateji kodunda 10 yeni gösterge: piyasa genişliği (ortalama üstündeki hisseler, yükselen–düşen çizgisi, McClellan, yeni zirve − yeni dip), seçilen günden ve son zirve/dipten VWAP, endekse göre beta ve korelasyon, VIX, ABD getiri eğrisi.

**Bitme şartı (test):** `tests/test_piyasa_gostergeleri.py`, `tests/js/indicators.test.mjs`, `tests/tarayici/test_gostergeler.py`, `tests/test_no_lookahead.py`.

**Kapsam dışı:** NASDAQ-100, FTSE 100 ve Nikkei 225'in geçmiş üyeleri; bugünün genişliğini gün içinde hesaplamak; VWAP'ı bilanço gününden kendiliğinden başlatmak (BIST'te gerçek açıklanma günü elimizde yok).

## [x] G-1495…G-1499 · Kullanım denemesindeki kalan küçük bulgular (Yağız 24.12)

**Hedef:** İlişki istatistiği kaydında neden, hedef ve satırın kendi ailesi yazar, "yeniden kuruluyor" yazısı bitince kalkar (G-1495); grafikte gösterge yazıları okunur, büyük değerler kısa, boş bölmenin nedeni yazılı, kendi listemin sütunları hizalı (G-1496); BIST PD/DD kartı son bilançodan, boş dönem sütunu yok (G-1497); sıralanmayan hissenin nedeni yazılı, parametre önerisi koddaki değeri dener, işlemsiz kayıt Sharpe sıralamasında sonda, aynı alarm iki kez kurulmaz (G-1498); takvim sırası, tarih ve eksi yüzde yazımı, tablo hizaları ve çeviriler (G-1499).

**Bitme şartı (test):** `tests/tarayici/test_kullanim_bulgulari.py`, `tests/tarayici/test_nedensellik.py`, `tests/test_fundamentals.py`, `tests/test_alarms_api.py`, `tests/js/{calendar,format,history-lists,param-range}.test.mjs`.

**Kapsam dışı:** Çizimde Ctrl+Z (yeni özellik), DOHOL başlığındaki soru işareti (kaynak metni), tarih kutusunun biçimi (tarayıcının dili), ısı haritasının BIST günü (ayrı veri kaynağı).

## [x] G-1510, G-1511, G-1512 · Yeni ülke ve sektör endeksleri (Yağız 24.12)

**Amaç:** TecDAX, SDAX, CAC 40, SMI, SOX ve 14 endeks daha listede, grafikte ve testlerde; paraları dolara, TL'ye ve euroya çevrilir, boştaki para o ülkenin politika faizini kazanır. Eksik olan (Tayvan faizi, bozuk kur yılları) sonuçta yazar.
**Bitme şartı:** `tests/test_yeni_endeksler.py`.
**Dokunulacak dosyalar:** `veri/semboller.csv`, `veri/semboller_kaynak.md`, `veri/faiz/`, `src/vela/data/` (symbols, rates, rates_fetch, history, chart_currency, market_close, nightly, old_prices), `src/vela/web/assumptions.py`, `src/vela/web/layered_measure.py`, `src/vela/web/research_api.py`, `js/research-symbols.js`, `i18n/en.json`, `de.json`, testler.

## [x] G-1474 · FRED yerine resmî kaynaklar (24.12)

**Hedef:** ABD enflasyonu BLS'ten, euro politika faizi ECB'den, ABD politika faizi New York Fed'den gelir; FRED'in şartları içeriği saklamayı yasaklıyor.

**Bitme şartı (test):** `tests/test_macro_update.py`, `tests/test_rates_fetch.py` (FRED'e hiç gidilmez).

**Kapsam dışı:** Ekonomik takvim (`calendar_fetch.py`) ABD TÜFE ve istihdam için hâlâ FRED'i okur: BLS'in takvim sayfası betiklere 403 veriyor.

## [x] G-1490…G-1494 · Kullanım denemesindeki dört önemli hata ve üç küçüğü (Yağız 24.12)

**Hedef:** Sembol ya da zaman dilimi değişince grafik son mumda kalır (G-1490), çizimler haftalık ve aylıkta kendi tarihinde durur (G-1491), uzun sermaye eğrisi bütünüyle görünür (G-1492), kaynak boş dönünce Finansallar kartı silinmez (G-1493), mıknatıs yalnız muma yakın basışı çeker, B/T işaretleri fiyat bölmesinde kalır, uyarılar kendiliğinden kapanır (G-1494).

**Bitme şartı (test):** `tests/tarayici/test_kullanim_bulgulari.py`, `tests/test_fundamentals.py`, `tests/js/drawings.test.mjs`.

**Kapsam dışı:** Dar ekran ve telefon görünümü (G-1480…1489), denemedeki öteki küçük bulgular (sonraki öneri).

## [x] G-1473 · Tahvil getirileri ve petrol (Yağız 24.12)

**Hedef:** ABD ve Euro bölgesi 2, 10, 30 yıllık tahvil getirisi ile WTI ve Brent spot fiyatı grafikte, formülde ve strateji kodunda gösterge olarak kullanılır (`getiri_eur_10()`, `petrol_brent()`).

**Bitme şartı (test):** `tests/test_gunluk_seriler.py`.

**Kapsam dışı:** Nedensellik tablosu ve gece paketi, sembol olarak grafik açmak (euro getirileri eksiye iniyor), FRED'den gelen eski iki seriyi taşımak.

## [x] G-1472 · Saatlik strateji testinin en küçük hâli (Yağız 24.12)

**Hedef:** Grafiğin altındaki "Kendi stratejini yaz" testinde mum boyu seçilir: Günlük (varsayılan) ya da Saatlik (sadece kripto, sadece geliştirme dönemi).

**Bitme şartı (test):** `tests/test_saatlik_test.py` (günde bir karar veren strateji günlük testle aynı sonucu verir, bir saat ileri bakan kod yakalanır), `tests/tarayici/test_strateji_paneli.py`.

**Kapsam dışı:** Risk kuralları, gün içi emirler, katmanlar, vergi, endeks karşılaştırması, parametre arama, toplu test, karma, kâğıt işlem ve alarm; 2/4 saatlik mum; kripto dışı semboller.

## [x] G-1471 · Kripto çiftleri (Yağız 24.12)

**Hedef:** BTC, ETH, BNB, LTC ve XRP (USDT karşılığı) günlük ve 1/2/4 saatlik mumlarla grafikte ve strateji testinde açılır; ayrı "Kripto" listesindedir, varsayılan sekmelerde yoktur.

**Bitme şartı (test):** `tests/test_kripto.py`, `tests/js/lists.test.mjs`.

**Kapsam dışı:** Gece paketi (şart yasaklıyor), canlı fiyat, vadeli kripto ve fonlama gideri, araştırmada hazır kripto sepeti.

## [x] G-1470 · Her gün açık piyasada yıl 365 gün (Yağız 24.12)

**Hedef:** Kripto gibi hafta sonu da işlem gören piyasada yıllık getiri, oynaklık, Sharpe ve Sortino doğru yıla bölünür; öteki piyasaların sonucu değişmez.

**Bitme şartı (test):** `tests/test_yil_gunu.py` (365 gün, her pencerede 252 kalan hafta içi piyasa, karışık eğri, kısa yol, rejim ve katman raporu).

**Kapsam dışı:** Kripto verisi (G-1471), saatlik test (G-1472), göstergelerin yıllıklandırması ve ileri test karnesi (kripto eklenirken).

## [x] G-1435…G-1440 · Göstergeleri özelleştir ve çoğalt (Yağız 24.12)

**Hedef:** Bilinen göstergeler yönünü renkle gösterir (Tillson yükselirken yeşil, düşerken kırmızı), her çizginin görünümü ayarlanır, 20 yeni gösterge eklenir.

**Bitme şartı (test):** `tests/js/indicator-style.test.mjs`, `tests/test_ek_gostergeler_4.py`, `tests/tarayici/test_gostergeler.py`, `tests/test_web_api.py` (fiyat kaynağı), `tests/test_no_lookahead.py`.

**Kapsam dışı:** Strateji kodunda ve kural kurucuda fiyat kaynağı seçimi, kendi göstergelerinde başka zaman dilimi.

## [x] G-1400…G-1407 · Strateji atölyesindeki 8 hata (Yağız 24.12)

**Hedef:** Atölyenin testleri, raporun sembol tablosu ve hata metinleri her para biriminde, her strateji türünde ve her dilde aynı kurala uyar.

**Bitme şartı (test):** `tests/test_mixed_cash.py`, `tests/test_portfolio_api.py` (karma testte sıra sonucu değiştirmez), `tests/test_sandbox.py` (`dizi.mean()` çalışır), `tests/test_layers.py`, `tests/test_layers_api.py`, `tests/test_rapor_detay.py` (sembol satırı portföyle aynı para ve günlerde), `tests/test_sablon_taramasi.py` (koşul değişince yeniden deneme), `tests/test_research_param_grid.py`, `tests/test_ceviri.py`.

**Kapsam dışı:** Bekleyen dört yöntem kararı, final dönemi, arka uç bulguları.

## [x] G-1360 · Temaya uymayan düğme ve kutular (Yağız 24.12)

**Amaç:** Hiçbir düğme ya da kutu tarayıcının gri varsayılan görünümünde kalmaz (ilk görülen: Finansallar karşılaştırma kutusu).
**Bitme şartı:** `tests/tarayici/test_tema_kutulari.py`.
**Dokunulacak dosyalar:** `web/static/index.html`, `css/app.css`, testler.

## [x] G-1345 · Sitede uzun süren test yarıda kesilmesin (Yağız 24.12)

**Amaç:** Sitenin önündeki Cloudflare 125 saniyede cevap gelmeyen isteği keser. 25 saniyede bitmeyen iş kutuda arka planda sürer; sayfa geçen süreyi gösterir ve sonucu sonradan alır. Masaüstü değişmez.
**Bitme şartı:** `tests/test_gec_cevap.py`, `tests/js/late-answer.test.mjs`, `tests/tarayici/test_uzun_is.py`.
**Dokunulacak dosyalar:** `src/vela/web/late_answer.py`, `src/vela/site_mode.py`, `web/static/` (index.html, app.css, js/late-answer.js, js/api.js, i18n), `bulut/site/KURULUM.md`, testler.
**Kapsam dışı:** yüzde olarak ilerleme, işi iptal etme, sayfa kapatılınca sonucu geri getirme (test kaydı Sonuç geçmişi'ne yine yazılır).

## [x] G-1335…G-1337 · Programın adı Velmast (Yağız 23.12)

**Amaç:** Görünen ad her yerde Velmast; kurulu Adiutorius ve Vela kendiliğinden, kayıt kaybetmeden ve ikinci program bırakmadan geçer.

**Bitme şartı:** `tests/test_velmast_windows.py`, `tests/test_velmast_adi.py`; gerçek Windows'ta `.github/kontrol/ad_gecisi.py` (yayımlanmış Adiutorius.exe kendini günceller).

## [x] G-1300 · Site kipi: program bir alan adının arkasında, kişinin kutusunda çalışsın (Yağız 23.12)

**Amaç:** `VELA_WEB_ADRESI` verilince program sitenin adresinden gelen isteği kabul eder, masaüstü işlerini kapatır, veri paketini yalnız okur, arama motorlarına kapalıdır. Ayar yokken davranış değişmez.
**Bitme şartı:** `tests/test_site_kipi.py`, `tests/test_site_kutusu.py`, `tests/tarayici/test_site_kipi_sayfasi.py`.
**Dokunulacak dosyalar:** `src/vela/site_mode.py`, `web/app.py`, `web/__main__.py`, `web/version.py`, `data/pack_sync.py`, `web/static/` (index.html, app.css, app.js, settings.js, guide.js, guide-topics.js, i18n), `bulut/site/`, testler.
**Kapsam dışı:** giriş kapısı, yedeği indirme, hesap oturumunun kalıcılığı, uzun testlerin arka plan işine çevrilmesi.

## [x] G-1520 · Vadeli serilerde sözleşme geçişi uyarısı (24.12)

**Hedef:** Petrol, gaz ve tahıl vadelisinde test yapan ya da grafiğe bakan kişi, Yahoo serisinin getiriyi saptırdığını görür.

**Bitme şartı (test):** `tests/test_vadeli_gecis.py`: uyarı tek test, toplu test, strateji karması, karşılaştırma ve atölyede yalnız CL=F, BZ=F, NG=F, ZC=F, ZW=F için bir kez çıkar; grafik cevabında kısa uyarı vardır. Tarayıcıda uyarı kutusu ve üç dil (`tests/tarayici/test_liste_vadeli.py`).

## [x] G-1310 · Strateji kodu dosyaya erişemez (güvenlik, 23.12)

**Amaç:** Atölyeye yazılan ya da başkasından alınan strateji ve gösterge kodu bilgisayardaki dosyaları okuyamaz, yazamaz; ağa ve programlara erişemez. Hazır örnekler ve kayıtlı stratejiler çalışmaya devam eder.
**Bitme şartı:** `tests/test_sandbox_guard.py` (Windows'ta da koşar), `Velmast.exe --test` bir strateji çalıştırır.
**Dokunulacak dosyalar:** `strategies/guard.py`, `strategies/transfer.py`, `strategies/sandbox.py`, `strategies/python_strategy.py`, `indicators/custom.py`, `web/masaustu.py`, `.github/workflows/windows-exe.yml`, testler.

## [x] G-1275 · Programı kaldırmanın kolay yolu (Yağız 23.12)

**Amaç:** Program Windows'un "Yüklü uygulamalar" listesinde görünür; oradan ya da Ayarlar → Hakkında → "Programı kaldır" ile kaldırılır. Kayıtlar için sorulur, varsayılan kalmasıdır.
**Bitme şartı:** `tests/test_kaldirma.py`, `tests/tarayici/test_ayarlar.py`; gerçek Windows denemesi `windows-exe.yml`'de.
**Dokunulacak dosyalar:** `src/vela/web/masaustu_kaldirma.py`, `src/vela/web/masaustu_kopyalar.py`, `src/vela/web/masaustu.py`, `src/vela/web/static/` (index.html, settings.js, i18n), `.github/workflows/windows-exe.yml`, `araclar/windows_benioku.txt`, testler.

## [x] G-1274 · Güncellemeden sonra tek program kalsın (Yağız 23.12)

**Amaç:** Kurulu program açılınca İndirilenler ve masaüstündeki eski kopyalarını (içeriğinden tanıyarak) Geri Dönüşüm Kutusu'na taşır, kısayollarını kendine bağlar. Daha yeni kopyaya, başka dosyalara ve kullanıcı verisine dokunmaz.
**Bitme şartı:** `tests/test_tek_kopya.py`; gerçek Windows denemesi `windows-exe.yml`'de.
**Dokunulacak dosyalar:** `src/vela/web/masaustu_kopyalar.py`, `src/vela/web/masaustu.py`, `.github/workflows/windows-exe.yml`, `araclar/windows_benioku.txt`, testler.

## [x] G-1270…G-1273 · Program eski sürümde kalmasın, hazır veri gelmiyorsa söylesin (Yağız 23.12)

**Amaç:** Güncellenemeyen program nedenini gösterir ve indirme bağlantısı verir; GitHub API'si cevap vermezse sürüm `surum.json`'dan öğrenilir; eski kopya yeniyi ezmez, yeni program eski kopyanın sayfasını göstermez; eski exe'ler ve geçici klasörler birikmez; ısı haritası ilk veri paketini bekler, erişim yoksa nedenini yazar.
**Bitme şartı:** `tests/test_guncelleme_guvenilir.py`, `tests/tarayici/test_ayarlar.py`, `tests/tarayici/test_isi_haritasi_ekrani.py`.
**Dokunulacak dosyalar:** `src/vela/web/masaustu.py`, `src/vela/web/masaustu_guncelle.py`, `src/vela/web/version.py`, `src/vela/web/app.py`, `src/vela/data/pack_sync.py`, `src/vela/web/static/` (index.html, app.css, app.js, settings.js, heatmap.js, i18n), `.github/workflows/windows-exe.yml`, testler.

## [x] G-1262, G-1263, G-1264 · Sonuç geçmişinde ayrıntı ve başka teste gönderme (Yağız 23.12)

**Amaç:** Satıra basınca ayrıntı sekmeden çıkmadan açılır (eğri, ölçüler, geçtiği ve kaldığı sınavlar, nedeni). Aynı strateji kendi varsayımlarıyla Geriye dönük test, Parametre arama ve Çapraz teste gönderilir; o testler kaynağıyla kaydedilir. Çapraz test kendi türüyle, hükmüyle yazılır; deneme sayacı değişmez.
**Bitme şartı:** `tests/tarayici/test_gecmis_ayrintisi.py`, `tests/js/history-exams.test.mjs`, `tests/test_history_api.py`.
**Dokunulacak dosyalar:** `results/history.py`, `research/store.py`, `web/history_api.py`, `web/batch_api.py`, `web/research_api.py`, `web/strategy_test_api.py`, `web/static/index.html`, `css/app.css`, `js/history*.js`, `js/sent-test.js`, `js/equity-chart.js`, `js/cross-verdicts.js`, `js/cross-test.js`, `js/param-search.js`, `js/research*.js`, `js/guide-topics.js`, `i18n/en.json`, `de.json`, testler.

## [x] G-1260, G-1261 · Sonuç geçmişinde sıralama ve favori listeleri (Yağız 23.12)

**Amaç:** Her sütun başlığa basınca sıralanır (ters yön, sonra özgün sıra); kayıtlar kullanıcının adlandırdığı listelere yıldızla eklenir. Kayıtlar ve deneme sayacı değişmez.
**Bitme şartı:** `tests/tarayici/test_gecmis_listeleri.py`, `tests/js/history-lists.test.mjs`.
**Dokunulacak dosyalar:** `web/static/index.html`, `css/app.css`, `js/history.js`, `js/history-lists.js`, `js/history-favorites.js`, `js/scan-sort.js`, `js/guide-topics.js`, `i18n/en.json`, `de.json`, `web/history_api.py`, `sync/records.py`, testler.

## [x] G-1180 · Üst menü çizgisi, satır şeridi, yüklenme simgesi, çizgi rengi, üye olma formu (Yağız 23.12)

**Amaç:** Üst menüde üzerine gelinen düğmenin çizgisi ortadan açılır, ortaya kapanır; liste ve tablo satırında ince şerit; beklerken dönen simge; renk Ayarlar → Tema → Çizgi rengi'nden (varsayılan beyaz); üye olma penceresi okunur ve hizalı.
**Bitme şartı:** `tests/tarayici/test_gorunum_secimi.py`.
**Dokunulacak dosyalar:** `web/static/index.html`, `css/app.css`, `js/theme.js`, `js/settings.js`, `js/dom.js`, `js/app.js`, `i18n/en.json`, `de.json`, testler.

## [x] G-1140 · Rehberde her pencere (Yağız 23.12)

**Amaç:** Her sayfa, sekme ve pencerenin rehberde ne işe yaradığı ve nasıl çalıştığı anlatılır.
**Bitme şartı:** `tests/test_rehber_kapsam.py`: arayüzdeki her pencerenin anlatımı ve EN/DE çevirisi var.
**Dokunulacak dosyalar:** `web/static/js/guide.js`, `guide-topics.js`, `index.html`, `app.css`, `i18n/en.json`, `de.json`, testler.

## 25.12'de `BACKLOG.md`'den çıkarılan eski bölümler ve taslaklar

Çoğu bitti; hâlâ açık olanlar `BACKLOG.md`'deki "Açık fikirler"de kısaca yazar.

Biten görevler `BACKLOG_ARSIV.md`'de (G-001 … G-123 ve 13.12'ye kadar bitenler; 11.12 ve 13.12'de taşındı); bağımlılık satırı ("Önce G-0xx bitmeli") arşivdeki görevi bitmiş sayar.
Bu dosya uzadıkça biten (`[x]`) görevler aynı sırayla arşivin sonuna taşınır; başlıklar ve taslaklar burada kalır.

## Yeni hedef: TradingView benzeri özel site (2026-11-29, Yağız onayı)

Onaylanan ekran taslağında üç ekran var: grafik ve atölye, yapay zeka araştırması, Finansallar. Kararlar ve gerekçeleri `KARARLAR.md`'de (2026-11-29 · Yeni hedef). Sıra:
1. Veri ve web iskeleti (G-073 … G-077).
2. Ekranın parçaları (aşağıdaki taslak).
3. En son giriş, kod yalıtımı ve yayın.

## Strateji atölyesi: elle yazım, sembol seçimi, parametre arama (Yağız 19.12; açık görevlerin önünde, bu sırayla, her biri ayrı öneri)

Yağız 19.12: "strateji atölyesinde kendimiz stratejimizi yapay zekâ dışında yazabilelim; test edilecek sembol olarak hisseler, vadelilerin kendisini seçebilelim; çapraz test ve strateji fikirleri arasına kurduğumuz stratejinin değerlerini istediğimiz aralıklarla değiştirerek ideal sayıları bulalım."

## Strateji atölyesini ölçülebilir ve ucuz yap (Yağız 18.12; açık görevlerin önünde, bu sırayla, her biri ayrı öneri)

Gerekçe ve bilinen sınırlar `KARARLAR.md`'de (18.12 · Strateji atölyesi). Bu beş görev bitene kadar yeni veri kaynağı ya da yeni ekran önerilmez (Yağız açıkça isterse yapılır).

## İstatistik hazırlığı (Yağız 19.12; açık görevlerin önünde, bu sırayla, her biri ayrı öneri)

Haber işi bitti; sıra "istatistik ve veri işleme", sonra nedensellik ölçümü. Yağız 19.12 kartla 1–3'ü seçti:
G-882 veri karnesi → G-883 Wikipedia kapsam kayması → G-884 şüpheli fiyat günleri. G-885 (tek deneme defteri) ve
G-886 (makro revizyon payı) karneden sonra değerlendirilir. G-885'in strateji kısmı 22.12'de yapıldı (Romano-Wolf);
kalanı G-960. İlişki istatistiği ekranının defteri 25.12 Cuma'dan önce ele alınmaz (Yağız 22.12).

## Gece veri hazırlama (2026-12-08, Yağız onayı: "1. ve 2. adımları atalım"; GitHub'da, veri gizli)

Nedenselliğin (Faz 3–4) ön şartı: her iş günü gece veriler toplanır ve "o gün bilinen" değerlerle hizalanır.
İş akışı ve veri gizli `yagiz-demir1/vela-veri` deposunda; kod bu depoda. Her parça tek öneri, Claude yapar.
Kalan parçalar taslaktır; sırası gelince şablona çevrilir.

- [x] **1. Bütün sembollerin günlük fiyatı** (`data/nightly.py`): artımlı güncelleme, düzeltilmiş fiyat değişince
  baştan indirme, hata olursa eski satırlar kalır, `ozet.json`'da durum, eskilik ve kalite notları.
- [x] **2. Hizalanmış veri tablosu** (`data/panel.py`, `data/external.py` = G-135): her iş günü için kapanışlar
  (doldurmasız), politika faizi, yayımlanmış yıllık enflasyon, reel faiz, takvim olayları; gece işi `hizali.parquet` yazar.
- [x] **3. Haber başlığı arşivi** (`data/news.py`): TCMB, Fed, ECB, BoE, BoJ, EIA akışlarından başlık, bağlantı,
  yayın ve ilk görülme zamanı; üç saatte bir gizli deponun `kayit/haberler` dalına eklenir. Şirket duyuruları (KAP) yok:
  KAP programla sorgulamayı engelliyor.
- [ ] **4. Program hazır veriyi indirir:** gizli depodan okumak için salt okunur anahtar gerekir (Yağız'la kurulur).
  Başlık arşivi G-167 ile iner (`VELA_VERI_ANAHTARI`); fiyat tablosu henüz inmez.

## Yeni hedef – sonraki görevler (taslak; sırayla şablona çevrilecek)

Ekranın parçaları:
- Göstergeler (G-078, G-081), saatlik zaman dilimleri (G-082) ve kendi listelerim (G-083, G-084) göreve çevrildi (30.11).
- **Gösterge parametre penceresi** (G-081'den sonra): göstergenin parametreleri düzenlenir, renk seçilir.
- **İzleme listesi 2** (G-084'ten sonra): sürükleyerek sıralama, bölüm başlıkları, son fiyat ve günlük değişim.
- **Çizim araçları 1:** G-096 olarak yapıldı (05.12).
- **Çizim araçları 2:** G-100 olarak yapıldı (05.12).
- **Python strateji arayüzü:** çekirdeği G-085 olarak göreve çevrildi (30.11).
- **Kodu ayrı süreçte çalıştırma ve strateji testi API'si:** G-093, G-094 olarak göreve çevrildi (01.12).
- **Strateji testi paneli:** G-095 olarak yapıldı (05.12).
- **Kayıtlı stratejilerim:** G-103 olarak yapıldı (05.12); bir listenin bütün sembollerinde toplu test G-108 (05.12).
- **Sadeleştirme turu (06.12, Yağız onayı):** G-109 (kullanılmayan kod, arşiv), G-110 (`app.js`'yi bölmek, ortak JS yardımcıları).
- **Çekirdeği ekrana bağlama turu (06.12):** G-111 … G-118 (test varsayımları, parametre taraması, sonuç geçmişi, izleme listesinde fiyat, makro seriler, reel getiri). **Faiz ve reel getiri turu (06.12):** G-119 … G-123. Hepsi bitti, arşivde.
- **Finansallar sekmesi:** API G-087, özet ve tablolar G-089 … G-092 (G-088 bölündü, 01.12); grafikler ve bilgi kutuları G-102 (05.12).
- **Tarayıcı sayfası:** G-101 olarak yapıldı (05.12).
- **Yapay zeka araştırma sayfası:** G-097 … G-099 olarak yapıldı (05.12). Kalan Faz 3: nedensellik kartları, kaynak tarama.
- **Streamlit arayüzünü kaldırmak:** G-107 olarak yapıldı (05.12, Yağız'ın kararı). Web ekranında karşılığı olmayanlar `KARARLAR.md`'de listeli.

Giriş ve yayın (en son):
- **Hesaplar ve giriş:**
  - Davetli kullanıcılar; parola özeti, oturum çerezi.
  - Her kullanıcının kendi listeleri, çizimleri ve stratejileri.
- **Gerçek yalıtım:** kullanıcı kodu ağsız, salt okunur, CPU/bellek/süre sınırlı bir konteynerde çalışır. Site açılmadan önce şart.
- **Barındırma:** seçenekler ve aylık maliyet karşılaştırılır, Yağız seçer. Hesapları Yağız açar.

## Faz 3 – Nedensellik kartları (taslak, 2026-12-05; Yağız onaylayınca göreve çevrilir)

Kaynak: `HEDEF.md` Faz 3. Araştırma ajanı (planlayıcı) G-097 … G-099 ile yapıldı; kalan: nedensellik kartı ve kaynak tarama.
Sınır: Faz 3 kartı sadece **yazar ve saklar**. Kartın veriyle sınanması (olay çalışması, gecikmeli ilişki, kontrol değişkenleri) Faz 4'tür.

Önerilen parçalar (sırayla; her biri tek öneri):

1. **Kart veri modeli ve saklama** (saf Python): `vela/causal/cards.py`.
   - Alanlar: neden, sonuç, beklenen yön (artırır / azaltır), beklenen gecikme (gün aralığı), mekanizma (neden böyle olmalı), kaynak, oluşturan (insan / model), durum (taslak / onaylı), tarih.
   - Neden ve sonuç sembol listesinden seçilir (ör. `CL=F` → `THYAO.IS`); böylece Faz 4'te veriyle sınanabilir. Listede olmayan neden (ör. ECB faizi) serbest metin olarak yazılır ve "verisi yok" diye işaretlenir.
   - Saklama `veri/nedensellik/<ad>.json`; doğrulama, listeleme, kaydetme, silme. Durum "destekleniyor / desteklenmiyor / belirsiz" Faz 4'te eklenir.
2. **API**: `GET/POST/PUT/DELETE /api/causal/cards`; yazan istekler sadece kendi sayfamızdan.
3. **Web sayfası "Nedensellik"** (Tarayıcı ve Yapay zeka araştırması yanında üçüncü sayfa): kart listesi ve kart formu. `HEDEF.md`'deki örnekler (petrol → THYAO, USD/TRY → ihracatçılar, ECB faizi → bankalar, altın ↔ reel faiz) "örnek kart" olarak sunulur; kullanıcı seçip düzenler.
4. **Kaynak tarama** (isteğe bağlı, en son): arXiv q-fin özetleri → Gemini kart taslağı çıkarır (durum: taslak, oluşturan: model) → insan sayfada onaylar ya da siler. Model karar vermez; onaysız kart hiçbir yerde kullanılmaz.

Yağız'ın karar vereceği noktalar:
- 1. ve 2. parçayı ajan mı yazsın (saf Python'da güvenilir; ücretsiz Gemini kotası harcar), Claude mu?
- Kaynak tarama şimdi mi, Faz 4'ün ilk testi yazıldıktan sonra mı? (Öneri: sonra; sınanamayan kart birikmesin.)
- Listede olmayan nedenler (faiz, enflasyon) için makro veri Faz 4'ün işi; Faz 3'te serbest metin yeterli mi?

## Faz 2 – Sonraki görevler (taslak; şablona çevrilecek)

Sıra (2026-11-29, ikinci güncelleme): G-056 … G-061 göreve çevrildi (ertesi gün açılışında işlem, ödünç maliyeti, döviz çevirimi, portföy motoru, parametre taraması, Sharpe farkı testi). Kalanlar:

- ~~Reel getiri: TÜFE verisi ve enflasyona göre reel sonuç~~ → G-118 (veri `veri/makro/` altında, kaynak FRED ve OECD).
- Döviz çevirimini ve portföy motorunu toplu çalıştırmaya ve deney tanımına bağlamak.
- Portföy düzeyindeki stratejiler: varlık sınıfları arasında trend takibi, volatilite hedefleme, kesitsel momentum.
- Tam endeks bileşenleri (BIST 30, DAX 40, NASDAQ-100) ve hayatta kalma yanlılığı notu.
- Sharpe farkı testini karşılaştırma sayfasına eklemek.
- Haber başlığı arşivi (RSS): merkez bankası ve şirket duyurularının başlığı, bağlantısı ve yayın zamanı; sadece sona eklenen, zaman damgalı kayıt (G-054 ile aynı ilke). Metnin tamamı saklanmaz.
- ~~Arayüze nakit getirisi, işlem zamanı ve para birimi seçenekleri~~ → G-111, G-122 ("⚙" test varsayımları).
- Deney geçmişi sayfası (tanım, kod sürümü, deneme sayısı, sonuç).
- Faz 3: strateji ve nedensellik kartı veri modeli ve arayüzden girişi; araştırma ajanı (günlük deney bütçesi, sadece geliştirme dönemi, JSON deney tanımı; final testini insan onaylar).

Not: `HEDEF.md` Faz 2'de yukarıdaki kayan pencere, parametre taraması ve döviz çevirimine ek olarak tam endeks bileşenleri (BIST 30, DAX 40, NASDAQ-100) de var. Faz 2 bunlar bitince biter.

## İleride – kullanıcı istekleri (2026-11-28; taslak)

Sıra (kullanıcı): grafik → gösterge seçimi → çekirdek sistem. Mevcut karşılaştırma sayfası şimdilik bir başlangıç; bu maddelerle geliştirilecek.

**1. TradingView benzeri grafik** → G-036, G-037 olarak göreve çevrildi (Plotly seçildi, bkz. KARARLAR).
- Mum grafiği (açılış, en yüksek, en düşük, kapanış) ve altında hacim; yakınlaştırma ve kaydırma.
- Fiyatın üstünde göstergeler (SMA/EMA, Bollinger); altta ayrı panellerde RSI ve MACD.
- Stratejinin al/sat noktaları grafikte işaretli; altta strateji ve al-tut sermaye eğrisi.
- Kütüphane kararı açık: Plotly (Streamlit'te yerleşik, test etmesi kolay) ya da TradingView'in açık kaynaklı Lightweight Charts kütüphanesi (görünüşü en yakın; Streamlit sarmalayıcıları daha az bakımlı, atıf şartı var). Karar `KARARLAR.md`'ye yazılacak.

**2. Göstergelerin ve parametrelerin değiştirilebilmesi** → G-038 … G-042 olarak göreve çevrildi.
- Arayüzde her stratejinin parametreleri seçilebilir (ör. hızlı/yavaş ortalama uzunluğu, RSI eşikleri); ortalama türü SMA ya da EMA.
- Yeni göstergeler: Stokastik, ADX, CCI, Williams %R, Donchian ve Keltner kanalları, OBV, Ichimoku.
- Basit kural kurucu: "gösterge A [büyüktür / küçüktür / yukarı keser / aşağı keser] gösterge B ya da eşik" → giriş ve çıkış kuralı; kurulan strateji kart olarak kaydedilir (Faz 3: arayüzden strateji kartı girişi).
- Aşırı uyum koruması: arayüzde denenen her parametre ve kural bir deneme olarak kaydedilir ve deflated Sharpe'ın deneme sayısına girer; elle denemeler de sayılır.

**3. Çekirdek sistem (HEDEF uzun vadeli hedef)**
- Nedensellik kartları (Faz 3), nedensellik testleri (Faz 4), hibrit karar sistemi (Faz 5). Sıra ve gerekçe: `KARARLAR.md`'ye yazılacak.

## Olay tabanlı nedensellik (Yağız 12.12)

Yağız'ın isteği: nedensellik haber ve resmi kararlardan anlaşılan olaylardan kurulsun; tarih/gecikme seçilmesin, sistem bugünkü durumu alıp geçmişteki benzer olaylara ve benzer konjonktüre baksın; "X bundan nasıl etkilenir" sorusu ve hisse görünümü (zincirli + doğrudan) olsun. Karar ve gerekçe `KARARLAR.md`'de (2026-12-12 · Olay tabanlı nedensellik). Sıra: G-420 … G-426, her biri ayrı öneri.

### Haber olay kaydı (Yağız 13.12)

Yağız'ın isteği: RSS akışları günde birkaç kez taransın, her başlık bir kez sınıflanıp olay kaydı olarak saklansın; program her seferinde yeniden sınıflamak yerine bu kaydı okusun ve yeterli geçmiş birikince bu olay türleri İlişki istatistiğinde neden olsun. Ek kaynaklar: resmi kurumlar, Türk ekonomi basını, Asya, ABD/Avrupa basını, Orta Doğu ve Rusya.

### Haber sınıflaması ve Gemini harcaması (Yağız 18.12)

Yağız'ın sırası (gerekçe ve bilinen sınırlar `KARARLAR.md`, 19.12): A) Wikipedia doldurmasından önce bitecekler: G-813 (ayrı anahtar ve harcama defteri; bitti), G-814 (tarama Flex katmanında; bitti), G-815 (Wikipedia doldurması Batch API ile; bitti), G-821 (bekleyen başlıklar Batch API ile; bitti), G-816 (ön filtre, haber başlıkları; bitti), G-822 (ön filtre, Wikipedia; bitti), G-817 (test seti ve doğruluk ölçümü; bitti), G-823 (yeni türler ve istem düzeltmeleri; bitti), G-818 (nadir türlere ikinci soru, eşzamanlı yollar; bitti), G-824 (ikinci soru, başlıkların batch yolu; bitti), G-825 (ikinci soru, Wikipedia batch yolu; bitti), G-819 (önem kuralı; bitti). B) Doldurma bir görev değil, çalıştırmadır (19.12'de bitti; sonuçlar `KARARLAR.md`): Yağız yeni projenin harcama sınırını koyunca önce yeni istemin doğruluğu ölçülür (G-817'nin komutu; eskisinden düşükse istem geri alınır), sonra bekleyen başlıklar sınıflanır, sonra Wikipedia kaydı 2005'ten doldurulur (batch). C) Sonra sırayla G-799 (bitti), G-803 (bitti), G-826 (G-819'un devamı: kuruluş sayısı sekmede; bitti), G-782 (bitti), G-804 (bitti; G-782'nin sütunlarında). Sonra G-881 (çatışma, tehdit, yumuşama ve yaptırımın haber geçmişi vekilden ayrı tür; Yağız 19.12; bitti). D) G-820 (tarama gözcüsü ve 6 saat uyarısı; bitti. Dış zamanlayıcı 11.12'den beri kurulu). Her görev ayrı öneri; birleştirme Yağız'ın onayıyla. Yağız'ın 2. ve 4. maddesi görev boyu kuralı yüzünden bölündü (G-814 + G-815 + G-821, G-817 + G-823 + G-818 + G-824 + G-825).
