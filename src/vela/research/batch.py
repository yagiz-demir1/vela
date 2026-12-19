"""Gemini Batch API istemcisi (G-815, Yağız 18.12): istekler toplu gönderilir, sonuç sonra toplanır; Standart fiyatın yarısı.

Kaynak: https://ai.google.dev/gemini-api/docs/batch-api (okundu: 19.12.2026).
- Gönderme: `POST …/v1beta/models/{model}:batchGenerateContent`, gövde `batch.input_config.requests.requests[]`
  (`{"request": generateContent gövdesi, "metadata": {"key": …}}`). Satır içi gönderim toplam 20 MB'tan küçük olmalı
  (`MAX_BYTES`). Cevaptaki `name` (`batches/<kimlik>`) işin adıdır.
- Durum: `GET …/v1beta/{name}`. Belge iki biçim gösteriyor, ikisi de okunur: `state` + `dest.inlinedResponses` /
  `dest.fileName`, ya da `metadata.state` + `response.inlinedResponses` / `response.responsesFile`.
- Biten iş durumları `FINISHED`; canlı cevap başka önek taşırsa (`…_STATE_SUCCEEDED`) ya da sadece `done` derse de iş
  bitmiş sayılır (belge örnekleri canlı cevapla sınanamadı: anahtar yokken yazıldı). Süresi dolan işin (48 saatten uzun bekleyen ya da süren) sonucu olmaz: çağıran bu
  yüzden işi küçük parçalara böler. Hedef süre 24 saat; sonuçlar 6 hafta saklanır.
- Her cevap ya `response` (belirteç sayılarıyla) ya da `error` taşır.

İstemci durum tutmaz ve beklemez: işin adını saklamak ve sonra sormak çağıranın işidir. Reddedilen gönderim yeniden
denenmez (`QuotaExhausted`: harcama sınırı ya da sıradaki belirteç sınırı; `ModelError`: bozuk istek).
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Iterable

from vela.research import gemini
from vela.research.gemini import ModelError, QuotaExhausted, Unreachable

TIER = "batch"  # harcama defterindeki katman adı (`cost.TIERS`)
SEND_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:batchGenerateContent"
JOB_URL = "https://generativelanguage.googleapis.com/v1beta/{name}"
FILE_URL = "https://generativelanguage.googleapis.com/download/v1beta/{name}:download?alt=media"
JOB_NAME = re.compile(r"batches/[A-Za-z0-9_-]+")
FILE_NAME = re.compile(r"files/[A-Za-z0-9_-]+")
FINISHED = ("JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED")
STATE_MARK = "_STATE_"
MISSING = "JOB_STATE_MISSING"  # bizim adımız: iş artık yok (404); bitmiş ve sonuçsuz sayılır
MAX_BYTES = 19_000_000
TIMEOUT = 120


class BadName(ValueError):
    """İş adı `JOB_NAME` biçiminde değil (durum dosyası bozulmuş): bu ad hiçbir zaman okunamaz. Çağıran işi ölü sayar
    ve satırlarını yeniden gönderir; geçici okuma hatalarından (bozuk cevap gövdesi de `ValueError`'dır) böyle ayrılır."""


def _answer(entry: dict) -> dict:
    """Bir isteğin sonucu: `{"text", "finish", "counts"}` ya da `{"error"}` (metni olmayan cevap ücretlendiyse
    `counts` onda da vardır: deftere girer)."""
    data = entry.get("response")
    if entry.get("error") or not isinstance(data, dict):
        return {"error": json.dumps(entry.get("error") or "cevap yok", ensure_ascii=False)[:300]}
    try:
        text = gemini._text(data)
    except ModelError as error:
        return {"error": str(error), "counts": data.get("usageMetadata") or {}}
    candidate = (data.get("candidates") or [{}])[0] or {}
    return {"text": text, "finish": candidate.get("finishReason", ""), "counts": data.get("usageMetadata") or {}}


def tokens(model: str, answers: Iterable[dict]) -> dict[str, dict]:
    """Cevap gelen isteklerin belirteçleri, `GeminiProposer.tokens` biçiminde (harcama defteri için; katman `TIER`)."""
    row = {"model": model, "paid": True, "requests": 0, "input": 0, "output": 0, "thoughts": 0, "tier": TIER}
    for answer in answers:
        counts = answer.get("counts")
        if counts is None:
            continue
        row["requests"] += 1
        row["input"] += int(counts.get("promptTokenCount") or 0)
        row["output"] += int(counts.get("candidatesTokenCount") or 0)
        row["thoughts"] += int(counts.get("thoughtsTokenCount") or 0)
    return {model: row} if row["requests"] else {}


class Client:
    """Bir anahtar ve bir modelle Batch işleri. `output_tokens`, `thinking`: her isteğin gövdesine girer (eşzamanlı
    istekle aynı gövde: `gemini.request_body`). opener testlerde değiştirilir."""

    def __init__(self, key: str, model: str, opener=urllib.request.urlopen, *, output_tokens: int = 8192,
                 thinking: str | None = None):
        self._key, self.model, self._opener = key, model, opener
        self._output_tokens, self._thinking = output_tokens, thinking

    def _open(self, url: str, payload: bytes | None = None) -> bytes:
        request = urllib.request.Request(url, data=payload,
                                         headers={"Content-Type": "application/json", "x-goog-api-key": self._key})
        try:
            with self._opener(request, timeout=TIMEOUT) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")
            if error.code == 429 and any(word in detail.lower() for word in gemini.CAP_WORDS):
                raise QuotaExhausted("Gemini projesinin aylık harcama sınırı doldu; batch işi gönderilmedi.") from None
            if error.code == 429:
                raise QuotaExhausted("Batch işi kabul edilmedi: sıra dolu (sıradaki belirteç ya da iş sınırı); önceki "
                                     f"işler bitince yeniden denenir. {detail[:200]}") from None
            if error.code == 404:
                raise LookupError(detail[:200]) from None
            raise ModelError(f"Gemini batch hatası (HTTP {error.code}, {self.model}): {detail[:300]}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise Unreachable(f"Gemini batch isteği ulaşmadı ({type(error).__name__}).") from None

    def send(self, requests: list[tuple[str, str, dict | None]], title: str) -> str:
        """`(anahtar, istem, şema)` isteklerini tek iş olarak gönderir; işin adını döndürür. Satır içi sınıra sığmayan
        gönderim hiç yollanmaz (ValueError): çağıran işi küçültür."""
        rows = [{"request": gemini.request_body(prompt, schema, output_tokens=self._output_tokens,
                                                thinking=self._thinking), "metadata": {"key": key}}
                for key, prompt, schema in requests]
        payload = json.dumps({"batch": {"display_name": title, "input_config": {"requests": {"requests": rows}}}}
                             ).encode("utf-8")
        if len(payload) > MAX_BYTES:
            raise ValueError(f"batch işi satır içi sınıra sığmıyor ({len(payload)} bayt > {MAX_BYTES})")
        name = str(json.loads(self._open(SEND_URL.format(model=self.model), payload)).get("name") or "")
        if not JOB_NAME.fullmatch(name):
            raise ModelError(f"Gemini batch cevabında iş adı yok: {name[:80]!r}")
        return name

    def look(self, name: str, keys: list[str]) -> dict:
        """İşin durumu: `{"state", "done", "answers": {anahtar: _answer}, "error"}`. `keys`: gönderilen anahtarlar,
        gönderildiği sırayla (anahtar taşımayan cevap sırasıyla eşlenir). Bitmemiş işin cevabı boştur."""
        if not JOB_NAME.fullmatch(name or ""):
            raise BadName(f"geçersiz batch iş adı: {str(name)[:80]!r}")
        try:
            data = json.loads(self._open(JOB_URL.format(name=name)))
        except LookupError as error:
            return {"state": MISSING, "done": True, "answers": {}, "error": f"iş bulunamadı: {error}"}
        state = str(data.get("state") or (data.get("metadata") or {}).get("state") or "")
        if STATE_MARK in state:  # öneki ne olursa olsun (belge JOB_STATE_ yazıyor) sonuna bakılır
            state = "JOB" + STATE_MARK + state.rsplit(STATE_MARK, 1)[1]
        found = {"state": state, "done": state in FINISHED or data.get("done") is True, "answers": {}, "error": ""}
        if data.get("error"):
            found["error"] = json.dumps(data["error"], ensure_ascii=False)[:300]
        if not found["done"]:
            return found
        holder = data.get("dest") or data.get("response") or {}
        inline = holder.get("inlinedResponses")
        if isinstance(inline, dict):
            inline = inline.get("inlinedResponses")
        file = holder.get("fileName") or holder.get("responsesFile")
        if not inline and isinstance(file, str) and FILE_NAME.fullmatch(file):
            try:
                lines = self._open(FILE_URL.format(name=file)).decode("utf-8", "replace").splitlines()
            except LookupError as error:  # sonuç dosyası artık yok: iş sonuçsuz bitmiş sayılır, günleri yeniden gönderilir
                return {**found, "state": MISSING, "error": f"sonuç dosyası bulunamadı: {error}"}
            inline = [json.loads(line) for line in lines if line.strip()]
        if not inline and state == FINISHED[0]:
            # Başarıyla biten işin cevabı vardır; bulunamıyorsa biçim beklenenden farklıdır. Boş sonuç gibi dönülürse
            # çağıran işi listeden çıkarır ve parası ödenmiş cevaplar kaybolur: iş okunamadı sayılır, listede kalır.
            raise ModelError(f"Gemini batch işi bitti ama cevap yeri okunamadı (alanlar: {sorted(holder)[:8]}).")
        for position, entry in enumerate(inline or []):
            if not isinstance(entry, dict):
                continue
            key = (entry.get("metadata") or {}).get("key") or entry.get("key")
            if key is None and position < len(keys):
                key = keys[position]
            if key in keys:
                found["answers"][key] = _answer(entry)
        return found
