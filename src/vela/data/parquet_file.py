"""Parquet dosyasını okuma (G-1598). Programdaki bütün okumalar buradan geçer.

`pd.read_parquet(yol)` dosyayı Python ile açar ve pyarrow'a Python nesnesi verir. pyarrow'un okuma iş parçacıkları o
nesneyi, okuma bittikten az sonra bırakır; program tam o anda kapanıyorsa Python kapanışta takılır (3.13) ya da
"terminate called" ile çöker (3.12). Ölçüm: okuyup hemen kapanan süreçlerin %4–5'i. Dosyayı pyarrow kendisi açınca ortada
bırakılacak Python nesnesi kalmaz. Dosya burada kapatılır: Windows'ta açık kalan dosya silinemez ve değiştirilemez.
"""

from __future__ import annotations

import os

import pandas as pd


def read(path: str | os.PathLike, **options) -> pd.DataFrame:
    """`pd.read_parquet(path, **options)` ile aynı tablo."""
    import pyarrow as pa  # ağır modül: yalnız dosya okunurken yüklenir

    with pa.OSFile(os.fspath(path), "rb") as handle:
        return pd.read_parquet(handle, **options)
