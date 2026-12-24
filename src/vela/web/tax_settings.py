"""Vergi ve yıllık fon gideri (G-1100): istekteki `tax` alanı ve sonucun yanına yazılan "sonrası" getirisi.

Hesap `vela.engine.tax` içinde. Varsayılan (oranlar 0) kapalıdır: yanıt eskisiyle aynıdır. Açıkken de ana sonuç
(metrikler, grafik, şans testi, geçmiş karşılaştırması) değişmez; vergi ve gider sonrası getiri ayrıca yazılır.
"""

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from vela.engine.tax import net_of_tax
from vela.metrics import annual_return, finite_or_none


class TaxSettings(BaseModel):
    """İstekle gelen oranlar (yüzde); verilmeyen 0'dır."""
    model_config = ConfigDict(extra="forbid")

    tax_pct: float = Field(default=0.0, ge=0, le=60)  # gerçekleşen kazancın vergisi (Almanya: 26,375)
    exempt_pct: float = Field(default=0.0, ge=0, le=100)  # kazancın vergiden muaf payı (Almanya, hisse fonu: 30)
    fund_cost_pct: float = Field(default=0.0, ge=0, le=5)  # yıllık fon gideri; alım pozisyonu kadar düşülür

    @property
    def active(self) -> bool:
        return self.tax_pct > 0 or self.fund_cost_pct > 0


def _net(equity: pd.Series, positions: pd.Series, settings: TaxSettings, opens: bool, days: pd.Index) -> dict:
    net = net_of_tax(equity, positions, tax_rate=settings.tax_pct / 100, taxable_share=1 - settings.exempt_pct / 100,
                     fund_rate=settings.fund_cost_pct / 100, opens=opens)
    start = float(equity.iloc[0])  # ana sonuç gibi ilk günün sermayesine göre
    closing = pd.Series(start, index=days)  # yıllık getiri ana sonuçla aynı günlerle ölçülür (yıl 252 ya da 365: G-1470)
    closing.iloc[-1] = net["final"]
    return {"total_return": net["final"] / start - 1, "annual_return": annual_return(closing), "tax": net["tax"] / start}


def after_costs(settings: TaxSettings, equity: pd.Series, positions: pd.Series, benchmark: pd.Series,
                benchmark_invested: bool, opens: bool = False) -> dict | None:
    """Yanıttaki `after_costs`; kapalıysa None. `equity` ve `positions`: stratejinin eğrisi ve her noktadan sonra taşınan
    pozisyon (günlük, ya da açılışla işlem yapan stratejide yarım günlük adımlar: her satış ayrı görülsün). `opens`:
    pozisyon günün açılışında değişti (`net_of_tax`). Karşılaştırma `benchmark_invested` ise hep tam alımdır (al-tut,
    endeks), değilse nakittir (mevduat: faiz tam vergilenir)."""
    if not settings.active:
        return None
    own = _net(equity, positions, settings, opens, benchmark.index)
    held = pd.Series(1.0 if benchmark_invested else 0.0, index=benchmark.index)
    other = _net(benchmark, held, settings, False, benchmark.index)
    return {"settings": settings.model_dump(), **{key: finite_or_none(value) for key, value in own.items()},
            "benchmark_total_return": finite_or_none(other["total_return"]),
            "benchmark_annual_return": finite_or_none(other["annual_return"])}


def _pct(value: float, digits: int = 1) -> str:
    """Türkçe yazımla yüzde: en çok `digits` ondalık, sondaki sıfırlar yazılmaz ("26,375", "30", "5,1")."""
    return (f"{value:.{digits}f}".rstrip("0").rstrip(".") or "0").replace(".", ",")


def tax_note(result: dict, before: float, benchmark_before: float) -> str:
    """Sonucun altındaki açıklama. `before`: ana sonucun yıllık getirisi (vergisiz)."""
    settings = result["settings"]
    return (f"Vergi ve fon gideri sonrası (vergi %{_pct(settings['tax_pct'], 3)}, muaf pay %{_pct(settings['exempt_pct'], 3)}, "
            f"fon gideri yılda %{_pct(settings['fund_cost_pct'], 3)}): strateji yılda %{_pct(100 * result['annual_return'])} "
            f"(öncesi %{_pct(100 * before)}), karşılaştırma yılda %{_pct(100 * result['benchmark_annual_return'])} "
            f"(öncesi %{_pct(100 * benchmark_before)}). Dönem sonunda her şey satılmış sayıldı; ödenen vergi başlangıç "
            f"sermayesinin %{_pct(100 * result['tax'])} kadarı. Ana sonuç, grafik ve şans testi vergisiz ve gidersizdir.")
