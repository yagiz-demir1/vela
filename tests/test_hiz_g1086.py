"""G-1086 (7. hız turu, 9. parça): endeks listesi testlerinde üyelik maskesi hızlı hesaplanır.

Ölçüm (23.12.2026, depodaki `veri/endeks_degisiklikleri.csv`, 3.245 kayıt, 2001–2024 günleri): toplu test, çapraz
test, araştırma ve faktör testi her sembol için üyelik maskesi ister. Her sembolde bütün kayıt tablosu iki metin
karşılaştırmasıyla süzülüyor (0,45 ms), sonra sembolün her kaydı için günlük maskeye tablo işlemiyle yazılıyordu
(kayıt başına 0,15 ms). BIST 30'da (eski üyelerle 90 sembol) 147 ms, S&P 500'de (1.195 sembol) 1,6 sn.

Ölçülenler:

1. Maske eski yolla aynı (değerler, tip, gün indeksi): depodaki kayıtlarla dört endeksin bütün sembolleri; günlük /
   aylık / saat dilimli / sırasız / tekrarlı / boş gün listeleri; kaydı olmayan sembol (bugünkü durum).
2. Kayıtlar dosya sırasıyla uygulanır: sırasız verilen kayıt tablosunda ve aynı günün iki kaydında eski yolla aynı.
3. Günlük maskeye tablo işlemiyle yazılmaz (0 yazma; önce kayıt sayısı kadar); günler düz dizi olarak karşılaştırılır
   (0 pandas karşılaştırması; önce kayıt sayısı kadar).
4. Liste yolu (`records_of` + `member_mask(..., records=...)`): kayıt tablosu liste başına bir kez süzülür (önce sembol başına);
   maskeler 1 ve 2'deki bütün durumlarda eski yolla aynı.
5. Uygulama üzerinden: endeks listesinde toplu test ve faktör testi cevapları eski yolla aynı.
6. Dosyadan okunan tabloda oluşmayan kayıtlar (tanımsız değişiklik türü, metin ya da nesne tipli gün, birimi farklı
   ve çok uzak yıllar, boş gün) iki yolda da eski yolla aynı maskeyi ya da aynı tür hatayı verir.

Eski yol bu dosyada referans olarak durur (`reference_member_mask`: G-1086 öncesi `member_mask`).
"""

import sys

import numpy as np
import pandas as pd
import pytest

from tests import test_factor_api, test_membership
from tests.test_factor_api import make  # noqa: F401 (pytest fixture)
from tests.test_membership import ALWAYS, OWN, client  # noqa: F401 (client: pytest fixture)
from vela.data import membership
from vela.data.membership import load_events, member_mask, records_of
from vela.data.symbols import load_symbols

INDEXES = ("BIST30", "DAX40", "NASDAQ100", "SP500")


def reference_member_mask(index, symbol, dates, current, path=None, events=None) -> pd.Series:
    """G-1086 öncesi: tablo süzülür, her kayıt günlük maskeye tablo işlemiyle yazılır."""
    dates = pd.DatetimeIndex(dates)
    events = load_events(path) if events is None else events
    own = events[(events["index"] == index) & (events["symbol"] == symbol)]
    if own.empty:
        return pd.Series(bool(current), index=dates)
    state = own["change"].iloc[0] == "cikis"  # ilk kayıttan önce: kaydın tersi
    mask = pd.Series(state, index=dates)
    naive = dates.tz_localize(None) if dates.tz is not None else dates
    for day, change in zip(own["date"], own["change"]):
        mask[naive >= day] = change == "giris"
    return mask


EVENTS = load_events()
DAILY = pd.bdate_range("1999-06-01", "2026-12-31")


def symbols_of(index: str) -> tuple[list[str], set[str]]:
    """Endeksin bugünkü üyeleri ve kaydı olan bütün semboller (eski üyeler dahil)."""
    catalog = load_symbols()
    current = {symbol for symbol, tags in zip(catalog["symbol"], catalog["indices"]) if index in tags}
    recorded = EVENTS.loc[EVENTS["index"] == index, "symbol"].unique().tolist()
    return sorted(current | set(recorded)), current


