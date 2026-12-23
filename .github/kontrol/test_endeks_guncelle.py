"""G-080: Endeks listelerinin kendiliğinden güncellenmesi (`endeks_guncelle.py`).

İnternete çıkılmaz: kaynaklar `ornek_sayfalar/`'daki kaydedilmiş, kısaltılmış gerçek sayfalardan (29–30.11.2026)
okunur. Giren/çıkan şirketler, sayfa metninde bir kod değiştirilerek canlandırılır.
"""

import csv
import json
import shutil
from pathlib import Path

import pytest

import endeks_guncelle as eg

HERE = Path(__file__).resolve().parent
PAGES = HERE / "ornek_sayfalar"
LISTS = PAGES / "veri"  # sayfalarla aynı günün listeleri: gerçek liste değişince testler düşmesin (G-1060)
TODAY = "2026-12-21"


def page(name: str) -> str:
    return (PAGES / name).read_text(encoding="utf-8")


def saved_pages() -> dict[str, str]:
    """Kaynak adresi → kaydedilmiş sayfa (bütün kaynaklar)."""
    return {
        eg.URLS["kap_endeksler"]: page("kap_endeksler.html"),
        eg.URLS["kap_sektorler"]: page("kap_sektorler.html"),
        eg.URLS["mynet_bist30"]: page("mynet_bist30.html"),
        eg.URLS["onvista_dax"]: page("onvista_dax.html"),
        eg.URLS["wikipedia_dax"]: page("wikipedia_dax.html"),
        eg.URLS["nasdaq_ndx"]: page("nasdaq_ndx.json"),
        eg.URLS["stockanalysis_ndx"]: page("stockanalysis_ndx.html"),
        # 07.12: BIST 100, S&P 100, MDAX, FTSE 100, Nikkei 225
        eg.URLS["mynet_bist100"]: page("mynet_bist100.html"),
        eg.URLS["wikipedia_sp100"]: page("wikipedia_sp100.html"),
        eg.URLS["onvista_mdax"]: page("onvista_mdax.html"),
        eg.URLS["wikipedia_mdax"]: page("wikipedia_mdax.html"),
        eg.URLS["wikipedia_ftse100"]: page("wikipedia_ftse100.html"),
        eg.URLS["hl_ftse100"]: page("hl_ftse100.html"),
        eg.URLS["nikkei_n225"]: page("nikkei_n225.html"),
        eg.URLS["nikkei_n225_csv"]: page("nikkei_n225.csv"),
        # 11.12: S&P 500 (G-361)
        eg.URLS["wikipedia_sp500"]: page("wikipedia_sp500.html"),
    }


class FakeWeb:
    """Adres → metin. Listede olmayan adres ağ hatası verir; istenen adresler kaydedilir."""

    def __init__(self, pages: dict[str, str]):
        self.pages = pages
        self.asked: list[str] = []

    def __call__(self, url: str) -> str:
        self.asked.append(url)
        if url not in self.pages:
            raise OSError(f"bağlantı yok: {url}")
        return self.pages[url]


@pytest.fixture
def repo(tmp_path):
    """Kaydedilmiş sayfalarla aynı günün `veri/` listelerinin kopyası (gerçek listeler değişebilir)."""
    (tmp_path / "veri").mkdir()
    for name in ("semboller.csv", "semboller_kaynak.md", "endeks_degisiklikleri.csv"):
        shutil.copy(LISTS / name, tmp_path / "veri" / name)
    return tmp_path


def rows(root: Path) -> dict[str, dict]:
    with open(root / "veri" / "semboller.csv", encoding="utf-8", newline="") as f:
        return {row["symbol"]: row for row in csv.DictReader(f)}


def snapshot(root: Path) -> dict[str, bytes]:
    return {name: (root / "veri" / name).read_bytes()
            for name in ("semboller.csv", "semboller_kaynak.md", "endeks_degisiklikleri.csv")}


def events(root: Path) -> list[str]:
    return (root / "veri" / "endeks_degisiklikleri.csv").read_text(encoding="utf-8").splitlines()[1:]


def nasdaq_with(replace: str, new_symbol: str, new_name: str) -> str:
    data = json.loads(page("nasdaq_ndx.json"))
    for row in data["data"]["data"]["rows"]:
        if row["symbol"] == replace:
            row["symbol"], row["companyName"] = new_symbol, new_name
    return json.dumps(data)


def summary_for(symbol: str, sector: str | None = None, industry: str | None = None) -> str:
    data = json.loads(page("nasdaq_ozet_hona.json"))
    data["data"]["symbol"] = symbol
    if sector is not None:
        data["data"]["summaryData"]["Sector"]["value"] = sector
    if industry is not None:
        data["data"]["summaryData"]["Industry"]["value"] = industry
    return json.dumps(data)


# --- Kaynakları okuma --------------------------------------------------------------------------------------------


