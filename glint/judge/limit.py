"""서버 전체의 하루 모델 요청 한도.

공개 주소에서는 누구나 공고를 붙여 넣고 프로필을 바꿀 수 있다. 그때마다 모델을 부르면 비용에 끝이 없으므로,
하루(한국 시각) 모델 요청 수가 한도에 닿으면 그날 남은 판정은 키워드 규칙이 대신한다.

세는 단위는 판정기가 보고한 모델 요청(steps 의 model_request) 수다. 규칙만으로 끝난 판정은 0회로 센다.
사용량은 파일에 적어 서버를 다시 켜도 이어지지만, Render 무료 서버처럼 잠들 때 디스크가 비는 곳에서는 깨어날 때 0부터 다시 센다.
그래서 제공사 콘솔의 사용 한도도 함께 걸어 둔다.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

KST = timezone(timedelta(hours=9))
DEFAULT_REQUESTS = 200  # 판정 한 건에 보통 2회. 하루 공고 100건쯤


def _today() -> str:
    return datetime.now(KST).date().isoformat()


def _requests(run: Any) -> int:
    """판정 1회에 쓴 모델 요청 수. 단계 기록이 없는 판정기는 1회로 본다."""
    steps = getattr(run, "steps", None) if not isinstance(run, dict) else run.get("steps")
    if steps is None:
        return 1
    return sum(1 for s in steps if isinstance(s, dict) and s.get("type") == "model_request")


class DailyLimit:
    """판정기를 감싼다. 한도 안에서는 inner, 한도를 넘으면 fallback 이 판단한다."""

    def __init__(self, inner: Any, fallback: Any, limit: int, path: Optional[Path] = None, today: Callable[[], str] = _today):
        self.inner, self.fallback, self.limit, self.path, self.today = inner, fallback, limit, path, today
        self._lock = threading.Lock()
        self._day, self._used = self._load()

    @property
    def name(self) -> str:
        return self.fallback.name if self.reached else self.inner.name

    @property
    def reached(self) -> bool:
        with self._lock:
            self._roll()
            return self._used >= self.limit

    def usage(self) -> dict:
        with self._lock:
            self._roll()
            return {"used": self._used, "limit": self.limit, "reached": self._used >= self.limit}

    def judge(self, ctx: Any, reader: Any, feedback: list[str]) -> Any:
        if self.reached:
            return self.fallback.judge(ctx, reader, feedback)
        try:
            run = self.inner.judge(ctx, reader, feedback)
        except Exception as e:  # 실패한 시도도 그때까지 보낸 요청만큼 비용이 든다
            self._add(_requests(getattr(e, "judge_trace", None) or {"steps": []}))
            raise
        self._add(_requests(run))
        return run

    # --- 사용량 ---

    def _roll(self) -> None:
        if self._day != self.today():
            self._day, self._used = self.today(), 0

    def _add(self, n: int) -> None:
        with self._lock:
            self._roll()
            self._used += n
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
    """키워드 규칙 판정기는 비용이 없으므로 그대로 둔다. 한도는 환경 변수 GLINT_DAILY_REQUESTS."""
    if judge.name == "stub":
        return judge
    from .stub import RuleStubJudge

    limit = int(os.environ.get("GLINT_DAILY_REQUESTS", DEFAULT_REQUESTS))
    return DailyLimit(judge, RuleStubJudge(), limit, path)
