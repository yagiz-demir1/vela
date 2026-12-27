"""Ekonomik takvim testleri için kaynak sayfaların kayıtlı kopyaları (07.12.2026'da GitHub makinesinden indirildi;
`tests/fixtures/takvim/`, okuyucunun baktığı kısımlar bırakılarak kısaltıldı). İnternete çıkılmaz."""

from pathlib import Path

from vela.data import calendar_fetch as cf

FOLDER = Path(__file__).resolve().parent / "fixtures" / "takvim"
TODAY = "2026-12-07"


def fixture_map() -> dict[str, str]:
    urls = {
        cf.URLS["fed"]: "fed_fomc.html", cf.URLS["ecb"]: "ecb_takvim.html", cf.URLS["boe"]: "boe_mpc.html",
        cf.URLS["boj"]: "boj_mpm.html", cf.URLS["tcmb"]: "tcmb_takvim.html",
        cf.URLS["eurostat_takvim"]: "eurostat_takvim.ics", cf.URLS["ecb_hicp"]: "ecb_hicp.csv",
        cf.URLS["ons_seri"]: "ons_d7g7.json", cf.URLS["ons_son"]: "ons_son.html", cf.URLS["ons_onceki"]: "ons_onceki.html",
        cf.URLS["ons_yaklasan"].format(offset=0): "ons_yaklasan.json", cf.URLS["ons_yaklasan"].format(offset=50): "ons_bos.json",
    }
    for year in ("2025", "2026"):
        urls[cf.URLS["ecb_kararlar"].format(year=year)] = f"ecb_kararlar_{year}.html"
        urls[cf.URLS["fred_takvim"].format(rid=10, year=year)] = f"fred_tufe_{year}.html"
    urls[cf.URLS["fred_takvim"].format(rid=50, year=2026)] = "fred_istihdam_2026.html"
    for area in ("US", "XM", "GB", "JP", "TR"):
        urls[cf.URLS["bis"].format(area=area)] = f"bis_{area.lower()}.csv"
    for code in ("CPIAUCNS", "PAYEMS", "UNRATE"):
        urls[cf.URLS["fred_seri"].format(code=code)] = f"fred_{code.lower()}.csv"
    # 08.12: Türkiye ve Japonya TÜFE (bilgisayardan indirildi; TÜİK listesi sadece TÜFE ve birkaç başka satıra indirildi)
    for year in ("2024", "2025", "2026", "2027"):  # 2027: 27.12.2026'da boş listeydi
        urls[cf.URLS["tuik_takvim"].format(year=year)] = f"tuik_takvim_{year}.json"
    urls[cf.URLS["tcmb_tufe"]] = "tcmb_tufe.html"
    urls[cf.URLS["jp_takvim"]] = "jp_takvim.html"
    for base in cf.JP_BASES:
        urls[cf.URLS["jp_seri"].format(base=base)] = f"jp_zmi{base}aa.csv"
    return urls


def fake_fetch(broken: frozenset[str] = frozenset()):
    """Adres → kayıtlı sayfa. Kayıtlı olmayan adres (ör. 2024 takvimi) ve `broken` içindeki dosyalar ağ hatası verir."""
    urls = fixture_map()

    def fetch(url: str) -> str:
        name = urls.get(url)
        if name is None or name in broken:
            raise OSError(f"kayıtlı sayfa yok: {url}")
        return (FOLDER / name).read_text(encoding="utf-8")
    return fetch
