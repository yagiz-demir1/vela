"""Masaüstü başlatıcısı (Velmast.exe): veri klasörü, ortam ayarları, port seçimi ve kendi kendini deneme."""

import os
from pathlib import Path

import pytest

from vela.web import masaustu


def test_data_folder_is_under_localappdata_on_windows(tmp_path):
    assert masaustu.data_dir({"LOCALAPPDATA": str(tmp_path)}, home=Path("/ev")) == tmp_path / "Velmast"
    assert masaustu.data_dir({}, home=tmp_path) == tmp_path / ".local" / "share" / "Velmast"


def test_environment_points_every_relative_path_to_the_data_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bundle = tmp_path / "paket"
    (bundle / "veri").mkdir(parents=True)
    (bundle / "veri" / "semboller.csv").write_text("x", encoding="utf-8")
    env: dict[str, str] = {}
    data = tmp_path / "veri-klasoru"
    masaustu.prepare_environment(data, bundle, env)
    assert data.is_dir() and Path.cwd() == data  # .cache/…, veri/izleme_listeleri.json buraya yazılır
    assert env["VELA_DEPO_DIR"] == str(data / "depo")
    assert env["VELA_CACHE_DIR"] == str(data / "fiyatlar")
    assert env["VELA_SEMBOL_DOSYASI"] == str(bundle / "veri" / "semboller.csv")
    assert env["VELA_UYELIK_DOSYASI"] == str(bundle / "veri" / "endeks_degisiklikleri.csv")


