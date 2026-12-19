"""Gemini harcama defteri (G-813, Yağız 18.12): çalışma başına belirteçler, ayın tahmini harcaması, sınır uyarısı.

Haber taraması (`causal.headline_log`) ve Wikipedia kaydı (`causal.wiki_log`) strateji fikirlerinden ayrı bir Google
projesinin anahtarıyla çalışır; o projenin kendi aylık harcama sınırı vardır. Her çalışma, cevap gelen isteklerinin
belirteçlerini ve tahmini maliyetini deftere yazar; ayın toplamı sınırla karşılaştırılır.

- İki defter: `NEWS_FILE` (haber kayıt dalında) ve `WIKI_FILE` (veri-paketi sürümünde, Wikipedia kaydının yanında). Her iş
  yalnız kendi defterine yazar, ötekini sadece okur: iki iş aynı dosyaya yazmaz, yarış olmaz.
- Satır: çalışma × model (`COLUMNS`). Maliyet `cost.request_usd` ile, anahtarın adı ne olursa olsun **ücretli** sayılarak
  hesaplanır: istemci `GEMINI_API_KEY` adıyla okunan anahtarı "ücretsiz" sayar, taramanın anahtarı ise faturalıdır.
- Fiyatı tabloda olmayan modelin satırında `usd` boş kalır ve okunurken yeniden fiyatlanır: fiyat `cost.PRICES`'a
  eklenince eski satırlar da sayılır. O zamana kadar ay toplamı eksiktir (`unknown`: fiyatsız istek sayısı) ve uyarı çıkar.
- Ay, UTC takvim ayıdır. Tahmin sınırın `WARN_SHARE` payına ulaşınca `warning` dolar; işler bunu kırmızı bitirir, dosyalar
  yine yazılır. İstekleri durduran bu kural değil Google'ın kendi sınırıdır (dolunca başlıklar bekler, G-800).
- Sayı tahmindir (cevapsız denemeler sayılmaz, fiyat tablodan); kesin tutar Google'ın faturasındadır.
- Defter çalışmayı durdurmaz: satırlar sona eklenir (var olan içerik yeniden yazılmaz), okunamayan satır atlanıp
  söylenir, defter işlenemezse `account` hata yükseltmez, uyarı döndürür (çalışmanın özeti ve günlüğü yine yazılsın).
"""

from __future__ import annotations

import csv
import io
import os
from collections.abc import Iterable
from datetime import date
from pathlib import Path

from vela.research import cost

NEWS_FILE = "haber-harcama.csv"
WIKI_FILE = "wiki-olaylar-harcama.csv"  # adı Wikipedia kaydının dosyalarıyla başlar: iş akışı onlarla indirir ve yükler
COLUMNS = ("time", "job", "model", "tier", "requests", "input", "output", "thoughts", "usd")
COUNTS = ("requests", "input", "output", "thoughts")
STANDARD = "standart"  # katman verilmemiş istek; öteki katmanlar ve fiyat çarpanları `cost.TIERS`
WARN_SHARE = 0.8


def _usd(model: str, tier: str, counts: dict, stamp: str) -> float | None:
    return cost.request_usd(model, True, counts["input"], counts["output"] + counts["thoughts"],
                            date.fromisoformat(stamp[:10]), tier or STANDARD)


def rows(used: Iterable[dict[str, dict]], job: str, stamp: str) -> list[dict]:
    """Bir çalışmanın defter satırları. `used`: çalışmadaki istemcilerin `GeminiProposer.tokens` sözlükleri (Wikipedia
    kaydında işçi başına bir istemci); aynı model ve katman (G-814: istemcinin `tier` alanı, yoksa standart) tek satırda
    toplanır, cevap almamış model satır açmaz. Maliyet katmanın çarpanıyla hesaplanır (`cost.TIERS`)."""
    totals: dict[tuple[str, str], dict] = {}
    for tokens in used:
        for item in tokens.values():
            row = totals.setdefault((item["model"], item.get("tier") or STANDARD), dict.fromkeys(COUNTS, 0))
            for name in COUNTS:
                row[name] += int(item.get(name) or 0)
    out = []
    for (model, tier), counts in totals.items():
        if counts["requests"]:
            usd = _usd(model, tier, counts, stamp)
            out.append({"time": stamp, "job": job, "model": model, "tier": tier, **counts,
                        "usd": None if usd is None else round(usd, 6)})
    return out


