"""웹 화면용 서버. 실행: python -m glint web

접속한 사람마다 장부를 따로 만든다. 공개 주소에서 여러 명이 동시에 써도 서로의 프로필과 공고가 섞이지 않는다.
판단과 기록은 모두 pipeline 과 ledger 가 하고, 여기서는 화면에 필요한 값을 JSON 으로 옮기기만 한다.
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Iterator, Literal, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import pdf
from .judge import load_judge
from .judge.limit import with_daily_limit
from .ledger import Ledger
from .pipeline import Pipeline
from .replay import DATASETS as ALL_DATASETS
from .replay import PREBUILT, ROOT, SAMPLE_EVENTS, SAMPLE_PROFILE, Replayer, build_seed, seed_matches
from .schema import Notice, NoticePayload, Profile

EVENTS = os.environ.get("GLINT_EVENTS", str(SAMPLE_EVENTS))
PROFILE = os.environ.get("GLINT_PROFILE", str(SAMPLE_PROFILE))
# 화면에서 바꿔 볼 수 있는 공고 묶음: 이름, 이벤트, 프로필. 처음 온 사람은 첫 번째 것을 받는다
DATASETS = {
    "sample": (ALL_DATASETS["sample"][0], EVENTS, PROFILE),
    **{k: (label, str(e), str(p)) for k, (label, e, p) in ALL_DATASETS.items() if k != "sample" and Path(e).exists()},
}
SESSIONS = Path(os.environ.get("GLINT_SESSIONS", ROOT / "var" / "sessions"))
WEB = ROOT / "web"
COOKIE = "glint_sid"
KEEP_SECONDS = 24 * 3600
MAX_SESSIONS = 300

app = FastAPI(title="Glimy", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1000)
# 공개 주소에서 모델 비용이 끝없이 늘지 않게 하루 모델 요청 수를 막는다 (GLINT_DAILY_REQUESTS)
judge = with_daily_limit(load_judge(), ROOT / "var" / "daily_usage.json")

# 공고는 외부에서 온 글이다. 화면에서 텍스트로만 넣지만, 만약을 위해 다른 곳의 스크립트와 화면도 막아 둔다.
# 화면을 틀 안에 넣는 것은 같은 주소의 휴대폰 보기(/phone)만 허락한다
CSP = "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"


@app.middleware("http")
async def headers(request: Request, call_next: Callable) -> Response:
    r = await call_next(request)
    r.headers["Content-Security-Policy"] = CSP
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    else:
        r.headers["Cache-Control"] = "public, max-age=604800" if "/fonts/" in request.url.path else "no-cache"
    return r


_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()
_seeds: dict[str, Path] = {}  # 공고 묶음마다 끝까지 받아 둔 장부


# --- 접속자별 장부 ------------------------------------------------------------------


def _sweep() -> None:
    """하루가 지난 장부와, 한도를 넘긴 만큼의 오래된 장부를 지운다. 지금 쓰는 장부는 건드리지 않는다."""
    files = sorted((p for p in SESSIONS.glob("*.db") if not p.name.startswith("seed")), key=lambda p: p.stat().st_mtime, reverse=True)
    for i, p in enumerate(files):
        if i < MAX_SESSIONS and time.time() - p.stat().st_mtime < KEEP_SECONDS:
            continue
        lock = _locks.get(p.stem)
        if lock is None or not lock.locked():
            p.unlink(missing_ok=True)
            _locks.pop(p.stem, None)


def _seed_ledger(key: str = "sample") -> Path:
    """공고 묶음 하나를 끝까지 받은 장부. 서버가 켜진 뒤 묶음마다 한 번만 만들고 접속자에게 복사해 준다.

    첫 화면부터 포스터가 걸려 있게 하면서, 접속자마다 판정기를 다시 부르지 않기 위한 것이다. _guard 를 잡고 부른다.
    """
    path = _seeds.get(key)
    if path is None or not path.exists():
        path = SESSIONS / f"seed-{key}.db"
        _, events, profile = DATASETS[key]
        SESSIONS.mkdir(parents=True, exist_ok=True)
        ready = PREBUILT / f"{key}.db"
        # 같은 데이터를 같은 판정기로 판정해 둔 장부가 있으면 복사만 한다. 오늘 한도를 다 썼어도 복사에는 비용이 없다
        if seed_matches(ready, events, profile, getattr(judge, "inner", judge).name):
            shutil.copyfile(ready, path)
        else:
            build_seed(path, events, profile, judge, key)
        _seeds[key] = path
    return path


@contextmanager
def session(request: Request, response: Response) -> Iterator[Ledger]:
    """접속자의 장부를 연다. 처음 온 사람에게는 예제 공고를 받아 둔 장부를 복사해 준다."""
    sid = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[0-9a-f]{32}", sid):
        sid = secrets.token_hex(16)
        https = "https" in (request.url.scheme, request.headers.get("x-forwarded-proto"))
        response.set_cookie(COOKIE, sid, max_age=KEEP_SECONDS, httponly=True, samesite="lax", secure=https)
    path = SESSIONS / f"{sid}.db"
    with _guard:
        if not path.exists():
            SESSIONS.mkdir(parents=True, exist_ok=True)
            _sweep()
            shutil.copyfile(_seed_ledger(), path)
        lock = _locks.setdefault(sid, threading.Lock())
    with lock, Ledger(path) as db:  # 같은 사람이 버튼을 연달아 눌러도 하나씩 처리한다
        yield db


# --- 화면에 보낼 값 -----------------------------------------------------------------


def _original(db: Ledger, n: Notice, used: set[str]) -> list[dict]:
    """원문 전체를 순서대로 자른 조각. 판단에 쓰인 문장만 used 로 표시한다."""
    out, pos = [], 0
    for s in db.spans("notice", n.opp_id, n.version):
        out += [{"text": n.raw_text[pos : s.start], "used": False}, {"text": s.text, "used": s.span_id in used}]
        pos = s.end
    return [x for x in [*out, {"text": n.raw_text[pos:], "used": False}] if x["text"]]


def _card(db: Ledger, j: dict, today: date) -> dict:
    n = db.notice(j["opp_id"])
    draft = db.latest_draft(n.opp_id)
    used = {x["span_id"] for x in j["evidence"] if x["source_type"] == "notice" and x["version"] == n.version}
    similar = db.one("SELECT candidates FROM arrivals WHERE opp_id=? AND match='new'", n.opp_id)["candidates"] or []
    return {
        **n.model_dump(mode="json", exclude={"raw_text", "url"}),
        "url": n.url if n.url and n.url.startswith(("https://", "http://")) else None,
        "judgment_id": j["judgment_id"],
        "decision": j["decision"],
        "reason_code": j["reason_code"],
        "reason": j["reason"],
        "alert": j["alert"],
        "days_left": (n.deadline - today).days if n.deadline else None,
        # 주최 측 회신이나 FAQ 로 자격이 확인된 공고
        "confirmed": j["decision"] == "NOTIFY" and any(x["source_type"] != "notice" for x in j["evidence"]),
        "evidence": [{k: x[k] for k in ("source_type", "role", "quote")} for x in j["evidence"]],
        "original": _original(db, n, used),
        "checklist": [{"label": x["label"], "quote": x["evidence"]["quote"]} for x in j["next_action"].get("checklist", [])],
        "question": j["next_action"].get("question"),
        "draft": draft and {k: draft[k] for k in ("draft_id", "subject", "body", "status")},
        "changes": db.version_changes(n.opp_id),
        "sources": db.sources(n.opp_id),
        "similar": [db.notice(c).title for c in similar],
        "timeline": [{k: t[k] for k in ("at", "kind", "code", "text", "detail")} for t in db.timeline(n.opp_id)],
    }


def state(db: Ledger) -> dict:
    today = datetime.fromisoformat(db.clock).date()
    r = Replayer(db, judge)
    total = db.one("SELECT COUNT(*) AS n FROM events WHERE origin='replay'")["n"]
    replies = r.waiting_replies()
    left, waiting = len(r.pending()), len(replies)
    # 승인한 문의의 회신이 있을 때만 받을 수 있다. 회신을 준비하지 않은 문의를 보내고 누르면 아무것도 오지 않는다
    sent = any(r.reply_ready(e) for e in replies)
    silent_now = {j["opp_id"] for j in db.current_judgments() if j["decision"] == "SILENT"}
    return {
        "clock": db.clock,
        "judge": judge.name,
        "limit": judge.usage() if hasattr(judge, "usage") else None,
        "dataset": dataset_of(db),
        "datasets": {k: v[0] for k, v in DATASETS.items()},
        "replay": {
            "done": total - left,
            "total": total,
            "can_step": left > waiting or (waiting > 0 and sent),
            "waiting_reply": waiting > 0 and not sent,
            "only_replies": left == waiting,
        },
        "week": db.week_arrivals(),
        # 알렸다가 지원할 수 없게 된 공고는 조용히 지우지 않고 카드로 남긴다
        "cards": [
            _card(db, j, today)
            for j in db.current_judgments()
            if j["decision"] != "SILENT" or j["alert"] == "no_longer_available"
        ],
        "silent": [
            {
                **{k: s[k] for k in ("judgment_id", "opp_id", "title", "source", "original", "reason_code", "reason", "at")},
                "quotes": [x["quote"] for x in s["evidence"]],
                "can_restore": s["reason_code"] == "excluded_by_user" and s["opp_id"] in silent_now,
            }
            for s in db.silent_log()
        ],
        "feed": db.feed(),
        "profile": db.profile()[1].model_dump(mode="json"),
    }


# --- 요청 ------------------------------------------------------------------------


class Act(BaseModel):
    """화면의 버튼 하나. action 마다 필요한 값이 다르다."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["step", "play", "reset", "dataset", "approve", "reject", "exclude", "restore", "rejudge", "block", "inbox", "profile"]
    dataset: Optional[str] = Field(None, max_length=20)
    opp_id: Optional[str] = Field(None, max_length=40)
    draft_id: Optional[int] = None
    subject: Optional[str] = Field(None, max_length=300)
    body: Optional[str] = Field(None, max_length=5000)
    title: Optional[str] = Field(None, max_length=200)
    text: Optional[str] = Field(None, max_length=20000)
    profile: Optional[Profile] = None


