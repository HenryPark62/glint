"""하루 모델 요청 한도: 서버 전체 한도와 접속자(브라우저) 한 명의 한도.

공개 주소에서는 누구나 공고를 붙여 넣고 프로필을 바꿀 수 있다. 그때마다 모델을 부르면 비용에 끝이 없으므로,
하루(한국 시각) 모델 요청 수가 한도에 닿으면 그날 남은 판정은 키워드 규칙이 대신한다.
한 사람이 하루치를 다 쓰지 못하게 접속자마다 따로도 센다(GLINT_VISITOR_REQUESTS). 접속자는 화면 쪽이 VISITOR 에 적어 준다.
접속자별 사용량은 메모리에만 두므로 서버를 다시 켜면 0부터 센다.

모델 서비스 쪽 오류(요청 한도 초과·시간 초과·연결 실패·서버 오류·키 문제)가 나면 잠깐(PAUSE_SECONDS) 모델을 부르지 않고
키워드 규칙이 판단한다. 시간 초과는 공고 하나에 GLINT_TIMEOUT(60초)씩 걸리므로, 계속 부르면 화면이 몇 분씩 멈춘다.
키워드 규칙이 대신 판단한 시도에는 steps 에 {"type": "instead", "why": ...} 한 줄을 남겨 화면이 이유를 알 수 있게 한다.

세는 단위는 판정기가 보고한 모델 요청(steps 의 model_request) 수다. 규칙만으로 끝난 판정은 0회로 센다.
사용량은 파일에 적어 서버를 다시 켜도 이어지지만, Render 무료 서버처럼 잠들 때 디스크가 비는 곳에서는 깨어날 때 0부터 다시 센다.
그래서 제공사 콘솔의 사용 한도도 함께 걸어 둔다.
"""

from __future__ import annotations

import json
import math
import os
import re
import threading
import time
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from . import JudgeRun

KST = timezone(timedelta(hours=9))
DEFAULT_REQUESTS = 200  # 판정 한 건에 보통 2회. 하루 공고 100건쯤
DEFAULT_VISITOR_REQUESTS = 40  # 접속자 한 명. 시연 예제를 처음부터 끝까지 따라가면 30회쯤
PAUSE_SECONDS = 120  # 모델 서비스 오류 뒤 이만큼은 모델을 부르지 않는다

# 지금 판정을 부른 접속자(화면의 쿠키 값). 화면 밖(명령줄, 미리 판정)에서는 None 이라 접속자 한도를 세지 않는다
VISITOR: ContextVar[Optional[str]] = ContextVar("glint_visitor", default=None)


def _today() -> str:
    return datetime.now(KST).date().isoformat()


# 모델 서비스 쪽 오류로 보는 HTTP 상태: 키·권한·모델 ID·시간 초과·요청 한도, 그리고 5xx
_SERVICE_STATUS = {401, 403, 404, 408, 429}
_SERVICE_NAME = re.compile(r"RateLimit|Timeout|Connect|Overloaded|Unavailable|ModelAPIError|ModelAuthenticationError|"
                           r"ModelPermissionDeniedError|ModelNotFoundError|ServerError|InternalServer")


def service_error(e: BaseException) -> bool:
    """모델 서비스 쪽 오류(요청 한도 초과·시간 초과·연결 실패·서버 오류·키 문제)인가.

    이런 오류는 바로 다시 불러도 같은 결과라 다시 시도하지 않는다. 판정기의 답 검사(구조화된 답 없음, 인용문 없음,
    요청 상한)는 여기에 들지 않는다. 그런 오류는 근거 검증 실패와 같이 한 번 더 시도한다.
    제공사 패키지를 불러오지 않고 예외 이름과 상태 코드로 가린다. 감싼 예외는 원인(__cause__)까지 따라간다.
    """
    seen: set[int] = set()
    cur: Optional[BaseException] = e
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, (TimeoutError, ConnectionError)):
            return True
        if any(_SERVICE_NAME.search(c.__name__) for c in type(cur).__mro__):
            return True
        status = getattr(cur, "status_code", None)
        if not isinstance(status, int) and type(cur).__module__.startswith("google"):
            status = getattr(cur, "code", None)
        if isinstance(status, int) and (status in _SERVICE_STATUS or 500 <= status < 600):
            return True
        cur = cur.__cause__ or cur.__context__
    return False


def instead(run: Any, why: str) -> Any:
    """키워드 규칙이 모델 대신 판단한 결과에 그 이유를 남긴다. why: error | paused | limit | visitor."""
    if isinstance(run, JudgeRun) and run.steps is None:
        return run.model_copy(update={"steps": [{"type": "instead", "why": why}]})
    return run


def _requests(run: Any) -> int:
    """판정 1회에 쓴 모델 요청 수. 단계 기록이 없는 판정기는 1회로 본다."""
    steps = getattr(run, "steps", None) if not isinstance(run, dict) else run.get("steps")
    if steps is None:
        return 1
    return sum(1 for s in steps if isinstance(s, dict) and s.get("type") == "model_request")


