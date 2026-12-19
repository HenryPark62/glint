"""웹 화면용 서버. 실행: python -m glint web

접속한 사람마다 장부를 따로 만든다. 공개 주소에서 여러 명이 동시에 써도 서로의 프로필과 공고가 섞이지 않는다.
판단과 기록은 모두 pipeline 과 ledger 가 하고, 여기서는 화면에 필요한 값을 JSON 으로 옮기기만 한다.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import shutil
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterator, Literal, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import cv as cvlib
from . import ics
from . import ocr, pdf
from .judge import load_judge
from .judge.limit import VISITOR, with_daily_limit
from .ledger import Ledger
from .pipeline import Pipeline
from .replay import DATASETS as ALL_DATASETS
from .replay import PREBUILT, ROOT, SAMPLE_EVENTS, SAMPLE_PROFILE, Replayer, build_seed, event_files, seed_matches
from .schema import Notice, NoticePayload, Profile

log = logging.getLogger("glint.web")

EVENTS = os.environ.get("GLINT_EVENTS", str(SAMPLE_EVENTS))
PROFILE = os.environ.get("GLINT_PROFILE", str(SAMPLE_PROFILE))
# 화면에서 바꿔 볼 수 있는 공고 묶음: 이름, 이벤트 파일들, 프로필. 처음 온 사람은 첫 번째 것을 받는다.
# 없는 파일은 빼고 싣고, 하나도 없으면 그 묶음을 보여 주지 않는다
DATASETS = {
    "sample": (ALL_DATASETS["sample"][0], EVENTS, PROFILE),
    **{
        k: (label, tuple(str(f) for f in files), str(p))
        for k, (label, e, p) in ALL_DATASETS.items()
        if k != "sample" and (files := [f for f in event_files(e) if f.exists()])
    },
}
SESSIONS = Path(os.environ.get("GLINT_SESSIONS", ROOT / "var" / "sessions"))
WEB = ROOT / "web"
COOKIE = "glint_sid"
KEEP_SECONDS = 24 * 3600
MAX_SESSIONS = 300
# 첫 화면 인사에 쓰는 부르는 이름. 아직 계정이 없어서 접속자 장부의 meta(nickname)에 둔다.
# 판정 프로필(Profile)에는 넣지 않으므로 판정기는 이 이름을 받지 않는다. 로그인·회원 가입이 생기면 계정의 닉네임으로 옮긴다.
DEFAULT_NICKNAME = "란신"
NICKNAME_MAX = 20

app = FastAPI(title="Glimy", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1000)
# 공개 주소에서 모델 비용이 끝없이 늘지 않게 하루 모델 요청 수를 막는다 (서버 전체 GLINT_DAILY_REQUESTS, 접속자 한 명 GLINT_VISITOR_REQUESTS)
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
            # 없으면 키워드 규칙으로 채운다. 모델로 채우면 무료 서버가 깰 때마다 첫 방문자가 몇 분을 기다리고 비용도 든다.
            # 화면은 장부의 judge 값(seed_judge)을 보고 처음 받아 둔 공고를 누가 판단했는지 알린다
            build_seed(path, events, profile, getattr(judge, "fallback", judge), key)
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
    token = VISITOR.set(sid)  # 하루 모델 요청 한도를 접속자마다 센다
    try:
        with lock, Ledger(path) as db:  # 같은 사람이 버튼을 연달아 눌러도 하나씩 처리한다
            yield db
    finally:
        VISITOR.reset(token)


# --- 화면에 보낼 값 -----------------------------------------------------------------


def _original(db: Ledger, n: Notice, used: set[str]) -> list[dict]:
    """원문 전체를 순서대로 자른 조각. 판단에 쓰인 문장만 used 로 표시한다."""
    out, pos = [], 0
    for s in db.spans("notice", n.opp_id, n.version):
        out += [{"text": n.raw_text[pos : s.start], "used": False}, {"text": s.text, "used": s.span_id in used}]
        pos = s.end
    return [x for x in [*out, {"text": n.raw_text[pos:], "used": False}] if x["text"]]


def _card(db: Ledger, j: dict, today: date, mine: Optional[dict]) -> dict:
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
        "deadline_notes": [d for d in db.deadline_notes(n.opp_id) if d["date"] != (n.deadline and n.deadline.isoformat())],
        "similar": [db.notice(c).title for c in similar],
        "timeline": [{k: t[k] for k in ("at", "kind", "code", "text", "detail")} for t in db.timeline(n.opp_id)],
        # CV 를 넣어 두었으면 공고와 같은 주제·활동 유형이 나온 CV 줄. 판단에는 쓰지 않고 보여 주기만 한다
        "fit": cvlib.fit(mine, n.title, n.raw_text, n.category),
        # 캘린더 파일로 받을 수 있는지(/api/calendar/<opp_id>.ics). 알림·자격 확인 필요 공고에 날짜가 있을 때
        "calendar": _calendar_open(j["decision"], n, today),
        # 「이건 알려 줬어야 해요」로 옮긴 공고면 그때 고른 이유와 적은 말
        "missed": _missed(db, n.opp_id) if j["reason_code"] == "user_missed" else None,
    }


def _missed(db: Ledger, opp_id: str) -> Optional[dict]:
    a = db.last_action(opp_id, "missed")
    return a and {k: a["detail"].get(k) for k in ("why", "note", "was")}


def _calendar_open(decision: Optional[str], n: Notice, today: date) -> bool:
    end = n.deadline or (n.activity_period and n.activity_period.end)
    return decision in ("NOTIFY", "HOLD") and end is not None and end >= today


def state(db: Ledger) -> dict:
    today = datetime.fromisoformat(db.clock).date()
    r = Replayer(db, judge)
    total = db.one("SELECT COUNT(*) AS n FROM events WHERE origin='replay'")["n"]
    replies = r.waiting_replies()
    left, waiting = len(r.pending()), len(replies)
    # 승인한 문의의 회신이 있을 때만 받을 수 있다. 회신을 준비하지 않은 문의를 보내고 누르면 아무것도 오지 않는다
    ready = [e for e in replies if r.reply_ready(e)]
    sent = bool(ready)
    silent_now = {j["opp_id"] for j in db.current_judgments() if j["decision"] == "SILENT"}
    missable = {o for o in silent_now if r.pipeline.can_mark_missed(o)}
    mine = _cv(db)
    # 알렸다가 지원할 수 없게 된 공고는 조용히 지우지 않고 카드로 남긴다
    cards = [
        _card(db, j, today, mine)
        for j in db.current_judgments()
        if j["decision"] != "SILENT" or j["alert"] == "no_longer_available"
    ]
    silent = [
        {
            **{k: s[k] for k in ("judgment_id", "opp_id", "title", "source", "original", "reason_code", "reason", "at")},
            "quotes": [x["quote"] for x in s["evidence"]],
            # 「알림에서 제외한 공고」 칸의 흐린 포스터를 벽의 포스터와 같은 그림으로 그리려고 넣는다
            "category": getattr(db.notice(s["opp_id"]), "category", None),
            "can_restore": s["reason_code"] == "excluded_by_user" and s["opp_id"] in silent_now,
            # 「이건 알려 줬어야 해요」. 지금 그 공고를 알리지 않는 바로 그 판단일 때만(같은 활동의 다른 글에는 없음)
            "can_missed": s["opp_id"] in missable and s["affects_state"] == 1,
        }
        for s in db.silent_log()
    ]
    return {
        "clock": db.clock,
        "judge": judge.name,
        "limit": judge.usage() if hasattr(judge, "usage") else None,
        "reads_scans": hasattr(judge, "spend"),  # 스캔한 PDF 와 사진을 모델로 읽을 수 있는가(ocr.py)
        # 처음 받아 둔 장부를 판단한 판정기. 「처음부터 다시 보기」를 누르면 None
        "seed_judge": _meta_or_none(db, "judge"),
        "tracing": tracing(),
        "dataset": dataset_of(db),
        "datasets": {k: v[0] for k, v in DATASETS.items()},
        "replay": {
            "done": total - left,
            "total": total,
            "can_step": left > waiting or (waiting > 0 and sent),
            "waiting_reply": waiting > 0 and not sent,
            "only_replies": left == waiting,
            # 지금 회신이 올 수 있는 공고. 문의를 승인했고 그 문의의 회신을 준비해 둔 것만
            "reply_for": sorted({r.pipeline._reply_target(e)[1] for e in ready}),
            # 회신을 준비해 둔 공고. 문의를 승인하기 전에도 알 수 있어야 둘러보기가 회신이 오는 메일을 먼저 연다
            "reply_prepared_for": sorted({o for e in replies if (o := r.pipeline._reply_target(e)[1])}),
        },
        "week": db.week_arrivals(),
        "cards": cards,
        "silent": silent,
        "counts": screen_counts(cards, silent),
        "feed": feed(db),
        "profile": db.profile()[1].model_dump(mode="json"),
        "nickname": db.get_meta("nickname", DEFAULT_NICKNAME),
        # 이 장부에 이름을 저장한 적이 있는지. 없으면 화면이 브라우저에 적어 둔 이름을 한 번 되살려 보낸다(app.js)
        "nickname_saved": _saved_nickname(db) is not None,
        "cv": cvlib.summary(mine),
        # 「마감일 캘린더에 모두 넣기」에 들어갈 공고 수. /api/calendar.ics 와 같은 기준
        "calendar_count": sum(c["calendar"] for c in cards),
    }


# --- 활동 기록의 「판단 과정」 ----------------------------------------------------------
# 판정기가 장부(attempts.steps)에 남긴 단계를 화면에 보낼 만큼만 줄인다. 도구에 넘긴 인자와 읽은 글은 보내지 않는다.

# 오류 문장에 API 키처럼 보이는 글자가 섞여 와도 화면으로 내보내지 않는다
_SECRET = re.compile(r"(AIza[0-9A-Za-z_\-]{20,}|sk-[A-Za-z0-9_\-]{16,}|lsv2_[A-Za-z0-9_]{16,}|(?:key|token)=[^&\s]+)", re.I)


# 모델 서비스 쪽 오류(제공사 패키지의 예외)는 영어 원문 대신 이 말로 보여 준다. 위에서부터 처음 맞는 것
_SERVICE_CLASS = re.compile(r"Google|Anthropic|Model\w*Error|API\w*Error|RateLimit|Timeout|Connect|ServerError|Overloaded|Unavailable")
# 예외 이름이 낯설어도 제공사의 오류 문구가 있으면 모델 서비스 오류로 본다
_SERVICE_HINT = re.compile(r"Error calling model|RESOURCE_EXHAUSTED|UNAVAILABLE|DEADLINE_EXCEEDED|UNAUTHENTICATED|PERMISSION_DENIED")
_SERVICE_TEXT = [
    (re.compile(r"ContextOverflow|token limit|maximum number of tokens", re.I), "공고가 너무 길어 모델이 읽지 못했어요"),
    (re.compile(r"Refusal", re.I), "모델이 답하지 않겠다고 했어요"),
    (re.compile(r"RateLimit|RESOURCE_EXHAUSTED|\b429\b|quota", re.I), "모델 제공사의 요청 한도에 걸렸어요"),
    (re.compile(r"Timeout|timed out|DEADLINE_EXCEEDED|\b408\b", re.I), "모델이 제시간에 답하지 않았어요"),
    (re.compile(r"Authentication|PermissionDenied|UNAUTHENTICATED|PERMISSION_DENIED|API key|\b40[13]\b", re.I), "모델 키를 확인하지 못했어요"),
    (re.compile(r"NotFound|NOT_FOUND|\b404\b", re.I), "모델 ID를 찾지 못했어요"),
    (re.compile(r"Connect", re.I), "모델 서버에 연결하지 못했어요"),
]


def _problem(text: Any) -> str:
    # 판정기 예외는 「RuntimeError: 모델 요청 상한…」처럼 저장된다. 화면에는 뒤의 설명만 쓴다
    text = _SECRET.sub("•••", str(text))
    name = re.match(r"^([A-Za-z_][\w.]*): ", text)
    if name and (_SERVICE_CLASS.search(name.group(1)) or _SERVICE_HINT.search(text)):
        return next((say for rx, say in _SERVICE_TEXT if rx.search(text)), "모델 서버에 오류가 났어요")
    text = re.sub(r"^[A-Za-z_][\w.]*(?:Error|Exception|Timeout\w*): ", "", text)
    return text if len(text) <= 160 else text[:159] + "…"


def _step_view(s: Any) -> dict:
    if not isinstance(s, dict):
        return {"type": "other"}
    kind = s.get("type")
    if kind == "rules":
        return {"type": "rules", "result": str(s.get("result"))[:40]}
    if kind == "model_request":
        return {"type": "model_request"}
    if kind == "tool":
        view = {"type": "tool", "name": str(s.get("name"))[:40], "ok": bool(s.get("ok"))}
        return view if view["ok"] else {**view, "refused": _problem(s.get("refused") or "")}
    if kind == "answer":
        return {"type": "answer", "decision": s.get("decision"), "reason_code": s.get("reason_code")}
    if kind == "instead":  # 모델 대신 키워드 규칙이 판단했다(judge/limit.py 의 instead). why: error | paused | limit | visitor
        why = s.get("why")
        return {"type": "instead", "why": why if why in ("error", "paused", "limit", "visitor") else "error"}
    return {"type": "other"}


RUN_ID = re.compile(r"[\w-]{1,64}")


def judge_trail(runs: list[dict]) -> Optional[dict]:
    """판단 하나에 판정기를 부른 시도들. 시도마다 거친 단계와 근거 검증 결과, 전체 모델 요청 수와 토큰.

    steps 가 없는 시도(임시 키워드 규칙)는 steps 를 None 으로 둔다. 화면은 그때 「규칙으로 판단」 한 줄만 쓴다.
    run_id 는 LangSmith 추적과 장부를 잇는 ID 다. 화면에서 복사해 LangSmith 에서 그 시도를 찾는다. 모양이 맞지 않으면 보내지 않는다.
    """
    if not runs:
        return None
    tries, requests = [], 0
    for a in runs:
        steps = a["steps"] if isinstance(a.get("steps"), list) else None
        requests += sum(1 for s in steps or [] if isinstance(s, dict) and s.get("type") == "model_request")
        tries.append({
            "judge": a["judge"],
            "ok": bool(a["ok"]),
            "answered": a["result"] is not None,  # 답을 받았는가. 없으면 판정 중에 오류가 났다
            "steps": None if steps is None else [_step_view(s) for s in steps],
            "problem": _problem(a["errors"][0]) if a["errors"] else None,
            "run_id": a["run_id"] if isinstance(a.get("run_id"), str) and RUN_ID.fullmatch(a["run_id"]) else None,
        })
    tokens = [a[k] for a in runs for k in ("input_tokens", "output_tokens") if a[k] is not None]
    model = next((a["model"] for a in reversed(runs) if a["model"] and a["model"] != "rules"), None)
    return {
        "judge": runs[-1]["judge"],
        "model": model,
        "requests": requests,
        "tokens": sum(tokens) if tokens else None,
        "ms": sum(a["elapsed_ms"] or 0 for a in runs),
        "tries": tries,
    }


def feed(db: Ledger) -> list[dict]:
    """활동 기록. 판정기가 판단한 줄에는 「판단 과정」(how)을, 알린 줄에는 바로 알릴지 묶어 알릴지(delivery)를 붙인다."""
    rows = db.feed()
    runs = db.judge_runs(r["event_id"] for r in rows if r["kind"] == "judgment")
    for r in rows:
        if r["kind"] == "judgment":
            r["how"] = judge_trail(runs.get((r["event_id"], r["opp_id"]), []))
        r["delivery"], r["bundle_at"] = delivery(db, r)
    return rows


URGENT_DAYS = 3  # 마감까지 이만큼 남았으면 묶지 않고 바로 알린다. 마감 임박 알림(reminders)과 같은 기준
BUNDLE_HOUR = 9  # 하루 한 번 묶음 알림을 보내는 시각
URGENT_ALERTS = {"confirmed", "changed", "no_longer_available"}  # 회신으로 확인됨, 마감·자격이 바뀜, 이제 지원할 수 없음
BY_USER = {"profile_change", "user_action"}


def delivery(db: Ledger, r: dict) -> tuple[Optional[str], Optional[str]]:
    """휴대폰 알림을 보낸다면 언제 보낼지. (instant | digest | None, 묶음을 보내는 시각).

    급한 것(마감 3일 이내, 회신으로 바뀐 판단, 마감 변경, 이제 지원할 수 없게 된 공고, 마감 임박 알림)은 바로,
    나머지 새 알림과 자격 확인 필요는 다음 오전 9시 묶음에 넣는다. 알리지 않은 판단과
    사용자가 화면에서 직접 한 일(프로필 변경, 붙여 넣은 글, 제외 등)은 알림을 보낼 필요가 없다(None).
    실제로 휴대폰 알림을 보내지는 않는다. 화면이 활동 기록에 어떻게 나눠 보낼지를 보여 줄 뿐이다.
    """
    if r["kind"] == "reminder":
        return "instant", None
    if r["kind"] != "judgment" or not r["alert"] or r["trigger"] in BY_USER or r["source"] in USER_SOURCES:
        return None, None
    if r["alert"] in URGENT_ALERTS or r["trigger"] == "organizer_reply":
        return "instant", None
    at = datetime.fromisoformat(r["at"])
    n = db.notice(r["opp_id"])
    if n and n.deadline and (n.deadline - at.date()).days <= URGENT_DAYS:
        return "instant", None
    bundle = at.replace(hour=BUNDLE_HOUR, minute=0, second=0, microsecond=0)
    if at >= bundle:
        bundle += timedelta(days=1)
    return "digest", bundle.isoformat(timespec="minutes")


def screen_counts(cards: list[dict], silent: list[dict]) -> dict:
    """맨 위 인사의 건수. 공고가 도착했을 때의 판단이 아니라 지금 화면에 보이는 것을 센다.

    알림·보류는 벽에 걸린 카드(마감 전), 침묵은 「알림에서 제외한 공고」 칸의 항목 수다. app.js 의 renderWall 과 같은 기준이다.
    정정 공고는 원래 공고와 카드 하나로 합쳐지고, 회신·제외·프로필 변경으로 판단이 바뀌면 바로 따라 바뀐다.
    """
    wall = [c for c in cards if c["days_left"] is None or c["days_left"] >= 0]
    return {
        "NOTIFY": sum(c["decision"] == "NOTIFY" for c in wall),
        "HOLD": sum(c["decision"] == "HOLD" for c in wall),
        "SILENT": len(silent),
        "FAILED": sum(c["decision"] is None for c in wall),
    }


# --- 요청 ------------------------------------------------------------------------


class Act(BaseModel):
    """화면의 버튼 하나. action 마다 필요한 값이 다르다."""

    model_config = ConfigDict(extra="forbid")

    action: Literal[
        "step", "play", "reset", "dataset", "approve", "reject", "exclude", "restore", "rejudge", "block", "inbox", "profile",
        "nickname", "cv_clear", "missed", "missed_undo",
    ]
    dataset: Optional[str] = Field(None, max_length=20)
    opp_id: Optional[str] = Field(None, max_length=40)
    draft_id: Optional[int] = None
    subject: Optional[str] = Field(None, max_length=300)
    body: Optional[str] = Field(None, max_length=5000)
    title: Optional[str] = Field(None, max_length=200)
    text: Optional[str] = Field(None, max_length=20000)
    profile: Optional[Profile] = None
    nickname: Optional[str] = Field(None, max_length=60)  # 앞뒤 공백을 지운 뒤 NICKNAME_MAX 자까지
    why: Optional[Literal["eligible", "interested", "schedule", "other"]] = None  # 「이건 알려 줬어야 해요」의 이유
    note: Optional[str] = Field(None, max_length=400)  # 그때 더 적은 말. 공백을 줄인 뒤 MISSED_NOTE_MAX 자까지


def _notice_id(db: Ledger, a: Act) -> str:
    if not a.opp_id or db.notice(a.opp_id) is None:
        raise ValueError("공고를 찾을 수 없어요")
    return a.opp_id


INBOX_LIMIT = 30


# 사용자가 화면에서 넣은 공고의 출처(붙여 넣은 글, 글자가 든 PDF, 글자를 모델로 읽은 스캔본과 사진)
USER_SOURCES = ("수신함", "PDF 파일", "스캔한 PDF", "포스터 사진")


def _add_notice(db: Ledger, p: Pipeline, title: str, text: str, source: str) -> None:
    if db.one("SELECT COUNT(*) AS n FROM events WHERE origin='inbox'")["n"] >= INBOX_LIMIT:
        raise ValueError(f"체험판에서는 공고를 {INBOX_LIMIT}건까지 넣을 수 있어요")
    p.add_to_inbox(NoticePayload(title=title, raw_text=text, source=source))


def _inbox(db: Ledger, p: Pipeline, a: Act) -> None:
    if not (a.title or "").strip() or not (a.text or "").strip():
        raise ValueError("공고 제목과 원문을 모두 입력해 주세요")
    _add_notice(db, p, a.title.strip(), a.text, "수신함")


# 부르는 이름에 쓸 수 없는 글자: 제어 문자와, 글자 방향을 몰래 바꾸는 보이지 않는 문자
_NOT_PLAIN = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")


def clean_nickname(raw: str) -> str:
    """부르는 이름을 다듬는다. 빈 이름도 된다(인사에서 이름을 빼고 부른다)."""
    name = re.sub(r"\s+", " ", raw).strip()
    if _NOT_PLAIN.search(name):
        raise ValueError("부르는 이름에는 보통 글자만 쓸 수 있어요")
    if len(name) > NICKNAME_MAX:
        raise ValueError(f"부르는 이름은 {NICKNAME_MAX}자까지 쓸 수 있어요")
    return name


def tracing() -> bool:
    """LangSmith 추적이 켜져 있는가. 꺼져 있으면 실행 ID는 장부에만 있고 LangSmith 에는 올라가지 않는다. 키 값은 보지 않는다."""
    on = (os.environ.get("LANGSMITH_TRACING") or os.environ.get("LANGCHAIN_TRACING_V2") or "").strip().lower() == "true"
    return on and bool(os.environ.get("LANGSMITH_API_KEY") or os.environ.get("LANGCHAIN_API_KEY"))


def _meta_or_none(db: Ledger, key: str) -> Optional[str]:
    r = db.one("SELECT value FROM meta WHERE key=?", key)
    return r["value"] if r else None


def _saved_nickname(db: Ledger) -> Optional[str]:
    return _meta_or_none(db, "nickname")


# --- CV -------------------------------------------------------------------------
# CV 는 접속자 장부의 meta(cv)에 개인 정보를 지운 줄만 둔다. 판정 프로필이 아니므로 판정기에는 가지 않고, 모델도 부르지 않는다.

CV_EMPTY = "CV에서 학력이나 경험을 찾지 못했어요. 학력과 활동이 적힌 CV를 넣어 주세요."


def _cv(db: Ledger) -> Optional[dict]:
    return cvlib.stored(db.get_meta("cv"))


def _clear_cv(db: Ledger) -> None:
    with db.tx():
        db.conn.execute("DELETE FROM meta WHERE key='cv'")


def _save_cv(db: Ledger, text: str) -> dict:
    """CV 를 읽어 장부에 두고, 프로필에 넣을 만한 값을 돌려준다. 프로필은 사용자가 고른 뒤 저장한다."""
    found = cvlib.read(text, datetime.fromisoformat(db.clock).date())
    if not found["suggest"] and not found["experiences"]:
        raise HTTPException(400, CV_EMPTY)
    with db.tx():
        db.set_meta("cv", cvlib.keep(found, db.clock))
    return {
        "judged": [],
        "state": state(db),
        "found": {k: found[k] for k in ("lines", "hidden", "suggest")} | {"experiences": len(found["experiences"])},
    }


def _set_nickname(db: Ledger, raw: Optional[str]) -> None:
    """부르는 이름만 저장한다. 판정 프로필과 따로 두므로 판정기에는 가지 않고, 다시 판단할 공고도 없다."""
    if raw is None:
        raise ValueError("부르는 이름을 입력해 주세요")
    name = clean_nickname(raw)
    with db.tx():
        db.set_meta("nickname", name)


def _profile(db: Ledger, p: Pipeline, a: Act) -> None:
    if a.profile is None:
        raise ValueError("프로필을 입력해 주세요")
    if any(x.end < x.start for x in a.profile.unavailable_periods):
        raise ValueError("참여할 수 없는 기간의 끝 날짜가 시작 날짜보다 빨라요")
    if a.nickname is not None:  # 이름이 잘못됐으면 여기서 멈추고 프로필도 저장하지 않는다
        _set_nickname(db, a.nickname)
    p.update_profile(a.profile)


def _block(db: Ledger, p: Pipeline, a: Act) -> None:
    category = db.notice(_notice_id(db, a)).category
    if not category:
        raise ValueError("유형이 없는 공고예요")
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
        raise ValueError("없는 공고 묶음이에요")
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
            raise HTTPException(404, "공고를 찾을 수 없어요")
        return _card(db, j, datetime.fromisoformat(db.clock).date(), _cv(db))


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
        "profile": lambda: _profile(db, p, a),
        "nickname": lambda: _set_nickname(db, a.nickname),
        "cv_clear": lambda: _clear_cv(db),
        "missed": lambda: p.mark_missed(_notice_id(db, a), a.why or "", a.note),
        "missed_undo": lambda: p.undo_missed(_notice_id(db, a)),
    }
    if a.action in ("reset", "dataset"):  # 장부를 통째로 바꾸므로 판단이 달라진 공고를 따로 세지 않는다
        # 부르는 이름과 넣어 둔 CV 는 장부를 바꿔도 그대로 둔다
        kept = {k: v for k in ("nickname", "cv") if (v := _meta_or_none(db, k)) is not None}
        try:
            run[a.action]()
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        if kept:
            with db.tx():
                for k, v in kept.items():
                    db.set_meta(k, v)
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
    """PDF 나 포스터 사진 공고 한 건을 받는다. 글을 꺼내 붙여 넣은 공고와 똑같이 판단한다. 본문은 파일 그대로.
    글자가 든 PDF 는 모델 없이 읽고, 스캔한 PDF 와 사진은 모델이 글자를 읽는다(ocr.py, 하루 한도에 1회로 셈)."""
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > pdf.MAX_BYTES:
        raise HTTPException(413, "PDF와 사진은 10MB까지 올릴 수 있어요")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > pdf.MAX_BYTES:
            raise HTTPException(413, "PDF와 사진은 10MB까지 올릴 수 있어요")
    return await run_in_threadpool(_add_pdf, request, response, bytes(data))


def _add_pdf(request: Request, response: Response, data: bytes) -> dict:
    mime = ocr.image_type(data)
    text, source = None, "포스터 사진"
    if mime is None:
        try:
            text, source = pdf.pdf_text(data), "PDF 파일"  # 장부를 잡기 전에 읽는다. 큰 파일을 읽는 동안 같은 사람의 다른 버튼이 막히지 않게
        except ValueError as e:
            if str(e) == pdf.NOT_PDF:
                raise HTTPException(400, "PDF나 사진(PNG, JPG) 파일만 올릴 수 있어요.") from e
            if str(e) != pdf.EMPTY:
                raise HTTPException(400, str(e)) from e
            mime, source = ocr.PDF, "스캔한 PDF"
    with session(request, response) as db:
        if text is None:
            text = _read_scan(data, mime)  # 접속자 한도를 세도록 세션 안에서 부른다
        p = Replayer(db, judge).pipeline
        out = _changes(db, lambda: _add_notice(db, p, pdf.title_of(text), text, source))
        out["read_by_model"] = source in ("스캔한 PDF", "포스터 사진")
        return out


def _read_scan(data: bytes, mime: str) -> str:
    """스캔한 PDF 나 사진의 글을 모델로 읽는다. 읽지 못하면 사용자에게 보일 문장을 담아 HTTPException 을 낸다."""
    if not hasattr(judge, "spend"):  # 키워드 규칙만 쓰는 서버
        raise HTTPException(400, pdf.EMPTY if mime == ocr.PDF else ocr.NO_MODEL_IMAGE)
    try:
        text, why = judge.spend(lambda: ocr.transcribe(data, mime))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        log.warning("스캔 읽기 실패: %s", type(e).__name__)
        raise HTTPException(400, ocr.FAILED) from e
    if why:
        raise HTTPException(400, ocr.PAUSED if why == "paused" else ocr.LIMIT)
    return text


class CvIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(..., max_length=cvlib.MAX_CHARS)


@app.post("/api/cv")
def post_cv(c: CvIn, request: Request, response: Response) -> dict:
    """붙여 넣은 CV 를 읽는다."""
    if len(re.sub(r"\s", "", c.text)) < 10:
        raise HTTPException(400, "CV 내용을 붙여 넣어 주세요.")
    with session(request, response) as db:
        return _save_cv(db, c.text)


@app.post("/api/cv/pdf")
async def post_cv_pdf(request: Request, response: Response) -> dict:
    """PDF 로 받은 CV 를 읽는다. 본문은 파일 그대로(application/pdf)."""
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > pdf.MAX_BYTES:
        raise HTTPException(413, "PDF는 10MB까지 올릴 수 있어요")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > pdf.MAX_BYTES:
            raise HTTPException(413, "PDF는 10MB까지 올릴 수 있어요")
    return await run_in_threadpool(_cv_pdf, request, response, bytes(data))


def _cv_pdf(request: Request, response: Response, data: bytes) -> dict:
    try:
        text = pdf.pdf_text(data)
    except ValueError as e:
        msg = "PDF에서 글자를 찾지 못했어요. 스캔한 PDF는 아직 읽지 못해요. CV 글을 붙여 넣어 주세요." if str(e) == pdf.EMPTY else str(e)
        raise HTTPException(400, msg) from e
    with session(request, response) as db:
        return _save_cv(db, text)


@app.get("/api/outline/{opp_id}")
def get_outline(opp_id: str, request: Request, response: Response) -> dict:
    """공고 하나의 지원서 뼈대. 문장은 쓰지 않고, 공고 줄과 CV 줄을 「쓸 거리」로 짝지어 준다."""
    with session(request, response) as db:
        n = db.notice(opp_id) if db.current_judgment(opp_id) else None
        if n is None:
            raise HTTPException(404, "공고를 찾을 수 없어요")
        return cvlib.outline(_cv(db), n.title, n.raw_text, n.category)


def _calendar_events(db: Ledger, opp_id: str) -> Optional[tuple[Notice, list[str]]]:
    """캘린더에 넣을 공고 하나의 일정. 알림·자격 확인 필요 공고만 넣는다. 그 밖이면 None."""
    j = db.current_judgment(opp_id)
    if not j or j["decision"] not in ("NOTIFY", "HOLD"):
        return None
    n = db.notice(opp_id)
    url = n.url if n.url and n.url.startswith(("https://", "http://")) else None
    others = [d for d in db.deadline_notes(opp_id) if d["date"] != (n.deadline and n.deadline.isoformat())]
    todo = [x["label"] for x in j["next_action"].get("checklist", [])]
    return n, ics.events(n, j["decision"], j["reason"], todo, url, others)


def _calendar_response(body: str, name: str, response: Response) -> Response:
    out = Response(body, media_type="text/calendar; charset=utf-8",
                   headers={"Content-Disposition": ics.filename_header(name), "Cache-Control": "no-store"})
    for k, v in response.headers.items():  # 처음 온 사람이면 session() 이 붙인 쿠키
        if k == "set-cookie":
            out.headers.append(k, v)
    return out


@app.get("/api/calendar.ics")
def get_calendar_all(request: Request, response: Response) -> Response:
    """아직 마감 전인 알림·자격 확인 필요 공고를 한 파일로. 지난 공고는 넣지 않는다."""
    with session(request, response) as db:
        today = datetime.fromisoformat(db.clock).date()
        vevents: list[str] = []
        for j in db.current_judgments():
            if not _calendar_open(j["decision"], db.notice(j["opp_id"]), today):
                continue
            got = _calendar_events(db, j["opp_id"])
            if got:
                vevents += got[1]
        if not vevents:
            raise HTTPException(404, "캘린더에 넣을 공고가 없어요")
        return _calendar_response(ics.calendar(vevents), "Glimy 마감일 모음", response)


@app.get("/api/calendar/{opp_id}.ics")
def get_calendar(opp_id: str, request: Request, response: Response) -> Response:
    """공고 하나의 마감일과 활동 기간. 휴대폰에서 열면 캘린더 앱이 받아 준다."""
    with session(request, response) as db:
        got = _calendar_events(db, opp_id) if db.one("SELECT 1 AS x FROM notices WHERE opp_id=?", opp_id) else None
        if got is None:
            raise HTTPException(404, "캘린더에 넣을 수 있는 공고가 아니에요")
        n, vevents = got
        if not vevents:
            raise HTTPException(404, "공고에 마감일이나 활동 기간이 없어요")
        return _calendar_response(ics.calendar(vevents), n.title, response)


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
