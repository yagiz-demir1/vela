"""Bulut tablosu testleri için geçici, gerçek bir Postgres (G-941): `bulut/*.sql` orada sırayla çalıştırılır.

Supabase'in kendi parçaları (roller, `auth.users`, `auth.uid()`, yeni tabloya herkese yetki veren eski varsayılan)
`SUPABASE` metninde taklit edilir. Postgres kurulu değilse testler atlanır; GitHub'da atlanamaz.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

SQL = Path(__file__).parents[1] / "bulut" / "001_kayitlar.sql"
MEMBERS_SQL = SQL.with_name("002_uyeler.sql")
SITE_SQL = SQL.with_name("003_site.sql")
BIRTHDAY_SQL = SQL.with_name("004_dogum.sql")
A, B = "aaaaaaaa-0000-4000-8000-000000000001", "bbbbbbbb-0000-4000-8000-000000000002"
SUPABASE = """
create role anon nologin; create role authenticated nologin; create role service_role nologin bypassrls;
create schema auth; grant usage on schema auth to anon, authenticated, service_role;
create table auth.users (id uuid primary key, email text);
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


def _start():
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
        text = "".join(path.read_text(encoding="utf-8") for path in (SQL, MEMBERS_SQL, SITE_SQL, BIRTHDAY_SQL))
        database.admin("set client_min_messages = warning;" + SUPABASE + text + text)  # iki kez: yeniden çalıştırılabilir
        yield database
    finally:
        subprocess.run([*as_user, binaries / "pg_ctl", "-D", data, "-m", "immediate", "stop"], capture_output=True, cwd="/tmp")
        shutil.rmtree(folder, ignore_errors=True)


server = pytest.fixture(scope="module", name="server")(_start)
postgres = pytest.fixture(scope="module", name="postgres")(_start)  # tarayıcı testlerinde `server` programın sunucusudur
