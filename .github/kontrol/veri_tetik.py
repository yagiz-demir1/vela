"""Veri tetikleyicisi (10.12, Yağız: nedensellik verisi düzenli gelsin).

Sorun: gizli `vela-veri` deposundaki zamanlanmış işler (haber arşivi o zaman saatlikti, şirket bildirimleri 4 saatte bir, gece
veri hafta içi 22:37 UTC) GitHub'ın zamanlayıcısında atlanıyor: 09.12 07:06'dan 10.12 01:30'a kadar hiçbiri başlamadı.

Çözüm: bu betik herkese açık `vela` deposunda 10 dakikada bir çalışır (orada dakika ücretsiz) ve her işin son
çalışma zamanına bakar. Vadesi gelmiş iş elle başlatılır (`workflow_dispatch`). Bir çalışma atlansa da bir sonraki
kaçırılanı telafi eder. Kural:
- Aralıklı iş: son başlangıcından bu yana en az `every_minutes` geçtiyse.
- Günlük iş: izin verilen günlerdeki en son `slot` (ya da `slots` listesindeki en yakın) saatinden sonra hiç
  başlamadıysa (gece kaçarsa sabah telafi).

Gizli depoya erişim için `VELA_VERI_TETIK` gizli değişkeni gerekir: sadece vela-veri'de "Actions: Read and write"
izni olan ince ayarlı bir token. Yoksa uyarı yazılır ve iş yeşil biter. Günlüğe sadece iş adları ve kararlar yazılır.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

REPO = "yagiz-demir1/vela-veri"
ENV_TOKEN = "VELA_VERI_TETIK"
# 13.12 (Yağız, G-795): haber-arsivi.yml (saatlik, ~600-720 dk/ay) kaldırıldı; başlık arşivi artık 4 saatlik
# haber-olaylari.yml'in bir adımı (aynı resmi kaynaklar iki kez okunmaz).
# 13.12 (G-796): haber-olaylari.yml önce kendi zamanlamasına bırakılmıştı; GitHub zamanlayıcısı onu ilk 5,5 saatte
# hiç başlatmadı (17:53 ve 20:23 UTC atlandı). Artık burada 230 dk'da bir başlatılır. Kural son başlangıca bakar
# (zamanlayıcının ya da elle başlatılan da sayılır). vela-veri'deki işte sadece günde iki yedek zamanlama satırı
# kaldı (tetikleyici durursa diye): en çok +2 çalışma/gün.
JOBS = {
    "sirket-bildirimleri.yml": {"every_minutes": 230},
    "haber-olaylari.yml": {"every_minutes": 230},
    "gece-veri.yml": {"slot": "22:37", "weekdays": [0, 1, 2, 3, 4]},  # pazartesi=0
    # 12.12: BIST mali tabloları gece 00:23 ve 05:47'de GitHub zamanlayıcısında hiç başlamadı; iki slot da izlenir.
    "bist-finansal.yml": {"slots": ["00:23", "05:47"]},
}

Api = Callable[..., dict]


def _last_slot(rule: dict, now: datetime) -> datetime | None:
    found = []
    for slot in rule.get("slots") or [rule["slot"]]:
        hour, minute = (int(part) for part in slot.split(":"))
        for back in range(8):
            day = (now - timedelta(days=back)).replace(hour=hour, minute=minute, second=0, microsecond=0)
            if day <= now and day.weekday() in rule.get("weekdays", range(7)):
                found.append(day)
                break
    return max(found, default=None)


def due(rule: dict, now: datetime, last_start: datetime | None) -> bool:
    if "every_minutes" in rule:
        return last_start is None or now - last_start >= timedelta(minutes=rule["every_minutes"])
    slot = _last_slot(rule, now)
    return slot is not None and (last_start is None or last_start < slot)


def plan(now: datetime, last: dict[str, datetime | None]) -> list[dict]:
    items = []
    for workflow, rule in JOBS.items():
        start = last.get(workflow)
        is_due = due(rule, now, start)
        seen = start.strftime("%Y-%m-%d %H:%M UTC") if start else "hiç"
        items.append({"workflow": workflow, "due": is_due,
                      "reason": f"son başlangıç {seen}; {'başlatılıyor' if is_due else 'vadesi gelmedi'}"})
    return items


def _parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def run(api: Api, repo: str = REPO, *, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    branch = api("GET", f"repos/{repo}")["default_branch"]
    last, errors = {}, {}
    for workflow in JOBS:
        try:
            runs = api("GET", f"repos/{repo}/actions/workflows/{workflow}/runs?per_page=1").get("workflow_runs") or []
            last[workflow] = _parse(runs[0].get("created_at")) if runs else None
        except (OSError, ValueError) as error:  # bir işin hatası diğerlerini durdurmaz; 10 dk sonra yeniden denenir
            errors[workflow] = f"okunamadı ({type(error).__name__}); bu tur atlandı"
    items = [item for item in plan(now, last) if item["workflow"] not in errors]
    items += [{"workflow": name, "due": False, "reason": reason} for name, reason in errors.items()]
    for item in items:
        if item["due"]:
            try:
                api("POST", f"repos/{repo}/actions/workflows/{item['workflow']}/dispatches", {"ref": branch})
            except (OSError, ValueError) as error:
                item["reason"] = f"başlatılamadı ({type(error).__name__}); 10 dk sonra yeniden denenecek"
    return items


def github_api(token: str) -> Api:
    def call(method: str, path: str, body: dict | None = None) -> dict:
        request = urllib.request.Request(
            f"https://api.github.com/{path}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "vela-veri-tetik"})
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (sabit GitHub adresi)
            text = response.read()
        return json.loads(text) if text else {}

    return call


def main(argv: list[str] | None = None) -> int:
    token = os.environ.get(ENV_TOKEN, "").strip()
    if not token:
        print(f"::warning::{ENV_TOKEN} gizli değişkeni yok; vela-veri işleri başlatılmadı.")
        return 0
    for item in run(github_api(token)):
        print(f"{item['workflow']}: {item['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
