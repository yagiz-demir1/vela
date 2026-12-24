"""Olay kütüphanesi: hizalı tablodan geçmiş olay listesi (G-420, olay tabanlı nedensellik 1. parça, Yağız 12.12).

Yağız'ın isteği: neden-sonuç fiyat serisi seçerek değil, haber ve resmi kararlardan anlaşılan **olaylardan** kurulsun;
tarih seçilmesin, sistem bugünkü olayların geçmişteki benzerlerine baksın. Haber arşivi 08.12.2026'da başladığı için
geçmiş, yapılandırılmış veriden gelir. Bu modül o geçmişi tek listeye çevirir; sonraki parçalar (başlıkların olay
türüne sınıflanması, benzer olay ölçümü) aynı tür kodlarını kullanır.

Olay türleri (`type` = `<tür>:<konu>`):
- `faiz_artis|faiz_indirim:<PARA>`: politika faizinin değiştiği gün (`faiz:<PARA>` sütunu).
- `faiz_sabit:<PARA>`: takvimde karar günü var, faiz o gün ve ertesi iş günü değişmedi.
- `<seri>_yukari|_asagi:<konu>`: enflasyon, işsizlik, büyüme, güven serisinde yeni değerin **yayımlandığı** gün,
  önceki yayımlanan değere göre yön.
- `takvim:<kod>`: ekonomik takvim olayı (`olay:<kod>` sütunu), yönsüz.
- `sert_yukselis|sert_dusus:<SEMBOL>`: sabit sürücü listesindeki (petrol, kur, VIX…) serinin kendi son bir yılının
  en uç %2'lik hareketi (`sharp.TAIL`; eşik sadece geçmişten, `step.event`).

- `jeopolitik:risk|catisma|tehdit` (G-427): jeopolitik risk endeksinin (GPR; `vela.data.gpr`) toplam, eylem ve
  tehdit serisinde kendi son bir yılının en uç %2'lik günlük sıçraması. **Vekil ölçüdür:** tek tek olaylar elle
  seçilmez, gazete haberlerinin yoğunluğu ölçülür (`proxy_note`). Gün, olayın olduğu gündür (gazete günü − 1).
  `jeopolitik:teror` türünün geçmişi yok.
- `jeopolitik:yumusama` (G-474): toplam GPR serisinin aynı ölçüyle sert günlük **düşüşü**; bir sıçramadan sonraki
  `FADE_DAYS` iş günü içindeki düşüş sayılmaz (o, haber yoğunluğunun sönmesidir). Zayıf bir vekildir: gerçek bir
  ateşkes ya da barış haberini ayırt etmez (`CALM_NOTE`).
- `jeopolitik:<sınıf>_<kapsam>` (G-428): GDELT olay kayıtlarında (`vela.data.gdelt`) sınıfın (protesto, tehdit,
  yaptırım, çatışma, yumuşama) Türkiye, Orta Doğu ya da Rusya–Ukrayna'daki payının aynı ölçüyle sıçraması;
  `jeopolitik:yaptirim` dünya genelindeki yaptırım payının sıçramasıdır. Dünya geneli çatışma, tehdit ve yatışma GPR'de
  kalır. Bu da vekil ölçüdür (`GDELT_NOTE`): makine ile kodlanmış haber kayıtlarının yoğunluğu.

- Haber olay türleri (G-782; `siyaset:secim`, `afet:dogal`, `finans:temerrut`…): tablodaki `haber:<tür>` sütunu
  (`panel.build`'e verilen olay kütüphanesi satırları: 2005'ten bugüne Wikipedia "Güncel olaylar"; haber başlıkları
  G-1380'den beri girmez, olay günü tanımı geçmişte ve bugün aynı kalsın) sıfırdan büyükse o gün olaydır, `size` o günün olay sayısıdır. Geçmişi model sınıflamasından gelir
  (`NEWS_NOTE`). Verisi tablodan gelen türler (faiz, makro, piyasa, GPR/GDELT/UCDP/POLECAT vekilleri) haberden
  alınmaz: aynı türün iki geçmişi karışmasın. `yorum` grubu olay değildir, girmez.
- Vekilli türlerin haber geçmişi (G-881; Yağız 19.12): çatışma, tehdit, yumuşama ve yaptırımın (`NEWS_TWINS`) vekil
  türü olduğu gibi kalır; Wikipedia olayları ayrı türe yazılır (`jeopolitik:catisma_haber`…, başlıkta
  "(Wikipedia)"). İki geçmiş karışmaz, ikisi de seçilebilir.

Geleceğe bakmama: tablo zaten "o gün bilinen değer"dir; her olay kendi gününe kadarki satırlardan çıkar (testi var).
Bilinen sınırlar:
- Beklenti (konsensüs) verisi yok: "sürpriz" ölçülmez, sadece önceki değere göre yön.
- Aynı değerle gelen yeni yayın görünmez (ör. işsizlik iki ay üst üste aynıysa ikinci ay olay olmaz).
- Faiz dosyası bazı kararları yürürlük gününe yazar (karardan bir iş günü sonra). Bu yüzden "sabit" hükmü ertesi iş
  gününü bekler (tablonun son günündeki karar henüz sınıflanmaz) ve artırım/indirim olayı bir gün geç tarihlenebilir
  (erken değil); karar gününün kendisi `takvim:<kod>` satırındadır.
"""

