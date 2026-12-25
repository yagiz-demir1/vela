"""Risk ayarları (strateji testi ve toplu test): istekteki `risk` alanı ve motorun risk kurallarına bağlantı.

Hesap `vela.engine.risk` içinde; burada istek modeli, pozisyonlara uygulama ve ekranda gösterilecek özet var.
Varsayılan (hepsi boş) eski davranıştır: stratejinin pozisyonları aynen kullanılır.
"""

from typing import Callable, Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

import numpy as np

from vela.engine.orders import Orders, prepared_orders
from vela.engine.risk import (RiskRules, apply_trade_rules, apply_vol_target, combine_sizes, halt_on_drawdown,
                             stop_distance, vol_scale)


class RiskSettings(BaseModel):
    """İstekle gelen risk kuralları; verilmeyen alan kapalıdır."""
    model_config = ConfigDict(extra="forbid")

    risk_pct: float | None = Field(default=None, gt=0, le=100)  # işlem başına riske edilen sermaye %
    stop_pct: float | None = Field(default=None, gt=0, le=99)  # zarar kes: girişten yüzde mesafe
    stop_atr: float | None = Field(default=None, gt=0, le=50)  # zarar kes: ATR (14) katı
    max_drawdown_pct: float | None = Field(default=None, gt=0, le=99)  # bu düşüşte işlem durur
    vol_target_pct: float | None = Field(default=None, gt=0, le=200)  # oynaklık hedefi (yıllık %), G-333
    vol_window: int | None = Field(default=None, ge=2, le=250)  # oynaklık penceresi; boşsa 20 mum
    # G-1412: gün içinde gerçekleşen emirler (`vela.engine.orders`); biri seçilince zarar kes de gün içinde çalışır.
    stop_fill: Literal["close", "intraday"] | None = None  # zarar kes: boşsa günlük kapanışta (eski davranış)
    take_pct: float | None = Field(default=None, ge=0.1, le=1000)  # kâr al: girişten yüzde
    trail_pct: float | None = Field(default=None, ge=0.1, le=99)  # takip eden stop: en iyi fiyattan yüzde
    limit_pct: float | None = Field(default=None, ge=0.1, le=50)  # limitli giriş: sinyal kapanışından yüzde
    limit_days: int | None = Field(default=None, ge=1, le=60)  # limitli emir kaç işlem günü bekler; boşsa 5

    @model_validator(mode="after")
    def _check(self):
        self.rules()  # tutarsız seçim (ör. zarar kessiz risk) 422 olarak döner
        if self.stop_fill == "intraday" and self.stop_pct is None and self.stop_atr is None:
            raise ValueError("Gün içi zarar kes için mesafe (yüzde ya da ATR katı) gerekir.")
        if self.limit_days is not None and self.limit_pct is None:
            raise ValueError("Limitli emrin süresi için limit yüzdesi gerekir.")
        return self

    @property
    def intraday(self) -> bool:
        """Gün içinde gerçekleşen emir seçili mi?"""
        return self.stop_fill == "intraday" or any(v is not None for v in (self.take_pct, self.trail_pct, self.limit_pct))

    @property
    def has_exits(self) -> bool:
        """Zarar kes, kâr al, takip eden stop ya da limit seçili mi (koddaki `emir(...)` ile çakışır)?"""
        return self.intraday or self.stop_pct is not None or self.stop_atr is not None

    def orders(self, frame: pd.DataFrame, at_open: bool = False) -> Orders:
        """Seçilen emirler; `frame`: sembolün kesilmemiş yerel mumları (ATR ısınsın). `at_open`: karar o günün açılışında
        verilir; ATR o günü henüz bilmez, dünkü değer kullanılır."""
        stop = stop_distance(frame, self.rules())
        if at_open and self.stop_atr is not None:
            stop = stop.shift(1)
        return prepared_orders(Orders(None if stop is None else (100 * stop).clip(upper=99.0), self.take_pct, self.trail_pct,
                                      self.limit_pct, self.limit_days or 5), frame.index, check_units=False)

    def rules(self) -> RiskRules:
        return RiskRules(risk_pct=self.risk_pct, stop_pct=self.stop_pct, stop_atr=self.stop_atr,
                         max_drawdown_pct=self.max_drawdown_pct, vol_target_pct=self.vol_target_pct,
                         vol_window=self.vol_window or 20)

    @property
    def active(self) -> bool:
        return self.rules().active or self.intraday


