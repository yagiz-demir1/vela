"""Sektör düzeyinde sınırlı zincir araması (G-143, nedensellik 4. parça).

Yağız'ın seçimi: önce hipotez, sonra sınırlı arama. Arama sadece sektör serilerinde yapılır; hisse sütunları aramaya
hiç girmez (hisse düzeyi sadece açık soruda, `chain.run_chain` ile).

Yöntem (ışın araması):
1. Verilen neden (ör. Brent en kötü %10) bulma döneminde olay serisine çevrilir.
2. Her sektör × yön × gecikme adayı hızlı p-değeriyle (`step.stats(permutations=0)`) taranır; en iyi `beam` aday alınır.
3. Her alınan adayın koşulsuz hareketi (`chain.move_event`) yeni olay olur ve bir sonraki adım aynı biçimde taranır,
   `depth` adıma kadar. Seçilen adaylarla `beam^depth` zincir oluşur.
4. Her zincir `trials.evaluate` ile tam ölçülür (kaydırma testi, bulma + doğrulama, FDR) ve kayda girer.
5. **Taranan her aday bir denemedir:** tarama p-değerleri tek bir arama satırında (`screened_p`) kayda yazılır ve
   FDR ailesine girer. Bu yüzden arama bilerek dar tutulur: aday sayısı arttıkça hiçbir zincir düzeltmeden geçemez.

Sonuç: `chains` (en iyi zincirler, hükümleriyle), `screened` (taranan aday sayısı), `period`.
"""

from __future__ import annotations

import pandas as pd

from vela.causal import chain, propose, sectors, step, trials

DEFAULT_LAGS = [(1, 1), (1, 3)]
DIRECTIONS = ("up", "down")


def _candidates(panel: pd.DataFrame, lags, market_by_exchange: dict[str, str] | None) -> list[dict]:
    items = []
    for column in sectors.sector_columns(panel):
        exchange = column[len(sectors.PREFIX):].split("/", 1)[0]
        market = (market_by_exchange or {}).get(exchange)
        for direction in DIRECTIONS:
            for lag in lags:
                items.append({"column": column, "direction": direction, "lag": list(lag), "market": market})
    return items


def pool(panel: pd.DataFrame, symbols: pd.DataFrame | None = None, *, lags=None, tails=(None,),
         market_by_exchange: dict[str, str] | None = None) -> list[dict]:
    """Geniş aday havuzu (G-370): sektörler + endeks, emtia, döviz, tahvil + dış seriler (faiz, enflasyon, makro).

    Hisse ve takvim olayı girmez. Her seri × yön × gecikme × `tails` (None: her hareket; 0,1: sadece büyük hareket).
    Sektör kendi endeksinden `market_by_exchange` ile arındırılır (diğerlerinde yok)."""
    if symbols is not None and not sectors.sector_columns(panel):
        panel = sectors.add_sector_series(panel, symbols)
    lags = [tuple(l) for l in (lags or DEFAULT_LAGS)]
    items = []
    for title, columns in propose.allowed_columns(panel, symbols).items():
        for column, _ in columns:
            if column.startswith(("olay:", "jeopolitik:")):  # sadece neden olabilir (G-480: GPR)
                continue
            market = None
            if column.startswith(sectors.PREFIX):
                market = (market_by_exchange or {}).get(column[len(sectors.PREFIX):].split("/", 1)[0])
            for direction in DIRECTIONS:
                for lag in lags:
                    for tail in tails:
                        item = {"column": column, "direction": direction, "lag": list(lag), "market": market}
                        items.append(item if tail is None else {**item, "tail": float(tail)})
    return items


def _id(item: dict) -> tuple:
    return (item["column"], item["direction"], tuple(item["lag"]), item["market"], item.get("tail"))


