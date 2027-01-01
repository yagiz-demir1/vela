"""Sitenin kapısı (G-1315, `vela.gate`): giriş, site izni, oturum ve isteğin yalnız kişinin kendi kutusuna gitmesi.

Hesap sunucusu `sahte_supabase`, kutular bellekteki sahte sunuculardır; gerçek programla deneme
`tarayici/test_kapi_sayfasi.py`de.
"""

import asyncio
import base64
import json
import logging
import re
from ipaddress import ip_network
from pathlib import Path
from urllib.parse import unquote

import httpx
import pytest
from sahte_supabase import KEY, FakeSupabase
from starlette.testclient import TestClient as PlainClient

from vela import site_mode
from vela.gate import session
from vela.gate import __main__ as start
from vela.gate.access import CHECK_EVERY, REMEMBER_FAILURE, TRUST_WITHOUT_ANSWER, network_of
from vela.gate.app import BOX_URL, PER_PERSON, Gate
from vela.gate.link import KEEP, LINK
from vela.web.late_answer import PATH, PENDING, READY

REPO = Path(__file__).resolve().parents[1]
SITE = "https://app.velmast.com"
AYSE, BORA, CEM = "ayse@example.com", "bora@example.com", "cem@example.com"
IDS = {AYSE: "aaaaaaaa-0000-4000-8000-000000000001", BORA: "bbbbbbbb-0000-4000-8000-000000000002",
       CEM: "cccccccc-0000-4000-8000-000000000003"}
PASSWORD = "gizli-sifre"
SECRET = b"k" * 32
SETTINGS = "/api/arayuz-ayarlari"
LOGIN, SIGN_UP, LOGOUT = "/kapi/giris", "/kapi/uye-ol", "/kapi/cikis"

TUNNEL = "172.30.0.2"


class TestClient(PlainClient):
    """Tünelden gelen bağlantı."""

    __test__ = False

    def __init__(self, app, **options):
        super().__init__(app, **{"client": (TUNNEL, 50000), **options})


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


class Boxes:
    """Açık kutular: gelen istekleri kaydeder, kimin kutusu olduğunu söyler."""

    def __init__(self):
        self.open = {IDS[AYSE], IDS[BORA]}
        self.requests: list[tuple[str, httpx.Request, bytes]] = []
        self.headers = {}
        self.error: Exception | None = None
        self.linked: list[tuple[str, str]] = []  # (kutu, hesap jetonu): kapının bağladığı kutular (G-1326)
        self.link_answer: int | Exception = 200
        self.link_tries = 0

    async def answer(self, request: httpx.Request) -> httpx.Response:
        user = request.url.host.removeprefix("kutu-")
        if user not in self.open:
            raise httpx.ConnectError("kutu yok")
        if self.error:
            raise self.error
        if request.url.path == LINK:
            self.link_tries += 1
            if isinstance(self.link_answer, Exception):
                raise self.link_answer
            self.linked.append((user, json.loads(await request.aread())["jeton"]))
            assert (request.headers["host"], request.headers["origin"]) == ("app.velmast.com", SITE)
            return httpx.Response(self.link_answer)
        self.requests.append((user, request, await request.aread()))

        async def content():  # gerçek ağdaki gibi parça parça gelir
            yield json.dumps({"kutu": user}).encode()

        return httpx.Response(200, content=content(), headers=self.headers)

    @property
    def reached(self) -> list[str]:
        return [user for user, _, _ in self.requests]


@pytest.fixture
def cloud(monkeypatch):
    server = FakeSupabase()
    server.users = {email: {"id": user, "password": PASSWORD} for email, user in IDS.items()}
    server.site_users = {IDS[AYSE], IDS[BORA]}
    monkeypatch.setenv("VELA_BULUT_ADRESI", server.url)
    monkeypatch.setenv("VELA_BULUT_ANAHTARI", KEY)
    yield server
    server.close()


