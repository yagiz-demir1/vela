"""Sertifika zincirini eksik gönderen sunucuyu güvenle okuma (G-1383).

Sorun: bazı sunucular (23.12.2026'dan beri TCMB) kendi sertifikasını gönderip ara sertifikayı göndermeyebiliyor.
Tarayıcılar eksik halkayı sertifikanın içindeki adresten (AIA, "CA Issuers") indirir; Python indirmez ve
"unable to get local issuer certificate" hatası verir. `open_url` normal isteği dener; sadece bu hatada ve sadece
`HOSTS`'taki sunucularda eksik halkayı aynı yoldan indirip isteği bir kez daha dener.

Denetim gevşemez:
- İkinci istek de sertifikayı ve sunucu adını denetler; zincir yine bilgisayarın güvendiği bir kök sertifikada bitmelidir
  (`VERIFY_X509_PARTIAL_CHAIN` kapatılır: ara sertifika tek başına güven kaynağı olmaz).
- İndirilen sertifika kendi kendini imzalamışsa (kök) kullanılmaz: araya giren biri kendi kökünü tanıtamaz.
- Windows bir kökü ilk gerektiğinde indirir, Python bunu yapmaz: yeni bilgisayarda bilinen bir kök eksik görünebilir (G-2102,
  Avrupa Komisyonu). O zaman istek, programla gelen kök listesiyle (certifi: Mozilla'nın listesi) bir kez daha denenir.
- Ara sertifikanın düz http ile inmesi zararsızdır: imzası köke kadar denetlenir.
"""

from __future__ import annotations

import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

HOSTS = frozenset({"www.tcmb.gov.tr"})
MISSING_ISSUER = (20, 21)  # OpenSSL: yerel düzenleyen sertifika yok / ilk sertifika doğrulanamadı
MAX_STEPS = 3  # sunucu sertifikasından köke en çok bu kadar ara halka
MAX_BYTES = 100_000
TIMEOUT = 15
# "CA Issuers" kaydı: nesne kimliği 1.3.6.1.5.5.7.48.2, ardından bağlantı metni (etiket 0x86, bir baytlık uzunluk)
_ISSUER_URL = re.compile(rb"\x06\x08\x2b\x06\x01\x05\x05\x07\x30\x02\x86([\x01-\x7f])", re.S)


def issuer_url(der: bytes) -> str:
    """Sertifikanın düzenleyeninin indirilebileceği http(s) adresi; yoksa ""."""
    for found in _ISSUER_URL.finditer(der):
        url = der[found.end():found.end() + found.group(1)[0]].decode("ascii", errors="ignore")
        if url.lower().startswith(("http://", "https://")):
            return url
    return ""


def _name(parts) -> str:
    return " ".join(str(parts).casefold().split())


def intermediate(data: bytes) -> bytes | None:
    """İndirilen dosya (DER ya da PEM) tek bir ara sertifikaysa DER hâli; kök (kendi imzaladığı), sertifika yetkilisi
    olmayan ya da okunamayan dosyada None."""
    try:
        der = ssl.PEM_cert_to_DER_cert(data.decode("ascii").strip()) if data.lstrip().startswith(b"-----BEGIN") else data
        store = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        store.load_verify_locations(cadata=der)
    except (ssl.SSLError, ValueError):
        return None
    authorities = store.get_ca_certs()  # sadece sertifika yetkilileri listelenir
    if store.cert_store_stats()["x509"] != 1 or len(authorities) != 1:
        return None
    return None if _name(authorities[0]["subject"]) == _name(authorities[0]["issuer"]) else der


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=TIMEOUT) as response:  # noqa: S310 (`issuer_url`: sadece http(s))
        return response.read(MAX_BYTES)


def completed_context(host: str, port: int = 443, *, context: ssl.SSLContext | None = None) -> ssl.SSLContext | None:
    """Sunucunun göndermediği ara sertifikaları eklenmiş denetim ortamı; eksik halka bulunamadıysa None. `context`
    (test): başlangıç ortamı; verilmezse bilgisayarın güvendiği kökler."""
    context = context or ssl.create_default_context()
    context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
    der = ssl.PEM_cert_to_DER_cert(ssl.get_server_certificate((host, port), timeout=TIMEOUT))
    found = 0
    for _ in range(MAX_STEPS):
        url = issuer_url(der)
        try:
            next_der = intermediate(_download(url)) if url else None
        except (OSError, ValueError):  # üst halka inmedi: o ana kadar bulunanlar yetebilir
            next_der = None
        if next_der is None:
            break
        context.load_verify_locations(cadata=next_der)
        der, found = next_der, found + 1
    return context if found else None


def _known_roots() -> ssl.SSLContext:
    """Programla gelen kök listesi; bilgisayarınki eklenmez."""
    import certifi

    return ssl.create_default_context(cafile=certifi.where())


def _issuer_missing(error: urllib.error.URLError) -> bool:
    return isinstance(error.reason, ssl.SSLCertVerificationError) and error.reason.verify_code in MISSING_ISSUER


def open_url(request: urllib.request.Request, timeout: float):
    """`urllib.request.urlopen`; sertifikanın düzenleyeni bulunamadıysa önce programın kök listesiyle, `HOSTS`'taki sunucuda
    sonra da göndermediği ara halka tamamlanıp yeniden denenir."""
    try:
        return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 (çağıran sabit adres verir)
    except urllib.error.URLError as error:
        if not _issuer_missing(error):
            raise
        try:
            return urllib.request.urlopen(request, timeout=timeout, context=_known_roots())  # noqa: S310
        except (ImportError, OSError) as second:
            if isinstance(second, urllib.error.HTTPError):  # bağlantı kuruldu, cevap hata
                raise
        address = urllib.parse.urlsplit(request.full_url)
        if address.hostname not in HOSTS:
            raise
        try:
            context = completed_context(address.hostname, address.port or 443)
        except (OSError, ValueError):
            context = None
        if context is None:
            raise
        return urllib.request.urlopen(request, timeout=timeout, context=context)  # noqa: S310