def test_saved_pages_give_the_current_lists():
    kap = eg.parse_kap_index(page("kap_endeksler.html"), "XU030")
    assert len(kap) == 30 and {"THYAO", "TRMET", "TRALT"} <= {m.code for m in kap}
    assert "BIST 50" not in {m.name for m in kap}  # BIST 50'nin payları karışmaz
    assert len(eg.parse_mynet(page("mynet_bist30.html"))) == 30
    onvista = eg.parse_onvista(page("onvista_dax.html"))
    assert len(onvista) == 40 and "HOT" in {m.code for m in onvista}
    wiki = eg.parse_wikipedia_dax(page("wikipedia_dax.html"))
    assert len(wiki) == 40 and {m.code: m.sector_hint for m in wiki}["HOT"] == "Bau"
    nasdaq = eg.parse_nasdaq(page("nasdaq_ndx.json"))
    assert len(nasdaq) == 101 and {"GOOG", "GOOGL", "SPCX", "HONA"} <= {m.code for m in nasdaq}
    assert len(eg.parse_stockanalysis(page("stockanalysis_ndx.html"))) == 101
    sectors = eg.parse_kap_sectors(page("kap_sektorler.html"))
    assert sectors["THYAO"] == "ULAŞTIRMA VE DEPOLAMA" and sectors["CCOLA"] == "GIDA, İÇECEK VE TÜTÜN"
    assert eg.parse_nasdaq_summary(page("nasdaq_ozet_hona.json")) == ("Industrials", "Aerospace")


def test_no_change_keeps_files_byte_identical(repo):
    before = snapshot(repo)
    result = eg.update(repo, FakeWeb(saved_pages()), TODAY)
    assert result.ok and not result.changed
    assert snapshot(repo) == before
    assert result.title == ""


# --- Giren, çıkan, etiket değişen ------------------------------------------------------------------------------


def test_nasdaq_entering_and_leaving_company(repo):
    pages = saved_pages()
    pages[eg.URLS["nasdaq_ndx"]] = nasdaq_with("WDC", "ZETA", "Zeta Systems, Inc. Class A Common Stock")
    pages[eg.URLS["nasdaq_ozet"].format(symbol="ZETA")] = summary_for("ZETA", "Technology", "Semiconductors")
    result = eg.update(repo, FakeWeb(pages), TODAY)

    assert result.ok and result.changed
    after = rows(repo)
    # 07.12: başka etiketi yok ama satır silinmez; eski üye olarak katalogda kalır (hayatta kalma yanılgısı)
    assert after["WDC"]["indices"] == "SP500"  # 11.12: S&P 500'de kalır (G-361)
    assert events(repo)[-2:] == [f"{TODAY},NASDAQ100,ZETA,giris", f"{TODAY},NASDAQ100,WDC,cikis"]
    assert after["ZETA"] == {"symbol": "ZETA", "name": "Zeta Systems", "group": "nasdaq", "exchange": "NASDAQ",
                             "currency": "USD", "asset_class": "hisse", "sector": "Yarı iletken",
                             "indices": "NASDAQ100", "timezone": "America/New_York"}
    symbols = list(after)
    assert symbols.index("ZETA") == max(i for i, s in enumerate(symbols) if after[s]["group"] == "nasdaq")
    assert result.title == "Endeks listeleri güncellendi (NASDAQ-100: +ZETA, −WDC)"
    assert "ZETA" in result.body and "Yarı iletken" in result.body
    assert "stockanalysis" in result.body  # ikinci kaynak hâlâ WDC diyor: fark öneride yazar
    note = (repo / "veri" / "semboller_kaynak.md").read_text(encoding="utf-8")
    assert "2026-12-21" in note and "+ZETA" in note and "−WDC" in note
    assert "NASDAQ-100 = 101 " in note


def test_bist_leaving_keeps_row_with_bist100_and_new_company_is_added(repo):
    pages = saved_pages()
    kap = page("kap_endeksler.html")
    pages[eg.URLS["kap_endeksler"]] = kap.replace('\\"stockCode\\":\\"TRMET\\"', '\\"stockCode\\":\\"CCOLA\\"').replace(
        "TR ANADOLU METAL MADENCİLİK İŞLETMELERİ A.Ş.", "COCA-COLA İÇECEK A.Ş.")
    result = eg.update(repo, FakeWeb(pages), TODAY)

    assert result.ok and result.changed
    after = rows(repo)
    assert after["TRMET.IS"]["indices"] == "BIST100"  # BIST 30'dan çıktı; BIST 100 etiketiyle kalır
    new = after["CCOLA.IS"]
    assert (new["name"], new["sector"], new["indices"], new["group"], new["currency"]) == (
        "Coca-Cola İçecek", "İçecek", "BIST30;BIST100", "bist", "TRY")
    assert result.title == "Endeks listeleri güncellendi (BIST 30: +CCOLA.IS, −TRMET.IS)"
    assert events(repo)[-2:] == [f"{TODAY},BIST30,CCOLA.IS,giris", f"{TODAY},BIST30,TRMET.IS,cikis"]


def test_returning_company_gets_its_tag_back_without_new_row(repo):
    path = repo / "veri" / "semboller.csv"
    path.write_text(path.read_text(encoding="utf-8").replace(
        "TRMET.IS,TR Anadolu Metal Madencilik,bist,BIST,TRY,hisse,Madencilik,BIST30;BIST100",
        "TRMET.IS,TR Anadolu Metal Madencilik,bist,BIST,TRY,hisse,Madencilik,BIST100"), encoding="utf-8")
    count = len(rows(repo))
    result = eg.update(repo, FakeWeb(saved_pages()), TODAY)

    assert result.ok and result.changed
    after = rows(repo)
    assert len(after) == count
    assert after["TRMET.IS"]["indices"] == "BIST30;BIST100"
    assert after["TRMET.IS"]["sector"] == "Madencilik"  # var olan satırın bilgileri korunur
    assert "TRMET.IS" in result.title