@pytest.fixture
def boxes():
    return Boxes()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def gate(cloud, boxes, clock, tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_WEB_ADRESI", SITE)
    return new_gate(boxes, clock, tmp_path)


def new_gate(boxes, clock, tmp_path, key=SECRET) -> Gate:
    return Gate(site_mode.address(), key, tmp_path / "kapi", full=tmp_path / "yer-yok",
                tunnel=ip_network(TUNNEL), transport=httpx.MockTransport(boxes.answer), clock=clock)


@pytest.fixture
def browser(gate):
    with TestClient(gate, base_url=SITE, follow_redirects=False) as client:
        client.get(f"{LOGIN}?dil=tr")  # aşağıdaki testler Türkçe metinleri arar
        yield client


def post(client, path, data=None, address="203.0.113.5", **headers):
    return client.post(path, data=data or {}, headers={"Origin": SITE, "CF-Connecting-IP": address, **headers})


def sign_in(client, email=AYSE, password=PASSWORD, address="203.0.113.5"):
    return post(client, LOGIN, {"eposta": email, "sifre": password}, address)


def mark(client) -> str:
    """Sayfanın açılışta öğrendiği kutu işareti (`kalici.js`)."""
    return client.get(SETTINGS).headers["X-Site-Kutu"]


# --- 1: oturumsuz istek ----------------------------------------------------------------------------------------------

def test_without_a_session_nothing_reaches_a_box(browser, boxes):
    page = browser.get("/")
    assert (page.status_code, page.headers["location"]) == (303, LOGIN)
    assert browser.get("/static/js/app.js").status_code == 303
    for method in ("GET", "PUT", "POST", "DELETE"):
        answer = browser.request(method, SETTINGS, headers={"Origin": SITE})
        assert (answer.status_code, answer.headers["X-Site-Kapi"]) == (401, "giris")
    assert browser.post("/", headers={"Origin": SITE}).status_code == 401
    assert boxes.requests == []


# --- 2: giriş --------------------------------------------------------------------------------------------------------

def test_login_gives_a_signed_cookie_and_opens_the_program(browser, boxes):
    answer = sign_in(browser)
    assert (answer.status_code, answer.headers["location"]) == (303, "/")
    cookie = answer.headers["set-cookie"]
    assert cookie.startswith("__Host-")
    assert {"HttpOnly", "Secure", "SameSite=Lax", "Path=/", f"Max-Age={30 * 24 * 3600}"} <= set(cookie.split("; "))
    assert "Domain" not in cookie
    assert browser.get("/").json() == {"kutu": IDS[AYSE]}


def test_wrong_password_gives_no_session(browser, boxes):
    answer = sign_in(browser, password="yanlis-sifre")
    assert answer.status_code == 400 and "set-cookie" not in answer.headers
    assert "E-posta ya da şifre yanlış." in answer.text and "yanlis-sifre" not in answer.text
    assert browser.get("/").status_code == 303 and boxes.requests == []


def test_password_and_tokens_are_never_written(cloud, browser, tmp_path, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    answer = sign_in(browser)
    browser.get("/")
    sign_in(browser, password="yanlis-sifre")
    post(browser, SIGN_UP, {"eposta": "yeni@example.com", "sifre": PASSWORD, "sifre2": PASSWORD, "dogum": "1990-05-04"})
    post(browser, LOGOUT)
    payload = base64.urlsafe_b64decode(answer.headers["set-cookie"].split("=", 1)[1].split(".")[0]).decode()
    out = capfd.readouterr()
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert files  # çıkış kaydı yazıldı
    texts = [caplog.text, out.out, out.err, payload, *(f"{path.name} {path.read_bytes()!r}" for path in files)]
    for secret in (PASSWORD, "yanlis-sifre", "erisim-", "yenileme-", AYSE):
        assert not any(secret in text for text in texts), secret


def test_account_session_ends_at_the_server_unless_the_box_takes_it(cloud, browser):
    assert "onay bekliyor" in sign_in(browser, CEM).text
    assert cloud.refresh == {}
    cloud.failure = None
    cloud.users[CEM]["id"] = "beklenmeyen-kimlik"
    assert sign_in(browser, CEM).status_code == 400
    assert cloud.refresh == {}


# --- Kutunun hesaba bağlanması (G-1326) -----------------------------------------------------------------------------------

def test_login_links_the_persons_own_box_once(cloud, browser, boxes):
    sign_in(browser)
    assert browser.get("/").status_code == 200 and browser.get(SETTINGS).status_code == 200
    assert boxes.linked == [(IDS[AYSE], next(iter(cloud.refresh)))]
    assert cloud.refresh == {boxes.linked[0][1]: AYSE}  # oturum artık kutunundur, kapı kapatmaz


def test_box_that_opens_later_is_linked_before_its_first_page(browser, boxes):
    boxes.open.clear()
    sign_in(browser)
    assert browser.get("/").status_code == 503 and boxes.linked == []
    boxes.open.add(IDS[AYSE])
    assert browser.get("/").status_code == 200
    assert [user for user, _ in boxes.linked] == [IDS[AYSE]]


@pytest.mark.parametrize("answer", [404, 503])
def test_refused_link_does_not_close_the_program_and_leaves_no_session_open(cloud, browser, boxes, answer):
    boxes.link_answer = answer
    sign_in(browser)
    assert browser.get("/").status_code == 200 and browser.get("/").status_code == 200
    assert len(boxes.linked) == 1  # bir kez denenir
    assert cloud.refresh == {}


def test_lost_answer_does_not_end_a_session_the_box_may_have_taken(cloud, browser, boxes):
    boxes.link_answer = httpx.ReadTimeout("sürdü")
    sign_in(browser)
    assert browser.get("/").status_code == 200 and browser.get("/").status_code == 200
    assert boxes.link_tries == 1 and len(cloud.refresh) == 1


def test_sessions_waiting_for_a_box_end_when_the_gate_stops(cloud, gate, boxes):
    boxes.open.clear()
    with TestClient(gate, base_url=SITE, follow_redirects=False) as client:
        sign_in(client)
        assert len(cloud.refresh) == 1
    assert cloud.refresh == {}


def test_token_waiting_for_a_box_is_dropped_after_a_while(cloud, gate, boxes, monkeypatch):
    from vela.gate import link

    assert KEEP <= 1800
    monkeypatch.setattr(link, "KEEP", 0.05)
    boxes.open.clear()

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(gate), base_url=SITE) as client:
            answer = await client.post(LOGIN, data={"eposta": AYSE, "sifre": PASSWORD}, headers={"Origin": SITE})
            assert answer.status_code == 303 and len(cloud.refresh) == 1
            for _ in range(200):
                if not cloud.refresh:
                    break
                await asyncio.sleep(0.02)
            boxes.open.add(IDS[AYSE])
            assert (await client.get("/")).status_code == 200

    asyncio.run(scenario())
    assert cloud.refresh == {} and boxes.linked == []


def test_second_login_while_waiting_replaces_the_first(cloud, browser, boxes):
    boxes.open.clear()
    sign_in(browser)
    first = set(cloud.refresh)
    sign_in(browser)
    boxes.open.add(IDS[AYSE])
    browser.get("/")
    assert len(boxes.linked) == 1 and boxes.linked[0][1] not in first


def test_link_address_is_closed_to_the_browser(browser, boxes):
    sign_in(browser)
    own = {"X-Site-Kutu": mark(browser)}
    for path in (LINK, LINK + "/", LINK.replace("oturum", "%6fturum")):
        assert post(browser, path, **own).status_code == 404
    assert [request.url.path for _, request, _ in boxes.requests] == [SETTINGS]


def test_the_gate_never_stores_the_account_even_where_the_desktop_would(browser, monkeypatch):
    from vela.sync import account

    monkeypatch.setattr(account, "can_store", lambda: True)
    monkeypatch.setattr(account, "protect", lambda data: data)
    account.session_path().parent.mkdir(parents=True, exist_ok=True)
    account.session_path().write_text("masaüstünün oturumu", encoding="utf-8")
    assert sign_in(browser).status_code == 303
    assert account.session_path().read_text(encoding="utf-8") == "masaüstünün oturumu"


# --- 3: üye olma ve onay bekleme --------------------------------------------------------------------------------------

def test_new_account_waits_for_approval_without_a_box(cloud, browser, boxes, tmp_path):
    form = {"eposta": "yeni@example.com", "sifre": PASSWORD, "sifre2": PASSWORD, "dogum": "1990-05-04"}
    answer = post(browser, SIGN_UP, form)
    code = cloud.users["yeni@example.com"]["id"][:8].upper()
    assert answer.status_code == 200 and code in answer.text and "onay bekliyor" in answer.text
    assert "set-cookie" not in answer.headers
    assert browser.get("/").status_code == 303
    assert boxes.requests == [] and list((tmp_path / "kapi" / "istek").iterdir()) == []


def test_existing_account_without_permission_waits_too(browser):
    answer = sign_in(browser, CEM)
    assert "CCCCCCCC" in answer.text and "set-cookie" not in answer.headers


def test_sign_up_explains_mistakes(browser):
    for form, text in (({"sifre2": "baska-sifre"}, "İki şifre aynı değil."), ({"sifre": "kisa", "sifre2": "kisa"}, "en az 8"),
                       ({"eposta": AYSE}, "bir hesap var"), ({"dogum": ""}, "Doğum tarihini yaz."),
                       ({"dogum": "2999-01-01"}, "geçerli değil")):
        answer = post(browser, SIGN_UP, {"eposta": "yeni@example.com", "sifre": PASSWORD, "sifre2": PASSWORD, "dogum": "1990-05-04", **form})
        assert answer.status_code == 400 and text in answer.text


def test_sign_up_page_asks_the_birthday_says_why_and_saves_it(cloud, browser):
    page = browser.get(SIGN_UP).text
    assert 'name="dogum" type="date" autocomplete="bday" required' in page and "yalnız sen ve programı yöneten kişi görür" in page
    assert 'name="dogum"' not in browser.get(LOGIN).text
    form = {"eposta": "yeni@example.com", "sifre": PASSWORD, "sifre2": "baska-sifre", "dogum": "1990-05-04"}
    assert 'value="1990-05-04"' in post(browser, SIGN_UP, form).text  # yanlıştan sonra yeniden yazılmasın
    assert post(browser, SIGN_UP, {**form, "sifre2": PASSWORD}).status_code == 200
    assert cloud.birthdays[cloud.users["yeni@example.com"]["id"]] == "1990-05-04"


# --- 4: herkes yalnız kendi kutusuna -----------------------------------------------------------------------------------

def test_each_session_reaches_only_its_own_box(gate, boxes):
    first, second = (TestClient(gate, base_url=SITE, follow_redirects=False) for _ in range(2))
    sign_in(first, AYSE)
    sign_in(second, BORA)
    other = IDS[BORA]
    attempts = ["/", f"/?kisi={other}", f"//kutu-{other}:8000/", f"/@kutu-{other}/", f"/api/x?url=http://kutu-{other}:8000/",
                "/api/%2e%2e/%2e%2e/", "/api/a%2Fb%0d%0aHost:%20kutu"]
    headers = {"X-Forwarded-Host": f"kutu-{other}", "X-Vela-Kisi": other, "Authorization": other, "X-Original-URL": f"/{other}"}
    for path in attempts:
        assert first.get(path, headers=headers).status_code == 200, path
    assert boxes.reached == [IDS[AYSE]] * len(attempts)
    assert second.get("/").json() == {"kutu": other}


def forged(change) -> str:
    """Anahtarı bilmeden değiştirilmiş çerez: içerik başka, imza eski."""
    body, _, signature = change["cookie"].partition(".")
    content = json.loads(base64.urlsafe_b64decode(body))
    content[change["place"]] = change["value"]
    return base64.urlsafe_b64encode(json.dumps(content).encode()).decode() + "." + signature


def test_forged_or_expired_cookies_are_refused(gate, boxes, clock, tmp_path):
    sessions = gate.sessions
    good = sessions.start(IDS[AYSE], clock.now)
    assert sessions.read(good, clock.now).user == IDS[AYSE]
    body, _, signature = good.partition(".")
    other_key = session.Sessions(b"x" * 32, tmp_path / "baska").start(IDS[AYSE], clock.now)
    bad = [forged({"cookie": good, "place": 0, "value": IDS[BORA]}), forged({"cookie": good, "place": 2, "value": clock.now + 9}),
           other_key, body, f"{body}.", f".{signature}", f"{body}.{signature[:-1]}", f"{body}.{signature.upper()}", "", ".", "ş.ş",
           f"{body}.{sessions.box_mark(IDS[AYSE])}", sessions.start(IDS[AYSE], clock.now - session.SECONDS),
           sessions.start(IDS[AYSE], clock.now + 3600)]
    for value in bad:
        assert sessions.read(value, clock.now) is None, value
        client = TestClient(gate, base_url=SITE, follow_redirects=False)
        raw = f"{session.COOKIE}={value}".encode("utf-8")
        assert client.get(SETTINGS, headers={"Cookie": raw}).status_code == 401, value
    double = f"{session.COOKIE}={good}; {session.COOKIE}={sessions.start(IDS[BORA], clock.now)}"
    assert TestClient(gate, base_url=SITE).get(SETTINGS, headers={"Cookie": double}).status_code == 401
    assert boxes.requests == []


def test_session_ends_after_thirty_days(browser, clock):
    sign_in(browser)
    clock.now += session.SECONDS - 1
    assert browser.get(SETTINGS).status_code == 200
    clock.now += 1
    assert browser.get(SETTINGS).status_code == 401


def test_only_real_account_ids_become_a_box_name(gate, cloud, browser):
    for user in ("../../etc", "kotu.example/#", IDS[AYSE].upper(), IDS[AYSE] + "\n", ""):
        with pytest.raises(ValueError):
            gate.sessions.start(user, 0)
    cloud.users[AYSE]["id"] = "u-ayse"
    cloud.site_users.add("u-ayse")
    assert "set-cookie" not in sign_in(browser).headers


def test_cookies_set_by_one_box_reach_nobody(gate, boxes):
    """Kutuda kişinin yazdığı kod çalışır; bütün kutular tarayıcıda aynı adrestir."""
    first, second = (TestClient(gate, base_url=SITE, follow_redirects=False) for _ in range(2))
    sign_in(first, AYSE)
    sign_in(second, BORA)
    boxes.headers = {"Set-Cookie": f"{session.COOKIE}=x; Path=/; Secure", "Clear-Site-Data": '"cookies"', "X-Site-Kapi": "giris",
                     "Service-Worker-Allowed": "/", "Cache-Control": "public, max-age=999", "Reporting-Endpoints": 'x="https://a.example"', "NEL": "{}",
                     "Access-Control-Allow-Origin": "*", "Refresh": "0", "Link": "</x>", "ETag": '"1"', "Content-Range": "bytes 0-1/2"}
    answer = first.get(SETTINGS)
    assert not {"set-cookie", "clear-site-data", "x-site-kapi", "service-worker-allowed", "reporting-endpoints", "nel", "refresh", "link",
                "access-control-allow-origin"} & set(answer.headers)
    assert (answer.headers["etag"], answer.headers["content-range"]) == ('"1"', "bytes 0-1/2")
    assert answer.headers["content-security-policy"] == "worker-src 'none'"
    assert answer.headers["cache-control"] == "no-store"  # .csv gibi adresleri Cloudflare saklayıp başkasına verirdi
    assert first.get("/static/js/app.js").headers["cache-control"] == "private, no-cache"
    second.get(SETTINGS)
    assert all("cookie" not in request.headers for _, request, _ in boxes.requests)


def test_marks_of_a_long_job_reach_the_page(browser, boxes):
    """G-1345: 25 saniyede bitmeyen işin kimliği ve sonucunun işareti cevap başlığında gelir."""
    sign_in(browser)
    boxes.headers = {PENDING: "is-1", READY: "is-1"}
    answer = browser.get(f"{PATH}is-1", headers={"X-Site-Kutu": mark(browser)})
    assert (answer.headers[PENDING], answer.headers[READY]) == ("is-1", "is-1")
    assert (boxes.requests[-1][0], boxes.requests[-1][1].url.path) == (IDS[AYSE], f"{PATH}is-1")


def raw_status(gate, user, raw_path, query=b"", *, clock, origins=(SITE.encode(),)) -> int:
    """Ham istek: `TestClient` adresi yollamadan önce kendisi sadeleştirirdi."""
    headers = [(b"host", b"app.velmast.com"), (b"cookie", f"{session.COOKIE}={gate.sessions.start(user, clock.now)}".encode()),
               (b"x-site-kutu", gate.sessions.box_mark(user).encode()), *((b"origin", origin) for origin in origins)]
    scope = {"type": "http", "method": "POST", "path": unquote(raw_path.decode()), "raw_path": raw_path, "query_string": query,
             "headers": headers, "client": (TUNNEL, 1)}
    sent = []

    async def receive():
        await asyncio.sleep(5)

    async def send(message):
        sent.append(message)

    asyncio.run(gate(scope, receive, send))
    return sent[0]["status"]


@pytest.mark.parametrize("path", ["/api/./x", "/a/../api/x", "/api/x/.", "/api/x/..", "/api//x", "//api/x",
                                  "/api\\x", "/api/x#y"])
def test_ambiguous_addresses_never_reach_a_box(gate, boxes, clock, path):
    assert raw_status(gate, IDS[AYSE], path.encode(), clock=clock) == 400
    assert boxes.requests == []


def test_ordinary_addresses_still_pass(gate, boxes, clock):
    for path in ("/", "/api/x/", "/api/listeler/a%23b%2Fc%5C..d", "/api/x.csv", "/api/x..y/%C3%A7"):
        assert raw_status(gate, IDS[AYSE], path.encode(), b"a=../%23&b=//", clock=clock) == 200, path
        assert boxes.requests[-1][1].url.raw_path == path.encode() + b"?a=../%23&b=//"
    assert raw_status(gate, IDS[AYSE], b"/api/x", b"a=#", clock=clock) == 400


def test_two_origins_are_refused(gate, boxes, clock):
    assert raw_status(gate, IDS[AYSE], b"/api/x", origins=(b"https://kotu.example", SITE.encode()), clock=clock) == 400
    assert boxes.requests == []


# --- 5: başlıklar ------------------------------------------------------------------------------------------------------

def test_identity_headers_are_dropped_and_the_host_is_the_site(browser, boxes):
    sign_in(browser)
    removed = ["Authorization", "Cookie", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "Forwarded", "X-Real-IP",
               "CF-Connecting-IP", "Cf-Access-Jwt-Assertion", "Remote-User", "X-Vela-Kisi", "X-Site-Kutu"]
    sent = {"X-Site-Kutu": mark(browser), "Origin": SITE, "X-Vela-Dil": "de", "Content-Type": "application/json"}
    fake = {name: "sahte" for name in removed if name not in ("X-Site-Kutu", "Cookie")}
    answer = browser.put(f"{SETTINGS}?a=%C3%A7&b=1%2F2", content=b'{"ayarlar": {}}', headers={**fake, **sent})
    assert answer.status_code == 200
    _, request, body = boxes.requests[-1]
    assert not {name.lower() for name in removed} & set(request.headers)
    assert request.headers.get_list("host") == ["app.velmast.com"]
    assert (request.headers["origin"], request.headers["x-vela-dil"]) == (SITE, "de")
    assert request.url.raw_path == f"{SETTINGS}?a=%C3%A7&b=1%2F2".encode() and body == b'{"ayarlar": {}}'


@pytest.mark.parametrize("host", ["kotu.example", "127.0.0.1:8080", "app.velmast.com.kotu.example", f"kutu-{IDS[BORA]}"])
def test_other_host_names_are_refused(browser, boxes, host):
    sign_in(browser)
    assert browser.get("/", headers={"Host": host}).status_code == 403 and boxes.requests == []


@pytest.mark.parametrize("path", [LOGIN, SIGN_UP, LOGOUT, SETTINGS])
def test_other_sites_cannot_post(browser, boxes, path):
    sign_in(browser)
    for origin in ("https://velmast.com", "https://robot.velmast.com", "null", "http://app.velmast.com"):
        assert post(browser, path, {"eposta": BORA, "sifre": PASSWORD}, Origin=origin).status_code == 403
    assert boxes.requests == []
    assert browser.get(SETTINGS).status_code == 200  # oturum duruyor


# --- 6: kutusu olmayan kişi --------------------------------------------------------------------------------------------

def test_missing_box_is_requested_once_with_a_file(browser, boxes, tmp_path):
    boxes.open.clear()
    sign_in(browser)
    page = browser.get("/")
    assert page.status_code == 503 and "Kutun hazırlanıyor" in page.text and 'http-equiv="refresh"' in page.text
    assert browser.get(SETTINGS).status_code == 503
    folder = tmp_path / "kapi" / "istek"
    assert [path.name for path in folder.iterdir()] == [IDS[AYSE]]
    boxes.open.add(IDS[AYSE])
    assert browser.get("/").json() == {"kutu": IDS[AYSE]}


def test_person_without_room_is_told_until_a_box_opens(browser, boxes, tmp_path):
    boxes.open.clear()
    sign_in(browser)
    (tmp_path / "yer-yok").mkdir()
    (tmp_path / "yer-yok" / IDS[BORA]).touch()  # başkasının işareti
    assert "Kutun hazırlanıyor" in browser.get("/").text
    (tmp_path / "yer-yok" / IDS[AYSE]).touch()
    page = browser.get("/")
    assert page.status_code == 503 and "Şu an boş yer yok" in page.text and 'http-equiv="refresh"' in page.text
    assert "boş yer yok" in browser.get(SETTINGS).json()["detail"]
    assert [path.name for path in (tmp_path / "kapi" / "istek").iterdir()] == [IDS[AYSE]]  # yer açılınca görev yine görsün
    boxes.open.add(IDS[AYSE])
    assert browser.get("/").status_code == 200  # işaret kalmış olsa da açık kutu açılır


def test_box_that_stops_answering_is_not_a_missing_box(browser, boxes, tmp_path):
    sign_in(browser)
    boxes.error = httpx.ReadError("kesildi")
    assert browser.get(SETTINGS).status_code == 503 and browser.get("/").status_code == 503
    assert list((tmp_path / "kapi" / "istek").iterdir()) == []


def test_abandoned_requests_free_their_place(gate, boxes, clock):
    """Kutu cevap vermez, tarayıcı vazgeçer: sonraki istekler sonsuza dek beklemez."""
    cookie = f"{session.COOKIE}={gate.sessions.start(IDS[AYSE], clock.now)}".encode()
    scope = {"type": "http", "method": "GET", "path": "/api/x", "raw_path": b"/api/x", "query_string": b"",
             "headers": [(b"host", b"app.velmast.com"), (b"cookie", cookie)], "client": ("127.0.0.1", 1)}
    ended = []

    async def stalled(request):
        try:
            await asyncio.sleep(60)
        finally:
            ended.append(request)

    async def run():
        gate.boxes = httpx.AsyncClient(transport=httpx.MockTransport(stalled))
        leave, sent = asyncio.Event(), []

        async def receive():
            await leave.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        waiting = [asyncio.create_task(gate(scope, receive, send)) for _ in range(PER_PERSON + 5)]
        await asyncio.sleep(0.3)
        leave.set()
        await asyncio.wait_for(asyncio.gather(*waiting), 5)
        assert len(ended) >= PER_PERSON and sent == []
        assert not gate._slots[IDS[AYSE]].locked()

    asyncio.run(run())


def test_gates_own_answers_carry_the_mark_too(browser, boxes):
    """Açılıştaki ilk istek 503 alsa da sayfa kutusunun işaretini öğrenir."""
    sign_in(browser)
    known = mark(browser)
    boxes.open.clear()
    assert mark(browser) == known


# --- 7: izin ve çıkış --------------------------------------------------------------------------------------------------

def permission_questions(cloud) -> int:
    return sum(path == "/rest/v1/rpc/site_izni" for path, _ in cloud.calls)


def test_permission_is_asked_once_a_day_and_its_end_closes_the_session(cloud, browser, clock, boxes):
    answer = sign_in(browser)
    cookie = answer.headers["set-cookie"].split(";")[0]
    for _ in range(5):
        assert browser.get(SETTINGS).status_code == 200
    assert permission_questions(cloud) == 1
    cloud.site_users.clear()
    clock.now += CHECK_EVERY - 1
    assert browser.get(SETTINGS).status_code == 200
    clock.now += 1
    before = len(boxes.requests)
    ended = browser.get(SETTINGS)
    assert ended.status_code == 401 and "Max-Age=0" in ended.headers["set-cookie"]
    cloud.site_users.add(IDS[AYSE])  # izin geri verilse de biten oturum dönmez
    assert browser.get(SETTINGS, headers={"Cookie": cookie}).status_code == 401
    assert len(boxes.requests) == before


def test_short_outage_of_the_account_server_does_not_throw_people_out(cloud, browser, clock):
    sign_in(browser)
    cloud.failure = 503, {}
    clock.now += CHECK_EVERY
    assert browser.get(SETTINGS).status_code == 200
    asked = permission_questions(cloud)
    assert browser.get(SETTINGS).status_code == 200 and permission_questions(cloud) == asked  # her istekte sormaz
    clock.now += TRUST_WITHOUT_ANSWER
    asked = permission_questions(cloud)
    assert browser.get(SETTINGS).status_code == 503
    assert browser.get("/").status_code == 503
    assert permission_questions(cloud) == asked + 1  # bekleyen istekler aynı soruyu sırayla yeniden sormaz
    cloud.failure = None
    clock.now += REMEMBER_FAILURE
    assert browser.get(SETTINGS).status_code == 200


def test_restarted_gate_keeps_sessions_but_asks_permission_first(cloud, gate, boxes, clock, tmp_path):
    first = TestClient(gate, base_url=SITE, follow_redirects=False)
    cookie = sign_in(first).headers["set-cookie"].split(";")[0]
    restarted = TestClient(new_gate(boxes, clock, tmp_path), base_url=SITE, follow_redirects=False)
    cloud.failure = 503, {}
    assert restarted.get(SETTINGS, headers={"Cookie": cookie}).status_code == 503 and boxes.requests == []
    cloud.failure = None
    clock.now += REMEMBER_FAILURE
    assert restarted.get(SETTINGS, headers={"Cookie": cookie}).status_code == 200


def test_logout_ends_the_session_everywhere(gate, browser, boxes, clock, tmp_path):
    cookie = sign_in(browser).headers["set-cookie"].split(";")[0]
    answer = post(browser, LOGOUT)
    assert (answer.status_code, answer.headers["location"]) == (303, LOGIN)
    assert "Max-Age=0" in answer.headers["set-cookie"] and "storage" in answer.headers["clear-site-data"]
    restarted = TestClient(new_gate(boxes, clock, tmp_path), base_url=SITE)
    for client in (browser, restarted):  # çerezin kopyası da geçmez, kapı yeniden başlasa da
        assert client.get(SETTINGS, headers={"Cookie": cookie}).status_code == 401
    assert browser.get(LOGOUT).status_code == 404  # bağlantıyla çıkış yaptırılamaz


def test_logout_works_even_when_the_disk_is_full(browser, monkeypatch):
    cookie = sign_in(browser).headers["set-cookie"].split(";")[0]

    def full(*args, **kwargs):
        raise OSError("disk dolu")

    monkeypatch.setattr(Path, "write_text", full)
    answer = post(browser, LOGOUT)
    assert answer.status_code == 303 and "Max-Age=0" in answer.headers["set-cookie"]
    assert browser.get(SETTINGS, headers={"Cookie": cookie}).status_code == 401


def test_old_logout_records_are_cleaned(gate, clock, tmp_path):
    def ended():
        return len(list((tmp_path / "kapi" / "cikis").iterdir()))

    for days in (0, 31):
        clock.now += days * 24 * 3600
        gate.sessions.end(gate.sessions.read(gate.sessions.start(IDS[AYSE], clock.now), clock.now), clock.now)
        assert ended() == 1


# --- 8: deneme sınırı ve arama motorları --------------------------------------------------------------------------------

def test_five_attempts_a_minute_per_address(cloud, browser, clock):
    for number in range(5):
        assert sign_in(browser, f"{number}@example.com", "yanlis").status_code == 400
    asked = len(cloud.calls)
    assert sign_in(browser).status_code == 429
    assert post(browser, SIGN_UP, {"eposta": "y@example.com", "sifre": PASSWORD, "sifre2": PASSWORD, "dogum": "1990-05-04"}).status_code == 429
    assert len(cloud.calls) == asked  # sınırdaki deneme hesap sunucusuna gitmez
    assert sign_in(browser, address="203.0.113.6").status_code == 303
    clock.now += 60
    assert sign_in(browser).status_code == 303


def test_guessing_one_password_is_limited_but_does_not_lock_the_owner_out(browser, clock):
    for number in range(10):
        clock.now += 20
        assert sign_in(browser, AYSE, "yanlis").status_code == 400
    clock.now += 60
    assert sign_in(browser, AYSE.upper()).status_code == 429
    assert sign_in(browser, address="198.51.100.99").status_code == 303  # hesabın sahibi kendi bağlantısından girer
    for number in range(90):
        assert sign_in(browser, AYSE, "yanlis", address=f"198.51.100.{number}").status_code == 400
    assert sign_in(browser, address="198.51.100.200").status_code == 429  # adres değiştirmek de sınırsız değildir
    clock.now += 900
    assert sign_in(browser).status_code == 303


def test_outages_and_sign_ups_do_not_count_as_wrong_passwords(cloud, browser, clock):
    for failure in ((503, {}), (429, {})):
        cloud.failure = failure
        for _ in range(12):
            clock.now += 20
            assert sign_in(browser).status_code == 400
    cloud.failure = None
    for _ in range(12):
        clock.now += 20
        assert post(browser, SIGN_UP, {"eposta": AYSE, "sifre": PASSWORD, "sifre2": PASSWORD, "dogum": "1990-05-04"}).status_code == 400
    clock.now += 60
    assert sign_in(browser).status_code == 303


def test_code_in_a_box_cannot_reach_the_gate(cloud, gate, browser, boxes):
    """Kutu kapıyla aynı ağdadır: uydurma adreslerle deneme yapıp başkasının girişini kilitleyemez."""
    inside = TestClient(gate, base_url=SITE, client=("172.31.5.2", 40000), follow_redirects=False)
    for number in range(120):
        assert sign_in(inside, AYSE, "yanlis", address=f"198.51.100.{number}").status_code == 403
    cookie = sign_in(browser).headers["set-cookie"].split(";")[0]
    assert inside.get(SETTINGS, headers={"Cookie": cookie, "X-Forwarded-For": TUNNEL}).status_code == 403
    assert boxes.requests == [] and len([path for path, _ in cloud.calls if "password" in path]) == 1
    health = TestClient(gate, base_url="http://127.0.0.1:8080", client=("127.0.0.1", 1))
    assert health.get("/robots.txt").status_code == 200


def test_one_ipv6_network_counts_as_one_address():
    assert network_of("2001:db8:1:2::1") == network_of("2001:db8:1:2:ffff::9") != network_of("2001:db8:1:3::1")
    assert network_of("203.0.113.5") == "203.0.113.5" and network_of("uydurma") == network_of("")


def test_every_answer_is_closed_to_search_engines(browser, boxes):
    answers = [browser.get("/"), browser.get(LOGIN), browser.get(SIGN_UP), browser.get(SETTINGS), browser.get("/kapi/yok"),
               sign_in(browser, CEM), sign_in(browser), browser.get("/"), browser.get("/", headers={"Host": "kotu.example"})]
    boxes.open.clear()
    answers.append(browser.get("/"))
    for answer in answers:
        assert answer.headers.get_list("x-robots-tag") == ["noindex, nofollow"], answer.url
        assert answer.headers["cache-control"] == "no-store"
    assert "Disallow: /\n" in browser.get("/robots.txt").text


# --- Ek şart: eski sekme --------------------------------------------------------------------------------------------------

def test_page_of_one_person_cannot_act_in_another_persons_box(browser, boxes):
    sign_in(browser, AYSE)
    old = mark(browser)
    sign_in(browser, BORA)  # aynı tarayıcı, öbür sekme
    new = mark(browser)
    assert old != new
    boxes.requests.clear()
    for method in ("PUT", "POST", "DELETE", "GET"):
        answer = browser.request(method, SETTINGS, headers={"Origin": SITE, "X-Site-Kutu": old})
        assert (answer.status_code, answer.headers["X-Site-Kapi"]) == (409, "yenile")
    assert browser.put(SETTINGS, headers={"Origin": SITE}).status_code == 409  # işaretsiz değişiklik de geçmez
    assert boxes.requests == []
    assert browser.put(SETTINGS, headers={"Origin": SITE, "X-Site-Kutu": new}).status_code == 200


# --- Kurulum dosyası --------------------------------------------------------------------------------------------------------

def test_the_gate_box_has_no_docker_no_port_and_no_access_to_people():
    text = (REPO / "bulut" / "site" / "kapi-compose.ornek.yml").read_text(encoding="utf-8")
    for line in ('user: "10002:10002"', "read_only: true", "cap_drop: [ALL]", "no-new-privileges:true", "mem_limit: 512m",
                 f"VELA_KAPI_TUNEL: {TUNNEL} "):
        assert line in text, line
    assert "ports:" not in text and "docker.sock" not in text
    volumes = re.findall(r"^      - (/srv/\S+)$", text, re.M)
    assert volumes == ["/srv/adiutorius/kapi:/kapi", "/srv/adiutorius/yer-yok:/yer-yok:ro",
                       "/srv/adiutorius/gizli/kapi_anahtari:/run/secrets/kapi_anahtari:ro"]
    box = (REPO / "bulut" / "site" / "docker-compose.ornek.yml").read_text(encoding="utf-8")
    assert "container_name: kutu-${KISI" in box and BOX_URL == "http://kutu-{kisi}:8000"


# --- Sayfalar ve başlatma --------------------------------------------------------------------------------------------------

def test_pages_open_in_english_whatever_the_browser_speaks(gate):
    with TestClient(gate, base_url=SITE, follow_redirects=False) as visitor:
        for accept in ("tr-TR,tr;q=0.9", "de-DE", "fr", ""):
            for path, text in ((LOGIN, "Sign in"), (SIGN_UP, "Create account")):
                page = visitor.get(path, headers={"Accept-Language": accept})
                assert '<html lang="en">' in page.text and f"<h1>{text}</h1>" in page.text
                assert "set-cookie" not in page.headers
        assert "kendi sayfasından" not in visitor.post(LOGIN).text


def test_chosen_language_stays(gate):
    with TestClient(gate, base_url=SITE, follow_redirects=False) as visitor:
        for language, text, wrong in (("tr", "Giriş yap", "E-posta ya da şifre yanlış."), ("de", "Anmelden", None), ("en", "Sign in", None)):
            assert f'href="{LOGIN}?dil={language}"' in visitor.get(LOGIN).text
            assert f"<h1>{text}</h1>" in visitor.get(f"{LOGIN}?dil={language}").text
            assert f"<h1>{text}</h1>" in visitor.get(LOGIN).text
            answer = sign_in(visitor, AYSE, "yanlis")
            assert f'<html lang="{language}">' in answer.text and (wrong is None or wrong in answer.text)
        for unknown in ("fr", "../../x", "%22%3E%3Cscript%3E"):
            page = visitor.get(f"{LOGIN}?dil={unknown}")
            assert "set-cookie" not in page.headers and '<html lang="en">' in page.text and "<script" not in page.text


def test_pages_run_no_script_and_escape_input(browser):
    page = browser.get(LOGIN)
    assert "script-src" not in page.text and "default-src 'none'" in page.headers["content-security-policy"]
    assert "<script>" not in sign_in(browser, '"><script>alert(1)</script>', "x").text


def test_every_page_text_is_translated():
    import ast
    import inspect

    from vela.gate import app, pages

    texts = {pages.PREPARING, pages.FULL, app.TOO_MANY}
    for module in (app, pages):
        for node in ast.walk(ast.parse(inspect.getsource(module))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in (
                    "t", "texts", "_page", "_field", "page", "problem", "_not_now"):
                texts |= {arg.value for arg in node.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                          and arg.value[:1].isupper()}
    assert len(texts) > 15
    for language in ("en", "de"):
        assert sorted(texts - set(pages._dictionary(language))) == [], language


def test_oversized_or_broken_forms_are_refused(cloud, browser):
    for content in (b"eposta=" + b"a" * 9000, b"eposta=%ff&sifre=x", b"&".join(b"a=1" for _ in range(20)), b""):
        answer = browser.post(LOGIN, content=content, headers={"Origin": SITE, "Content-Type": "application/x-www-form-urlencoded"})
        assert answer.status_code == 400
    assert cloud.calls == []


def test_gate_does_not_start_with_missing_or_weak_settings(cloud, monkeypatch, tmp_path):
    key = tmp_path / "anahtar"
    key.write_bytes(SECRET)
    good = {"VELA_WEB_ADRESI": SITE, "VELA_KAPI_ANAHTAR_DOSYASI": str(key), "VELA_KAPI_KLASORU": str(tmp_path / "kapi"),
            "VELA_KAPI_YER_YOK": str(tmp_path / "yer-yok"),
            "VELA_KAPI_TUNEL": TUNNEL}
    for name, value in good.items():
        monkeypatch.setenv(name, value)
    assert start.build().box_url == "http://kutu-{kisi}:8000"
    weak = tmp_path / "zayif"
    weak.write_bytes(b"kisa")
    for name, value in (("VELA_WEB_ADRESI", ""), ("VELA_KAPI_ANAHTAR_DOSYASI", ""), ("VELA_KAPI_ANAHTAR_DOSYASI", str(weak)),
                        ("VELA_KAPI_ANAHTAR_DOSYASI", str(tmp_path / "yok")), ("VELA_KAPI_KLASORU", ""), ("VELA_KAPI_YER_YOK", ""),
                        ("VELA_KAPI_KUTU", "http://kutu:8000"), ("VELA_KAPI_TUNEL", ""), ("VELA_KAPI_TUNEL", "tunel"),
                        ("VELA_BULUT_ADRESI", "http://acik.example")):
        with monkeypatch.context() as change:
            change.setenv(name, value)
            with pytest.raises(ValueError):
                start.build()
