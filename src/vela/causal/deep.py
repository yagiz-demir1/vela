"""Derin arama (G-372, Yağız 11.12): bir nedenden başlayıp 5 adıma kadar, hem en güçlü ilişkileri hem nadir ve büyük
hareketleri arar (Yağız'ın seçimi: ikisi birden).

Üç geçiş (`PASSES`), hepsi `search.search(conditional=True)` ile, "derin" ailesinde:
1. **her hareket**: neden kendi son bir yılının en uç %10'u; adımlar yön hareketi.
2. **büyük hareket**: aynı neden; adımlar serinin kendi en uç %10'luk hareketi (`tail`).
3. **nadir neden**: neden en uç %5; adımlar büyük hareket. (%2'lik neden 18 yılda ~35 olay verir, tek adım taşımaz.)

Aşırı uyum riski bilerek görünür tutulur: sonuç taranan aday sayısını, finalist sayısını ve hüküm dağılımını verir;
gerçek veride 6 nedende 244 bin adaydan 60 finalist, 2 destekleniyor çıktı (G-370). Zincirler "aday"dır: ileri teste
eklenip gerçek zamanlı izlenmeden karar için kullanılmamalı.

Oynaklık etiketi (`tail_kinds`): bir sarsıntıdan sonra büyük hareketler iki yönde de sıklaşır (oynaklık kümelenmesi).
Bu gerçek bir kuyruk riski bilgisidir ama yön bilgisi değildir. Büyük hareket adımında, yolda kalan olaylar arasında
aynı büyüklükte **karşı yön** hareketi de sayılır: yazılan yön anlamlı biçimde daha sıksa "yön", değilse "oynaklık".
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable

import pandas as pd

from vela.causal import chain, propose, search, sectors, step, trials

FAMILY = SOURCE = "derin"
LAGS = [(1, 1), (1, 3), (1, 5), (1, 10)]
DEPTH, BEAM, KEEP = 5, 3, 5
TAIL = 0.1
PASSES = (("her hareket", 0.1, None), ("büyük hareket", 0.1, TAIL), ("nadir neden", 0.05, TAIL))
MIN_BIG = 10  # iki yöndeki büyük hareket toplamı bundan azsa etiket "yetersiz"
ORDER = {"destekleniyor": 0, "belirsiz": 1, "desteklenmiyor": 2, "ters": 3}
NOTE = ("{screened} aday tarandı, {finalists} zincir doğrulamaya çıktı, {supported} tanesi destekleniyor. Geniş arama "
        "şansla anlamlı görünen çok sayıda zincir üretir; bu yüzden sonuç iki düzeltmeden geçti (bulma döneminde bütün "
        "adaylar, doğrulama döneminde bütün finalistler ve her adım tek tek). Desteklenen zincir de adaydır: ileri teste "
        "ekleyip gerçek zamanlı izlemeden karar için kullanma. Öngörü gücü nedensellik değildir.")


def tail_kinds(panel: pd.DataFrame, spec: dict, period=None) -> list[str | None]:
    """Her adım için: büyük hareket değilse None; yoksa "yön", "oynaklık" ya da "yetersiz" (modül açıklaması)."""
    steps = chain.timed(spec["cause"]["column"], spec["steps"])
    outcomes = [step.outcome(panel, item["column"], **chain._step_args(item)) for item in steps]
    frame, chosen, _ = chain._path_frame(chain.within(chain._cause_event(panel, spec["cause"]), period), outcomes, steps)
    values = frame.iloc[:, 1:].to_numpy()[chosen] > 0.5
    kinds: list[str | None] = []
    offset = 0
    for index, item in enumerate(steps):
        args = chain._step_args(item)
        if args["tail"] is None:
            kinds.append(None)
        else:
            on_path = values[:, :index].all(axis=1)
            mirror = step.outcome(panel, item["column"], **{**args, "direction": "down" if args["direction"] == "up" else "up"})
            opposite = mirror.shift(-offset).reindex(frame.index).to_numpy()[chosen] > 0.5
            same, other = int((values[:, index] & on_path).sum()), int((opposite & on_path).sum())
            if same + other < MIN_BIG:
                kinds.append("yetersiz")
            else:
                kinds.append("yön" if same > other and step.binomial_p(same, same + other, 0.5) < trials.ALPHA
                             else "oynaklık")
        offset += args["lag"][1]
    return kinds


def _extreme(item: dict) -> dict:
    found, held = item["discovery"]["direct"], item["confirmation"]["direct"]
    base = held["base_rate"]
    ratio = held["p_chain"] / base if held["n"] and base and held["p_chain"] is not None else None
    return {"p_discovery": found["p_chain"], "base_discovery": found["base_rate"], "n_discovery": found["n"],
            "p_confirmation": held["p_chain"], "base_confirmation": base, "n_confirmation": held["n"], "ratio": ratio}


def run(panel: pd.DataFrame, cause: dict, symbols: pd.DataFrame | None, register: trials.Register, *,
        lags=None, depth: int = DEPTH, keep: int = KEEP, market_by_exchange: dict[str, str] | None = None,
        progress: Callable[[dict], None] | None = None) -> dict:
    """Üç geçişli derin arama. `progress({"pass", "passes", "name", "screened"})` her genişletmeden sonra çağrılır."""
    started = time.monotonic()
    if symbols is not None and not sectors.sector_columns(panel):
        panel = sectors.add_sector_series(panel, symbols)
    cause = propose.normalize_cause(cause, set(panel.columns))
    if cause["column"].startswith("olay:"):
        passes = [p for p in PASSES if p[0] != "nadir neden"]  # takvim olayında dilim yok: üçüncü geçiş aynı olurdu
    else:
        passes = list(PASSES)
    lags = [tuple(lag) for lag in (lags or LAGS)]
    split = trials.split_date(register.path.parent)  # G-740: bir kez okunur; iş sürerken ayar değişse de geçişler aynı
    chains, summary, total = [], [], 0
    for number, (name, quantile, tail) in enumerate(passes, 1):
        items = search.pool(panel, symbols, lags=lags, tails=(tail,), market_by_exchange=market_by_exchange)

        def report(count: int, number=number, name=name, before=total) -> None:
            if progress is not None:
                progress({"pass": number, "passes": len(passes), "name": name, "screened": before + count})

        result = search.search(panel, {**cause, "quantile": quantile}, None, register=register, depth=depth, beam=BEAM,
                               split=split,
                               keep=keep, lags=lags, candidates=items, family=FAMILY, source=SOURCE, conditional=True,
                               label=f"derin arama: {name}", progress=report)
        total += result["screened"]
        report(result["screened"], before=total - result["screened"])
        summary.append({"name": name, "quantile": quantile, "tail": tail, "screened": result["screened"],
                        "chains": len(result["chains"])})
        for item in result["chains"]:
            item.update({"pass": name, "extreme": _extreme(item), "tail_kinds": tail_kinds(panel, item["spec"])})
            chains.append(item)
    chains.sort(key=lambda c: (ORDER.get(c["verdict"], 9), -(c["extreme"]["ratio"] or 0.0)))
    counts = Counter(item["verdict"] for item in chains)
    return trials._clean({
        "cause": cause, "chains": chains, "passes": summary, "screened": total, "counts": dict(counts),
        "family": trials.family_size(register, FAMILY), "seconds": round(time.monotonic() - started, 1),
        "note": NOTE.format(screened=total, finalists=len(chains), supported=counts.get("destekleniyor", 0)),
    })
