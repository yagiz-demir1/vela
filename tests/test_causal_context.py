"""G-750: zincir kurarken son yılların çerçevesi (yapısal etkenler) ve bu etkenlerin bütün geçmişteki ölçümü."""

import pandas as pd
from test_causal_ask import LABELS, SYMBOLS, FakeAsk
from test_causal_news_chain import GOOD, PREMISE
from test_causal_stock_view import TARGET, _panel

from vela.causal import context, events, news_chain, trials


def _frame(panel, years=context.YEARS):
    return context.frame(panel, events.library(panel), LABELS, focus=TARGET, years=years)


def test_frame_counts_drivers_inside_the_window_but_keeps_whole_history_size():
    panel = _panel(hike_effect=0.03)
    library = events.library(panel)
    summary = _frame(panel, years=3)
    end = panel.index.max()
    start = end - pd.DateOffset(years=3)
    assert summary["start"] == start.strftime("%Y-%m-%d") and summary["end"] == end.strftime("%Y-%m-%d")
    hikes = library[library["type"] == "faiz_artis:TRY"]
    inside = hikes[hikes["date"] > start]
    assert 0 < len(inside) < len(hikes)  # pencere geçmişin bir kısmı
    row = next(r for r in summary["drivers"] if r["type"] == "faiz_artis:TRY")
    assert row["count"] == len(inside) and sum(row["years"].values()) == len(inside)
    assert row["n"] == len(hikes) == 60 and row["first"] == hikes["date"].min().strftime("%Y-%m-%d")
    assert row["last"] == inside["date"].max().strftime("%Y-%m-%d")
    counts = [r["count"] for r in summary["drivers"]]
    assert counts == sorted(counts, reverse=True)  # çok yaşanandan aza
    assert all(r["count"] > 0 for r in summary["drivers"])  # pencerede hiç yaşanmayan tür yok


def test_frame_series_show_year_end_values_and_extremes_of_the_window_only():
    panel = _panel()
    summary = _frame(panel, years=2)
    start = panel.index.max() - pd.DateOffset(years=2)
    rate = next(r for r in summary["series"] if r["column"] == "faiz:TRY")
    window = panel.loc[panel.index >= start, "faiz:TRY"]
    assert rate["level"] is True and rate["change"] == window.iloc[-1] - window.iloc[0]  # düzey: puan farkı
    assert rate["points"][-1] == {"year": panel.index.max().strftime("%Y-%m-%d"), "value": window.iloc[-1]}
    assert [p["value"] for p in rate["points"][:-1]] == list(window.groupby(window.index.year).last().iloc[:-1])
    assert rate["low"]["value"] == window.min() and rate["high"]["value"] == window.max()
    target = next(r for r in summary["series"] if r["column"] == TARGET)  # hedef de çerçevede
    prices = panel.loc[panel.index >= start, TARGET]
    assert target["level"] is False and abs(target["change"] - (prices.iloc[-1] / prices.iloc[0] - 1)) < 1e-12
    assert [r["column"] for r in summary["series"]].count(TARGET) == 1


def test_prompt_block_lists_series_and_drivers_with_whole_history_counts():
    summary = _frame(_panel())
    block = context.prompt_block(summary)
    assert f"Son {context.YEARS} yılın çerçevesi" in block and "faiz:TRY" in block
    row = next(r for r in summary["drivers"] if r["type"] == "faiz_artis:TRY")
    assert f"faiz_artis:TRY ({row['title']})" in block and f"bütün geçmişte {row['n']}" in block


def test_measure_uses_whole_history_and_marks_thin_types(tmp_path):
    panel = _panel(hike_effect=0.03)
    library = events.library(panel)
    summary = context.frame(panel, library, LABELS, focus=TARGET, years=3)
    register = trials.Register(tmp_path / trials.FILE)
    result = context.measure(panel, library, summary, TARGET, register)
    rows = {r["type"]: r for r in result["rows"]}
    hike = rows["faiz_artis:TRY"]
    assert hike["status"] == "ölçüldü" and hike["verdict"] == "yukari"
    assert hike["best"]["n"] > hike["count"]  # pencereden fazla örnek: bütün geçmiş ölçüldü
    euro = rows.get("faiz_artis:EUR")
    assert euro is None or euro["status"] == "örnek az"  # 10 örnek: ölçülmez
    assert result["rows"][0]["type"] == "faiz_artis:TRY" and result["found"] >= 1  # belirgin olan önce
    assert result["tests"] > 0 and "bütün geçmiş" in result["note"]
    assert [row["source"] for row in register.all()] == ["hisse"]  # bütün türler tek aile, kayda bir kez


def test_chain_prompt_carries_the_frame_and_result_carries_its_measurement(tmp_path):
    model = FakeAsk({"chains": [GOOD]})
    register = trials.Register(tmp_path / trials.FILE)
    result = news_chain.build(_panel(hike_effect=0.03), PREMISE, symbols=SYMBOLS, labels=LABELS, register=register,
                              ask=model, target=TARGET)
    prompt = model.prompts[0]
    assert f"Son {context.YEARS} yılın çerçevesi" in prompt and "faiz_artis:TRY (" in prompt
    assert "yapısal bir etkenden başlasın" in prompt
    frame = result["context"]
    assert frame["years"] == context.YEARS and frame["label"] == "Örnek Şirket"
    assert frame["measured"]["target"] == TARGET
    assert any(r["type"] == "faiz_artis:TRY" and r["status"] == "ölçüldü" for r in frame["measured"]["rows"])
    recent = result["chains"][0]["steps"][1]["event"]["recent"]  # olay kodlu adım: çerçevede kaç kez yaşandı
    driver = next(r for r in frame["drivers"] if r["type"] == "faiz_artis:TRY")
    assert recent == {"count": driver["count"], "last": driver["last"]}


def test_chain_without_frame_when_years_is_zero(tmp_path):
    model = FakeAsk({"chains": [GOOD]})
    result = news_chain.build(_panel(hike_effect=0.03), PREMISE, symbols=SYMBOLS, labels=LABELS,
                              register=trials.Register(tmp_path / trials.FILE), ask=model, target=TARGET, years=0)
    assert "çerçeve" not in model.prompts[0] and result["context"] is None
    assert result["chains"][0]["steps"][1]["event"]["recent"] == {"count": 0, "last": None}