def _notice_id(db: Ledger, a: Act) -> str:
    if not a.opp_id or db.notice(a.opp_id) is None:
        raise ValueError("공고를 찾을 수 없습니다")
    return a.opp_id


INBOX_LIMIT = 30


def _add_notice(db: Ledger, p: Pipeline, title: str, text: str, source: str) -> None:
    if db.one("SELECT COUNT(*) AS n FROM events WHERE origin='inbox'")["n"] >= INBOX_LIMIT:
        raise ValueError(f"체험판에서는 공고를 {INBOX_LIMIT}건까지 넣을 수 있습니다")
    p.add_to_inbox(NoticePayload(title=title, raw_text=text, source=source))


def _inbox(db: Ledger, p: Pipeline, a: Act) -> None:
    if not (a.title or "").strip() or not (a.text or "").strip():
        raise ValueError("공고 제목과 원문을 모두 입력해 주세요")
    _add_notice(db, p, a.title.strip(), a.text, "수신함")


def _profile(p: Pipeline, a: Act) -> None:
    if a.profile is None:
        raise ValueError("프로필을 입력해 주세요")
    if any(x.end < x.start for x in a.profile.unavailable_periods):
        raise ValueError("참여할 수 없는 기간의 끝 날짜가 시작 날짜보다 빠릅니다")
    p.update_profile(a.profile)


