"""Haber sınıflamasının olay türleri (G-791): haber ve Wikipedia kaydının modele verdiği sabit kod listesi.

Kod `<grup>:<konu>` biçimindedir (`faiz_artis:USD`, `jeopolitik:catisma`, `siyaset:secim`); bölge türün parçası değildir,
kayıtta ayrı `region` alanındadır. Faiz ve makro türleri programın dış serilerinden (`data.external`) çıkar. Kodlar ve
sırası kayıttaki satırların ve istemlerin sözleşmesidir: değişirse eski kayıtla yeni kayıt karışır
(`tests/test_causal_events.py`). `yorum` grubu gerçekleşmiş olay değildir.
"""

from __future__ import annotations

from vela.data import external

MACRO_PREFIXES = ("enflasyon", *external.MACRO_KINDS)
OTHER = "diger"  # haber sınıflamasında "listede karşılığı yok" (G-421); katalogda yer almaz
RATE_LABELS = {"faiz_artis": "artırım", "faiz_indirim": "indirim", "faiz_sabit": "sabit"}
COMPANY = {"bilanco_iyi": "Bilanço beklentiden iyi", "bilanco_kotu": "Bilanço beklentiden kötü",
           "temettu": "Temettü kararı", "sermaye_artirimi": "Sermaye artırımı", "geri_alim": "Pay geri alımı",
           "birlesme": "Birleşme ya da satın alma", "dava_ceza": "Dava ya da ceza",
           "yonetim": "Üst yönetim değişikliği", "sozlesme": "Büyük sözleşme ya da sipariş",
           "iflas": "İflas ya da konkordato", "halka_arz": "Halka arz"}  # son ikisi G-791
GEOPOLITICS = {"catisma": "Savaş ya da silahlı çatışma", "tehdit": "Savaş ya da çatışma tehdidi",
               "yaptirim": "Yaptırım ya da ambargo",
               "teror": "Terör saldırısı ya da suikast", "yumusama": "Jeopolitik gerilimin yatışması"}
# G-791 (Yağız 13.12, onayladığı liste: "seçimler, savaşlar, tutuklamalar, borsa üstünde etkili olanlar"): haber
# sınıflamasının olay türleri, grup → {kod: başlık}. Bölge türün parçası değildir (kayıtta ayrı `region` alanı).
# Eski `jeopolitik:secim` ("seçim ya da hükümet değişikliği") ikiye ayrıldı; ticaret kısıtı yaptırımdan ayrıldı.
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
    # G-823 (Yağız 19.12): gerçekleşmiş olay değil, tahmin, beklenti ya da yorum başlığı; konunun faiz, makro ya da karar
    # kodunu almaz (o kodlar olayın kendi gününü taşır).
    "yorum": {"beklenti": "Beklenti, tahmin ya da yorum"},
}
# G-818 (Yağız 18.12): nadir ve piyasayı çok etkileyen türler. Model bunlardan birini verirse o satır ikinci kez sorulur;
# iki cevap uyuşmazsa tür `UNSURE` yazılır: katalogda yer almaz (model veremez). Belirsiz olan sadece türdür: satırın
# bölgesi, önem işareti ve olay anahtarı ilk cevaptan kalır.
RARE = ("siyaset:darbe", "finans:temerrut", "finans:banka", "siyaset:hukumet")
UNSURE = "belirsiz"
MARKET = {"BZ=F": "Brent petrol", "USDTRY=X": "USD/TRY", "^VIX": "VIX", "^GSPC": "S&P 500", "DX-Y.NYB": "Dolar endeksi",
          "^TNX": "ABD 10 yıllık tahvil getirisi", "GC=F": "Altın"}


def news_catalog() -> list[dict]:
    """Haber başlığının sınıflanabileceği bütün türler: {type, group, title}."""
    rows = []
    names = {item["name"]: item["title"] for item in external.available()}
    rates = {c: names[f"faiz:{c}"] for c in external.RATE_TITLES}
    rates.update({c: f"Politika faizi – {country}" for c, country in external.PANEL_RATES.items()})  # G-426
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
