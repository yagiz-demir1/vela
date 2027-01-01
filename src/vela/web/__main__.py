"""`python -m vela.web`: web uygulamasını bu bilgisayarda başlatır ve tarayıcıda açar (G-074).

Sunucu 127.0.0.1'i dinler: aynı ağdaki başka bir cihaz bağlanamaz. Başka bir ad (`--adres 0.0.0.0`) sadece site
kipinde verilebilir (G-1300, `vela.site_mode`): orada giriş kapısı programın önünde, yalıtım kutudadır.
"""

import argparse
import threading
import webbrowser

import uvicorn

from vela import site_mode
from vela.data import closing
from vela.web.app import create_app

HOST = "127.0.0.1"


def main() -> None:
    parser = argparse.ArgumentParser(description="Vela web uygulaması")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--tarayici-acma", action="store_true", help="Tarayıcıyı kendiliğinden açma")
    parser.add_argument("--adres", default=HOST, help="Dinlenen ad (varsayılan: sadece bu bilgisayar)")
    args = parser.parse_args()
    try:
        site = site_mode.address()
    except ValueError as error:
        parser.error(str(error))
    if site is None and args.adres != HOST:
        parser.error(f"--adres sadece site kipinde ({site_mode.SETTING}) verilebilir: program ağa açılmaz.")
    url = f"http://{HOST}:{args.port}/" if site is None else site.origin
    if site is None and not args.tarayici_acma:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    print(f"Vela: {url} (kapatmak için Ctrl+C)")
    uvicorn.run(create_app(), host=args.adres, port=args.port, log_level="warning")
    closing.begin()  # G-1393: süren toplu indirme çıkışı bekletmez


if __name__ == "__main__":
    main()
