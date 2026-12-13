"""Programın adı Vela (06.12, Yağız): sayfa, sekme simgesi, masaüstü kısayolu ve Windows programı aynı adı taşır.

12.12: görünen ad Adiutorius (G-413, `test_adiutorius_adi.py`); exe, kısayol ve klasörler de (G-414, `test_adiutorius_windows.py`).

Depo `vela` (eski adı `strateji-lab`, GitHub yönlendirir), Python paketi `vela`; kullanıcının kurulum klasörü adı değişmez.
"""

import struct
from pathlib import Path

from vela.web import masaustu

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "vela" / "web" / "static"


def test_page_favicon_is_the_logo():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert '<link rel="icon" href="/static/logo.svg" type="image/svg+xml">' in html
    brand = html.split('class="marka"', 1)[1].split("</strong>", 1)[0]
    assert "/static/logo.svg" in brand
    assert "strateji-lab" not in html.lower()


def test_logo_is_a_small_self_contained_svg():
    svg = (STATIC / "logo.svg").read_text(encoding="utf-8")
    assert svg.startswith("<svg") and 'viewBox="0 0 64 64"' in svg
    assert "<script" not in svg and "href" not in svg  # dış kaynak ya da kod yok
    assert len(svg.encode()) < 2000


def test_windows_icon_has_the_usual_sizes():
    data = (ROOT / "araclar" / "vela.ico").read_bytes()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1)  # ICO dosyası
    sizes = {data[6 + 16 * i] or 256 for i in range(count)}
    assert {16, 32, 48, 256} <= sizes


def test_windows_program_has_the_icon():
    import importlib.util

    spec = importlib.util.spec_from_file_location("exe_olustur", ROOT / "araclar" / "exe_olustur.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    args = module.pyinstaller_args()
    assert args[args.index("--name") + 1] == "Adiutorius"  # G-414
    assert args[args.index("--icon") + 1].endswith("vela.ico")
    workflow = (ROOT / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
    assert "Adiutorius.exe -ArgumentList '--test'" in workflow and "StratejiLab.exe" not in workflow


def test_oldest_data_folder_moves_over(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    assert masaustu.data_dir(env) == tmp_path / "Adiutorius"  # G-414
    old = tmp_path / "StratejiLab"
    (old / "depo").mkdir(parents=True)
    (old / "depo" / "x.txt").write_text("veri", encoding="utf-8")
    assert masaustu.move_old_data(env) is True
    assert (tmp_path / "Adiutorius" / "depo" / "x.txt").read_text(encoding="utf-8") == "veri"
    assert not old.exists()


def test_old_data_never_overwrites_existing_data(tmp_path):
    env = {"LOCALAPPDATA": str(tmp_path)}
    (tmp_path / "StratejiLab").mkdir()
    (tmp_path / "StratejiLab" / "a.txt").write_text("eski", encoding="utf-8")
    (tmp_path / "Adiutorius").mkdir()
    (tmp_path / "Adiutorius" / "a.txt").write_text("yeni", encoding="utf-8")
    assert masaustu.move_old_data(env) is False
    assert (tmp_path / "StratejiLab" / "a.txt").read_text(encoding="utf-8") == "eski"  # hiçbir şey silinmez
    assert (tmp_path / "Adiutorius" / "a.txt").read_text(encoding="utf-8") == "yeni"


def test_user_facing_texts_use_the_new_name():
    for name in ("araclar/windows_benioku.txt",):  # G-414 (kaynak kurulum betikleri G-672'de silindi)
        text = (ROOT / name).read_text(encoding="utf-8-sig")
        assert "Adiutorius" in text, name


def _svg_shapes(svg: str) -> str:
    return svg.split(">", 1)[1].rsplit("</svg>", 1)[0]


def test_logo_is_the_train_test_sail_and_splash_uses_the_same_drawing():
    """10.12 (Yağız, P2): sağ yelken çapraz bölünmüş; büyük yeşil kısım eğitim, kırmızı uç test verisi."""
    from vela.web import masaustu_guncelle

    svg = (STATIC / "logo.svg").read_text(encoding="utf-8")
    assert "#26a69a" in svg and "#ef5350" in svg and "#7fd1c6" in svg
    assert "#b3b3b3" not in svg  # eski gri yelken yok
    assert _svg_shapes(masaustu_guncelle.LOGO_SVG) == _svg_shapes(svg)
