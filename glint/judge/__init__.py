"""판정기 연결부. 환경 변수 GLINT_JUDGE 로 구현을 고른다.

  GLINT_JUDGE=stub                             임시 규칙 판정기(기본값)
  GLINT_JUDGE=glint.judge.deep_agent:build     build() 가 Judge 를 돌려주는 모듈
"""

from __future__ import annotations

import importlib
import os
from typing import Optional, Protocol

from pydantic import BaseModel

from ..ledger import LedgerReader
from ..schema import JudgeContext, JudgeResult


class JudgeRun(BaseModel):
    """판정 1회의 결과와 추적 정보. run_id 는 LangSmith run 과 장부를 잇는다."""

    result: JudgeResult
    run_id: Optional[str] = None
    model: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    # 판정기가 수행한 단계(규칙 검사·모델 요청·도구 호출·최종 답)를 일어난 순서대로. 읽은 내용은 넣지 않는다
    steps: Optional[list[dict]] = None


class Judge(Protocol):
    name: str

    def judge(self, ctx: JudgeContext, reader: LedgerReader, feedback: list[str]) -> JudgeRun:
        """feedback 은 직전 시도의 근거 검증 실패 사유. 첫 시도에서는 빈 목록이다."""
        ...


def load_judge(spec: Optional[str] = None) -> Judge:
    spec = spec or os.environ.get("GLINT_JUDGE") or "stub"
    if spec == "stub":
        from .stub import RuleStubJudge

        return RuleStubJudge()
    module, _, attr = spec.partition(":")
    return getattr(importlib.import_module(module), attr or "build")()