# --- Sektör eşlemesi ---------------------------------------------------------------------------------------------


def test_sector_mapping_tables():
    assert eg.sector_bist("ULAŞTIRMA VE DEPOLAMA", "PEGASUS HAVA TAŞIMACILIĞI A.Ş.") == "Ulaştırma"
    assert eg.sector_bist(None, "TÜRKİYE HALK BANKASI A.Ş.") == "Banka"  # bankalar KAP'ın sektör sayfasında yok
    assert eg.sector_bist("TAŞ VE TOPRAĞA DAYALI", "OYAK ÇİMENTO FABRİKALARI A.Ş.") == "Çimento"  # addaki sözcük önce
    assert eg.sector_bist("TAŞ VE TOPRAĞA DAYALI", "XYZ SERAMİK A.Ş.") == "Çimento, cam ve seramik"
    assert eg.sector_bist(None, "KARDEMİR KARABÜK DEMİR ÇELİK SANAYİ VE TİCARET A.Ş.") == "Demir çelik"
    assert eg.sector_bist("YENİ BİR SEKTÖR", "XYZ A.Ş.") is None
    assert eg.sector_dax("Automobil (Zulieferer)") == "Otomotiv parçaları"
    assert eg.sector_dax("Bau") == "İnşaat"
    assert eg.sector_dax("Chemie (Handel)") == "Kimya dağıtımı"
    assert eg.sector_dax("Halbleiter, Software") == "Yarı iletken"  # ilk bilinen parça
    assert eg.sector_dax("Raumschiffe") is None
    assert eg.sector_nasdaq("Industrials", "Aerospace") == "Havacılık ve uzay"
    assert eg.sector_nasdaq("Technology", "Semiconductors") == "Yarı iletken"
    assert eg.sector_nasdaq("Health Care", "Something New") == "Sağlık"  # sektörden
    # G-1013: hastane ve bakım tıbbi cihazcılarla karışmaz (puanda brüt kâr / varlık kullanılmaz)
    assert eg.sector_nasdaq("Health Care", "Hospital/Nursing Management") == "Sağlık hizmetleri"
    assert eg.sector_nasdaq("Health Care", "Medical/Nursing Services") == "Sağlık hizmetleri"
    assert eg.sector_nasdaq("Health Care", "Medical/Dental Instruments") == "Tıbbi cihaz"
    assert eg.sector_nasdaq("Unknown", "Unknown") is None


def test_dax_sector_from_wikipedia_and_unknown_sector_is_diger(repo):
    pages = saved_pages()
    pages[eg.URLS["onvista_dax"]] = page("onvista_dax.html").replace('"HOT"', '"NEU"').replace("Hochtief", "Neubau AG")
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.ok
    assert rows(repo)["NEU.DE"]["sector"] == "Diğer"  # Wikipedia'da henüz yok
    assert rows(repo)["NEU.DE"]["name"] == "Neubau"
    assert "Diğer" in result.body and "NEU.DE" in result.body

    pages[eg.URLS["wikipedia_dax"]] = page("wikipedia_dax.html").replace("<td>HOT</td>", "<td>NEU</td>")
    other = repo.parent / "ikinci"
    (other / "veri").mkdir(parents=True)
    for name in ("semboller.csv", "semboller_kaynak.md"):
        shutil.copy(LISTS / name, other / "veri" / name)
    assert eg.update(other, FakeWeb(pages), TODAY).ok
    assert rows(other)["NEU.DE"]["sector"] == "İnşaat"  # Wikipedia'daki "Bau"


# --- Akıl kontrolü ve yedek kaynak ------------------------------------------------------------------------------


def test_wrong_count_in_all_sources_changes_nothing_and_fails(repo, capsys):
    pages = saved_pages()
    data = json.loads(page("nasdaq_ndx.json"))
    data["data"]["data"]["rows"] = data["data"]["data"]["rows"][:99]
    pages[eg.URLS["nasdaq_ndx"]] = json.dumps(data)
    del pages[eg.URLS["stockanalysis_ndx"]]
    before = snapshot(repo)

    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert not result.ok
    assert snapshot(repo) == before
    assert "NASDAQ-100" in result.error and "99" in result.error

    out_dir = repo / "cikti"
    code = eg.main(["--kok", str(repo), "--cikti", str(out_dir), "--tarih", TODAY], fetch=FakeWeb(pages))
    assert code == 1 and snapshot(repo) == before


def test_bist_count_must_be_exactly_30(repo):
    pages = saved_pages()
    pages[eg.URLS["kap_endeksler"]] = page("kap_endeksler.html").replace('\\"stockCode\\":\\"TRMET\\"',
                                                                         '\\"stockCode\\":\\"THYAO\\"')
    pages[eg.URLS["mynet_bist30"]] = "<html><body>bakımda</body></html>"
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert not result.ok and "BIST 30" in result.error


