"""G-787: önceden hesaplanmış olay etkileri. Her olay türü × her seri için `analog.event_effect` ölçümleri tek pakette."""

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from vela.causal import analog, effect_pack, events, headline_archive, step
from vela.data import pack, pack_sync
from vela.data import panel as panel_mod

DAYS = pd.bdate_range("2017-01-02", periods=1800)
TARGETS = ["close:AAA", "close:BBB", "close:BZ=F"]


def _panel(seed=0):
    rng = np.random.default_rng(seed)
    n = len(DAYS)
    panel = pd.DataFrame({column: 100 * np.cumprod(1 + rng.normal(0.0003, 0.012, n)) for column in TARGETS}, index=DAYS)
    panel.loc[DAYS[:150], "close:BBB"] = np.nan  # sonradan başlayan seri
    inflation = np.full(n, np.nan)
    for start in range(40, n, 21):  # ayda bir yayın, her seferinde değişir: ~42 yükseliş, ~42 düşüş
        inflation[start:] = 20 + (start // 21 % 2) * 1.5 + start * 0.0001
    panel["enflasyon:tufe_tr"] = inflation
    return panel


@pytest.fixture(scope="module")
def measured():
    panel = _panel()
    library = events.library(panel)
    rows, base = effect_pack.measure(panel, library)
    return panel, library, rows, base


def test_every_frequent_event_type_is_measured_against_every_price_series(measured):
    panel, library, rows, base = measured
    counts = library.groupby("type").size()
    enough = set(counts[counts >= step.MIN_SAMPLE].index)
    assert enough and set(rows["type"]) <= enough  # 30'dan az örnekli tür ölçülmez
    assert set(rows["target"]) == set(TARGETS) == set(base["target"])
    assert list(rows.columns) == list(effect_pack.COLUMNS) and list(base.columns) == list(effect_pack.BASE_COLUMNS)
    assert set(rows["measure"]) == {effect_pack.DIRECTION, effect_pack.SIZE} and set(rows["days"]) == set(analog.EVENT_HORIZONS)
    assert (rows["n"] >= step.MIN_SAMPLE).all() and rows["p_raw"].between(0, 1).all()
    assert not ((rows["target"] == "close:BZ=F") & rows["type"].str.endswith(":BZ=F")).any()  # kendi sert hareketi neden değil
    assert not rows.duplicated(["target", "type", "after", "measure", "days"]).any()
    assert len(base) == len(TARGETS) * 2 * 2 * len(analog.EVENT_HORIZONS)


def test_numbers_are_the_same_as_the_single_question_measurement(measured):
    panel, library, rows, base = measured
    kind = rows["type"].iloc[0]
    effect = analog.event_effect(panel, library, kind, "close:AAA", permutations=0)
    table = effect_pack.join(rows, base)
    part = table[(table["target"] == "close:AAA") & (table["type"] == kind)]
    for after, block in ((False, effect), (True, effect["after"])):
        for name, key, rate in ((effect_pack.DIRECTION, "windows", "p_up"), (effect_pack.SIZE, "magnitude", "rate")):
            for window in block[key]:
                row = part[(part["after"] == after) & (part["measure"] == name) & (part["days"] == window["days"])]
                if window["n"] < step.MIN_SAMPLE:
                    assert row.empty
                    continue
                row = row.iloc[0]
                assert row["n"] == window["n"]
                assert row["rate"] == pytest.approx(window[rate], abs=1e-6)
                assert row["base_rate"] == pytest.approx(window["base_rate"], abs=1e-6)
                assert row["lift"] == pytest.approx(window["lift"], abs=1e-6)
                assert row["median_event"] == pytest.approx(window["median_event"], abs=1e-6)
                assert row["median_base"] == pytest.approx(window["median_base"], abs=1e-6)
                assert row["p_raw"] == pytest.approx(window["p_raw"], rel=1e-5, abs=1e-12)


def test_parallel_measurement_gives_the_same_table(measured):
    panel, library, rows, base = measured
    again, again_base = effect_pack.measure(panel, library, workers=2)
    pd.testing.assert_frame_equal(again, rows)
    pd.testing.assert_frame_equal(again_base, base)


def test_targets_can_be_limited_and_unknown_targets_are_refused(measured):
    panel, library, rows, _ = measured
    part, base = effect_pack.measure(panel, library, targets=["close:BBB"])
    assert set(part["target"]) == {"close:BBB"} == set(base["target"])
    pd.testing.assert_frame_equal(part.reset_index(drop=True), rows[rows["target"] == "close:BBB"].reset_index(drop=True))
    with pytest.raises(ValueError):
        effect_pack.measure(panel, library, targets=["close:YOK"])


def test_write_makes_checked_files_and_read_returns_one_target_or_one_type(measured, tmp_path):
    panel, library, rows, base = measured
    written = effect_pack.write(tmp_path, rows, base, now="2026-12-13 03:20", table_day="2026-12-11")
    assert written == [effect_pack.FILE, effect_pack.BASE_FILE, effect_pack.MANIFEST]
    manifest = json.loads((tmp_path / effect_pack.MANIFEST).read_text(encoding="utf-8"))
    for name in (effect_pack.FILE, effect_pack.BASE_FILE):
        raw = (tmp_path / name).read_bytes()
        assert manifest["files"][name]["sha256"] == hashlib.sha256(raw).hexdigest()
    assert manifest["rows"] == len(rows) and manifest["targets"] == 3 and manifest["types"] == rows["type"].nunique()
    assert manifest["date"] == "2026-12-13" and manifest["table_day"] == "2026-12-11"
    assert 0 <= manifest["clear"] <= len(rows) and manifest["q"] == pytest.approx(0.05)
    everything = effect_pack.read(tmp_path)
    assert len(everything) == len(rows) and {"rate", "base_rate", "lift", "median_base"} <= set(everything.columns)
    one = effect_pack.read(tmp_path, target="close:BBB")
    assert set(one["target"]) == {"close:BBB"} and len(one) == (rows["target"] == "close:BBB").sum()
    kind = rows["type"].iloc[0]
    assert set(effect_pack.read(tmp_path, kind=kind)["type"]) == {kind}
    assert effect_pack.write(tmp_path, rows, base, now="2026-12-20 03:20", table_day="2026-12-11") == []  # aynı içerik


def test_read_refuses_a_file_whose_hash_does_not_match(measured, tmp_path):
    _, _, rows, base = measured
    assert effect_pack.read(tmp_path).empty
    effect_pack.write(tmp_path, rows, base)
    with (tmp_path / effect_pack.BASE_FILE).open("ab") as handle:
        handle.write(b"x")
    with pytest.raises(headline_archive.Corrupt):
        effect_pack.read(tmp_path)


def test_the_app_downloads_the_table_with_the_data_pack(measured, tmp_path):
    _, _, rows, base = measured
    remote, local = tmp_path / "uzak", tmp_path / "yerel"
    effect_pack.write(remote, rows, base)
    (remote / pack.MANIFEST).write_text(json.dumps({"version": 1, "files": {}}), encoding="utf-8")
    assert effect_pack.MANIFEST.endswith("-" + pack.MANIFEST)

    def get(url, secret, accept):
        if url == pack_sync.RELEASE_URL:
            return json.dumps({"assets": [{"name": p.name, "url": f"asset:{p.name}"} for p in remote.iterdir()]}).encode()
        return (remote / url.removeprefix("asset:")).read_bytes()

    assert not pack_sync.sync(local, get=get, secret="anahtar", force=True).get("error")
    assert len(effect_pack.read(local)) == len(rows)


def test_command_line_measures_from_the_table_file(tmp_path, capsys):
    panel = _panel()
    panel_mod.write(panel, tmp_path / "hizali.parquet")
    code = effect_pack.main(["--tablo", str(tmp_path / "hizali.parquet"), "--cikti", str(tmp_path / "paket"),
                             "--hedef", "close:AAA", "--hedef", "close:BBB"])
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert code == 0 and out["targets"] == 2 and out["rows"] == len(effect_pack.read(tmp_path / "paket"))
    assert out["written"] == [effect_pack.FILE, effect_pack.BASE_FILE, effect_pack.MANIFEST]
    assert effect_pack.main(["--tablo", str(tmp_path / "yok.parquet"), "--cikti", str(tmp_path / "paket")]) == 1
