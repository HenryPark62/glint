"""이벤트 하나를 처리하는 흐름: 저장 → 사전 차단 → 판정 → 근거 검증 → 결과 확정."""

from __future__ import annotations

import re
import time
from datetime import date
from typing import Any, Optional

from .dedup import activity_key, announces_change, detect_changes, match_activity
from .judge import Judge, JudgeRun
from .judge.limit import instead, service_error
from .ledger import Ledger, LedgerReader, now_real
from .normalize import MAX_RAW_CHARS, clean_text, extract_deadline, extract_host, extract_location, extract_period, make_spans, ro
from .schema import (
    ARRIVAL_TYPES,
    Decision,
    Event,
    EventType,
    JudgeContext,
    JudgeResult,
    Notice,
    NoticePayload,
    Profile,
    ReplyPayload,
    ChecklistItem,
    Evidence,
    NextAction,
    Span,
)
from .verify import verify

MAX_ATTEMPTS = 2
REMIND_DAYS = 3

# 사용자가 다시 알아야 하는 변경. 자격 변경은 판단이 바뀔 때만 알린다.
_ALERT_CHANGES = {"deadline", "activity_period", "location"}

# 「이건 알려 줬어야 해요」에서 고르는 이유. 화면(web/app.js 의 MISSED)과 같은 값이다
MISSED_WHY = {
    "eligible": "지원 자격이 돼요",
    "interested": "관심 있는 활동이에요",
    "schedule": "일정이나 장소가 괜찮아요",
    "other": "다른 이유가 있어요",
}
MISSED_NOTE_MAX = 200
# 「이건 알려 줬어야 해요」를 받지 않는 제외 사유. 같은 활동의 다른 글(원래 카드가 따로 있음), 마감된 공고,
# 사용자가 직접 제외했거나 끈 유형(되돌리는 단추가 따로 있음)
NOT_MISSABLE = {"duplicate", "stale_repost", "deadline_conflict", "excluded_by_user", "type_blocked", "closed", "user_missed"}
# 마감이 적힌 줄. 「접수 시작」 같은 줄보다 「마감」이 들어간 줄을 먼저 고른다
_DEADLINE_LINES = (re.compile(r"마감|기한"), re.compile(r"까지|접수\s*기간|모집\s*기간|신청\s*기간"))
_ELIGIBILITY_LINE = re.compile(r"자격|대상|지원\s*가능|참가\s*가능|참여\s*가능")


class NotReady(Exception):
    """아직 처리할 수 없는 이벤트. 문의를 보내지 않았는데 회신이 올 수는 없다."""


def _md(iso: str) -> str:
    """'2027-01-30' → '1월 30일'. 화면 문구와 같은 형식."""
    return f"{int(iso[5:7])}월 {int(iso[8:10])}일"


