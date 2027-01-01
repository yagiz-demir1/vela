"""Ayarlar → Hesap (G-942): `vela.sync.account`'un sayfaya açılan kısmı. Jetonlar sayfaya hiç gitmez.

- `GET /api/hesap` → `{acik, eposta, kalici, sona_erdi}`; `acik` false ise bölüm görünmez.
- `POST /api/hesap/giris` `{eposta, sifre}` · `POST /api/hesap/cikis` · `POST /api/hesap/sil` `{sifre}`: yeni durumu döner.
- `POST /api/hesap/kayit` `{eposta, sifre, dogum}` (G-1130): üye olur ve giriş yapar. `GET /api/hesap/uyelik` → `{onayli, kod, dogum}`;
  giriş yoksa ya da sunucuya ulaşılamıyorsa üçü de null.
- `POST /api/hesap/dogum` `{dogum}` (G-1536): doğum tarihi eksik üye sonradan yazar.
- `POST /api/hesap/oturum` `{jeton}` (G-1326): yalnız site kipinde; girişte sitenin kapısı kutuyu hesaba bağlar (`vela.gate.link`).
- `POST /api/hesap/esitle` `{gorulen}` · `POST /api/hesap/bagla` `{secim, kimlik, gorulen}` (G-981): bir eşitleme turu / ilk bağlama
  sorusunun cevabı; `vela.sync.service` durumunu döner.
- `GET /api/hesap/gelen?tur=&anahtar=` → `{surum, kod, simdiki}` · `POST /api/hesap/gelen` `{tur, anahtar, surum, ekle, gorulen}` (G-982):
  başka bilgisayardan gelen kod; `ekle` false ise geri çevrilir. Kod eklenmeden çalışmaz.
"""

import threading
from typing import Callable, Literal

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from vela import site_mode
from vela.data import pack_sync, private_repo
from vela.sync.account import Account, AccountError, CloudUnreachable
from vela.sync.service import SyncService
from vela.web.backup import create_backup
from vela.web.ui_settings_api import read_settings


class Credentials(BaseModel):
    eposta: str = ""
    sifre: str = ""


class Birthday(BaseModel):
    dogum: str = ""


class SignUp(Credentials, Birthday):
    pass


class GateSession(BaseModel):
    jeton: str


class SyncRequest(BaseModel):
    gorulen: int | None = None


class LinkRequest(SyncRequest):
    secim: Literal["birlestir", "hesaptaki"]
    kimlik: str


class CodeDecision(SyncRequest):
    tur: str
    anahtar: str
    surum: int
    ekle: bool


def register_account_routes(app: FastAPI, *, check_own_page: Callable[[Request], None], results_db: str) -> None:
    account = Account()
    private_repo.use_account(account)
    service = SyncService(account, lambda: create_backup(read_settings(), results_db=results_db, suffix="-esitleme-oncesi"))

    def answer(action: Callable[[], None]) -> dict:
        try:
            action()
        except CloudUnreachable as error:
            raise HTTPException(503, str(error)) from None
        except AccountError as error:
            raise HTTPException(400, str(error)) from None
        return account.status()

    def download() -> None:
        # G-983: önceki başarısız denemenin bekleme süresi dolmadan da iner.
        threading.Thread(target=pack_sync.sync, kwargs={"force": True}, daemon=True).start()

    @app.get("/api/hesap")
    def get_account(request: Request) -> dict:
        check_own_page(request)  # e-posta başka siteye okunmasın
        return account.status()

    @app.post("/api/hesap/giris")
    def login(body: Credentials, request: Request) -> dict:
        check_own_page(request)
        state = answer(lambda: account.login(body.eposta, body.sifre))
        download()
        return state

    @app.post("/api/hesap/kayit")
    def register(body: SignUp, request: Request) -> dict:
        check_own_page(request)
        state = answer(lambda: account.register(body.eposta, body.sifre, body.dogum))
        download()  # onaysız hesabı sunucu geri çevirir: ekranlar nedenini buradan öğrenir
        return state

    @app.post("/api/hesap/oturum")
    def adopt(body: GateSession, request: Request) -> dict:
        check_own_page(request)
        if site_mode.address() is None:
            raise HTTPException(404, "Bu işlem yalnız sitede yapılır.")
        return answer(lambda: account.adopt(body.jeton))

    @app.get("/api/hesap/uyelik")
    def membership(request: Request) -> dict:
        check_own_page(request)
        try:
            member = account.membership()
        except AccountError:
            return {"onayli": None, "kod": None, "dogum": None}
        if member["onayli"] and pack_sync.read_state().get("error"):
            download()  # onay yeni verilmiş: sıradaki denemeyi beklemesin
        return member

    @app.post("/api/hesap/dogum")
    def set_birthday(body: Birthday, request: Request) -> dict:
        check_own_page(request)
        return answer(lambda: account.set_birthday(body.dogum))

    @app.post("/api/hesap/cikis")
    def logout(request: Request) -> dict:
        check_own_page(request)
        return answer(account.logout)

    @app.post("/api/hesap/sil")
    def delete(body: Credentials, request: Request) -> dict:
        check_own_page(request)
        return answer(lambda: account.delete(body.sifre))

    @app.post("/api/hesap/esitle")
    def sync(body: SyncRequest, request: Request) -> dict:
        check_own_page(request)
        return service.sync(body.gorulen)

    @app.post("/api/hesap/bagla")
    def link(body: LinkRequest, request: Request) -> dict:
        check_own_page(request)
        return service.link(body.secim, body.kimlik, body.gorulen)

    @app.get("/api/hesap/gelen")
    def incoming_code(tur: str, anahtar: str, request: Request) -> dict:
        check_own_page(request)
        found = service.code(tur, anahtar)
        if found is None:
            raise HTTPException(404, "Bu kod artık onay beklemiyor.")
        return found

    @app.post("/api/hesap/gelen")
    def decide_code(body: CodeDecision, request: Request) -> dict:
        check_own_page(request)
        return service.decide(body.tur, body.anahtar, body.surum, body.ekle, body.gorulen)
