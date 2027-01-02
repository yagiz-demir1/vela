"""G-1082 (7. hız turu, 3. parça): hisseleri toplu okuyan iş parçacığı havuzları hesabı sırayla yapar.

Ölçüm (23.12.2026, 25 yıllık sahte veri, 4 çekirdek, sıcak istek): sekiz iş parçacığı aynı anda pandas işi yapınca
birbirini bekletiyordu (yorumlayıcı kilidi). Havuzla ve tek sırayla: puan sıralaması (BIST100) 3,7 ve 1,8 sn, değerleme
taraması 2,2 ve 1,4 sn, bugünkü faktör sıralaması 1,1 ve 0,55 sn, faktör testi 4,2 ve 2,1 sn. Havuz ağ beklemesi için
vardır (finansal tablolar ve Yahoo sembol başına ayrı istek): o yüzden kaldırılmadı; işçiler hesabı sırayla yapar,
beklemeleri birlikte geçirir (`data/turn.py`).

Ölçülenler (hız süreyle değil, aynı anda hesap yapan iş parçacığı sayısıyla ölçülür; makineye ve yüke bağlı değildir):

1. Havuza verilen iş aynı anda en çok bir iş parçacığında hesap yapar; sonuçlar ve sıraları aynıdır.
2. Finansal kaynak, fiyat kaynağı ve dolu kilit beklenirken sıra bırakılır: bekleyenler birlikte bekler.
3. Sıra hiçbir şeyi kilitlemez: geri alınamazsa iş parçacığı sırasız sürer (kilit sırası ters düşse de iş bitmeli).
4. Dört havuz: `universe.load_development`, `factor_api.load_current`, değerleme taraması, eskimiş sembollerin ön
   indirmesi (`web/app.py` `prefetch_daily`).
"""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import vela.web.app as web_app
import vela.web.universe as universe_module
from tests.test_degerleme import BASE, OWN, fundamentals, prices
from vela.data import finansal_gece, fundamentals_pit, store, turn
from vela.data.turn import acquire_patiently, in_turn, out_of_turn, taking_turns
from vela.scan import valuation
from vela.web import factor_api, scan_api
from vela.web.app import create_app

WAIT = 30  # saniye: bir şey takılırsa test bu kadar sonra düşer (asılı kalmaz)


@pytest.fixture(autouse=True)
def patient_return(monkeypatch):
    """Sıranın geri alınma süresi testlerde uzun: yüklü makinede olağan kuyruk "geri alınamadı" sayılmasın (o zaman
    işçi sırasız sürer ve aynı anda hesap sayısı 1'i geçer; 23.12.2026'da GitHub'da 1 sn ile böyle düştü). Geri
    alınamama davranışını ölçen testler süreyi kendileri kısaltır."""
    monkeypatch.setattr(turn, "RETURN_SECONDS", 120.0)


class Busy:
    """Aynı anda kaç iş parçacığının hesap yaptığını sayar."""

    def __init__(self):
        self.guard, self.now, self.most, self.calls = threading.Lock(), 0, 0, 0

    def work(self) -> None:
        with self.guard:
            self.now += 1
            self.calls += 1
            self.most = max(self.most, self.now)
        time.sleep(0.005)
        with self.guard:
            self.now -= 1

    def around(self, function):
        """`function`'ı sayarak çalıştıran sarmalama."""
        def counted(*args, **kwargs):
            self.work()
            return function(*args, **kwargs)
        return counted


class CountingLock:
    """Kaç kez alındığını sayan kilit (sıranın boşuna bırakılmadığını ölçmek için)."""

    def __init__(self):
        self.lock, self.taken = threading.Lock(), 0

    def acquire(self, blocking=True, timeout=-1):
        got = self.lock.acquire(blocking, timeout)
        self.taken += got
        return got

    def release(self):
        self.lock.release()

    def locked(self):
        return self.lock.locked()


