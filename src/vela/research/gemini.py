"""Gemini istemcisi (G-098): sunucudaki haber sınıflaması kullanır (`vela.causal`). Kullanıcının programı G-1781'den beri çağırmaz.

Günlük kota dolunca sıradaki modele, ücretsiz
modeller bitince ücretli anahtara geçilir (Yağız, 05.12). Ücretli kredi bitince `QuotaExhausted`. Hiçbir mesajda
anahtar yer almaz.
"""

import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from datetime import date

import vela.indicators.builtin  # noqa: F401  (göstergeler kayıt sistemine eklenir)
from vela.research import cost
from vela.data.fundamentals_pit import RATIOS
from vela.indicators import registry
from vela.indicators.external_series import SMOOTHED_SERIES

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODELS = ["gemini-3.8-flash", "gemini-3-flash-preview", "gemini-3.7-flash", "gemini-3.5-flash"]
DEFAULT_PAID_MODEL = "gemini-3.8-flash"
BILLING_WORDS = ("billing", "prepay", "credit")
# G-800: aylık harcama sınırı dolan proje her modelde ayrıntısız 429 döner ("... exceeded its monthly spending cap
# ... manage your project spend cap"); beklemekle geçmez.
CAP_WORDS = ("spending cap", "spend cap")
# 400 cevabında bunlar geçerse hata JSON modundandır (G-168); geçersiz anahtar gibi öteki 400'ler hemen hata verir.
JSON_WORDS = ("responsejsonschema", "responsemimetype", "response_json_schema", "response_mime_type",
              "response_schema", "responseschema", "response mime type", "response schema")
MAX_ATTEMPTS = 8
RETRY_WAIT = 5.0
REQUEST_TIMEOUT = 180
# Flex katmanı (G-814, Yağız 18.12; kaynak `cost.TIERS`'ın yanında): gövdede `service_tier: "flex"`, Standart fiyatın
# yarısı. Cevap dakikalar sürebilir (hedef 1-15 dk), kapasite yoksa istek 503 ya da 429 ile reddedilir ve sunucu
# Standart'a düşürmez. İstemci de düşürmez: kısa aralıklarla `FLEX_ATTEMPTS` kez dener, sonra `Unreachable` (çağıran işi
# bekletir). Süresinde gelmeyen cevap (istemci zaman aşımı ya da sunucunun 504'ü) yeniden sorulmaz.
FLEX = "flex"
FLEX_MODELS = ["gemini-3.8-flash", "gemini-3-flash-preview"]  # belgede Flex'i destekleyen ve fiyatı tabloda olan modeller
FLEX_TIMEOUT = 600  # sunucunun varsayılan bekleme süresi
FLEX_ATTEMPTS = 3
FLEX_WAIT = 10.0  # ilk yeniden denemeden önce; her denemede ikiye katlanır
FLEX_WORDS = ("service_tier", "service tier", "servicetier", "flex")  # katmanı reddeden 400 cevabı
SERVER_MARGIN = 5  # `X-Server-Timeout` istemcinin bekleme süresinden bu kadar kısa: sunucu önce vazgeçsin
BUDGET_MIN = 30  # süre bütçesinden bundan az kaldıysa yeni istek gönderilmez
LATE = "Flex cevabı {seconds} saniyede gelmedi; yeniden sorulmadı, iş bekliyor."


class QuotaExhausted(RuntimeError):
    """Kullanılabilir model ya da kredi kalmadı (araştırma durur)."""


class ModelError(RuntimeError):
    """Model cevap vermedi ya da cevap kullanılamaz."""


class Unreachable(ModelError):
    """Art arda denemelerde hiç cevap alınamadı (bağlantı, sunucu hatası, süren kota): sorun istekte değil, modele
    ulaşmakta. Haber taraması bunu "model yok" sayar ve başlıkları bekletir (G-800)."""


def indicator_guide() -> str:
    """Kayıtlı göstergelerin kısa tarifi: çağrı biçimi, varsayılanlar ve çıktılar."""
    lines = []
    for name in registry.names():
        # Finansal oranlar (G-285) araştırmada henüz indirilmiyor, yumuşatılmış seriler testte kullanılamaz (G-1030)
        if name in RATIOS or name in SMOOTHED_SERIES:
            continue
        definition = registry.get(name)
        params = ", ".join(f"{key}={spec.get('default')}" for key, spec in definition.param_specs.items())
        outputs = definition.outputs
        result = "seri" if len(outputs) == 1 else f"tablo; sütunlar: {', '.join(outputs)}"
        lines.append(f"- g.{name}({params}) → {result}" + (f"  ({definition.title})" if definition.title else ""))
    return "\n".join(lines)