from __future__ import annotations

import pandas as pd

from vela.causal import sharp, step
from vela.data import calendar, external, gdelt, polecat, ucdp

COLUMNS = ("date", "type", "group", "subject", "direction", "size", "title")
RATE_EVENTS = {"TRY": "tcmb_faiz", "USD": "fed_faiz", "EUR": "ecb_faiz",  # para → takvimdeki karar günü kodu
               "GBP": "boe_faiz", "JPY": "boj_faiz"}  # G-426
MACRO_PREFIXES = ("enflasyon", *external.MACRO_KINDS)
OTHER = "diger"  # haber sınıflamasında "listede karşılığı yok" (G-421); katalogda yer almaz
RATE_LABELS = {"faiz_artis": "artırım", "faiz_indirim": "indirim", "faiz_sabit": "sabit"}
# Geçmişi henüz olmayan türler (G-421): haber bunlara sınıflanabilir, ölçüm "geçmiş örnek yok" der.
COMPANY = {"bilanco_iyi": "Bilanço beklentiden iyi", "bilanco_kotu": "Bilanço beklentiden kötü",
           "temettu": "Temettü kararı", "sermaye_artirimi": "Sermaye artırımı", "geri_alim": "Pay geri alımı",
           "birlesme": "Birleşme ya da satın alma", "dava_ceza": "Dava ya da ceza",
           "yonetim": "Üst yönetim değişikliği", "sozlesme": "Büyük sözleşme ya da sipariş",
           "iflas": "İflas ya da konkordato", "halka_arz": "Halka arz"}  # son ikisi G-791
GEOPOLITICS = {"risk": "Jeopolitik risk sıçraması", "catisma": "Savaş ya da silahlı çatışma",
               "tehdit": "Savaş ya da çatışma tehdidi", "yaptirim": "Yaptırım ya da ambargo",
               "teror": "Terör saldırısı ya da suikast", "yumusama": "Jeopolitik gerilimin yatışması"}
