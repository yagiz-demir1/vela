"""G-1598: Parquet okuması programın kapanışında takılmaz (dosyayı Python değil pyarrow açar)."""

import ast
from pathlib import Path

import pandas as pd
import pytest

from vela.data import parquet_file

SOURCE = Path(__file__).resolve().parent.parent / "src" / "vela"


@pytest.fixture
def written(tmp_path):
    frame = pd.DataFrame({"symbol": ["A", "B", "A"], "close": [1.0, 2.0, 3.0]},
                         index=pd.date_range("2024-01-01", periods=3, name="date"))
    path = tmp_path / "Yıllık ölçü.parquet"
    frame.to_parquet(path, compression="zstd")
    return frame, path


def test_reads_the_same_table_with_filters_and_columns(written):
    frame, path = written
    pd.testing.assert_frame_equal(parquet_file.read(path), pd.read_parquet(path))
    assert parquet_file.read(str(path), filters=[("symbol", "==", "A")])["close"].tolist() == [1.0, 3.0]
    assert list(parquet_file.read(path, columns=["close"]).columns) == ["close"]
    assert frame.equals(parquet_file.read(path))


def test_pyarrow_gets_its_own_file_and_it_is_closed_afterwards(written, monkeypatch):
    """Kapanıştaki takılmanın nedeni pyarrow'un elinde kalan Python dosya nesnesiydi."""
    import pyarrow as pa

    seen = []
    real = pd.read_parquet
    monkeypatch.setattr(pd, "read_parquet", lambda source, **options: seen.append(source) or real(source, **options))
    parquet_file.read(written[1])
    assert type(seen[0]) is pa.OSFile and seen[0].closed


def test_missing_and_broken_files_raise_as_before(tmp_path):
    with pytest.raises(FileNotFoundError):
        parquet_file.read(tmp_path / "yok.parquet")
    broken = tmp_path / "bozuk.parquet"
    broken.write_bytes(b"parquet degil")
    with pytest.raises(ValueError):  # pyarrow.ArrowInvalid
        parquet_file.read(broken)


def test_every_parquet_read_in_the_program_goes_through_here():
    direct = [f"{path.relative_to(SOURCE)}:{node.lineno}" for path in sorted(SOURCE.rglob("*.py"))
              if path.name != "parquet_file.py" for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
              if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr in ("read_parquet", "read_table", "ParquetFile")]
    assert direct == []