def test_secondary_source_is_used_when_primary_fails(repo):
    pages = saved_pages()
    del pages[eg.URLS["kap_endeksler"]]
    del pages[eg.URLS["onvista_dax"]]
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.ok and not result.changed
    assert result.sources == {"BIST30": "Mynet Finans", "BIST100": "Mynet Finans", "DAX40": "Wikipedia (de)",
                              "MDAX": "onvista", "NASDAQ100": "Nasdaq", "SP100": "Wikipedia (en)",
                              "SP500": "Wikipedia (en)", "FTSE100": "Wikipedia (en)", "N225": "Nikkei"}


def test_too_many_changes_at_once_is_rejected(repo):
    pages = saved_pages()
    data = json.loads(page("nasdaq_ndx.json"))
    for i, row in enumerate(data["data"]["data"]["rows"][:40]):
        row["symbol"] = f"ZZ{chr(65 + i // 26)}{chr(65 + i % 26)}"
    pages[eg.URLS["nasdaq_ndx"]] = json.dumps(data)
    del pages[eg.URLS["stockanalysis_ndx"]]
    before = snapshot(repo)
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert not result.ok and "çok" in result.error
    assert snapshot(repo) == before


def test_invalid_codes_from_source_are_rejected():
    data = json.loads(page("nasdaq_ndx.json"))
    data["data"]["data"]["rows"][0]["symbol"] = "AAPL<script>"
    with pytest.raises(eg.SourceError):
        eg.check_members("NASDAQ100", eg.parse_nasdaq(json.dumps(data)))


# --- Adlar ve çıktı ---------------------------------------------------------------------------------------------


def test_company_names_are_cleaned():
    assert eg.clean_name("TÜRK HAVA YOLLARI A.O.", "BIST30") == "Türk Hava Yolları"
    assert eg.clean_name("ASELSAN ELEKTRONİK SANAYİ VE TİCARET A.Ş.", "BIST30") == (
        "Aselsan Elektronik Sanayi ve Ticaret")
    assert eg.clean_name("İŞ BANKASI (C)", "BIST30") == "İş Bankası (C)"
    assert eg.clean_name("Apple Inc. Common Stock", "NASDAQ100") == "Apple"
    assert eg.clean_name("Honeywell Aerospace Inc. Common Stock ", "NASDAQ100") == "Honeywell Aerospace"
    assert eg.clean_name("Alphabet Inc. Class C Capital Stock", "NASDAQ100") == "Alphabet"
    assert eg.clean_name("Neubau AG", "DAX40") == "Neubau"
    name = eg.clean_name("Zeta\n<b>Systems</b> Inc.", "NASDAQ100")  # kaynaktan gelen metin temizlenir
    assert name.startswith("Zeta") and not set(name) & set("<>\n")


def test_main_writes_title_and_body_for_the_proposal(repo):
    pages = saved_pages()
    pages[eg.URLS["nasdaq_ndx"]] = nasdaq_with("WDC", "ZETA", "Zeta Systems Inc. Common Stock")
    out_dir = repo / "cikti"
    code = eg.main(["--kok", str(repo), "--cikti", str(out_dir), "--tarih", TODAY], fetch=FakeWeb(pages))
    assert code == 0
    assert (out_dir / "baslik.txt").read_text(encoding="utf-8").strip() == (
        "Endeks listeleri güncellendi (NASDAQ-100: +ZETA, −WDC)")
    body = (out_dir / "aciklama.md").read_text(encoding="utf-8")
    assert "Diğer" in body  # özet sayfası alınamadı → sektör bulunamadı, öneride belirtilir
    assert "kendiliğinden birleştirilmez" in body


def test_main_without_changes_writes_no_proposal(repo):
    out_dir = repo / "cikti"
    assert eg.main(["--kok", str(repo), "--cikti", str(out_dir), "--tarih", TODAY], fetch=FakeWeb(saved_pages())) == 0
    assert not (out_dir / "baslik.txt").exists()


# --- 07.12: yeni liste ilk kez doldurulurken "çok değişiklik" kuralı uygulanmaz ---------------------------------


def test_first_fill_of_a_new_list_is_allowed(repo, monkeypatch):
    """Kural kurulu bir listenin bozuk kaynaktan korunması içindir; etiketi henüz olmayan liste baştan dolar."""
    spec = eg.IndexSpec("YENI", "Yeni liste", (6, 6), r"[A-Z]{2,5}", (),
                        {"group": "nasdaq", "exchange": "NASDAQ", "currency": "USD", "asset_class": "hisse",
                         "indices": "YENI", "timezone": "America/New_York"}, "")
    monkeypatch.setitem(eg.INDEXES, "YENI", spec)
    monkeypatch.setitem(eg.NOTE_UNITS, "YENI", "pay")
    table = eg._read_rows(repo / "veri" / "semboller.csv")
    members = [eg.Member(code, f"{code} Inc.") for code in ("AAPL", "MSFT", "QQAA", "QQBB", "QQCC", "QQDD")]
    change = eg.apply_changes(table, "YENI", eg.Reading(members, "deneme"), FakeWeb({}))
    by_symbol = {row["symbol"]: row for row in table}
    assert change.retagged == ["AAPL", "MSFT"] and [s for s, *_ in change.entered] == ["QQAA", "QQBB", "QQCC", "QQDD"]
    assert "YENI" in by_symbol["AAPL"]["indices"].split(";") and "NASDAQ100" in by_symbol["AAPL"]["indices"].split(";")
    assert by_symbol["QQAA"]["indices"] == "YENI"
    # Liste kurulduktan sonra aynı büyüklükte değişiklik reddedilir.
    others = [eg.Member(code, code) for code in ("AAPL", "MSFT", "QQAA", "ZZAA", "ZZBB", "ZZCC")]
    with pytest.raises(eg.SourceError, match="çok"):
        eg.apply_changes(table, "YENI", eg.Reading(others, "deneme"), FakeWeb({}))