# G-791 (Yağız 13.12, onayladığı liste: "seçimler, savaşlar, tutuklamalar, borsa üstünde etkili olanlar"): haber
# sınıflamasının olay türleri, grup → {kod: başlık}. Bölge türün parçası değildir (kayıtta ayrı `region` alanı).
# Geçmişleri henüz yok: haber kaydı biriktikçe ve geçmiş olay arşivleri bağlandıkça oluşur. Eski
# `jeopolitik:secim` ("seçim ya da hükümet değişikliği") ikiye ayrıldı; ticaret kısıtı yaptırımdan ayrıldı.
NEWS = {
    "siyaset": {"secim": "Seçim ve sonucu", "hukumet": "Hükümet değişikliği ya da istifa",
                "darbe": "Darbe ya da olağanüstü hal", "tutuklama": "Tutuklama ya da siyasi dava",
                "protesto": "Kitlesel protesto ya da grev", "diplomasi": "Zirve ya da lider görüşmesi"},
    "ticaret": {"tarife": "Gümrük vergisi ya da ticaret kısıtı", "anlasma": "Ticaret anlaşması"},
    "politika": {"butce": "Bütçe, vergi ya da ücret kararı", "duzenleme": "Sektör düzenlemesi ya da yasak",
                 "merkez_bankasi": "Faiz dışı merkez bankası adımı"},
    "finans": {"kredi_notu": "Kredi notu ya da görünüm değişikliği",
               "temerrut": "Ülke temerrüdü, borç yapılandırma ya da IMF programı",
               "banka": "Banka batması ya da kurtarma"},
    "enerji": {"arz": "Enerji arzı kesintisi ya da OPEC kararı"},
    # G-823 (Yağız 19.12): siber saldırı kazadan ayrı türdür (kayıtta kaza türünün dörtte biri siber saldırıydı).
    "afet": {"dogal": "Doğal afet", "kaza": "Büyük kaza ya da patlama", "siber": "Siber saldırı ya da veri sızıntısı",
             "salgin": "Salgın ya da karantina"},
    # G-823 (Yağız 19.12): gerçekleşmiş olay değil, tahmin, beklenti ya da yorum başlığı; konunun faiz, makro ya da karar
    # kodunu almaz (o kodlar olayın kendi gününü taşır).
    "yorum": {"beklenti": "Beklenti, tahmin ya da yorum"},
}
# G-818 (Yağız 18.12): nadir ve piyasayı çok etkileyen türler. Model bunlardan birini verirse o satır ikinci kez sorulur;
# iki cevap uyuşmazsa tür `UNSURE` yazılır: katalogda yer almaz (model veremez; güncel durum ve olay kütüphanesi satırı
# okumaz). Belirsiz olan sadece türdür: satırın bölgesi, önem işareti ve olay anahtarı ilk cevaptan kalır.
RARE = ("siyaset:darbe", "finans:temerrut", "finans:banka", "siyaset:hukumet")
UNSURE = "belirsiz"
# G-427: geçmişi jeopolitik risk endeksinden (GPR) gelen türler → tablodaki sütun. Diğerlerinin geçmişi yok.
GPR_COLUMNS = {"risk": "jeopolitik:gpr", "catisma": "jeopolitik:gpr_eylem", "tehdit": "jeopolitik:gpr_tehdit"}
GPR_NOTE = ("Geçmiş örnekler tek tek seçilmiş olaylar değil, jeopolitik risk endeksinin (GPR; Caldara ve Iacoviello, "
            "gazete haberlerinden) sıçradığı günlerdir: vekil ölçü.")
CALM = "yumusama"  # G-474: toplam GPR serisinin sert düşüşü
FADE_DAYS = 3  # sıçramadan sonraki bu kadar iş günündeki düşüş yatışma değil, sönmedir
CALM_NOTE = (GPR_NOTE + " Yatışma günü, endeksin sert düştüğü gündür (bir sıçramadan sonraki üç iş günü hariç). "
             "Gerçek bir ateşkes ya da barış haberini ayırt etmez; zayıf bir vekildir.")
# G-428: geçmişi GDELT olay kayıtlarından gelen türler → tablodaki sütun. Dünya geneli sadece yaptırım (çatışma, tehdit ve
# yatışma GPR'de); bölgeler her sınıfta.
GDELT_SCOPES = ("tr", "ortadogu", "rusya_ukrayna")
GDELT_COLUMNS = {"yaptirim": gdelt.panel_column("yaptirim", "dunya")}
GDELT_COLUMNS.update({f"{name}_{scope}": gdelt.panel_column(name, scope) for name in gdelt.CLASSES for scope in GDELT_SCOPES})
GEOPOLITICS.update({f"{name}_{scope}": f"{gdelt.CLASS_TITLES[name].capitalize()} – {gdelt.SCOPE_TITLES[scope]} (GDELT)"
                    for name in gdelt.CLASSES for scope in GDELT_SCOPES})
# G-747: iki ülke arasındaki ekonomik baskı, gevşeme ve işbirliği haberleri (ticaret gerilimi vekili).
GDELT_COLUMNS.update({f"ticaret_{name}_{pair}": gdelt.trade_column(name, pair)
                      for name, pair in gdelt.TRADE_SERIES})
GEOPOLITICS.update({f"ticaret_{name}_{pair}": f"{gdelt.TRADE_TITLES[name].capitalize()} – {gdelt.PAIR_TITLES[pair]} (GDELT)"
                    for name, pair in gdelt.TRADE_SERIES})
GDELT_NOTE = ("Geçmiş örnekler tek tek seçilmiş olaylar değil, GDELT olay kayıtlarında (dünya basınından makine ile "
              "çıkarılan) bu tür olayların payının sıçradığı günlerdir: vekil ölçü.")