def search(panel: pd.DataFrame, cause: dict, symbols: pd.DataFrame | None = None, *, register: trials.Register | None,
           depth: int = 2, beam: int = 3, lags=None, market_by_exchange: dict[str, str] | None = None,
           period=None, split: str | None = None, label: str | None = None, candidates: list[dict] | None = None,
           keep: int | None = None, family: str | None = None, source: str = "arama",
           conditional: bool = False, target: str | None = None, progress=None) -> dict:
    """Nedenden başlayan en iyi sektör zincirlerini arar. `symbols` verilirse sektör sütunları tabloya eklenir.

    G-370 (derin arama altyapısı): `candidates` kendi aday listesi (`pool`; yoksa sadece sektörler). `keep`: her
    seviyeden sonra tarama p'si en küçük `keep` yol kalır (yoksa `beam^depth` zincir); iş `1 + keep × (depth − 1)`
    genişletmeyle sınırlanır ve doğrulamaya en çok `keep` finalist çıkar. `family` / `source`: kayıttaki aile ve kaynak
    (`trials`: adlı aile ana aileyi bozmaz, doğrulama finalistler arasında düzeltilir).

    `conditional=True`: bir sonraki adımın olayı önceki düğümün koşulsuz hareketi değil, **yolun kendisi**dir (neden
    oldu ve o ana kadarki bütün adımlar tuttu; son adımın penceresi bittiği güne yazılır). Koşulsuz taramada 2. adımdan
    sonrası nedenden bağımsızdır: gerçek veride her nedenin arkasına aynı genel bağ (VIX düştü → endeks çıktı) eklendi.
    Adım yola ancak tarama p'si < 0,05 ise alınır; yolun puanı (ışında kalma sırası) bütün yolun nedenden sonraki
    sıklığının p'sidir (doğrudan okuma), son adımınki değil.
    Koşullu taramada yolda kalan olay 30'un altına inince yol orada biter: zincirler 2…`depth` adım, veri ne kadar
    taşıyorsa.

    `progress(taranan)` (G-372): her genişletmeden sonra o ana kadar taranan aday sayısıyla çağrılır.

    `target` (G-371, sadece koşullu taramada): zincir bu seride biter. Hedef ilk adım olamaz (zincir en az 2 adım),
    ara adım da olamaz; yönünü ve gecikmesini tarama seçer. Her genişletmede ışına ek olarak hedefin en iyi adayı da
    denenir; hedefe anlamlı biçimde ulaşmayan yol sonuçta yer almaz (hiçbiri ulaşmazsa `chains` boştur). Adlı ailede kayda sadece p ≤ 0,2 olan tarama değerleri yazılır, gerisi sayı olarak (`screened_more`)."""
    if not chain.MIN_STEPS <= depth <= chain.MAX_STEPS:
        raise ValueError(f"depth {chain.MIN_STEPS}–{chain.MAX_STEPS} olmalı")
    # G-740: tarama bulma döneminde, doğrulama aynı ayrımla. Öncelik: `period` (bitişinin ertesi günü ayrımdır),
    # `split`, kayıt klasöründeki ayar; kayıt yoksa varsayılan (geçici kayıt kullanıcının ayarını okumaz).
    if period is not None:
        if len(period) < 2 or not period[1]:
            raise ValueError("Arama sadece bulma döneminde yapılır (dönemin bitişi gerekli)")
        split = (pd.Timestamp(period[1]) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    else:
        split = split or (trials.split_date(register.path.parent) if register is not None else trials.default_split())
        period = trials.periods(split)[0]
    if symbols is not None and not sectors.sector_columns(panel):
        panel = sectors.add_sector_series(panel, symbols)
    lags = [tuple(l) for l in (lags or DEFAULT_LAGS)]
    if candidates is None:
        candidates = _candidates(panel, lags, market_by_exchange)
    if not candidates:
        raise ValueError("Tabloda sektör serisi yok (sectors.add_sector_series)")
    if keep is not None and keep < 1:
        raise ValueError("keep en az 1 olmalı")
    target_items: list[dict] = []
    if target is not None:
        if not conditional:
            raise ValueError("Hedef sadece koşullu taramada (conditional=True) verilebilir")
        if target not in panel.columns or target.startswith(("olay:", "jeopolitik:")):
            raise ValueError(f"Hedef tabloda yok ya da takvim olayı: {target!r}")
        if target == cause["column"]:
            raise ValueError("Hedef nedenle aynı seri olamaz")
        candidates = [c for c in candidates if c["column"] != target]
        target_items = [{"column": target, "direction": direction, "lag": list(lag), "market": None}
                        for direction in DIRECTIONS for lag in lags]
    measured: dict[tuple, pd.Series] = {}

    def outcome(item: dict) -> pd.Series:
        """Adımın sonucu; `item` saati hizalanmış adımdır (`chain.timed_step`): önceki düğüme göre penceresi bir gün
        kayabilir, aynı aday en çok iki kez ölçülür."""
        key = _id(item)
        if key not in measured:
            measured[key] = step.outcome(panel, item["column"], **chain._step_args(item))
        return measured[key]

    screened_p: list[float] = []

    def expand(event: pd.Series, path: list[dict], used: set[str]) -> list[dict]:
        scored = []
        previous = path[-1]["column"] if path else cause["column"]
        for c in candidates + (target_items if path else []):
            if c["column"] in used:
                continue
            out = outcome(chain.timed_step(previous, c))
            result = step.stats(event, out, permutations=0)
            if result["n"] < step.MIN_SAMPLE:
                screened_p.append(None)  # sayılır ama p'si yok (yetersiz örnek; küçük n'de p yanıltıcı)
                continue
            screened_p.append(result["p_value"])
            scored.append((result["p_value"], -abs(result["lift"]), c, result))
        scored.sort(key=lambda item: (item[0], item[1]))
        if progress is not None:
            progress(len(screened_p))
        if conditional:
            # Şans sınırının içindeki ya da beklenenden **az** gerçekleşen (çift yönlü p küçük ama fark < 0) adım yola alınmaz: zayıf bir ilk adımın arkasına nedenle ilgisiz güçlü bir genel
            # bağ eklenip yol "güçlü" görünmesin. Yön ve gecikme farklı da olsa aynı seri bir kez: ışın tek seriyle dolmasın.
            seen, unique = set(), []
            for entry in scored:
                if entry[0] < trials.ALPHA and entry[3]["lift"] > 0 and entry[2]["column"] not in seen:
                    seen.add(entry[2]["column"])
                    unique.append(entry)
            scored = [u for u in unique if u[2]["column"] != target][:beam] + [u for u in unique if u[2]["column"] == target]
        return [{"step": c, "screen": r} for _, _, c, r in scored[:beam + bool(target_items)]]

    root = chain.within(chain._cause_event(panel, cause), period)  # G-480: GPR gazete gününe kayar
    # Yol: (puan, adımlar, sıradaki adımın olayı, kullanılan seriler, bütün yolun D'ye hizalı sonucu, yolun süresi)
    paths = [(0.0, [], root, {cause["column"]}, None, 0)]
    reached: list[tuple] = []  # hedefe ulaşan yollar (G-371)
    ended: list[tuple] = []  # koşullu taramada devam edemeyen (yolda < 30 olay kalan ya da anlamlı adımı olmayan) yollar
    for _ in range(depth):
        grown = []
        for score, path, event, used, whole, offset in paths:
            picks = expand(event, path, used)
            before = len(grown)
            for pick in picks:
                item, new_score, new_whole = pick["step"], pick["screen"]["p_value"], None
                steps = chain.timed(cause["column"], path + [item])
                end = steps[-1]["lag"][1]
                if conditional:
                    # Son adım yeterli olayla mı ölçülüyor: `run_chain`'in hunisiyle aynı sayım (olaylar bütün yolun
                    # süresiyle seyreltilir; taramadaki n bundan büyüktür). Yetmiyorsa bu uzatma alınmaz.
                    frame, chosen, _ = chain._path_frame(root, [outcome(i) for i in steps], steps)
                    before_last = frame.iloc[:, 1:-1].to_numpy()[chosen] > 0.5
                    if int(before_last.all(axis=1).sum()) < step.MIN_SAMPLE:
                        continue
                    # Puan: bütün yol nedenden sonra, nedensiz günlere göre daha mı sık (doğrudan okuma). Son adımın
                    # kendi p'si değil: şansla geçmiş zayıf bir ilk adımın arkasındaki güçlü genel bağ puanı yükseltmesin.
                    aligned = outcome(steps[-1]).shift(-offset)
                    new_whole = aligned if whole is None else whole * aligned
                    path_stats = step.stats(root, new_whole, spacing=offset + end, permutations=0)
                    new_score = path_stats["p_value"] if path_stats["lift"] > 0 else 1.0
                if target is not None and item["column"] == target:
                    reached.append((new_score, path + [item]))  # zincir hedefte biter, uzatılmaz
                    continue
                grown.append((new_score, path + [item], used | {item["column"]}, new_whole, offset + end))
            if conditional and len(grown) == before:
                ended.append((score, path))
        if keep is not None:
            grown = sorted(grown, key=lambda g: g[0])[:keep]  # sıralama kararlı: eşitlikte tarama sırası
            if conditional:  # bütün uzatmaları kesilen yol kaybolmasın: kendisi finalist adayı olarak kalır
                alive = {tuple(_id(i) for i in g[1][:-1]) for g in grown}
                ended.extend((item[0], item[1]) for item in paths
                             if item[1] and tuple(_id(i) for i in item[1]) not in alive
                             and not any(done == item[1] for _, done in ended))
        paths = []
        for score, path, used, whole, offset in grown:
            item = path[-1]
            if conditional:  # sıradaki olay yolun kendisi: neden oldu ve bütün adımlar tuttu, yolun bittiği güne taşınmış
                following = (root * whole).shift(offset)
            else:
                following = chain.within(chain.move_event(panel, item["column"], direction=item["direction"],
                                                          lag=tuple(item["lag"]), market=item["market"],
                                                          tail=item.get("tail")), period)
            paths.append((score, path, following, used, whole, offset))
    finished = reached if target is not None else ended + [(item[0], item[1]) for item in paths]
    if keep is not None:
        finished = sorted(finished, key=lambda g: g[0])
    finished = [path for _, path in finished if len(path) >= chain.MIN_STEPS][:keep]
    specs = [{"cause": cause, "steps": path} for path in finished]

    # Kayıt verilmediyse geçici bir kayıt: aile yine tarananlar + bu aramanın zincirleri (sonuç aynı çıkar).
    target = register if register is not None else trials.Register(_scratch_path())
    row = {"source": source, "label": label, "cause": cause, "screened_p": screened_p,
           "depth": depth, "beam": beam, "chains": len(specs)}
    if family:  # geniş arama: satır küçük kalsın; p > 0,2 düzeltmeden zaten geçemez, sadece sayılır
        small = [p for p in screened_p if p is not None and p <= trials.KEPT_P]
        row.update({"family": family, "screened_p": small,
                    "screened_more": sum(p is not None for p in screened_p) - len(small)})
    target.add(row)
    results = [trials.evaluate(panel, spec, target, source=source, label=label, family=family, split=split)
               for spec in specs]
    results.sort(key=lambda r: (r["discovery"]["direct"]["p_value"] if r["discovery"]["direct"]["p_value"] is not None else 1.0))
    return {"cause": cause, "chains": results, "screened": len(screened_p), "period": list(period),
            "depth": depth, "beam": beam, "note": "Taranan her aday bir denemedir ve şans düzeltmesine girer."}


def _scratch_path():
    """Kayıt verilmeyen arama için geçici dosya (kapanışta silinir)."""
    import atexit
    import shutil
    import tempfile
    from pathlib import Path
    folder = tempfile.mkdtemp(prefix="vela-arama-")
    atexit.register(shutil.rmtree, folder, True)
    return Path(folder) / trials.FILE