def run_threads(*targets) -> list[BaseException]:
    """Hedefleri ayrı iş parçacıklarında çalıştırır; hataları döner. Biri takılırsa test düşer."""
    errors: list[BaseException] = []

    def guarded(target):
        try:
            target()
        except BaseException as error:  # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=guarded, args=(target,), daemon=True) for target in targets]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(WAIT)
    assert not any(thread.is_alive() for thread in threads), "iş parçacığı takıldı"
    return errors


# ---------- 1. Sıra: `data/turn.py` ----------

def test_pool_tasks_compute_one_at_a_time_and_results_keep_their_order():
    busy = Busy()

    def square(number: int) -> int:
        busy.work()
        return number * number

    with ThreadPoolExecutor(max_workers=4) as pool:
        plain = list(pool.map(square, range(24)))
    assert busy.most > 1  # sırasız havuz: aynı anda birden çok iş parçacığı hesap yapar
    busy = Busy()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(taking_turns(square), range(24)))
    assert results == plain == [number * number for number in range(24)]
    assert busy.most == 1 and busy.calls == 24


def test_a_failing_task_gives_the_turn_back():
    def work(number: int) -> int:
        if number == 1:
            raise ValueError("bozuk")
        return number

    one = taking_turns(work)
    with pytest.raises(ValueError, match="bozuk"):
        one(1)
    assert run_threads(lambda: one(2)) == []  # sıra bırakılmamış olsaydı bu iş parçacığı takılırdı


def test_each_wrapped_job_has_its_own_turn():
    """İki ayrı istek birbirinin sırasını beklemez: ikisi aynı anda hesap yapabilir."""
    together = threading.Barrier(2, timeout=WAIT)
    first, second = taking_turns(together.wait), taking_turns(together.wait)
    assert run_threads(first, second) == []


def test_waits_inside_a_turn_happen_together():
    together = threading.Barrier(4, timeout=WAIT)
    busy = Busy()

    def work(number: int) -> int:
        busy.work()
        with out_of_turn():
            together.wait()  # dördü de burada: sıra beklerken bırakılmasaydı buraya yalnız biri varabilirdi
        busy.work()
        return number

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(taking_turns(work), range(4))) == [0, 1, 2, 3]
    assert busy.most == 1


def test_a_wait_inside_a_wait_does_not_give_the_turn_away_twice():
    lock = threading.Lock()
    with in_turn(lock):
        with out_of_turn():
            assert not lock.locked()
            with out_of_turn():
                assert not lock.locked()
            assert not lock.locked()
        assert lock.locked()
    assert not lock.locked()


def test_a_turn_inside_a_turn_gives_the_outer_one_back():
    outer, inner = threading.Lock(), threading.Lock()
    with in_turn(outer):
        with in_turn(inner):
            assert outer.locked() and inner.locked()
        with in_turn(outer):  # aynı sıra yeniden istenirse beklenmez (kilit kendini beklemez)
            assert outer.locked()
        with out_of_turn():
            assert not outer.locked()  # dıştaki sıra yine bu iş parçacığının sırası
        assert outer.locked()
    assert not outer.locked() and not inner.locked()


def test_a_free_lock_is_taken_without_giving_the_turn_away():
    order, other = CountingLock(), threading.Lock()
    with in_turn(order):
        assert acquire_patiently(other, timeout=WAIT) is True
        other.release()
    assert order.taken == 1  # sıra bir kez alındı; boş kilit için bırakılıp yeniden alınmadı


def test_waiting_for_a_busy_lock_lets_the_others_compute():
    order, other = threading.Lock(), threading.Lock()
    other.acquire()  # başka bir istek tutuyor (ör. aynı sembolü indiriyor)
    waiting, seen = threading.Event(), {}

    def worker():
        with in_turn(order):
            waiting.set()
            seen["got"] = acquire_patiently(other, timeout=WAIT)
            seen["order_back"] = order.locked()
            other.release()

    def holder():
        assert waiting.wait(WAIT)
        for _ in range(200):  # işçi kilidi beklemeye geçene kadar
            if not order.locked():
                break
            time.sleep(0.005)
        seen["order_free_while_waiting"] = not order.locked()
        other.release()

    assert run_threads(worker, holder) == []
    assert seen == {"got": True, "order_back": True, "order_free_while_waiting": True}
    assert not order.locked() and not other.locked()


