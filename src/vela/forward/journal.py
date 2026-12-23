"""Sanal portföy günlüğü (forward journal) ve ileriye dönük test (G-053)."""
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from vela.engine.shorting import carried_weights, price_factors
from vela.data import market_close
from vela.data.loader import load_prices, unfinished_days
from vela.data.universe import all_tickers
from vela.experiments.runner import code_version
from vela.ui.params import build_strategy

# 5 klasik strateji varsayılan parametreleri (G-014, G-015, G-016, G-038)
DEFAULT_PARAMS = {
    "ma_crossover": {"fast": 50, "slow": 200},
    "rsi_reversion": {"window": 14, "low": 30.0, "high": 70.0},
    "momentum_12_1": {"lookback": 252, "skip": 21},
    "bollinger_breakout": {"window": 20, "k": 2.0},
    "macd": {"fast": 12, "slow": 26, "signal": 9},
}

# 21 varlık x 5 strateji = 105 girdi
FORWARD_SET = [
    {"ticker": t, "strategy": s, "params": p}
    for t in all_tickers()
    for s, p in DEFAULT_PARAMS.items()
]


def record_signals(
    asof, journal_path="veri/ileri/gunluk.csv", source=None, cache_dir=None, entries=None, errors=None,
    now=None, load_until=None, loaded=None,
) -> int:
    """Her girdi için asof günündeki sinyali hesaplar ve günlüğe ekler.

    Aynı (asof, ticker, strategy, params) kaydı varsa atlar (idempotency).
    Tatil günlerinde veri yoksa o varlığı atlar. cache_dir verilmezse environment
    değişkenine (VELA_CACHE_DIR), o da yoksa .cache/prices klasörüne bakar.

    Her satıra aynı indirmeden önceki işlem gününün tarihi ve kapanışı da (prev_date, prev_close) yazılır:
    düzeltilmiş fiyatlar temettü ve bölünmede geriye doğru yeniden ölçeklendiği için ardışık iki günün
    getirisi aynı indirmedeki iki kapanıştan hesaplanmalıdır (bkz. forward_equity).
    Bir girdi hata verirse atlanır; errors listesi verilmişse (ticker, strateji, hata metni) eklenir.

    G-1069: piyasası `now` anında kapanmamış gün kaydedilmez (kapanış diye gün ortası fiyatı yazılıyordu); sonraki
    çalışma kaydeder. `load_until`: fiyatların isteneceği son gün; `loaded`: bu çalışmada yüklenmiş fiyatlar (ya da hata),
    `record_pending` her gün için aynı indirmeyi kullansın diye.
    """
    if entries is None:
        entries = FORWARD_SET

    if cache_dir is None:
        cache_dir = os.environ.get("VELA_CACHE_DIR", ".cache/prices")

    asof_ts = pd.Timestamp(asof)
    asof_str = asof_ts.strftime("%Y-%m-%d")
    jp = Path(journal_path)

    existing = set()
    if jp.exists() and jp.stat().st_size > 0:
        # Okunamayan günlük hata verir: sessizce boş sayılırsa aynı satırlar tekrar eklenirdi.
        df_old = pd.read_csv(jp, dtype=str)
        if not df_old.empty and all(c in df_old.columns for c in ["asof", "ticker", "strategy", "params"]):
            existing = set(zip(df_old["asof"], df_old["ticker"], df_old["strategy"], df_old["params"]))

    new_rows = []
    version = code_version()
    recorded_at = datetime.now(UTC).isoformat()

    for entry in entries:
        ticker = entry["ticker"]
        strat_name = entry["strategy"]
        params = entry["params"]
        params_json = json.dumps(params, sort_keys=True)

        if (asof_str, ticker, strat_name, params_json) in existing:
            continue

        try:
            # Sinyal için asof tarihine kadarki veri yüklenir (end exclusive olduğu için +1 gün)
            end_load = (pd.Timestamp(load_until or asof_ts) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            prices = _prices_once(loaded, ticker, end_load, source, cache_dir, now)

            # Saat dilimi uyumu (prices.index aware ise asof_ts de aware olmalı)
            curr_asof = asof_ts
            if prices.index.tz is not None and curr_asof.tz is None:
                curr_asof = curr_asof.tz_localize(prices.index.tz)

            if curr_asof not in prices.index or asof_ts in unfinished_days(prices):
                continue

            close_price = float(prices.at[curr_asof, "close"])
            earlier = prices.index[prices.index < curr_asof]
            prev_date = earlier[-1].strftime("%Y-%m-%d") if len(earlier) else ""
            prev_close = float(prices.at[earlier[-1], "close"]) if len(earlier) else float("nan")
            strat_func = build_strategy(strat_name, params)

            # Geleceğe bakmamak için sadece asof'a kadarki seriyi göndeririz
            pos_series = strat_func(prices.loc[:curr_asof, "close"])
            if pos_series.empty:
                continue
            last_pos = float(pos_series.iloc[-1])

            new_rows.append({
                "asof": asof_str,
                "ticker": ticker,
                "strategy": strat_name,
                "params": params_json,
                "position": last_pos,
                "close": close_price,
                "prev_date": prev_date,
                "prev_close": prev_close,
                "code_version": version,
                "recorded_at": recorded_at,
            })
        except Exception as exc:  # bir varlığın hatası diğerlerini durdurmaz, ama sessizce de kaybolmaz
            if errors is not None:
                errors.append((ticker, strat_name, f"{type(exc).__name__}: {exc}"))
            continue

    if new_rows:
        df_new = pd.DataFrame(new_rows)
        jp.parent.mkdir(parents=True, exist_ok=True)
        header = not jp.exists() or jp.stat().st_size == 0
        df_new.to_csv(jp, mode="a", header=header, index=False)

    return len(new_rows)


def _prices_once(loaded, ticker, end, source, cache_dir, now):
    """Fiyatları yükler; `loaded` verilmişse aynı varlık bu çalışmada bir kez istenir (başarısız istek de yinelenmez)."""
    if loaded is None:
        return load_prices(ticker, "2010-01-01", end, source=source, cache_dir=cache_dir, now=now)
    if ticker not in loaded:
        try:
            loaded[ticker] = load_prices(ticker, "2010-01-01", end, source=source, cache_dir=cache_dir, now=now)
        except Exception as exc:
            loaded[ticker] = exc
    if isinstance(loaded[ticker], Exception):
        raise loaded[ticker]
    return loaded[ticker]


CATCH_UP_DAYS = 7  # iş günü: iş geç başlarsa ya da bir piyasa o an açıksa eksik kalan günler sonraki çalışmada yazılır


def record_pending(journal_path="veri/ileri/gunluk.csv", now=None, **options) -> int:
    """Son `CATCH_UP_DAYS` iş gününün günlükte olmayan, kapanışı kesinleşmiş sinyallerini kaydeder (G-1069).

    İş akışı çalıştığı anın UTC gününü kaydediyordu; GitHub işi gece yarısından sonra başlatınca henüz verisi olmayan
    yeni günü arıyor ve hiçbir satır yazmıyordu. Geç yazılan günün sinyali yine sadece o güne kadarki fiyatlardan
    hesaplanır; satırın `recorded_at` değeri gerçek kayıt anını gösterir."""
    now = now or datetime.now(UTC)
    today = pd.Timestamp(now.astimezone(UTC).date())
    days = pd.bdate_range(end=today, periods=CATCH_UP_DAYS)
    loaded: dict = {}
    count = sum(record_signals(day, journal_path, now=now, load_until=today, loaded=loaded, **options) for day in days)
    errors = options.get("errors")
    if errors:  # aynı hata her gün için yinelenmesin
        errors[:] = list(dict.fromkeys(errors))
    return count


def final_rows(journal: pd.DataFrame) -> pd.DataFrame:
    """Kapanış kesinleşmeden yazılmış satırları hesaptan çıkarır (G-1069); dosyadaki satırlar silinmez.

    Eski iş akışı gün içinde başladığında kapanış diye gün ortası fiyatı yazıyordu (850 satırın 570'i). Satırın
    `recorded_at` anında o günün piyasası kapanmamışsa satır sayılmaz. `recorded_at` yoksa satır olduğu gibi kalır."""
    if journal.empty or "recorded_at" not in journal.columns:
        return journal
    moments = pd.to_datetime(journal["recorded_at"], utc=True, errors="coerce")
    days = journal["asof"].astype(str).str[:10]
    early = [pd.notna(moment) and not market_close.is_final(ticker, day, moment.to_pydatetime())
             for ticker, day, moment in zip(journal["ticker"], days, moments)]
    return journal[~pd.Series(early, index=journal.index)]


def forward_equity(journal_path) -> pd.DataFrame:
    """Günlükteki ardışık kayıtlardan gerçekleşen getirileri ve sermaye eğrisini hesaplar.

    Getiri = önceki_pozisyon * (mevcut_kapanış / önceki_kapanış - 1)
    """
    jp = Path(journal_path)
    if not jp.exists() or jp.stat().st_size == 0:
        return pd.DataFrame(columns=["asof", "ticker", "strategy", "params", "strat_equity", "bench_equity"])

    df = final_rows(pd.read_csv(journal_path, parse_dates=["asof"]))
    if df.empty:
        return pd.DataFrame(columns=["asof", "ticker", "strategy", "params", "strat_equity", "bench_equity"])

    df = df.sort_values(["ticker", "strategy", "params", "asof"])

    all_results = []
    for (ticker, strat, params), group in df.groupby(["ticker", "strategy", "params"], sort=False):
        group = group.sort_values("asof")
        if len(group) < 2:
            res = pd.DataFrame({
                "asof": group["asof"],
                "ticker": ticker,
                "strategy": strat,
                "params": params,
                "strat_equity": 1.0,
                "bench_equity": 1.0,
            })
            all_results.append(res)
            continue

        closes = group["close"].to_numpy(dtype=float)
        positions = group["position"].to_numpy(dtype=float)

        # Getirinin tabanı: bugünkü satırdaki prev_close, önceki kaydın günüyle aynı günse (arada eksik gün
        # yoksa) aynı indirmeden geldiği için temettü/bölünme ölçeği tutarlıdır; yoksa önceki kaydın kapanışı.
        base = closes[:-1].copy()
        if "prev_date" in group.columns and "prev_close" in group.columns:
            prev_dates = pd.to_datetime(group["prev_date"], errors="coerce").to_numpy()[1:]
            prev_closes = pd.to_numeric(group["prev_close"], errors="coerce").to_numpy(dtype=float)[1:]
            same_day = (prev_dates == group["asof"].to_numpy()[:-1]) & np.isfinite(prev_closes) & (prev_closes > 0)
            base = np.where(same_day, prev_closes, base)
        price_rets = closes[1:] / base - 1.0

        # Getiri: önceki kaydın pozisyonu ile bugünkü değişim
        _, held = carried_weights(np.cumprod(np.insert(1.0 + price_rets, 0, 1.0)), positions)  # G-1070: açığa satış
        bench_rets = price_rets

        strat_eq = np.insert(np.cumprod(price_factors(held[:-1], price_rets)), 0, 1.0)
        bench_eq = np.insert(np.cumprod(1.0 + bench_rets), 0, 1.0)

        res = pd.DataFrame({
            "asof": group["asof"],
            "ticker": ticker,
            "strategy": strat,
            "params": params,
            "strat_equity": strat_eq,
            "bench_equity": bench_eq,
        })
        all_results.append(res)

    if not all_results:
        return pd.DataFrame(columns=["asof", "ticker", "strategy", "params", "strat_equity", "bench_equity"])

    return pd.concat(all_results, ignore_index=True)
