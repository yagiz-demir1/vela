"""Strateji testi API'si (G-2020): tek düğme, dört adım (Şans → Parametre → Çapraz → Final). Kurallar `research.exam`'da.

- `POST /api/strategy-exam` `{record, lists}`: Sonuç geçmişindeki kaydı test eder; `lists` çapraz testin listeleri. Aynı
  aday için kayıtlı test varsa onu döndürür, yarım kaldıysa kaldığı adımdan sürdürür. Aynı anda bir test çalışır.
- `GET /api/strategy-exam?record=…`: kaydın testi (yoksa null) ve test edilemiyorsa nedeni (`refused`).
- `GET /api/strategy-exam/{id}`: test; sürerken adımın ilerlemesi `progress`te, bitince puanı `score`da (`research.exam_score`),
  programın yazdığı rapor `report`tadır (`research.exam_report`).
- `POST /api/strategy-exam/{id}/stop`: durdurur; süren çalıştırma bitince durur.
- `GET /api/strategy-exam/{id}/comment`: bağlı yapay zekânın gördüğü sonuç; `POST` aynı yola yorumunu yazar (`research.exam_comment`).
  Yorum testle birlikte `comment`te gelir; adım yeniden ölçülünce silinir.

Final dönemi yalnız ilk üç adımın hükmüyle ve aday başına bir kez okunur.
"""

import logging
import threading
from dataclasses import dataclass
from datetime import date
from typing import Callable

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from vela.data.history import default_test_start
from vela.data.membership import INDEX_TAGS
from vela.research import bars, exam, exam_store, store
from vela.research.evaluate import NO_INTEREST_NOTE
from vela.research.exam_comment import MAX_PART, PARTS, given, problem, version
from vela.research.exam_report import report
from vela.research.exam_score import score
from vela.research.param_grid import code_params
from vela.research.param_map import MIN_TRADES
from vela.results import history
from vela.results.db import count_finalists
from vela.ui.saved_strategies import strategy_name, uses_layers
from vela.validation.cross_symbol import summarize
from vela.validation.luck import ALPHA, Timing, annual_edge, edge_interval, final_p_value, refuse_short, timing_returns
from vela.validation.robustness import kept_score, label
from vela.web.assumptions import Assumptions, native_currency
from vela.web.batch_api import StrategyBatch
from vela.web.history_api import ORIGIN_PATTERN, code_as_tested
from vela.web.layered_measure import layered_assumptions
from vela.web.research_api import ResearchEngine
from vela.web.universe import universe
from vela.web.version import made_with

MAX_LISTS = 5
KEPT = ("total_return", "sharpe", "max_drawdown")
log = logging.getLogger(__name__)


class ExamStart(BaseModel):
    record: str = Field(pattern=ORIGIN_PATTERN)
    lists: list[str] = Field(min_length=1, max_length=MAX_LISTS)


class ExamComment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    logic: str = Field(min_length=1, max_length=MAX_PART)
    periods: str = Field(min_length=1, max_length=MAX_PART)
    steps: str = Field(min_length=1, max_length=MAX_PART)
    risks: str = Field(min_length=1, max_length=MAX_PART)
    version: str = Field(max_length=20)  # okunan sonucun kimliği


class Refused(Exception):
    """Bu kayıt test edilemez; metni kullanıcıya gösterilir."""


class Stopped(Exception):
    """Kullanıcı durdurdu."""


@dataclass
class Subject:
    """Test edilecek aday: kod ve ölçüldüğü ayarlar."""
    record: str
    code: str
    name: str
    symbols: list[str]
    former: list[str] | None
    list_name: str
    timeframe: str | None
    cost_bps: float
    assumptions: dict
    start: str | None

    @property
    def fingerprint(self) -> str:
        return exam.fingerprint(self.code, {
            "symbols": self.symbols, "former": self.former, "list": self.list_name, "timeframe": self.timeframe,
            "cost_bps": self.cost_bps, "assumptions": self.assumptions})


