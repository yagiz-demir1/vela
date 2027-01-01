"""Formülle giriş ve çıkış kuralları tanımlanan strateji modülü (G-069)."""

import numpy as np
import pandas as pd

from vela.indicators import formula
from vela.indicators.external_series import refuse_smoothed, refuse_without_loader
from vela.strategies.registry import StrategyDef, register


def formula_positions(
    prices: pd.DataFrame,
    giris: str,
    cikis: str,
    yon: str = "uzun",
) -> pd.Series:
    """Formülle tanımlanan giriş ve çıkış koşullarına göre pozisyon serisi (uzun: 1/0, kısa: -1/0) üretir.

    giris doğru olduğunda pozisyon 1 (yon='kisa' ise -1), cikis doğru olduğunda 0 olur.
    Her iki koşulun aynı gün sağlandığı durumda giriş önceliklidir.
    Koşulların sağlanmadığı günlerde önceki pozisyon korunur.
    """
    if yon not in ("uzun", "kisa"):
        raise ValueError(f"Geçersiz yön: {yon!r}. 'uzun' ya da 'kisa' olmalıdır.")

    if not isinstance(giris, str) or not isinstance(cikis, str):
        raise ValueError("giris ve cikis formülleri metin (str) olmalıdır.")

    refuse_smoothed(giris)
    refuse_smoothed(cikis)
    refuse_without_loader(giris)
    refuse_without_loader(cikis)
    fn = formula.evaluate

    try:
        entry_res = fn(giris, prices)
    except Exception as exc:
        raise ValueError(f"Giriş formülü değerlendirilemedi: {exc}") from exc

    try:
        exit_res = fn(cikis, prices)
    except Exception as exc:
        raise ValueError(f"Çıkış formülü değerlendirilemedi: {exc}") from exc

    if not isinstance(entry_res, pd.Series) or not pd.api.types.is_bool_dtype(entry_res):
        raise ValueError("Giriş formülü mantıksal (boolean) bir sonuç üretmelidir.")

    if not isinstance(exit_res, pd.Series) or not pd.api.types.is_bool_dtype(exit_res):
        raise ValueError("Çıkış formülü mantıksal (boolean) bir sonuç üretmelidir.")

    entry_signal = entry_res.fillna(False).to_numpy(dtype=bool)
    exit_signal = exit_res.fillna(False).to_numpy(dtype=bool)

    target_pos = 1.0 if yon == "uzun" else -1.0
    events = np.where(entry_signal, target_pos, np.where(exit_signal, 0.0, np.nan))
    positions = pd.Series(events, index=prices.index).ffill().fillna(0.0).astype(int)
    return positions


register(
    StrategyDef(
        name="formul",
        func=formula_positions,
        param_specs={
            "giris": {"type": "str", "default": ""},
            "cikis": {"type": "str", "default": ""},
            "yon": {"type": "select", "options": ["uzun", "kisa"], "default": "uzun"},
        },
        card=None,
    )
)