# G-797: geçmişi UCDP çatışma kayıtlarından gelen türler → tablodaki sütun (günlük can kaybı; 1989'dan beri, insan
# eliyle kodlanmış ölümlü olaylar). Haber sınıflamasının türü değildir: haberde `jeopolitik:catisma` + bölge yazılır.
UCDP_COLUMNS = {f"can_kaybi_{scope}": ucdp.panel_column(scope) for scope in ucdp.PANEL_SCOPES}
GEOPOLITICS.update({f"can_kaybi_{scope}": f"Çatışmada can kaybı – {ucdp.SCOPE_TITLES[scope]} (UCDP)"
                    for scope in ucdp.PANEL_SCOPES})
UCDP_NOTE = ("Geçmiş örnekler tek tek seçilmiş olaylar değil, UCDP çatışma kayıtlarında (Uppsala Üniversitesi; ölümle "
             "sonuçlanan silahlı olaylar) o bölgedeki günlük can kaybının sıçradığı günlerdir. Sayılar sonradan derlenir; "
             "son aylar kayıtta yoktur.")
# G-801: geçmişi POLECAT olay kayıtlarından gelen türler → tablodaki sütun (binde pay; 2018 … 2024 ortası). GDELT'in aynı
# sınıf ve kapsamdaki türlerinden ayrı türlerdir: başka haber kaynağı ve başka kodlayıcıyla bağımsız ikinci ölçü.
POLECAT_COLUMNS = {f"polecat_{name}_{scope}": polecat.panel_column(name, scope) for name, scope in polecat.PANEL_SERIES}
GEOPOLITICS.update({f"polecat_{name}_{scope}":
                    f"{polecat.CLASS_TITLES[name].capitalize()} – {polecat.SCOPE_TITLES[scope]} (POLECAT)"
                    for name, scope in polecat.PANEL_SERIES})
# G-881: vekil ölçülü olup haberde de sınıflanan türler; haber geçmişleri `<kod>_haber` türünde ayrı durur
NEWS_TWINS = ("catisma", "tehdit", "yumusama", "yaptirim")
NEWS_TWIN_SUFFIX = "_haber"
GEOPOLITICS.update({f"{code}{NEWS_TWIN_SUFFIX}": f"{GEOPOLITICS[code]} (Wikipedia)" for code in NEWS_TWINS})
POLECAT_NOTE = ("Geçmiş örnekler tek tek seçilmiş olaylar değil, POLECAT olay kayıtlarında (İngilizce haber metinlerinden "
                "makine ile çıkarılan; GDELT'ten bağımsız ikinci ölçü) bu tür olayların payının sıçradığı günlerdir: vekil "
                "ölçü. Kayıt 2018'de başlar ve 2024 ortasında biter; sonraki günler bu türde yoktur.")
MARKET = {"BZ=F": "Brent petrol", "USDTRY=X": "USD/TRY", "^VIX": "VIX", "^GSPC": "S&P 500", "DX-Y.NYB": "Dolar endeksi",
          "^TNX": "ABD 10 yıllık tahvil getirisi", "GC=F": "Altın"}


def _rows(days, kind: str, group: str, subject: str, direction: str, sizes, title: str) -> list[dict]:
    return [{"date": day, "type": f"{kind}:{subject}", "group": group, "subject": subject, "direction": direction,
             "size": float(size), "title": title} for day, size in zip(days, sizes, strict=True)]


def _changes(panel: pd.DataFrame, column: str) -> pd.Series:
    """Değerin değiştiği günlerdeki fark; ilk bilinen değer olay değildir."""
    series = panel[column].ffill()
    diff = series.diff().where(series.shift(1).notna())
    return diff[diff.notna() & (diff != 0)]


