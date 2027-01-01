"""Sürüm yalnız test edilmiş içerikten çıkar (G-2133).

`windows-exe.yml` ile `test.yml` ("Testler") aynı anda, birbirinden habersiz başlar; testler düşse de sürüm yayımlanıyordu.
Ayrıca sürümsüz birleşen işlerden sonra elle başlatılan sürümde o içerik için test hiç çalışmamış olabilir.

Bu betik derlenen dosyaların git tree özetini bulur ve "Testler" çalışmaları arasında aynı tree için yeşil olanı arar. Commit değil
tree karşılaştırılır: birleştirme yeni bir commit yapar, dosyalar aynıysa önerideki yeşil sonuç geçerlidir.

    python .github/kontrol/test_edilmis.py --basladi   # derlemeden önce: yeşil ya da süren bir çalışma var mı
    python .github/kontrol/test_edilmis.py             # yayımlamadan önce: yeşil olanı bekler (`WAIT_MINUTES`)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable

WORKFLOW = "test.yml"
PAGES = 3  # en yeni 300 çalışma
WAIT_MINUTES = 30
PAUSE_SECONDS = 30
LATE_SECONDS = 120  # aynı anda başlayan çalışma listede biraz geç görünür
NO_RESULT = ("cancelled", "skipped", "action_required", "stale", "neutral")  # yarıda kalan çalışma içerik hakkında bir şey söylemez
# Eski işin yeniden çalıştırılması eski kodu en yeni sürüm diye yayımlardı: güncelleme, derleme saatine bakar.
AGAIN = "yeşil olunca sürümü main dalında yeni bir çalışmayla başlat (bu işi yeniden çalıştırma)."

Api = Callable[[str], dict]


def runs_of(api: Api, repo: str, tree: str) -> list[dict]:
    """Aynı içeriği (tree) deneyen "Testler" çalışmaları, yeniden eskiye."""
    found = []
    for page in range(1, PAGES + 1):
        runs = api(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page=100&page={page}").get("workflow_runs") or []
        found += [run for run in runs if (run.get("head_commit") or {}).get("tree_id") == tree]
        if len(runs) < 100:
            break
    return found


def verdict(runs: list[dict]) -> str:
    """"yesil": biri geçti; "suruyor": geçen yok, biten de olabilir ama biri sürüyor; "kirmizi": düştü; "yok": sonuç yok."""
    if any(run.get("conclusion") == "success" for run in runs):
        return "yesil"
    if any(run.get("status") != "completed" for run in runs):
        return "suruyor"
    return "kirmizi" if any(run.get("conclusion") not in NO_RESULT for run in runs) else "yok"


def check(api: Api, repo: str, tree: str, *, started: bool = False, wait_minutes: float = WAIT_MINUTES,
          sleep: Callable[[float], None] = time.sleep) -> tuple[bool, str]:
    """(sürüm sürebilir mi, açıklama). `started`: süren çalışma da yeter, beklenmez."""
    for turn in range(int(wait_minutes * 60 / PAUSE_SECONDS) + 1):
        if turn:
            sleep(PAUSE_SECONDS)
        runs = runs_of(api, repo, tree)
        state = verdict(runs)
        if state == "yesil":
            return True, "Bu içerik test edildi: " + next(run["html_url"] for run in runs if run.get("conclusion") == "success")
        if state == "suruyor" and started:
            return True, "Testler sürüyor: " + next(run["html_url"] for run in runs if run.get("status") != "completed")
        if state == "kirmizi" and turn * PAUSE_SECONDS >= LATE_SECONDS:
            return False, "Bu içeriğin testleri geçmedi: " + next(
                run["html_url"] for run in runs if run.get("conclusion") not in NO_RESULT)
        if state == "yok" and turn * PAUSE_SECONDS >= LATE_SECONDS:
            return False, f"Bu içerik için Testler'den sonuç yok. Önce Actions → Testler → Run workflow ile çalıştır; {AGAIN}"
    return False, f"Testler {wait_minutes:g} dakikada bitmedi; {AGAIN}"


def _api(path: str) -> dict:
    request = urllib.request.Request(f"https://api.github.com/{path}", headers={
        "Accept": "application/vnd.github+json", "Authorization": f"Bearer {os.environ['GH_TOKEN']}"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5)
    raise AssertionError("ulaşılmaz")


def main(argv: list[str]) -> int:
    tree = subprocess.run(["git", "rev-parse", "HEAD^{tree}"], check=True, capture_output=True, text=True).stdout.strip()
    allowed, text = check(_api, os.environ["GITHUB_REPOSITORY"], tree, started="--basladi" in argv)
    print(("" if allowed else "::error::") + text)
    return 0 if allowed else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
