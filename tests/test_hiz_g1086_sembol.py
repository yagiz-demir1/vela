"""G-1086 (7. hız turu, 9. parça): sembol bilgisi sorgusu dosyanın durumuna çağrı başına bir kez bakar.

Ölçüm (23.12.2026): toplu testte `symbols.get_symbol` ve kardeşleri sembol başına ~20 kez çağrılır (BIST 30'da
1.774 çağrı). Liste bellekte tutulur, ama her çağrı dosyanın yerinde olup olmadığına iki kez bakıyor, durumunu bir
kez daha soruyor ve yolun gerçek adını çözüyordu (yolun her parçası için bir sorgu daha): çağrı başına 23 µs.

Ölçülenler:

1. Cevaplar eski yolla aynı: varsayılan dosya, ortam değişkeni, metin / yol nesnesi, göreli yol, kısayol (symlink).
2. Dosya yoksa ya da yol dosya değilse eski yolla aynı hata (aynı ileti); varsayılan dosya yoksa çalışma
   klasöründeki `veri/semboller.csv` okunur.
3. Güncellenen liste hemen görünür: dosya yeniden yazılınca, yerine başka dosya konunca, kısayol başka dosyaya
   çevrilince, çalışma klasörü ya da ortam değişkeni değişince (boyut ve değişme zamanı aynı kalsa bile).
4. Çağrı başına tek dosya durumu sorgusu (önce en az 2); dosya değişmedikçe yeniden okunmaz.

Eski yol bu dosyada referans olarak durur (`reference_cached`: G-1086 öncesi `_cached` ve `_resolve_path`).
"""

import os
from pathlib import Path

import pandas as pd
import pytest

from vela.data import symbols
from vela.data.symbols import display_name, get_symbol, load_symbols, select_symbols

HEADER = "symbol,name,group,exchange,currency,asset_class,sector,indices,timezone\n"
_REFERENCE_CACHE: dict[tuple, tuple[pd.DataFrame, dict[str, dict]]] = {}


def reference_resolve_path(path) -> Path:
    """G-1086 öncesi: dosyanın yerinde olup olmadığına bakarak yolu seçer."""
    if path is None:
        path = os.environ.get("VELA_SEMBOL_DOSYASI")
    if path is None:
        if symbols._REPO_SYMBOLS_FILE.is_file():
            path = symbols._REPO_SYMBOLS_FILE
        else:
            path = Path("veri") / "semboller.csv"
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Sembol dosyası bulunamadı: {path}")
    return path


def reference_cached(path) -> tuple[pd.DataFrame, dict[str, dict]]:
    """G-1086 öncesi: anahtar yolun gerçek adı, değişme zamanı ve boyut."""
    resolved = reference_resolve_path(path)
    stat = resolved.stat()
    key = (str(resolved.resolve()), stat.st_mtime_ns, stat.st_size)
    hit = _REFERENCE_CACHE.get(key)
    if hit is None:
        df = symbols._read_symbols(resolved)
        hit = (df, {row["symbol"]: row for row in df.to_dict("records")})
        _REFERENCE_CACHE.clear()
        _REFERENCE_CACHE[key] = hit
    return hit


def reference_get_symbol(symbol, path=None) -> dict:
    row = reference_cached(path)[1].get(symbol)
    if row is None:
        raise KeyError(f"Sembol bulunamadı: {symbol}")
    return {**row, "indices": list(row["indices"])}