def total(new: list[dict]) -> dict:
    """Çalışmanın toplamı (özete yazılır); fiyatsız model varsa `usd` None."""
    known = [row["usd"] for row in new if row["usd"] is not None]
    return {**{name: sum(row[name] for row in new) for name in COUNTS},
            "usd": round(sum(known), 6) if len(known) == len(new) else None}


def _read(path: str | os.PathLike) -> list[dict]:
    try:
        return list(csv.DictReader(io.StringIO(Path(path).read_text(encoding="utf-8", errors="replace"))))
    except OSError:
        return []


def record(path: str | os.PathLike, new: list[dict]) -> None:
    """Satırları defterin sonuna ekler (defter yoksa başlığıyla açar); var olan içerik okunmaz ve yeniden yazılmaz."""
    if not new:
        return
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    old = target.read_bytes() if target.exists() else b""
    with target.open("a", encoding="utf-8", newline="") as handle:
        if old and not old.endswith(b"\n"):  # yarım kalmış son satır: yeni satır ona yapışmasın
            handle.write("\n")
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        if not old:
            writer.writeheader()
        writer.writerows([{column: "" if row.get(column) is None else row[column] for column in COLUMNS}
                          for row in new])


def month(paths: Iterable[str | os.PathLike], stamp: str, cap: float | None = None) -> dict:
    """`stamp`'in ayında bütün defterlerin toplamı: {month, requests, input, output, thoughts, usd, unknown}. `cap`
    (USD) verilirse `cap` ve `share` (harcama / sınır) eklenir; eşik aşılmışsa ya da fiyatsız istek varsa `warning`."""
    out = {"month": stamp[:7], **dict.fromkeys(COUNTS, 0), "usd": 0.0, "unknown": 0}
    priceless: set[str] = set()
    broken = 0
    for path in paths:
        for row in _read(path):
            if not str(row.get("time") or "").startswith(out["month"]):
                continue
            try:
                counts = {name: int(float(row.get(name) or 0)) for name in COUNTS}
                usd = (float(row["usd"]) if row.get("usd")
                       else _usd(row.get("model") or "", row.get("tier") or "", counts, row["time"]))
            except (TypeError, ValueError):  # elle bozulmuş ya da yarım yazılmış satır: toplamı durdurmaz
                broken += 1
                continue
            for name in COUNTS:
                out[name] += counts[name]
            if usd is None:
                out["unknown"] += counts["requests"]
                priceless.add(row.get("model") or "?")
            else:
                out["usd"] += usd
    out["usd"] = round(out["usd"], 4)
    notes = []
    if cap and cap > 0:
        share = out["usd"] / cap
        out.update(cap=cap, share=round(share, 2))
        if share >= WARN_SHARE:
            notes.append(f"Bu ayın tahmini Gemini harcaması {out['usd']:.2f} $, sınır {cap:.2f} $ "
                         f"(%{round(share * 100)}). Uyarı eşiği %{round(WARN_SHARE * 100)}.")
    if priceless:
        notes.append(f"{out['unknown']} isteğin modeli fiyat tablosunda yok ({', '.join(sorted(priceless))}): "
                     "tahmin eksik, fiyat `research/cost.py`'ye eklenmeli.")
    if broken:
        notes.append(f"{broken} defter satırı okunamadı ve sayılmadı: tahmin eksik olabilir.")
    if notes:
        out["warning"] = " ".join(notes)
    return out


def account(ledger: str | os.PathLike, job: str, used: Iterable[dict[str, dict]], stamp: str, *,
            others: Iterable[str | os.PathLike] = (), cap: float | None = None) -> dict:
    """Çalışmayı kendi defterine işler; özete eklenecek iki parçayı döndürür: `tokens` (bu çalışma) ve `spend` (ayın
    durumu; `others`: öteki işlerin defterleri). Defter yazılamaz ya da okunamazsa hata yükselmez: `spend` sadece
    `warning` taşır."""
    new = rows(used, job, stamp)
    try:
        record(ledger, new)
        state = month([ledger, *others], stamp, cap)
    except Exception as error:  # noqa: BLE001 — defter yüzünden çalışmanın özeti ve günlüğü kaybolmasın
        state = {"warning": f"Harcama defteri işlenemedi ({type(error).__name__}: {error})"[:300]}
    return {"tokens": total(new), "spend": state}
