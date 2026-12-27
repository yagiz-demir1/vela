"""Kutu dosyaları (G-1300, `bulut/site/`): kısıtlar yazılı mı ve program yalnız kişinin klasörüne mi yazıyor?"""

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data import pack

REPO = Path(__file__).resolve().parents[1]
BOX = REPO / "bulut" / "site"
DOCKERFILE = (BOX / "Dockerfile").read_text(encoding="utf-8")
COMPOSE = (BOX / "docker-compose.ornek.yml").read_text(encoding="utf-8")
SITE = "https://app.velmast.com"
CODE = '@strateji(ad="Ortalama üstü", parametreler={"n": 20})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
INDICATOR = '@gosterge(ad="İki kat")\ndef iki(f, g, p):\n    return f.close * 2\n'


def box_env() -> dict[str, str]:
    """Dockerfile'daki ENV satırları (kutunun ayarları)."""
    block = re.search(r"^ENV (.*?)\n\n", DOCKERFILE, re.S | re.M).group(1).replace("\\\n", " ")
    return dict(re.findall(r'(\w+)="?([^"\s]*)"?', block))


def test_box_runs_without_root_on_a_read_only_disk():
    assert re.search(r"^USER 10001:10001$", DOCKERFILE, re.M)
    for line in ('user: "10001:10001"', "read_only: true", "cap_drop: [ALL]", "no-new-privileges:true", "mem_limit: 2500m",
                 "cpus: 2", "pids_limit: 256"):
        assert line in COMPOSE, line
    volumes = re.findall(r"^      - (/srv/\S+)$", COMPOSE, re.M)
    assert volumes == ["/srv/adiutorius/kisiler/${KISI}:/kisi", "/srv/adiutorius/paket:/kisi/depo/paket:ro"]
    assert "ports:" not in COMPOSE  # dışarıya port açılmaz
    assert "docker.sock" not in COMPOSE


def test_box_starts_in_the_persons_folder_and_only_in_site_mode():
    folders = re.findall(r"^WORKDIR (\S+)$", DOCKERFILE, re.M)
    assert folders[-1] == "/kisi" and "VELA_WEB_ADRESI" not in box_env()
    assert '"--adres", "0.0.0.0"' in DOCKERFILE and "VELA_WEB_ADRESI:" in COMPOSE


def test_only_the_program_and_repo_data_enter_the_box():
    """Geliştirenin kendi kayıtları ve anahtarları kutuya kopyalanmaz: her şey dışarıda, izinliler tek tek yazılı."""
    rules = [line for line in (BOX / "Dockerfile.dockerignore").read_text(encoding="utf-8").splitlines()
             if line and not line.startswith("#")]
    assert rules[0] == "**"
    allowed = [rule[1:].removesuffix("/**") for rule in rules if rule.startswith("!")]
    assert "veri" not in allowed and "src" not in allowed
    copied = {path.rstrip("/") for line in re.findall(r"^COPY (.+) \S+$", DOCKERFILE, re.M) for path in line.split()}
    assert "veri/bildirimler" in copied  # G-1614: yoksa ABD hisselerinin beş yıllık bildirimleri görünmez
    assert {path for path in copied if path.startswith("veri")} == {rule for rule in allowed if rule.startswith("veri")}
    assert "." not in copied and "veri" not in copied  # eski Docker kurucusu izin listesini okumaz
    tracked = subprocess.run(["git", "ls-files", *allowed], cwd=REPO, capture_output=True, text=True, check=True).stdout
    for rule in allowed:  # izinli her yol depodadır (kişisel dosyalar depoda değildir)
        assert re.search(rf"^{re.escape(rule)}(/|$)", tracked, re.M), rule


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def write_pack(folder: Path) -> None:
    index = pd.bdate_range("2005-01-03", pd.Timestamp.today().normalize() - pd.Timedelta(days=1))
    prices = {}
    for number, symbol in enumerate(("GARAN.IS", "AKBNK.IS", "THYAO.IS", "XU100.IS")):
        close = 100 * np.exp(np.cumsum(np.random.default_rng(number).normal(0.0003, 0.012, len(index))))
        prices[symbol] = pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                                       "volume": 1000.0, "raw_close": close}, index=index)
    pack.write(folder, prices, index[-1])