# --- 07.12: BIST 100, S&P 100, MDAX, FTSE 100, Nikkei 225 -------------------------------------------------------


def test_saved_pages_give_the_new_lists():
    kap = eg.parse_kap_index(page("kap_endeksler.html"), "XU100")
    assert len(kap) == 100 and {"THYAO", "BINHO", "AGHOL"} <= {m.code for m in kap}
    assert {m.code for m in eg.parse_mynet(page("mynet_bist100.html"))} == {m.code for m in kap}

    sp = {m.code: m for m in eg.parse_wikipedia_sp100(page("wikipedia_sp100.html"))}
    assert len(sp) == 101 and {"BRK.B", "GOOG", "GOOGL", "JPM"} <= set(sp)
    assert sp["XOM"].sector_hint == "Energy" and sp["AAPL"].name == "Apple Inc."

    assert len(eg.parse_onvista(page("onvista_mdax.html"))) == 50

    wiki = {m.code: m for m in eg.parse_wikipedia_ftse(page("wikipedia_ftse100.html"))}
    assert len(wiki) == 100 and {"III", "BT.A", "RR", "BP"} <= set(wiki)  # "RR." ve "BP." noktasız okunur
    assert wiki["III"].sector_hint == "Investment Banking and Brokerage Services" and wiki["III"].name == "3i"
    assert {m.code for m in eg.parse_hl(page("hl_ftse100.html"))} == set(wiki)

    nikkei = {m.code: m for m in eg.parse_nikkei(page("nikkei_n225.html"))}
    assert len(nikkei) == 225 and {"285A", "7203", "9984"} <= set(nikkei)
    assert nikkei["7203"].sector_hint == "Automobiles & Auto parts" and nikkei["7203"].name == "TOYOTA MOTOR CORP."
    weights = {m.code: m for m in eg.parse_nikkei_csv(page("nikkei_n225.csv"))}
    assert set(weights) == set(nikkei) and weights["9984"].sector_hint == "Information and Communications"


def test_new_lists_use_yahoo_codes():
    assert eg.INDEXES["BIST100"].symbol("BINHO") == "BINHO.IS"
    assert eg.INDEXES["SP100"].symbol("BRK.B") == "BRK-B"
    assert eg.INDEXES["MDAX"].symbol("8TRA") == "8TRA.DE"
    assert eg.INDEXES["FTSE100"].symbol("BT.A") == "BT-A.L"
    assert eg.INDEXES["N225"].symbol("285A") == "285A.T"
    for tag, bad in (("N225", "72030"), ("FTSE100", "RR."), ("SP100", "aapl"), ("MDAX", "<b>")):
        with pytest.raises(eg.SourceError):
            eg.check_members(tag, [eg.Member(bad, "x")])


def test_new_sector_tables():
    assert eg.GICS_SECTORS["Health Care"] == "Sağlık"
    assert eg.ICB_SECTORS["Banks"] == "Banka" and eg.ICB_SECTORS["Aerospace and Defense"] == "Havacılık ve savunma"
    assert eg.NIKKEI_SECTORS["Automobiles & Auto parts"] == "Otomotiv" and eg.NIKKEI_SECTORS["Banking"] == "Banka"
    # Kaydedilmiş sayfalardaki bütün sektör adları tablolarda var (yeni giren şirket "Diğer" kalmasın).
    assert {m.sector_hint for m in eg.parse_wikipedia_sp100(page("wikipedia_sp100.html"))} <= set(eg.GICS_SECTORS)
    assert {m.sector_hint for m in eg.parse_wikipedia_ftse(page("wikipedia_ftse100.html"))} <= set(eg.ICB_SECTORS)
    assert {m.sector_hint for m in eg.parse_nikkei(page("nikkei_n225.html"))} <= set(eg.NIKKEI_SECTORS)
    branches = eg.parse_wikipedia_branches(page("wikipedia_mdax.html"))
    assert len(branches) == 50
    assert eg.branch_by_name(branches, "Porsche AG Vz.") == "Automobilhersteller"
    assert eg.branch_by_name(branches, "Porsche Automobil Holding") == "Holding"
    assert eg.branch_by_name(branches, "Deutsche Lufthansa") == "Fluggesellschaft"
    assert eg.branch_by_name(branches, "flatexDEGIRO") == "Finanztechnologie"
    assert eg.branch_by_name(branches, "Neue Firma") is None
    assert all(eg.sector_dax(branch) for branch in branches.values())  # bugünkü MDAX'in hepsi eşleniyor


def test_ftse_entering_company_gets_sector_from_wikipedia(repo):
    pages = saved_pages()
    pages[eg.URLS["wikipedia_ftse100"]] = page("wikipedia_ftse100.html").replace(
        "<td>III</td>", "<td>NEW.A</td>").replace(">3i</a>", ">Newco plc</a>")
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.ok and result.changed
    after = rows(repo)
    assert after["III.L"]["indices"] == "" and f"{TODAY},FTSE100,III.L,cikis" in events(repo)  # eski üye kalır
    assert after["NEW-A.L"] == {"symbol": "NEW-A.L", "name": "Newco", "group": "ftse", "exchange": "LSE",
                               "currency": "GBP", "asset_class": "hisse", "sector": "Finansal hizmetler",
                               "indices": "FTSE100", "timezone": "Europe/London"}
    assert "Hargreaves Lansdown" in result.body  # ikinci kaynak hâlâ III diyor


