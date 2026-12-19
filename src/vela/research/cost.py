"""Model isteklerinin tahmini maliyeti (G-808, Yağız 18.12): fiyat tablosu tek yerde.

Kaynak: Google'ın Gemini API fiyat sayfası (`SOURCE`), Standart (ücretli) katman, metin girdisi; okunma tarihi
`SOURCE` satırında. Çıktı fiyatına düşünme belirteçleri de dahildir. Fiyat değişince sadece bu tablo güncellenir.
- Tabloda olmayan modelin maliyeti `None`'dur ("bilinmiyor"), sıfır sayılmaz.
- Ücretsiz anahtarla yapılan istek 0 sayılır (Yağız'ın kuralı); belirteçleri yine sayılır.
- gemini-3.1-pro-preview: 200 bin belirteçten kısa istemin fiyatı (araştırma istemleri bu sınırın çok altında).
- Katman (G-814, G-815): Flex ve Batch isteği Standart fiyatın yarısına faturalanır (`TIERS`, kaynağı yanında); adı
  tabloda olmayan katmanın maliyeti de `None`'dur.
"""

from datetime import UTC, date, datetime

SOURCE = "https://ai.google.dev/gemini-api/docs/pricing"  # okundu: 18.12.2026 (sayfanın 27.10.2026 tarihli kopyası)

# model → [(bu tarihe kadar geçerli (dahil) ya da None, girdi USD / 1M belirteç, çıktı+düşünme USD / 1M belirteç)]
PRICES: dict[str, list[tuple[date | None, float, float]]] = {
    "gemini-3.8-flash": [(date(2026, 12, 31), 0.75, 3.75), (None, 1.50, 7.50)],
    "gemini-3-flash-preview": [(None, 0.50, 3.00)],
    "gemini-3.1-pro-preview": [(None, 2.00, 12.00)],
    "gemini-3.5-flash-lite": [(None, 0.30, 2.50)],
}

# katman → Standart fiyatın çarpanı. Flex: gövdede `service_tier: "flex"`, hedef gecikme 1–15 dk, kapasite yoksa 503/429.
# Kaynak: https://ai.google.dev/gemini-api/docs/flex-inference (okundu: 19.12.2026; sayfanın 13.10.2026 tarihli kopyası).
# Batch (G-815): `batchGenerateContent` ile toplu iş, sonuç hedefi 24 saat. Kaynak: .../docs/batch-api (okundu: 19.12.2026).
TIERS: dict[str, float] = {"standart": 1.0, "flex": 0.5, "batch": 0.5}


def price(model: str, day: date | None = None) -> tuple[float, float] | None:
    """(girdi, çıktı) USD / 1M belirteç; tabloda yoksa None."""
    day = day or datetime.now(UTC).date()
    for until, input_usd, output_usd in PRICES.get(model, []):
        if until is None or day <= until:
            return input_usd, output_usd
    return None


def request_usd(model: str, paid: bool, input_tokens: int, output_tokens: int, day: date | None = None,
                tier: str = "standart") -> float | None:
    """Bir isteğin tahmini maliyeti. `output_tokens`: cevap + düşünme belirteçleri. `tier`: isteğin katmanı (`TIERS`)."""
    if not paid:
        return 0.0
    rates, factor = price(model, day), TIERS.get(tier)
    if rates is None or factor is None:
        return None
    return (input_tokens * rates[0] + output_tokens * rates[1]) * factor / 1_000_000