def test_waiting_for_a_busy_lock_can_time_out():
    order, other = threading.Lock(), threading.Lock()
    other.acquire()
    with in_turn(order):
        assert acquire_patiently(other, timeout=0.05) is False
        assert order.locked()  # sıra geri alındı
    assert other.locked() and not order.locked()


def test_a_thread_that_cannot_get_the_turn_back_goes_on_without_it(monkeypatch):
    """Sıra geri alınamazsa beklenmez: iş parçacığı sırasız sürer ve başkasının tuttuğu sırayı bırakmaz."""
    monkeypatch.setattr(turn, "RETURN_SECONDS", 0.05)
    order = threading.Lock()
    seen = {}

    def worker():
        with in_turn(order):
            with out_of_turn():
                assert order.acquire(timeout=WAIT)  # sıra başkasına geçti ve bırakılmıyor
            seen["went_on"] = True
            with out_of_turn():  # artık sırada değil: hiçbir şey bırakılmaz
                seen["still_held_by_other"] = order.locked()
        seen["left_alone"] = order.locked()

    assert run_threads(worker) == []
    assert seen == {"went_on": True, "still_held_by_other": True, "left_alone": True}


def test_opposite_lock_order_does_not_hang(monkeypatch):
    """A başka bir kilidi tutarak ağda bekliyor; B sırayı tutarak o kilidi bekliyor. A'nın sırayı geri alması B'ye,
    B'nin ilerlemesi A'ya bağlı: sıra şart olsaydı ikisi sonsuza kadar beklerdi."""
    monkeypatch.setattr(turn, "RETURN_SECONDS", 0.1)
    order, other = threading.Lock(), threading.Lock()
    a_waits, b_waits, done = threading.Event(), threading.Event(), []

    def a():
        with in_turn(order):
            with other:
                with out_of_turn():
                    a_waits.set()
                    assert b_waits.wait(WAIT)
                    time.sleep(0.05)  # B kilidi beklemeye geçsin
                done.append("a")

    def b():
        assert a_waits.wait(WAIT)
        with in_turn(order):
            b_waits.set()
            with other:
                done.append("b")

    assert run_threads(a, b) == []
    assert done == ["a", "b"] and not order.locked() and not other.locked()


# ---------- 2. Liste okuma: `load_development`, `load_current` ----------

def frame(first: str = "2020-01-01", last: str = "2023-12-29") -> pd.DataFrame:
    index = pd.bdate_range(first, last, name="date")
    close = np.full(len(index), 100.0)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1e6,
                         "raw_close": close}, index=index)