def test_nikkei_entering_company_name_and_sector(repo):
    pages = saved_pages()
    pages[eg.URLS["nikkei_n225"]] = page("nikkei_n225.html").replace(
        "<td>7203</td>", "<td>999Z</td>").replace("TOYOTA MOTOR CORP.", "NEW MOBILITY CO., LTD.")
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.ok and result.changed
    new = rows(repo)["999Z.T"]
    assert (new["name"], new["sector"], new["currency"], new["indices"], new["timezone"]) == (
        "New Mobility", "Otomotiv", "JPY", "N225", "Asia/Tokyo")
    assert rows(repo)["7203.T"]["indices"] == "" and f"{TODAY},N225,7203.T,cikis" in events(repo)  # eski üye kalır


def test_mdax_entering_company_gets_sector_by_name(repo):
    pages = saved_pages()
    pages[eg.URLS["onvista_mdax"]] = page("onvista_mdax.html").replace('"AIXA"', '"NEU1"').replace(
        '"name": "Aixtron"', '"name": "Neuwerk"')
    pages[eg.URLS["wikipedia_mdax"]] = page("wikipedia_mdax.html").replace("Aixtron SE", "Neuwerk AG")
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.ok and result.changed
    new = rows(repo)["NEU1.DE"]
    assert (new["name"], new["sector"], new["indices"], new["group"]) == ("Neuwerk", "Makine", "MDAX", "dax")


def test_sp100_member_already_listed_keeps_both_tags(repo):
    assert rows(repo)["AAPL"]["indices"].split(";") == ["NASDAQ100", "SP100", "SP500"]
    assert rows(repo)["JPM"]["indices"] == "SP100;SP500" and rows(repo)["JPM"]["exchange"] == "NYSE"
    # NASDAQ-100'den çıkan ama S&P 100'de kalan şirketin satırı silinmez.
    pages = saved_pages()
    pages[eg.URLS["nasdaq_ndx"]] = nasdaq_with("AAPL", "ZETA", "Zeta Systems, Inc. Common Stock")
    del pages[eg.URLS["stockanalysis_ndx"]]
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.ok and rows(repo)["AAPL"]["indices"] == "SP100;SP500"


def test_bist100_leaving_company_row_is_removed_and_bist30_stays_inside(repo):
    before = rows(repo)
    assert sum("BIST100" in r["indices"].split(";") for r in before.values()) == 100
    assert all("BIST100" in r["indices"].split(";") for r in before.values() if "BIST30" in r["indices"].split(";"))
    pages = saved_pages()
    for key in ("kap_endeksler", "mynet_bist100"):
        pages[eg.URLS[key]] = pages[eg.URLS[key]].replace("BINHO", "YENIA")
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.ok and rows(repo)["BINHO.IS"]["indices"] == "" and rows(repo)["YENIA.IS"]["indices"] == "BIST100"
    assert f"{TODAY},BIST100,BINHO.IS,cikis" in events(repo) and f"{TODAY},BIST100,YENIA.IS,giris" in events(repo)


def test_names_from_upper_case_sources_and_wikipedia_user_agent():
    assert eg.clean_name("KIOXIA HOLDINGS CORP.", "N225") == "Kioxia Holdings"
    assert eg.clean_name("NH FOODS LTD.", "N225") == "NH Foods"  # üç harfe kadar kısaltma büyük kalır
    assert eg.clean_name("THE YOKOHAMA RUBBER CO., LTD.", "N225") == "The Yokohama Rubber"
    assert eg.clean_name("MS&AD INSURANCE GROUP HOLDINGS, INC.", "N225") == "MS&AD Insurance Group Holdings"
    assert eg.clean_name("NIPPON YUSEN K.K.", "N225") == "Nippon Yusen"
    assert eg.clean_name("1000 YATIRIMLAR HOLDİNG A.Ş.", "BIST100") == "1000 Yatırımlar Holding"
    assert eg.clean_name("3i Group Plc", "FTSE100") == "3i Group"
    assert eg.clean_name("Merck & Co.", "SP100") == "Merck & Co."  # "&"ten sonraki "Co." adın parçasıdır
    assert eg.clean_name("MITSUI & CO., LTD.", "N225") == "Mitsui & Co."
    # Wikimedia tarayıcı gibi görünen otomatik istekleri 429 ile reddediyor; kendini tanıtan istek geçiyor.
    assert "Mozilla" not in eg.headers_for("https://en.wikipedia.org/api/rest_v1/page/html/S%26P_100")["User-Agent"]
    assert "Mozilla" in eg.headers_for("https://www.kap.org.tr/tr/Endeksler")["User-Agent"]


