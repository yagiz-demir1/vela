"""Tür doğruluğu ölçümü (G-817): sabit, elle etiketli test setiyle bir istem sürümünün verdiği türler ne kadar doğru.

Set gizli depodadır (vela-veri `test-seti/`; başlıklar gizli veridir): `haber.csv` (id, date, source, title, url,
expected, also, surum<N>) ve `wiki.csv` (id, date, category, topics, text, expected, also). `expected` beklenen tür,
`also` kabul edilebilir öteki türlerdir (`|` ile). İki sayı çıkar: tam (`exact`: model `expected` dedi) ve doğru
(`accepted`: model `expected` ya da `also`'dan birini dedi). Sürümler `accepted` ile karşılaştırılır. `surum<N>`
sütunu N. istem sürümünün kayıttaki etiketidir: o sürüm model çağrılmadan ölçülür.

Kural (Yağız 18.12): yeni istem sürümü en az eskisi kadar doğru olmalıdır. Her model ölçümü sonuç defterine
(`RESULTS_FILE`) bir satır yazar; ölçülen sürüm, aynı setin aynı etiketlerle ölçülmüş başka sürümlerinin en iyisinden
düşükse `ok` yanlıştır ve komut 1 ile biter. Etiket düzeltilirse (`labels` özeti değişir) eski satırlarla
karşılaştırılmaz; setteki `surum<N>` sütunları her seferinde yeniden hesaplanır.

Başlıklar taramanın kendi yoluyla sorulur (`headline_log._classify`: aynı istem, aynı ayrıştırma, aynı gruplar; açık
olay listesi boş), maddeler Wikipedia kaydının istemiyle; ikisinde de nadir türler kayıttaki gibi ikinci kez sorulur
(G-818: "belirsiz" yazılan satır yanlış sayılır). Ön filtre uygulanmaz: her sürüm aynı satırlarla ölçülür.

Komut (GitHub Actions, vela-veri): `python -m vela.causal.accuracy --set <klasör> [--kayit <klasör>] [--tur haber]
[--eski]`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from vela.causal import common, events, headline_log, wiki_log
from vela.data.atomic import atomic_write_text

SETS = {"haber": "haber.csv", "wiki": "wiki.csv"}
NEEDED = ("id", "date", "expected", "also")
STORED = "surum"  # `surum4`: 4. istem sürümünün kayıttaki etiketi
RESULTS_FILE = "tur-dogrulugu.csv"  # kayıt klasöründe: her model ölçümü bir satır
RESULT_COLUMNS = ("time", "set", "prompt_version", "model", "rows", "exact", "accepted", "unlabelled", "labels")
CONFUSED = 10  # özette gösterilen en çok karışan (beklenen, verilen) çifti
JOB = "dogruluk"  # harcama defterindeki iş adı
MODEL_MINUTES = 15  # model cevaplarına ayrılan en çok süre (işin sınırı 20 dakikadır)
MODEL = "gemini-3.8-flash"  # taramanın modeli; yedeğe geçilmez, sürümler aynı modelle karşılaştırılır


def load(path: str | os.PathLike) -> pd.DataFrame:
    """Set dosyası; sütunu eksik, kimliği yinelenen ya da etiketsiz satırı olan dosya reddedilir (ValueError)."""
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    name = Path(path).name
    missing = [column for column in NEEDED if column not in frame.columns]
    if missing:
        raise ValueError(f"{name}: eksik sütun {missing}")
    if frame["id"].duplicated().any() or (frame["id"] == "").any() or (frame["expected"] == "").any():
        raise ValueError(f"{name}: yinelenen kimlik ya da etiketsiz satır var")
    return frame


def _fine(row) -> set[str]:
    return {row.expected, *(code for code in row.also.split("|") if code)}


def _digest(frame: pd.DataFrame) -> str:
    """Etiketlerin özeti: satır ya da etiket değişince değişir (eski ölçümlerle karşılaştırma biter)."""
    text = "\n".join(f"{row.id};{row.expected};{row.also}" for row in frame.itertuples())
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def score(frame: pd.DataFrame, labels: dict[str, str]) -> dict:
    """Etiketler (kimlik → verilen tür; cevapsız satır boş) → `{rows, exact, accepted, unlabelled, share, confused}`.
    `share` = accepted / rows; `confused`: en çok karışan çiftler (beklenen, verilen, kaç kez)."""
    exact = accepted = unlabelled = 0
    pairs: Counter = Counter()
    for row in frame.itertuples():
        got = labels.get(row.id) or ""
        exact += got == row.expected
        unlabelled += not got
        if got in _fine(row):
            accepted += 1
        else:
            pairs[(row.expected, got)] += 1
    return {"rows": len(frame), "exact": exact, "accepted": accepted, "unlabelled": unlabelled,
            "share": round(accepted / len(frame), 4) if len(frame) else 0.0,
            "confused": [{"expected": expected, "got": got, "count": count}
                         for (expected, got), count in pairs.most_common(CONFUSED)]}


def _headline_types(frame: pd.DataFrame, ask: Callable[..., str], catalog: list[dict], codes: list[str]) -> list[str]:
    today = pd.Timestamp(frame["date"].max())  # isteme "Bugün" diye yazılır: setin son günü (her ölçümde aynı istem)
    rows, open_events, out = frame[["date", "source", "title", "url"]].to_dict("records"), {}, []
    for start in range(0, len(rows), headline_log.BATCH):
        got, _, _ = headline_log._classify(ask, rows[start:start + headline_log.BATCH], catalog, codes, today, open_events)
        late = [row["late"] for row in got if row.get("late")]
        if late:  # G-818: tek cevapla ölçüm kayıttaki kuralı ölçmez
            raise ValueError(f"nadir türlerin ikinci sorusu cevapsız kaldı ({late[0]})")
        out += [row["type"] for row in got]
    return out


def _wiki_types(frame: pd.DataFrame, ask: Callable[..., str], catalog: list[dict], codes: list[str]) -> list[str]:
    rows = [{"date": row.date, "category": row.category, "text": row.text} for row in frame.itertuples()]
    for start in range(0, len(rows), wiki_log.BATCH):
        group = rows[start:start + wiki_log.BATCH]
        items = [{"day": row["date"], "category": row["category"], "text": row["text"]} for row in group]
        answer = common.call(ask, wiki_log.build_prompt(items, catalog), wiki_log.schema(codes))
        for row, label in zip(group, wiki_log.parse_answer(answer, len(group), set(codes)), strict=True):
            row.update(label)
        wiki_log._confirm(ask, group, catalog, codes)  # kayıttaki gibi: nadir türler ikinci kez sorulur (G-818)
    return [row["type"] for row in rows]


def _earlier(results: Path | None, name: str, digest: str) -> dict[str, int]:
    """Sonuç defterinde bu setin aynı etiketlerle ölçülmüş sürümleri → sürümün en iyi `accepted` sayısı."""
    if results is None or not results.is_file():
        return {}
    kept = pd.read_csv(results, dtype=str, keep_default_na=False)
    kept = kept[(kept["set"] == name) & (kept["labels"] == digest)]
    return {version: int(group["accepted"].astype(int).max()) for version, group in kept.groupby("prompt_version")}


def _keep(results: Path, row: dict) -> None:
    old = pd.read_csv(results, dtype=str, keep_default_na=False) if results.is_file() else pd.DataFrame()
    frame = pd.concat([old, pd.DataFrame([row])], ignore_index=True)[list(RESULT_COLUMNS)]
    results.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(results, frame.to_csv(index=False))


def measure(folder: str | os.PathLike, name: str, ask: Callable[..., str] | None = None, *,
            results: str | os.PathLike | None = None, stamp: str = "") -> dict:
    """Bir setin ölçümü: `{set, rows, labels, unknown, stored, [measured], [best_earlier], ok}`. `stored`: setteki
    `surum<N>` sütunlarından eski sürümler (modelsiz). `ask` verilirse şimdiki istem sürümü modele sorulur
    (`measured`), `results` defterine yazılır ve başka sürümlerin en iyisiyle (`best_earlier`: kayıtlı sütunlar +
    defter) karşılaştırılır: düşükse `ok` yanlış. `unknown`: setin kullandığı ama katalogda olmayan kodlar (o satırlar
    doğru cevaplanamaz)."""
    frame = load(Path(folder) / SETS[name])
    catalog = events.news_catalog()
    codes = [row["type"] for row in catalog]
    used = {code for row in frame.itertuples() for code in _fine(row)}
    stored = {column[len(STORED):]: score(frame, dict(zip(frame["id"], frame[column], strict=True)))
              for column in frame.columns if column.startswith(STORED) and column[len(STORED):].isdigit()}
    out: dict = {"set": name, "rows": len(frame), "labels": _digest(frame),
                 "unknown": sorted(used - {*codes, events.OTHER}), "stored": stored, "ok": True}
    if ask is None:
        return out
    version, types = ((headline_log.PROMPT_VERSION, _headline_types) if name == "haber"
                      else (wiki_log.PROMPT_VERSION, _wiki_types))
    got = score(frame, dict(zip(frame["id"], types(frame, ask, catalog, codes), strict=True)))
    out["measured"] = {"prompt_version": version, "model": str(getattr(ask, "model", "") or ""), **got}
    path = Path(results) if results else None
    others = {**_earlier(path, name, out["labels"]), **{key: item["accepted"] for key, item in stored.items()}}
    others.pop(version, None)  # aynı sürümün başka ölçümü kendisiyle karşılaştırılmaz
    if path:
        _keep(path, {"time": stamp, "set": name, "labels": out["labels"],
                     **{column: out["measured"][column] for column in RESULT_COLUMNS if column in out["measured"]}})
    if others:
        best = max(others, key=others.get)
        out["best_earlier"] = {"prompt_version": best, "accepted": others[best],
                               "share": round(others[best] / len(frame), 4)}
        out["ok"] = got["accepted"] >= others[best]
    return out


def main(argv: list[str] | None = None) -> int:
    """GitHub Actions girişi. Çıkış kodu: 0 tamam, 1 bir set daha önce ölçülen en iyi sürümünden düşük ya da ölçülemedi
    (model hatası, bozuk set), 2 anahtar yok (kayıtlı eski sürümler yine yazılır). İstekler Standart
    katmanda gider (G-1658: Flex üç denemede ölçümü süresinde bitiremedi); belirteçler `--kayit` klasöründeki harcama
    defterine (`spend.NEWS_FILE`) `JOB` adıyla yazılır."""
    parser = argparse.ArgumentParser(description="Sabit test setiyle haber ve Wikipedia istemlerinin tür doğruluğunu ölçer.")
    parser.add_argument("--set", dest="folder", required=True, help="test setinin klasörü (haber.csv, wiki.csv)")
    parser.add_argument("--tur", choices=tuple(SETS), action="append", help="ölçülecek set (verilmezse ikisi)")
    parser.add_argument("--kayit", help=f"kayıt klasörü: sonuç defteri ({RESULTS_FILE}) ve harcama defteri burada; "
                        "verilmezse ölçüm saklanmaz ve sadece setteki kayıtlı eski sürümle karşılaştırılır")
    parser.add_argument("--eski", action="store_true", help="model yok: sadece setteki kayıtlı eski sürümler ölçülür")
    args = parser.parse_args(argv)
    from vela.research import gemini, spend
    from vela.research.keys import load_keys

    proposer, ask, code = None, None, 0
    if not args.eski:
        try:
            proposer = gemini.GeminiProposer(load_keys(), models=[MODEL], paid_fallback=False,
                                             output_tokens=headline_log.OUTPUT_TOKENS, thinking=headline_log.THINKING,
                                             budget=MODEL_MINUTES * 60)
            ask = wiki_log._Asker(proposer)
        except gemini.QuotaExhausted as error:
            print(f"Gemini anahtarı yok: {error}")
            code = 2
    stamp = pd.Timestamp(common.now()).strftime(common.STAMP)
    out: dict = {"time": stamp, "sets": []}
    for name in args.tur or list(SETS):
        try:
            out["sets"].append(measure(args.folder, name, ask, stamp=stamp,
                                       results=Path(args.kayit) / RESULTS_FILE if args.kayit else None))
        except Exception as error:  # noqa: BLE001 — bir set ölçülemese de öteki ölçülür ve belirteçler deftere girer
            out["sets"].append({"set": name, "ok": False, "error": f"{type(error).__name__}: {error}"[:500]})
    if proposer is not None and args.kayit:
        out.update(spend.account(Path(args.kayit) / spend.NEWS_FILE, JOB, [proposer.tokens], stamp))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return code or (0 if all(item["ok"] for item in out["sets"]) else 1)


if __name__ == "__main__":
    sys.exit(main())