class Box:
    def __init__(self, port: int):
        self.port = port

    def ask(self, method: str, path: str, body=None, timeout: float = 90) -> tuple[int, object]:
        """Kapının ilettiği gibi: düz http, Host sitenin adı."""
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", method=method, data=None if body is None else json.dumps(body).encode(),
            headers={"Host": "app.velmast.com", "Origin": SITE, "Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=timeout) as answer:
                status, raw = answer.status, answer.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw


@pytest.fixture
def box(tmp_path):
    """Kutunun ayarlarıyla (`/kisi` yerine geçici klasör) çalışan gerçek program."""
    person, scratch, log = tmp_path / "kisi", tmp_path / "gecici", tmp_path / "yazilanlar.txt"
    write_pack(person / "depo" / "paket")
    scratch.mkdir()
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("VELA_", "GEMINI_", "PYTEST")) and "proxy" not in key.lower()}
    env |= {key: value.replace("/kisi", str(person)) for key, value in box_env().items()}
    env |= {"PYTHONPATH": str(REPO / "src"), "TMPDIR": str(scratch), "VELA_WEB_ADRESI": SITE}
    env |= {"HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9"}  # internete çıkılmaz
    running = Box(free_port())
    with open(tmp_path / "gunluk.txt", "wb") as output:
        process = subprocess.Popen([sys.executable, str(REPO / "tests" / "kutu_programi.py"), str(log), "--adres", "0.0.0.0",
                                    "--port", str(running.port)], cwd=person, env=env, stdout=output, stderr=output)
        try:
            for _ in range(300):
                try:
                    if running.ask("GET", "/robots.txt")[0] == 200:
                        break
                except OSError:
                    assert process.poll() is None, (tmp_path / "gunluk.txt").read_text()
                    time.sleep(0.1)
            running.person, running.scratch, running.log = person, scratch, log
            yield running
        finally:
            process.terminate()
            process.wait(timeout=15)


def test_everything_the_program_writes_stays_in_the_persons_folder(box):
    pack_before = {path.name: path.stat().st_mtime_ns for path in (box.person / "depo" / "paket").iterdir()}
    single = {"symbol": "GARAN.IS", "timeframe": "1d", "code": CODE, "period": "gelistirme"}
    jobs = [
        ("GET", "/", None),
        ("GET", "/api/candles?symbol=GARAN.IS", None),
        ("GET", "/api/financials?symbol=GARAN.IS", None),
        ("GET", "/api/events?symbol=GARAN.IS", None),
        ("GET", "/api/calendar", None),
        ("GET", "/api/forward", None),
        ("GET", "/api/market-summary/rates", None),
        ("PUT", "/api/arayuz-ayarlari", {"ayarlar": {"vela.tema": "acik"}}),
        ("PUT", "/api/watchlists/Benim", {"symbols": ["GARAN.IS", "AKBNK.IS"]}),
        ("PUT", "/api/drawings?symbol=GARAN.IS", {"drawings": []}),
        ("POST", "/api/rehber/goruldu", {}),
        ("POST", "/api/hatalar", {"mesaj": "deneme"}),
        ("POST", "/api/strategies", {"code": CODE}),
        ("POST", "/api/custom-indicators", {"code": INDICATOR}),
        ("POST", "/api/alarms", {"symbol": "GARAN.IS", "kind": "fiyat", "op": "ustune", "level": 1.0}),
        ("POST", "/api/alarms/check", {}),
        ("POST", "/api/paper", {"strategy": "ortalama-ustu", "symbol": "GARAN.IS"}),
        ("POST", "/api/strategy/test", single),
        ("POST", "/api/strategy/batch", {"code": CODE, "universe": "Benim"}),
        ("POST", "/api/news/refresh", {}),
    ]
    offline = {"/api/financials?symbol=GARAN.IS", "/api/events?symbol=GARAN.IS"}  # kaynağı yok; yazma yolu yine denenir
    for method, path, body in jobs:
        status, answer = box.ask(method, path, body)
        assert status == (502 if path in offline else 200), (path, answer)
    written = {Path(line) for line in box.log.read_text(encoding="utf-8").splitlines()}
    outside = {path for path in written if not path.is_relative_to(box.person) and not path.is_relative_to(box.scratch)
               and not path.is_relative_to("/dev") and path != box.log}
    assert outside == set()
    assert not {path for path in written if path.is_relative_to(box.person / "depo" / "paket")}
    assert {path.name: path.stat().st_mtime_ns for path in (box.person / "depo" / "paket").iterdir()} == pack_before
    # Kayıt gerçekten çalışıyor: beklenen dosyalar görüldü ve yerinde.
    for name in ("veri/arayuz_ayarlari.json", "veri/hatalar.jsonl", "veri/izleme_listeleri.json", "veri/alarmlar.json",
                 "veri/stratejiler/ortalama-ustu.py", "veri/gostergeler/iki-kat.py", "results/sonuclar.sqlite"):
        assert box.person / name in written and (box.person / name).is_file(), name
    assert box.ask("POST", "/api/yedek", {"ayarlar": {}})[0] == 404
