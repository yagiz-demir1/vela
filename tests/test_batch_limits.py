"""07.12: en büyük hazır liste (Nikkei 225) toplu test ve taramada kullanılabilmeli."""

from vela.data.symbols import select_symbols
from vela.web import batch_api


def test_largest_builtin_list_fits_the_batch_limit():
    largest = max(len(select_symbols(index=tag)) for tag in ("BIST100", "NASDAQ100", "SP100", "FTSE100", "N225"))
    assert largest == 225
    assert batch_api.MAX_SYMBOLS >= largest
    # G-361 (11.12): S&P 500 ve fiyatı olan eski üyeleri (toplu testte üye oldukları günlerle) de sığar
    from vela.data import membership
    from vela.data.symbols import load_symbols
    catalog = set(load_symbols()["symbol"])
    former = [s for s in membership.former_members("SP500") if s in catalog]
    assert batch_api.MAX_SYMBOLS >= len(select_symbols(index="SP500")) + len(former)