def date_lists() -> dict[str, pd.DatetimeIndex]:
    rng = np.random.default_rng(7)
    return {
        "gunluk": DAILY,
        "aylik": pd.date_range("1995-01-31", "2027-06-30", freq="ME"),
        "saat dilimli utc": DAILY[::5].tz_localize("UTC"),
        "saat dilimli istanbul": DAILY[::5].tz_localize("Europe/Istanbul"),
        "sirasiz": DAILY[rng.permutation(len(DAILY))[:800]],
        "tekrarli": DAILY[::40].append(DAILY[::80]),
        "saniye birimli": DAILY[::7].as_unit("s"),
        "isimli": pd.DatetimeIndex(DAILY[::9], name="date"),
        "kayitlardan once": pd.bdate_range("1990-01-01", periods=30),
        "kayitlardan sonra": pd.bdate_range("2030-01-01", periods=30),
        "tek gun": pd.DatetimeIndex(["2017-07-03"]),
        "bos": DAILY[:0],
    }


def assert_same(new: pd.Series, old: pd.Series) -> None:
    pd.testing.assert_series_equal(new, old, check_exact=True, check_freq=True)
    assert new.dtype == bool == old.dtype and new.index.dtype == old.index.dtype and new.name == old.name


# ---------- 1. Maske aynı ----------

@pytest.mark.parametrize("index", INDEXES)
def test_every_symbol_of_the_index_gets_the_same_daily_mask(index):
    symbols, current = symbols_of(index)
    assert len(symbols) >= 40
    changed = 0
    for symbol in symbols:
        new = member_mask(index, symbol, DAILY, current=symbol in current, events=EVENTS)
        assert_same(new, reference_member_mask(index, symbol, DAILY, current=symbol in current, events=EVENTS))
        changed += new.nunique() > 1
    assert changed >= (5 if index == "NASDAQ100" else 30)  # girip çıkan semboller gerçekten ölçüldü


@pytest.mark.parametrize("name", list(date_lists()))
def test_other_day_lists_get_the_same_mask(name):
    dates = date_lists()[name]
    symbols, current = symbols_of("BIST30")
    for symbol in symbols[::3]:
        for known in (True, False):
            assert_same(member_mask("BIST30", symbol, dates, current=known, events=EVENTS),
                        reference_member_mask("BIST30", symbol, dates, current=known, events=EVENTS))


def test_days_given_as_a_list_or_series_values_work_as_before():
    symbol = symbols_of("DAX40")[0][0]
    for dates in (list(DAILY[::50]), DAILY[::50].to_numpy(), [str(day.date()) for day in DAILY[::50]]):
        assert_same(member_mask("DAX40", symbol, dates, current=True, events=EVENTS),
                    reference_member_mask("DAX40", symbol, dates, current=True, events=EVENTS))


def test_symbol_without_records_takes_todays_state_for_all_days():
    for current in (True, False, 1, 0):
        new = member_mask("BIST30", "KAYDI-YOK.IS", DAILY[::30], current=current, events=EVENTS)
        assert_same(new, reference_member_mask("BIST30", "KAYDI-YOK.IS", DAILY[::30], current=current, events=EVENTS))
        assert new.all() == bool(current) and new.any() == bool(current)
    other = symbols_of("DAX40")[0][0]  # başka endeksin kaydı karışmaz
    assert_same(member_mask("BIST30", other, DAILY[::30], current=False, events=EVENTS),
                reference_member_mask("BIST30", other, DAILY[::30], current=False, events=EVENTS))


def test_events_are_read_from_the_file_when_not_given(tmp_path):
    path = tmp_path / "e.csv"
    path.write_text("date,index,symbol,change\n2027-03-01,BIST30,OLD.IS,cikis\n2027-06-01,BIST30,OLD.IS,giris\n",
                    encoding="utf-8")
    dates = pd.DatetimeIndex(["2027-02-26", "2027-03-01", "2027-04-01", "2027-06-01", "2027-06-02"])
    new = member_mask("BIST30", "OLD.IS", dates, current=True, path=path)
    assert new.tolist() == [True, False, False, True, True]
    assert_same(new, reference_member_mask("BIST30", "OLD.IS", dates, current=True, path=path))
    missing = member_mask("BIST30", "OLD.IS", dates, current=False, path=tmp_path / "yok.csv")
    assert not missing.any()


