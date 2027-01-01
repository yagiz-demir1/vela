"""Kullanıcının kendi yazdığı strateji (G-828, Yağız 19.12): yapay zekâsız aday kaynağı.

`OwnCodeProposer` araştırma döngüsünün `Proposer` arayüzünü uygular: dil modeli çağırmaz, ağa çıkmaz, ücretsizdir;
verilen kodu bir kez önerir, sonra boş liste döner (oturum biter). Değerlendirme, deneme sayımı (kaynak "kendi"),
rapor, final ve çapraz test şablon adaylarıyla aynıdır (`vela.research.session`).
"""

from vela.strategies.sandbox import check_code
from vela.ui.saved_strategies import strategy_name

SOURCE = "kendi"


def checked_code(code: str) -> tuple[str, str]:
    """(kod, stratejinin adı): boş olmayan, denetimden (`check_code`) geçen, `@strateji(ad=...)` taşıyan kod;
    değilse ValueError."""
    code = code.strip()
    if not code:
        raise ValueError("Strateji kodu boş: kodu yaz ya da kayıtlı bir stratejiyi yükle.")
    check_code(code)
    return code + "\n", strategy_name(code)


def checked_ideas(codes: list[str]) -> list[str]:
    """G-1781: bağlı yapay zekânın bir aramada gönderdiği fikirler; aynı kod bir kez kalır. Bozuk olan kaçıncıysa ValueError'da yazar:
    hepsi yeniden gönderilir, eksik arama başlamaz."""
    ready = []
    for number, code in enumerate(codes, 1):
        try:
            ready.append(checked_code(code)[0])
        except ValueError as exc:
            raise ValueError(f"{number}. strateji: {exc}") from None
    if not ready:
        raise ValueError("Test edilecek strateji yok: en az bir strateji kodu gönder.")
    return list(dict.fromkeys(ready))


class OwnCodeProposer:
    """Verilen kodları bir kez öneren `Proposer` (dil modeli yok, maliyet 0)."""

    source = SOURCE
    model = "kendi stratejin"
    # Sadece kod hata verince görünür (başarıda bütçe = kod sayısı dolar: "1 aday değerlendirildi.")
    empty_message = "Kod çalışmadı: hata aday satırında."

    def __init__(self, codes: list[str]):
        self._codes = list(codes)

    def propose(self, request: str, history: list[dict], count: int) -> list[str]:
        used = {item.get("code") for item in history}
        return [code for code in self._codes if code not in used][:max(count, 0)]

    def cost_summary(self) -> dict:
        """G-808 ile aynı biçim: model isteği yok, maliyet 0."""
        return {"requests": 0, "usd": 0.0, "unknown": [], "models": {}}


class AiIdeasProposer(OwnCodeProposer):
    """Bağlı yapay zekânın yazdığı fikirler (G-1781). Denemeleri eski Gemini oturumlarıyla aynı kaynakta ("arastirma") sayılır."""

    source = "arastirma"
    model = "yapay zekân"
    empty_message = "Bazı fikirler çalışmadı: hatalar aday satırlarında."


class ExamProposer(OwnCodeProposer):
    """Strateji testinin (G-2020) ölçtüğü kodlar: stratejinin kendisi ve komşu ayarları."""

    source = "sinav"
    model = "strateji testi"
