"""Uzun Vade sepetlerinin API'si (G-2310); kurallar `vela.ui.baskets` içinde."""

from typing import Callable

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from vela.ui import baskets


class Asset(BaseModel):
    sembol: str
    pay: float = 0


class BasketUpdate(BaseModel):
    """`eski_ad`: düzenlenen sepetin adı; yeni sepette boş."""
    yontem: str
    varliklar: list[Asset]
    eski_ad: str | None = None


def register_basket_routes(app: FastAPI, *, check_own_page: Callable) -> None:
    own_page = [Depends(check_own_page)]

    @app.get("/api/baskets")
    def get_baskets() -> list[dict]:
        return [{"ad": name, **basket} for name, basket in baskets.load_baskets().items()]

    @app.put("/api/baskets/{name}", dependencies=own_page)
    def put_basket(name: str, body: BasketUpdate) -> dict:
        try:
            basket = baskets.save_basket(name, body.yontem, [row.model_dump() for row in body.varliklar], body.eski_ad)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return {"ad": name.strip(), **basket}

    @app.delete("/api/baskets/{name}", dependencies=own_page)
    def delete_basket(name: str) -> dict:
        if not baskets.delete_basket(name):
            raise HTTPException(404, f"Sepet bulunamadı: {name}")
        return {"status": "ok"}
