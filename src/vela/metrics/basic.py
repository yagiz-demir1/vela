"""Temel performans metrikleri (G-006, G-051)."""

import numpy as np
import pandas as pd

from vela.metrics.year import days_per_year


def total_return(equity: pd.Series) -> float:
    """Toplam getiriyi hesaplar."""
    if len(equity) < 2:
        return 0.0
    return float((equity.iloc[-1] / equity.iloc[0]) - 1.0)


def annual_return(equity: pd.Series) -> float:
    """Yıllıklandırılmış getiriyi (CAGR) hesaplar: yıl 252 iş günü, her gün açık piyasada 365 gün (G-1470)."""
    if len(equity) < 2:
        return 0.0
    total_days = len(equity) - 1
    if total_days == 0:
        return 0.0
    ratio = equity.iloc[-1] / equity.iloc[0]
    if not ratio > 0:  # eğri sıfıra ya da altına indi: para bitti, kök alınamaz (gerçek veri denemesi, 06.12)
        return -1.0
    return float(ratio ** (days_per_year(equity.index) / total_days) - 1.0)


def annual_volatility(equity: pd.Series) -> float:
    """Yıllıklandırılmış volatiliteyi (standart sapma) hesaplar."""
    if len(equity) < 2:
        return 0.0
    returns = equity.pct_change().dropna()
    if returns.empty:
        return 0.0
    return float(returns.std() * np.sqrt(days_per_year(equity.index)))


def sharpe(equity: pd.Series, risk_free: float = 0.0, cash_returns: pd.Series | None = None) -> float:
    """Yıllıklandırılmış Sharpe oranını hesaplar (standart tanım).

    Sharpe = (günlük fazla getirilerin ortalaması) / (günlük getirilerin standart sapması) × √(yıldaki gün: 252 ya da 365).
    cash_returns verilirse fazla getiri = günlük getiri - aynı günün nakit getirisi.
    Verilmezse fazla getiri = günlük getiri - risk_free / yıldaki gün (risk_free yıllık orandır).
    Payda fazla getirinin değil getirinin standart sapmasıdır: hep nakitte duran bir stratejide fazla
    getiri yalnızca yuvarlama gürültüsüdür ve onun standart sapmasına bölmek anlamsız büyük sayılar verir.
    """
    returns = equity.pct_change().dropna()
    if len(returns) < 2:
        return np.nan
    std = returns.std()
    if std == 0 or np.isnan(std):
        return np.nan

    if cash_returns is not None:
        # equity.pct_change() i. gün için (i-1)'e göre değişim verir; aynı günün nakit getirisiyle hizalanır
        aligned_cash = cash_returns.reindex(returns.index)
        if aligned_cash.isna().any():
            raise ValueError("cash_returns sermaye eğrisinin bütün günlerini kapsamalı ve NaN içermemelidir.")
        excess_mean = (returns - aligned_cash).mean()
    else:
        excess_mean = returns.mean() - risk_free / days_per_year(equity.index)

    return float(excess_mean / std * np.sqrt(days_per_year(equity.index)))


WIPED_OUT = 0.01  # zirvesinin bu payının altına inen sermayede günlük yüzdeler anlamını yitirir (G-1753)


def sortino(equity: pd.Series, cash_returns: pd.Series | None = None) -> float:
    """`_sortino_ratio`; zirvesinin %99'unu yitirmiş sermaye bir günde iki katını aştıysa NaN (G-1753). Neredeyse sıfırdan
    dönüşte tek günlük getiri %2.000'i bulur ve kayıp en çok %100 olduğundan oranı şişirir: toplamda %67 kaybeden
    kaldıraçlı doğalgaz testinde Sortino 3,47 çıkıyordu. Masrafla yavaş yavaş eriyen hesabın (eksi) oranı anlamlıdır, kalır."""
    ratio = _sortino_ratio(equity, cash_returns)
    if np.isfinite(ratio):
        values = equity.to_numpy(dtype=float)
        before = values[:-1]
        wiped = before < WIPED_OUT * np.fmax.accumulate(values)[:-1]
        if (wiped & (values[1:] > 2 * before)).any():
            return np.nan
    return ratio


def _sortino_ratio(equity: pd.Series, cash_returns: pd.Series | None = None) -> float:
    """Yıllıklandırılmış Sortino oranı (G-1420): Sharpe gibi, ama payda yalnızca kayıpların büyüklüğüdür.

    Sortino = (günlük fazla getirilerin ortalaması) / √(ortalama(min(fazla getiri, 0)²)) × √(yıldaki gün). Ortalama bütün
    günler üzerindendir (kazançlı gün 0 sayılır). `cash_returns` verilirse fazla getiri aynı günün nakit getirisine
    göredir. Kayıplı gün yoksa oran tanımsızdır (NaN).
    """
    fast = _clean_sortino(equity, cash_returns)
    if fast is not None:
        return fast
    excess = equity.pct_change().dropna()
    if cash_returns is not None:
        excess = excess - cash_returns.reindex(excess.index)
        if excess.isna().any():
            raise ValueError("cash_returns sermaye eğrisinin bütün günlerini kapsamalı ve NaN içermemelidir.")
    if len(excess) < 2:
        return np.nan
    downside = np.sqrt((np.minimum(excess, 0.0) ** 2).mean())
    if not downside > 1e-12:  # hep nakitte duran eğride fark sadece yuvarlama gürültüsüdür
        return np.nan
    return float(excess.mean() / downside * np.sqrt(days_per_year(equity.index)))


def _clean_sortino(equity, cash_returns) -> float | None:
    """Aynı oran, ara seri kurmadan (G-1297). Kısa yolun kuralına uymayan girdide `None`: `sortino`'nun adımları ölçer.

    Kural: eğri ondalık sayı ve en az üç gün; nakit getirisi varsa o da ondalık sayı ve eğriyle aynı (tekrarsız)
    günlerde. Boş ya da sonsuz değer, taşan oran ve nakitte boş gün ara toplamlardan anlaşılır."""
    if not (isinstance(equity, pd.Series) and equity.dtype == np.float64 and len(equity) >= 3):
        return None
    values, cash = equity.to_numpy(), None
    if cash_returns is not None:
        if not (isinstance(cash_returns, pd.Series) and cash_returns.dtype == np.float64
                and cash_returns.index.equals(equity.index) and equity.index.is_unique):
            return None  # günleri farklı: eski yol etiketle hizalar (ya da eksik günü reddeder)
        cash = cash_returns.to_numpy()
    count = len(values) - 1
    with np.errstate(all="ignore"):  # pandas'ın seri işlemleri gibi uyarı vermez
        excess = values[1:] / values[:-1] - 1
        if cash is not None:
            excess = excess - cash[1:]  # ilk günün getirisi yok: o günün nakit getirisi kullanılmaz
        total, losses = excess.sum(), (np.minimum(excess, 0.0) ** 2).sum()
    if not (np.isfinite(total) and np.isfinite(losses)):
        return None
    downside = np.sqrt(losses / count)
    if not downside > 1e-12:
        return np.nan
    return float(total / count / downside * np.sqrt(days_per_year(equity.index)))


def max_drawdown(equity: pd.Series) -> float:
    """Sermaye eğrisi üzerindeki en büyük düşüşü (Maximum Drawdown) hesaplar."""
    if len(equity) < 1:
        return 0.0
    rolling_max = equity.cummax()
    drawdown = (equity / rolling_max) - 1.0
    return float(drawdown.min())
