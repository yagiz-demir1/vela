"""Eşitleme motoru (G-980): yerel kayıtlarla (`records`) buluttaki tabloyu (`bulut/001_kayitlar.sql`) eşit tutar.

Bir tur (`Engine.sync`): önce buluttaki yeni kayıtlar alınır, sonra buradaki değişiklikler gönderilir. Kesinti (internet,
program kapanması) her noktada zararsızdır: yarım kalan iş sonraki turda yeniden bulunur.

Bilgisayardaki veri bir hesaba bağlanmadan (`Engine.link`) hiçbir şey alınmaz ve gönderilmez. Bağlarken iki yol var:
- "birlestir": ikisi birleşir; aynı kayıt iki yerde de varsa hesaptaki kalır, buradaki çakışma kaydına yazılır.
- "hesaptaki": buradaki kayıtların yerine hesaptakiler gelir (önce yedek alınır).
`Engine.choice_needed` hangi durumda kullanıcıya sorulacağını söyler.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urlencode

from vela.sync import records
from vela.sync.account import Account, AccountError, CloudUnreachable
from vela.sync.records import Change, RemoteRecord

TABLE = "/rest/v1/kayitlar?"
WRITE = "/rest/v1/rpc/kayitlari_yaz"
PAGE = 200  # bir istekte alınan kayıt
BATCH_RECORDS, BATCH_BYTES = 200, 1_000_000  # bir istekte gönderilen
ROUNDS = 4  # göndermeye çalışırken bulut değişirse yeniden alınıp gönderilir
OWNED = ("liste", "cizim", "alarm", "gosterge", "strateji", "sepet", "alim")  # kullanıcının kendi emeği; ayarlar her kurulumda kendiliğinden oluşur, tek başına sayılmaz


@dataclass
class Result:
    alinan: list[tuple[str, str]] = field(default_factory=list)  # buluttan gelip dosyaya yazılanlar
    gonderilen: int = 0
    cakisan: list[tuple[str, str]] = field(default_factory=list)
    reddedilen: list[tuple[str, str, str]] = field(default_factory=list)  # (tür, anahtar, neden)


class Engine:
    def __init__(self, account: Account):
        self.account = account
        self._lock = threading.Lock()  # aynı anda tek tur
        self._retried = False  # bekletilen kayıtlar program açılınca bir kez denenir: yeni sürüm onları tanıyor olabilir
        self._refused: dict[tuple[str, str], tuple[str, str]] = {}  # reddedilen kayıt → (metni, nedeni)

    def linked(self) -> bool:
        user = self.account.user()
        return user is not None and records.linked_user() == user

    def choice_needed(self) -> dict | None:
        """Bağlamadan önce sorulacaklar; soru gerekmiyorsa None ("birlestir" güvenlidir).

        Dönen: `buradaki` ve `hesaptaki` tür başına kayıt sayıları, `baska_hesap`: buradaki veri başka hesaba bağlıydı.
        """
        user = self._user()
        here, there = records.local_counts(), {}
        for row in self._pull_rows(user, 0, "tur,surum", "&silindi=is.false"):
            there[row["tur"]] = there.get(row["tur"], 0) + 1
        other = records.linked_user() not in (None, user)
        mine = any(here.get(kind) for kind in OWNED)
        if (other and (any(here.values()) or there)) or (mine and any(there.get(kind) for kind in OWNED)):
            return {"buradaki": here, "hesaptaki": there, "baska_hesap": other}
        return None

    def link(self, mode: str, backup: Callable[[], object], user: str | None = None, result: Result | None = None) -> Result:
        """Bu bilgisayardaki veriyi girişli hesaba bağlar ve ilk turu yapar. Yedek alınamazsa hiçbir şey değişmez.

        `user`: seçimin yapıldığı hesap; bu arada başkası giriş yaptıysa `AccountError`. `result`: bkz. `sync`."""
        result = result or Result()
        if mode not in ("birlestir", "hesaptaki"):
            raise AccountError(f"Bilinmeyen seçenek: {mode!r}")
        if user is not None and user != self._user():
            raise AccountError("Hesap değişti.")
        user = user or self._user()
        with self._lock:
            self._pull_rows(user, 0, "surum", limit=1)  # ulaşılamıyorsa dosyalara dokunmadan dur
            backup()
            if mode == "hesaptaki":
                result.alinan += records.clear_local()
            records.link(user)
            self._refused.clear()
            return self._sync(user, result)

    def sync(self, result: Result | None = None) -> Result:
        """Bir tur. Bağlı değilse `AccountError`; sunucuya ulaşılamazsa `CloudUnreachable`.

        `result` verilirse yerinde doldurulur: tur yarıda kalsa da o ana kadar dosyaya yazılanlar bilinir."""
        user = self._user()
        with self._lock:
            if records.linked_user() != user:
                raise AccountError("Bu bilgisayardaki veri henüz bu hesaba bağlanmadı.")
            return self._sync(user, result or Result())

    def decide(self, kind: str, key: str, version: int, accept: bool, result: Result) -> Result:
        """Gelen kodla ilgili kararı uygular ve bir tur yapar (`records.decide`)."""
        user = self._user()
        with self._lock:
            if records.linked_user() != user:
                raise AccountError("Bu bilgisayardaki veri henüz bu hesaba bağlanmadı.")
            result.alinan += records.decide(kind, key, version, accept)
            return self._sync(user, result)

    def _user(self) -> str:
        user = self.account.user()
        if user is None:
            raise AccountError("Önce giriş yap.")
        return user

    def _sync(self, user: str, result: Result) -> Result:
        if not self._retried:
            self._apply([], result)
            self._retried = True
        for _ in range(ROUNDS):
            self._pull_new(user, result)
            if records.pending_changes().lost:  # dosyası kaybolan kayıtlar aynı sürümle yeniden alınır
                self._pull(user, 0, result)
            if self._push(user, result):
                return result
        raise CloudUnreachable("Eşitleme tamamlanamadı: veri başka bir bilgisayarda sürekli değişiyor.")

    def _pull_new(self, user: str, result: Result) -> None:
        """Son turdan beri değişenler. Son alınan sürüm bulutta hep durur; yoksa bulut eski bir hâline dönmüştür."""
        last = records.last_pulled()
        if last:
            newer = self._pull_rows(user, last - 1, "surum", limit=2)
            if not newer:
                records.restart_sync()
                last = 0
            elif [row["surum"] for row in newer] == [last]:
                return
        self._pull(user, last, result)

    def _pull_rows(self, user: str, since: int, columns: str, extra: str = "", limit: int = 0) -> list[dict]:
        rows: list[dict] = []
        size = limit or PAGE
        while True:
            query = urlencode({"select": columns, "surum": f"gt.{since}", "order": "surum.asc", "limit": size})
            page = self.account.call(user, TABLE + query + extra)
            if not isinstance(page, list):
                raise CloudUnreachable("Hesap sunucusundan beklenmeyen bir cevap geldi.")
            rows += page
            if limit or len(page) < size:
                return rows
            since = page[-1]["surum"]

    def _pull(self, user: str, since: int, result: Result) -> None:
        rows = self._pull_rows(user, since, "tur,anahtar,deger,silindi,surum")
        if not rows and not since:
            return
        self._apply([RemoteRecord(row["tur"], row["anahtar"], row["deger"], row["silindi"], row["surum"]) for row in rows],
                    result)
        if rows:
            self._retry_full()
            records.set_last_pulled(max(records.last_pulled(), rows[-1]["surum"]))

    @staticmethod
    def _apply(rows: list[RemoteRecord], result: Result) -> None:
        applied = records.apply_remote(rows)
        result.alinan += applied["uygulanan"]
        result.cakisan += applied["cakisan"]

    def _push(self, user: str, result: Result) -> bool:
        """Bekleyen değişiklikleri gönderir. False: bulut bu arada değişmiş, önce yeniden alınmalı."""
        pending = records.pending_changes()
        result.reddedilen = [(kind, key, "kayitlar_deger") for kind, key in pending.too_large]
        result.reddedilen += [(kind, key, "kod") for kind, key in pending.unusable]
        waiting = []
        for change in pending.changes:
            text = records.record_text(change.value)
            old = self._refused.get((change.kind, change.key))
            if old and old[0] == text:
                result.reddedilen.append((change.kind, change.key, old[1]))
            else:
                waiting.append((change, text))
        settled = True
        for batch in _batches(waiting):
            settled = self._send(user, batch, result) and settled
        return settled

    def _send(self, user: str, batch: list[tuple[Change, str]], result: Result) -> bool:
        answers = self.account.call(user, WRITE, {"kayitlar": [
            {"tur": change.kind, "anahtar": change.key, "deger": change.value, "silindi": change.deleted,
             "surum": change.version} for change, _ in batch]})
        if not isinstance(answers, list) or len(answers) != len(batch):
            raise CloudUnreachable("Hesap sunucusundan beklenmeyen bir cevap geldi.")
        written, settled, reset = [], True, False
        for (change, text), answer in zip(batch, answers):
            if answer["sonuc"] == "yazildi":
                written.append((change, answer["surum"]))
            elif answer["sonuc"] == "reddedildi":
                self._refused[change.kind, change.key] = (text, answer["neden"] or "")
                result.reddedilen.append((change.kind, change.key, answer["neden"] or ""))
            else:
                settled = False
                reset = reset or answer["sonuc"] == "sifirlandi"
        if reset:
            records.restart_sync()
            return False
        if written:
            records.mark_synced(written)
            result.gonderilen += len(written)
            self._retry_full()
            last = records.last_pulled()
            for version in sorted(version for _, version in written):
                if version != last + 1:
                    break
                last = version  # kendi yazdığımız: yeniden indirilmesin
            records.set_last_pulled(last)
        return settled

    def _retry_full(self) -> None:
        """Hesap dolu diye reddedilenler yeniden denenir: yer açılmış olabilir."""
        self._refused = {key: value for key, value in self._refused.items() if value[1] != "kayitlar_toplam"}


def _batches(waiting: list[tuple[Change, str]]) -> list[list[tuple[Change, str]]]:
    batches: list[list[tuple[Change, str]]] = []
    size = 0
    for item in waiting:
        length = len(item[1].encode("utf-8", "surrogatepass"))
        if not batches or len(batches[-1]) >= BATCH_RECORDS or size + length > BATCH_BYTES:
            batches.append([])
            size = 0
        batches[-1].append(item)
        size += length
    return batches