class Pipeline:
    def __init__(self, ledger: Ledger, judge: Judge):
        self.db = ledger
        self.judge = judge
        self.reader = LedgerReader(ledger.path)

    # --- 이벤트 처리 -----------------------------------------------------------

    def process(self, event: Event) -> str:
        """이벤트를 끝까지 처리하고 한 줄 요약을 돌려준다. 데이터가 잘못되면 실패로 기록하고 ValueError 를 낸다."""
        try:
            if event.type is EventType.ORGANIZER_REPLY:
                self._require_sent_inquiry(event)
            return self._process(event)
        except ValueError as e:
            with self.db.tx():
                self.db.fail_event(event.event_id, str(e))
            raise

    def _process(self, event: Event) -> str:
        with self.db.tx():
            now = self.db.advance_clock(event.at)
        if event.type in ARRIVAL_TYPES:
            note = self._on_arrival(event, now)
        elif event.type is EventType.ORGANIZER_REPLY:
            note = self._on_reply(event, now)
        elif event.type is EventType.PROFILE_CHANGE:
            note = self._on_profile(event, now)
        elif event.type is EventType.DEADLINE_TICK:
            note = self._on_deadline_tick(event, now)
        else:
            note = self._evaluate(event, event.payload["opp_id"], {})
        with self.db.tx():
            self.db.finish_event(event.event_id, note)
        return note

    def _on_arrival(self, event: Event, now: str) -> str:
        sql = "SELECT * FROM arrivals WHERE event_id=?"
        arrival = self.db.one(sql, event.event_id)
        if arrival is None:  # 저장까지만 되고 중단된 이벤트를 다시 실행해도 두 번 저장하지 않는다
            with self.db.tx():
                self._ingest(event, now)
            arrival = self.db.one(sql, event.event_id)
        opp_id, match, version = arrival["opp_id"], arrival["match"], arrival["version"]
        if match == "duplicate":
            reason = f"이미 받은 공고와 같은 활동이고 바뀐 내용이 없어요 (경로: {arrival['source']})."
            n = self.db.notice(opp_id)
            if activity_key(arrival["title"], n.host).name != activity_key(n.title, n.host).name:
                reason = (
                    f"제목은 「{arrival['title']}」{ro(arrival['title'])} 달랐지만 주최와 마감일이 같은 활동이에요. "
                    f"바뀐 내용이 없어 다시 알리지 않았어요 (경로: {arrival['source']})."
                )
        elif match == "deadline_conflict":
            d = arrival["note"]["deadline"]
            reason = (
                f"같은 활동인데 {arrival['source']}에는 마감일이 {_md(d['date'])}로 적혀 있어요. "
                f"게시처마다 달라서 더 이른 {_md(d['kept'])}로 안내해요."
            )
        elif match == "stale_repost":
            reason = f"정정되기 전 내용이 다시 올라온 글이에요 (경로: {arrival['source']})."
        else:
            row = self.db.one("SELECT changes FROM notice_versions WHERE opp_id=? AND version=?", opp_id, version)
            return self._evaluate(event, opp_id, row["changes"])
        self._finalize_silent(event, opp_id, match, reason, affects_state=False)
        return f"{opp_id} SILENT · {match}"

    def _ingest(self, event: Event, now: str) -> None:
        """글을 장부에 저장하고 새 활동 / 변경 / 중복 / 구버전 재게시로 나눈다.

        event.type(new_notice·repost·correction)은 보지 않는다. 그 구분 자체가 시스템이 풀 문제다.
        """
        p = NoticePayload(**event.payload)
        if len(p.raw_text) > MAX_RAW_CHARS:
            raise ValueError(f"원문이 너무 길어요 ({len(p.raw_text)}자, 상한 {MAX_RAW_CHARS}자)")
        raw = clean_text(p.raw_text)
        spans = make_spans(raw)
        if not spans:
            raise ValueError("원문이 비어 있어요")
        ref = date.fromisoformat(now[:10])
        new = Notice(
            opp_id="",
            version=1,
            title=p.title,
            host=p.host or extract_host(spans),
            category=p.category,
            source=p.source,
            url=p.url,
            raw_text=raw,
            deadline=p.deadline or extract_deadline(spans, ref),
            activity_period=p.activity_period or extract_period(spans, ref),
            location=p.location or extract_location(spans),
        )

        same: Optional[str] = None
        candidates: set[str] = set()
        for old in self.db.notice_versions():
            m = match_activity(new, old)
            if m == "same":
                same = same or old.opp_id
            elif m == "candidate":
                candidates.add(old.opp_id)

        changes: dict = {}
        note: dict = {}
        if same is None:
            new.opp_id = f"OPP-{self.db.one('SELECT COUNT(*) AS n FROM notices')['n'] + 1:03d}"
            match = "new"
        else:
            candidates.discard(same)
            cur = self.db.notice(same)
            changes = self._diff(cur, new, spans)
            new.opp_id, new.version = same, cur.version
            if not changes:
                match = "duplicate"
            elif new.source != cur.source and any(
                not self._diff(old, new, spans) for old in self.db.notice_versions(same) if old.version < cur.version
            ):
                match = "stale_repost"
            else:
                if "deadline" in changes and new.source != cur.source and not announces_change(p.title, spans):
                    # 다른 게시처가 마감일을 다르게 적었고, 바꿨다는 말도 없다. 어느 쪽이 맞는지 모르니
                    # 정정으로 보지 않고 더 이른 날짜로 안내한다(늦은 날짜를 믿었다가 놓치는 쪽이 더 나쁘다).
                    kept = min(new.deadline, cur.deadline)
                    note = {"deadline": {"source": new.source, "date": new.deadline.isoformat(), "kept": kept.isoformat()}}
                    if new.deadline > cur.deadline:
                        del changes["deadline"]
                        new.deadline = cur.deadline
                    else:
                        changes["deadline"]["other_source"] = new.source
                match = "changed" if changes else "deadline_conflict"
            if match == "changed":
                new.version = cur.version + 1
                # 새 글에 빠진 항목은 직전 버전 값을 잇는다.
                for f in ("host", "category", "url", "deadline", "activity_period", "location"):
                    if getattr(new, f) is None:
                        setattr(new, f, getattr(cur, f))

        if match in ("new", "changed"):
            key = str(activity_key(new.title, new.host))
            self.db.add_notice_version(new, key, spans, changes, event.event_id, now)
        if p.faq_text:
            faq = clean_text(p.faq_text)
            self.db.add_document(f"FAQ-{event.event_id}", new.opp_id, "faq", faq, make_spans(faq), event.event_id, now)
        self.db.insert(
            "arrivals",
            event_id=event.event_id,
            opp_id=new.opp_id,
            version=new.version,
            match=match,
            candidates=sorted(candidates),
            note=note,
            title=p.title,
            source=p.source,
            url=p.url,
            raw_text=p.raw_text,
            at=now,
        )

    def _diff(self, old: Notice, new: Notice, new_spans: list[Span]) -> dict:
        old_spans = self.db.spans("notice", old.opp_id, old.version)
        return detect_changes(old, old_spans, new, new_spans, same_source=old.source == new.source)

    def _reply_target(self, event: Event) -> tuple[ReplyPayload, Optional[str]]:
        p = ReplyPayload(**event.payload)
        a = self.db.one("SELECT opp_id FROM arrivals WHERE event_id=?", p.in_reply_to)
        return p, a["opp_id"] if a else None

    def _require_sent_inquiry(self, event: Event) -> None:
        p, opp_id = self._reply_target(event)
        if opp_id is None:
            raise NotReady(f"{p.in_reply_to} 공고가 아직 도착하지 않았습니다")
        sent = self.db.one("SELECT 1 AS x FROM drafts WHERE opp_id=? AND status='sent_simulated'", opp_id)
        if p.requires_approval and not sent:
            raise NotReady("문의를 보내지 않아 회신이 올 수 없습니다")

    def _on_reply(self, event: Event, now: str) -> str:
        p, opp_id = self._reply_target(event)
        doc_id = f"REPLY-{event.event_id}"
        if not self.db.one("SELECT 1 AS x FROM documents WHERE doc_id=?", doc_id):
            text = clean_text(p.raw_text)
            with self.db.tx():
                self.db.add_document(doc_id, opp_id, "organizer_reply", text, make_spans(text), event.event_id, now)
        return self._evaluate(event, opp_id, {})

    def _on_profile(self, event: Event, now: str) -> str:
        new = Profile(**event.payload)
        _, old = self.db.profile()
        if new == old:
            return "프로필 변경 없음"
        with self.db.tx():
            self.db.add_profile(new, now)
        # 추천 유형만 켜고 끈 경우에는 그 유형의 공고만 다시 본다.
        only_blocks = new.model_copy(update={"blocked_types": old.blocked_types}) == old
        toggled = set(new.blocked_types) ^ set(old.blocked_types)
        notes = []
        for j in reversed(self.db.current_judgments()):
            n = self.db.notice(j["opp_id"])
            if self._is_closed(n, now) or j["reason_code"] == "excluded_by_user":
                continue
            if only_blocks and n.category not in toggled:
                continue
            notes.append(self._evaluate(event, j["opp_id"], {}))
        return f"프로필 갱신 · 재판단 {len(notes)}건" + (" — " + ", ".join(notes) if notes else "")

    def _on_deadline_tick(self, event: Event, now: str) -> str:
        today = date.fromisoformat(now[:10])
        hit = []
        with self.db.tx():
            for j in self.db.current_judgments():
                n = self.db.notice(j["opp_id"])
                if j["decision"] not in ("NOTIFY", "HOLD") or not n.deadline:
                    continue
                if not 0 <= (n.deadline - today).days <= REMIND_DAYS:
                    continue
                draft = self.db.latest_draft(n.opp_id)
                if j["decision"] == "HOLD" and draft and draft["status"] == "rejected":
                    continue  # 보내지 않기로 한 건은 재촉하지 않는다
                if self.db.add_reminder(n.opp_id, n.deadline.isoformat(), event.event_id, now):
                    hit.append(n.opp_id)
        return "마감 임박 알림 — " + (", ".join(hit) or "없음")

    @staticmethod
    def _is_closed(n: Notice, now: str) -> bool:
        return n.deadline is not None and n.deadline < date.fromisoformat(now[:10])

    # --- 판정 ------------------------------------------------------------------

    def _evaluate(self, event: Event, opp_id: str, changes: dict) -> str:
        notice = self.db.notice(opp_id)
        pv, profile = self.db.profile()

        if self.db.is_excluded(opp_id):
            self._finalize_silent(event, opp_id, "excluded_by_user", "이번 활동을 제외했어요.", changes=changes)
            return f"{opp_id} SILENT · excluded_by_user"
        if notice.category and notice.category in profile.blocked_types:
            why = f"'{notice.category}' 유형 추천을 껐어요."
            self._finalize_silent(event, opp_id, "type_blocked", why, changes=changes)
            return f"{opp_id} SILENT · type_blocked"
        choice = self.db.user_choice(opp_id)
        if choice == "missed":  # 사용자가 「이건 알려 줬어야 해요」라고 한 공고. 모델을 부르지 않고 알림으로 둔다
            self._finalize_missed(event, opp_id, changes)
            return f"{opp_id} NOTIFY · user_missed"
        if choice == "missed_undo" and event.type is EventType.USER_ACTION and event.payload.get("action") == "missed_undo":
            # 되돌리면 옮기기 전 판단으로 돌아간다. 그 뒤로 공고와 프로필이 그대로면 모델을 다시 부르지 않는다
            old = self.db.judgment_before_missed(opp_id)
            if old and old["status"] == "ok" and old["version"] == notice.version and old["profile_version"] == pv:
                self._repeat(event, old, changes)
                return f"{opp_id} {old['decision']} · {old['reason_code']} (되돌림)"

        ctx = JudgeContext(
            opp_id=opp_id,
            version=notice.version,
            profile_version=pv,
            trigger=event.type,
            now=self.db.clock,
            changes=changes,
        )
        # 하루 한도 감싸개(judge/limit.py)에는 모델 대신 판단할 키워드 규칙이 딸려 있다. 화면 서버만 감싼다
        fallback = getattr(self.judge, "fallback", None)
        feedback: list[str] = []
        status = "error"
        n = 0
        for n in range(1, MAX_ATTEMPTS + 1):
            started = time.perf_counter()
            run, result = None, None
            trace: dict = {}
            down = False
            try:
                run = self.judge.judge(ctx, self.reader, feedback)
                result = run.result.model_copy(deep=True)
                feedback = verify(self.db, ctx, result)
                status = "unverified" if feedback else "ok"
            except Exception as e:  # 판정기는 외부 API 를 부른다. 실패도 기록하고 다음 공고로 넘어간다
                feedback, status = [f"{type(e).__name__}: {e}"], "error"
                down = service_error(e)
                # 판정기가 실패하기 전까지의 추적 정보(run_id·모델·토큰·수행 단계)를 예외에 붙여 주면 함께 남긴다
                partial = getattr(e, "judge_trace", None) or {}
                trace = {k: partial[k] for k in JudgeRun.model_fields if k != "result" and k in partial}
            if run:
                trace = run.model_dump(exclude={"result"})
            with self.db.tx():
                self.db.insert(
                    "attempts",
                    event_id=event.event_id,
                    opp_id=opp_id,
                    version=notice.version,
                    profile_version=pv,
                    n=n,
                    judge=self._judge_name(run),
                    ok=int(status == "ok"),
                    errors=feedback,
                    result=run.result.model_dump_json() if run else None,
                    elapsed_ms=int((time.perf_counter() - started) * 1000),
                    recorded_at=now_real(),
                    **trace,
                )
            if status == "ok" and result is not None:
                self._finalize_judged(event, ctx, result, decided_by=self._judge_name(run))
                return f"{opp_id} {result.decision.value} · {result.reason_code}"
            if down and fallback is not None:
                # 요청 한도 초과·시간 초과·연결 실패는 바로 다시 불러도 같다. 대신할 규칙이 있으면 다시 시도하지 않는다.
                # 명령줄(eval·scenarios)은 감싸지 않으므로 전처럼 한 번 더 시도한다
                break

        # 모델이 답하지 못했으면(오류) 키워드 규칙이 대신 판단한다.
        # 답은 했는데 근거를 원문에서 찾지 못한 경우(unverified)는 대신하지 않고 「확인하지 못했어요」로 둔다
        if status == "error" and fallback is not None:
            done = self._judge_instead(event, ctx, fallback, n + 1)
            if done:
                return done

        failed = {
            "unverified": "판단 근거를 원문에서 확인하지 못했어요.",
            "error": "판단하는 중에 오류가 났어요.",
        }
        with self.db.tx():
            self._insert_judgment(
                event,
                opp_id,
                status=status,
                decision=None,
                reason=failed[status],
                verified=0,
                decided_by=self._judge_name(None),
                changes=changes,
            )
            self._supersede_drafts(opp_id)
        return f"{opp_id} 확인 불가 · {status}"

    def _judge_name(self, run: Any) -> str:
        """이 시도를 실제로 판단한 판정기. 하루 한도 감싸개(judge/limit.py)가 키워드 규칙에 넘긴 시도에는 instead 단계가 있다.
        감싸개의 이름은 지금 한도 상태를 말하므로, 판단이 끝난 뒤에 읽으면 그사이 바뀐 상태를 적게 된다."""
        steps = getattr(run, "steps", None) or []
        if any(isinstance(x, dict) and x.get("type") == "instead" for x in steps):
            return getattr(self.judge, "fallback", self.judge).name
        return getattr(self.judge, "inner", self.judge).name

    def _judge_instead(self, event: Event, ctx: JudgeContext, fallback: Any, n: int) -> Optional[str]:
        """모델이 답하지 못한 공고를 키워드 규칙으로 판단한다. 근거 검증까지 통과해야 그 판단으로 확정한다."""
        started = time.perf_counter()
        run: Optional[JudgeRun] = None
        try:
            run = instead(fallback.judge(ctx, self.reader, []), "error")
            result = run.result.model_copy(deep=True)
            problems = verify(self.db, ctx, result)
        except Exception as e:
            run, result, problems = None, None, [f"{type(e).__name__}: {e}"]
        with self.db.tx():
            self.db.insert(
                "attempts",
                event_id=event.event_id,
                opp_id=ctx.opp_id,
                version=ctx.version,
                profile_version=ctx.profile_version,
                n=n,
                judge=fallback.name,
                ok=int(not problems),
                errors=problems,
                result=run.result.model_dump_json() if run else None,
                elapsed_ms=int((time.perf_counter() - started) * 1000),
                recorded_at=now_real(),
                **(run.model_dump(exclude={"result"}) if run else {}),
            )
        if problems or result is None:
            return None
        self._finalize_judged(event, ctx, result, decided_by=fallback.name)
        return f"{ctx.opp_id} {result.decision.value} · {result.reason_code} (키워드 규칙이 대신 판단)"

    # --- 결과 확정 ---------------------------------------------------------------

    def _insert_judgment(self, event: Event, opp_id: str, **values: Any) -> int:
        prev = self.db.current_judgment(opp_id)
        values = {
            "version": self.db.notice(opp_id).version,
            "profile_version": self.db.profile()[0],
            "affects_state": 1,
            **values,
        }
        return self.db.insert(
            "judgments",
            opp_id=opp_id,
            event_id=event.event_id,
            previous_decision=prev["decision"] if prev else None,
            at=self.db.clock,
            recorded_at=now_real(),
            **values,
        )

    def _finalize_silent(
        self, event: Event, opp_id: str, code: str, reason: str, affects_state: bool = True, changes: Optional[dict] = None
    ) -> None:
        """사전 차단 결과를 기록한다. LLM 을 부르지 않는다."""
        with self.db.tx():
            self._insert_judgment(
                event,
                opp_id,
                status="ok",
                decision=Decision.SILENT.value,
                reason_code=code,
                reason=reason,
                verified=1,
                decided_by="precheck",
                affects_state=int(affects_state),
                changes=changes or {},
            )
            if affects_state:
                self._supersede_drafts(opp_id)

    def _finalize_judged(self, event: Event, ctx: JudgeContext, r: JudgeResult, decided_by: Optional[str] = None) -> None:
        prev = self.db.current_judgment(ctx.opp_id)
        draft = self.db.latest_draft(ctx.opp_id)
        declined = bool(draft and draft["status"] == "rejected")
        with self.db.tx():
            jid = self._insert_judgment(
                event,
                ctx.opp_id,
                version=ctx.version,
                profile_version=ctx.profile_version,
                status="ok",
                decision=r.decision.value,
                reason_code=r.reason_code,
                reason=r.reason,
                evidence=[e.model_dump() for e in r.evidence],
                next_action=r.next_action.model_dump(),
                verified=1,
                decided_by=decided_by or self.judge.name,
                changes=ctx.changes,
                alert=self._alert(ctx, prev, r.decision, declined),
            )
            self._supersede_drafts(ctx.opp_id)
            if r.decision is Decision.HOLD and r.next_action.draft:
                # 이미 보냈거나 보내지 않기로 한 문의는 자격·일정이 바뀌지 않는 한 다시 권하지 않는다.
                answered = draft and draft["status"] in ("sent_simulated", "rejected")
                if not answered or {"eligibility", "activity_period"} & ctx.changes.keys():
                    self.db.insert(
                        "drafts",
                        opp_id=ctx.opp_id,
                        judgment_id=jid,
                        subject=r.next_action.draft.subject,
                        body=r.next_action.draft.body,
                        at=self.db.clock,
                    )

    def _finalize_missed(self, event: Event, opp_id: str, changes: dict) -> None:
        """「이건 알려 줬어야 해요」로 옮긴 공고를 알림으로 기록한다. 판정기를 부르지 않는다."""
        n = self.db.notice(opp_id)
        was = self.db.judgment_before_missed(opp_id)
        spans = self.db.spans("notice", opp_id, n.version)

        def item(label: str, s: Span, role: str) -> ChecklistItem:
            ev = Evidence(source_type="notice", source_id=opp_id, version=n.version, span_id=s.span_id, role=role, quote=s.text)
            return ChecklistItem(label=label, evidence=ev)

        items = []
        due = next((s for rx in _DEADLINE_LINES for s in spans if rx.search(s.text)), None)
        if n.deadline and due:
            items.append(item(f"{n.deadline} 마감 전에 신청하기", due, "deadline"))
        # Glimy 는 알리지 않기로 했던 공고다. 지원하기 전에 자격 문장을 직접 읽어 보게 한다
        elig = next((s for s in spans if _ELIGIBILITY_LINE.search(s.text) and s.text != n.title), None)
        if elig:
            items.append(item("지원 자격 직접 확인하기", elig, "eligibility"))
        reason = "알려 주신 대로 알림으로 옮겼어요."
        if was and was["decision"] == "SILENT" and was["reason"]:
            reason += f" Glimy는 처음에 「{was['reason'].rstrip('.')}」라고 보고 알리지 않았어요."
        with self.db.tx():
            self._insert_judgment(
                event,
                opp_id,
                status="ok",
                decision=Decision.NOTIFY.value,
                reason_code="user_missed",
                reason=reason,
                evidence=[],
                next_action=NextAction(type="checklist", checklist=items).model_dump(mode="json"),
                verified=1,
                decided_by="user",
                changes=changes,
            )
            self._supersede_drafts(opp_id)

    def _repeat(self, event: Event, old: dict, changes: dict) -> None:
        """이전 판단을 그대로 다시 적는다. 판정기를 부르지 않는다."""
        with self.db.tx():
            self._insert_judgment(
                event,
                old["opp_id"],
                status=old["status"],
                decision=old["decision"],
                reason_code=old["reason_code"],
                reason=old["reason"],
                evidence=old["evidence"],
                next_action=old["next_action"],
                verified=old["verified"],
                decided_by=old["decided_by"],
                changes=changes,
            )
            self._supersede_drafts(old["opp_id"])

    def _supersede_drafts(self, opp_id: str) -> None:
        self.db.conn.execute("UPDATE drafts SET status='superseded' WHERE opp_id=? AND status='pending'", (opp_id,))

    @staticmethod
    def _alert(ctx: JudgeContext, prev: Optional[dict], decision: Decision, declined: bool) -> Optional[str]:
        """사용자에게 새로 알릴 이유. 조용히 기록만 할 때는 None."""
        before = prev["decision"] if prev else None
        if decision is Decision.SILENT:
            # 이미 알린 공고가 정정·회신으로 지원 불가가 되면 조용히 지우지 않고 알린다.
            # 사용자가 직접 프로필을 바꾼 결과라면 알릴 필요가 없다.
            by_user = ctx.trigger in (EventType.PROFILE_CHANGE, EventType.USER_ACTION)
            return "no_longer_available" if before in ("NOTIFY", "HOLD") and not by_user else None
        if before == decision.value:
            if decision is Decision.HOLD and declined:
                return None
            return "changed" if _ALERT_CHANGES & ctx.changes.keys() else None
        if decision is Decision.HOLD:
            return "needs_check"
        return "confirmed" if before == "HOLD" else "new"

    # --- 사용자 행동 --------------------------------------------------------------

    def _user_event(self, type_: EventType, payload: dict, prefix: str = "USER", origin: str = "user") -> str:
        event = Event(event_id=self.db.next_id(prefix), type=type_, at=self.db.clock, payload=payload)
        with self.db.tx():
            self.db.add_event(event, origin)
        return self.process(event)

    def add_to_inbox(self, payload: NoticePayload) -> str:
        return self._user_event(EventType.NEW_NOTICE, payload.model_dump(mode="json"), "INBOX", "inbox")

    def update_profile(self, profile: Profile) -> str:
        return self._user_event(EventType.PROFILE_CHANGE, profile.model_dump(mode="json"))

    def _pending_draft(self, draft_id: int) -> dict:
        d = self.db.one("SELECT * FROM drafts WHERE draft_id=?", draft_id)
        if d is None or d["status"] != "pending":
            raise ValueError("이미 처리했거나 새 판단으로 바뀐 초안이에요")
        return d

    def approve_draft(self, draft_id: int, subject: Optional[str] = None, body: Optional[str] = None) -> None:
        """사용자가 승인한 최종 문구로 발송을 시뮬레이션한다. 실제 메일은 보내지 않는다."""
        d = self._pending_draft(draft_id)
        final = (subject or d["subject"], body or d["body"])
        with self.db.tx():
            self.db.conn.execute(
                "UPDATE drafts SET status='sent_simulated', subject=?, body=? WHERE draft_id=?", (*final, draft_id)
            )
            edited = final != (d["subject"], d["body"])
            self.db.log_action("approve", d["opp_id"], f"draft:{draft_id}", edited=edited, simulated=True)

    def reject_draft(self, draft_id: int) -> None:
        """보내지 않기. 발송만 취소하고 자격은 미확정(HOLD)으로 둔다."""
        d = self._pending_draft(draft_id)
        with self.db.tx():
            self.db.conn.execute("UPDATE drafts SET status='rejected' WHERE draft_id=?", (draft_id,))
            self.db.log_action("reject", d["opp_id"], f"draft:{draft_id}")

    def _act_on_notice(self, action: str, opp_id: str) -> str:
        with self.db.tx():
            self.db.log_action(action, opp_id, f"notice:{opp_id}")
        return self._user_event(EventType.USER_ACTION, {"action": action, "opp_id": opp_id})

    def exclude_once(self, opp_id: str) -> str:
        """이 공고만 침묵. 같은 유형의 다른 공고에는 영향을 주지 않는다."""
        return self._act_on_notice("exclude_once", opp_id)

    def restore(self, opp_id: str) -> str:
        """제외를 취소하고 현재 공고·프로필로 다시 판단한다."""
        return self._act_on_notice("restore", opp_id)

    def rejudge(self, opp_id: str) -> str:
        """확인 불가로 남은 공고를 다시 판정한다."""
        return self._act_on_notice("rejudge", opp_id)

    def can_mark_missed(self, opp_id: str) -> bool:
        """「이건 알려 줬어야 해요」를 받을 수 있는 공고인가. 지금 알리지 않는 공고이고, 마감 전이며,
        사용자가 직접 바꿀 수 있는 다른 단추(제외 취소, 유형 추천 켜기)가 없는 사유일 때."""
        j = self.db.current_judgment(opp_id)
        n = self.db.notice(opp_id)
        return (
            j is not None and n is not None and j["decision"] == Decision.SILENT.value
            and j["reason_code"] not in NOT_MISSABLE and not self._is_closed(n, self.db.clock)
        )

    def mark_missed(self, opp_id: str, why: str, note: Optional[str] = None) -> str:
        """「이건 알려 줬어야 해요」. 사용자의 의견을 기록하고 공고를 알림으로 옮긴다. 판정기를 부르지 않는다."""
        if why not in MISSED_WHY:
            raise ValueError("이유를 골라 주세요")
        if not self.can_mark_missed(opp_id):
            raise ValueError("지금은 알림으로 옮길 수 없는 공고예요")
        note = " ".join((note or "").split())[:MISSED_NOTE_MAX] or None
        was = self.db.current_judgment(opp_id)
        with self.db.tx():
            detail = {"why": why, "was": was["reason_code"]}
            if note:
                detail["note"] = note
            self.db.log_action("missed", opp_id, f"notice:{opp_id}", **detail)
        return self._user_event(EventType.USER_ACTION, {"action": "missed", "opp_id": opp_id})

    def undo_missed(self, opp_id: str) -> str:
        """「이건 알려 줬어야 해요」로 옮긴 것을 되돌린다."""
        j = self.db.current_judgment(opp_id)
        if not j or j["reason_code"] != "user_missed":
            raise ValueError("알림으로 옮긴 공고가 아니에요")
        return self._act_on_notice("missed_undo", opp_id)

    def block_type(self, category: str, opp_id: Optional[str] = None) -> str:
        """이 유형 추천 끄기. 카드에서 장기 선호(프로필)가 바뀌는 유일한 버튼이다."""
        _, p = self.db.profile()
        with self.db.tx():
            self.db.log_action("block_type", opp_id, f"type:{category}")
        return self.update_profile(p.model_copy(update={"blocked_types": sorted({*p.blocked_types, category})}))