def test_user_settings_are_not_overwritten_and_source_checkout_uses_repo_symbols(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    env = {"VELA_DEPO_DIR": "D:/benim/depom"}
    masaustu.prepare_environment(tmp_path / "v", None, env)
    assert env["VELA_DEPO_DIR"] == "D:/benim/depom"
    assert "VELA_SEMBOL_DOSYASI" not in env  # paket değilse depodaki veri/semboller.csv


def test_port_choice_prefers_a_running_copy_then_the_first_free_port():
    ports = range(8000, 8004)
    assert masaustu.choose_port(ports, is_free=lambda p: p >= 8002, is_ours=lambda p: p == 8001) == (8001, True)
    assert masaustu.choose_port(ports, is_free=lambda p: p >= 8002, is_ours=lambda p: False) == (8002, False)
    with pytest.raises(RuntimeError, match="boş port"):
        masaustu.choose_port(ports, is_free=lambda p: False, is_ours=lambda p: False)


def test_self_test_starts_the_server_and_checks_page_and_api(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    for key in ("VELA_DEPO_DIR", "VELA_CACHE_DIR", "VELA_FAIZ_DIR"):  # faiz: depodaki gerçek veri/faiz (06.12)
        monkeypatch.delenv(key, raising=False)
    monkeypatch.chdir(tmp_path)
    assert masaustu.main(["--test"]) == 0
    assert (tmp_path / "Velmast").is_dir()
    os.chdir(tmp_path)  # başka testler etkilenmesin


def test_app_window_uses_chrome_then_edge_on_windows():
    env = {"ProgramFiles": r"C:\PF", "ProgramFiles(x86)": r"C:\PF86", "LOCALAPPDATA": r"C:\LA"}
    edge = r"C:\PF86\Microsoft\Edge\Application\msedge.exe"
    chrome = r"C:\LA\Google\Chrome\Application\chrome.exe"
    url = "http://127.0.0.1:8000/"
    both = masaustu.app_window_command(url, "win32", env, exists=lambda p: p in (edge, chrome))
    assert both == [chrome, f"--app={url}"]
    assert masaustu.app_window_command(url, "win32", env, exists=lambda p: p == edge) == [edge, f"--app={url}"]
    assert masaustu.app_window_command(url, "win32", env, exists=lambda p: False) is None
    assert masaustu.app_window_command(url, "linux", env, exists=lambda p: True) is None


def _pyarrow_left_out() -> list[str]:
    """Kancanın (araclar/pyinstaller_hooks/hook-pyarrow.py) programa almadığı modüller; PyInstaller yüklemeden okunur."""
    import ast

    path = Path(__file__).resolve().parents[1] / "araclar" / "pyinstaller_hooks" / "hook-pyarrow.py"
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "LEFT_OUT":
            return list(ast.literal_eval(node.value))
    raise AssertionError("LEFT_OUT bulunamadı")


def test_pyarrow_hook_leaves_out_flight_s3_and_build_files():
    """11.12 ölçümü: Flight 15 MB, S3 4 MB, .lib 7 MB, başlıklar 5 MB; Parquet'in parçaları kalır (G-181)."""
    import importlib.util
    import sys
    import types

    left_out = _pyarrow_left_out()
    assert {"pyarrow.flight", "pyarrow._flight", "pyarrow._s3fs", "pyarrow.orc"} <= set(left_out)
    assert not {"pyarrow.parquet", "pyarrow._parquet", "pyarrow.dataset", "pyarrow.fs", "pyarrow.lib"} & set(left_out)
    # Süzgeç fonksiyonları, PyInstaller kurulu olmadan sahte modülle denenir.
    fake = types.ModuleType("PyInstaller.utils.hooks")
    fake.collect_data_files = fake.collect_dynamic_libs = lambda *a, **k: []
    fake.collect_submodules = lambda *a, **k: []
    saved = {name: sys.modules.get(name) for name in ("PyInstaller", "PyInstaller.utils", "PyInstaller.utils.hooks")}
    sys.modules.update({"PyInstaller": types.ModuleType("PyInstaller"),
                        "PyInstaller.utils": types.ModuleType("PyInstaller.utils"), "PyInstaller.utils.hooks": fake})
    try:
        path = Path(__file__).resolve().parents[1] / "araclar" / "pyinstaller_hooks" / "hook-pyarrow.py"
        spec = importlib.util.spec_from_file_location("hook_pyarrow", path)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
    base = r"C:\py\Lib\site-packages\pyarrow"
    for dropped in ("arrow_flight.dll", "arrow_s3.dll", "_flight.cp312-win_amd64.pyd", "_s3fs.cp312-win_amd64.pyd",
                    "arrow.lib", "parquet.lib", r"include\arrow\type.h", "_dataset.pyx", "table.pxi",
                    r"tests\data\orc\x.jsn.gz"):
        assert not hook.kept_file(base + "\\" + dropped), dropped
    for kept in ("arrow.dll", "parquet.dll", "arrow_substrait.dll", "arrow_dataset.dll", "arrow_acero.dll",
                 "arrow_python.dll", "lib.cp312-win_amd64.pyd", "_parquet.cp312-win_amd64.pyd",
                 "_dataset_parquet.cp312-win_amd64.pyd", "_fs.cp312-win_amd64.pyd", "_compute.cp312-win_amd64.pyd"):
        assert hook.kept_file(base + "\\" + kept), kept
    assert hook.left_out_module("pyarrow.libarrow_python_flight") and not hook.left_out_module("pyarrow.parquet.core")


def _build_script():
    import importlib.util

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("exe_olustur", root / "araclar" / "exe_olustur.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_script_bundles_page_files_and_symbols_and_leaves_out_streamlit():
    args = _build_script().pyinstaller_args()
    data = [args[i + 1] for i, a in enumerate(args) if a == "--add-data"]
    sources = [Path(d.rsplit(os.pathsep, 1)[0]) for d in data]
    built = {"surum.json"}  # derleme sırasında yazılır (write_version)
    assert all(source.exists() for source in sources if source.name not in built), sources
    assert {source.name for source in sources} == {"static", "semboller.csv", "endeks_degisiklikleri.csv", "surum.json",
                                                  "faiz", "makro", "jeopolitik", "bildirimler",  # jeopolitik: G-427
                                                  "bilanco_gunleri.csv"}
    assert (sources[0] / "index.html").exists() or (sources[1] / "index.html").exists()
    excluded = {args[i + 1] for i, a in enumerate(args) if a == "--exclude-module"}
    assert {"streamlit", "plotly", "duckdb"} <= excluded  # duckdb: G-181, kullanılmıyor (45 MB)
    hooks = Path(args[args.index("--additional-hooks-dir") + 1])
    assert (hooks / "hook-pyarrow.py").is_file()  # pyarrow'un sadece Parquet parçaları (G-181)
    assert args[0].endswith("masaustu.py") and "--onefile" in args
    # Uygulama gibi (06.12): siyah pencere yok, açılırken logo.
    assert "--windowed" in args and "--console" not in args
    assert Path(args[args.index("--splash") + 1]).is_file()


def test_build_writes_the_release_tag_into_the_program(tmp_path, monkeypatch):
    module = _build_script()
    monkeypatch.setattr(module, "VERSION_FILE", tmp_path / "surum.json")
    info = module.write_version({"VELA_SURUM": "v2026.12.07-abc1234", "GITHUB_SHA": "abc1234def"})
    assert info["tag"] == "v2026.12.07-abc1234" and info["sha"] == "abc1234def"
    assert '"v2026.12.07-abc1234"' in (tmp_path / "surum.json").read_text(encoding="utf-8")


def test_self_test_can_also_check_real_candles_for_one_symbol(monkeypatch):
    monkeypatch.delenv("VELA_FAIZ_DIR")  # deneme stratejisi depodaki faiz dosyalarını okur (G-1310)
    # --canli SEMBOL: Windows derlemesi gerçek Yahoo verisini de dener. Burada ağ yok: sahte sunucu cevabı.
    answers = {
        "http://x/": b'<div id="grafik"></div>',
        "http://x/static/js/app.js": b"", "http://x/static/css/app.css": b"",
        "http://x/api/symbols": b"[" + b",".join([b"{}"] * 150) + b"]",
        "http://x/api/market-summary/rates": b'[{"rate": 1}, {"rate": 2}, {"rate": 3}]',
        "http://x/api/candles?symbol=AAPL": b'{"candles": [' + b",".join([b"{}"] * 300) + b"]}",
        "http://x/api/candles?symbol=BOS": b'{"candles": []}',
    }

    class Answer:
        def __init__(self, body):
            self.body = body

        def read(self):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(masaustu._LOCAL, "open", lambda url, timeout=None: Answer(answers[url]))
    assert masaustu.self_test("http://x/") is True
    assert masaustu.self_test("http://x/", live_symbol="AAPL") is True
    assert masaustu.self_test("http://x/", live_symbol="BOS") is False
    answers["http://x/api/market-summary/rates"] = b'[{"rate": null}, {"rate": 2}, {"rate": 3}]'
    assert masaustu.self_test("http://x/") is False  # faiz serisi pakette yoksa deneme başarısız (06.12)
    answers["http://x/api/market-summary/rates"] = b'[{"rate": 1}, {"rate": 2}, {"rate": 3}]'
    assert masaustu.parquet_works() is True
    monkeypatch.setattr(masaustu, "parquet_works", lambda: False)
    assert masaustu.self_test("http://x/") is False  # pyarrow'un eksik parçası exe denemesinde yakalanır (G-181)


def test_web_app_starts_without_the_modules_left_out_of_the_program():
    """Programa alınmayan modüller (exe_olustur --exclude-module) yokken web uygulaması yüklenebilmeli.

    01.12: G-083 web uygulamasına vela.ui.watchlists'i ekledi; vela.ui programdan çıkarıldığı için
    StratejiLab.exe açılmadı. Bu test aynı durumu Windows'a gerek kalmadan yakalar.
    """
    import subprocess
    import sys
    import textwrap

    args = _build_script().pyinstaller_args()
    excluded = sorted(args[i + 1] for i, a in enumerate(args) if a == "--exclude-module") + _pyarrow_left_out()
    code = textwrap.dedent(
        """
        import importlib.abc
        import sys

        EXCLUDED = %r

        class LeftOut(importlib.abc.MetaPathFinder):
            def find_spec(self, name, path=None, target=None):
                if any(name == m or name.startswith(m + ".") for m in EXCLUDED):
                    raise ModuleNotFoundError(f"No module named {name!r} (programa alınmıyor)")
                return None

        sys.meta_path.insert(0, LeftOut())
        import vela.web.app
        import vela.web.masaustu
        # pyarrow'un pakete alınan parçalarıyla Parquet yazılıp okunabiliyor (nedensellik tablosu, G-181)
        assert vela.web.masaustu.parquet_works()
        """
    ) % (excluded,)
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stderr[-3000:]


def test_run_calls_freeze_support(monkeypatch):
    """Windows'ta alt süreç başlatabilmek için freeze_support çağrılmalı."""
    import multiprocessing

    called = []
    monkeypatch.setattr(multiprocessing, "freeze_support", lambda: called.append(True))
    monkeypatch.setattr(masaustu, "main", lambda argv=None: 0)
    assert masaustu.run() == 0
    assert called == [True]


def test_stale_symbols_path_from_another_copy_is_replaced(tmp_path, monkeypatch):
    """06.12 hatası: kurulumdan sonra açılan kopya, kapanmış ilk kopyanın silinen geçici klasörünü gösteriyordu."""
    monkeypatch.chdir(tmp_path)
    bundle = tmp_path / "yeni_paket"
    (bundle / "veri").mkdir(parents=True)
    (bundle / "veri" / "semboller.csv").write_text("x", encoding="utf-8")
    env = {"VELA_SEMBOL_DOSYASI": str(tmp_path / "_MEI_eski" / "veri" / "semboller.csv")}  # yok
    masaustu.prepare_environment(tmp_path / "v", bundle, env)
    assert env["VELA_SEMBOL_DOSYASI"] == str(bundle / "veri" / "semboller.csv")
    own = tmp_path / "benim.csv"
    own.write_text("x", encoding="utf-8")
    env = {"VELA_SEMBOL_DOSYASI": str(own)}  # kullanıcının var olan dosyası korunur
    masaustu.prepare_environment(tmp_path / "v", bundle, env)
    assert env["VELA_SEMBOL_DOSYASI"] == str(own)


def test_new_copy_starts_as_an_independent_program(tmp_path):
    bundle = tmp_path / "_MEI123"
    env = {"PATH": "x", "VELA_SEMBOL_DOSYASI": str(bundle / "veri" / "semboller.csv"),
           "VELA_DEPO_DIR": "D:/depo", "VELA_PENCERE_TEST": "1"}
    child = masaustu.independent_env(env, bundle)
    assert child["PYINSTALLER_RESET_ENVIRONMENT"] == "1"  # PyInstaller dosyaları yeniden açar
    assert "VELA_SEMBOL_DOSYASI" not in child  # eski geçici klasörü göstermesin
    assert child["VELA_DEPO_DIR"] == "D:/depo" and child["PATH"] == "x"
    assert "PYINSTALLER_RESET_ENVIRONMENT" not in env  # asıl ortam değişmez


def test_launches_after_install_and_update_use_the_independent_env():
    source = Path(masaustu.__file__).read_text(encoding="utf-8")
    assert source.count("env=independent_env(os.environ, bundle)") == 1  # güncelleme sonrası açılış
    assert "child_env = independent_env(os.environ, bundle)" in source  # kurulum sonrası açılış
    assert "_hidden([str(target)], env=child_env, cwd=target.parent)" in source


def test_waiting_stops_at_once_when_the_server_answers_with_an_error():
    import http.server
    import threading
    import time as clock

    class Failing(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(500)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Failing)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        errors: list[str] = []
        start = clock.monotonic()
        url = f"http://127.0.0.1:{server.server_address[1]}/api/symbols"
        assert masaustu.wait_until_up(url, timeout=30, errors=errors) is False
        assert clock.monotonic() - start < 5 and errors == ["sunucu hata verdi (500)"]
    finally:
        server.shutdown()


def test_github_tries_the_real_install_path():
    root = Path(masaustu.__file__).resolve().parents[3]
    workflow = (root / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
    assert 'VELA_KURULUM_TESTI: "1"' in workflow and r"Programs\Velmast\Velmast.exe" in workflow
    assert "VELA_KURULUM_TESTI" in Path(masaustu.__file__).read_text(encoding="utf-8")


def test_rates_and_macro_series_come_from_the_bundle(tmp_path, monkeypatch):
    """06.12: exe'de veri/faiz ve veri/makro yoktu; nakit faizi ve reel getiri hesaplanamıyordu."""
    monkeypatch.chdir(tmp_path)
    bundle = tmp_path / "paket"
    for folder in ("faiz", "makro"):
        (bundle / "veri" / folder).mkdir(parents=True)
    env: dict[str, str] = {"VELA_MAKRO_DIR": str(tmp_path / "silinmis")}
    masaustu.prepare_environment(tmp_path / "v", bundle, env)
    assert env["VELA_FAIZ_DIR"] == str(bundle / "veri" / "faiz")
    assert env["VELA_MAKRO_DIR"] == str(bundle / "veri" / "makro")  # var olmayan eski yol değişir
    root = Path(masaustu.__file__).resolve().parents[3]
    build = (root / "araclar" / "exe_olustur.py").read_text(encoding="utf-8")
    assert "veri/faiz" in build and "veri/makro" in build


def test_geopolitical_risk_data_comes_from_the_bundle(tmp_path, monkeypatch):
    """G-427: jeopolitik risk endeksi de pakette; yoksa programın kurduğu nedensellik tablosunda sütunları boş kalır."""
    monkeypatch.chdir(tmp_path)
    bundle = tmp_path / "paket"
    (bundle / "veri" / "jeopolitik").mkdir(parents=True)
    env: dict[str, str] = {}
    masaustu.prepare_environment(tmp_path / "v", bundle, env)
    assert env["VELA_JEOPOLITIK_DIR"] == str(bundle / "veri" / "jeopolitik")
    root = Path(masaustu.__file__).resolve().parents[3]
    assert "veri/jeopolitik" in (root / "araclar" / "exe_olustur.py").read_text(encoding="utf-8")


def test_company_filings_come_from_the_bundle(tmp_path, monkeypatch):
    """G-1614: ABD şirketlerinin beş yıllık bildirim listesi de pakette; yoksa blokların kaynağı exe'de bulunamazdı."""
    monkeypatch.chdir(tmp_path)
    bundle = tmp_path / "paket"
    (bundle / "veri" / "bildirimler").mkdir(parents=True)
    env: dict[str, str] = {}
    masaustu.prepare_environment(tmp_path / "v", bundle, env)
    assert env["VELA_BILDIRIM_DIR"] == str(bundle / "veri" / "bildirimler")
    root = Path(masaustu.__file__).resolve().parents[3]
    assert "veri/bildirimler" in (root / "araclar" / "exe_olustur.py").read_text(encoding="utf-8")


def test_self_test_runs_a_strategy_in_the_sandbox(monkeypatch):
    """G-1310: `--test` exe'nin içinde bir strateji de çalıştırır; alt sürecin kilidi modül yüklemeyi engellememeli."""
    monkeypatch.delenv("VELA_FAIZ_DIR")  # depodaki gerçek faiz dosyaları
    assert masaustu.strategy_works()
    monkeypatch.setattr(masaustu, "STRATEGY_TRIAL", "x = 1")
    assert not masaustu.strategy_works()