def sized_positions(frame: pd.DataFrame, positions: pd.Series, settings: RiskSettings) -> tuple[pd.Series, dict]:
    """Zarar kes ve boyutu uygular. `frame`: stratejinin gördüğü yerel mumlar (ATR ve oynaklık ısınması için daha
    uzun olabilir). Oynaklık hedefi seçiliyse `avg_size` pozisyondaki günlerin ortalama boyut çarpanıdır."""
    rules = settings.rules()
    distance = stop_distance(frame, rules)
    if distance is None:
        sized, info = positions, {"trades": None, "stops": 0, "avg_size": None}
    else:
        close = frame["close"].astype(float).reindex(positions.index)
        sized, info = apply_trade_rules(close, positions, distance.reindex(positions.index), rules.risk_pct)
    if rules.vol_target_pct is None:
        return sized, info
    scale = vol_scale(frame["close"], rules.vol_target_pct, rules.vol_window)
    vol_positions, vol_info = apply_vol_target(positions, scale.reindex(positions.index))
    sized = vol_positions if distance is None else combine_sizes(sized, vol_positions)
    raw_v, out_v = positions.to_numpy(dtype=float), sized.to_numpy(dtype=float)
    held = out_v != 0
    info = {**info, "rebalances": vol_info["rebalances"],
            "avg_size": float(np.mean(np.abs(out_v[held] / raw_v[held]))) if held.any() else None}
    if distance is None:
        info["trades"] = vol_info["trades"]
    return sized, info


def limit_drawdown(positions, run: Callable, settings: RiskSettings):
    """Azami düşüş sınırı: `run(pozisyonlar) → sermaye`. Döner: (pozisyonlar, sermaye, durma günü ya da None)."""
    equity = run(positions)
    limited, day = halt_on_drawdown(positions, equity, settings.max_drawdown_pct)
    if day is None:
        return positions, equity, None
    return limited, run(limited), day


def risk_summary(settings: RiskSettings, info: dict | None, halted: pd.Timestamp | None,
                 without: dict | None = None) -> dict | None:
    """Yanıttaki `risk` alanı; kural yoksa None. `without`: kurallar olmadan aynı testin metrikleri."""
    if not settings.active:
        return None
    info = info or {}
    trades, stops, avg_size = info.get("trades"), info.get("stops", 0), info.get("avg_size")
    if halted is not None and "entry_days" in info:  # G-1097: durma gününden sonraki işlemler yapılmadı, sayılmaz
        done = [size for day, size in zip(info["entry_days"], info["entry_sizes"]) if day < halted]
        trades, stops = len(done), sum(day < halted for day in info["stop_days"])
        if "rebalances" not in info:  # oynaklık hedefinde ortalama boyut günlerden hesaplanır, girişlerden değil
            avg_size = float(np.mean(done)) if done else None
    return {
        "settings": settings.model_dump(),
        "trades": trades,
        "stops": stops,
        "avg_size": avg_size,
        "rebalances": info.get("rebalances"),
        "halted": halted.date().isoformat() if halted is not None else None,
        "without": without,
    }


def risk_notes(settings: RiskSettings, info: dict | None, halted: pd.Timestamp | None) -> list[str]:
    """Sonucun altında görünen kısa açıklamalar."""
    notes = []
    if not settings.intraday and (settings.stop_pct is not None or settings.stop_atr is not None):
        notes.append("Zarar kes günlük kapanışla kontrol edilir; boşluklu düşüşte kayıp seçilen mesafeden büyük olabilir.")
    if settings.vol_target_pct is not None:
        notes.append(f"Oynaklık hedefi %{settings.vol_target_pct:g}: boyut = hedef / son {settings.vol_window or 20} "
                     "mumun yıllık oynaklığı (en çok tam pozisyon). Oynaklık geçmiş fiyatlardan hesaplanır; "
                     "gelecekteki oynaklık farklı olabilir. Boyut 10 puandan az değişirse güncellenmez.")
    if halted is not None:
        notes.append(f"Azami düşüş sınırı (%{settings.max_drawdown_pct:g}) {halted.date().isoformat()} tarihinde "
                     "aşıldı; o günden sonra işlem yapılmadı.")
    return notes


def stored_assumptions(assumptions: BaseModel, settings: RiskSettings) -> dict:
    """Geçmişe yazılan varsayımlar: risk kuralı varsa `risk` anahtarıyla (geçmişte hangi kuralla test edildiği)."""
    stored = assumptions.model_dump()
    if settings.active:
        stored["risk"] = settings.model_dump(exclude_none=True)
    return stored