def candidate_assumptions(code: str, symbols: list[str], stored: dict | None) -> dict:
    """Kayıttaki varsayımlar; geçmişin ek alanları (risk, mum, vergi…) hariç. Varsayımsız eski oturum varsayılandır.
    Katmanlı stratejide hesapta geçerli olanlar: atölye isteneni, tek test geçerli olanı saklar."""
    own = Assumptions(**{key: value for key, value in (stored or {}).items() if key in Assumptions.model_fields})
    return (layered_assumptions(own, symbols)[0] if uses_layers(code) else own).model_dump()


def _from_session(record: str, code: str, session: dict) -> Subject:
    if session["timeframe"] in bars.HOURLY:
        raise Refused("Saatlik stratejide strateji testi kapalı: çapraz test ve final o mumda çalışmıyor.")
    return Subject(record, code, strategy_name(code), session["universe"], session["former"], session["universe_name"],
                   session["timeframe"], session["cost_bps"],
                   candidate_assumptions(code, session["universe"], session["assumptions"]), session["start_date"])


def _from_history(record: str, row: dict, tested: list[str]) -> Subject:
    """`tested`: liste testinde sonucu olan semboller; liste sonradan değişse ya da silinse de aday aynıdır."""
    stored = row["assumptions"]
    if not row["code"]:
        raise Refused("Bu kaydın kodu saklanmamış: stratejiyi yeniden test et.")
    if stored.get("timeframe") in bars.HOURLY:
        raise Refused("Saatlik stratejide strateji testi kapalı: çapraz test ve final o mumda çalışmıyor.")
    if stored.get("risk"):
        raise Refused("Risk penceresindeki kurallarla yapılmış sonuçta strateji testi kapalı: dört adım o kuralları uygulamıyor.")
    if stored.get("final_boundary"):
        raise Refused("Final sınırı değiştirilmiş sonuçta strateji testi kapalı: sabit sınırla yeniden test et.")
    if row["kind"] in ("tek", "tarama"):
        symbols, former = [row["target"]], None
    elif tested and row["target"] not in INDEX_TAGS:
        symbols, former = tested, None
    else:
        try:
            members = universe(row["target"])
        except HTTPException:
            raise Refused("Bu sonucun listesi artık yok: stratejiyi yeniden test et.") from None
        symbols = [symbol for symbol in members.symbols if symbol not in members.former]
        former = members.former if members.index else None
    code = code_as_tested(row)
    assumptions = candidate_assumptions(code, symbols, stored)
    start = row["start"] if row["period"] == "gelistirme" else default_test_start(
        symbols + (former or []), native_currency(symbols, assumptions["currency"]))
    return Subject(record, code, strategy_name(code), symbols, former, row["target"], stored.get("timeframe"), row["cost_bps"],
                   assumptions, start)


def read_subject(results_db: str, record: str) -> Subject:
    """Kaydın adayı. Kayıt yoksa KeyError, test edilemiyorsa Refused."""
    kind, _, number = record.partition("-")
    if not number:
        rows = (history.result_detail(results_db, int(kind)) or {}).get("rows") or []
        return _from_history(record, history.get_result(results_db, int(kind)), [row["symbol"] for row in rows])
    candidate = store.get_candidate(results_db, int(number.rpartition(".")[2]))
    if candidate["result"] is None:
        raise Refused("Bu deneme hata vermiş: önce kodu düzelt.")
    return _from_session(record, candidate["code"], store.get_session(results_db, candidate["session_id"]))


def ended(results_db: str, record: str) -> str | None:
    """Testin başlatıldığı geçmiş kaydının son günü; atölye adayı final sınırına kadar ölçülür, final kaydı da ondan sonra biter: None."""
    if not record.isdigit():
        return None
    try:
        row = history.get_result(results_db, int(record))
    except KeyError:  # silinmiş
        return None
    return row["end"] if row["period"] == "gelistirme" else None


