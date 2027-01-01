"""G-1383: ara sertifikasını göndermeyen sunucu, denetim gevşetilmeden okunur. Yerel sertifikalarla, ağ yok."""

import http.server
import shutil
import ssl
import subprocess
import threading
import urllib.error
import urllib.request

import pytest

from vela.data import news, tls

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl yok")
URL = "http://ca.example/ara.cer"


def _openssl(folder, *args):
    subprocess.run(["openssl", *args], cwd=folder, check=True, capture_output=True)


def _sign(folder, name, issuer, extensions):
    (folder / f"{name}.ext").write_text(extensions, encoding="ascii")
    _openssl(folder, "req", "-new", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{name}.key", "-out", f"{name}.csr",
             "-subj", f"/CN={name}")
    signer = ["-signkey", f"{name}.key"] if issuer is None else ["-CA", f"{issuer}.pem", "-CAkey", f"{issuer}.key",
                                                                 "-CAcreateserial"]
    _openssl(folder, "x509", "-req", "-in", f"{name}.csr", *signer, "-days", "30", "-extfile", f"{name}.ext",
             "-out", f"{name}.pem")


@pytest.fixture(scope="module")
def chain(tmp_path_factory):
    """kok → ara → localhost; ayrıca aynı adla araya giren birinin kendi kökü (sahte → sahte_sunucu)."""
    folder = tmp_path_factory.mktemp("sertifika")
    authority = "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n"
    leaf = f"subjectAltName=DNS:localhost\nauthorityInfoAccess=caIssuers;URI:{URL}\nauthorityKeyIdentifier=keyid\n"
    _sign(folder, "kok", None, authority)
    _sign(folder, "ara", "kok", authority + "authorityKeyIdentifier=keyid\n")
    _sign(folder, "sunucu", "ara", leaf)
    _sign(folder, "tam", "kok", leaf)
    _sign(folder, "sahte", None, authority)
    _sign(folder, "sahte_sunucu", "sahte", leaf)
    return folder


@pytest.fixture
def serve(chain):
    servers = []

    class Feed(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<rss/>")

        def log_message(self, *args):
            pass

    def start(name):
        """Sadece kendi sertifikasını gönderen (zinciri eksik) https sunucusu; adresi döner."""
        server = http.server.ThreadingHTTPServer(("localhost", 0), Feed)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain / f"{name}.pem", chain / f"{name}.key")
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        server.handle_error = lambda *args: None  # reddedilen el sıkışma beklenen durum
        servers.append(server)
        return f"https://localhost:{server.server_address[1]}/"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture
def trust(chain, monkeypatch):
    """Bilgisayarın güvendiği tek kök `kok`; `localhost` izinli sunucu; indirilen dosya `files`'tan."""
    monkeypatch.setenv("SSL_CERT_FILE", str(chain / "kok.pem"))
    monkeypatch.setenv("SSL_CERT_DIR", str(chain / "yok"))
    monkeypatch.setenv("no_proxy", "localhost")
    monkeypatch.setattr(tls, "HOSTS", frozenset({"localhost"}))
    def found(url):
        if url not in files:
            raise urllib.error.URLError("yok")
        return files[url]

    files, asked = {URL: (chain / "ara.pem").read_bytes()}, []
    monkeypatch.setattr(tls, "_download", lambda url: asked.append(url) or found(url))
    return files, asked


def test_server_without_its_intermediate_certificate_is_read(serve, trust):
    address = serve("sunucu")
    with pytest.raises(urllib.error.URLError, match="CERTIFICATE_VERIFY_FAILED"):
        urllib.request.urlopen(address, timeout=5)
    assert news.default_fetch(address) == b"<rss/>"
    assert trust[1] == [URL]


def test_an_unreachable_root_address_does_not_discard_the_found_intermediate(chain, serve, trust, monkeypatch):
    """Ara sertifikanın kendi adresi (kök) inmese de zincir tamamdır."""
    address, first = serve("sunucu"), tls.issuer_url
    monkeypatch.setattr(tls, "issuer_url", lambda der: first(der) or "http://ca.example/yok.cer")
    assert news.default_fetch(address) == b"<rss/>"
    assert trust[1] == [URL, "http://ca.example/yok.cer"]


def test_a_self_signed_root_offered_by_the_server_is_never_trusted(chain, serve, trust):
    trust[0][URL] = (chain / "sahte.pem").read_bytes()
    with pytest.raises(urllib.error.URLError, match="CERTIFICATE_VERIFY_FAILED"):
        news.default_fetch(serve("sahte_sunucu"))
    assert tls.intermediate((chain / "sahte.pem").read_bytes()) is None
    assert tls.intermediate((chain / "sunucu.pem").read_bytes()) is None  # yetkili olmayan sertifika
    assert tls.intermediate(b"<html>") is None
    assert tls.intermediate((chain / "ara.pem").read_bytes()) == ssl.PEM_cert_to_DER_cert((chain / "ara.pem").read_text())


def test_intermediate_alone_is_not_an_anchor_when_its_root_is_unknown(chain, serve, trust, monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", str(chain / "sahte.pem"))  # `kok` bu bilgisayarda güvenilir değil
    with pytest.raises(urllib.error.URLError, match="CERTIFICATE_VERIFY_FAILED"):
        news.default_fetch(serve("sunucu"))


def test_other_hosts_keep_the_plain_error(serve, trust, monkeypatch):
    monkeypatch.setattr(tls, "HOSTS", frozenset({"www.tcmb.gov.tr"}))
    with pytest.raises(urllib.error.URLError, match="CERTIFICATE_VERIFY_FAILED"):
        news.default_fetch(serve("sunucu"))
    assert trust[1] == []


def test_a_root_missing_on_this_computer_is_taken_from_the_bundled_list(chain, serve, trust, monkeypatch):
    """G-2102: Windows'ta kök henüz inmemiş; sunucu zincirini tam gönderse de `ec.europa.eu` okunamıyordu."""
    monkeypatch.setenv("SSL_CERT_FILE", str(chain / "sahte.pem"))
    monkeypatch.setattr(urllib.request, "_opener", None)  # önceki testin kök listesini tutar
    monkeypatch.setattr(tls, "HOSTS", frozenset())
    with pytest.raises(urllib.error.URLError, match="CERTIFICATE_VERIFY_FAILED"):
        news.default_fetch(serve("tam"))
    monkeypatch.setattr("certifi.where", lambda: str(chain / "kok.pem"))
    assert news.default_fetch(serve("tam")) == b"<rss/>"
    monkeypatch.setenv("SSL_CERT_FILE", str(chain / "kok.pem"))
    monkeypatch.setattr(urllib.request, "_opener", None)
    with pytest.raises(urllib.error.URLError, match="CERTIFICATE_VERIFY_FAILED"):  # iki listede de olmayan kök yine reddedilir
        news.default_fetch(serve("sahte_sunucu"))