def test_load_development_computes_one_symbol_at_a_time_with_the_same_result(monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    symbols = [f"S{number}" for number in range(16)]
    busy = Busy()

    def read(symbol):
        busy.work()
        if symbol == "S3":
            raise ValueError("yok")
        return frame("2020-01-01" if symbol != "S5" else "2021-06-01")

    serial = universe_module.load_development(read, symbols, lambda wanted: None, "boş", workers=1)
    assert busy.most == 1
    busy = Busy()
    pooled = universe_module.load_development(read, symbols, lambda wanted: None, "boş", workers=8)
    assert busy.most == 1 and busy.calls == len(symbols)
    assert list(pooled.frames) == list(serial.frames) and pooled.failed == serial.failed == {"S3": "Veri yüklenemedi: yok"}
    for symbol in serial.development:
        pd.testing.assert_frame_equal(pooled.development[symbol], serial.development[symbol])


def read_with_financials(cache_dir, source):
    """Uygulamanın okuması gibi: mumlar + finansal oran sütunları (`fundamentals_pit.attach`)."""
    def read(symbol: str) -> pd.DataFrame:
        return fundamentals_pit.run_with(
            True, lambda: fundamentals_pit.attach(symbol, frame(), True, cache_dir=cache_dir, source=source)[0])
    return read


def test_load_development_waits_for_the_financial_source_together(tmp_path, monkeypatch):
    """Kaydı olmayan şirketlerin finansalları kaynaktan (ağ) gelir: işçiler kaynağı birlikte bekler."""
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    workers = 4
    symbols = [f"S{number}.IS" for number in range(workers)]
    together = threading.Barrier(workers, timeout=WAIT)
    busy = Busy()
    monkeypatch.setattr(fundamentals_pit, "on_bars", busy.around(fundamentals_pit.on_bars))

    def source(symbol, first):
        together.wait()  # sıra kaynak beklenirken bırakılmasaydı buraya aynı anda yalnız biri varabilirdi
        return fundamentals(symbol, first)

    loaded = universe_module.load_development(read_with_financials(tmp_path, source), symbols,
                                              lambda wanted: None, "boş", workers=workers)
    assert loaded.failed == {} and list(loaded.frames) == symbols
    assert all(loaded.frames[symbol]["fin_roe"].notna().any() for symbol in symbols)  # finansallar geldi
    assert busy.most == 1 and busy.calls == workers  # oranların hesabı sırayla


def test_load_current_computes_one_symbol_at_a_time_and_waits_for_sources_together(tmp_path, monkeypatch):
    workers = factor_api.READ_WORKERS
    symbols = [f"S{number}.IS" for number in range(workers)]
    together = threading.Barrier(workers, timeout=WAIT)
    busy = Busy()
    monkeypatch.setattr(fundamentals_pit, "on_bars", busy.around(fundamentals_pit.on_bars))

    def source(symbol, first):
        together.wait()
        return fundamentals(symbol, first)

    def read_daily(symbol):
        return fundamentals_pit.attach(symbol, frame(), True, cache_dir=tmp_path, source=source)[0]

    frames, missing, newest = factor_api.load_current(symbols, read_daily, lambda wanted: None)
    assert list(frames) == symbols and missing == {} and newest == pd.Timestamp("2023-12-29")
    assert all(frames[symbol]["fin_roe"].notna().any() for symbol in symbols)
    assert busy.most == 1 and busy.calls == workers


def test_load_current_can_keep_only_the_last_bars(tmp_path):
    """G-2328: puanlama bütün geçmişi bellekte tutmaz; oranlar yine bütün geçmişle hesaplanır, son gün aynı kalır."""
    def read_daily(symbol):
        out = fundamentals_pit.attach(symbol, frame(), True, cache_dir=tmp_path, source=fundamentals)[0]
        out.attrs["veri_uyarilari"] = ["not"]
        return out

    whole = factor_api.load_current(["S0.IS"], read_daily, lambda wanted: None)[0]["S0.IS"]
    short = factor_api.load_current(["S0.IS"], read_daily, lambda wanted: None, last_bars=20)[0]["S0.IS"]
    assert len(whole) > 20 and len(short) == 20 and short.attrs["veri_uyarilari"] == ["not"]
    pd.testing.assert_frame_equal(short, whole.tail(20))


def test_a_company_another_request_is_loading_does_not_stop_the_other_workers(tmp_path, monkeypatch):
    """Aynı şirketin kaydını başka bir istek yeniliyorsa (kaynakta bekliyor) o şirketin işçisi bekler; sırayı tutarak
    beklemez, öbür şirketler o arada okunur."""
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    symbols = ["S0.IS", "S1.IS", "S2.IS", "S3.IS"]
    inside, release, read_while_waiting = threading.Event(), threading.Event(), []

    def slow_source(symbol, first):  # başka isteğin kaynağı: bırakılana kadar cevap vermez
        inside.set()
        assert release.wait(WAIT)
        return fundamentals(symbol, first)

    def other_request():
        fundamentals_pit.load("S0.IS", cache_dir=tmp_path, source=slow_source)

    def source(symbol, first):
        return fundamentals(symbol, first)

    base = read_with_financials(tmp_path, source)

    def read(symbol):
        result = base(symbol)
        if symbol != "S0.IS":
            read_while_waiting.append(symbol)
            if len(read_while_waiting) == 3:
                release.set()  # öbür üçü okundu: ancak şimdi başka isteğin kaynağı cevap verir
        return result

    def listing():
        assert inside.wait(WAIT)
        loaded = universe_module.load_development(read, symbols, lambda wanted: None, "boş", workers=4)
        assert loaded.failed == {} and list(loaded.frames) == symbols

    assert run_threads(other_request, listing) == []
    assert sorted(read_while_waiting) == ["S1.IS", "S2.IS", "S3.IS"]


def test_prepared_financials_are_downloaded_without_holding_the_turn(tmp_path, monkeypatch):
    """BIST'in gece hazırlanan finansal dosyası 12 saatte bir yeniden indirilir (GitHub, 60 sn'ye kadar): bu istek ve
    onu bekleyen öbür işçilerin kilidi sırayı tutmaz (kod incelemesi bulgusu: bütün işçiler o süre dururdu)."""
    monkeypatch.setattr(turn, "RETURN_SECONDS", 4.0)
    record = {"symbol": "THYAO.IS", "records": [{"end": "2025-09-30"}], "source": "İş Yatırım"}
    order, seen = threading.Lock(), {}
    inside, release = threading.Event(), threading.Event()

    def get(url, secret):
        seen["turn_free_during_request"] = not order.locked()
        inside.set()
        assert release.wait(WAIT)
        return json.dumps({"updated": "2026-12-23T03:00:00", "symbols": {"THYAO.IS": record}}).encode()

    def first():
        with in_turn(order):
            seen["first"] = finansal_gece.prepared("THYAO.IS", tmp_path, get=get, secret="deneme")
            seen["turn_back"] = order.locked()

    def second():  # ilki istekteyken aynı dosyayı isteyen başka bir işçi
        assert inside.wait(WAIT)
        with in_turn(order):
            seen["second_started"] = True
            release.set()  # sıra bizde: kilit sırayı tutarak beklenseydi ilki sırayı geri alamazdı (4 sn kayıp)
            started = time.monotonic()
            seen["second"] = finansal_gece.prepared("THYAO.IS", tmp_path, get=get, secret="deneme")
            seen["second_seconds"] = time.monotonic() - started

    assert run_threads(first, second) == []
    assert seen["turn_free_during_request"] and seen["turn_back"] and seen["second_started"]
    assert seen["first"] == seen["second"] == record
    assert seen["second_seconds"] < turn.RETURN_SECONDS / 2  # ilki sırayı beklemeden geri aldı


# ---------- 3. Değerleme taraması ve ön indirme (uygulama üzerinden) ----------

def valuation_rows(tmp_path, monkeypatch, pool=None) -> tuple[dict, Busy]:
    busy = Busy()
    with monkeypatch.context() as patch:
        patch.setattr(valuation, "current", busy.around(valuation.current))
        if pool is not None:
            patch.setattr(scan_api, "ThreadPoolExecutor", pool)
        client = TestClient(create_app(source=prices, store_root=tmp_path / "depo", fundamentals_pit_source=fundamentals),
                            base_url=BASE)
        response = client.post("/api/scan/valuation", json={"symbols": ["GARAN.IS", "AKBNK.IS"]}, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json(), busy


class OneWorker(ThreadPoolExecutor):
    def __init__(self, *args, **kwargs):
        super().__init__(max_workers=1)


def test_valuation_scan_computes_one_company_at_a_time_with_the_same_answer(tmp_path, monkeypatch):
    data, busy = valuation_rows(tmp_path / "a", monkeypatch)
    assert busy.most == 1 and busy.calls >= 4 * len(valuation.RATIOS)  # benzer şirketler de okunur
    serial, _ = valuation_rows(tmp_path / "b", monkeypatch, pool=OneWorker)
    assert data == serial and len(data["rows"]) == 2 and data["errors"] == {}


def test_valuation_scan_waits_for_the_financial_source_together(tmp_path):
    together = threading.Barrier(4, timeout=WAIT)  # taramanın dört işçisi
    waited: list[str] = []

    def source(symbol, first):
        if len(waited) < 4:
            waited.append(symbol)
            together.wait()
        return fundamentals(symbol, first)

    client = TestClient(create_app(source=prices, store_root=tmp_path / "depo", fundamentals_pit_source=source),
                        base_url=BASE)
    data = client.post("/api/scan/valuation", json={"symbols": ["GARAN.IS"]}, headers=OWN).json()
    assert len(waited) == 4 and data["errors"] == {} and data["rows"][0]["ratios"]["fk"]["value"] is not None


class SlowPrices:
    """Her çağrıda kısa bekleyen sahte fiyat kaynağı: en çok kaç çağrının aynı anda sürdüğünü tutar."""

    def __init__(self):
        self.guard, self.running, self.most, self.calls = threading.Lock(), 0, 0, 0

    def __call__(self, ticker, start, end):
        with self.guard:
            self.running += 1
            self.calls += 1
            self.most = max(self.most, self.running)
        try:
            time.sleep(0.05)
            return prices(ticker, start, end)
        finally:
            with self.guard:
                self.running -= 1


def test_stale_symbols_download_together_but_are_processed_one_at_a_time(tmp_path, monkeypatch):
    """Günün ilk taraması: eskimiş semboller aynı anda indirilir (bekleme birlikte), inen veri sırayla işlenir."""
    source, busy = SlowPrices(), Busy()
    monkeypatch.setattr(store, "resample_prices", busy.around(store.resample_prices))
    client = TestClient(create_app(source=source, store_root=tmp_path / "depo"), base_url=BASE)
    data = client.get("/api/scan", params={"condition": "close > 0", "universe": "BIST30"}).json()
    assert data["errors"] == {} and data["total"] >= 20
    assert 1 < source.most <= web_app.PREFETCH_WORKERS and source.calls == data["total"]
    assert busy.most == 1 and busy.calls == 2 * data["total"]  # sembol başına haftalık ve aylık


def test_a_symbol_another_request_is_downloading_does_not_stop_the_other_workers(tmp_path):
    """Listedeki bir sembolü başka bir istek indiriyorsa (kilidi onda) ön indirme o sembolü bekler; sırayı tutarak
    beklemez: öbür semboller o arada iner."""
    held, release, downloaded = threading.Event(), threading.Event(), []

    def source(ticker, start, end):
        if ticker == "AKBNK.IS" and not held.is_set():  # ilk çağrı: grafik isteği, bırakılana kadar sürer
            held.set()
            assert release.wait(WAIT)
        else:
            downloaded.append(ticker)
            if len(downloaded) >= 5:
                release.set()  # öbür semboller indi: ancak şimdi grafik isteği biter
        return prices(ticker, start, end)

    client = TestClient(create_app(source=source, store_root=tmp_path / "depo"), base_url=BASE)
    answers = {}

    def chart():
        answers["chart"] = client.get("/api/candles", params={"symbol": "AKBNK.IS"}).status_code

    def scan():
        assert held.wait(WAIT)
        answers["scan"] = client.get("/api/scan", params={"condition": "close > 0", "universe": "BIST30"}).json()

    assert run_threads(chart, scan) == []
    assert answers["chart"] == 200 and answers["scan"]["errors"] == {}
    assert "AKBNK.IS" not in downloaded  # bir kez indi (grafik isteğinde), tarama onu bekleyip depodan okudu