def _short(values: dict) -> dict:
    return {key: values.get(key) for key in KEPT}


def final_timing(result: dict, cash: str) -> Timing | None:
    """Final döneminin aynı riskteki al-tut'un üstünde kalan haftalık getirisi. Boştaki paranın eğrisi
    saklanmamış eski finalde (G-885'ten önce) None: faiz beceri sayılırdı."""
    curves = result.get("curves")
    if not curves:
        return None
    idle = curves.get("cash_equity")
    if cash == "rate" and not idle and not any(note.startswith(NO_INTEREST_NOTE) for note in result.get("notes") or []):
        return None
    return timing_returns(curves["equity"], curves["benchmark_equity"], idle)


class ExamRun:
    """Bir testin koşusu (arka plan iş parçacığında). Her adımın sonucu bitince yazılır; hüküm bir kez verilir."""

    def __init__(self, results_db: str, number: int, subject: Subject, engine: ResearchEngine, batch: Callable, request: Request):
        self.db, self.number, self.subject = results_db, number, subject
        self.engine, self.batch, self.request = engine, batch, request
        self.stop = threading.Event()
        self.record = exam_store.get(results_db, number)
        # Sürdürülen test ölçülmüş kodla sürer: aynı aday başka bir kayıttan, başka ad ya da yorumla gelmiş olabilir.
        self.code = subject.code if self.record["candidate_id"] is None else self._own()["code"]

    def run(self, todo: list[str]) -> None:
        try:
            for step in todo:
                if self.stop.is_set():
                    raise Stopped
                self._save(step, {**self.steps[step], "status": "calisiyor"})
                self._save(step, self._measure(step))
                if step == "sans" and self.steps["sans"].get("error"):  # kod ölçülemedi: öteki adımların dayanağı yok
                    exam_store.update(self.db, self.number, status="hata", message=self.steps["sans"]["error"])
                    return
        except Stopped:
            self._leave("durduruldu", "")
        except Exception as exc:  # beklenmeyen hata testte görünsün; düğme kaldığı yerden sürdürür
            log.exception("G-2020 strateji testi")
            self._leave("hata", str(exc))
        else:
            exam_store.update(self.db, self.number, status="bitti", message="")

    @property
    def steps(self) -> dict:
        return self.record["steps"]

    def _save(self, step: str, result: dict) -> None:
        self.steps[step] = result
        exam_store.update(self.db, self.number, steps=self.steps)

    def _leave(self, status: str, message: str) -> None:
        for step, result in self.steps.items():
            if result["status"] == "calisiyor":
                self.steps[step] = {**result, "status": "bekliyor"}
        exam_store.update(self.db, self.number, status=status, message=message, steps=self.steps)

    def _measure(self, step: str) -> dict:
        try:
            return {"sans": self._chance_step, "parametre": self._param_step, "capraz": self._cross_step,
                    "final": self._final_step}[step]()
        except HTTPException as exc:
            return {**self.steps[step], "status": "yok", "error": str(exc.detail)}
        except ValueError as exc:
            return {**self.steps[step], "status": "yok", "error": str(exc)}

    # --- Şans ---

    def _run_codes(self, codes: list[str]) -> list[dict]:
        """Kodları testin oturumunda ölçer ve oturumun adaylarını döndürür; ölçülmüş kod yeniden çalışmaz."""
        session_id = self.record["session_id"]
        self.engine.measure(session_id, codes, self.stop)
        session = store.get_session(self.db, session_id)
        if session["status"] == "durduruldu":
            raise Stopped
        if session["status"] == "hata":
            raise ValueError(session["message"])
        return store.list_candidates(self.db, session_id)

    def _new_session(self) -> None:
        own = self.subject
        session_id = store.create_session(
            self.db, f"Strateji testi: {own.name}", own.symbols, own.list_name, 1 + len(exam.neighbours(self.code)), own.cost_bps,
            assumptions=own.assumptions, source="sinav", former=own.former, start_date=own.start, origin=own.record,
            timeframe=own.timeframe, **made_with())
        self.record.update(session_id=session_id, candidate_id=None)
        exam_store.update(self.db, self.number, session_id=session_id, candidate_id=None)

    def _chance_step(self) -> dict:
        if self.record["candidate_id"] is None:
            self._new_session()
            own = self._run_codes([self.code])[0]
            if own["error"]:
                raise ValueError(own["error"])
            self.record["candidate_id"] = own["id"]
            exam_store.update(self.db, self.number, candidate_id=own["id"])
        return self._chance()

    def _chance(self) -> dict:
        """Şans adımının hükmü, o ana kadarki bütün denemelerle."""
        lookahead = self._own()["result"]["lookahead"]
        found = self.engine.chance(self.record["candidate_id"])
        passed = not lookahead and found["p"] is not None and found["p"] <= ALPHA
        return {"status": "gecti" if passed else "kaldi", **found, "lookahead": lookahead}

    def _own(self) -> dict:
        return store.get_candidate(self.db, self.record["candidate_id"])

    # --- Parametre ---

    def _param_step(self) -> dict:
        codes = exam.neighbours(self.code)
        if not codes:
            return {"status": "yok", "score": None, "neighbours": []}
        rows = {row["code"]: row for row in self._run_codes(codes)}

        def measured(row: dict) -> float | None:
            """Ayarın Sharpe'ı; hata veren ya da neredeyse hiç işlem yapmayan ayar çalışmıyor sayılır."""
            metrics = (row["result"] or {}).get("metrics", {})
            return metrics.get("sharpe") if (metrics.get("trades") or 0) >= MIN_TRADES else None

        around = [rows[code] for code in codes]
        score = kept_score(measured(self._own()) or 0.0, [measured(row) for row in around])
        edges = {number: annual_edge(timing) for number, timing in store.timings(self.db)}
        ahead = [measured(row) is not None and edges.get(row["id"], 0.0) > 0 for row in (self._own(), *around)]
        beats = {"own": ahead[0], "near": sum(ahead[1:]), "of": len(around)}
        return {"status": exam.robust_status(label(score), beats), "score": score, "beats": beats, "params": code_params(self.code),
                "sharpe": measured(self._own()),
                "neighbours": [{"params": code_params(row["code"]), "sharpe": measured(row), "error": row["error"]} for row in around]}

    # --- Çapraz ---

    def _cross_step(self) -> dict:
        own = self.subject
        rows, timings, lists = {}, {}, []
        discovery = {*own.symbols, *(own.former or [])}
        for name in self.record["lists"]:
            if self.stop.is_set():
                raise Stopped
            body = StrategyBatch(code=self.code, universe=name, cost_bps=own.cost_bps, assumptions=Assumptions(**own.assumptions),
                                 cross=True, discovery=sorted(discovery), origin=own.record,
                                 timeframe=own.timeframe or bars.DAILY)  # boş kalırsa kodun kendi mumu kullanılırdı
            body._timings = {}
            answer = self.batch(self.request, body)
            discovery.update(answer["discovery"])
            for row in answer["rows"]:  # iki listede olan sembol bir kez sayılır
                if row["symbol"] not in rows:
                    rows[row["symbol"]] = row
                    if row["symbol"] in body._timings:
                        timings[row["symbol"]] = body._timings[row["symbol"]]
            lists.append({"list": name, "history_id": answer["history_id"], **{
                key: answer["cross"][key] for key in ("tested", "beat", "edge", "verdict")}})
            measured = exam.cross_lists(self.steps["capraz"], [name])
            self._save("capraz", {**self.steps["capraz"], "measured": measured})
        summary = summarize(list(rows.values()), timings, discovery)
        return {"status": exam.CROSS_STATUS[summary["verdict"]], "summary": summary, "lists": lists,
                "measured": self.steps["capraz"]["measured"]}

    # --- Final ---

    def _final_step(self) -> dict:
        # Komşu ayarlar ve çapraz test de denemedir: hüküm hepsi sayıldıktan sonraki olasılıkla verilir.
        self._save("sans", self._chance())
        opened = opened_final(self.db, self.subject.fingerprint)
        if closed := exam.blocking(self.steps):
            return {"status": "acilmadi", "reason": closed, **({"opened_at": opened["final_at"]} if opened else {})}
        if self.stop.is_set():
            raise Stopped
        if opened is None:
            self.engine.open_final(self.record["candidate_id"])
            opened = self._own()
        result, finalists = opened["final"], max(1, count_finalists(self.db))
        if curves := result.get("curves"):  # bu kuraldan önce açılmış kısa final
            refuse_short(curves["equity"], curves["benchmark_equity"])
        timing = final_timing(result, self.subject.assumptions["cash"])
        p = edge = None
        if timing is not None:
            p = final_p_value(timing, finalists)
            low, high = edge_interval(timing)
            edge = {"year": annual_edge(timing), "low": low, "high": high}
        status, adjusted = exam.final_verdict(result, p, finalists, edge and edge["year"])
        return {"status": status, "p": p, "adjusted_p": adjusted, "edge": edge, "finalists": finalists, "cutoff": result["cutoff"],
                "opened_at": opened["final_at"], "first_date": result["first_date"], "last_date": result["last_date"],
                "metrics": _short(result["metrics"]), "benchmark": _short(result["benchmark"])}


