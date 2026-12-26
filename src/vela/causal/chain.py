"""Nedensellik zinciri: X → Y₁ → Y₂ → … (2–5 adım), üç okumayla (G-141).

Zincir tarifi (`spec`, JSON'a uygun):
    {"cause": {"column": "close:BZ=F", "direction": "down", "quantile": 0.1, "window": 252, "kind": "return"},
     "steps": [{"column": "close:USDTRY=X", "direction": "down", "lag": [1, 1], "market": null, "threshold": 0.0},
               {"column": "close:THYAO.IS", "direction": "up", "lag": [1, 3], "market": "XU100.IS"}]}
`cause` `step.event`'in olayıdır (getirinin uç dilimi ya da `olay:` bayrağı). Her adım bir hareket: düğümün `lag=(a, b)`
penceresindeki getirisi (dış seride farkı) `direction` yönünde mi; adımda `"tail": 0.1` varsa sadece **büyük** hareket
sayılır (kendi geçmişinin en uç %10'u, `step.outcome`; G-370). Kapanışlar düzeltilmiş olduğu için düzey kuralı yok.

Pencere, olaydan (ara adımda önceki düğümün hareketinden) sonraki **ilk kapanıştan** sayılır (G-1597, `clock`): S&P 500 →
Nikkei'de `[1, 1]`, Tokyo'nun haberi fiyatladığı kapanıştan bir sonrakine hareket. İlk kapanışa kadarki hareket ayrıca
`reaction` olarak döner (adım başına); o bir tepkidir, öngörü okumalarına girmez.

Üç okuma, çünkü tek sayı yanıltır:
1. `steps` (adım adım): her adım kendi başına ölçülür. 2. adımdan itibaren olay, bir önceki düğümün **koşulsuz**
   hareketidir (`move_event`: önceki adımın sonucu, pencere bittiği güne taşınmış; o gün bilinen veriyle). Böylece
   "B düştükten sonra C ne yaptı" sorusu, A'dan bağımsız, bütün günlerde cevaplanır (n büyük).
2. `markov` (çarpım): adım olasılıklarının çarpımı. "Her adım sadece bir öncekine bağlı" varsayımı; A'nın C'ye B'den
   geçmeyen bir yolu varsa yanılır.
3. `direct` (doğrudan gözlenen yol): A olduktan sonra B gerçekten beklenen yönde gittiğinde C'nin olasılığı
   (`p_last`) ve bütün yolun A'dan sonra gerçekleşme olasılığı (`p_chain`). `survivors`: her aşamada yolda kalan
   olay sayısı. n hızla düşer; `yetersiz` ayrı işaretlenir.

`suspicious`: doğrudan okumanın %95 aralığı ile çarpımın kaba aralığı (adım aralıklarının çarpımı) hiç örtüşmüyorsa
(ya da bir okuma yetersizse) zincir şüphelidir: ya ara düğüm gerçek aracı değil ya da örnek az. Öngörü gücü nedensellik değildir (`note`).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.causal import clock, step

MIN_STEPS, MAX_STEPS = 2, 5
NOTE = ("Öngörü gücü nedensellik değildir: ortak bir üçüncü neden (ör. küresel risk iştahı) aynı sırayı üretebilir. "
        "p-değerleri henüz çoklu deneme düzeltmesinden geçmedi.")


def _step_args(item: dict) -> dict:
    lag = tuple(int(v) for v in (item.get("lag") or (1, 1)))
    if len(lag) != 2:
        raise ValueError(f"Adım {item.get('column')!r}: gecikme [a, b] biçiminde iki sayı olmalı")
    tail = item.get("tail")
    return {"lag": lag, "direction": item.get("direction", "up"), "threshold": float(item.get("threshold", 0.0)),
            "market": item.get("market") or None, "tail": float(tail) if tail else None}


def timed(cause: str, steps: list[dict]) -> list[dict]:
    """Adımların kopyası; `lag` tablodaki satır gecikmesi (`clock`), `timing` önceki düğümle saat sırası."""
    out, previous = [], cause
    for item in steps:
        out.append(timed_step(previous, item))
        previous = item["column"]
    return out


def timed_step(previous: str, item: dict) -> dict:
    order = clock.timing(previous, item["column"])
    return {**item, "lag": clock.shifted(_step_args(item)["lag"], order.wait), "timing": order}


def move_event(panel: pd.DataFrame, column: str, *, direction: str = "up", lag: tuple[int, int] = (1, 1),
               threshold: float = 0.0, market: str | None = None, tail: float | None = None) -> pd.Series:
    """Düğümün koşulsuz hareketi, pencerenin bittiği güne yazılmış: D gününde "D−b+a−1 → D arası `direction` yönde" mi.
    Saat sırası (`clock`) burada fark etmez: pencerenin uzunluğu aynıdır, bittiği gün D'dir.

    `step.outcome` D'ye D'den sonraki pencereyi yazar (ileriye bakar, sonuç ölçmek için doğru); burada aynı seri b gün
    ileri kaydırılır ki D'de sadece D'ye kadar bilinen veri kullanılsın (bir sonraki adımın olayı olacak).
    """
    out = step.outcome(panel, column, lag=lag, direction=direction, threshold=threshold, market=market, tail=tail)
    return out.shift(lag[1]).rename(column)


def _cause_event(panel: pd.DataFrame, cause: dict) -> pd.Series:
    """Nedenin olay günleri. G-480: jeopolitik risk endeksinde (GPR) tablonun D günü ertesi günün gazetesidir
    (`data.gpr.on_event_days`); değer ancak gazete çıkınca bilinir. Zincirde neden "o gün bilinen değer" olmalı:
    olay bir iş günü sonraya kaydırılır, sonuç gazete gününün kapanışından ölçülür."""
    event = step.event(panel, cause["column"], direction=cause.get("direction", "down"),
                       quantile=float(cause.get("quantile", 0.1)), window=int(cause.get("window", 252)),
                       kind=cause.get("kind", "return"))
    return event.shift(1) if cause["column"].startswith("jeopolitik:") else event


def within(series: pd.Series, period: tuple[str | None, str | None] | None) -> pd.Series:
    """Olay serisini döneme kırpar: dönem dışındaki günler NaN olur (veri kesilmez, eşik penceresi bozulmaz)."""
    if not period:
        return series
    start, end = period
    mask = pd.Series(True, index=series.index)
    if start:
        mask &= series.index >= pd.Timestamp(start)
    if end:
        mask &= series.index <= pd.Timestamp(end)
    return series.where(mask)


def _path_frame(cause_event: pd.Series, outcomes: list[pd.Series], steps: list[dict]):
    """Doğrudan yol tablosu: `e` (X olayı) ve `y{i}` (D'ye hizalanmış i. adım sonucu), ölçülemeyen günler düşmüş;
    seyreltilmiş olay satırları (`chosen`, tablo içi sıra) ve yolun süresi (`span`)."""
    aligned, offset = [], 0
    for out, item in zip(outcomes, steps):
        aligned.append(out.shift(-offset))
        offset += _step_args(item)["lag"][1]
    frame = pd.concat([cause_event.rename("e"), *(a.rename(f"y{i}") for i, a in enumerate(aligned))], axis=1).dropna()
    chosen = step._spaced(np.flatnonzero(frame["e"].to_numpy() > 0.5), offset)
    return frame, chosen, offset


def path_cases(panel: pd.DataFrame, spec: dict, *, period: tuple[str | None, str | None] | None = None) -> list[dict]:
    """`direct` okumasının olayları tek tek (G-156): her X olayı için yol tuttu mu, tutmadıysa ilk hangi adımda koptu.

    {date, held, broken (ilk tutmayan adımın sırası ya da None), windows: [{start, end}] (her adımın sonuç günleri:
    D+offset+a … D+offset+b, tablo günleriyle)}. Olay kümesi `run_chain`'in hunisiyle aynıdır."""
    steps = list(spec.get("steps") or [])
    if not MIN_STEPS <= len(steps) <= MAX_STEPS:
        raise ValueError(f"Zincir {MIN_STEPS}–{MAX_STEPS} adım olmalı; {len(steps)} verildi")
    steps = timed(spec["cause"]["column"], steps)
    outcomes = [step.outcome(panel, item["column"], **_step_args(item)) for item in steps]
    frame, chosen, _ = _path_frame(within(_cause_event(panel, spec["cause"]), period), outcomes, steps)
    index = panel.index
    values = frame.iloc[:, 1:].to_numpy() > 0.5
    cases = []
    for row in chosen:
        day = frame.index[row]
        position = index.get_loc(day)
        windows, offset = [], 0
        for item in steps:
            a, b = _step_args(item)["lag"]
            windows.append({"start": index[min(position + offset + a, len(index) - 1)],
                            "end": index[min(position + offset + b, len(index) - 1)]})
            offset += b
        misses = np.flatnonzero(~values[row])
        cases.append({"date": day, "held": not len(misses), "broken": int(misses[0]) if len(misses) else None,
                      "windows": windows})
    return cases


def run_chain(panel: pd.DataFrame, spec: dict, *, period: tuple[str | None, str | None] | None = None,
              exclude: pd.Series | None = None, permutations: int = step.PERMUTATIONS) -> dict:
    """Zinciri üç okumayla ölçer; sonuç JSON'a uygun sözlüktür.

    `exclude` (G-173, ortak neden kontrolü): True olan günlerdeki X olayları olay sayılmaz (0 yazılır; taban oran
    bütün günlerden hesaplanmaya devam eder). Sadece ilk olayı değiştirir; ara adımların koşulsuz olayları aynı kalır.
    `permutations=0`: kaydırma testi yapılmaz (p_value = p_analytic; hızlı kontrol).

    `period=(başlangıç, bitiş)`: sadece bu aralıktaki **olaylar** sayılır (bulma / doğrulama dönemi, G-142). Veri
    kesilmez: eşik penceresi ve dönem sonundaki sonuç pencereleri bütün tablodan okunur.
    """
    steps = list(spec.get("steps") or [])
    if not MIN_STEPS <= len(steps) <= MAX_STEPS:
        raise ValueError(f"Zincir {MIN_STEPS}–{MAX_STEPS} adım olmalı; {len(steps)} verildi")
    cause, plain = spec["cause"], steps
    steps = timed(cause["column"], steps)
    outcomes = [step.outcome(panel, item["column"], **_step_args(item)) for item in steps]

    # 1) adım adım: ilk olay X'in kendisi, sonrakiler bir önceki düğümün koşulsuz hareketi
    first = within(_cause_event(panel, cause), period)
    if exclude is not None:
        drop = exclude.reindex(first.index).fillna(False).astype(bool)
        first = first.mask(drop & first.notna(), 0.0)
    events = [first]
    for item in steps[:-1]:
        events.append(within(move_event(panel, item["column"], **_step_args(item)), period))
    step_results, offset = [], 0
    for ev, out, item, written in zip(events, outcomes, steps, plain):
        args = _step_args(item)
        result = step.stats(ev, out, permutations=permutations)
        at_once = step.reaction(panel, item["column"], item["timing"], **{k: v for k, v in args.items() if k != "lag"})
        result.update({"column": item["column"], "lag": list(_step_args(written)["lag"]), "direction": args["direction"],
                       "market": args["market"], "tail": args["tail"], "offset": offset, "wait": item["timing"].wait,
                       "reaction": step.brief(step.stats(ev, at_once, permutations=0))})
        step_results.append(result)
        offset += args["lag"][1]

    # 2) çarpım (Markov): nokta tahmini ve adım aralıklarının çarpımından kaba bir aralık
    p_markov, markov_low, markov_high = 1.0, 1.0, 1.0
    for result in step_results:
        p_markov *= result["p_cond"]
        markov_low *= result["ci"][0]
        markov_high *= result["ci"][1]

    # 3) doğrudan yol: X günü D; i. adımın penceresi D + (önceki b'lerin toplamı) gününden başlar.
    # `aligned[i]`: D'ye, D+offset gününden başlayan pencerenin sonucunu yazar. Bütün yol `span` gün sürer; olaylar bu
    # aralıkla seyreltilir ki aynı yol iki kez sayılmasın. Huni (`survivors`) aynı olay kümesi üzerinde sayılır: yolun
    # herhangi bir penceresi ölçülemeyen (tatil) günler baştan düşer; ilk sayı p_chain'in n'i, son sayı isabetidir.
    frame, chosen, span = _path_frame(events[0], outcomes, steps)
    whole = frame.iloc[:, 1:].prod(axis=1).reindex(events[0].index)
    direct = step.stats(events[0], whole, spacing=span, permutations=permutations)
    on_path = np.ones(len(chosen), dtype=bool)
    survivors = [int(on_path.sum())]
    for column in frame.columns[1:]:
        on_path &= frame[column].to_numpy()[chosen] > 0.5
        survivors.append(int(on_path.sum()))
    n_last = survivors[-2]
    p_last = survivors[-1] / n_last if n_last else float("nan")
    # G-370: her adım yolda kalanlar arasında tek tek (koşullu olasılık, o adımın taban oranına göre tam binom).
    # Bütün yolun p'si tek güçlü adımla küçülebilir; bu sayılar "her halka kendi başına bir şey ekliyor mu"yu gösterir.
    step_lift = [survivors[i + 1] / survivors[i] - result["base_rate"] if survivors[i] else float("nan")
                 for i, result in enumerate(step_results)]
    step_p = [step.binomial_p(survivors[i + 1], survivors[i], result["base_rate"]) if survivors[i] else float("nan")
              for i, result in enumerate(step_results)]
    direct.update({"p_chain": direct.pop("p_cond"), "p_last": p_last, "n_last": n_last,
                   "ci_last": step.wilson(survivors[-1], n_last), "survivors": survivors, "span": span,
                   "step_lift": step_lift, "step_p": step_p})

    low, high = direct["ci"]
    yetersiz = any(result["yetersiz"] for result in step_results) or direct["yetersiz"] or n_last < step.MIN_SAMPLE
    suspicious = yetersiz or markov_high < low or markov_low > high  # aralıklar hiç örtüşmüyorsa
    return {
        "spec": spec,
        "period": list(period) if period else None,
        "steps": step_results,
        "markov": {"p_chain": p_markov, "ci": (markov_low, markov_high), "assumption": "her adım sadece bir öncekine bağlı"},
        "direct": direct,
        "suspicious": suspicious,
        "yetersiz": yetersiz,
        "note": NOTE,
    }
