"""Yapay zekâsız aday kaynağı (G-809, Yağız 18.12): hazır şablonların parametre varyasyonları.

`TemplateProposer` araştırma döngüsünün `Proposer` arayüzünü uygular ama dil modeli çağırmaz, ağa çıkmaz, ücretsizdir.
Adaylar `vela.strategies.templates`'teki hazır şablonlardan `render_code` ile üretilir; değerlendirme, deneme sayımı
(kaynak "sablon") ve final kuralı Gemini adaylarıyla aynıdır (`vela.research.session`).

- Her parametre için en çok 3 değer: alt sınırla varsayılanın ortası, varsayılan, varsayılanla üst sınırın ortası.
  Sınırların kendisi alınmaz: 2 günlük ortalama ya da 1/99 RSI eşiği gibi uç değerler anlamsız strateji verir, her biri
  yine deneme sayılır ve şans düzeltmesini boşuna sertleştirir.
- Şablonun sıra kuralını bozan kombinasyon (kısa ortalama ≥ uzun ortalama vb.) üretilmez; aynı kod iki kez önerilmez,
  geçmişte (`history`) olan kod yeniden önerilmez. Aynı evrende, aynı maliyet ve varsayımlarla önceki şablon oturumlarında denenen kodlar da
  atlanır (`tried`): yeniden denemek yeni bilgi vermez, sadece deneme sayısını artırıp şans düzeltmesini sertleştirir. Liste
  bitince boş liste döner (oturum biter).
- Sıra: şablonlar arasında dönüşümlü; her şablonda önce varsayılan, sonra varsayılandan az parametresi ayrılanlar.
  Böylece küçük bütçe de bütün şablonlara yayılır.
- İstek metni kullanılmaz. Bilinen sınır: yeni fikir üretmez, bilinen stratejilerin varyasyonlarını üretir.
"""

from itertools import product

from vela.strategies.templates import TEMPLATES, render_code

SOURCE = "sablon"


def _rounded(value: float, like) -> int | float:
    return int(round(value)) if isinstance(like, int) else round(float(value), 4)


def param_values(spec: dict) -> list:
    """Parametrenin denenecek değerleri (küçükten büyüğe, tekrarsız, sınırların içinde)."""
    default, low, high = spec["default"], spec["min"], spec["max"]
    values = [_rounded((low + default) / 2, default), default, _rounded((default + high) / 2, default)]
    return sorted({v for v in values if low <= v <= high})


def _variants(template: dict) -> list[str]:
    """Şablonun geçerli kodları: önce varsayılan, sonra varsayılandan az ayrılanlar."""
    keys = [spec["key"] for spec in template["params"]]
    defaults = {spec["key"]: spec["default"] for spec in template["params"]}
    combos = [dict(zip(keys, values)) for values in product(*(param_values(spec) for spec in template["params"]))]
    combos.sort(key=lambda combo: sum(combo[k] != defaults[k] for k in keys))  # sıralama kararlı: değer sırası kalır
    codes = []
    for combo in combos:
        if any(combo[small] >= combo[big] for small, big, _ in template["order"]):
            continue
        codes.append(render_code(template["key"], combo))
    return codes


def all_candidates() -> list[str]:
    """Bütün adaylar, şablonlar arasında dönüşümlü sırayla (tekrarsız)."""
    lists = [_variants(template) for template in TEMPLATES]
    ordered, seen = [], set()
    for i in range(max(len(codes) for codes in lists)):
        for codes in lists:
            if i < len(codes) and codes[i] not in seen:
                seen.add(codes[i])
                ordered.append(codes[i])
    return ordered


class TemplateProposer:
    """Dil modeli çağırmayan `Proposer`: sıradaki `count` şablon varyasyonunu verir."""

    source = SOURCE
    model = "kalıplarla backtest"

    empty_message = "Bu evrende denenmemiş şablon varyasyonu kalmadı."

    def __init__(self, tried: set[str] | None = None):
        tried = tried or set()
        self._candidates = [code for code in all_candidates() if code not in tried]

    def propose(self, request: str, history: list[dict], count: int) -> list[str]:
        used = {item.get("code") for item in history}
        return [code for code in self._candidates if code not in used][:max(count, 0)]

    def cost_summary(self) -> dict:
        """G-808 ile aynı biçim: model isteği yok, maliyet 0."""
        return {"requests": 0, "usd": 0.0, "unknown": [], "models": {}}
