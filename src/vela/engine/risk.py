"""Risk yönetimi ve pozisyon boyutu: stratejinin pozisyonlarını backtest'ten önce dönüştürür.

Motor (`run_backtest`, `run_portfolio`) değişmez; burada sadece pozisyon serisi değişir:

- **Zarar kes** (`stop_pct` ya da `stop_atr`): işleme girilen günün kapanışından `mesafe` kadar ters yönde bir seviye.
  Günlük veride gün içi fiyatla dolum modellenemediği için kontrol kapanışla yapılır: kapanış seviyeyi geçtiyse o
  günün kapanışında çıkılır (boşluklu düşüşte kayıp mesafeden büyük olabilir). Çıkıştan sonra strateji yeni bir
  sinyal verene (önce nakde geçene ya da yön değiştirene) kadar girilmez.
- **İşlem başına risk** (`risk_pct`): boyut = risk % / zarar kes mesafesi %, en çok stratejinin pozisyonu kadar.
  Ör. risk %1, mesafe %4 → pozisyonun 0,25'i: zarar kesle çıkılırsa kayıp sermayenin yaklaşık %1'i. Boyut girişte
  belirlenir ve işlem boyunca aynı kalır (her gün yeniden boyutlamak gereksiz işlem maliyeti doğurur).
- **Oynaklık hedefi** (`vol_target_pct`, G-333): boyut = hedef yıllık oynaklık / son `vol_window` mumun yıllık
  oynaklığı (tarihsel oynaklık göstergesi, sadece o güne kadarki getiriler), en çok stratejinin pozisyonu kadar.
  Ör. hedef %15, hissenin oynaklığı %30 → pozisyonun 0,5'i. Boyut girişte belirlenir; işlem sürerken yeni boyut
  eskisinden en az `VOL_BAND` (10 puan) farklıysa güncellenir (her küçük değişimde işlem maliyeti doğmasın).
  Oynaklık bilinmeden (ısınma) girilmez. İşlem başına riskle birlikte seçilirse küçük olan boyut kullanılır.
- **Azami düşüş sınırı** (`max_drawdown_pct`): sermaye zirvesinden bu kadar düştüğü günün kapanışında bütün
  pozisyonlar kapanır ve test sonuna kadar işlem yapılmaz ("hesabı durdur").
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from vela.indicators.atr import atr
from vela.indicators.extra import hist_vol

VOL_BAND = 0.10  # oynaklık hedefinde boyut bu kadar (pozisyonun 10 puanı) değişmeden güncellenmez


@dataclass(frozen=True)
class RiskRules:
    """Risk kuralları; hepsi boşsa (None) stratejinin pozisyonları aynen kullanılır."""
    risk_pct: float | None = None  # işlem başına riske edilen sermaye yüzdesi
    stop_pct: float | None = None  # zarar kes: girişten yüzde mesafe
    stop_atr: float | None = None  # zarar kes: girişteki ATR'nin katı
    atr_window: int = 14
    max_drawdown_pct: float | None = None  # sermaye zirveden bu kadar düşerse işlem durur
    vol_target_pct: float | None = None  # oynaklık hedefi: yıllık %, boyut = hedef / gerçekleşen oynaklık
    vol_window: int = 20  # gerçekleşen oynaklığın mum sayısı

    def __post_init__(self):
        if self.stop_pct is not None and self.stop_atr is not None:
            raise ValueError("Zarar kes için yüzde ya da ATR katından sadece biri seçilebilir.")
        if self.risk_pct is not None and self.stop_pct is None and self.stop_atr is None:
            raise ValueError("İşlem başına risk için zarar kes mesafesi (yüzde ya da ATR katı) gerekir.")
        for name, value, high in (("risk_pct", self.risk_pct, 100), ("stop_pct", self.stop_pct, 99),
                                  ("stop_atr", self.stop_atr, 50), ("max_drawdown_pct", self.max_drawdown_pct, 99),
                                  ("vol_target_pct", self.vol_target_pct, 200)):
            if value is not None and not 0 < value <= high:
                raise ValueError(f"{name} 0'dan büyük, en çok {high} olmalı.")
        if self.atr_window < 1:
            raise ValueError("atr_window 1'den küçük olamaz.")
        if not 2 <= self.vol_window <= 250:
            raise ValueError("vol_window 2 ile 250 arasında olmalı.")

    @property
    def active(self) -> bool:
        return any(value is not None for value in (self.risk_pct, self.stop_pct, self.stop_atr, self.max_drawdown_pct,
                                                   self.vol_target_pct))


def stop_distance(prices: pd.DataFrame, rules: RiskRules) -> pd.Series | None:
    """Her gün için zarar kes mesafesi (fiyatın oranı); zarar kes yoksa None. ATR ısınırken NaN."""
    if rules.stop_pct is not None:
        return pd.Series(rules.stop_pct / 100.0, index=prices.index)
    if rules.stop_atr is not None:
        values = atr(prices["high"].astype(float), prices["low"].astype(float), prices["close"].astype(float),
                     rules.atr_window)
        return rules.stop_atr * values / prices["close"].astype(float)
    return None


def apply_trade_rules(close: pd.Series, positions: pd.Series, distance: pd.Series | None,
                      risk_pct: float | None) -> tuple[pd.Series, dict]:
    """Zarar kes ve işlem başına risk boyutunu uygular: (yeni pozisyonlar, bilgi).

    Bilgi: `trades` (girilen işlem sayısı), `stops` (zarar kesle kapanan), `avg_size` (girişteki ortalama boyut
    çarpanı; işlem yoksa None).
    """
    if distance is None:
        return positions.copy(), {"trades": None, "stops": 0, "avg_size": None}
    close_v = close.to_numpy(dtype=float)
    raw_v = positions.to_numpy(dtype=float)
    dist_v = distance.reindex(close.index).to_numpy(dtype=float)
    out = np.zeros(len(raw_v))
    in_trade, trade_sign, stop_level, scale = False, 0.0, 0.0, 1.0
    stopped_sign = 0.0  # zarar kesle çıkılan yön: aynı yönde yeni sinyale kadar girilmez
    trades, stops, sizes = 0, 0, []
    entry_at, stop_at = [], []  # sıra numaraları: düşüş sınırı işlemi durdurursa sayım o güne kadar yapılır (G-1097)
    for i, raw in enumerate(raw_v):
        sign = float(np.sign(raw))
        if sign == 0:
            in_trade, stopped_sign = False, 0.0
            continue
        if sign == stopped_sign:
            continue
        stopped_sign = 0.0
        if in_trade and sign == trade_sign:
            # Süren işlem: kapanış zarar kes seviyesini geçtiyse bu kapanışta çık.
            if (sign > 0 and close_v[i] <= stop_level) or (sign < 0 and close_v[i] >= stop_level):
                in_trade, stopped_sign = False, sign
                stops += 1
                stop_at.append(i)
                continue
            out[i] = raw * scale
            continue
        d = dist_v[i]
        if not np.isfinite(d) or d <= 0:  # mesafe bilinmiyor (ATR ısınıyor): girilmez
            in_trade = False
            continue
        in_trade, trade_sign = True, sign
        stop_level = close_v[i] * (1.0 - sign * d)
        scale = min(1.0, risk_pct / 100.0 / d) if risk_pct is not None else 1.0
        trades += 1
        entry_at.append(i)
        sizes.append(scale)
        out[i] = raw * scale
    info = {"trades": trades, "stops": stops, "avg_size": float(np.mean(sizes)) if sizes else None,
            "entry_days": list(positions.index[entry_at]), "stop_days": list(positions.index[stop_at]), "entry_sizes": sizes}
    return pd.Series(out, index=positions.index, name=positions.name), info


def vol_scale(close: pd.Series, target_pct: float, window: int = 20) -> pd.Series:
    """Her gün için oynaklık hedefi boyutu: min(1, hedef % / yıllık tarihsel oynaklık %). Isınırken NaN.

    Oynaklık `hist_vol` ile (log getirilerin standart sapması, yıldaki mum sayısı mum aralığından); gün t'nin değeri
    sadece t'ye kadarki kapanışlardan hesaplanır, pozisyon t kapanışında alınır (geleceğe bakmaz).
    """
    realised = hist_vol(close.astype(float), window)
    scale = (target_pct / realised).clip(upper=1.0)
    return scale.where(realised > 0, 1.0).where(realised.notna())


def apply_vol_target(positions: pd.Series, scale: pd.Series, band: float = VOL_BAND) -> tuple[pd.Series, dict]:
    """Oynaklık hedefi boyutunu uygular: (yeni pozisyonlar, bilgi).

    Boyut işleme girişte `scale`'den alınır; işlem sürerken o günün boyutu tutulandan en az `band` farklıysa
    güncellenir. Giriş günü boyut bilinmiyorsa (NaN) girilmez, sonraki gün yeniden denenir. Yön değişimi yeni işlemdir.
    Bilgi: `trades` (girilen işlem), `rebalances` (işlem içindeki boyut güncellemesi).
    """
    raw_v = positions.to_numpy(dtype=float)
    scale_v = scale.reindex(positions.index).to_numpy(dtype=float)
    out = np.zeros(len(raw_v))
    held, trade_sign = None, 0.0
    trades = rebalances = 0
    for i, raw in enumerate(raw_v):
        sign = float(np.sign(raw))
        if sign == 0:
            held = None
            continue
        s = scale_v[i]
        if held is None or sign != trade_sign:
            if not np.isfinite(s):
                held = None
                continue
            held, trade_sign = float(s), sign
            trades += 1
        elif np.isfinite(s) and abs(s - held) >= band - 1e-12:
            held = float(s)
            rebalances += 1
        out[i] = raw * held
    return pd.Series(out, index=positions.index, name=positions.name), {"trades": trades, "rebalances": rebalances}


def combine_sizes(trade_positions: pd.Series, vol_positions: pd.Series) -> pd.Series:
    """İki boyut kuralının küçüğü: yön ve sıfır (zarar kesle çıkış, ısınma) korunur."""
    a = trade_positions.to_numpy(dtype=float)
    b = vol_positions.reindex(trade_positions.index).to_numpy(dtype=float)
    out = np.where((a == 0) | (b == 0), 0.0, np.sign(a) * np.minimum(np.abs(a), np.abs(b)))
    return pd.Series(out, index=trade_positions.index, name=trade_positions.name)


def halt_on_drawdown(positions: pd.Series | pd.DataFrame, equity: pd.Series,
                     max_drawdown_pct: float | None) -> tuple[pd.Series | pd.DataFrame, pd.Timestamp | None]:
    """Sermaye zirveden `max_drawdown_pct` kadar düştüğü günden itibaren pozisyonları sıfırlar: (pozisyonlar, gün).

    Sınır aşılmadıysa pozisyonlar aynen ve gün None döner. O günden önceki sermaye değişmez; çıkış o günün
    kapanışındadır (maliyeti yeniden çalıştırılan backtest hesaplar).
    """
    if max_drawdown_pct is None or equity.empty:
        return positions, None
    drawdown = equity / equity.cummax() - 1.0
    breach = drawdown[drawdown <= -max_drawdown_pct / 100.0]
    if breach.empty:
        return positions, None
    day = breach.index[0]
    halted = positions.copy()
    halted.loc[halted.index >= day] = 0.0
    return halted, day
