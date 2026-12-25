"""Doğum tarihi (G-1536): `bulut/004_dogum.sql` geçici, gerçek bir Postgres'te."""

import pytest
from gecici_postgres import A, B, server  # noqa: F401 (server: fixture)


@pytest.fixture
def db(server):  # noqa: F811
    server.admin(f"delete from auth.users; insert into auth.users values ('{A}', 'a@example.com'), ('{B}', 'b@example.com');")
    return server


def test_account_from_an_old_version_opens_without_a_birthday(db):
    assert db.run("select onayli, dogum is null from uyeler;", A) == "f|t"


def test_member_writes_and_sees_only_their_own_birthday(db):
    db.run("select dogum_yaz('1990-05-04');", A)
    assert db.run("select dogum from uyeler;", A) == "1990-05-04"
    assert db.run("select dogum is null from uyeler;", B) == "t"  # tek satır görür: kendisininki


def test_birthday_is_written_once(db):
    db.run("select dogum_yaz('1990-05-04');", A)
    db.run("select dogum_yaz('1970-01-01');", A)
    assert db.run("select dogum from uyeler;", A) == "1990-05-04"


@pytest.mark.parametrize("value", ["'1899-12-31'", "current_date + 2", "null"])
def test_impossible_date_is_refused(db, value):
    with pytest.raises(RuntimeError, match="Doğum tarihi geçerli değil"):
        db.run(f"select dogum_yaz({value});", A)


def test_nobody_reads_or_writes_a_birthday_around_the_function(db):
    with pytest.raises(RuntimeError, match="permission denied"):
        db.run("update uyeler set dogum = '1990-05-04';", A)
    for statement in ("select dogum from uyeler;", "select dogum_yaz('1990-05-04');"):
        with pytest.raises(RuntimeError, match="permission denied"):
            db.run(statement, role="anon")
