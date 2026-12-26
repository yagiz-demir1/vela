"""Haber sınıflamasının olay türleri: kod listesi haber ve Wikipedia kaydının sözleşmesidir."""

import hashlib

from vela.causal import events

APPROVED = {"siyaset:secim", "siyaset:hukumet", "siyaset:darbe", "siyaset:tutuklama", "siyaset:protesto",
            "siyaset:diplomasi", "jeopolitik:teror", "ticaret:tarife", "ticaret:anlasma", "politika:butce",
            "politika:duzenleme", "politika:merkez_bankasi", "finans:kredi_notu", "finans:temerrut", "finans:banka",
            "enerji:arz", "afet:dogal", "afet:kaza", "afet:salgin", "sirket:iflas", "sirket:halka_arz"}


def test_news_catalog_is_the_contract_of_the_stored_records():
    """Kodlar ve sıraları istemlerde ve kayıtlı satırlarda durur (G-1604: eski motor silinirken liste değişmedi). Bilerek
    değiştirilirse kaydın istem sürümü (`PROMPT_VERSION`) de artmalı, sonra bu iz yenilenmeli."""
    text = "\n".join(f"{row['type']}|{row['group']}|{row['title']}" for row in events.news_catalog())
    assert len(events.news_catalog()) == 105
    assert hashlib.sha256(text.encode()).hexdigest()[:16] == "0410494747402d2d"


def test_news_catalog_has_the_approved_types_once_each_with_a_title():
    rows = {row["type"]: row for row in events.news_catalog()}
    assert len(rows) == len(events.news_catalog()) and len({row["title"] for row in rows.values()}) == len(rows)
    assert len(APPROVED) == 21 and APPROVED | {"jeopolitik:catisma", "jeopolitik:tehdit", "jeopolitik:yaptirim",
                                               "jeopolitik:yumusama", "jeopolitik:teror", "faiz_artis:TRY", "faiz_sabit:GBP",
                                               "enflasyon_yukari:tufe_tr", "sert_dusus:BZ=F", "sirket:temettu"} <= set(rows)
    assert all(rows[code]["group"] == code.partition(":")[0] and rows[code]["title"] for code in APPROVED)
    assert "jeopolitik:secim" not in rows  # seçim ile hükümet değişikliği ayrı türler oldu
    assert "ticaret" not in rows["jeopolitik:yaptirim"]["title"].lower()  # ticaret kısıtı artık `ticaret:tarife`
    assert events.OTHER not in rows and events.UNSURE not in rows and set(events.RARE) <= set(rows)


def test_catalog_has_the_cyber_attack_and_expectation_types():
    """G-823 (Yağız 19.12, kartla): siber saldırı kazadan ayrı türdür; tahmin, beklenti ve yorum ayrı türdür."""
    rows = {row["type"]: row for row in events.news_catalog()}
    assert (rows["afet:siber"]["group"], rows["afet:siber"]["title"]) == ("afet", "Siber saldırı ya da veri sızıntısı")
    assert (rows["yorum:beklenti"]["group"], rows["yorum:beklenti"]["title"]) == ("yorum", "Beklenti, tahmin ya da yorum")
    assert "siber" not in rows["afet:kaza"]["title"].lower()