def _rate_events(panel: pd.DataFrame, titles: dict[str, str]) -> list[dict]:
    rows = []
    for column in (c for c in panel.columns if c.startswith("faiz:")):
        currency = column.partition(":")[2]
        title = titles.get(column, column)
        diff = _changes(panel, column)
        for kind, direction, label, part in (("faiz_artis", "up", "artırım", diff[diff > 0]),
                                             ("faiz_indirim", "down", "indirim", diff[diff < 0])):
            rows += _rows(part.index, kind, "faiz", currency, direction, part, f"{title}: {label}")
        decision = f"olay:{RATE_EVENTS.get(currency, '')}"
        if decision in panel.columns:
            changed = pd.Series(panel.index.isin(diff.index), index=panel.index)
            later = changed.shift(-1)  # son günün ertesi günü bilinmez: karar henüz sınıflanmaz
            known = panel[column].notna()  # faiz dosyası başlamadan önceki karar günleri "sabit" sayılmaz
            hold = ((panel[decision].fillna(0) > 0.5) & known & ~changed & later.notna()
                    & ~later.fillna(True).astype(bool))
            days = panel.index[hold.to_numpy()]
            rows += _rows(days, "faiz_sabit", "faiz", currency, "flat", [0.0] * len(days), f"{title}: sabit")
    return rows


def _macro_events(panel: pd.DataFrame, titles: dict[str, str]) -> list[dict]:
    rows = []
    for column in panel.columns:
        prefix, _, subject = column.partition(":")
        if prefix not in MACRO_PREFIXES:
            continue
        diff = _changes(panel, column)
        title = titles.get(column, column)
        rows += _rows(diff[diff > 0].index, f"{prefix}_yukari", "makro", subject, "up", diff[diff > 0],
                      f"{title}: yükseldi")
        rows += _rows(diff[diff < 0].index, f"{prefix}_asagi", "makro", subject, "down", diff[diff < 0],
                      f"{title}: düştü")
    return rows


def _calendar_events(panel: pd.DataFrame) -> list[dict]:
    rows = []
    for column in (c for c in panel.columns if c.startswith("olay:")):
        code = column.partition(":")[2]
        known = calendar.EVENTS.get(code)
        days = panel.index[(panel[column].fillna(0) > 0.5).to_numpy()]
        rows += _rows(days, "takvim", "takvim", code, "", [0.0] * len(days), known.title if known else code)
    return rows


def _market_events(panel: pd.DataFrame) -> list[dict]:
    rows = []
    for symbol, name in MARKET.items():
        column = f"close:{symbol}"
        if column not in panel.columns:
            continue
        close = panel[column].dropna()
        ret = (close / close.shift(1) - 1).reindex(panel.index)
        for kind, direction, label in (("sert_yukselis", "up", "sert yükseliş"), ("sert_dusus", "down", "sert düşüş")):
            hit = step.event(panel, column, direction=direction, quantile=sharp.TAIL, window=sharp.WINDOW) > 0.5
            days = panel.index[hit.to_numpy()]
            rows += _rows(days, kind, "piyasa", symbol, direction, ret[days], f"{name}: {label}")
    return rows


def _geopolitical_events(panel: pd.DataFrame) -> list[dict]:
    """GPR serilerinin günlük sıçramaları (fark; kendi son bir yılının uç dilimi, eşik sadece geçmişten)."""
    rows = []
    for code, column in GPR_COLUMNS.items():
        if column not in panel.columns:
            continue
        series = panel[column].ffill()  # `step.event` ile aynı fark
        jump = series.diff().where(series.shift(1).notna())
        hit = step.event(panel, column, direction="up", quantile=sharp.TAIL, window=sharp.WINDOW) > 0.5
        days = panel.index[hit.to_numpy()]
        rows += _rows(days, "jeopolitik", "jeopolitik", code, "up", jump[days], GEOPOLITICS[code])
        if code == "risk":  # G-474: yatışma = sert düşüş, ama sıçramanın hemen ardından gelen sönme değil
            fading = hit.shift(1).rolling(FADE_DAYS, min_periods=1).max().fillna(0) > 0.5
            drop = (step.event(panel, column, direction="down", quantile=sharp.TAIL, window=sharp.WINDOW) > 0.5) & ~fading
            days = panel.index[drop.to_numpy()]
            rows += _rows(days, "jeopolitik", "jeopolitik", CALM, "down", jump[days], GEOPOLITICS[CALM])
    # G-428, G-797, G-801: aynı ölçü; GDELT payları, UCDP can kaybı ve POLECAT payları
    for code, column in {**GDELT_COLUMNS, **UCDP_COLUMNS, **POLECAT_COLUMNS}.items():
        if column not in panel.columns:
            continue
        series = panel[column].ffill()
        jump = series.diff().where(series.shift(1).notna())
        hit = step.event(panel, column, direction="up", quantile=sharp.TAIL, window=sharp.WINDOW) > 0.5
        if code in UCDP_COLUMNS:  # sakin dönemde birkaç can kayıplı gün de "son bir yılın ucu"dur: olay sayılmaz
            hit &= panel[column] >= ucdp.MIN_DEATHS
        days = panel.index[hit.to_numpy()]
        rows += _rows(days, "jeopolitik", "jeopolitik", code, "up", jump[days], GEOPOLITICS[code])
    return rows


