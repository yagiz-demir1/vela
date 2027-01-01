"""G-129: hazır stratejiler ve kural kurucu API'si."""

from fastapi.testclient import TestClient

from vela.strategies.python_strategy import compile_strategy
from vela.strategies.sandbox import check_code
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"


def client(tmp_path):
    return TestClient(create_app(source=lambda *a: None, store_root=tmp_path / "depo",
                                 results_db=tmp_path / "s.sqlite"), base_url=BASE)


def test_templates_list_compilable_strategies_with_groups_and_params(tmp_path):
    items = client(tmp_path).get("/api/strategy/templates").json()
    assert [item["key"] for item in items][:5] == ["ortalama-kesisimi", "rsi-donusu", "momentum-12-1",
                                                   "bollinger-kirilimi", "macd"]
    assert len(items) == 13
    for item in items:
        check_code(item["code"])
        assert compile_strategy(item["code"]).name
        assert item["group"] and item["params"]


def test_template_code_with_new_params(tmp_path):
    """G-200: kod yazmadan parametre değiştirme."""
    c = client(tmp_path)
    response = c.post("/api/strategy/template-code", json={"key": "rsi-donusu", "params": {"alt": 25, "ust": 75}})
    assert response.status_code == 200, response.text
    assert compile_strategy(response.json()["code"]).params == {"pencere": 14, "alt": 25, "ust": 75}
    bad = c.post("/api/strategy/template-code", json={"key": "rsi-donusu", "params": {"alt": -5}})
    assert bad.status_code == 400 and "en az" in bad.json()["detail"]
    assert c.post("/api/strategy/template-code", json={"key": "yok", "params": {}}).status_code == 400


def test_rules_become_code(tmp_path):
    body = {
        "name": "Kesişim ve RSI",
        "entry": [{"left": {"name": "sma", "params": {"window": 20}}, "op": "crosses_above",
                   "right": {"name": "sma", "params": {"window": 50}}},
                  {"left": {"name": "rsi", "params": {"window": 14}}, "op": "<", "right": 70}],
        "exit": [{"left": {"name": "close"}, "op": "<", "right": {"name": "sma", "params": {"window": 50}}}],
        "entry_join": "ve", "exit_join": "veya", "direction": "uzun",
    }
    response = client(tmp_path).post("/api/strategy/rules-code", json=body)
    assert response.status_code == 200, response.text
    strategy = compile_strategy(response.json()["code"])
    assert strategy.name == "Kesişim ve RSI"
    assert strategy.params == {"sma_window": 20, "sma_window_2": 50, "rsi_window": 14, "esik_1": 70}


def test_exit_can_be_left_out(tmp_path):
    """G-1643: çıkış verilmezse giriş koşulu bozulunca çıkılır; boş liste ise hatadır."""
    c = client(tmp_path)
    body = {"name": "x", "entry": [{"left": {"name": "close"}, "op": ">", "right": {"name": "sma", "params": {"window": 50}}}]}
    for sent in (body, {**body, "exit": None}):
        response = c.post("/api/strategy/rules-code", json=sent)
        assert response.status_code == 200 and "return (c1), ~(c1)" in response.json()["code"], response.text
    assert c.post("/api/strategy/rules-code", json={**body, "exit": []}).status_code == 422


def test_bad_rules_are_400_or_422(tmp_path):
    c = client(tmp_path)
    rule = {"left": {"name": "yok"}, "op": ">", "right": 1}
    response = c.post("/api/strategy/rules-code", json={"name": "x", "entry": [rule], "exit": [rule]})
    assert response.status_code == 400 and "yok" in response.json()["detail"]
    ok = {"left": {"name": "close"}, "op": ">", "right": 1}
    assert c.post("/api/strategy/rules-code", json={"name": "x", "entry": [], "exit": [ok]}).status_code == 422
    assert c.post("/api/strategy/rules-code", json={"name": "x", "entry": [ok], "exit": [ok],
                                                    "direction": "yukari"}).status_code == 422


def test_templates_carry_their_rules_and_rules_code_accepts_them(tmp_path):
    """G-1642: "Kalıplarla backtest" kalıbın koşullarını forma yazar, form aynı biçimi geri yollar."""
    c = client(tmp_path)
    for item in c.get("/api/strategy/templates").json():
        response = c.post("/api/strategy/rules-code", json={"name": item["title"], **item["rules"]})
        assert response.status_code == 200, (item["key"], response.text)
        check_code(response.json()["code"])


def test_rule_with_an_own_indicator_and_an_earlier_bar(tmp_path, monkeypatch):
    """G-1640, G-1641: kayıtlı gösterge koda gömülür; silinmiş gösterge ve geçersiz mum sayısı anlaşılır hata verir."""
    monkeypatch.setenv("VELA_GOSTERGE_DIR", str(tmp_path / "gostergeler"))
    c = client(tmp_path)
    source = '@gosterge(ad="Yumuşak RSI", parametreler={"n": 14})\ndef y(f, g, p):\n    return g.rsi(p.n).rolling(3).mean()\n'
    assert c.post("/api/custom-indicators", json={"code": source}, headers={"origin": BASE}).status_code == 200
    part = {"name": "ozel:yumusak-rsi", "params": {"n": 9}}
    body = {"name": "x", "entry": [{"left": part, "op": "<", "right": 30}],
            "exit": [{"left": part, "op": ">", "right": {**part, "lag": 2}}]}
    response = c.post("/api/strategy/rules-code", json=body)
    assert response.status_code == 200, response.text
    code = response.json()["code"]
    check_code(code)
    assert compile_strategy(code).params == {"ozel_yumusak_rsi_n": 9, "esik_1": 30} and ".shift(2)" in code
    body["exit"][0]["right"]["lag"] = -1
    assert c.post("/api/strategy/rules-code", json=body).status_code == 422
    body["exit"][0]["right"] = 70
    c.delete("/api/custom-indicators/yumusak-rsi", headers={"origin": BASE})
    gone = c.post("/api/strategy/rules-code", json=body)
    assert gone.status_code == 400 and "silinmiş olabilir" in gone.json()["detail"]
