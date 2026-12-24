"""Python ile strateji yazma modülü (G-085).

Kullanıcının yazdığı Python kodunu bir strateji nesnesine dönüştürür,
pozisyon hesaplar ve geleceğe bakma denetimi yapar.
"""

import ast
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

import numpy as np
import pandas as pd

from vela.engine.layers import CODE_NAMES, OPTION, Leg, is_layered, leg_settings, net_exposure, prepared_legs
from vela.engine.orders import DECISION_OF, Orders, distances, emir, prepared_orders
from vela.engine.sessions import OPEN_DECISION, TIMINGS, usable_opens
from vela.indicators import registry as indicator_registry
from vela.indicators.timeframe import higher_indicator, higher_prices
from vela.strategies.guard import check_params, facade


class Outcome(NamedTuple):
    """Stratejinin bir fiyat tablosundaki sonucu. `legs`: katmanlı stratejinin katmanları (G-1220), yoksa None; o zaman
    `positions` spot ve vadelilerin toplam hedefidir. `checked`: geleceğe bakma denetiminin karşılaştırdığı seriler,
    `states`: seyrek durumların arandığı doğru/yanlış diziler."""
    positions: pd.Series
    legs: Optional[List[Leg]]
    checked: List[pd.Series]
    states: List[np.ndarray]
    orders: Optional[Orders] = None  # gün içi emirler (G-1411), uzaklıkları günlük seri
    fresh: Optional[pd.Series] = None  # giriş koşulunun yeniden oluştuğu günler: emirle çıkıldıktan sonra yeni sinyal


_WHOLE_NEEDED = "gün sayısı gibi tam sayı isteyen yere kesirli (ör. 20.5), eksi ya da metin bir değer verildi; değeri ya da arama adımını düzelt."


def _needs_whole_number(exc: Exception) -> bool:
    """pandas'ın geçersiz pencere ya da kaydırma hatası mı (G-1405)? Metni anlaşılmıyor: "slice indices must be integers"."""
    text = str(exc)
    return any(part in text for part in ("must be an integer", "slice indices must be integers", "of type float",
                                         "cannot be interpreted as an integer"))