def test_events_file_keeps_old_lines_and_first_fill_is_not_an_entry():
    """07.12: değişiklik kaydı (hayatta kalma yanılgısı). Yeni listenin ilk doldurması giriş sayılmaz."""
    old = "date,index,symbol,change\n2026-12-10,BIST30,AAA.IS,cikis\n"
    first = eg.Change("YENI", "x", entered=[("QQAA", "Q", "Diğer", False)], retagged=["AAPL"], first_fill=True)
    normal = eg.Change("BIST30", "x", entered=[("NEW.IS", "N", "Banka", True)], left=[("OLD.IS", False)])
    text = eg.events_text(old, [first, normal], TODAY)
    assert text.splitlines() == ["date,index,symbol,change", "2026-12-10,BIST30,AAA.IS,cikis",
                                 f"{TODAY},BIST30,NEW.IS,giris", f"{TODAY},BIST30,OLD.IS,cikis"]
    assert eg.events_text("", [normal], TODAY).startswith("date,index,symbol,change\n")


def test_sp500_list_is_read_from_wikipedia_and_tags_are_ordered(repo):
    """G-361 (11.12): S&P 500 bugünkü üyeleri; NASDAQ-100/S&P 100 satırları tek satırda üç etiket taşır."""
    members = eg.parse_wikipedia_sp500(page("wikipedia_sp500.html"))
    assert 500 <= len(members) <= 510 and {m.sector_hint for m in members} <= set(eg.GICS_SECTORS)
    assert eg.check_members("SP500", members) == members
    sp = {row["symbol"] for row in rows(repo).values() if "SP500" in row["indices"].split(";")}
    assert sp == {eg.INDEXES["SP500"].symbol(m.code) for m in members}
    assert "BRK-B" in sp


# --- G-1210: birinci kaynak okunamayınca yedeğin eski listesi ----------------------------------------------------
# 21.12.2026: Nasdaq zaman aşımına uğradı, stockanalysis yıllık değişiklikten önceki listeyi verdi; bot beş giriş ve
# beş çıkışı görmedi ve hata vermedi.


def without_nasdaq() -> dict[str, str]:
    pages = saved_pages()
    del pages[eg.URLS["nasdaq_ndx"]]
    return pages


def retag(root: Path, symbol: str, old: str, new: str) -> None:
    path = root / "veri" / "semboller.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith(f"{symbol},"))
    assert f",{old}," in lines[index]
    lines[index] = lines[index].replace(f",{old},", f",{new},")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def add_events(root: Path, *lines: str) -> None:
    with open(root / "veri" / "endeks_degisiklikleri.csv", "a", encoding="utf-8") as f:
        f.write("".join(line + "\n" for line in lines))


def test_primary_source_is_tried_again_after_the_other_lists(repo):
    class Slow(FakeWeb):
        def __call__(self, url):
            if url == eg.URLS["nasdaq_ndx"] and self.asked.count(url) == 0:
                self.asked.append(url)
                raise OSError("The read operation timed out")
            return super().__call__(url)

    web = Slow(saved_pages())
    result = eg.update(repo, web, TODAY)
    assert result.ok and result.sources["NASDAQ100"] == "Nasdaq" and result.unverified == []
    assert web.asked.count(eg.URLS["nasdaq_ndx"]) == 2


def test_fallback_without_change_is_reported_as_unverified(repo):
    result = eg.update(repo, FakeWeb(without_nasdaq()), TODAY)
    assert result.ok and not result.changed
    assert result.unverified == ["NASDAQ100"]
    assert eg.update(repo, FakeWeb(saved_pages()), TODAY).unverified == []


def test_old_fallback_list_does_not_undo_a_recent_change(repo):
    # Katalog değişiklikten sonraki hâlde: WDC çıktı, ALGN girdi. Yedek hâlâ eski listeyi veriyor.
    retag(repo, "WDC", "NASDAQ100;SP500", "SP500")
    retag(repo, "ALGN", "SP500", "NASDAQ100;SP500")
    add_events(repo, "2026-12-01,NASDAQ100,ALGN,giris", "2026-12-01,NASDAQ100,WDC,cikis")
    before = snapshot(repo)
    result = eg.update(repo, FakeWeb(without_nasdaq()), TODAY)
    assert result.ok and not result.changed and snapshot(repo) == before
    note = next(n for n in result.notes if "ALGN" in n)
    assert "WDC" in note and "stockanalysis.com" in note

    # Birinci kaynak aynı şeyi söylerse geri dönüş gerçektir.
    result = eg.update(repo, FakeWeb(saved_pages()), TODAY)
    assert result.changed and "+WDC" in result.title and "−ALGN" in result.title


def test_old_recorded_change_does_not_block_the_fallback(repo):
    retag(repo, "WDC", "NASDAQ100;SP500", "SP500")
    add_events(repo, "2026-11-20,NASDAQ100,WDC,cikis")  # 31 gün önce
    result = eg.update(repo, FakeWeb(without_nasdaq()), TODAY)
    assert result.changed and "+WDC" in result.title


def test_us_rows_follow_nasdaq100_membership(repo):
    """Katalogda NASDAQ grubu yalnız NASDAQ-100 üyeleridir (`tests/test_symbols.py`); grup üyelikle taşınır."""
    pages = saved_pages()
    pages[eg.URLS["nasdaq_ndx"]] = nasdaq_with("WDC", "GM", "General Motors Company Common Stock")
    result = eg.update(repo, FakeWeb(pages), TODAY)
    after = rows(repo)
    assert (after["GM"]["group"], after["GM"]["exchange"]) == ("nasdaq", "NASDAQ")
    assert (after["WDC"]["group"], after["WDC"]["exchange"]) == ("nyse", "NYSE")
    assert "`GM`" in result.body and "grubuna taşındı" in result.body
    assert {s for s, r in after.items() if r["group"] == "nasdaq" and r["asset_class"] == "hisse" and r["indices"]} == {
        s for s, r in after.items() if "NASDAQ100" in r["indices"].split(";")}