def _classify_quota(body: str) -> tuple[bool, float]:
    """429 cevabı: (günlük mü, kaç saniye beklenmeli)."""
    daily, delay = False, 60.0
    try:
        details = json.loads(body)["error"].get("details", [])
    except (ValueError, KeyError, TypeError, AttributeError):
        return daily, delay
    for item in details:
        kind = item.get("@type", "")
        if kind.endswith("QuotaFailure"):
            daily = daily or any("PerDay" in v.get("quotaId", "") for v in item.get("violations", []))
        elif kind.endswith("RetryInfo"):
            match = re.match(r"([\d.]+)s", item.get("retryDelay", ""))
            if match:
                delay = float(match.group(1))
    return daily, delay


def request_body(prompt: str, schema: dict | None = None, *, output_tokens: int = 8192,
                 thinking: str | None = None) -> dict:
    """`generateContent` gövdesi: istem, çıktı sınırı, istenirse düşünme düzeyi ve JSON şeması. Eşzamanlı istek ve Batch
    işi (G-815, `research.batch`) aynı gövdeyi gönderir."""
    config: dict = {"maxOutputTokens": output_tokens}
    if thinking:
        config["thinkingConfig"] = {"thinkingLevel": thinking}
    if schema is not None:
        config.update({"responseMimeType": "application/json", "responseJsonSchema": schema})
    return {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": config}


def _text(data: dict) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        raise ModelError("Modelden cevap gelmedi.")
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(part.get("text", "") for part in parts if not part.get("thought"))


class GeminiProposer:
    """Gemini'ye istem gönderir (`ask`).

    keys: `load_keys()` sonucu. models: ücretsiz anahtarla denenecek modeller (sırayla). paid_model: ücretli
    anahtarla kullanılan model. opener ve sleep testlerde değiştirilir.

    tier (G-814): isteklerin katmanı (`FLEX`); verilmezse alan gönderilmez (Standart). budget: ilk istekten itibaren
    modele ayrılan saniye; her isteğin bekleme süresi kalanla sınırlanır, `BUDGET_MIN`'den az kalınca istek gönderilmez
    (`Unreachable`). `waited`: isteklerde ve yeniden deneme beklemelerinde geçen toplam saniye. clock testlerde
    değiştirilir.
    """

    def __init__(self, keys: dict, models: list[str] | None = None, paid_model: str | None = None,
                 opener=urllib.request.urlopen, sleep=time.sleep, *, paid_fallback: bool = True,
                 output_tokens: int | None = None, thinking: str | None = None,
                 tier: str | None = None, budget: float | None = None, clock=time.monotonic):
        if not keys.get("free"):
            raise QuotaExhausted("Gemini anahtarı yok (GEMINI_API_KEY).")
        self.last: dict = {}  # son cevabın bitiş nedeni ve belirteç sayıları (kesilmiş cevabı teşhis için)
        env_models = [m.strip() for m in os.environ.get("VELA_ARASTIRMA_MODELLERI", "").split(",") if m.strip()]
        default = FLEX_MODELS if tier == FLEX else DEFAULT_MODELS
        self._routes = [(model, keys["free"], False) for model in (models or env_models or default)]
        if keys.get("paid") and paid_fallback:  # G-155: döngüde varsayılan kapalı
            self._routes.append((paid_model or DEFAULT_PAID_MODEL, keys["paid"], True))
        self._route = 0
        self._no_json: set[str] = set()  # G-168: JSON şemasını reddeden modeller (düz istemle çalışır)
        # G-788: uzun cevaplı işler (başlık kaydı) çıktı sınırını ve düşünme düzeyini kendisi verir. Düşünme belirteçleri
        # `maxOutputTokens`'a sayılır; sınır dolunca cevap yarıda kesilir (bitiş nedeni MAX_TOKENS).
        self._output_tokens, self._thinking = output_tokens, thinking
        self._no_thinking: set[str] = set()  # düşünme düzeyini reddeden modeller (düzeysiz çalışır)
        self._opener = opener
        self._sleep = sleep
        self._tier, self._budget, self._clock = tier, budget, clock
        self._started: float | None = None  # ilk isteğin zamanı (süre bütçesi buradan sayılır)
        self.waited = 0.0
        self.usage = {"paid_requests": 0}
        # G-808: cevap gelen istekler, model (ve anahtar) bazında: {etiket: {"model", "paid", "requests", "input",
        # "output", "thoughts"}}. Maliyet `cost_summary`'de fiyat tablosundan (`vela.research.cost`).
        self.tokens: dict[str, dict] = {}

    @property
    def model(self) -> str:
        """Şu an kullanılan model; ücretli anahtarla ise "(ücretli)" eki."""
        model, _, paid = self._routes[min(self._route, len(self._routes) - 1)]
        return f"{model} (ücretli)" if paid else model

    def _next_route(self) -> None:
        self._route += 1
        if self._route >= len(self._routes):
            raise QuotaExhausted("Gemini'nin günlük ücretsiz kotası doldu ve ücretli anahtar yok; araştırma "
                                 "yarın devam edebilir.")

    def _skip_key(self, key: str) -> None:
        """Harcama sınırı (G-800) projenindir: aynı anahtarın kalan modelleri de denenmez, başka anahtar varsa ona geçilir."""
        while self._route < len(self._routes) and self._routes[self._route][1] == key:
            self._route += 1
        if self._route >= len(self._routes):
            raise QuotaExhausted("Gemini projesinin aylık harcama sınırı doldu; istek gönderilmiyor. Sınır Google AI "
                                 "Studio'nun Spend sayfasından (aistudio.google.com/spend) yönetilir.") from None

    def _payload(self, prompt: str, schema: dict | None, model: str) -> bytes:
        # Gemini 3 için önerilen sıcaklık varsayılan 1,0'dır (G-168): `temperature` gönderilmez.
        # Düşünme de bu sınıra sayılır (G-153, G-788).
        body = request_body(prompt, None if model in self._no_json else schema,
                            output_tokens=self._output_tokens or 8192,
                            thinking=None if model in self._no_thinking else self._thinking)
        if self._tier:  # G-814: verilmezse alan gönderilmez (Standart)
            body["service_tier"] = self._tier
        return json.dumps(body).encode("utf-8")

    def _left(self) -> float:
        """Süre bütçesinden kalan saniye (bütçe yoksa sonsuz)."""
        return math.inf if self._budget is None else self._budget - (self._clock() - self._started)

    def _timeout(self) -> float:
        """İsteğin bekleme süresi: Flex'te `FLEX_TIMEOUT`, yoksa `REQUEST_TIMEOUT`; süre bütçesinden kalanı aşmaz."""
        left = self._left()
        if left < BUDGET_MIN:
            raise Unreachable("Bu çalışmada modele ayrılan süre doldu; kalan istekler sonraki çalışmaya kaldı.")
        return min(FLEX_TIMEOUT if self._tier == FLEX else REQUEST_TIMEOUT, left)

    def _shed(self, tries: int, reason: str) -> None:
        """Flex isteği kabul edilmedi ya da ulaşmadı: `tries`'ıncı denemeden sonra bekler; denemeler ya da süre bittiyse
        `Unreachable`. Tam fiyatlı (katmansız) istek hiç gönderilmez."""
        wait = FLEX_WAIT * 2 ** (tries - 1)
        if tries >= FLEX_ATTEMPTS or self._left() < wait + BUDGET_MIN:
            raise Unreachable(f"Flex katmanı isteği kabul etmedi ({reason}); tam fiyata düşülmedi, iş bekliyor.") from None
        self._sleep(wait)

    def _generate(self, prompt: str, schema: dict | None = None) -> str:
        self.last = {}
        flex, shed = self._tier == FLEX, 0
        if self._started is None:
            self._started = self._clock()
        for _ in range(MAX_ATTEMPTS):
            if self._route >= len(self._routes):
                raise QuotaExhausted("Kullanılabilir Gemini modeli kalmadı.")
            model, key, paid = self._routes[self._route]
            payload = self._payload(prompt, schema, model)
            timeout = self._timeout()
            headers = {"Content-Type": "application/json", "x-goog-api-key": key}
            if flex:
                headers["X-Server-Timeout"] = str(int(timeout) - SERVER_MARGIN)
            request = urllib.request.Request(API_URL.format(model=model), data=payload, headers=headers)
            label = f"{model} (ücretli)" if paid else model
            self.usage[label] = self.usage.get(label, 0) + 1
            if paid:
                self.usage["paid_requests"] += 1
            begun = self._clock()
            try:
                with self._opener(request, timeout=timeout) as response:
                    data = json.load(response)
                candidate = (data.get("candidates") or [{}])[0] or {}
                counts = data.get("usageMetadata") or {}
                self.last = {"finish": candidate.get("finishReason", ""), "tokens": counts.get("candidatesTokenCount"),
                             "thoughts": counts.get("thoughtsTokenCount")}
                self._count_tokens(label, model, paid, counts)
                return _text(data)
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", "replace")
                if error.code == 429 and any(word in detail.lower() for word in CAP_WORDS):
                    self._skip_key(key)
                    continue
                if error.code == 429:
                    daily, delay = _classify_quota(detail)
                    if daily:
                        self._next_route()
                    elif flex:  # Flex'te 429 "kapasite yok" da demektir: uzun beklenmez
                        shed += 1
                        self._shed(shed, "HTTP 429")
                    else:
                        self._sleep(min(delay + 2, 120))
                    continue
                if error.code == 404:
                    self._next_route()
                    continue
                if error.code == 400 and flex and any(word in detail.lower() for word in FLEX_WORDS):
                    self._route += 1  # model Flex'i desteklemiyor: sıradaki model, yine Flex ile
                    if self._route >= len(self._routes):
                        raise Unreachable(f"Flex katmanını kabul eden model kalmadı ({model}); tam fiyata düşülmedi, iş "
                                          "bekliyor.") from None
                    continue
                if error.code in (400, 402, 403) and any(word in detail.lower() for word in BILLING_WORDS):
                    raise QuotaExhausted("Ücretli Gemini kredisi bitti; araştırma durdu.") from None
                # Model bu düşünme düzeyini kabul etmedi: düzeysiz tekrar. JSON şemasından önce bakılır: hata metni
                # ikisini birlikte anabilir, şema boşuna kapanmasın.
                if (error.code == 400 and self._thinking and model not in self._no_thinking
                        and "thinking" in detail.lower()):
                    self._no_thinking.add(model)
                    continue
                if (error.code == 400 and schema is not None and model not in self._no_json
                        and any(word in detail.lower() for word in JSON_WORDS)):
                    self._no_json.add(model)  # model ya da API JSON şemasını kabul etmedi: düz istemle tekrar
                    continue
                if error.code == 504 and flex:  # sunucu `X-Server-Timeout` içinde cevap üretemedi
                    raise Unreachable(LATE.format(seconds=round(timeout))) from None
                if error.code >= 500 and flex:
                    shed += 1
                    self._shed(shed, f"HTTP {error.code}")
                    continue
                if error.code >= 500:
                    self._sleep(RETRY_WAIT)
                    continue
                raise ModelError(f"Gemini hatası (HTTP {error.code}, {model}): {detail[:300]}") from None
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                if flex and isinstance(getattr(error, "reason", error), TimeoutError):
                    raise Unreachable(LATE.format(seconds=round(timeout))) from None
                if flex:
                    shed += 1
                    self._shed(shed, type(error).__name__)
                    continue
                self._sleep(RETRY_WAIT)
                continue
            finally:
                self.waited += self._clock() - begun
        raise Unreachable("Gemini birkaç denemede cevap vermedi; bağlantıyı kontrol et.")

    def _count_tokens(self, label: str, model: str, paid: bool, counts: dict) -> None:
        row = self.tokens.setdefault(label, {"model": model, "paid": paid, "requests": 0, "input": 0, "output": 0,
                                             "thoughts": 0, **({"tier": self._tier} if self._tier else {})})
        row["requests"] += 1
        row["input"] += int(counts.get("promptTokenCount") or 0)
        row["output"] += int(counts.get("candidatesTokenCount") or 0)
        row["thoughts"] += int(counts.get("thoughtsTokenCount") or 0)

    def cost_summary(self, day: date | None = None) -> dict:
        """G-808: {"requests": cevap gelen istek sayısı, "usd": tahmini toplam (tabloda olmayan ücretli model varsa
        None), "unknown": fiyatı bilinmeyen modeller, "models": {etiket: belirteçler + "usd"}}. Düşünme belirteçleri
        çıktı fiyatından ödenir."""
        models, total, unknown = {}, 0.0, []
        for label, row in self.tokens.items():
            usd = cost.request_usd(row["model"], row["paid"], row["input"], row["output"] + row["thoughts"], day,
                                   row.get("tier") or "standart")
            models[label] = {**row, "usd": usd}
            if usd is None:
                unknown.append(row["model"])
            else:
                total += usd
        return {"requests": sum(row["requests"] for row in self.tokens.values()),
                "usd": None if unknown else total, "unknown": sorted(set(unknown)), "models": models}

    def ask(self, prompt: str, schema: dict | None = None) -> str:
        """İstemi gönderir, cevap metnini döndürür (haber sınıflaması); kota ve yeniden deneme aynı.

        `schema` verilirse cevap JSON modunda o şemaya göre istenir (G-168); model reddederse düz istem."""
        return self._generate(prompt, schema)
