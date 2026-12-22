"""Bulut tablosunun kuralları (G-941): `bulut/001_kayitlar.sql` geçici, gerçek bir Postgres'te çalıştırılır.

Supabase'in kendi parçaları (roller, `auth.users`, `auth.uid()`, yeni tabloya herkese yetki veren eski varsayılan)
`SUPABASE` metninde taklit edilir. Postgres kurulu değilse testler atlanır; GitHub'da atlanamaz.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from vela.sync.records import MAX_RECORD_BYTES

SQL = Path(__file__).parents[1] / "bulut" / "001_kayitlar.sql"
A, B = "aaaaaaaa-0000-4000-8000-000000000001", "bbbbbbbb-0000-4000-8000-000000000002"
SUPABASE = """
create role anon nologin; create role authenticated nologin; create role service_role nologin bypassrls;
create schema auth; grant usage on schema auth to anon, authenticated, service_role;
create table auth.users (id uuid primary key);
create function auth.uid() returns uuid language sql stable as
  $$ select (nullif(current_setting('request.jwt.claims', true), '')::json ->> 'sub')::uuid $$;
grant usage on schema public to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public grant execute on functions to anon, authenticated, service_role;
"""


def _binaries() -> Path | None:
    found = sorted(Path("/usr/lib/postgresql").glob("*/bin/initdb"), key=lambda path: int(path.parts[-3]))
    return found[-1].parent if found else (Path(shutil.which("initdb")).parent if shutil.which("initdb") else None)


class Database:
    def __init__(self, psql: list[str]):
        self.psql = psql

    def start(self, text: str, user: str | None = None, role: str = "authenticated") -> subprocess.Popen:
        if role != "postgres":
            claims = json.dumps({"sub": user} if user else {})
            text = f"set role {role}; set request.jwt.claims = '{claims}'; {text}"
        process = subprocess.Popen(self.psql, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8")
        process.stdin.write(text)
        process.stdin.close()
        process.stdin = None
        return process

    def run(self, text: str, user: str | None = None, role: str = "authenticated") -> str:
        out, error = self.start(text, user, role).communicate(timeout=30)
        if error:
            raise RuntimeError(error)
        return out.strip()

    def admin(self, text: str) -> str:
        return self.run(text, role="postgres")

    def write(self, user: str, *rows: dict) -> list[tuple]:
        return self.parse(self.run(self.write_text(*rows), user))

    @staticmethod
    def write_text(*rows: dict) -> str:
        body = json.dumps([{"silindi": False, "surum": 0, "deger": None, **row} for row in rows], ensure_ascii=False)
        return f"select json_agg(json_build_array(sonuc, surum, neden)) from kayitlari_yaz($veri${body}$veri$);"

    @staticmethod
    def parse(out: str) -> list[tuple]:
        return [tuple(row) for row in json.loads(out)]

    def rows(self, user: str, since: int = 0) -> list[list]:
        return json.loads(self.run("select coalesce(json_agg(json_build_array(tur, anahtar, deger, silindi, surum) "
                                   f"order by surum), '[]') from kayitlar where surum > {since};", user))


@pytest.fixture(scope="module")
def server():
    binaries = _binaries()
    if binaries is None or sys.platform == "win32":
        if os.environ.get("GITHUB_ACTIONS"):
            pytest.fail("Postgres bulunamadı; bulut tablosunun güvenlik testleri atlanamaz.")
        pytest.skip("Postgres kurulu değil")
    # Postgres root olarak çalışmaz. Kısa yol: soket adı 107 karakteri geçemez.
    as_user = ["runuser", "-u", "postgres", "--"] if os.geteuid() == 0 else []
    folder = Path(tempfile.mkdtemp(prefix="pg-", dir="/tmp"))
    if as_user:
        shutil.chown(folder, "postgres")
    data = folder / "veri"
    options = f"-k {folder} -c listen_addresses='' -c fsync=off"
    subprocess.run([*as_user, binaries / "initdb", "-D", data, "-U", "postgres", "-A", "trust", "-E", "UTF8",
                    "--locale=C.UTF-8", "--no-sync"], check=True, capture_output=True, cwd="/tmp")
    subprocess.run([*as_user, binaries / "pg_ctl", "-D", data, "-o", options, "-l", folder / "log", "-w", "start"],
                   check=True, stdout=subprocess.DEVNULL, cwd="/tmp")
    try:
        database = Database([str(binaries / "psql"), "-h", str(folder), "-U", "postgres", "-qAtX",
                             "-v", "ON_ERROR_STOP=1"])
        text = SQL.read_text(encoding="utf-8")
        database.admin("set client_min_messages = warning;" + SUPABASE + text + text)  # iki kez: yeniden çalıştırılabilir
        yield database
    finally:
        subprocess.run([*as_user, binaries / "pg_ctl", "-D", data, "-m", "immediate", "stop"], capture_output=True, cwd="/tmp")
        shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture
def db(server):
    server.admin(f"delete from auth.users; insert into auth.users values ('{A}'), ('{B}');")
    return server


def theme(value, **more):
    return {"tur": "ayar", "anahtar": "vela.tema", "deger": value, **more}


def test_two_people_cannot_see_or_change_each_other(db):
    assert db.write(A, theme("koyu")) == [("yazildi", 1, None)]
    assert db.rows(B) == []
    assert db.write(B, theme("acik")) == [("yazildi", 1, None)]  # aynı ad: B'nin kendi kaydı
    db.run("update kayitlar set deger = '\"x\"';", B)  # koşulsuz: sadece kendi satırına değer
    assert db.rows(A) == [["ayar", "vela.tema", "koyu", False, 1]]
    assert db.rows(B) == [["ayar", "vela.tema", "x", False, 2]]


@pytest.mark.parametrize("statement", [
    f"insert into kayitlar (kullanici, tur, anahtar, deger) values ('{A}', 'ayar', 'vela.x', '1');",
    f"update kayitlar set kullanici = '{A}';",
    "update kayitlar set anahtar = 'vela.y';",
    "update kayitlar set surum = 99;",
    "delete from kayitlar;",
    "truncate kayitlar;",
    "select * from auth.users;",
    "alter table kayitlar disable row level security;",
])
def test_signed_in_user_cannot_step_outside_the_rules(db, statement):
    db.write(B, theme("acik"))
    with pytest.raises(RuntimeError, match="permission denied|must be owner"):
        db.run(statement, B)
    assert db.rows(A) == []


@pytest.mark.parametrize("statement", [
    "select * from kayitlar;", "insert into kayitlar (tur, anahtar, deger) values ('ayar', 'vela.x', '1');",
    "select * from kayitlari_yaz('[]');", "select hesabimi_sil();",
])
def test_request_without_a_session_reaches_nothing(db, statement):
    with pytest.raises(RuntimeError, match="permission denied"):
        db.run(statement, role="anon")


def test_token_without_a_user_reaches_nothing(db):
    db.write(A, theme("koyu"))
    assert db.run("select count(*) from kayitlar;") == "0"
    for statement in ("select * from kayitlari_yaz('[]');", "select hesabimi_sil();"):
        with pytest.raises(RuntimeError, match="Oturum yok"):
            db.run(statement)


def test_every_table_in_public_has_row_level_security(db):
    assert db.admin("select relname from pg_class where relnamespace = 'public'::regnamespace "
                    "and relkind = 'r' and not relrowsecurity;") == ""


def test_newer_cloud_version_is_not_overwritten(db):
    db.write(A, theme("koyu"))
    assert db.write(A, theme("acik", surum=1)) == [("yazildi", 2, None)]
    # Öbür bilgisayar hâlâ 1. sürümü biliyor; kaydı hiç görmemiş olan 0 gönderir.
    assert db.write(A, theme("sistem", surum=1)) == [("cakisma", 2, None)]
    assert db.write(A, theme("sistem")) == [("cakisma", 2, None)]
    assert db.rows(A) == [["ayar", "vela.tema", "acik", False, 2]]


def test_restarted_cloud_is_reported_instead_of_written(db):
    # Bilgisayar 40. sürümü biliyor ama bulut boş ya da daha eski: hesap yeniden açılmış, veritabanı yedekten dönmüş.
    assert db.write(A, theme("koyu", surum=40)) == [("sifirlandi", 0, None)]
    db.write(A, theme("koyu"))
    assert db.write(A, theme("acik", surum=40)) == [("sifirlandi", 1, None)]
    assert db.rows(A) == [["ayar", "vela.tema", "koyu", False, 1]]


def test_pull_returns_only_what_changed_since_a_version(db):
    db.write(A, theme("koyu"), {"tur": "liste", "anahtar": "Benim", "deger": ["AAPL", "ş"]})
    db.write(A, theme("acik", surum=1))
    assert db.rows(A, since=2) == [["ayar", "vela.tema", "acik", False, 3]]
    assert db.rows(A, since=1) == [["liste", "Benim", ["AAPL", "ş"], False, 2], ["ayar", "vela.tema", "acik", False, 3]]


def test_deleted_record_leaves_a_marker_and_can_come_back(db):
    db.write(A, theme("koyu"))
    assert db.write(A, theme("koyu", silindi=True, surum=1)) == [("yazildi", 2, None)]
    assert db.rows(A) == [["ayar", "vela.tema", None, True, 2]]
    assert db.write(A, theme("acik", surum=2)) == [("yazildi", 3, None)]
    assert db.rows(A) == [["ayar", "vela.tema", "acik", False, 3]]


def test_rejected_record_does_not_stop_the_others(db):
    text = "x" * (MAX_RECORD_BYTES - 2)  # tırnaklarla tam sınırda: program da bunu gönderir
    result = db.write(A, theme(text), theme(text + "x", anahtar="vela.b"), {"tur": "Kötü tür", "anahtar": "a", "deger": 1},
                      {"tur": "ayar", "anahtar": "", "deger": 1}, {"tur": "ayar", "deger": 1},
                      theme("son", anahtar="vela.c"))
    assert result == [("yazildi", 1, None), ("reddedildi", 0, "kayitlar_deger"), ("reddedildi", 0, "kayitlar_tur"),
                      ("reddedildi", 0, "kayitlar_anahtar"), ("reddedildi", 0, ""), ("yazildi", 2, None)]


def test_unreadable_record_is_rejected_alone(db):
    rows = r"""[{"tur":"cizim","anahtar":"A","deger":["\u0000"],"surum":0},
               {"tur":"cizim","anahtar":"B","deger":["\ud800"],"surum":0},
               {"tur":"cizim","anahtar":"C","deger":["ş 😀"],"surum":"x"},
               {"tur":"cizim","anahtar":"D","deger":["ş 😀"],"surum":0}]"""
    out = db.run(f"select json_agg(json_build_array(sonuc, surum, neden)) from kayitlari_yaz('{rows}');", A)
    assert db.parse(out) == [("reddedildi", 0, "okunamadi")] * 3 + [("yazildi", 1, None)]
    assert db.rows(A) == [["cizim", "D", ["ş 😀"], False, 1]]


def test_account_is_limited_to_two_megabytes_but_can_always_shrink(db):
    big = "x" * 130_000
    results = [db.write(A, theme(big, anahtar=f"vela.{number}"))[0] for number in range(17)]
    assert [row[0] for row in results] == ["yazildi"] * 16 + ["reddedildi"]
    assert results[-1][2] == "kayitlar_toplam"
    assert db.write(B, theme("acik")) == [("yazildi", 1, None)]  # sınır kişi başına
    assert db.write(A, theme(None, anahtar="vela.0", silindi=True, surum=1))[0][0] == "yazildi"
    assert db.write(A, theme(big, anahtar="vela.16"))[0][0] == "yazildi"
    with pytest.raises(RuntimeError, match="2 MB"):  # sınır doğrudan yazmada da geçerli
        db.run(f"insert into kayitlar (tur, anahtar, deger) values ('ayar', 'vela.z', '\"{big}\"');", A)


def test_too_many_records_in_one_request_are_refused(db):
    with pytest.raises(RuntimeError, match="500"):
        db.write(A, *[theme("x", anahtar=f"vela.{number}") for number in range(501)])


def test_computers_writing_at_the_same_time_get_separate_versions_and_one_wins(db):
    # pg_sleep: hareketler gerçekten üst üste binsin.
    texts = [f"begin; {db.write_text(theme(str(n)), theme(n, anahtar=f'vela.{n}'))} select pg_sleep(0.1); commit;"
             for n in range(6)]
    results = []
    for process in [db.start(text, A) for text in texts]:
        out, error = process.communicate(timeout=30)
        assert not error
        results.append(db.parse(out.strip().splitlines()[0]))
    assert sorted(shared[0] for shared, _ in results) == ["cakisma"] * 5 + ["yazildi"]
    assert [row[4] for row in db.rows(A)] == [1, 2, 3, 4, 5, 6, 7]


def test_deleting_the_account_removes_only_that_persons_data(db):
    db.write(A, theme("koyu"))
    db.write(B, theme("acik"))
    db.run("select hesabimi_sil();", A)
    assert db.admin("select kullanici from kayitlar;") == B
    assert db.admin("select id from auth.users;") == B
    with pytest.raises(RuntimeError, match="foreign key"):  # süresi dolmamış eski oturum yeni kayıt bırakamaz
        db.write(A, theme("koyu"))


def test_no_key_is_written_in_the_cloud_folder():
    for path in SQL.parent.iterdir():
        assert not re.search(r"sb_(secret|publishable)_\w|eyJ\w{10}", path.read_text(encoding="utf-8")), path.name