def test_third_unverified_day_in_a_row_is_flagged(repo):
    out_dir, state = repo / "cikti", repo / "durum" / "dogrulama.json"

    def run(day, pages):
        args = ["--kok", str(repo), "--cikti", str(out_dir), "--tarih", day, "--durum", str(state)]
        assert eg.main(args, fetch=FakeWeb(pages)) == 0
        return (out_dir / "dogrulanamadi.txt").exists()

    assert not run("2026-12-17", without_nasdaq())
    assert not run("2026-12-18", without_nasdaq())
    assert not run("2026-12-18", without_nasdaq())  # aynı gün ikinci çalışma sayılmaz
    assert run("2026-12-21", without_nasdaq())
    assert "NASDAQ-100" in (out_dir / "dogrulanamadi.txt").read_text(encoding="utf-8")
    assert not run("2026-12-22", saved_pages())  # birinci kaynak okununca sayaç sıfırlanır
    assert not run("2026-12-23", without_nasdaq())


def test_broken_state_file_starts_from_zero(repo):
    state = repo / "dogrulama.json"
    state.write_text("bozuk", encoding="utf-8")
    assert eg.record_unverified(state, ["NASDAQ100"], TODAY) == []
    assert json.loads(state.read_text(encoding="utf-8")) == {"NASDAQ100": [TODAY]}


def test_workflow_keeps_the_counter_and_turns_red_last():
    text = (HERE.parent / "workflows" / "endeks-guncelle.yml").read_text(encoding="utf-8")
    assert "actions/cache/restore@" in text and "actions/cache/save@" in text and "--durum" in text
    assert text.index("name: Öneri aç") < text.index("dogrulanamadi.txt")  # kırmızı, öneriyi engellemez


def test_failed_second_attempt_keeps_the_first_reading(repo):
    class Limited(FakeWeb):
        def __call__(self, url):
            if url == eg.URLS["stockanalysis_ndx"] and url in self.asked:
                raise OSError("429")
            return super().__call__(url)

    result = eg.update(repo, Limited(without_nasdaq()), TODAY)
    assert result.ok and result.sources["NASDAQ100"] == "stockanalysis.com" and result.unverified == ["NASDAQ100"]


def test_entry_to_bist30_also_protects_the_bist100_tag():
    """BIST 30'a giren pay BIST 100 etiketini de alır, ama yalnız BIST 30 girişi yazılır."""
    text = eg.EVENT_HEADER + "2026-12-10,BIST30,YENI.IS,giris\n2026-12-10,BIST30,ESKI.IS,cikis\n"
    assert eg.recent_events(text, "BIST100", TODAY) == {"YENI.IS": "giris"}
    assert eg.recent_events(text, "BIST30", TODAY) == {"YENI.IS": "giris", "ESKI.IS": "cikis"}


def wikipedia_ndx(change: dict[str, str] | None = None) -> str:
    """Wikipedia'nın NASDAQ-100 tablosu (30.11.2026'daki başlıklarla), Nasdaq sayfasındaki üyelerle."""
    cells = "".join(f"<tr><td>{(change or {}).get(m.code, m.code)}</td><td>{m.code} Inc.</td><td>Technology</td>"
                    "<td>Software</td></tr>" for m in eg.parse_nasdaq(page("nasdaq_ndx.json")))
    return ("<table><tr><th>Date</th><th>Added</th><th>Removed</th></tr><tr><td>1</td><td>ZZZ</td><td>QQQ</td></tr></table>"
            "<table><tr><th>Ticker</th><th>Company</th><th>ICB Industry[14]</th><th>ICB Subsector[14]</th></tr>"
            f"{cells}</table>")


def test_two_agreeing_other_sources_verify_the_list(repo):
    """Nasdaq 18.12.2026'dan beri iş akışına cevap vermiyor: iki bağımsız kaynak aynıysa liste doğrulanmış sayılır."""
    pages = without_nasdaq()
    pages[eg.URLS["wikipedia_ndx"]] = wikipedia_ndx()
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.ok and not result.changed and result.unverified == []

    pages[eg.URLS["wikipedia_ndx"]] = wikipedia_ndx({"WDC": "ZETA"})
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.unverified == ["NASDAQ100"] and not result.changed
    assert any("ZETA" in note and "WDC" in note for note in result.notes)


def test_note_says_why_the_other_source_could_not_be_read(repo):
    """Birinci kaynak düşünce ikinci yedeğin hatası da yazılır; yoksa listenin neden doğrulanamadığı görünmez."""
    pages = without_nasdaq()
    pages[eg.URLS["wikipedia_ndx"]] = "<table><tr><th>Yeni başlık</th><th>Name</th></tr></table>"
    result = eg.update(repo, FakeWeb(pages), TODAY)
    assert result.unverified == ["NASDAQ100"]
    assert any("Wikipedia (en): Tablo bulunamadı" in note and "Yeni başlık | Name" in note for note in result.notes)