NEWS_COLUMN = "haber:"  # G-782: `haber:<tür>` sütunu (iş günü başına olay sayısı)
NEWS_SKIP_GROUPS = ("faiz", "makro", "piyasa", "yorum")
NEWS_NOTE = ("Geçmiş örnekler model sınıflamasından gelir: 2005'ten bugüne Wikipedia 'Güncel olaylar' maddeleri. "
             "Kayıt haftada bir yenilenir, son günlerin olayları henüz sayılmaz. Gün, olayın günüdür; aynı konunun "
             "ardışık günleri tek olaydır. Tür doğruluğu ölçümde yaklaşık %92 (200 madde).")


def news_kinds() -> dict[str, dict]:
    """Haber olayının türü → kütüphanede yazılacağı türün katalog satırı (G-782): haber türleri, verisi tablodan gelen ya
    da vekil ölçülü türler ve `yorum` hariç. Vekilli türlerin (`NEWS_TWINS`) haber olayları ayrı `<kod>_haber` türüne
    yazılır (G-881): vekil türün geçmişiyle karışmaz."""
    proxies = {f"jeopolitik:{code}" for code in (*GPR_COLUMNS, CALM, *GDELT_COLUMNS, *UCDP_COLUMNS, *POLECAT_COLUMNS)}
    rows = {row["type"]: row for row in catalog()}
    kinds = {row["type"]: row for row in news_catalog()
             if row["group"] not in NEWS_SKIP_GROUPS and row["type"] not in proxies}
    kinds.update({f"jeopolitik:{code}": rows[f"jeopolitik:{code}{NEWS_TWIN_SUFFIX}"] for code in NEWS_TWINS})
    return kinds


def _news_events(panel: pd.DataFrame) -> list[dict]:
    columns = [c for c in panel.columns if c.startswith(NEWS_COLUMN)]
    if not columns:
        return []
    known, rows = news_kinds(), []
    for column in columns:
        kind = column[len(NEWS_COLUMN):]
        if kind not in known:
            continue
        values = panel[column]
        days = panel.index[(values > 0).to_numpy()]
        target = known[kind]["type"]
        group, subject = known[kind]["group"], target.partition(":")[2]
        rows += [{"date": day, "type": target, "group": group, "subject": subject, "direction": "", "size": float(size),
                  "title": known[kind]["title"]} for day, size in zip(days, values[days], strict=True)]
    return rows


def proxy_note(kind: str) -> str:
    """Türün geçmişi vekil bir ölçüden ya da model sınıflamasından (G-782) geliyorsa açıklaması (arayüz cevabın altında
    gösterir); değilse boş."""
    prefix, _, code = kind.partition(":")
    if kind in {row["type"] for row in news_kinds().values()}:
        return NEWS_NOTE
    if prefix != "jeopolitik":
        return ""
    if code in GDELT_COLUMNS:
        return GDELT_NOTE
    if code in UCDP_COLUMNS:
        return UCDP_NOTE
    if code in POLECAT_COLUMNS:
        return POLECAT_NOTE
    return CALM_NOTE if code == CALM else GPR_NOTE if code in GPR_COLUMNS else ""


def _panel_rate_titles() -> dict[str, str]:
    """Sadece tabloda duran faizlerin (BoE, BoJ; G-426) başlığı: para → "Politika faizi – <ülke>"."""
    return {c: f"Politika faizi – {country}" for c, country in external.PANEL_RATES.items()}


def library(panel: pd.DataFrame) -> pd.DataFrame:
    """Tablodaki bütün olaylar, tarih sırasıyla. Sütunlar `COLUMNS`; `size`: faiz/makroda puan farkı, piyasada getiri."""
    titles = {item["name"]: item["title"] for item in external.available()}
    titles.update({f"faiz:{c}": title for c, title in _panel_rate_titles().items()})
    rows = (_rate_events(panel, titles) + _macro_events(panel, titles) + _calendar_events(panel)
            + _market_events(panel) + _geopolitical_events(panel) + _news_events(panel))
    frame = pd.DataFrame(rows, columns=list(COLUMNS))
    return frame.sort_values(["date", "type"], kind="stable").reset_index(drop=True)


