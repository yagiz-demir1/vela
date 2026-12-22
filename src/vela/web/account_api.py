"""Ayarlar → Hesap (G-942): `vela.sync.account`'un sayfaya açılan kısmı. Jetonlar sayfaya hiç gitmez.

- `GET /api/hesap` → `{acik, eposta, kalici, sona_erdi}`; `acik` false ise bölüm görünmez.
- `POST /api/hesap/giris` `{eposta, sifre}` · `POST /api/hesap/cikis` · `POST /api/hesap/sil` `{sifre}`: yeni durumu döner.
"""

from typing import Callable

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from vela.sync.account import Account, AccountError, CloudUnreachable


class Credentials(BaseModel):
    eposta: str = ""
    sifre: str = ""


def register_account_routes(app: FastAPI, *, check_own_page: Callable[[Request], None]) -> None:
    account = Account()

    def answer(action: Callable[[], None]) -> dict:
        try:
            action()
        except CloudUnreachable as error:
            raise HTTPException(503, str(error)) from None
        except AccountError as error:
            raise HTTPException(400, str(error)) from None
        return account.status()

    @app.get("/api/hesap")
    def get_account(request: Request) -> dict:
        check_own_page(request)  # e-posta başka siteye okunmasın
        return account.status()

    @app.post("/api/hesap/giris")
    def login(body: Credentials, request: Request) -> dict:
        check_own_page(request)
        return answer(lambda: account.login(body.eposta, body.sifre))

    @app.post("/api/hesap/cikis")
    def logout(request: Request) -> dict:
        check_own_page(request)
        return answer(account.logout)

    @app.post("/api/hesap/sil")
    def delete(body: Credentials, request: Request) -> dict:
        check_own_page(request)
        return answer(lambda: account.delete(body.sifre))
