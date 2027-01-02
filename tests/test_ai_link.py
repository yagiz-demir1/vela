"""G-1550…G-1554: yapay zekâ bağlantısı (MCP). Varsayılan kapalı ve anahtarlı; testler geçmişe yazılır ve sayılır; final
dönemi, silme ve üstüne yazma yoktur. Kod gerçek kum havuzunda çalışır; veri sahte, ağa çıkılmaz."""

import json
import re
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from final_period import final_url
from test_layers_api import BASE, HEDGED, OWN, PLAIN, frame
from vela import site_mode
from vela.ai_link import calls, guide, server, shape, tools
from vela.data import fundamentals_pit
from vela.data.rates import _REPO_RATES_DIR
from vela.indicators.formula import SERIES_FUNCTIONS, parse_formula
from vela.scan import presets
from vela.research.own_code import checked_code
from vela.ui import watchlists
from vela.web.app import STATIC_DIR, create_app
from vela.web.assumptions import Assumptions
from vela.web.risk_settings import RiskSettings
from vela.web.tax_settings import TaxSettings
from vela.web.ui_settings_api import FAVORITES_KEY, add_favorite, favorite_lists, read_settings, write_settings

SWITCH = "/api/yapay-zeka-baglantisi"
STOPPED = ('@strateji(ad="Stoplu", parametreler={"n": 50})\ndef k(f, g, p):\n'
           '    return f.close > g.sma(p.n), None, emir(stop=5, kar_al=10)\n')
HOURLY = ('@strateji(ad="Saatlik", parametreler={"n": 20})\ndef k(f, g, p):\n'
          '    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n')