def _block(db: Ledger, p: Pipeline, a: Act) -> None:
    category = db.notice(_notice_id(db, a)).category
    if not category:
        raise ValueError("유형이 없는 공고입니다")
    p.block_type(category, a.opp_id)


def dataset_of(db: Ledger) -> str:
    """이 장부에 실린 공고 묶음. 다른 컴퓨터에서 만든 장부도 있으므로 파일 경로가 아니라 묶음 이름으로 찾는다."""
    key = db.get_meta("dataset")
    return key if key in DATASETS else "sample"


def _reset(db: Ledger, r: Replayer) -> None:
    key = dataset_of(db)
    r.reset(*DATASETS[key][1:])
    with db.tx():
        db.set_meta("dataset", key)


def _switch(db: Ledger, key: Optional[str]) -> None:
    """다른 공고 묶음으로 바꾼다. 끝까지 받아 둔 장부를 덮어써서, 바꿀 때마다 판정기를 다시 부르지 않는다."""
    if key not in DATASETS:
        raise ValueError("없는 공고 묶음입니다")
    with _guard:
        seed = _seed_ledger(key)
    with Ledger(seed, readonly=True) as src:
        src.conn.backup(db.conn)


def _step(r: Replayer) -> None:
    s = r.step()
    if s and not s.ok:
        raise ValueError(f"{s.event_id} {s.note}")


