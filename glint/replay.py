"""이벤트 재생기. 예제 데이터를 장부에 싣고 시연 시계에 맞춰 하나씩 흘려보낸다."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional, Sequence, Union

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
# 마란신 님이 모은 실제 공고 21건. 기대 결과(malanxin21.expected.jsonl)도 같은 프로필(profile.json) 기준이다
MALANXIN_EVENTS = ROOT / "data" / "field" / "malanxin21.jsonl"
# 화면에서 바꿔 볼 수 있는 공고 묶음: 이름, 이벤트 파일(여럿이면 받은 시각 순서로 합친다), 프로필
DATASETS = {
    "sample": ("시연 예제", SAMPLE_EVENTS, SAMPLE_PROFILE),
    "field": ("실제 공고", (FIELD_EVENTS, MALANXIN_EVENTS), FIELD_PROFILE),
}
# 공고 묶음을 미리 끝까지 판정해 둔 장부. python -m glint seed 로 만든다
PREBUILT = ROOT / "data" / "seed"
DEFAULT_DB = ROOT / "var" / "ledger.db"


EventFiles = Union[str, Path, Sequence[Union[str, Path]]]


def event_files(events: EventFiles) -> list[Path]:
    """이벤트 파일 하나 또는 여러 개를 목록으로."""
    return [Path(events)] if isinstance(events, (str, Path)) else [Path(p) for p in events]


def load_events(path: EventFiles) -> list[Event]:
    """파일이 여럿이면 이어 붙이고 받은 시각(at) 순서로 놓는다. 같은 시각이면 파일 순서를 지킨다."""
    files = event_files(path)
    events = []
    for f in files:
        for i, line in enumerate(f.read_text(encoding="utf-8-sig").splitlines(), 1):
            if line.strip():
                try:
                    events.append(Event.model_validate_json(line))
                except ValueError as e:
                    raise ValueError(f"{f.name} {i}번째 줄: {e}") from e
    if len(files) > 1:
        events.sort(key=lambda e: e.at)
        ids = [e.event_id for e in events]
        if dup := sorted({x for x in ids if ids.count(x) > 1}):
            raise ValueError(f"여러 파일에 같은 event_id 가 있습니다: {', '.join(dup)}")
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

    def reset(self, events: EventFiles = SAMPLE_EVENTS, profile: str | Path | Profile = SAMPLE_PROFILE) -> None:
        """장부를 비우고 처음 상태로 되돌린다. 같은 데이터면 언제나 같은 시작점이 된다."""
        loaded = load_events(events)  # 파일에 문제가 있으면 장부를 지우기 전에 멈춘다
        p = profile if isinstance(profile, Profile) else load_profile(profile)
        start = min((e.at for e in loaded), default="2026-12-14T09:00")
        self.db.clear()
        with self.db.tx():
            self.db.set_meta("clock", start)
            self.db.set_meta("events_path", " + ".join(str(f) for f in event_files(events)))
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

    def reply_ready(self, event: Event) -> bool:
        """이 회신이 지금 도착할 수 있는지: 회신 대상 공고의 문의를 사용자가 승인했을 때만."""
        try:
            self.pipeline._require_sent_inquiry(event)
        except NotReady:
            return False
        return True


def fingerprint(events: EventFiles, profile: str | Path) -> str:
    """공고 묶음의 내용 확인값. 데이터 파일이 한 글자라도 바뀌거나 파일이 늘면 달라진다. 줄바꿈 방식(CRLF·LF) 차이는 무시한다."""
    h = hashlib.sha256()
    for path in (*event_files(events), profile):
        h.update(Path(path).read_bytes().removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def build_seed(path: str | Path, events: EventFiles, profile: str | Path, judge: Judge, dataset: str = "") -> list[Step]:
    """공고 묶음을 끝까지 판정한 장부를 만든다. 어떤 묶음을 어떤 판정기로 판정했는지 meta 에 적는다."""
    with Ledger(path) as db:
        r = Replayer(db, judge)
        r.reset(events, profile)
        steps = list(r.play())
        with db.tx():
            db.set_meta("dataset", dataset)
            db.set_meta("fingerprint", fingerprint(events, profile))
            db.set_meta("judge", judge.name)
    return steps


def seed_matches(path: str | Path, events: EventFiles, profile: str | Path, judge_name: str) -> bool:
    """미리 판정해 둔 장부를 그대로 써도 되는지: 같은 데이터를 같은 판정기로 판정했을 때만."""
    if not Path(path).exists():
        return False
    try:
        with Ledger(path, readonly=True) as db:
            return db.get_meta("fingerprint") == fingerprint(events, profile) and db.get_meta("judge") == judge_name
    except Exception:  # 깨진 파일이면 새로 판정한다
        return False


def dump_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)
