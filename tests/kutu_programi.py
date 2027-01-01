"""`test_site_kutusu.py`nin kutu yerine çalıştırdığı program: gerçek `python -m vela.web`, dosya yazmaları kaydedilerek.

Kullanım: python kutu_programi.py <kayıt dosyası> <program seçenekleri>. Kayıt, işletim sistemine giden her dosya açma,
taşıma, silme ve klasör açma çağrısından gelir (`sys.addaudithook`). Strateji kodunu çalıştıran alt süreç bu dosyayı
yeniden içe aktarır; kayıt orada da açılır. İnternete çıkılmaz: fiyat paketten gelir,
öteki istekler testin verdiği kapalı vekile (`HTTPS_PROXY`) takılır.
"""

import os
import sys

LOG = os.open(sys.argv[1], os.O_WRONLY | os.O_CREAT | os.O_APPEND)
WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
TARGETS = {"os.mkdir": (0,), "os.rename": (0, 1), "os.remove": (0,), "os.rmdir": (0,), "os.truncate": (0,),
           "os.link": (1,), "os.symlink": (1,), "sqlite3.connect": (0,)}


def note_writes(event, args):
    if event == "open":
        path, _, flags = args
        paths = [path] if isinstance(flags, int) and flags & WRITE else []
    else:
        paths = [args[place] for place in TARGETS.get(event, ())]
    for path in paths:
        if isinstance(path, (str, bytes, os.PathLike)):  # sayı: zaten açık bir dosya
            os.write(LOG, os.fsencode(os.path.abspath(os.fsdecode(path))) + b"\n")


sys.addaudithook(note_writes)


def no_internet(*args, **kwargs):
    raise ConnectionError("test internete çıkmaz")


if __name__ == "__main__":
    from vela.data import binance, loader
    from vela.web.__main__ import main

    loader._fetch_yfinance = no_internet
    binance._get = no_internet
    sys.argv = [sys.argv[0], *sys.argv[2:]]
    main()