def test_mask_is_a_new_series_each_time():
    symbol = next(s for s in symbols_of("BIST30")[0] if member_mask("BIST30", s, DAILY, True, events=EVENTS).nunique() > 1)
    first = member_mask("BIST30", symbol, DAILY, current=True, events=EVENTS)
    expected = first.copy()
    first.iloc[:] = False  # birine yazmak sonrakini değiştirmez
    assert_same(member_mask("BIST30", symbol, DAILY, current=True, events=EVENTS), expected)


# ---------- 2. Kayıt sırası ----------

def events_table(rows: list[tuple[str, str, str, str]]) -> pd.DataFrame:
    """Elle kurulan kayıt tablosu (dosyadan okunmuş gibi tipler; sıra verildiği gibi)."""
    table = pd.DataFrame(rows, columns=membership.COLUMNS, dtype=str)
    table["date"] = pd.to_datetime(table["date"], format="%Y-%m-%d")
    return table


ORDER_CASES = {
    "sirali": [("2020-03-02", "X", "A", "cikis"), ("2021-03-01", "X", "A", "giris"), ("2022-03-01", "X", "A", "cikis")],
    "tarih sirasi karisik": [("2022-03-01", "X", "A", "cikis"), ("2020-03-02", "X", "A", "giris"),
                             ("2021-03-01", "X", "A", "cikis")],
    "ayni gun giris sonra cikis": [("2020-03-02", "X", "A", "giris"), ("2020-03-02", "X", "A", "cikis")],
    "ayni gun cikis sonra giris": [("2020-03-02", "X", "A", "cikis"), ("2020-03-02", "X", "A", "giris")],
    "ilk kayit giris": [("2021-03-01", "X", "A", "giris")],
    "ilk kayit cikis": [("2021-03-01", "X", "A", "cikis")],
    "ust uste iki giris": [("2020-03-02", "X", "A", "giris"), ("2021-03-01", "X", "A", "giris")],
    "baska sembol ve endeks arada": [("2020-03-02", "X", "A", "cikis"), ("2020-06-01", "X", "B", "giris"),
                                     ("2020-09-01", "Y", "A", "giris"), ("2021-03-01", "X", "A", "giris")],
    "indeksi sirasiz tablo": [("2021-03-01", "X", "A", "giris"), ("2020-03-02", "X", "A", "cikis")],
}


@pytest.mark.parametrize("name", list(ORDER_CASES))
def test_records_are_applied_in_table_order_as_before(name):
    events = events_table(ORDER_CASES[name])
    if name == "indeksi sirasiz tablo":
        events = events.set_axis([5, 2])
    dates = pd.bdate_range("2019-12-02", "2022-06-30")
    for current in (True, False):
        new = member_mask("X", "A", dates, current=current, events=events)
        assert_same(new, reference_member_mask("X", "A", dates, current=current, events=events))
    before = events.copy(deep=True)
    member_mask("X", "A", dates, current=True, events=events)
    pd.testing.assert_frame_equal(events, before)  # kayıt tablosu değişmez


def test_random_record_tables_give_the_same_mask():
    rng = np.random.default_rng(11)
    days = pd.bdate_range("2015-01-01", "2024-12-31")
    for _ in range(60):
        count = int(rng.integers(0, 12))
        rows = [(str(days[int(rng.integers(0, len(days)))].date()), str(rng.choice(["X", "Y"])),
                 str(rng.choice(["A", "B", "C"])), str(rng.choice(["giris", "cikis"]))) for _ in range(count)]
        events = events_table(rows)
        if rng.random() < 0.5:
            events = events.sort_values("date", kind="stable").reset_index(drop=True)
        dates = days[:: int(rng.integers(1, 30))]
        for symbol in ("A", "B", "C"):
            new = member_mask("X", symbol, dates, current=bool(rng.integers(0, 2)), events=events)
            assert new.index.equals(dates)
            for current in (True, False):
                assert_same(member_mask("X", symbol, dates, current=current, events=events),
                            reference_member_mask("X", symbol, dates, current=current, events=events))


# ---------- 3. Yapılan iş ----------

def mask_writes(run) -> int:
    """`run` çalışırken günlük maskeye tablo işlemiyle (`Series.__setitem__`) kaç kez yazıldı."""
    calls = []
    real = pd.Series.__setitem__

    def counting(self, key, value):
        calls.append(len(self))
        return real(self, key, value)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pd.Series, "__setitem__", counting)
        run()
    return len(calls)