class DailyLimit:
    """판정기를 감싼다. 한도 안에서는 inner, 서버 한도나 지금 접속자의 한도를 넘으면 fallback 이 판단한다."""

    def __init__(self, inner: Any, fallback: Any, limit: int, path: Optional[Path] = None, today: Callable[[], str] = _today,
                 per_visitor: Optional[int] = None, pause: float = PAUSE_SECONDS, clock: Callable[[], float] = time.monotonic):
        self.inner, self.fallback, self.limit, self.path, self.today = inner, fallback, limit, path, today
        self.per_visitor, self.pause, self.clock = per_visitor, pause, clock
        self._paused_until = 0.0
        self._lock = threading.Lock()
        self._day, self._used = self._load()
        self._visitors: dict[str, int] = {}

    @property
    def name(self) -> str:
        return self.fallback.name if self._why() else self.inner.name

    @property
    def reached(self) -> bool:
        """서버 전체 한도에 닿았는가."""
        with self._lock:
            self._roll()
            return self._used >= self.limit

    @property
    def visitor_reached(self) -> bool:
        """지금 접속자가 자기 한도에 닿았는가. 접속자를 모르거나 접속자 한도가 없으면 False."""
        who = VISITOR.get()
        if self.per_visitor is None or who is None:
            return False
        with self._lock:
            self._roll()
            return self._visitors.get(who, 0) >= self.per_visitor

    @property
    def paused(self) -> float:
        """모델 서비스 오류 뒤 모델을 부르지 않는 남은 시간(초). 멈추지 않았으면 0."""
        return max(0.0, self._paused_until - self.clock())

    def _why(self) -> Optional[str]:
        """지금 키워드 규칙이 대신 판단해야 하는 이유. 모델을 불러도 되면 None."""
        return "limit" if self.reached else "visitor" if self.visitor_reached else "paused" if self.paused else None

    def usage(self) -> dict:
        with self._lock:
            self._roll()
            out: dict[str, Any] = {"used": self._used, "limit": self.limit, "reached": self._used >= self.limit}
            who = VISITOR.get()
            if self.per_visitor is not None and who is not None:
                mine = self._visitors.get(who, 0)
                out["visitor"] = {"used": mine, "limit": self.per_visitor, "reached": mine >= self.per_visitor}
        left = self.paused
        if left:
            out["paused"] = math.ceil(left)
        return out

    def judge(self, ctx: Any, reader: Any, feedback: list[str]) -> Any:
        why = self._why()
        if why:
            return instead(self.fallback.judge(ctx, reader, feedback), why)
        try:
            run = self.inner.judge(ctx, reader, feedback)
        except Exception as e:  # 실패한 시도도 그때까지 보낸 요청만큼 비용이 든다
            self._add(_requests(getattr(e, "judge_trace", None) or {"steps": []}))
            if service_error(e):
                self._paused_until = self.clock() + self.pause
            raise
        self._add(_requests(run))
        return run

    def spend(self, call: Callable[[], Any]) -> tuple[Any, Optional[str]]:
        """판정 밖에서 모델을 한 번 부른다(스캔한 공고 읽기, ocr.py). 판정과 같은 한도로 1회를 센다.
        한도에 닿았거나 오류 뒤 멈춘 동안이면 부르지 않고 (None, 이유)를, 불렀으면 (결과, None)을 돌려준다."""
        why = self._why()
        if why:
            return None, why
        try:
            out = call()
        except Exception as e:  # 실패한 요청도 비용이 든다
            self._add(1)
            if service_error(e):
                self._paused_until = self.clock() + self.pause
            raise
        self._add(1)
        return out, None

    # --- 사용량 ---

    def _roll(self) -> None:
        if self._day != self.today():
            self._day, self._used = self.today(), 0
            self._visitors.clear()

    def _add(self, n: int) -> None:
        who = VISITOR.get()
        with self._lock:
            self._roll()
            self._used += n
            if who is not None:
                self._visitors[who] = self._visitors.get(who, 0) + n
            self._save()

    def _load(self) -> tuple[str, int]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8")) if self.path else {}
        except (OSError, ValueError):
            data = {}
        if data.get("day") == self.today():
            return data["day"], int(data.get("requests", 0))
        return self.today(), 0

    def _save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"day": self._day, "requests": self._used}), encoding="utf-8")
        except OSError:
            pass  # 기록을 못 남겨도 메모리의 사용량으로 계속 막는다


def with_daily_limit(judge: Any, path: Optional[Path] = None) -> Any:
    """키워드 규칙 판정기는 비용이 없으므로 그대로 둔다. 한도는 환경 변수 GLINT_DAILY_REQUESTS(서버 전체)와
    GLINT_VISITOR_REQUESTS(접속자 한 명)."""
    if judge.name == "stub":
        return judge
    from .stub import RuleStubJudge

    limit = int(os.environ.get("GLINT_DAILY_REQUESTS", DEFAULT_REQUESTS))
    per_visitor = int(os.environ.get("GLINT_VISITOR_REQUESTS", DEFAULT_VISITOR_REQUESTS))
    return DailyLimit(judge, RuleStubJudge(), limit, path, per_visitor=per_visitor)