class Assistant:
    """Bağlantıyı kullanan yardımcının yerine geçer."""

    def __init__(self, client):
        self.client = client
        self.key = None

    def turn_on(self):
        command = self.client.post(SWITCH, headers=OWN, json={"acik": True}).json()["kurulum"][0]["metin"]
        self.key = re.search(r"Bearer ([^\"]+)", command).group(1)
        return command

    def send(self, method, params=None, **headers):
        return self.client.post("/mcp", headers={"Authorization": f"Bearer {self.key}", **headers},
                                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})

    def raw(self, name, /, **arguments):
        answer = self.send("tools/call", {"name": name, "arguments": arguments})
        assert answer.status_code == 200, answer.text
        return answer.json()["result"]

    def use(self, name, /, **arguments):
        result = self.raw(name, **arguments)
        assert result["isError"] is False, result["content"][0]["text"]
        return json.loads(result["content"][0]["text"])

    def refused(self, name, /, **arguments):
        result = self.raw(name, **arguments)
        assert result["isError"] is True, result
        return result["content"][0]["text"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2022-01-01")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(_REPO_RATES_DIR))
    app = create_app(source=lambda ticker, start, end: frame(ticker, "2012-01-02"), store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite")
    with TestClient(app, base_url=BASE) as client:  # tek olay döngüsü: arka plandaki işler çağrılar arasında yaşar
        yield client


@pytest.fixture
def assistant(client):
    assistant = Assistant(client)
    assistant.turn_on()
    return assistant


def history(client):
    return client.get("/api/history").json()


def rows_of(answer):
    return [dict(zip(answer["columns"], row, strict=True)) for row in answer["rows"]]


def finished(assistant, answer):
    for _ in range(20):
        if answer["status"] != "running":
            return answer
        answer = assistant.use("search_result", session_id=answer["session_id"])
    raise AssertionError("arama bitmedi")


# --- Kapı ---

def test_link_is_off_until_the_user_turns_it_on_and_off_again(client):
    assistant = Assistant(client)
    assert client.get(SWITCH).json() == {"acik": False, "kurulum": [], "son": None}
    assert assistant.send("tools/list").status_code == 403
    command = assistant.turn_on()
    assert command.startswith("claude mcp add --scope user --transport http velmast http://127.0.0.1:8000/mcp ")
    assert assistant.turn_on() == command  # yeniden açmak anahtarı değiştirmez
    assert assistant.send("tools/list").status_code == 200
    assert client.post(SWITCH, headers=OWN, json={"acik": False}).json()["acik"] is False
    assert assistant.send("tools/list").status_code == 403
    old = assistant.key
    assistant.turn_on()
    assert assistant.key != old


def test_setup_texts_fit_their_programs(assistant):
    """Bağlantı tek bir yapay zekâya bağlı değil: her metin aynı adresi ve anahtarı kendi programının biçiminde verir."""
    setups = {item["ad"]: item for item in assistant.client.get(SWITCH).json()["kurulum"]}
    url, header = "http://127.0.0.1:8000/mcp", f"Bearer {assistant.key}"
    assert json.loads(setups["Cursor"]["metin"])["mcpServers"]["velmast"] == {"url": url, "headers": {"Authorization": header}}
    assert tomllib.loads(setups["Codex"]["metin"])["mcp_servers"]["velmast"] == {"url": url, "http_headers": {"Authorization": header}}
    assert all(url in item["metin"] and header in item["metin"] for item in setups.values())


def test_key_file_cannot_be_committed():
    ignored = (Path(__file__).parents[1] / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "/veri/yapay_zeka_baglantisi.json" in ignored


def test_wrong_key_web_pages_and_other_hosts_are_refused(assistant):
    assert assistant.send("tools/list", Authorization="Bearer yanlis").status_code == 401
    assert assistant.send("tools/list", Authorization="").status_code == 401
    assert assistant.send("tools/list", Origin="https://example.com").status_code == 403
    assert assistant.send("tools/list", Origin=BASE).status_code == 403  # kendi sayfamız da araç çağırmaz
    assert assistant.send("tools/list", Host="kotu.example:8000").status_code == 403
    client = assistant.client
    for headers in ({"Origin": "https://example.com"}, {"Host": "kotu.example:8000"}):  # anahtar başka siteye okunmaz, açılmaz
        assert client.get(SWITCH, headers=headers).status_code == 403
        assert client.post(SWITCH, headers=headers, json={"acik": True}).status_code == 403


def test_link_does_not_exist_on_the_website(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # site kipi kutu kimliğini çalışma klasörüne yazar
    monkeypatch.setattr(site_mode, "address", lambda: "https://app.example.com")
    app = create_app(source=lambda *args: None, store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite")
    assert not {server.PATH, SWITCH} & {getattr(route, "path", None) for route in app.routes}


def test_protocol_answers(assistant):
    hello = assistant.send("initialize", {"protocolVersion": "2025-06-18"}).json()["result"]
    assert hello["protocolVersion"] == "2025-06-18" and hello["serverInfo"]["name"] == "velmast"
    assert "2022-01-01" in hello["instructions"]
    assert assistant.send("initialize", {"protocolVersion": "1999-01-01"}).json()["result"]["protocolVersion"] == server.VERSIONS[0]
    assert assistant.send("ping").json()["result"] == {}
    assert assistant.send("yok/boyle").json()["error"]["code"] == -32601
    assert assistant.send("tools/call", {"name": "delete_result"}).json()["error"]["code"] == -32602
    assert assistant.send("tools/list", **{"MCP-Protocol-Version": "2099-01-01"}).status_code == 400
    head = {"Authorization": f"Bearer {assistant.key}"}
    notice = assistant.client.post("/mcp", headers=head, json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert notice.status_code == 202 and notice.content == b""
    assert assistant.client.post("/mcp", headers=head, content=b"{bozuk").status_code == 400
    assert assistant.client.post("/mcp", headers=head, content=b"x" * (server.MAX_BYTES + 1)).status_code == 413
    assert assistant.client.get("/mcp", headers=head).status_code == 405


def test_last_use_is_shown_to_the_user(assistant):
    assistant.use("scan_presets")
    assert assistant.client.get(SWITCH).json()["son"]["arac"] == "scan_presets"


# --- Araç listesi ---

def test_no_tool_deletes_overwrites_or_reaches_the_final_period():
    listed = {tool["name"]: tool for tool in tools.listing()}
    assert not [name for name in listed if re.search(r"delete|remove|final|\breset|restore|backup|overwrite", name)]
    for tool in listed.values():
        assert not {"period", "cutoff", "overwrite", "final"} & set(tool["inputSchema"]["properties"]), tool["name"]
        assert tool["inputSchema"].get("additionalProperties") is False
        assert not re.search("[çğıöşüÇĞİÖŞÜ]", json.dumps(tool, ensure_ascii=False)), tool["name"]  # yardımcıya İngilizce
    assert listed["list_results"]["annotations"]["readOnlyHint"] and "readOnlyHint" not in listed["run_test"]["annotations"]


def test_default_assumptions_equal_the_screen():
    source = (STATIC_DIR / "js" / "assumptions.js").read_text(encoding="utf-8")
    screen = dict(re.findall(r"(\w+): '?([\w.]+)'?", re.search(r"DEFAULTS = \{(.*?)\}", source, re.S).group(1)))
    assert {key: str(value) for key, value in tools.SCREEN_DEFAULTS.items()} == {key: screen[key] for key in tools.SCREEN_DEFAULTS}


def test_settings_left_out_of_the_schema_are_in_the_guide():
    """Ayar alanları araç tanımlarında yinelenmez (G-1555); yardımcı hepsini rehberden öğrenebilmeli."""
    text = guide.topic_text("settings", tools.SCREEN_DEFAULTS)
    for model in (Assumptions, RiskSettings, TaxSettings):
        for name, spec in model.model_json_schema()["properties"].items():
            assert name in text, name
            for value in spec.get("enum", ()):
                assert f'"{value}"' in text, value


@pytest.mark.parametrize("topic", guide.TOPICS)
def test_guide_topics_have_text(assistant, topic):
    assert len(assistant.raw("guide", topic=topic)["content"][0]["text"]) > 400


def test_code_in_the_guide_is_valid():
    code = re.search(r"@strateji.*?\n\n", guide.topic_text("code", {}), re.S).group(0)
    assert checked_code(code)[1] == "Short clear name"
    for line in re.findall(r"^  (return .+?)(?:  +#.*)?$", guide.topic_text("futures_options", {}), re.M):
        assert checked_code(f'@strateji(ad="x", parametreler={{}})\ndef k(f, g, p):\n    {line}\n')


# --- Testler ---

def test_single_test_is_saved_counted_and_equals_the_same_test_on_screen(assistant):
    client = assistant.client
    answer = assistant.use("run_test", code=PLAIN, symbols=["^NDX"], variants=[{"n": 80}], trades=3)
    rows = history(client)
    assert [row["id"] for row in rows] == [answer["history_id"]] and rows[0]["params"] == {"n": 80}
    assert len(answer["last_trades"]) == 3 and "equity" not in answer
    assert "regimes" not in answer
    detail = assistant.use("get_result", id=str(answer["history_id"]), detail=True)  # yeniden test edilmeden
    assert "2021" in detail["yearly_return_strategy_vs_benchmark"] and "2022" not in detail["yearly_return_strategy_vs_benchmark"]
    assert detail["regimes"] and len(history(client)) == 1
    screen = client.post("/api/strategy/test", headers=OWN, json={
        "code": PLAIN, "symbol": "^NDX", "params": {"n": 80}, "cost_bps": 10, "assumptions": tools.SCREEN_DEFAULTS}).json()
    assert answer["metrics"]["sharpe"] == pytest.approx(screen["metrics"]["sharpe"], rel=1e-3)


def test_details_give_the_same_chance_verdict_as_the_record_after_more_trials(assistant):
    """G-2147: bellekteki cevabın test günündeki şansı, kaydın bütün denemelerle ölçülen şansının yerine geçmez."""
    first = assistant.use("run_test", code=PLAIN, symbols=["^NDX"], variants=[{"n": 80}])
    assistant.use("run_test", code=PLAIN, symbols=["^NDX"], variants=[{"n": 30}, {"n": 50}])
    short, full = (assistant.use("get_result", id=str(first["history_id"]), detail=detail) for detail in (False, True))
    assert full["chance"] == short["chance"] and full["chance"]["trials"] == first["chance"]["trials"] + 2


def test_several_symbols_and_settings_in_one_call(assistant):
    answer = assistant.use("run_test", code=PLAIN, symbols=["^NDX", "YOK", "^GSPC"], variants=[{"n": 50}, {"n": 100}])
    rows = rows_of(answer)
    assert [(row["symbol"], row["params"]["n"]) for row in rows] == [(s, n) for s in ("^NDX", "YOK", "^GSPC") for n in (50, 100)]
    assert [bool(row["error"]) for row in rows] == [False, False, True, True, False, False]
    assert len(history(assistant.client)) == 4 == answer["trials"]  # her birleşim ayrı deneme
    # G-960: ilk satırlar da son denemeye kadarki aileyle ölçülür (karşılaştırma aynı testleri yeniden yapar, aile büyümez)
    again = rows_of(assistant.use("compare_strategies", symbol="^NDX", strategies=[{"code": PLAIN, "params": {"n": n}} for n in (50, 100)]))
    assert {row["params"]["n"]: row["luck_p"] for row in rows if row["symbol"] == "^NDX"} == {row["params"]["n"]: row["luck_p"] for row in again}
    assert "at most" in assistant.refused("run_test", code=PLAIN, symbols=["^NDX"] * 5, variants=[{"n": n} for n in range(10, 15)])


def test_answers_stay_small(assistant):
    """G-1555: bağlantının harcadığı metin. Sınırlar 25.12 ölçümünün biraz üstüdür; aşılıyorsa ayrıntı `detail`e taşınmalı."""
    assert len(json.dumps(tools.listing(), ensure_ascii=False)) < 20_700  # G-1761…G-1764: dört yeni araç, G-1611: news_today, G-1618: üç Nedensellik aracı, G-2024: strateji yorumunun iki aracı
    sizes = {"run_test": dict(code=HEDGED, symbols=["^NDX"]), "guide": dict(topic="indicators"), "scan_presets": {}, "overview": {}}
    limits = {"run_test": 2_600, "guide": 2_600, "scan_presets": 5_000, "overview": 1_600}
    for name, arguments in sizes.items():
        assert len(assistant.raw(name, **arguments)["content"][0]["text"]) < limits[name], name


def test_settings_and_prices_are_not_rounded():
    """Yardımcı bu değerlerle yeniden test eder; yalnız ölçüler kısalır."""
    listed = shape.table([{"params": {"level": 21345.75, "mult": 1.234567}, "close": 45123.5, "sharpe": 0.123456}], ("params", "close", "sharpe"))
    assert shape.compact(listed)["rows"] == [[{"level": 21345.75, "mult": 1.234567}, 45123.5, 0.1235]]
    assert shape.compact({"last_trades": [{"entry": 1.08567}], "params": {"x": 1.23456}}) == {"last_trades": [{"entry": 1.08567}], "params": {"x": 1.23456}}


def test_shortened_notes_keep_their_first_sentence_whole():
    first = "NG=F: Yahoo'nun fiyatı en yakın vadelerin birleşimidir; vade geçişindeki fark getiri gibi görünür ve sonuç gerçekten sapabilir"
    assert shape.first_sentences([f"{first}. " + "Uzun açıklama. " * 20]) == [f"{first}…"]
    mixed = shape.mix({"portfolio": {}, "notes": [f"{first}. " + "Uzun açıklama. " * 20]})
    assert mixed["notes"][0].endswith("açıklama. ")  # karma geçmişte yok: notu burada tam


def test_table_of_tests_says_what_belongs_to_which_row(assistant):
    answer = assistant.use("run_test", code=PLAIN, symbols=["^NDX", "^GSPC"], tax={"tax_pct": 25}, risk={"max_drawdown_pct": 5})
    rows = rows_of(answer)
    assert all(row["tested_from"] < row["tested_to"] < "2022" and row["after_tax_annual_return"] is not None for row in rows)
    assert any(row.get("halted") for row in rows)
    done = [{"symbol": name, "params": {}, "answer": {"trials": 2, "warning": warning, "notes": ["ortak"]}} for name, warning in (("A", None), ("B", "eski veri"))]
    assert shape.many_tests(done)["warnings"] == ["[row 2 B] eski veri"] and shape.many_tests(done)["notes"] == ["ortak"]


def test_saved_tests_show_period_and_different_conditions(assistant):
    ids = [assistant.use("run_test", code=PLAIN, symbols=["^NDX"], cost_bps=cost, **extra)["history_id"]
           for cost, extra in ((10, {}), (0, {"start": "2018-01-02", "assumptions": {"costs": "fixed"}}))]
    listed = rows_of(assistant.use("list_results"))
    assert len({row["start"] for row in listed}) == 2 and all(row["end"] for row in listed)
    assert "assumptions" in assistant.use("compare_results", ids=ids)["different_conditions"]
    assert "different_conditions" not in assistant.use("compare_results", ids=[ids[0]])


def test_details_of_another_test_are_not_shown_after_a_restore():
    """Yedek geri yüklenince geçmiş numaraları yeniden kullanılır."""
    metrics = {"total_return": 1.5, "sharpe": 0.5, "max_drawdown": -0.2}
    kept = {"name": "S", "params": {"n": 50}, "symbol": "^NDX", "metrics": metrics}
    record = {"strategy": "S", "params": {"n": 50}, "target": "^NDX", "metrics": metrics}
    assert shape.same_test(record, kept)
    for change in ({"params": {"n": 51}}, {"target": "^GSPC"}, {"metrics": {**metrics, "sharpe": 0.6}}):
        assert not shape.same_test({**record, **change}, kept)


def test_switching_off_stops_the_rest_of_a_started_call(assistant, monkeypatch):
    keys = iter(["a", "a", "a"])  # isteğin denetimi, çağrının başı, ilk test; sonra kapalı
    monkeypatch.setattr(tools.access, "link_key", lambda: next(keys, None))
    monkeypatch.setattr(tools.access, "accepts", lambda _: True)
    rows = rows_of(assistant.use("run_test", code=PLAIN, symbols=["^NDX"], variants=[{"n": n} for n in (50, 60, 70)]))
    assert [bool(row["error"]) for row in rows] == [False, True, True] and len(history(assistant.client)) == 1


@pytest.mark.parametrize("code", [HEDGED, STOPPED], ids=["layers", "orders"])
def test_hedged_and_stopped_strategies_run(assistant, code):
    answer = assistant.use("run_test", code=code, symbols=["^NDX"], assumptions={"execution": "close", "limits": "none"})
    assert answer["metrics"]["trades"] > 0 and ("layers" in answer or "orders" in answer)
    assert history(assistant.client)[0]["id"] == answer["history_id"]


def test_no_argument_opens_the_final_period(assistant):
    for extra in ({"period": "final"}, {"cutoff": "2023-06-01"}):
        assert "Extra inputs" in assistant.refused("run_test", code=PLAIN, symbols=["^NDX"], **extra)
    answer = assistant.use("run_test", code=PLAIN, symbols=["^NDX"], end="2023-12-01")  # bitiş sınırın önüne çekilir
    detail = assistant.use("get_result", id=str(answer["history_id"]), detail=True)
    assert max(detail["yearly_return_strategy_vs_benchmark"]) == "2021"
    assert "Extra inputs" in assistant.refused("start_search", mode="own", code=PLAIN, symbols=["^NDX"], period="final")
    assert assistant.client.get("/api/strategy/final-looks").json()["count"] == 0


def test_results_that_saw_the_final_period_are_hidden(assistant):
    client = assistant.client
    seen = client.post(final_url(client), headers=OWN, json={"code": PLAIN, "symbol": "^NDX", "period": "final"}).json()["history_id"]
    moved = client.post("/api/strategy/test", headers=OWN, json={"code": PLAIN, "symbol": "^NDX", "cutoff": "2023-06-01"}).json()["history_id"]
    for number in (seen, moved):
        listed = assistant.use("list_results")
        row = next(row for row in rows_of(listed) if row["id"] == str(number))
        assert row["hidden"] is True and listed["why_hidden"] == shape.HIDDEN
        assert not [name for name, value in row.items() if value is not None and ("return" in name or "sharpe" in name or name == "max_drawdown")]
        record = assistant.use("get_result", id=str(number), detail=True)
        assert "metrics" not in record and record["hidden"] == shape.HIDDEN
        assert assistant.refused("compare_results", ids=[number]) == shape.HIDDEN


def test_program_errors_reach_the_assistant(assistant):
    text = assistant.refused("run_test", code="import os\n", symbols=["^NDX"])
    assert "os" in text and history(assistant.client) == []
    assert "symbol" in assistant.refused("run_test", code=PLAIN)
    assert "Input should be" in assistant.refused("run_test", code=PLAIN, symbols=["^NDX"], assumptions={"cash": "yok"})


def test_compare_list_and_mix(assistant):
    both = assistant.use("compare_strategies", symbol="^NDX", strategies=[{"code": PLAIN}, {"code": PLAIN, "params": {"n": 100}}])
    assert len(both["rows"]) == 2 and "equity" not in both["rows"][0]
    mixed = assistant.use("run_mix", sleeves=[{"code": PLAIN, "symbol": "^NDX"}, {"code": STOPPED, "symbol": "^GSPC"}])
    assert "curves" not in mixed and mixed["portfolio"]["sharpe"] is not None
    watchlists.save_watchlist("Bankalar", ["GARAN.IS", "AKBNK.IS", "ISCTR.IS", "YKBNK.IS"])
    tried = assistant.use("run_list_test", code=PLAIN, universe="Bankalar", rows=2)
    assert len(tried["rows"]) == 2 < tried["rows_total"] and tried["cross"]
    assert history(assistant.client)[0]["kind"] == "capraz"
    saved = assistant.use("get_result", id=str(history(assistant.client)[0]["id"]), rows=1)
    assert len(saved["rows"]) == 1 and saved["rows_total"] == tried["rows_total"]
    assert "Extra inputs" in assistant.refused("run_mix", sleeves=[{"code": PLAIN, "symbol": "^NDX", "params": {"n": 9}}] * 2)


def test_search_runs_with_luck_test_and_shows_in_history(assistant):
    done = finished(assistant, assistant.use("start_search", mode="own", code=HEDGED, symbols=["^NDX"], note="Korumalı deneme"))
    assert done["status"] == "bitti" and rows_of(done["candidates"])[0]["luck_p"] is not None
    row = rows_of(assistant.use("list_results"))[0]
    assert row["id"] == f"atolye-{rows_of(done['candidates'])[0]['candidate_id']}"
    detail = assistant.use("get_result", id=row["id"])
    assert "vadeli" in detail["code"] and "final_period_opened" not in detail
    grid = finished(assistant, assistant.use("start_search", mode="grid", code=PLAIN, symbols=["^NDX"],
                                             ranges={"n": {"start": 40, "stop": 60, "step": 10}}))
    assert grid["evaluated"] == 3 and grid["total_trials_in_luck_test"] >= 4
    assert f"arama-{grid['session_id']}" in {row["id"] for row in rows_of(assistant.use("list_results", kind="parametre"))}
    assert assistant.use("get_result", id=f"arama-{grid['session_id']}")["candidates_total"] == 3
    moved = finished(assistant, assistant.use("start_search", mode="own", code=PLAIN, symbols=["^GSPC"], origin=f"arama-{grid['session_id']}"))
    assert next(row for row in history(assistant.client) if row.get("session_id") == moved["session_id"])["origin"].startswith("arama-")


def test_many_ideas_run_as_one_search_with_the_users_request(assistant):
    """G-1781: "Yapay zekayla" ekranının isteği; fikirler tek tabloda karşılaştırılır."""
    assert "`codes`" in assistant.refused("start_search", mode="ideas", code=PLAIN, symbols=["^NDX"], note="x")
    assert "`codes`" in assistant.refused("start_search", mode="own", code=PLAIN, codes=[PLAIN], symbols=["^NDX"])
    assert "`note`" in assistant.refused("start_search", mode="ideas", codes=[PLAIN], symbols=["^NDX"])
    assert "2. strateji" in assistant.refused("start_search", mode="ideas", codes=[PLAIN, "x = 1"], symbols=["^NDX"], note="x")
    done = finished(assistant, assistant.use("start_search", mode="ideas", codes=[PLAIN, HEDGED], symbols=["^NDX"], note="Düşüşte korunan fikirler",
                                             timeframe="1d", cost_bps=10, universe="", assumptions=tools.SCREEN_DEFAULTS))
    assert done["request"] == "Düşüşte korunan fikirler" and done["evaluated"] == 2
    assert all(row["luck_p"] is not None for row in rows_of(done["candidates"]))
    assert assistant.client.get("/api/research/sessions").json()[0]["source"] == "yapay"


def test_scan_formula_is_checked_without_scanning(assistant):
    """G-1781: Tarayıcı'daki "İsteği kopyala"; formülü kullanıcı yapıştırıp kendisi tarar, orada geriye bakış sınırı yoktur."""
    assert assistant.use("scan", check_only=True, condition="close > highest(close, 900) * 0.9 and fk() < 10")["ok"]
    assert "mantıksal" in assistant.refused("scan", check_only=True, condition="close + 1")
    text = assistant.raw("guide", topic="scan")["content"][0]["text"]
    assert "Banka" in text.split("Sectors:")[1]
    for name in SERIES_FUNCTIONS:
        assert f"{name}(" in text, name


def test_only_own_searches_can_be_stopped(assistant):
    started = assistant.client.post("/api/research/start", headers=OWN, json={"symbols": ["^NDX"], "source": "kendi", "code": PLAIN}).json()
    assert "started from here" in assistant.refused("stop_search", session_id=started["session_id"])
    while assistant.client.get("/api/research/active").json():
        time.sleep(0.05)


def test_slow_test_continues_as_a_job(assistant, monkeypatch):
    monkeypatch.setattr(calls, "WAIT", 0.0)
    answer = assistant.use("run_test", code=PLAIN, symbols=["^NDX"])
    assert answer["status"] == "running"
    monkeypatch.setattr(calls, "WAIT", 60.0)
    assert assistant.use("job_result", job_id=answer["job_id"])["history_id"] == history(assistant.client)[0]["id"]
    assert len(history(assistant.client)) == 1
    assert "No such job" in assistant.refused("job_result", job_id="yok")


def test_switching_off_drops_waiting_tests(assistant, monkeypatch):
    monkeypatch.setattr(calls, "WAIT", 0.0)
    started = [assistant.raw("run_test", code=PLAIN, symbols=["^NDX"], variants=[{"n": 20 + n}]) for n in range(calls.MAX_RUNNING + calls.MAX_WAITING + 3)]
    assert "Too many tests" in started[-1]["content"][0]["text"]
    assistant.client.post(SWITCH, headers=OWN, json={"acik": False})
    monkeypatch.setattr(calls, "WAIT", 60.0)
    assistant.turn_on()
    waiting = json.loads(started[calls.MAX_RUNNING + calls.MAX_WAITING - 1]["content"][0]["text"])["job_id"]
    assert "did not run" in assistant.refused("job_result", job_id=waiting)
    assistant.use("job_result", job_id=json.loads(started[0]["content"][0]["text"])["job_id"])
    assert len(history(assistant.client)) < calls.MAX_RUNNING + calls.MAX_WAITING


def test_crash_is_written_to_the_error_log(assistant, monkeypatch):
    def broken(*args):
        raise RuntimeError("bozuk araç")
    monkeypatch.setattr(guide, "topic_text", broken)
    assert "Error log" in assistant.refused("guide", topic="code")
    assert "bozuk araç" in json.dumps(assistant.client.get("/api/hatalar").json(), ensure_ascii=False)


def test_missing_symbols_are_named():
    answer = shape.mix({"portfolio": {}, "failed": {f"S{n}": "yok" for n in range(15)}, "curves": []})
    assert answer["failed_total"] == 15 and len(answer["failed"]) == shape.NAMED


def test_search_downloads_ratios_the_code_uses(assistant, monkeypatch):
    seen = []
    monkeypatch.setattr(fundamentals_pit, "want", lambda *texts: seen.append(texts))
    code = '@strateji(ad="Ucuz", parametreler={})\ndef k(f, g, p):\n    return f.close > g.sma(20), g.fk() > 20\n'
    finished(assistant, assistant.use("start_search", mode="own", code=code, symbols=["^NDX"]))
    assert any("g.fk()" in text for texts in seen for text in texts)


def test_scan_cannot_measure_returns_over_the_reserved_period(assistant):
    text = assistant.refused("scan", condition="close / shift(close, 500) > 1.5", universe="DAX40")
    assert "at most" in text
    assert "at most" in assistant.refused("scan", condition="close > shift(shift(close, 200), 200)", universe="DAX40")
    assert "at most" in assistant.refused("scan", condition="close / shift(close, --500) > 1.5", universe="DAX40")
    items = [item for group in presets.catalog() for item in group["items"]]
    long = [item["formula"] for item in items if tools.lookback(parse_formula(presets.render(item["id"], [spec["default"] for spec in item["params"]])).tree) > tools.SCAN_DAYS]
    assert items and long == []


@pytest.mark.parametrize("condition", [
    "shift(crosses_above(sma(close, 20), sma(close, 50)), 40) and close > shift(close, 40)",
    "shift(sma(close, 20), 40) > shift(sma(close, 50), 40) and change(close, 40) > 0",
    "bars_since(crosses_above(close, sma(close, 50))) > 40 and change(close, 40) > 0",
    "40 < bars_since(close > sma(close, 50))",
    "shift(crosses_above(close, sma(close, 50)), 10) and change(close, 10) > 0",
    "close > 1.2 * value_when(close > sma(close, 50), close)",
    "sum(crosses_above(close, sma(close, 50)), 60) > 0 and change(close, 60) > 0",
    "highest(close > sma(close, 50), 60) > 0",
    "change(sma(close, 20) - sma(close, 50), 40) > 0",
    "shift(close, 40) > shift(close, 60) and close > shift(close, 40)",
    "change(close, 60) > change(close, 40) and change(close, 40) > 0",
    "not (bars_since(crosses_above(close, sma(close, 50))) <= 1) and change(close, 40) > 0",
    "(bars_since(close > sma(close, 50)) <= 1) < 1 and change(close, 40) > 0",
    "shift(crosses_above(close, sma(close, 50)), 26) and change(close * 1, 26) > 0",
    "shift(crosses_above(close, sma(close, 50)), 26) and sum(change(close), 26) > 0",
    "bars_since(crosses_above(close, sma(close, 50))) <= 26 and cmo(26) > 0",
    "bars_since(crosses_above(close, sma(close, 50))) <= 26 and sum(close - shift(close, 1), 26) > 0",
    "sma(close / shift(close, 1), 250) > 1.001 and lowest(rsi(close, 14), 200) < 30",
    'bars_since(crosses_above(close, sma(close, 50))) <= 26 and close > onceki_donem(2, column="kapanis")',
    "lowest(rsi(close, 14), 60) < 30 and change(close, 60) > 0",
    "lowest(close - sma(close, 50), 60) < 0 and change(close, 60) > 0",
    "bars_since(crosses_above(close, sma(close, 50))) <= 10 and roc(10) > 0",
    "roc(40) > 0 and roc(60) > 0",
    "sma(shift(close, 40), 20) > sma(shift(close, 40), 50) and change(close, 40) > 0",
    "shift(close / open, 40) > 1.05 and close > shift(close, 40)",
    "shift(close, 40) > shift(open, 40) and close > shift(close, 40)",
    "sum(boga_mum(), 60) > 0 and change(close, 60) > 0",
    "close > fibonacci()", 'close > emir_blogu(column="boga_ust")', "close > halftrend(5)", "crosses_above(close, fibonacci())",  # G-1752
    "sum(elder_impulse() > 0, 60) > 0", "sum(elder_impulse(), 60) > 0 and change(close, 60) > 0",
    "close > camarilla(3) and roc(20) > 0", "close > cpr(3) and change(close, 60) > 0", "close > vwap_bant(3) and close > shift(close, 40)",
    "close > pivot(2) and close > pivot(3)",
])
def test_scan_refuses_old_events(assistant, condition):
    assert "describes today" in assistant.refused("scan", condition=condition, universe="DAX40")


@pytest.mark.parametrize("condition", [
    "rsi(close, 14) < 30 and close > sma(close, 200)", "bars_since(crosses_above(sma(close, 50), sma(close, 200))) <= 5",
    "5 >= bars_since(close > sma(close, 50))", "change(close, 250) / shift(close, 250) > 0.2", "close >= highest(high, 252) * 0.95",
    "sma(close, 50) > shift(sma(close, 50), 10)", "sma(rsi(close, 14), 30) > 50", "sum(crosses_above(close, sma(close, 50)), 5) > 0",
    'close > shift(ichimoku(column="senkou_a"), 26) and rsi(close, 14) < 70', "bars_since(crosses_above(sma(close, 50), sma(close, 200))) <= 15",
    "close > shift(close, 20)", "close > shift(close, --40)", "close > shift(close, -0)", "roc(120) > 10 and rsi(close, 14) < 60",
    "bollinger_width() <= lowest(bollinger_width(), 120)", "crosses_above(roc(20), 0)", "iff(bars_since(rsi(close, 14) < 30) <= 5, 1, 0) > 0",
    "close > shift(close, 20) and volume > 2 * sma(volume, 20)", "elder_impulse() > 0 and kdj() < 20", "close > camarilla()",
    'close > pivot(column="s1") and close < pivot(column="r1")', 'close > cpr(column="alt") and close < cpr(column="ust")'])
def test_scan_accepts_descriptions_of_today(condition):
    tree = parse_formula(condition).tree
    assert tools.describes_today(tree) and tools.lookback(tree) <= tools.SCAN_DAYS


def test_every_indicator_of_the_seventh_pack_is_sorted_by_what_it_remembers():
    """G-1752: pakete gösterge eklenirse taramada neyi gösterdiği burada kararlaştırılır."""
    source = (Path(tools.__file__).parents[1] / "indicators" / "seviyeler.py").read_text(encoding="utf-8")
    names = set(re.findall(r'^_add\("(\w+)"', source, re.M))
    today = {"hacim_seviyeleri", "bosluk", "kdj", "vidya", "mama", "ortalama_uzaklik", "islem_tutari", "takvim", "vix_vade", "move_endeksi",
             "kredi_istahi", "bakir_altin", "dolar_endeksi"}  # bugünün değeri ya da süresi yazılı ortalama
    assert len(names) == 25 and names == today | (names & (tools.EVENTS | tools.HELD_LEVELS | tools.RETURNS))
    assert not today & (tools.EVENTS | tools.HELD_LEVELS | tools.RETURNS)


def test_every_ready_made_scan_still_runs():
    for item in [item for group in presets.catalog() for item in group["items"]]:
        assert tools._is_preset(parse_formula(presets.render(item["id"], [spec["default"] for spec in item["params"]])).tree)


def test_year_missing_from_one_curve_is_empty():
    def points(*pairs):
        return [{"time": int(datetime(year, 6, 1, tzinfo=UTC).timestamp()), "value": value} for year, value in pairs]
    rows = shape.yearly(points((2019, 1.0), (2020, 2.0), (2021, 3.0)), points((2019, 1.0), (2021, 1.5)))
    assert rows == {"2019": [0.0, 0.0], "2020": [1.0, None], "2021": [0.5, None]}


# --- Favoriler, kayıtlı stratejiler, tarama ---

def test_favorite_is_added_to_the_users_lists(assistant):
    number = str(assistant.use("run_test", code=PLAIN, symbols=["^NDX"])["history_id"])
    assert "programı bir kez aç" in assistant.refused("add_favorite", id=number)  # ayar dosyası yokken yarım dosya kurulmaz
    write_settings({"vela.tema": "koyu", FAVORITES_KEY: json.dumps([{"name": "", "items": ["7"]}, {"name": "DAX", "items": []}])})
    assert assistant.use("add_favorite", id=number)["list"] == "Favoriler"
    assistant.use("add_favorite", id=number, list_name="dax")
    assistant.use("add_favorite", id=number, list_name="Yeni")
    assistant.use("add_favorite", id=number)
    assert favorite_lists() == [{"name": "", "items": ["7", number]}, {"name": "DAX", "items": [number]}, {"name": "Yeni", "items": [number]}]
    assert read_settings()["vela.tema"] == "koyu"
    assert "Unknown id" in assistant.refused("add_favorite", id="999")
    favorites = assistant.use("list_favorites")
    assert favorites["lists"]["DAX"] == [number] and [row["id"] for row in rows_of(favorites)] == [number]
    assert assistant.use("list_results", favorites_only=True)["total"] == 1
    with pytest.raises(ValueError):
        add_favorite(number, "a/b")


def test_saved_strategy_is_never_overwritten(assistant):
    saved = assistant.use("save_strategy", code=PLAIN, name="Deneme")
    assistant.refused("save_strategy", code=HEDGED, name="Deneme")
    files = assistant.use("list_strategies")["strategies"]
    assert len(files) == 1 and "icerde, ~icerde" in assistant.use("get_strategy", file=saved["file"])["code"]
    assert "Unknown file" in assistant.refused("get_strategy", file="../anahtarlar.env")


def test_overview_and_symbols(assistant):
    overview = assistant.use("overview")
    assert overview["reserved_from"] == "2022-01-01" and "running_search" not in overview and overview["universes"]
    found = assistant.use("find_symbols", text="nasdaq", asset_class="endeks")
    assert "^NDX" in {row["symbol"] for row in found["symbols"]}
    listed = assistant.use("scan_presets")["names"]
    first = next(iter(listed.values()))[0]
    assert "formula" in assistant.use("scan_presets", find=first)["columns"]
    # G-2010: ekrandaki sade ad ve eski teknik ad aynı koşulu bulur
    for words in ("çok düşmüş", "RSI eşiğin altında"):
        assert "rsi_alti" in str(assistant.use("scan_presets", find=words))
    coverage = rows_of(assistant.use("data_coverage", symbols=["^NDX", "YOK"]))
    assert coverage[0]["test_to"] == "2021-12-31" and coverage[1]["error"]
