"""Üyelik ve onay tablosu (G-1130): `bulut/002_uyeler.sql` geçici, gerçek bir Postgres'te."""

import json

import pytest
from gecici_postgres import MEMBERS_SQL, A, B, server  # noqa: F401 (server: fixture)


@pytest.fixture
def db(server):  # noqa: F811
    server.admin(f"delete from auth.users; insert into auth.users values ('{A}', 'a@example.com'), ('{B}', 'b@example.com');")
    return server


def own(db, user):
    return json.loads(db.run("select coalesce(json_agg(json_build_array(eposta, kod, onayli)), '[]') from uyeler;", user))


def test_new_account_waits_for_approval_and_sees_only_itself(db):
    assert own(db, A) == [["a@example.com", "AAAAAAAA", False]]
    db.admin(f"update uyeler set onayli = true where kod = '{A[:8].upper()}';")  # panelde yapılan
    assert own(db, A)[0][2] is True and own(db, B)[0][2] is False
    assert own(db, None) == []


@pytest.mark.parametrize("statement", [
    "update uyeler set onayli = true;", f"insert into uyeler (kullanici, onayli) values ('{A}', true);",
    "delete from uyeler;", "select uye_ekle();", "alter table uyeler disable row level security;"])
def test_nobody_can_approve_themselves(db, statement):
    with pytest.raises(RuntimeError, match="permission denied|must be owner"):
        db.run(statement, B)
    assert own(db, B)[0][2] is False


def test_request_without_a_session_reads_nothing(db):
    with pytest.raises(RuntimeError, match="permission denied"):
        db.run("select * from uyeler;", role="anon")


def test_accounts_from_before_the_table_are_approved_and_a_second_run_approves_nobody(db):
    text = "set client_min_messages = warning;" + MEMBERS_SQL.read_text(encoding="utf-8")
    db.admin("drop trigger uye_ekle on auth.users; drop table uyeler;" + text)
    assert own(db, A)[0][2] is True and own(db, B)[0][2] is True
    new = "cccccccc-0000-4000-8000-000000000003"
    db.admin(f"insert into auth.users values ('{new}', 'c@example.com');" + text)
    assert own(db, new)[0][2] is False


def test_deleting_the_account_removes_the_membership(db):
    db.run("select hesabimi_sil();", A)
    assert db.admin(f"select count(*) from uyeler where kullanici = '{A}';") == "0"


def test_sign_up_stops_when_too_many_accounts_wait(db):
    add = "insert into auth.users (id) select gen_random_uuid() from generate_series(1, {});"
    db.admin(add.format(48))
    with pytest.raises(RuntimeError, match="sınırı doldu"):
        db.admin(add.format(1))
    db.admin("update uyeler set onayli = true where kod = 'AAAAAAAA';" + add.format(1))