@dataclass
class PythonStrategy:
    """Derlenmiş Python stratejisi nesnesi."""

    name: str
    func: Callable
    params: Dict[str, Any] = field(default_factory=dict)
    direction: str = "uzun"
    timing: str = "kapanis"  # işlem zamanı (G-970): `vela.engine.sessions.TIMINGS`
    code: str = ""  # kaynak metin: geleceğe bakma denetimi ileri kaydırmaları burada arar (G-1091)

    def prepared(self, prices: pd.DataFrame) -> pd.DataFrame:
        """Stratejinin göreceği fiyatlar: açılışla işlem yapan stratejide güvenilmez açılışlar boş (G-970). Kesilmiş
        veride süzgeç başka karar verebileceği için çalıştırmadan ve geleceğe bakma denetiminden önce bir kez uygulanır."""
        return prices if self.timing == "kapanis" else prices.assign(open=usable_opens(prices))

    def _call(self, prices: pd.DataFrame, params: Dict[str, Any]):
        """Kullanıcı fonksiyonunun döndürdüğü değer."""
        p_obj, f, g = call_arguments(self.params, params, prices)
        if self.timing in OPEN_DECISION:
            f, g = OpenF(prices), OpenG(prices)

        try:
            return self.func(f, g, p_obj)
        except Exception as exc:
            raise ValueError(f"Strateji çalışırken hata: {_WHOLE_NEEDED if _needs_whole_number(exc) else exc}")

    def outcome(self, prices: pd.DataFrame, **params) -> Outcome:
        """Stratejiyi bir kez çalıştırır: pozisyonlar ve varsa katmanlar."""
        return self._outcome(prices, params)

    def _outcome(self, prices: pd.DataFrame, params: Dict[str, Any], check_units: bool = True) -> Outcome:
        result = self._call(prices, params)
        if not is_layered(result):
            result, orders = self._split_orders(result, prices, check_units)
            entry, exit = self._checked_signals(result, prices)
            positions = self.positions_from(entry, exit)
            fresh = entry & ~entry.shift(1, fill_value=False)
            reach = [] if orders is None else list(distances(orders).values())
            return Outcome(positions, None, [entry, exit, positions, *reach], [entry.to_numpy(), exit.to_numpy()], orders, fresh)
        if self.timing != "kapanis":
            raise ValueError('Katman (spot, vadeli, opsiyon) döndüren strateji kapanışta işlem yapar; zaman="..." yazma.')
        legs = prepared_legs(result, prices.index, check_units)
        checked = [leg.target for leg in legs] + [leg.vol for leg in legs if leg.vol is not None]
        checked += [pd.Series([value] * len(prices), index=prices.index) for leg in legs for value in leg_settings(leg)]
        states = [leg.target.to_numpy() != 0 for leg in legs]
        return Outcome(net_exposure(legs, prices.index), legs, checked, states)

    def _split_orders(self, result, prices: pd.DataFrame, check_units: bool):
        """Dönen değerin sonundaki `emir(...)` ayrılır: (sinyaller, emirler ya da None). Emir varsa çıkış koşulu None
        yazılabilir: sadece emirle çıkılır."""
        if isinstance(result, Orders):
            raise ValueError("emir(...) tek başına dönemez: return giriş, çıkış, emir(...) yaz.")
        if not isinstance(result, (tuple, list)) or not any(isinstance(item, Orders) for item in result):
            return result, None
        if self.timing not in ("kapanis", *DECISION_OF):
            raise ValueError(f'emir(...) zaman="{self.timing}" stratejisinde kullanılamaz: pozisyon gün içinde taşınmaz.')
        *signals, orders = result
        if not isinstance(orders, Orders) or any(isinstance(item, Orders) for item in signals):
            raise ValueError("emir(...) bir kez ve en sonda yazılır: return giriş, çıkış, emir(...).")
        orders = prepared_orders(orders, prices.index, check_units)
        if self.timing == "gun_ici":
            return (signals[0] if len(signals) == 1 else tuple(signals)), orders
        if len(signals) == 2 and signals[1] is None:
            if not set(distances(orders)) - {"limit"}:
                raise ValueError("Çıkış None yazıldıysa emir(...) içinde stop, kar_al ya da takip olmalı.")
            signals[1] = pd.Series(False, index=prices.index)
        return tuple(signals), orders

    def signals(self, prices: pd.DataFrame, **params) -> Tuple[pd.Series, pd.Series]:
        """Giriş ve çıkış sinyallerini (mantıksal seri) hesaplar."""
        result = self._call(prices, params)
        if is_layered(result):
            raise ValueError("Strateji katman döndürüyor; giriş ve çıkış sinyali yok.")
        return self._checked_signals(self._split_orders(result, prices, True)[0], prices)

    def _checked_signals(self, result, prices: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        """Dönen (giriş, çıkış) değerlerinin tür ve uzunluk denetimi."""
        if self.timing in ("gun_ici", "gecelik"):  # tek koşul: çıkış zamanı zaten belli
            if not isinstance(result, pd.Series) or result.dtype != bool:
                example = "f.dun.close > g.dun.sma(50)" if self.timing == "gun_ici" else "f.close > g.sma(50)"
                raise ValueError(f'zaman="{self.timing}" stratejisi tek koşul döndürmelidir (çıkış yazılmaz), '
                                 f"ör. return {example}")
            result = (result, ~result)
        if not isinstance(result, (tuple, list)) or len(result) != 2:
            raise ValueError("Strateji fonksiyonu iki değer döndürmelidir: (giriş, çıkış).")

        entry, exit = result
        # Tip ve uzunluk kontrolleri
        for name, ser in [("Giriş", entry), ("Çıkış", exit)]:
            if not isinstance(ser, pd.Series):
                raise ValueError(f"{name} sinyali bir pandas Serisi olmalıdır.")
            if ser.dtype != bool:
                raise ValueError(f"{name} sinyali mantıksal (boolean) olmalıdır.")
            if len(ser) != len(prices):
                raise ValueError(f"{name} sinyali uzunluğu ({len(ser)}) fiyat verisiyle ({len(prices)}) aynı olmalıdır.")
            if not ser.index.equals(prices.index):
                raise ValueError(f"{name} sinyali indeksi fiyat verisiyle aynı olmalıdır.")

        return entry, exit

    def positions(self, prices: pd.DataFrame, **params) -> pd.Series:
        """Strateji sinyallerini pozisyon serisine (1, -1, 0) çevirir; katmanlı stratejide spot ve vadelilerin toplamı."""
        return self.outcome(prices, **params).positions

    def positions_from(self, entry: pd.Series, exit: pd.Series) -> pd.Series:
        """Hesaplanmış giriş/çıkış sinyallerinden pozisyon serisi (strateji yeniden çalıştırılmaz)."""
        sign = 1 if self.direction == "uzun" else -1

        # Giriş günü sign, çıkış günü 0; giriş öncelikli. Arada önceki korunur.
        events = np.where(entry, float(sign), np.where(exit, 0.0, np.nan))
        return pd.Series(events, index=entry.index).ffill().fillna(0.0).astype(int)


class ProxyF:
    """Fiyat sütunlarına (open, high, low, close, volume, raw_close) erişim sağlayan yardımcı.

    `f.dun.close` bir önceki işlem gününün değeridir (G-970); `lag` kaç gün geriye bakıldığıdır."""

    def __init__(self, df: pd.DataFrame, lag: int = 0):
        self._df = df
        self._lag = lag

    def _column(self, name: str) -> pd.Series:
        return self._df[name].shift(self._lag) if self._lag else self._df[name]

    @property
    def open(self): return self._column("open")
    @property
    def high(self): return self._column("high")
    @property
    def low(self): return self._column("low")
    @property
    def close(self): return self._column("close")
    @property
    def volume(self): return self._column("volume")

    @property
    def raw_close(self):
        """Düzeltilmemiş kapanış (11.12): o gün işlem gören fiyat; "fiyat 100'ü geçerse" gibi seviye kuralları için.
        Getiri ve göstergeler için f.close (temettü ve bölünmeye göre düzeltilmiş) kullanılır. Ham fiyatı hiç
        olmayan veride (endeks, eski önbellek) düzeltilmiş kapanış döner."""
        close = self._df["close"]
        if "raw_close" not in self._df.columns:
            return self.close.rename("raw_close")
        # Boş günlerde ham/düzeltilmiş oranı en yakın günden taşınır (oran bölünmeler arasında sabite yakın):
        # ham ve düzeltilmiş fiyat aynı seride karışıp sahte seviye sıçraması yapmaz.
        ratio = (self._df["raw_close"].astype(float) / close).ffill().bfill().fillna(1.0)
        raw = (close * ratio).rename("raw_close")
        return raw.shift(self._lag) if self._lag else raw

    # 08.12 çoklu zaman dilimi: f.haftalik.close, f.aylik.high … (en son biten haftanın/ayın değeri;
    # dönem bitmeden kullanılmaz, bkz. vela.indicators.timeframe)
    @property
    def haftalik(self): return ProxyF(higher_prices(self._df, "1w"), self._lag)
    @property
    def aylik(self): return ProxyF(higher_prices(self._df, "1mo"), self._lag)
    @property
    def dun(self): return ProxyF(self._df, self._lag + 1)


def _unknown_at_open(name: str) -> ValueError:
    return ValueError(f"Karar açılışta veriliyor: o günün {name} değeri henüz bilinmez. "
                      f"Bir önceki günün değeri için {name.replace('.', '.dun.', 1)} yaz.")


class OpenF:
    """Kararı açılışta verilen stratejinin fiyatları (G-970): bugünden sadece `f.open`, gerisi `f.dun`dan. Böylece kod
    günün kapanışını yanlışlıkla kullanamaz; denetimin örnek günlerine kalmaz."""

    def __init__(self, df: pd.DataFrame):
        self._df = df

    @property
    def open(self): return self._df["open"]
    @property
    def dun(self): return ProxyF(self._df).dun

    def __getattr__(self, name: str):
        if name in ("high", "low", "close", "volume", "raw_close", "haftalik", "aylik"):
            raise _unknown_at_open(f"f.{name}")
        raise AttributeError(name)


class OpenG:
    """Kararı açılışta verilen stratejinin göstergeleri (G-970): sadece dünkü değerler, `g.dun.sma(20)`."""

    def __init__(self, prices: pd.DataFrame):
        self._prices = prices

    @property
    def dun(self): return ProxyG(self._prices).dun

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        raise _unknown_at_open(f"g.{name}")


def call_arguments(defaults: Dict[str, Any], overrides: Dict[str, Any], prices: pd.DataFrame) -> tuple:
    """Kullanıcı fonksiyonunun (strateji ya da gösterge) üç girdisi: (p, f, g). `p` varsayılan parametrelerin
    üstüne verilenler; tanımlı olmayan parametre ValueError."""
    unknown = set(overrides) - set(defaults)
    if unknown:
        raise ValueError(f"Bilinmeyen parametre: {', '.join(sorted(unknown))}")
    return SimpleNamespace(**{**defaults, **overrides}), ProxyF(prices), ProxyG(prices)


class ProxyG:
    """Kayıt sistemindeki göstergelere (indicator_registry) erişim sağlayan yardımcı.

    `g.haftalik.sma(20)` ve `g.aylik.rsi(14)` göstergeyi haftalık/aylık mumlarda hesaplar; her güne en son
    biten haftanın/ayın değeri yazılır (08.12, `vela.indicators.timeframe`).
    """

    def __init__(self, prices: pd.DataFrame, timeframe: Optional[str] = None, lag: int = 0):
        self._prices = prices
        self._timeframe = timeframe
        self._lag = lag

    @property
    def haftalik(self): return ProxyG(self._prices, "1w", self._lag)
    @property
    def aylik(self): return ProxyG(self._prices, "1mo", self._lag)
    @property
    def dun(self): return ProxyG(self._prices, self._timeframe, self._lag + 1)

    def __getattr__(self, name: str):
        if name.startswith("_"):  # Python'un iç adları (kopyalama, hasattr) gösterge sayılmaz
            raise AttributeError(name)
        try:
            defn = indicator_registry.get(name)
        except ValueError:
            raise ValueError(f"Bilinmeyen gösterge: {name}")

        def compute_wrapper(*args, **kwargs):
            # Sıralı argümanları parametre adlarıyla eşle
            p_specs = list(defn.param_specs.keys())
            final_kwargs = kwargs.copy()
            for i, val in enumerate(args):
                if i < len(p_specs):
                    final_kwargs[p_specs[i]] = val

            if self._timeframe:
                res = higher_indicator(self._prices, self._timeframe, name, **final_kwargs)
            else:
                res = indicator_registry.compute(name, self._prices, **final_kwargs)
            if self._lag:
                res = res.shift(self._lag)
            # Tek çıktılı gösterge seri, çok çıktılı tablo döndürür
            if len(defn.outputs) == 1:
                return res.iloc[:, 0]
            return res

        return compute_wrapper


def compile_strategy(code: str) -> PythonStrategy:
    """Metin halindeki kodu derleyip PythonStrategy nesnesi üretir."""
    collected = []

    def strateji(ad: str, parametreler: Optional[Dict] = None, yon: str = "uzun",
                 zaman: str = "kapanis"):
        def decorator(f):
            collected.append((ad, f, check_params(parametreler or {}), yon, zaman))
            return f
        return decorator

    from vela.strategies.sandbox import safe_globals  # G-907: kısıtlı yerleşikler

    env = safe_globals(strateji=strateji, pd=facade("pandas"), np=facade("numpy"), emir=emir, **CODE_NAMES)

    try:
        exec(code, env)
    except SyntaxError as exc:
        raise ValueError(f"Sözdizimi hatası: satır {exc.lineno}")
    except Exception as exc:
        raise ValueError(f"Kod derlenirken hata: {exc}")

    if not collected:
        raise ValueError("@strateji ile işaretli bir fonksiyon bulunamadı.")
    if len(collected) > 1:
        raise ValueError("Birden fazla @strateji fonksiyonu tanımlanamaz. Sadece bir tane tanımlanabilir.")

    name, func, params, direction, timing = collected[0]
    if direction not in ("uzun", "kisa"):
        raise ValueError(f'yon "uzun" ya da "kisa" olmalı, "{direction}" yazılmış.')
    if timing not in TIMINGS:
        raise ValueError(f'zaman şunlardan biri olmalı: {", ".join(TIMINGS)}; "{timing}" yazılmış.')
    return PythonStrategy(name, func, params, direction, timing, code)


RARE_SHARE, RARE_CUTS, MAX_RARE_CUTS = 0.25, 10, 20


def rare_cuts(states: List[np.ndarray], start: int) -> List[int]:
    """Seyrek sinyalin olduğu günlerde ek kesimler (G-1064). `states`: gün başına doğru/yanlış diziler.

    Eşit aralıklı 20 kesim, günlerin en az dörtte birinde olan bir durumu neredeyse hep yakalar (kaçırma olasılığı
    0,75^20 = %0,3). Daha seyrek olanı (ör. "yarın %3 yükselecekse al") kaçırabilir: o günlerin en çok 10'unda veri
    kesilip o günün sinyaline yeniden bakılır. `start`'tan önce kesilmez: kısa veride göstergelerin ısınması ve ham
    fiyatın başlamamış olması dürüst kodu da farklı gösterir."""
    cuts: set[int] = set()
    for state in states:
        state = np.asarray(state, dtype=bool)[start:]
        days = np.flatnonzero(state if 2 * state.sum() <= len(state) else ~state)
        if len(days) and len(days) < RARE_SHARE * len(state):
            cuts.update((days[np.unique(np.linspace(0, len(days) - 1, RARE_CUTS, dtype=int))] + start + 1).tolist())
    ordered = sorted(cuts)
    if len(ordered) > MAX_RARE_CUTS:  # çok çıktılı gösterge: süre sınırına takılmasın
        ordered = [ordered[i] for i in np.linspace(0, len(ordered) - 1, MAX_RARE_CUTS, dtype=int)]
    return ordered


CHANGE_CUTS, CHANGE_HORIZONS = 5, (1, 5)


def change_cuts(held: np.ndarray, prices: pd.DataFrame, start: int) -> List[int]:
    """Pozisyonun değiştiği günlerden, ardından en büyük fiyat hareketi gelenlerde ek kesimler (G-1091).

    Sık bir sinyalin içine gizlenmiş seyrek bakış ("trend varken, yarın %3 düşecekse çık") giriş ve çıkış durumlarını
    sık bırakır, `rare_cuts` görmez. Geleceğe bakan kod en çok, sonrasında büyük hareket olan günde pozisyon değiştirir:
    değişim günleri ertesi günün ve sonraki 5 günün mutlak getirisine göre sıralanır, her birinden en büyük 5'inde
    veri kesilip o günün sinyaline yeniden bakılır. Dürüst kodda bu kesimler fark göstermez."""
    if "close" not in prices.columns:
        return []
    changed = np.flatnonzero(held[1:] != held[:-1]) + 1
    changed = changed[changed >= start]
    close = prices["close"].to_numpy(dtype=float)
    cuts: set[int] = set()
    for horizon in CHANGE_HORIZONS:
        days = changed[changed + horizon < len(close)]
        with np.errstate(divide="ignore", invalid="ignore"):
            move = np.nan_to_num(np.abs(close[days + horizon] / close[days] - 1), nan=0.0, posinf=0.0)
        cuts.update((days[np.argsort(-move, kind="stable")[:CHANGE_CUTS]] + 1).tolist())
    return sorted(cuts)


FORWARD_CALLS = ("shift", "pct_change", "diff")
SUSPECT_CUTS, MAX_SUSPECT_CUTS, MAX_HORIZONS = 10, 30, 2


def peek_horizons(code: str) -> List[int]:
    """Kodda açıkça ileri kaydırma var mı: `shift(-N)`, `pct_change(-N)`, `diff(-N)` için N, `center=True` için 5.
    Kanıt değildir (kaydırma sonra geri alınmış olabilir); yalnız denetimin nereye daha sık bakacağını seçer."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return []
    found: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if any(k.arg == "center" and isinstance(k.value, ast.Constant) and k.value.value is True for k in node.keywords):
            found.add(5)
        if isinstance(node.func, ast.Attribute) and node.func.attr in FORWARD_CALLS:
            for value in [*node.args[:1], *(k.value for k in node.keywords if k.arg == "periods")]:
                if (isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.USub)
                        and isinstance(value.operand, ast.Constant) and isinstance(value.operand.value, (int, float))):
                    found.add(max(int(value.operand.value), 1))
    return sorted(found)[:MAX_HORIZONS]


def suspect_cuts(code: str, held: np.ndarray, prices: pd.DataFrame, start: int) -> List[int]:
    """Kodda ileri kaydırma varsa daha sık bakılır (G-1091): pozisyonu değiştirmeyen bakış ("yarın %3 yükselecekse
    çıkma") değişim günlerinde görünmez. Kaydırmanın her uzaklığı için, ardından en büyük yükseliş ve en büyük düşüş
    gelen 10'ar günde (pozisyon değişsin değişmesin) ve değişim günlerinden eşit aralıklı 10'unda veri kesilir. Kaydırması olmayan kod
    ek çalıştırma ödemez."""
    horizons = peek_horizons(code)
    if not horizons or "close" not in prices.columns:
        return []
    close = prices["close"].to_numpy(dtype=float)
    cuts: set[int] = set()
    for horizon in horizons:
        days = np.arange(start, max(len(close) - horizon, start))
        with np.errstate(divide="ignore", invalid="ignore"):
            move = np.nan_to_num(close[days + horizon] / close[days] - 1, nan=0.0, posinf=0.0, neginf=0.0)
        for signed in (move, -move):  # en büyük yükselişler ve düşüşler ayrı ayrı; aynı olayın komşu günleri bir kez
            picked: List[int] = []
            for at in np.argsort(-signed, kind="stable"):
                if len(picked) == SUSPECT_CUTS or signed[at] <= 0:
                    break
                if all(abs(int(days[at]) - other) > horizon for other in picked):
                    picked.append(int(days[at]))
            cuts.update(day + 1 for day in picked)
    changed = np.flatnonzero(held[1:] != held[:-1]) + 1
    changed = changed[changed >= start]
    if len(changed):
        cuts.update((changed[np.unique(np.linspace(0, len(changed) - 1, SUSPECT_CUTS, dtype=int))] + 1).tolist())
    ordered = sorted(cuts)
    if len(ordered) > MAX_SUSPECT_CUTS:
        ordered = [ordered[i] for i in np.linspace(0, len(ordered) - 1, MAX_SUSPECT_CUTS, dtype=int)]
    return ordered


def _differs(part: pd.Series, full: pd.Series) -> np.ndarray:
    """Kesilmiş verideki değer tam veridekinden farklı mı; ondalıklı hedeflerde yuvarlama farkı sayılmaz."""
    if part.dtype == float and full.dtype == float:
        return ~np.isclose(part.to_numpy(), full.to_numpy(), rtol=1e-9, atol=1e-12, equal_nan=True)
    return (part != full).to_numpy()


def lookahead_dates(
    strategy: PythonStrategy, prices: pd.DataFrame, cuts: Optional[List[int]] = None, **params
) -> List[pd.Timestamp]:
    """Geleceğe bakma (look-ahead) hatasını tespit eder.

    Sınır: "seyrek koşul ve yarın düşmeyecekse" gibi, kesilen veride sinyali fazladan açan kod seyrekse
    ya da sinyalin hepsi verinin ilk %30'undaysa kaçabilir."""
    n = len(prices)
    automatic, start = cuts is None, 0
    if cuts is None:
        if n < 5:
            cuts = [n]
        else:
            start = int(n * 0.3)
            # 30% ile 100% arası 20 nokta
            cuts = np.unique(np.linspace(start, n, 20, dtype=int)).tolist()
            if n not in cuts:
                cuts.append(n)

    # Strateji tam veride ve her kesimde bir kez çalışır (G-245); pozisyon sinyallerden türetilir.
    full = strategy._outcome(prices, params, check_units=False)  # birim kuralı asıl çalıştırmada uygulanır

    if automatic and n >= 5:
        # Katmanlı stratejide opsiyonun adedi de pozisyondur: değişim günleri bütün hedeflerin toplamından
        held = (full.positions if full.legs is None else sum(leg.target * (1.0 if leg.kind != OPTION else 0.37)
                                                             for leg in full.legs)).to_numpy()
        cuts = sorted({*cuts, *rare_cuts(full.states, start), *change_cuts(held, prices, start)})
        # Kodda ileri kaydırma varsa ve buraya kadarki kesimler bir şey bulmadıysa daha sık bakılır (ikinci tur)
        later = [cut for cut in suspect_cuts(strategy.code, held, prices, start) if cut not in cuts]
    else:
        later = []

    diff_days = set()
    for cut in [*cuts, None, *later]:
        if cut is None:
            if diff_days:
                break
            continue
        if cut == 0: continue
        part_prices = prices.iloc[:cut]
        try:
            part = strategy._outcome(part_prices, params, check_units=False)
            if len(part.checked) != len(full.checked):
                raise ValueError("Katman sayısı veriye göre değişiyor.")
            # Sinyaller, pozisyonlar ve katman hedefleri karşılaştırılır
            for part_series, full_series in zip(part.checked, full.checked):
                diff_days.update(part_prices.index[_differs(part_series, full_series.iloc[:cut])])
        except Exception:
            # Kesilmiş veride çalışamayan strateji denetlenemez; geçmek, geleceğe bakanı (ör. f.close.iloc[299])
            # gizlerdi. Kesimin son günü bulgu sayılır (inceleme, 30.11).
            diff_days.add(part_prices.index[-1])

    return sorted(list(diff_days))
