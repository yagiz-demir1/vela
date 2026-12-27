"""Sabit bir https adresinden metin ya da dosya indirme: geçici hatada birkaç kez dener (G-242).

Faiz (`rates_fetch`), makro (`macro_update`) ve takvim (`calendar_fetch`) güncellemeleri kullanır; eskiden aynı
döngü üçünde de kopyaydı. Bu modüller GitHub iş akışlarında çalışır; program açıkken çağrılmaz.
"""

import http.client
import time
import urllib.request

TIMEOUT_SECONDS = 60
ATTEMPTS = 3


def fetch_bytes(url: str, headers: dict[str, str], label: str | None = None, data: bytes | None = None) -> bytes:
    """Adresin ham içeriği. Ağ hatası, zaman aşımı ve HTTP hatasında 5 ve 10 sn bekleyip yeniden dener; üçüncüde
    OSError. `label` verilirse hata mesajında adres yerine o yazılır; `data` verilirse POST ile gönderilir."""
    request = urllib.request.Request(url, data=data, headers=headers)
    last_error: Exception | None = None
    for attempt in range(ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 (sabit https adresi)
                return response.read()
        except (OSError, http.client.HTTPException) as exc:  # HTTPException: bağlantı içeriğin ortasında kesildi
            last_error = exc
            if attempt + 1 < ATTEMPTS:
                time.sleep(5 * (attempt + 1))
    if label:
        raise OSError(f"{label} okunamadı ({ATTEMPTS} deneme): {last_error}")
    raise OSError(f"okunamadı ({ATTEMPTS} deneme): {url}: {last_error}")


def fetch_text(url: str, headers: dict[str, str], label: str | None = None, errors: str = "strict",
               data: bytes | None = None) -> str:
    """Adresin metni (UTF-8; baştaki BOM atılır); deneme ve hata davranışı `fetch_bytes` ile aynı.
    `errors="replace"` bozuk harfi yer tutucuyla değiştirir (varsayılan: hata)."""
    return fetch_bytes(url, headers, label, data).decode("utf-8-sig", errors=errors)
