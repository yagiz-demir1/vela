"""Site izni (G-1325): `bulut/003_site.sql` geçici, gerçek bir Postgres'te."""

import json

import pytest
from gecici_postgres import MEMBERS_SQL, SITE_SQL, A, B, server  # noqa: F401 (server: fixture)


@pytest.fixture
def db(server):  # noqa: F811
    server.admin(f"delete from auth.users; insert into auth.users values ('{A}', 'a@example.com'), ('{B}', 'b@example.com');")
    return server


def allow(db, user, value="true"):
    db.admin(f"update uyeler set site = {value} where kullanici = '{user}';")  # panelde yapılan


def asked(db, user) -> str:
    """Kapının sorduğu gibi: jetonsuz."""
    return db.run(f"select site_izni('{user}');", role="anon")


def test_permission_is_off_until_it_is_given_and_ends_when_it_is_taken(db):
    assert asked(db, A) == "f"
    allow(db, A)
    assert (asked(db, A), asked(db, B)) == ("t", "f")
    allow(db, A, "false")
    assert asked(db, A) == "f"


def test_data_pack_approval_does_not_open_the_site(db):
    db.admin("update uyeler set onayli = true;")
    assert asked(db, A) == "f"


def test_unknown_or_empty_account_gets_no(db):
    assert asked(db, "cccccccc-0000-4000-8000-000000000003") == "f"
    assert db.run("select site_izni(null);", role="anon") == "f"


def test_person_reads_only_their_own_permission(db):
    allow(db, B)
    assert json.loads(db.run("select json_agg(site) from uyeler;", A)) == [False]
    assert json.loads(db.run("select json_agg(site) from uyeler;", B)) == [True]


@pytest.mark.parametrize("statement", [
    "update uyeler set site = true;", f"insert into uyeler (kullanici, site) values ('{A}', true);",
    f"select site_izni('{A}');",  # programın sormasına gerek yok: kendi satırını okur
])
def test_signed_in_person_cannot_give_the_permission(db, statement):
    with pytest.raises(RuntimeError, match="permission denied"):
        db.run(statement, B)
    assert asked(db, B) == "f"


def test_request_without_a_session_learns_nothing_else(db):
    allow(db, A)
    with pytest.raises(RuntimeError, match="permission denied"):
        db.run("select site from uyeler;", role="anon")


def test_running_the_files_again_keeps_the_permissions(db):
    allow(db, A)
    db.admin("set client_min_messages = warning;" + "".join(path.read_text(encoding="utf-8") for path in (MEMBERS_SQL, SITE_SQL)))
    assert (asked(db, A), asked(db, B)) == ("t", "f")


def test_deleted_account_loses_the_permission(db):
    allow(db, A)
    db.run("select hesabimi_sil();", A)
    assert asked(db, A) == "f"