def test_daily_mask_is_not_written_record_by_record():
    symbols, current = symbols_of("BIST30")
    records = int((EVENTS["index"] == "BIST30").sum())
    assert records > 200
    new = mask_writes(lambda: [member_mask("BIST30", s, DAILY, current=s in current, events=EVENTS) for s in symbols])
    old = mask_writes(lambda: [reference_member_mask("BIST30", s, DAILY, current=s in current, events=EVENTS)
                               for s in symbols])
    assert new == 0 and old == records  # önce: her kayıt için bir yazma


def day_comparisons(run) -> int:
    """`run` çalışırken günler kaç kez pandas ile (`DatetimeIndex >= gün`) karşılaştırıldı."""
    calls = []
    real = pd.DatetimeIndex.__ge__

    def counting(self, other):
        calls.append(len(self))
        return real(self, other)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pd.DatetimeIndex, "__ge__", counting)
        run()
    return len(calls)


def test_days_are_compared_as_plain_arrays():
    symbols, current = symbols_of("BIST30")
    records = int((EVENTS["index"] == "BIST30").sum())
    listed = records_of(EVENTS, "BIST30")
    new = day_comparisons(lambda: [member_mask("BIST30", s, DAILY, current=s in current, events=EVENTS) for s in symbols])
    by_list = day_comparisons(lambda: [member_mask("BIST30", s, DAILY, current=s in current, records=listed)
                                       for s in symbols])
    old = day_comparisons(lambda: [reference_member_mask("BIST30", s, DAILY, current=s in current, events=EVENTS)
                                   for s in symbols])
    assert new == by_list == 0 and old == records


# ---------- 4. Liste yolu ----------

def list_mask(events: pd.DataFrame, index: str, symbol: str, dates, current: bool) -> pd.Series:
    return member_mask(index, symbol, dates, current=current, records=records_of(events, index))


@pytest.mark.parametrize("index", INDEXES)
def test_list_records_give_every_symbol_the_same_daily_mask(index):
    symbols, current = symbols_of(index)
    records = records_of(EVENTS, index)
    assert set(records) == set(EVENTS.loc[EVENTS["index"] == index, "symbol"])  # sadece bu endeksin kayıtlı sembolleri
    for symbol in symbols + ["KAYDI.YOK"]:
        new = member_mask(index, symbol, DAILY, current=symbol in current, records=records)
        assert_same(new, reference_member_mask(index, symbol, DAILY, current=symbol in current, events=EVENTS))


@pytest.mark.parametrize("name", list(date_lists()))
def test_list_records_give_the_same_mask_on_other_day_lists(name):
    dates = date_lists()[name]
    symbols, current = symbols_of("BIST30")
    records = records_of(EVENTS, "BIST30")
    for symbol in symbols[::4] + ["KAYDI.YOK"]:
        for state in (True, False):
            assert_same(member_mask("BIST30", symbol, dates, current=state, records=records),
                        reference_member_mask("BIST30", symbol, dates, current=state, events=EVENTS))


@pytest.mark.parametrize("name", list(ORDER_CASES))
def test_list_records_keep_the_table_order(name):
    events = events_table(ORDER_CASES[name])
    if name == "indeksi sirasiz tablo":
        events = events.set_axis([5, 2])
    dates = pd.bdate_range("2019-12-02", "2022-06-30")
    before = events.copy(deep=True)
    for index in ("X", "Y", "Z"):
        for symbol in ("A", "B"):
            for current in (True, False):
                assert_same(list_mask(events, index, symbol, dates, current),
                            reference_member_mask(index, symbol, dates, current=current, events=events))
    pd.testing.assert_frame_equal(events, before)  # kayıt tablosu değişmez


def test_list_records_of_random_tables_give_the_same_mask():
    rng = np.random.default_rng(13)
    days = pd.bdate_range("2015-01-01", "2024-12-31")
    for _ in range(60):
        rows = [(str(days[int(rng.integers(0, len(days)))].date()), str(rng.choice(["X", "Y"])),
                 str(rng.choice(["A", "B", "C"])), str(rng.choice(["giris", "cikis"])))
                for _ in range(int(rng.integers(0, 14)))]
        events = events_table(rows)
        dates = days[:: int(rng.integers(1, 30))]
        if rng.random() < 0.3:
            dates = dates.tz_localize("Europe/Istanbul")
        records = records_of(events, "X")
        for symbol in ("A", "B", "C"):
            for current in (True, False):
                assert_same(member_mask("X", symbol, dates, current=current, records=records),
                            reference_member_mask("X", symbol, dates, current=current, events=events))