@app.get("/api/state")
def get_state(request: Request, response: Response) -> dict:
    with session(request, response) as db:
        return state(db)


@app.get("/api/notice/{opp_id}")
def get_notice(opp_id: str, request: Request, response: Response) -> dict:
    """공고 하나의 원문과 이력. 불을 켜지 않은 공고를 열어 볼 때 쓴다."""
    with session(request, response) as db:
        j = db.current_judgment(opp_id)
        if j is None:
            raise HTTPException(404, "공고를 찾을 수 없습니다")
        return _card(db, j, datetime.fromisoformat(db.clock).date())


@app.post("/api/act")
def act(a: Act, request: Request, response: Response) -> dict:
    """버튼 하나를 처리하고, 새 화면 값과 판단이 달라진 공고를 함께 돌려준다."""
    with session(request, response) as db:
        return _act(db, a)


def _act(db: Ledger, a: Act) -> dict:
    r = Replayer(db, judge)
    p = r.pipeline
    run: dict[str, Callable[[], Any]] = {
        "step": lambda: _step(r),
        "play": lambda: list(r.play()),
        "reset": lambda: _reset(db, r),
        "dataset": lambda: _switch(db, a.dataset),
        "approve": lambda: p.approve_draft(a.draft_id, a.subject, a.body),
        "reject": lambda: p.reject_draft(a.draft_id),
        "exclude": lambda: p.exclude_once(_notice_id(db, a)),
        "restore": lambda: p.restore(_notice_id(db, a)),
        "rejudge": lambda: p.rejudge(_notice_id(db, a)),
        "block": lambda: _block(db, p, a),
        "inbox": lambda: _inbox(db, p, a),
        "profile": lambda: _profile(p, a),
    }
    if a.action in ("reset", "dataset"):  # 장부를 통째로 바꾸므로 판단이 달라진 공고를 따로 세지 않는다
        try:
            run[a.action]()
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        return {"judged": [], "state": state(db)}
    return _changes(db, run[a.action])


def _changes(db: Ledger, do: Callable[[], Any]) -> dict:
    """do 를 실행하고, 새 화면 값과 이번에 판단이 달라진 공고를 함께 돌려준다."""
    last = db.one("SELECT COALESCE(MAX(judgment_id), 0) AS n FROM judgments")["n"]
    before = {j["opp_id"]: j["decision"] for j in db.current_judgments()}
    try:
        do()
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    judged = db.all("SELECT * FROM judgments WHERE judgment_id>? ORDER BY judgment_id", last)
    return {
        # 이번 행동으로 새로 내린 판단. before 가 None 이면 처음 보는 공고다
        "judged": [
            {
                "opp_id": j["opp_id"],
                "title": db.notice(j["opp_id"]).title,
                "before": before.get(j["opp_id"]),
                "decision": j["decision"],
                "reason_code": j["reason_code"],
                "alert": j["alert"],
            }
            for j in judged
        ],
        "state": state(db),
    }


@app.post("/api/pdf")
async def upload_pdf(request: Request, response: Response) -> dict:
    """PDF 공고 한 건을 받는다. 글을 꺼내 붙여 넣은 공고와 똑같이 판단한다. 본문은 파일 그대로(application/pdf)."""
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > pdf.MAX_BYTES:
        raise HTTPException(413, "PDF는 10MB까지 올릴 수 있습니다")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > pdf.MAX_BYTES:
            raise HTTPException(413, "PDF는 10MB까지 올릴 수 있습니다")
    return await run_in_threadpool(_add_pdf, request, response, bytes(data))


def _add_pdf(request: Request, response: Response, data: bytes) -> dict:
    try:
        text = pdf.pdf_text(data)  # 장부를 잡기 전에 읽는다. 큰 파일을 읽는 동안 같은 사람의 다른 버튼이 막히지 않게
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    with session(request, response) as db:
        p = Replayer(db, judge).pipeline
        return _changes(db, lambda: _add_notice(db, p, pdf.title_of(text), text, "PDF 파일"))


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/phone", include_in_schema=False)
def phone() -> FileResponse:
    """PC 에서 휴대폰 틀 안에 실제 화면을 띄워 보는 쪽. 시연과 영상 녹화에 쓴다."""
    return FileResponse(WEB / "phone.html")


app.mount("/static", StaticFiles(directory=WEB), name="static")