def opened_final(results_db: str, fingerprint: str) -> dict | None:
    """Aynı adayın finali daha önce açıldıysa o aday (eski düğmeyle açılanlar dahil); açılmadıysa None."""
    for row in store.final_candidates(results_db):
        try:
            subject = _from_session("", row["code"], store.get_session(results_db, row["session_id"]))
        except (Refused, ValueError, SyntaxError):
            continue
        if subject.fingerprint == fingerprint:
            return store.get_candidate(results_db, row["id"])
    return None


def register_exam_routes(app: FastAPI, *, results_db: str, engine: ResearchEngine, batch: Callable,
                         check_own_page: Callable[[Request], None]) -> None:
    """`batch`: toplu testin işlevi (`register_batch_routes`)."""
    guard = threading.RLock()
    live: dict[str, ExamRun | None] = {"run": None}

    def subject_of(record: str) -> Subject:
        try:
            return read_subject(results_db, record)
        except KeyError:
            raise HTTPException(404, f"Kayıt bulunamadı: {record}") from None

    def shown(number: int) -> dict:
        """Sayfaya giden biçim. Program kapanınca yarım kalan test durdurulmuş görünür."""
        with guard:  # kayıt ile koşu aynı andan: biten test bir an "durduruldu" görünmesin
            stored, run = exam_store.get(results_db, number), live["run"]
        running = stored["status"] == "calisiyor"
        here = running and run is not None and run.number == stored["id"]
        answer = {key: stored[key] for key in ("id", "record", "name", "lists", "candidate_id", "created_at", "message", "steps", "comment")}
        answer["status"] = "durduruldu" if running and not here else stored["status"]
        if stored["status"] == "bitti":
            own = store.get_candidate(results_db, stored["candidate_id"])
            answer["score"] = score(stored["steps"], own["result"])
            answer["report"] = report(own["code"], stored["steps"], own["result"], answer["score"], ended=ended(results_db, stored["record"]))
        if here and stored["session_id"] and stored["steps"]["parametre"]["status"] == "calisiyor":
            done = store.progress(results_db, stored["session_id"])
            answer["progress"] = {**done, "done": max(done["done"] - 1, 0), "total": done["total"] - 1}
        return answer

    def work(run: ExamRun, todo: list[str]) -> None:
        try:
            run.run(todo)
        finally:
            with guard:
                live["run"] = None

    @app.post("/api/strategy-exam")
    def exam_start(request: Request, body: ExamStart) -> dict:
        check_own_page(request)
        try:
            subject = subject_of(body.record)
        except Refused as exc:
            raise HTTPException(400, str(exc)) from None
        lists = list(dict.fromkeys(body.lists))
        for name in lists:
            universe(name)  # olmayan liste 400
        with guard:
            stored = exam_store.find(results_db, subject.fingerprint)
            if live["run"] is not None:
                if stored is not None and live["run"].number == stored["id"]:
                    return shown(stored["id"])
                raise HTTPException(409, "Başka bir strateji testi çalışıyor; bitmesini bekle ya da durdur.")
            stored = stored or exam_store.create(results_db, subject.fingerprint, subject.record, subject.name, lists)
            lists = exam.cross_lists(stored["steps"]["capraz"], lists)
            todo = exam.pending(stored["steps"], set(lists) != set(stored["lists"]))
            if not todo:
                return shown(stored["id"])
            steps = {name: {"status": "bekliyor"} if name in todo else step for name, step in stored["steps"].items()}
            if measured := stored["steps"]["capraz"].get("measured"):
                steps["capraz"]["measured"] = measured
            kept = lists if "capraz" in todo else stored["lists"]
            exam_store.update(results_db, stored["id"], status="calisiyor", message="", lists=kept, steps=steps, comment=None)
            run = live["run"] = ExamRun(results_db, stored["id"], subject, engine, batch, request)
            answer = shown(stored["id"])
            threading.Thread(target=work, args=(run, todo), daemon=True).start()
        return answer

    @app.get("/api/strategy-exam")
    def exam_of_record(record: str = Query(pattern=ORIGIN_PATTERN)) -> dict:
        try:
            stored = exam_store.find(results_db, subject_of(record).fingerprint)
        except Refused as exc:
            return {"exam": None, "refused": str(exc)}
        return {"exam": shown(stored["id"]) if stored else None, "refused": None}

    @app.get("/api/strategy-exam/{number}")
    def exam_read(number: int) -> dict:
        try:
            return shown(number)
        except KeyError as exc:
            raise HTTPException(404, exc.args[0]) from None

    @app.post("/api/strategy-exam/{number}/stop")
    def exam_stop(request: Request, number: int) -> dict:
        check_own_page(request)
        exam_read(number)
        run = live["run"]
        if run is None or run.number != number:
            return {"status": "calismiyor"}
        run.stop.set()
        return {"status": "durduruluyor"}

    def seen(number: int) -> dict:
        """Yapay zekânın gördüğü sonuç; test bitmediyse 409."""
        try:
            stored = exam_store.get(results_db, number)
        except KeyError as exc:
            raise HTTPException(404, exc.args[0]) from None
        if stored["status"] != "bitti":
            raise HTTPException(409, "Strateji testi bitmedi.")
        own = store.get_candidate(results_db, stored["candidate_id"])
        return given(own["code"], stored["steps"], own["result"], score(stored["steps"], own["result"]), store.get_session(results_db, own["session_id"]))

    @app.get("/api/strategy-exam/{number}/comment")
    def exam_for_comment(number: int) -> dict:
        answer = seen(number)
        return {"version": version(answer), **answer}

    @app.post("/api/strategy-exam/{number}/comment")
    def exam_comment(request: Request, number: int, body: ExamComment) -> dict:
        check_own_page(request)
        parts = {name: getattr(body, name) for name in PARTS}
        with guard:  # denetlenen sonuç ile yazılan kayıt aynı olsun: arada yeni ölçüm başlamasın
            now = seen(number)
            if body.version != version(now):
                raise HTTPException(409, "Sonuç bu arada değişti: strategy_exam ile yeniden oku.")
            if refused := problem(parts, now):
                raise HTTPException(400, refused)
            exam_store.update(results_db, number, comment={"date": date.today().isoformat(), "parts": parts})
        return {"status": "kaydedildi"}