def test_masks_from_one_record_set_are_independent():
    """Aynı kayıtlardan üretilen iki maske birbirini etkilemez; kayıtlar da değişmez."""
    symbols, current = symbols_of("BIST30")
    records = records_of(EVENTS, "BIST30")
    symbol = max(records, key=lambda name: len(records[name][0]))
    first = member_mask("BIST30", symbol, DAILY, current=symbol in current, records=records)
    expected = first.copy(deep=True)
    first.iloc[:] = ~first.to_numpy()
    assert_same(member_mask("BIST30", symbol, DAILY, current=symbol in current, records=records), expected)


def table_filters(run) -> int:
    """`run` çalışırken kayıt tablosunun bir sütunu kaç kez metinle karşılaştırıldı."""
    calls = []
    real = pd.Series.__eq__

    def counting(self, other):
        if len(self) == len(EVENTS):
            calls.append(self.name)
        return real(self, other)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pd.Series, "__eq__", counting)
        run()
    return len(calls)


def test_record_table_is_filtered_once_per_list_not_once_per_symbol():
    symbols, current = symbols_of("SP500")
    assert len(symbols) > 1000

    def whole_list():
        records = records_of(EVENTS, "SP500")
        return [member_mask("SP500", s, DAILY[::20], current=s in current, records=records) for s in symbols]

    new = table_filters(whole_list)
    old = table_filters(lambda: [reference_member_mask("SP500", s, DAILY[::20], current=s in current, events=EVENTS)
                                 for s in symbols])
    assert new == 3 and old == 2 * len(symbols)  # endeks, giriş ve çıkış: liste başına bir kez; önce her sembol için


# ---------- 5. Uygulama üzerinden ----------

class OldRecords:
    """Eski yol için: hazır kayıtlar yerine tablonun kendisini taşır (maske eski yolla, tablo süzülerek hesaplanır)."""

    def __init__(self, events: pd.DataFrame, index: str):
        self.events = events


def use_old_path(monkeypatch) -> None:
    def old_mask(index, symbol, dates, current, path=None, events=None, records=None):
        return reference_member_mask(index, symbol, dates, current, path, records.events if records else events)

    for name, module in list(sys.modules.items()):  # modüller işlevleri `membership.` üzerinden çağırmalı
        assert not (name.startswith("vela.") and getattr(module, "member_mask", None) is member_mask
                    and module is not membership), name
    monkeypatch.setattr(membership, "records_of", OldRecords)
    monkeypatch.setattr(membership, "member_mask", old_mask)


def without_counters(answer: dict) -> dict:
    return {key: value for key, value in answer.items() if key not in ("history_id", "trials")}  # her istekte artar


@pytest.mark.parametrize("assumptions", [{}, {"cash": "none"}, {"execution": "next_open"}])
def test_batch_answer_on_an_index_list_is_the_same_as_with_the_old_path(client, monkeypatch, assumptions):  # noqa: F811
    def answer():
        response = client.post("/api/strategy/batch", json={
            "code": ALWAYS, "universe": "BIST30", "cost_bps": 10, "cross": True, "assumptions": assumptions}, headers=OWN)
        assert response.status_code == 200, response.text[:300]
        return without_counters(response.json())

    new = answer()
    use_old_path(monkeypatch)
    old = answer()
    rows = {row["symbol"]: row for row in new["rows"]}
    close = test_membership.frame("GARAN.IS")["close"]
    assert rows["GARAN.IS"]["total_return"] != pytest.approx(close.iloc[-1] / close.iloc[0] - 1, rel=1e-3)  # kural işliyor
    assert new == old


def test_factor_answer_on_an_index_list_is_the_same_as_with_the_old_path(make, tmp_path, monkeypatch):  # noqa: F811
    events = tmp_path / "degisiklikler.csv"
    events.write_text("date,index,symbol,change\n2021-06-01,BIST30,GARAN.IS,cikis\n"
                      "2020-03-02,BIST30,ISCTR.IS,giris\n2021-06-01,BIST30,YOKTU.IS,cikis\n", encoding="utf-8")
    monkeypatch.setenv("VELA_UYELIK_DOSYASI", str(events))
    api, _ = make({"BIST30": ["AKBNK.IS", "ISCTR.IS", "YKBNK.IS"]})

    def answer():
        response = test_factor_api.post(api, universe="BIST30")
        assert response.status_code == 200, response.text[:300]
        return without_counters(response.json())

    new = answer()
    use_old_path(monkeypatch)
    old = answer()
    assert "BIST30" in new["survivorship"] and new == old


