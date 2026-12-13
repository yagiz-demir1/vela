"""08.12 temizlik: testler deponun kendi klasörüne dosya yazmaz.

İki kaçak vardı: (1) ortak ayar `VELA_DB` adını kullanıyordu ama uygulama `VELA_SONUC_DB` okuyor; `results_db`
vermeyen her test depodaki `results/sonuclar.sqlite`'a deneme yazıyordu (bir tam çalıştırmada 50 deneme, 5 geçmiş
kaydı). (2) Tarayıcı testlerinin sunucusu bütün testler boyunca açık; test başına ayarlar geri alındığı anda gelen
istekler depodaki `.cache/prices`'a sahte fiyat yazıyordu (`tests/tarayici/test_yalitim.py`).
"""

import os
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from helpers import temporary_paths
from vela.results.db import count_trials
from vela.web.app import DEFAULT_RESULTS_DB, create_app

REPO = Path(__file__).resolve().parents[1]
CODE = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'


def source(ticker, start, end):
    index = pd.bdate_range("2016-01-01", "2025-12-31", name="date")
    close = 100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0.0003, 0.012, len(index))))
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0}, index=index)


def test_app_without_results_db_writes_trials_to_the_temporary_database(tmp_path):
    database = Path(os.environ["VELA_SONUC_DB"])
    assert tmp_path in database.parents
    before = (REPO / DEFAULT_RESULTS_DB).stat().st_mtime_ns if (REPO / DEFAULT_RESULTS_DB).exists() else None
    client = TestClient(create_app(source=source, store_root=tmp_path / "depo"), base_url="http://127.0.0.1:8000")
    response = client.post("/api/strategy/test", headers={"Origin": "http://127.0.0.1:8000"},
                           json={"symbol": "GARAN.IS", "timeframe": "1d", "code": CODE, "period": "gelistirme"})
    assert response.status_code == 200, response.text
    assert count_trials(str(database), "gelistirme", source="ekran") == 1
    after = (REPO / DEFAULT_RESULTS_DB).stat().st_mtime_ns if (REPO / DEFAULT_RESULTS_DB).exists() else None
    assert after == before  # depodaki dosya ne oluştu ne değişti


def test_every_temporary_path_is_set_and_inside_the_test_folder(tmp_path):
    paths = temporary_paths(tmp_path)
    assert {"VELA_SONUC_DB", "VELA_CACHE_DIR", "VELA_CIZIM_DOSYASI", "VELA_IZLEME_DOSYASI", "VELA_ALARM_DOSYASI",
            "VELA_STRATEJI_DIR", "VELA_GOSTERGE_DIR", "VELA_KAGIT_DIR"} <= set(paths)
    for name, value in paths.items():
        assert os.environ[name] == value, name
        assert tmp_path in Path(value).parents, name


def test_every_path_setting_the_program_reads_is_covered():
    """Programa yeni bir dosya/klasör ayarı eklenirse testlerde de geçici klasöre çevrilmeli."""
    import re

    read = set()
    for path in (REPO / "src" / "vela").rglob("*.py"):
        read |= set(re.findall(r'environ(?:\.get)?[\[(]\s*"(VELA_[A-Z_]*(?:DIR|DOSYASI|DB))"', path.read_text(encoding="utf-8")))
    # Testlerin bilerek dokunmadığı ayarlar: depodaki salt okunur dosyalar.
    read_only = {"VELA_SEMBOL_DOSYASI", "VELA_UYELIK_DOSYASI", "VELA_KURULUM_DIR"}
    assert read - read_only <= set(temporary_paths(Path("x")))


def test_github_runs_the_tests_in_parallel():
    """Testler birbirinden bağımsız olduğu için çekirdeklere bölünerek çalışır (yerelde: python -m pytest -n auto)."""
    workflow = (REPO / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
    # 08.12: iki ayrı makinede aynı anda (tarayıcı testleri / diğerleri); ikisi birlikte bütün testleri kapsar.
    # --dist worksteal: işi biten çekirdek diğerinin sırasından alır (yerelde 2 dk 4 sn → 1 dk 30 sn).
    assert "run: python -m pytest -n auto --dist worksteal tests/tarayici\n" in workflow
    assert "run: python -m pytest -n auto --dist worksteal --ignore=tests/tarayici\n" in workflow
    # İkinci iş `tests` klasörünün tarayıcı dışındaki her şeyini çalıştırır.
    assert 'testpaths = ["tests"]' in (REPO / "pyproject.toml").read_text(encoding="utf-8")
    requirements = (REPO / "requirements-test.txt").read_text(encoding="utf-8")
    assert "\npytest-xdist~=" in requirements


def test_full_suite_runs_on_github_and_local_runs_are_targeted():
    """13.12 Yağız onayı (G-701): aynı testler GitHub'da ~2 dk, bulut oturumunda ~5 dk sürüyor. Oturum yerelde
    dokunduğu alanın testlerini ve koruma testlerini çalıştırır; bütün testler öneride GitHub'da çalışır."""
    import re

    script = (REPO / "araclar" / "hizli_test.sh").read_text(encoding="utf-8")
    guards = re.findall(r"tests/[\w/]+\.py", script[script.index("KORUMA=("):script.index(")", script.index("KORUMA=("))])
    assert len(guards) >= 6 and len(set(guards)) == len(guards)
    for path in guards:  # listedeki her koruma testi yerinde durmalı (dosya silinir ya da adı değişirse burası düşer)
        assert (REPO / path).is_file(), path
    for needed in ("tests/test_olu_kod.py", "tests/test_tekrar_kod.py", "tests/test_ceviri.py", "tests/test_no_lookahead.py"):
        assert needed in guards
    assert "-n auto --dist worksteal" in script and '"$@"' in script
    step = next(line for line in (REPO / "AGENTS.md").read_text(encoding="utf-8").splitlines() if line.startswith("5. "))
    assert "araclar/hizli_test.sh" in step and "GitHub" in step
    assert "yeşil olmadan" in step  # tam test geçmeden birleştirme istenmez
    skill = (REPO / ".claude" / "skills" / "vela-calisma" / "SKILL.md").read_text(encoding="utf-8")
    assert "araclar/hizli_test.sh" in skill


def test_real_yahoo_calls_are_blocked():
    """Hiçbir test gerçek Yahoo'ya gitmez: indirme de, sembol nesnesi (oranlar, temettüler, saatlik veri) de kapalı."""
    import pytest
    import yfinance

    with pytest.raises(RuntimeError, match="internete çıkmaz"):
        yfinance.download("AAPL")
    with pytest.raises(RuntimeError, match="internete çıkmaz"):
        yfinance.Ticker("AAPL")