def catalog() -> list[dict]:
    """Bütün olay türleri: {type, group, title}. Haber sınıflaması (G-421) sadece bu kodları kullanabilir; kod ve başlık
    `library` ile aynıdır. Takvim satırları yok (karar ve açıklama günleri faiz/makro türlerinde)."""
    rows = []
    names = {item["name"]: item["title"] for item in external.available()}
    rates = {c: names[f"faiz:{c}"] for c in external.RATE_TITLES}
    rates.update(_panel_rate_titles())
    for currency, title in rates.items():
        rows += [{"type": f"{kind}:{currency}", "group": "faiz", "title": f"{title}: {label}"}
                 for kind, label in RATE_LABELS.items()]
    for name, title in names.items():
        prefix, _, subject = name.partition(":")
        if prefix in MACRO_PREFIXES:
            rows += [{"type": f"{prefix}_yukari:{subject}", "group": "makro", "title": f"{title}: yükseldi"},
                     {"type": f"{prefix}_asagi:{subject}", "group": "makro", "title": f"{title}: düştü"}]
    for symbol, name in MARKET.items():
        rows += [{"type": f"sert_yukselis:{symbol}", "group": "piyasa", "title": f"{name}: sert yükseliş"},
                 {"type": f"sert_dusus:{symbol}", "group": "piyasa", "title": f"{name}: sert düşüş"}]
    rows += [{"type": f"sirket:{code}", "group": "sirket", "title": title} for code, title in COMPANY.items()]
    rows += [{"type": f"jeopolitik:{code}", "group": "jeopolitik", "title": title} for code, title in GEOPOLITICS.items()]
    rows += [{"type": f"{group}:{code}", "group": group, "title": title}
             for group, kinds in NEWS.items() for code, title in kinds.items()]
    return rows


def news_catalog() -> list[dict]:
    """Haber başlığının sınıflanabileceği türler (G-791): katalog, sadece vekil ölçü olan türler hariç. Endeks
    sıçraması (`jeopolitik:risk`) bir haber türü değildir; GDELT'in bölgeli türleri (`jeopolitik:catisma_ortadogu`…)
    haberde bölgesiz karşılığıyla yazılır, bölge ayrı alandadır."""
    proxy = {"jeopolitik:risk", *(f"jeopolitik:{code}" for code in GDELT_COLUMNS if code not in ("yaptirim",)),
             *(f"jeopolitik:{code}" for code in (*UCDP_COLUMNS, *POLECAT_COLUMNS)),
             *(f"jeopolitik:{code}{NEWS_TWIN_SUFFIX}" for code in NEWS_TWINS)}  # G-881: haberde temel kodla yazılır
    return [row for row in catalog() if row["type"] not in proxy]


def _day(value) -> str:
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def summary(events: pd.DataFrame) -> list[dict]:
    """Tür başına geçmiş örnek sayısı: {type, group, title, n, first, last, enough}. `enough`: n ≥ `step.MIN_SAMPLE`
    (bundan az örnekli türde ölçüm "yetersiz" çıkar). Çok örnekliden aza sıralı."""
    rows = []
    for kind, part in events.groupby("type", sort=True):
        rows.append({"type": kind, "group": part["group"].iloc[0], "title": part["title"].iloc[0], "n": int(len(part)),
                     "first": _day(part["date"].min()), "last": _day(part["date"].max()),
                     "enough": bool(len(part) >= step.MIN_SAMPLE)})
    return sorted(rows, key=lambda row: (-row["n"], row["type"]))


def recent(events: pd.DataFrame, *, as_of, days: int = 30) -> list[dict]:
    """`as_of` gününe kadarki son `days` takvim gününün olayları, yeniden eskiye ("şu anki durum" için)."""
    end = pd.Timestamp(as_of)
    part = events[(events["date"] <= end) & (events["date"] > end - pd.Timedelta(days=days))]
    part = part.sort_values("date", ascending=False, kind="stable")
    return [{**row, "date": _day(row["date"])} for row in part.to_dict("records")]