# ---------- 6. Dosyadan okunan tabloda oluşmayan kayıtlar ----------

def odd_tables() -> dict[str, tuple[pd.DataFrame, pd.DatetimeIndex]]:
    """`load_events` bunları üretmez (türleri denetler, günleri çevirir); `events=` ile elle verilen tablo üretebilir."""
    dates = pd.bdate_range("2019-12-02", "2022-06-30")
    plain = [("2020-03-02", "X", "A", "cikis"), ("2021-03-01", "X", "A", "giris"), ("2021-09-01", "X", "A", "cikis")]
    in_unit = {unit: events_table(plain).astype({"date": f"datetime64[{unit}]"}) for unit in ("s", "ns")}
    far = pd.DatetimeIndex(np.array(["1500-01-01", "2020-06-01", "2021-06-01", "2400-01-01"], dtype="M8[s]"))
    as_objects = events_table(plain).astype({"date": object})
    as_calendar_days = events_table(plain).astype({"date": object})
    as_calendar_days["date"] = [day.date() for day in as_calendar_days["date"]]
    without_day = events_table(plain)
    without_day.loc[1, "date"] = pd.NaT

    def changes(*kinds: str) -> pd.DataFrame:
        return events_table([(day, "X", "A", kind) for (day, _, _, _), kind in zip(plain, kinds)])

    return {
        "ilk kayit buyuk harfli": (changes("Cikis", "giris", "cikis"), dates),
        "ilk kayit bos tur": (changes("", "cikis", "giris"), dates),
        "ilk kayit tanimsiz tek kayit": (changes("baska"), dates),
        "sonraki kayit tanimsiz tur": (changes("giris", "baska", "giris"), dates),
        "gunler metin": (pd.DataFrame(plain, columns=membership.COLUMNS, dtype=str), dates),
        "gunler nesne tipli": (as_objects, dates),
        "gunler takvim gunu nesnesi": (as_calendar_days, dates),
        "kayit gunu bos": (without_day, dates),
        "nanosaniye kayit ve saniye birimli uzak yillar": (in_unit["ns"], far),
        "nanosaniye kayit ve saat dilimli uzak yillar": (in_unit["ns"], far.tz_localize("UTC")),
        "nanosaniye kayit ve saniye birimli gunler": (in_unit["ns"], dates.as_unit("s")),
        "saniye kayit ve nanosaniye gunler": (in_unit["s"], dates.as_unit("ns")),
        # ilk kayıt doğrudan karşılaştırılır, ikincisinin günü nanosaniyeye sığmaz: yarıda kalan hesap baştan yapılır
        "saniye kayit, sonraki kayit cok uzak yilda": (
            events_table([("2020-03-02", "X", "A", "cikis"), ("2021-03-01", "X", "A", "giris")]).astype(
                {"date": "datetime64[s]"}).assign(date=lambda t: t["date"].where(t.index == 0, pd.Timestamp("2400-01-01"))),
            dates.as_unit("ns")),
    }


def mask_outcome(run):
    try:
        return "sonuc", run()
    except Exception as error:  # noqa: BLE001 (eski yol hangi tür hatayı verdiyse yeni yol da onu vermeli)
        return "hata", type(error)


@pytest.mark.parametrize("name", list(odd_tables()))
def test_odd_record_tables_give_the_same_mask_or_the_same_kind_of_error_as_before(name):
    events, dates = odd_tables()[name]
    for symbol in ("A", "B"):
        for current in (True, False):
            old = mask_outcome(lambda: reference_member_mask("X", symbol, dates, current=current, events=events))
            single = mask_outcome(lambda: member_mask("X", symbol, dates, current=current, events=events))
            listed = mask_outcome(lambda: member_mask("X", symbol, dates, current=current,
                                                      records=records_of(events, "X")))
            for new in (single, listed):
                assert new[0] == old[0], (new, old)
                if old[0] == "hata":
                    assert new[1] is old[1]
                else:
                    assert_same(new[1], old[1])
