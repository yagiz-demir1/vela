"""Bulut işlevi `bulut/veri.ts` (G-983): gerçek dosya Node ile çalıştırılır; hesap sunucusu ve GitHub taklittir."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from vela.data import finansal_gece, news_sync, pack_sync, private_repo

SOURCE = Path("bulut/veri.ts")
KEY = "github_pat_gizli"
LISTING = "releases/tags/veri-paketi"

HARNESS = """
const { setup, requests } = JSON.parse(process.argv[2]);
let handler;
const calls = [];
globalThis.Deno = {
  serve: (given) => { handler = given; },
  env: { get: (name) => ({ SUPABASE_URL: "https://proje.example", VERI_DEPOSU_ANAHTARI: setup.key })[name] },
};
globalThis.fetch = async (url, options) => {
  calls.push({ url, headers: options.headers });
  if (url.startsWith("https://proje.example/rest/")) {
    const own = url.endsWith("/uyeler?select=onayli&kullanici=eq.u1") && options.headers.Authorization === "Bearer iyi";
    if (!own || setup.approvalFails) return new Response("{}", { status: 500 });
    return new Response(JSON.stringify(setup.members ?? [{ onayli: true }]));
  }
  if (url.startsWith("https://proje.example/")) {
    const ok = options.headers.Authorization === "Bearer iyi" && options.headers.apikey === "acik";
    return new Response(ok ? '{"id": "u1"}' : "{}", { status: ok ? 200 : 403 });
  }
  if (setup.broken) throw new Error("ağ " + setup.key);
  if (setup.listing && url.endsWith("/tags/veri-paketi")) return new Response(JSON.stringify(setup.listing));
  const headers = { ...setup.headers, ...(setup.location ? { Location: setup.location } : {}) };
  return new Response(setup.status === 302 ? null : JSON.stringify(setup.body ?? {}), { status: setup.status ?? 200, headers });
};
await import(process.argv[3]);
const answers = [];
for (const { token, body, method } of requests) {
  const headers = { apikey: "acik", ...(token ? { Authorization: `Bearer ${token}` } : {}) };
  const reply = await handler(new Request("https://proje.example/functions/v1/veri",
    { method: method ?? "POST", headers, ...(method === "GET" ? {} : { body }) }));
  answers.push([reply.status, await reply.json()]);
}
console.log(JSON.stringify({ answers, calls }));
"""


@pytest.fixture
def run(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node yok")
    (tmp_path / "veri.mjs").write_text(SOURCE.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "dene.mjs").write_text(HARNESS, encoding="utf-8")

    def call(*requests, **setup):
        given = json.dumps({"setup": {"key": KEY, **setup}, "requests": list(requests)})
        done = subprocess.run([node, tmp_path / "dene.mjs", given, (tmp_path / "veri.mjs").as_uri()],
                              capture_output=True, text=True, encoding="utf-8", timeout=30)
        assert done.returncode == 0, done.stderr
        result = json.loads(done.stdout)
        assert KEY not in json.dumps(result["answers"])  # anahtar hiçbir cevapta yok
        github = [entry for entry in result["calls"] if "api.github.com" in entry["url"]]
        return result["answers"], github

    return call


def ask(path, token="iyi", **more):
    return {"token": token, "body": json.dumps({"yol": path}), **more}


def test_nobody_reads_without_a_valid_sign_in(run):
    answers, github = run(ask(LISTING, token=None), ask(LISTING, token="eski"))
    assert [status for status, _ in answers] == [401, 401]
    assert github == []  # depoya hiç gidilmedi


@pytest.mark.parametrize(("setup", "expected"), [
    ({"members": [{"onayli": False}]}, [403, {"code": "onay_yok"}]), ({"members": []}, [403, {"code": "onay_yok"}]),
    ({"members": [{"onayli": "true"}]}, [403, {"code": "onay_yok"}]), ({"approvalFails": True}, [502, {"code": "depo"}])])
def test_account_that_is_not_approved_gets_nothing(run, setup, expected):
    answers, github = run(ask(LISTING), ask("releases/assets/5"), ask("contents/haberler.csv?ref=kayit/haberler"), **setup)
    assert answers == [expected] * 3 and github == []


def test_only_the_files_the_program_needs_can_be_asked_for(run):
    paths = ["contents/.github/workflows/gece-veri.yml?ref=main", "contents/haberler.csv?ref=main", "releases/assets/12/../../..",
             "../vela/contents/README.md", "releases/assets/1\n", "", None, ["releases/assets/1"], {"a": 1}]
    answers, github = run(*[ask(path) for path in paths], {"token": "iyi", "body": "bozuk"}, ask(LISTING, method="GET"))
    assert [status for status, _ in answers] == [403] * (len(paths) + 1) + [405]
    assert github == []


def test_every_address_the_program_downloads_is_allowed(run):
    urls = [pack_sync.RELEASE_URL, news_sync.ARCHIVE_URL, finansal_gece.PREPARED_URL,
            *[f"{private_repo.REPO}contents/{name}?ref=kayit/haber-olaylari"  # G-1604: yalnız eski sürümler indirir
              for name in ("haber-olay-ozet.json", "haber-olaylari-son.csv", "haber-olaylari.csv")]]
    answers, github = run(*[ask(url.removeprefix(private_repo.REPO)) for url in urls],
                          body={"assets": [], "download_url": "https://indir.example/x?token=1"})
    assert [status for status, _ in answers] == [200] * len(urls)
    assert [entry["url"] for entry in github] == urls
    assert answers[1][1] == {"adres": "https://indir.example/x?token=1"}


def test_listing_has_only_names_and_addresses(run):
    asset = {"name": "icerik.json", "url": private_repo.REPO + "releases/assets/5"}
    answers, _ = run(ask(LISTING), body={"assets": [{**asset, "uploader": {"login": "x"}}], "author": {}})
    assert answers == [[200, {"assets": [asset]}]]


def test_release_file_is_answered_with_its_temporary_address(run):
    listing = {"assets": [{"name": "a", "url": private_repo.REPO + "releases/assets/5"}]}
    answers, github = run(ask("releases/assets/5"), ask("releases/assets/5"), ask("releases/assets/6"), status=302,
                          location="https://indir.example/5?sig=a", listing=listing)
    link = [200, {"adres": "https://indir.example/5?sig=a"}]
    assert answers == [link, link, [403, {"code": "izin_yok"}]]  # 6 başka bir sürümün eki: verilmez
    asked = [entry["url"].removeprefix(private_repo.REPO) for entry in github]
    assert asked == [LISTING, "releases/assets/5", "releases/assets/5", LISTING]
    assert github[1]["headers"]["Accept"] == "application/octet-stream"


@pytest.mark.parametrize(("setup", "expected"), [
    ({"key": ""}, [424, {"code": "anahtar_yok"}]), ({"status": 401}, [424, {"code": "anahtar_gecersiz"}]),
    ({"status": 403}, [424, {"code": "anahtar_gecersiz"}]), ({"status": 429}, [429, {"code": "yogun"}]),
    ({"status": 403, "headers": {"x-ratelimit-remaining": "0"}}, [429, {"code": "yogun"}]),
    ({"status": 403, "headers": {"retry-after": "60"}}, [429, {"code": "yogun"}]),
    ({"status": 404}, [404, {"code": "dosya_yok"}]), ({"status": 500}, [502, {"code": "depo"}]),
    ({"broken": True}, [502, {"code": "depo"}])])
def test_failures_have_a_reason_and_never_the_key(run, setup, expected):
    answers, _ = run(ask(LISTING), **setup)
    assert answers == [expected]


def test_no_secret_is_written_in_the_file():
    assert not re.search(r"github_pat_|ghp_|sb_secret_|eyJ", SOURCE.read_text(encoding="utf-8"))