def write_list(path: Path, names: dict[str, str], stamp: int | None = None) -> Path:
    """Küçük bir sembol dosyası: sembol → ad. `stamp` verilirse değişme zamanı ona çekilir (nanosaniye)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = "".join(f"{symbol},{name},BIST,BIST,TRY,hisse,Banka,BIST30;BIST100,Europe/Istanbul\n"
                   for symbol, name in names.items())
    path.write_text(HEADER + rows, encoding="utf-8")
    if stamp is not None:
        os.utime(path, ns=(stamp, stamp))
    return path


def outcome(read, *args):
    try:
        return "sonuc", read(*args)
    except Exception as error:  # noqa: BLE001 (eski yol hangi hatayı verdiyse yeni yol da onu vermeli)
        return "hata", type(error), str(error)


@pytest.fixture(autouse=True)
def fresh_reference():
    _REFERENCE_CACHE.clear()
    yield
    _REFERENCE_CACHE.clear()


# ---------- 1. Cevaplar aynı ----------

def test_default_file_gives_the_same_rows_as_before():
    table = load_symbols()
    assert len(table) > 1000
    for symbol in list(table["symbol"][::37]) + ["GARAN.IS", "^GSPC", "SAP.DE"]:
        assert get_symbol(symbol) == reference_get_symbol(symbol)
    pd.testing.assert_frame_equal(table, reference_cached(None)[0])
    assert outcome(get_symbol, "YOK.YOK") == outcome(reference_get_symbol, "YOK.YOK")
    assert display_name("GARAN.IS") == reference_get_symbol("GARAN.IS")["name"] and display_name("YOK.YOK") == "YOK.YOK"
    assert select_symbols(index="BIST30") == [s for s, tags in zip(table["symbol"], table["indices"]) if "BIST30" in tags]


@pytest.mark.parametrize("how", ["metin", "yol nesnesi", "ortam degiskeni", "goreli yol", "kisayol", "kisayol klasor"])
def test_every_way_of_naming_the_file_gives_the_same_rows_as_before(how, tmp_path, monkeypatch):
    file = write_list(tmp_path / "liste" / "semboller.csv", {"AAA.IS": "Bir", "BBB.IS": "İki"})
    given: str | Path | None
    if how == "metin":
        given = str(file)
    elif how == "yol nesnesi":
        given = file
    elif how == "ortam degiskeni":
        monkeypatch.setenv("VELA_SEMBOL_DOSYASI", str(file))
        given = None
    elif how == "goreli yol":
        monkeypatch.chdir(tmp_path)
        given = os.path.join("liste", "semboller.csv")
    elif how == "kisayol":
        given = tmp_path / "kisayol.csv"
        given.symlink_to(file)
    else:
        (tmp_path / "kisa").symlink_to(file.parent, target_is_directory=True)
        given = tmp_path / "kisa" / "semboller.csv"
    for _ in range(2):  # ikinci çağrı bellekten
        assert get_symbol("BBB.IS", given) == reference_get_symbol("BBB.IS", given)
        assert get_symbol("BBB.IS", given)["name"] == "İki"
        pd.testing.assert_frame_equal(load_symbols(given), reference_cached(given)[0])
        assert select_symbols(index="BIST30", path=given) == ["AAA.IS", "BBB.IS"]


def test_returned_row_is_a_copy_each_time(tmp_path):
    file = write_list(tmp_path / "semboller.csv", {"AAA.IS": "Bir"})
    row = get_symbol("AAA.IS", file)
    row["name"] = "değişti"
    row["indices"].append("YENI")
    assert get_symbol("AAA.IS", file) == {**reference_get_symbol("AAA.IS", file)} and get_symbol("AAA.IS", file)["name"] == "Bir"


# ---------- 2. Dosya yoksa ----------

def bad_paths(tmp_path: Path) -> dict[str, object]:
    return {
        "olmayan dosya": tmp_path / "yok.csv",
        "olmayan klasor": tmp_path / "yok" / "semboller.csv",
        "klasor": tmp_path,
        "bos metin": "",
        "dosyanin altinda yol": tmp_path / "var.csv" / "alt.csv",
        "bos karakterli yol": "liste\x00.csv",
        "bayt yol": os.fsencode(tmp_path / "var.csv"),
        "sayi": 5,
    }


@pytest.mark.parametrize("name", list(bad_paths(Path("."))))
def test_missing_or_wrong_file_gives_the_same_error_as_before(name, tmp_path):
    write_list(tmp_path / "var.csv", {"AAA.IS": "Bir"})
    given = bad_paths(tmp_path)[name]
    new, old = outcome(get_symbol, "AAA.IS", given), outcome(reference_get_symbol, "AAA.IS", given)
    assert old[0] == "hata" and new == old


def test_open_file_number_is_refused_as_before(tmp_path):
    """Açık dosyanın numarası yol sayılmaz (durumu sorulabilse de): eski yolla aynı hata."""
    number = os.open(write_list(tmp_path / "var.csv", {"AAA.IS": "Bir"}), os.O_RDONLY)
    try:
        new, old = outcome(get_symbol, "AAA.IS", number), outcome(reference_get_symbol, "AAA.IS", number)
    finally:
        os.close(number)
    assert old[:2] == ("hata", TypeError) and new == old


def test_missing_file_named_by_the_environment_gives_the_same_error(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_SEMBOL_DOSYASI", str(tmp_path / "yok.csv"))
    new, old = outcome(get_symbol, "AAA.IS"), outcome(reference_get_symbol, "AAA.IS")
    assert old[:2] == ("hata", FileNotFoundError) and new == old and "Sembol dosyası bulunamadı" in new[2]


def test_without_the_default_file_the_working_folder_file_is_read(tmp_path, monkeypatch):
    monkeypatch.delenv("VELA_SEMBOL_DOSYASI", raising=False)
    monkeypatch.setattr(symbols, "_REPO_SYMBOLS_FILE", tmp_path / "depo" / "veri" / "semboller.csv")
    monkeypatch.chdir(tmp_path)
    new, old = outcome(get_symbol, "AAA.IS"), outcome(reference_get_symbol, "AAA.IS")
    assert old[:2] == ("hata", FileNotFoundError) and new == old  # ikisi de yok
    write_list(tmp_path / "veri" / "semboller.csv", {"AAA.IS": "Çalışma klasörü"})
    assert get_symbol("AAA.IS") == reference_get_symbol("AAA.IS") and get_symbol("AAA.IS")["name"] == "Çalışma klasörü"
    write_list(tmp_path / "depo" / "veri" / "semboller.csv", {"AAA.IS": "Depo"})  # varsayılan dosya gelince o okunur
    assert get_symbol("AAA.IS") == reference_get_symbol("AAA.IS") and get_symbol("AAA.IS")["name"] == "Depo"


def test_file_that_disappears_is_noticed_at_once(tmp_path):
    file = write_list(tmp_path / "semboller.csv", {"AAA.IS": "Bir"})
    assert get_symbol("AAA.IS", file)["name"] == "Bir"
    file.unlink()
    new, old = outcome(get_symbol, "AAA.IS", file), outcome(reference_get_symbol, "AAA.IS", file)
    assert old[:2] == ("hata", FileNotFoundError) and new == old


# ---------- 3. Güncellenen liste hemen görünür ----------

STAMP = 1_700_000_000_000_000_000  # iki dosyaya aynı değişme zamanı vermek için


def test_rewritten_file_is_seen_on_the_next_call(tmp_path):
    file = write_list(tmp_path / "semboller.csv", {"AAA.IS": "Bir"})
    assert get_symbol("AAA.IS", file)["name"] == "Bir"
    write_list(file, {"AAA.IS": "Bir", "BBB.IS": "Yeni gelen"})
    assert get_symbol("BBB.IS", file)["name"] == "Yeni gelen"
    assert list(load_symbols(file)["symbol"]) == ["AAA.IS", "BBB.IS"] and select_symbols(path=file) == ["AAA.IS", "BBB.IS"]
    write_list(file, {"AAA.IS": "Adı değişti"})
    assert get_symbol("AAA.IS", file)["name"] == "Adı değişti" and outcome(get_symbol, "BBB.IS", file)[1] is KeyError


def test_rewrite_that_changes_only_the_time_or_only_the_size_is_seen(tmp_path):
    file = write_list(tmp_path / "semboller.csv", {"AAA.IS": "Birinci"}, STAMP)
    assert get_symbol("AAA.IS", file)["name"] == "Birinci"
    write_list(file, {"AAA.IS": "Ikincii"}, STAMP + 10**9)  # aynı boyut, sonraki saniye
    assert get_symbol("AAA.IS", file)["name"] == "Ikincii"
    write_list(file, {"AAA.IS": "Uzun bir ad"}, STAMP + 10**9)  # aynı değişme zamanı, başka boyut
    assert get_symbol("AAA.IS", file)["name"] == "Uzun bir ad"


def test_replaced_file_is_seen_on_the_next_call(tmp_path):
    """Güncelleme dosyayı geçici dosyadan yerine koyar (`os.replace`): yeni liste hemen okunur."""
    file = write_list(tmp_path / "semboller.csv", {"AAA.IS": "Eski"})
    assert get_symbol("AAA.IS", file)["name"] == "Eski"
    os.replace(write_list(tmp_path / "gecici.csv", {"AAA.IS": "Yeni", "CCC.IS": "Üç"}), file)
    assert get_symbol("AAA.IS", file)["name"] == "Yeni" and get_symbol("CCC.IS", file)["name"] == "Üç"


def test_two_files_of_the_same_size_and_time_are_not_mixed_up(tmp_path, monkeypatch):
    one = write_list(tmp_path / "bir" / "semboller.csv", {"AAA.IS": "Birinci"}, STAMP)
    two = write_list(tmp_path / "iki" / "semboller.csv", {"AAA.IS": "Ikincii"}, STAMP)
    assert one.stat().st_size == two.stat().st_size and one.stat().st_mtime_ns == two.stat().st_mtime_ns
    for _ in range(2):
        assert get_symbol("AAA.IS", one)["name"] == "Birinci" and get_symbol("AAA.IS", str(two))["name"] == "Ikincii"
    # ortam değişkeni başka dosyaya çevrilince
    monkeypatch.setenv("VELA_SEMBOL_DOSYASI", str(one))
    assert get_symbol("AAA.IS")["name"] == "Birinci"
    monkeypatch.setenv("VELA_SEMBOL_DOSYASI", str(two))
    assert get_symbol("AAA.IS")["name"] == "Ikincii"
    # göreli yol: çalışma klasörü değişince
    monkeypatch.chdir(tmp_path / "bir")
    assert get_symbol("AAA.IS", "semboller.csv")["name"] == "Birinci"
    monkeypatch.chdir(tmp_path / "iki")
    assert get_symbol("AAA.IS", "semboller.csv")["name"] == "Ikincii"
    assert get_symbol("AAA.IS", Path("semboller.csv")) == reference_get_symbol("AAA.IS", Path("semboller.csv"))


def test_shortcut_turned_to_another_file_is_seen_on_the_next_call(tmp_path):
    one = write_list(tmp_path / "bir.csv", {"AAA.IS": "Birinci"}, STAMP)
    two = write_list(tmp_path / "iki.csv", {"AAA.IS": "Ikincii"}, STAMP)
    link = tmp_path / "semboller.csv"
    link.symlink_to(one)
    assert get_symbol("AAA.IS", link)["name"] == "Birinci"
    link.unlink()
    link.symlink_to(two)  # aynı ad, aynı boyut, aynı değişme zamanı; başka dosya
    assert get_symbol("AAA.IS", link)["name"] == "Ikincii" == reference_get_symbol("AAA.IS", link)["name"]


def test_working_folder_change_is_seen_even_where_files_have_no_identity(tmp_path, monkeypatch):
    """Dosya kimliği vermeyen disklerde (kimlik 0) göreli yol yine tam yoluyla ayırt edilir."""
    write_list(tmp_path / "bir" / "semboller.csv", {"AAA.IS": "Birinci"}, STAMP)
    write_list(tmp_path / "iki" / "semboller.csv", {"AAA.IS": "Ikincii"}, STAMP)
    real = os.stat

    def without_identity(*args, **kwargs):
        state = list(real(*args, **kwargs))
        state[1] = state[2] = 0  # st_ino, st_dev
        return os.stat_result(state)

    monkeypatch.setattr(os, "stat", without_identity)
    monkeypatch.chdir(tmp_path / "bir")
    assert get_symbol("AAA.IS", "semboller.csv")["name"] == "Birinci"
    monkeypatch.chdir(tmp_path / "iki")
    assert get_symbol("AAA.IS", "semboller.csv")["name"] == "Ikincii"
    assert get_symbol("AAA.IS", str(tmp_path / "bir" / "semboller.csv"))["name"] == "Birinci"


def test_path_through_a_shortcut_folder_and_back_reads_the_file_the_system_names(tmp_path):
    """`kisa/../semboller.csv`: kısayolun gösterdiği klasörün üstündeki dosya okunur (yol yazıyla sadeleştirilmez)."""
    write_list(tmp_path / "semboller.csv", {"AAA.IS": "Yakındaki"})
    write_list(tmp_path / "uzak" / "semboller.csv", {"AAA.IS": "Uzaktaki"})
    (tmp_path / "uzak" / "alt").mkdir()
    (tmp_path / "kisa").symlink_to(tmp_path / "uzak" / "alt", target_is_directory=True)
    given = os.path.join(str(tmp_path), "kisa", "..", "semboller.csv")
    assert get_symbol("AAA.IS", given) == reference_get_symbol("AAA.IS", given) and get_symbol("AAA.IS", given)["name"] == "Uzaktaki"


# ---------- 4. Yapılan iş ----------

def file_queries(run, monkeypatch) -> int:
    """`run` çalışırken dosya durumu kaç kez soruldu (`os.stat` ve `os.lstat`)."""
    seen = []
    with monkeypatch.context() as patch:
        for name in ("stat", "lstat"):
            real = getattr(os, name)

            def counting(*args, _real=real, **kwargs):
                seen.append(args[0])
                return _real(*args, **kwargs)

            patch.setattr(os, name, counting)
        run()
    return len(seen)


@pytest.mark.parametrize("how", ["varsayilan", "ortam degiskeni", "yol"])
def test_each_call_asks_the_file_state_once(how, tmp_path, monkeypatch):
    calls = 50
    if how == "varsayilan":
        monkeypatch.delenv("VELA_SEMBOL_DOSYASI", raising=False)
        symbol, given = "GARAN.IS", None
    else:
        file = write_list(tmp_path / "semboller.csv", {"AAA.IS": "Bir"})
        symbol, given = "AAA.IS", str(file)
        if how == "ortam degiskeni":
            monkeypatch.setenv("VELA_SEMBOL_DOSYASI", str(file))
            given = None
    get_symbol(symbol, given), reference_get_symbol(symbol, given)  # bellek dolsun
    new = file_queries(lambda: [get_symbol(symbol, given) for _ in range(calls)], monkeypatch)
    old = file_queries(lambda: [reference_get_symbol(symbol, given) for _ in range(calls)], monkeypatch)
    assert new == calls  # her çağrıda bir kez: değişen dosya hemen görülür, fazlası sorulmaz
    assert old >= 2 * calls


def test_unchanged_file_is_not_read_again(tmp_path, monkeypatch):
    file = write_list(tmp_path / "semboller.csv", {"AAA.IS": "Bir"})
    reads = []
    real = symbols._read_symbols
    monkeypatch.setattr(symbols, "_read_symbols", lambda path: reads.append(path) or real(path))
    for _ in range(20):
        get_symbol("AAA.IS", file), display_name("AAA.IS", file), select_symbols(path=file), load_symbols(file)
    assert len(reads) == 1
    write_list(file, {"AAA.IS": "Bir", "BBB.IS": "İki"})
    for _ in range(20):
        get_symbol("BBB.IS", file)
    assert len(reads) == 2
