"""Supabase'in programın kullandığı uçlarını taklit eden küçük sunucu (G-942). Yenileme jetonu her kullanımda değişir;
eskisi reddedilir (gerçeğinde kısa bir hoşgörü süresi var, burada yok: jeton iki kez kullanılırsa test düşsün)."""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl

KEY = "test-anahtari"


class FakeSupabase:
    def __init__(self, database=None):
        self.database = database  # `gecici_postgres.Database`: tablo istekleri orada, gerçek kurallarla çalışır
        self.users = {"ayse@example.com": {"id": "u-ayse", "password": "gizli-sifre"}}
        self.waiting: set[str] = set()  # onay bekleyen kimlikler (G-1130)
        self.birthdays: dict[str, str | None] = {}  # kimlik → doğum tarihi (G-1536); burada olmayan kişinin tarihi vardır
        self.site_users: set[str] = set()  # siteye girebilen kimlikler (G-1315)
        self.confirm_email = False  # panelde "Confirm email" açık: hesap açılır, oturum verilmez
        self.refresh: dict[str, str] = {}  # geçerli yenileme jetonu → e-posta
        self.access: dict[str, str] = {}
        self.calls: list[tuple[str, dict]] = []
        self.failure: tuple[int, dict] | None = None  # her isteğe bu cevap
        self.expires_in = 3600
        self.private: dict[str, bytes] = {}  # gizli deponun dosyaları: `bulut/veri.ts`'ye giden yol → içerik
        self.private_error: tuple[int, dict] | None = None
        self.downloads: list[dict] = []  # süreli bağlantıya gelen isteklerin başlıkları
        self.cut_off = False  # cevap yarıda kesilir
        self._counter = 0
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.do_POST()

            def do_POST(self):
                if self.path.startswith("/indir/"):  # süreli bağlantı: jeton istemez
                    owner.downloads.append(dict(self.headers))
                    data = owner.private[self.path.removeprefix("/indir/")]
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                owner.raw = self.rfile.read(int(self.headers["Content-Length"] or 0))
                body = json.loads(owner.raw or b"{}")
                status, answer = owner.handle(self.path, body, self.headers)
                data = json.dumps(answer).encode() if answer is not None else b""
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "/baska-yer")
                self.send_header("Content-Length", str(len(data) + (10 if owner.cut_off else 0)))
                self.end_headers()
                self.wfile.write(data)
                self.close_connection = True

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def handle(self, path, body, headers):
        self.calls.append((path, body))
        if self.failure:
            return self.failure
        if headers.get("apikey") != KEY:
            return 401, {"message": "Invalid API key"}
        email = self.access.get((headers.get("Authorization") or "").removeprefix("Bearer "))
        if path == "/auth/v1/token?grant_type=password":
            user = self.users.get(body["email"])
            if not user or user["password"] != body["password"]:
                return 400, {"code": 400, "error_code": "invalid_credentials", "msg": "Invalid login credentials"}
            return 200, self._tokens(body["email"])
        if path == "/auth/v1/signup":
            if body["email"] in self.users:
                return 422, {"code": 422, "error_code": "user_already_exists", "msg": "User already registered"}
            user = {"id": f"{len(self.users):08x}-0000-4000-8000-00000000000a", "password": body["password"]}
            self.users[body["email"]] = user
            self.waiting.add(user["id"])
            self.birthdays[user["id"]] = None
            return 200, {"id": user["id"], "email": body["email"]} if self.confirm_email else self._tokens(body["email"])
        if path == "/auth/v1/token?grant_type=refresh_token":
            email = self.refresh.pop(body["refresh_token"], None)
            if email is None:
                return 400, {"code": 400, "error_code": "refresh_token_not_found", "msg": "Invalid Refresh Token"}
            return 200, self._tokens(email)
        if path == "/rest/v1/rpc/site_izni":  # G-1315: jetonsuz sorulur, yalnız evet ya da hayır döner
            return 200, body["kisi"] in self.site_users
        if email is None:
            return 401, {"code": "PGRST301", "message": "JWT expired"}
        if path == "/auth/v1/logout?scope=local":
            self.refresh = {token: owner for token, owner in self.refresh.items() if owner != email}
            return 204, None
        if path == "/functions/v1/veri":
            if self.users[email]["id"] in self.waiting:
                return 403, {"code": "onay_yok"}
            return self.private_error or self._private(body["yol"])
        if path == "/rest/v1/uyeler?select=onayli,dogum":
            user = self.users[email]["id"]
            return 200, [{"onayli": user not in self.waiting, "dogum": self.birthdays.get(user, "1990-05-04")}]
        if path == "/rest/v1/rpc/dogum_yaz":
            user = self.users[email]["id"]
            if self.birthdays.get(user, "1990-05-04") is None:
                self.birthdays[user] = body["tarih"]
            return 204, None
        if self.database and path.startswith("/rest/v1/kayitlar?"):
            query = dict(parse_qsl(path.partition("?")[2]))
            return 200, self._select(self.users[email]["id"], query)
        if self.database and path == "/rest/v1/rpc/kayitlari_yaz":
            text = json.dumps(body["kayitlar"], ensure_ascii=False).encode("utf-8", "backslashreplace").decode()
            return 200, json.loads(self.database.run(
                f"select coalesce(json_agg(y), '[]') from kayitlari_yaz($veri${text}$veri$) y;", self.users[email]["id"]))
        if path == "/rest/v1/rpc/hesabimi_sil":
            del self.users[email]
            self.refresh = {token: owner for token, owner in self.refresh.items() if owner != email}
            return 204, None
        return 404, {"code": "404", "message": path}

    def _private(self, path):
        """`bulut/veri.ts`'nin cevap biçimi (kendisi: test_veri_islevi.py)."""
        if path == "releases/tags/veri-paketi":
            return 200, {"assets": json.loads(self.private[path])}
        if path not in self.private:
            return 404, {"code": "dosya_yok"}
        return 200, {"adres": f"{self.url}/indir/{path}"}

    def _tokens(self, email):
        self._counter += 1
        access, refresh = f"erisim-{self._counter}", f"yenileme-{self._counter}"
        self.access[access], self.refresh[refresh] = email, email
        return {"access_token": access, "refresh_token": refresh, "token_type": "bearer", "expires_in": self.expires_in,
                "user": {"id": self.users[email]["id"], "email": email}}

    def _select(self, user, query):
        """PostgREST'in programın kullandığı sorgu biçimi; tanınmayan alan testi düşürür."""
        assert query.keys() <= {"select", "surum", "order", "limit", "silindi"} and query["order"] == "surum.asc", query
        assert re.fullmatch(r"[a-z,]+", query["select"])
        where = [f"surum > {int(query['surum'].removeprefix('gt.'))}"]
        if "silindi" in query:
            assert query["silindi"] == "is.false"
            where.append("silindi is false")
        return json.loads(self.database.run(
            f"select coalesce(json_agg(s), '[]') from (select {query['select']} from kayitlar where {' and '.join(where)} "
            f"order by surum limit {int(query['limit'])}) s;", user))
