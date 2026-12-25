"""`python -m vela.gate`: kapıyı başlatır (kurulum: `bulut/site/KURULUM.md`). Ayar eksik ya da yanlışsa açılmaz.

- `VELA_WEB_ADRESI`: sitenin adresi; kutulardakiyle aynı.
- `VELA_KAPI_ANAHTAR_DOSYASI`: çerez anahtarının dosyası (en az 32 bayt). Anahtar değişince herkes yeniden giriş yapar.
- `VELA_KAPI_KLASORU`: istek dosyaları (`istek/`) ve bitirilen oturumlar (`cikis/`).
- `VELA_KAPI_YER_YOK`: kutu açma görevinin, yer kalmadığı için kutusu açılamayanları yazdığı klasör; kapı yalnız okur.
- `VELA_KAPI_TUNEL`: Cloudflare tünelinin kapının ağındaki adresi (ör. `172.30.0.2`); başka yerden gelen istek reddedilir.
- `VELA_KAPI_KUTU`: kutuların adresi, `{kisi}` yerine hesabın kimliği gelir (varsayılan `http://kutu-{kisi}:8000`).
"""

from __future__ import annotations

import argparse
import ipaddress
import os
from pathlib import Path

import uvicorn

from vela import site_mode
from vela.gate.app import BOX_URL, Gate
from vela.sync import account


def build() -> Gate:
    """Ayarlardan kapı; eksik ya da yanlış ayarda ValueError."""
    site = site_mode.address()
    if site is None:
        raise ValueError(f"{site_mode.SETTING} gerekli (ör. https://app.velmast.com).")
    if not account.configured():
        raise ValueError("Hesap sunucusunun adresi ayarlı değil.")
    names = ("VELA_KAPI_ANAHTAR_DOSYASI", "VELA_KAPI_KLASORU", "VELA_KAPI_YER_YOK", "VELA_KAPI_TUNEL")
    values = {name: os.environ.get(name, "") for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ValueError(f"Eksik ayar: {', '.join(missing)}")
    box_url = os.environ.get("VELA_KAPI_KUTU") or BOX_URL
    if "{kisi}" not in box_url:
        raise ValueError("VELA_KAPI_KUTU içinde {kisi} olmalı: yoksa herkes aynı kutuya giderdi.")
    tunnel = ipaddress.ip_network(values["VELA_KAPI_TUNEL"])  # yanlış yazılmışsa ValueError
    try:
        key = Path(values["VELA_KAPI_ANAHTAR_DOSYASI"]).read_bytes().strip()
        return Gate(site, key, Path(values["VELA_KAPI_KLASORU"]), full=Path(values["VELA_KAPI_YER_YOK"]),
                    tunnel=tunnel, box_url=box_url)
    except OSError as error:
        raise ValueError(f"Kapının dosyası açılamadı: {error}") from None


def main() -> None:
    parser = argparse.ArgumentParser(description="Sitenin giriş kapısı")
    parser.add_argument("--adres", default="127.0.0.1", help="Dinlenen ad (varsayılan: sadece bu bilgisayar)")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    try:
        gate = build()
    except ValueError as error:
        parser.error(str(error))
    # İstek günlüğü kapalı: adreslerde sembol ve strateji adları geçer. proxy_headers: istemcinin yazdığı adrese güvenilmez.
    uvicorn.run(gate, host=args.adres, port=args.port, log_level="warning", access_log=False, proxy_headers=False,
                server_header=False, timeout_keep_alive=120)


if __name__ == "__main__":
    main()
