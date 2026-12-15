"""이벤트 재생기. 예제 데이터를 장부에 싣고 시연 시계에 맞춰 하나씩 흘려보낸다."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional

from .judge import Judge
from .ledger import Ledger
from .pipeline import NotReady, Pipeline
from .schema import Event, EventType, Profile

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_EVENTS = ROOT / "data" / "events.sample.jsonl"
SAMPLE_PROFILE = ROOT / "data" / "profile.sample.json"
# 권인석 님이 모은 실제 공고 30건. 원문 전체가 아니라 제목, 기관, 자격 문구, 마감·일정·장소를 옮긴 것이다 (data/field/README.md)
FIELD_EVENTS = ROOT / "data" / "field" / "events.jsonl"
FIELD_PROFILE = ROOT / "data" / "field" / "profile.json"
DEFAULT_DB = ROOT / "var" / "ledger.db"


def load_events(path: str | Path) -> list[Event]:
    events = []
    for i, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        if line.strip():
            try:
                events.append(Event.model_validate_json(line))
            except ValueError as e:
                raise ValueError(f"{Path(path).name} {i}번째 줄: {e}") from e
    return events


def load_profile(path: str | Path) -> Profile:
    return Profile.model_validate_json(Path(path).read_text(encoding="utf-8-sig"))


@dataclass
class Step:
    event_id: str
    type: str
    note: str
    ok: bool = True


class Replayer:
    def __init__(self, ledger: Ledger, judge: Judge):
        self.db = ledger
        self.pipeline = Pipeline(ledger, judge)

    def reset(self, events: str | Path = SAMPLE_EVENTS, profile: str | Path | Profile = SAMPLE_PROFILE) -> None:
        """장부를 비우고 처음 상태로 되돌린다. 같은 데이터면 언제나 같은 시작점이 된다."""
        loaded = load_events(events)  # 파일에 문제가 있으면 장부를 지우기 전에 멈춘다
        p = profile if isinstance(profile, Profile) else load_profile(profile)
        start = min((e.at for e in loaded), default="2026-12-14T09:00")
        self.db.clear()
        with self.db.tx():
            self.db.set_meta("clock", start)
            self.db.set_meta("events_path", str(events))
            self.db.add_profile(p, start)
            for e in loaded:
                self.db.add_event(e, "replay")

    def pending(self) -> list[Event]:
        rows = self.db.all("SELECT * FROM events WHERE origin='replay' AND status='pending' ORDER BY seq")
        return [Event(**{k: r[k] for k in Event.model_fields}) for r in rows]

    def step(self) -> Optional[Step]:
        """다음 이벤트 하나를 처리한다. 승인을 기다리는 회신은 건너뛰고, 승인되면 그때 도착한다."""
        for e in self.pending():
            try:
                return Step(e.event_id, e.type.value, self.pipeline.process(e))
            except NotReady:
                continue
            except ValueError as err:
                return Step(e.event_id, e.type.value, f"처리 실패: {err}", ok=False)
        return None

    def play(self, until: Optional[str] = None) -> Iterator[Step]:
        while (s := self.step()) is not None:
            yield s
            if s.event_id == until:
                return

    def waiting_replies(self) -> list[Event]:
        """사용자가 문의를 보내지 않아 아직 오지 않은 회신."""
        return [e for e in self.pending() if e.type is EventType.ORGANIZER_REPLY]


def dump_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)
