"""임시 규칙 판정기. Deep Agents 판정 에이전트가 들어올 자리를 채워 통합을 먼저 검증하기 위한 것이다.

키워드 규칙이라 예제 공고 정도만 판정한다. 성능 수치나 제출용 실행 기록에 쓰지 않는다.
판정 에이전트와 같은 조건을 지키려고 원문·프로필·회신을 모두 읽기 도구로만 확인한다.
"""

from __future__ import annotations

import re
from calendar import monthrange
from datetime import date
from typing import Optional

from ..ics import deadline_time
from ..ledger import LedgerReader
from ..normalize import ELIGIBILITY, NEGATIVE, ro
from ..schema import (
    ChecklistItem,
    Decision,
    Evidence,
    InquiryDraft,
    JudgeContext,
    JudgeResult,
    NextAction,
    Period,
    Profile,
)
from . import JudgeRun

_SUBMISSION = re.compile(r"제출|서류|신청서|지원서|신청\s*방법|접수\s*방법")
_HOW_TO_APPLY = re.compile(r"(신청|접수|지원)\s*방법")

# --- 프로필로 확인할 조건 (김범구 님 Deep Agents 판단 기준, 12/16, glint/judge/deep_agent.py 의 PROMPT) ----------
# 프로필에 값이 있으면 비교해 확정하고, 없으면 짐작하지 않고 HOLD 로 둔다. 키워드 규칙이라 정해진 표현만 알아본다.
# 지원 자격이 아닌 줄. 「제출 서류: … 팀 소개서」나 「장소: 가상대학교 학생회관」에서 조건을 읽지 않는다
_OTHER_FIELD = re.compile(
    r"^\s*(주최|주관|후원|접수|마감|모집\s*기간|신청\s*기간|활동|일정|장소|제출|신청|심사|교육|시상|과제|결과물|상금|문의|홈페이지)"
)
_AGE_MIN = re.compile(r"(?:만\s*)?(\d{1,2})\s*세\s*(이상|부터|초과)")
_AGE_MAX = re.compile(r"(?:만\s*)?(\d{1,2})\s*세\s*(이하|까지|미만)")
_DOMESTIC = re.compile(r"(국내|한국|대한민국)\s*거주(?!자?\s*(도\s*)?가능)")
_LOCAL = re.compile(r"([가-힣]{2,})(?:\s*\([^)]*\))?\s*(?:지역\s*)?거주자(?!\s*(도\s*)?가능)")
_SCHOOL = re.compile(r"([가-힣A-Za-z]{2,}대학교)(?:\s*[가-힣]+\s*캠퍼스)?\s*재학생")
_LOCAL_SCHOOL = re.compile(r"([가-힣]{2,})\s*지역\s*대학(?:교)?\s*재학생")
# 초·중·고 학생만 지원할 수 있는 공고. 대학생·일반 부문이 따로 있으면 거르지 않는다
_KIDS = re.compile(r"고등학생|고등부|중·고등|중고등학생|초등학생|초·중·고")
_ADULT_OK = re.compile(r"대학생|대학\(원\)|대학원|일반|성인|대학부|청년|누구나")
# 「2027년 2월 졸업(예정)자는 포함하지 않음」
# 「대학원생만」이라고 쓰지 않아도 대학원 과정만 적고 학부·대학생을 적지 않은 자격(마란신 님 공고 M33 「일반대학원 등록 중인 학생」)
_GRAD_ONLY = re.compile(r"일반대학원|대학원\s*(?:생|재학|등록|과정)|석사|박사")
_UNDERGRAD_OK = re.compile(r"학부|대학생|대학\s*\(\s*원\s*\)|누구나|일반인|성인|청년|국민")
_GRAD_OUT = re.compile(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*졸업\s*\(?\s*예정\s*\)?\s*자?\S*\s*(?:는|은)?\s*(?:포함하지|제외|지원\s*불가|불가)")
# 지원할 때부터 팀이 있어야 하는 공고. 「개인 또는 팀」처럼 혼자도 낼 수 있으면 팀을 묻지 않는다
_TEAM_REQ = re.compile(r"\d+\s*(?:명|인)\s*(?:이상\s*)?(?:~[^팀]{0,20})?(?:으로|로)?\s*(?:구성된|구성한)?\s*팀|\d+\s*~\s*\d+\s*명\s*팀|팀\s*단위|팀으로\s*(?:만\s*)?(?:신청|지원|참가)")
_SOLO_OK = re.compile(r"개인\s*(?:또는|·|,|/|및|이나|과|와)\s*|개인\s*(?:참가|참여|지원)\s*가능|개인도|up\s*to|팀\s*단위\s*참가\s*가능", re.IGNORECASE)
_TEAM_NO = re.compile(r"팀\s*(?:단위\s*)?(?:지원|접수|참가|신청|참여)\s*(?:은|는)?\s*불가|개인\s*(?:만|으로만)\s*(?:지원|참가|신청)")
_STARTUP = re.compile(r"창업\s*기업|업력|사업자\s*등록")
# 「개인(청년부) … / 단체(기업) 사업자등록증 …」처럼 기업 부문이 따로 있으면 창업 여부를 묻지 않는다
_PERSONAL_DIVISION = re.compile(r"개인\s*[(（]|개인\s*부문")
_COMPANY_DIVISION = re.compile(r"^\s*(?:단체|기업|법인)|\(기업\)|기업\s*부문")
_COURSE = re.compile(r"^(.{2,30}?(?:강좌|과정|교육|수업))\s*(?:을|를)\s*이수")
_COURSE_ANY = re.compile(r"(?:강좌|과정|교육|수업)\S*\s*(?:을|를)?\s*이수한|이수자")
_DEBUT = re.compile(r"미등단|등단하지")
_FIRST_COME = re.compile(r"선착순")
_LABEL = re.compile(r"^[^:：]{1,12}[:：]\s*")
_ASK_PROFILE = "내 프로필에 적어 주시면 다시 판단할게요."
# 장소 줄. 온라인을 고른 사람에게는 비대면·원격·Zoom 도 온라인이다. 「추후 공지」·「미정」이면 아직 정해지지 않은 장소다
_ONLINE = re.compile(r"온라인|비대면|원격|zoom|웨비나|webinar|online", re.I)
_UNSETTLED = re.compile(
    r"미정|미확정|추후|정해지면|확정\s*(?:후|되면|시|예정)|결정\s*(?:후|되면|예정)|(?:별도|개별)\s*(?:공지|안내|통보)"
    r"|(?:공지|안내|발표|통보)\s*예정|협의|TBD|TBA",
    re.I,
)
# 「부산 등」, 「부산 외 2곳」, 「전국 각지」처럼 적힌 곳 말고도 열려 있는 장소(정은 님 1차 독립 테스트에서 찾은 유형)
_OPEN_PLACE = re.compile(r"(?<![가-힣])(?:등|외)(?![가-힣])|등지|각지|여러\s*(?:곳|지역)|전국")
# 장소에 적힌 지역. 이 이름을 읽어야 「갈 수 있는 지역 밖」이라고 단정한다. 도 이름 없이 시 이름만 적는 경우가 많아 주요 시도 넣었다.
# 이름 뒤에 한글이 바로 붙으면 지역으로 읽지 않는다(경기장, 충남대학교, 세종문화회관, 고양이). 그런 장소는 모델이 판단한다
_AREA = {
    "서울": "서울", "부산": "부산", "대구": "대구", "인천": "인천", "광주": "광주", "대전": "대전", "울산": "울산", "세종": "세종",
    "경기": "경기", "강원": "강원", "충북": "충북", "충청북": "충북", "충남": "충남", "충청남": "충남", "전북": "전북", "전라북": "전북",
    "전남": "전남", "전라남": "전남", "경북": "경북", "경상북": "경북", "경남": "경남", "경상남": "경남", "제주": "제주",
    "수원": "경기", "성남": "경기", "판교": "경기", "분당": "경기", "용인": "경기", "고양": "경기", "일산": "경기", "화성": "경기",
    "안산": "경기", "안양": "경기", "부천": "경기", "평택": "경기", "의정부": "경기", "파주": "경기", "김포": "경기", "송도": "인천",
    "춘천": "강원", "원주": "강원", "강릉": "강원", "속초": "강원", "평창": "강원", "청주": "충북", "충주": "충북",
    "천안": "충남", "아산": "충남", "공주": "충남", "서산": "충남", "당진": "충남", "전주": "전북", "군산": "전북", "익산": "전북",
    "목포": "전남", "여수": "전남", "순천": "전남", "나주": "전남", "포항": "경북", "경주": "경북", "구미": "경북", "안동": "경북",
    "경산": "경북", "창원": "경남", "김해": "경남", "진주": "경남", "거제": "경남", "양산": "경남", "통영": "경남", "서귀포": "제주",
    "해외": "해외", "국외": "해외", "미국": "해외", "일본": "해외", "중국": "해외", "영국": "해외", "독일": "해외", "프랑스": "해외",
    "캐나다": "해외", "호주": "해외", "싱가포르": "해외", "베트남": "해외", "대만": "해외", "홍콩": "해외",
}
_AREA_NAME = re.compile(
    "(" + "|".join(sorted(_AREA, key=len, reverse=True)) + r")(?:특별시|광역시|특별자치시|특별자치도|도|시|군)?(?![가-힣])"
)
# 알 수 없는 조건이 여럿이면 이 순서로 먼저 묻는다
_ORDER = ["today", "schedule", "place", "school", "home", "age", "startup", "course", "debut", "team", "first_come"]


def _eul(word: str) -> str:
    """「…강좌」를 / 「…과정」을. 받침을 보고 고른다."""
    last = word.rstrip("」』\") ")[-1:]
    if "가" <= last <= "힣":
        return "을" if (ord(last) - 0xAC00) % 28 else "를"
    return "을(를)"


def _uniq(spans: list[dict]) -> list[dict]:
    seen: set = set()
    return [s for s in spans if not (s["span_id"] in seen or seen.add(s["span_id"]))]


def mentions(text: str, topic: str) -> bool:
    """주제어가 글에 그대로 나오는가. 영문 주제어(AI)가 다른 낱말(email) 안에서 걸리지 않게 앞뒤 영문자를 막는다."""
    return re.search(rf"(?<![A-Za-z]){re.escape(topic)}(?![A-Za-z])", text, re.IGNORECASE) is not None


class RuleStubJudge:
    name = "stub"

    def judge(self, ctx: JudgeContext, reader: LedgerReader, feedback: list[str]) -> JudgeRun:
        notice = reader.read_notice(ctx.opp_id, ctx.version)
        profile = reader.get_profile()
        profile.pop("profile_version")
        return JudgeRun(result=self._decide(ctx, notice, Profile(**profile), reader.read_reply(ctx.opp_id)))

    def _decide(self, ctx: JudgeContext, notice: dict, p: Profile, replies: list[dict]) -> JudgeResult:
        spans = notice["spans"]

        def ev(span: dict, role: str) -> Evidence:
            return Evidence(
                source_type="notice", source_id=ctx.opp_id, version=ctx.version, span_id=span["span_id"], role=role
            )

        def find(pattern: str | re.Pattern, role: str) -> list[Evidence]:
            return [ev(s, role) for s in spans if re.search(pattern, s["text"])]

        def silent(code: str, reason: str, evidence: list[Evidence]) -> JudgeResult:
            return JudgeResult(decision=Decision.SILENT, reason_code=code, reason=reason, evidence=evidence)

        period = Period(**notice["activity_period"]) if notice["activity_period"] else None
        # 바로 제외하지는 않지만 확인해야 하는 조건(일부만 겹치는 일정, 정해지지 않은 장소). 제외할 이유가 없을 때만 묻는다
        pending: list[dict] = []
        deadline = date.fromisoformat(notice["deadline"]) if notice["deadline"] else None
        deadline_ev = find(r"마감|접수|모집\s*기간|신청\s*기간|까지", "deadline")[:1]
        # 「일정: …」처럼 활동 이름 없이 적힌 줄에서 기간을 읽은 공고도 그 줄을 근거로 든다(마란신 님 공고 M23)
        period_ev = (
            find(r"(활동|대회|행사|프로그램|진행)\s*(기간|일정|일시)", "period") or find(r"일정|일시", "period") or find(r"기간", "period")
        )[:1]

        if deadline and deadline < date.fromisoformat(ctx.now[:10]):
            return silent("closed", f"접수가 {deadline}에 마감됐어요.", deadline_ev)
        # 활동 유형이나 관심 주제 중 하나만 맞아도 관심 공고로 본다. 주제는 여기서 낱말로만 찾는다.
        text = " ".join([notice["title"], *(s["text"] for s in spans)])
        if (p.interests or p.topics) and notice["category"] and notice["category"] not in p.interests:
            if not any(mentions(text, t) for t in p.topics):
                why = "관심 유형과 관심 주제에 모두 맞지 않는" if p.topics else "관심 유형이 아닌"
                return silent("interest_mismatch", f"{why} 활동({notice['category']})이에요.", [])
        if period:
            # 활동 기간 전체가 참여할 수 없는 기간 안이면 침묵, 일부만 겹치면 그날 꼭 참석해야 하는지 묻는다
            busy_all = [b for b in p.unavailable_periods if b.start <= period.start and period.end <= b.end]
            if busy_all:
                why = f"활동 기간이 참여할 수 없는 기간({busy_all[0].start} ~ {busy_all[0].end})과 겹쳐요."
                return silent("schedule_conflict", why, period_ev)
            # 일부만 겹치면 바로 돌려주지 않는다. 지역·자격처럼 제외할 이유가 있으면 그쪽이 먼저다
            busy = next((b for b in p.unavailable_periods if period.overlaps(b)), None)
            if busy:
                pending.append({
                    "key": "schedule", "code": "schedule_conflict", "label": "참석 일정",
                    "reason": f"활동 기간의 일부가 참여할 수 없는 기간({busy.start} ~ {busy.end})과 겹쳐요. "
                    "그날 꼭 참석해야 하는지 확인이 필요해요.",
                    "question": f"{busy.start} ~ {busy.end}에 꼭 참석해야 하는 일정인지 공고에서 확인해 보셨나요?",
                    "spans": [], "ev": period_ev or [ev(spans[0], "other")],
                })
        loc = notice["location"]
        # 온라인도 지역 하나로 본다. 프로필에서 온라인을 고르지 않았으면 온라인 공고는 지역 밖이다
        areas = {_AREA[m[1]] for m in _AREA_NAME.finditer(loc or "")} | ({"온라인"} if loc and _ONLINE.search(loc) else set())
        if p.regions and loc and not any(r in loc for r in p.regions) and not areas & set(p.regions):
            where = find(r"장소|지역|활동지", "location")[:1]
            opened = bool(_OPEN_PLACE.search(loc))
            if areas and not opened:
                return silent("region_mismatch", f"활동 장소({loc})가 갈 수 있는 지역 밖이에요.", where)
            # 적힌 곳 말고도 열려 있거나, 아직 정해지지 않았거나, 건물 이름만 있다(정은 님 1차 독립 테스트에서 찾은 유형).
            # 지역 밖으로 단정하지 않고 묻는다. 지역 규칙 결과(region_mismatch)로 내면 Deep Agents 가 모델 없이 끝내므로 other 로 낸다
            if opened:
                reason = f"활동 장소가 여러 곳으로 열려 있어요({loc}). 갈 수 있는 지역에서도 참여할 수 있는지 확인이 필요해요."
                question = "갈 수 있는 지역에서도 참여할 수 있는지 확인해 보셨나요?"
            elif _UNSETTLED.search(loc):
                reason = f"활동 장소가 아직 정해지지 않았어요({loc}). 장소가 정해지면 갈 수 있는 지역인지 확인이 필요해요."
                question = "활동 장소가 정해지면 갈 수 있는 곳인지 확인해 보셨나요?"
            else:
                reason = f"활동 장소({loc})만으로는 갈 수 있는 지역인지 알 수 없어요. 어느 지역인지 확인이 필요해요."
                question = "활동 장소가 갈 수 있는 곳인지 확인해 보셨나요?"
            pending.append({
                "key": "place", "code": "other", "label": "활동 장소", "reason": reason, "question": question,
                "spans": [], "ev": where or [ev(spans[0], "other")],
            })

        elig = [s for s in spans if ELIGIBILITY.search(s["text"]) and s["text"] != notice["title"]]
        elig_ev = [ev(s, "eligibility") for s in elig]
        verdict, code, why = self._eligibility(" / ".join(s["text"] for s in elig), p, period)

        # 자격이 불분명할 때만 회신이 판단을 바꾼다.
        if verdict is None and replies:
            reply = replies[-1]
            for s in reply["spans"]:
                negative = NEGATIVE.search(s["text"])
                if re.search(r"참여|지원|참가", s["text"]) and ("가능" in s["text"] or negative):
                    verdict = not negative
                    code = "all_match" if verdict else "ineligible"
                    why = f"주최 측 회신에서 참여할 수 {'있다' if verdict else '없다'}고 확인했어요."
                    elig_ev.append(
                        Evidence(
                            source_type="organizer_reply",
                            source_id=reply["source_id"],
                            span_id=s["span_id"],
                            role="eligibility",
                        )
                    )
                    break

        if verdict is False:
            return silent(code, why, elig_ev)

        # 프로필로 확인할 조건. 어긋나면 침묵이 먼저이고, 알 수 없으면 짐작하지 않고 묻는다
        today = date.fromisoformat(ctx.now[:10])
        fail, unknown, extra = self._conditions(notice, spans, p, today, deadline)
        if pending and not fail:
            unknown = sorted([*unknown, *pending], key=lambda u: _ORDER.index(u["key"]))
        if fail:
            reason, where = fail
            return silent("ineligible", reason, [ev(s, "eligibility") for s in _uniq(where)])
        if unknown:
            first = unknown[0]
            elig_why = why
            why = first["reason"]
            if len(unknown) > 1:
                why += f" {'·'.join(u['label'] for u in unknown[1:])}도 확인이 필요해요."
            if verdict is None:  # 학적도 확정하지 못했다. 이 질문에 답한 뒤 다시 판단하면 그때 문의 초안을 만든다
                why += f" {elig_why}"
            seen, where = set(), []
            for e in [*(e for u in unknown for e in u.get("ev") or [ev(s, u["role"]) for s in u["spans"]]), *elig_ev, *period_ev]:
                if e.span_id not in seen:
                    seen.add(e.span_id)
                    where.append(e)
            return JudgeResult(
                decision=Decision.HOLD,
                reason_code=first["code"],
                reason=why,
                evidence=where,
                next_action=NextAction(type="ask_user", question=first["question"]),
            )
        if verdict is None:
            if code == "profile_incomplete":
                action = NextAction(
                    type="ask_user", question="졸업 예정 시기가 언제인가요? 내 프로필에 적어 주시면 다시 판단할게요."
                )
            else:
                action = NextAction(type="inquiry", draft=self._draft(notice, elig, p, period))
            return JudgeResult(
                decision=Decision.HOLD, reason_code=code, reason=why, evidence=elig_ev + period_ev, next_action=action
            )

        items = []
        if deadline and deadline_ev:
            items.append(ChecklistItem(label=f"{deadline} 마감 전에 신청하기", evidence=deadline_ev[0]))
        # 원문의 「제출 서류」 줄과 「신청 방법」 줄은 할 일이 다르다. 같은 이름의 할 일은 한 번만 넣는다
        labels = set()
        for s in spans:
            if not _SUBMISSION.search(s["text"]):
                continue
            label = "신청 방법 확인하기" if _HOW_TO_APPLY.search(s["text"]) else "제출 서류 준비하기"
            if label not in labels:
                labels.add(label)
                items.append(ChecklistItem(label=label, evidence=ev(s, "submission")))
        items += [ChecklistItem(label="활동 일정 비워 두기", evidence=e) for e in period_ev]
        items += [ChecklistItem(label=label, evidence=ev(span, "other")) for label, span in extra]
        return JudgeResult(
            decision=Decision.NOTIFY,
            reason_code="all_match",
            reason=why,
            evidence=elig_ev + period_ev,
            next_action=NextAction(type="checklist", checklist=items),
        )

    @staticmethod
    def _conditions(
        notice: dict, spans: list[dict], p: Profile, today: date, deadline: Optional[date]
    ) -> tuple[Optional[tuple[str, list[dict]]], list[dict], list[tuple[str, dict]]]:
        """프로필로 확인할 조건. (어긋난 조건, 알 수 없는 조건 목록, 알림일 때 준비 목록에 더할 것)을 돌려준다.

        알 수 없는 조건은 먼저 물을 것부터 놓는다(_ORDER). 일부만 겹치는 일정과 정해지지 않은 장소는 _decide 가 끼워 넣는다.
        """
        conds = [s for s in spans if s["text"] != notice["title"] and not _OTHER_FIELD.match(s["text"])]
        text = " / ".join(s["text"] for s in conds)
        unknown: list[dict] = []
        extra: list[tuple[str, dict]] = []

        def hit(rx: re.Pattern) -> list[dict]:
            return [s for s in conds if rx.search(s["text"])]

        def ask(key: str, code: str, label: str, reason: str, question: str, where: list[dict], role: str = "eligibility") -> None:
            unknown.append({"key": key, "code": code, "label": label, "reason": reason, "question": question, "spans": where, "role": role})

        # 명시적으로 배제되는 조건이 먼저다
        kids = hit(_KIDS)
        if kids and not _ADULT_OK.search(text):
            return ("초·중·고 학생만 지원할 수 있어요.", kids), [], []
        for s in conds:
            m = _GRAD_OUT.search(s["text"])
            if m and p.expected_graduation == f"{int(m[1])}-{int(m[2]):02d}":
                return (f"{m[1]}년 {int(m[2])}월 졸업 예정자는 지원할 수 없어요.", [s]), [], []

        # 오늘 마감인데 마감 시각이 원문에 없다 (화면은 이유 앞의 이 말을 띠로 보여 준다)
        if deadline and deadline == today and not deadline_time("\n".join(s["text"] for s in spans)):
            due = [s for s in spans if re.search(r"마감|까지|접수", s["text"])][:1] or spans[:1]
            ask("today", "other", "마감 시각",
                "오늘 마감 · 마감 시간 확인 필요. 공고에 마감 시각이 없어요. 공고 페이지에서 오늘 몇 시까지 받는지 먼저 확인해 보세요.",
                "공고 페이지에서 오늘 몇 시까지 접수하는지 확인해 보셨나요?", due, "deadline")

        # 소속 대학과 거주 지역. 둘 중 하나만 맞아도 되는 공고(대학 부문 · 일반 부문)가 있어 함께 본다
        school_spans, school_ok, school_ask = [], None, None
        for s in conds:
            for m in _SCHOOL.finditer(s["text"]):
                name = m[1]
                school_spans.append(s)
                core = name.removesuffix("교").removesuffix("학")  # 국민대학교 → 국민대
                if p.school:
                    school_ok = bool(school_ok) or core.replace(" ", "") in p.school.replace(" ", "")
                else:
                    school_ask = (f"「{name}」 재학생만 지원할 수 있는데 내 프로필에 소속 대학이 없어요.", "어느 대학교에 다니나요? " + _ASK_PROFILE)
            for m in _LOCAL_SCHOOL.finditer(s["text"]):
                region = m[1]
                school_spans.append(s)
                if p.school and region in p.school:
                    school_ok = True
                elif p.school:
                    school_ask = (f"「{region} 지역 대학」 재학생만 지원할 수 있어요. 다니는 대학이 {region}에 있는지 확인이 필요해요.",
                                  f"다니는 대학이 {region} 지역에 있나요?")
                else:
                    school_ask = (f"「{region} 지역 대학」 재학생만 지원할 수 있는데 내 프로필에 소속 대학이 없어요.", "어느 대학교에 다니나요? " + _ASK_PROFILE)
        home_spans, home_ok, home_need = [], None, None
        for s in conds:
            if _DOMESTIC.search(s["text"]):
                home_spans.append(s)
                home_need = home_need or "국내 거주"
                if p.residence:
                    home_ok = (home_ok is not False) and p.residence != "해외"
            for m in _LOCAL.finditer(s["text"]):
                region = m[1]
                if region in ("국내", "한국", "대한민국", "해외", "지역", "해당", "그", "같은"):
                    continue
                home_spans.append(s)
                home_need = f"{region} 지역 거주"
                if p.residence:
                    home_ok = (home_ok is not False) and region in p.residence
        either = school_spans and home_spans and (school_ok or home_ok)
        if school_spans and not either:
            if school_ok is False and not school_ask:
                return ("소속 대학이 공고의 대상 대학이 아니에요.", school_spans), [], []
            if school_ask and not school_ok:
                ask("school", "profile_incomplete", "소속 대학", *school_ask, _uniq(school_spans))
        if home_spans and not either:
            if home_ok is False:
                return (f"「{home_need}」 조건이 내 거주 지역과 맞지 않아요.", home_spans), [], []
            if home_ok is None:
                ask("home", "profile_incomplete", "거주 지역",
                    f"공고에 「{home_need}」 조건이 있는데 내 프로필에 거주 지역이 없어요.",
                    "어느 지역에 살고 있나요? " + _ASK_PROFILE, _uniq(home_spans))

        # 나이. 나이로 부문만 나누는 줄(「30세 미만은 A부문」)은 자격 조건으로 보지 않는다
        lo, hi, age_spans = None, None, []
        for s in conds:
            if "부문" in s["text"]:
                continue
            for m in _AGE_MIN.finditer(s["text"]):
                n = int(m[1]) + (m[2] == "초과")
                lo = max(lo or 0, n)
                age_spans.append(s)
            for m in _AGE_MAX.finditer(s["text"]):
                n = int(m[1]) - (m[2] == "미만")
                hi = n if hi is None else min(hi, n)
                age_spans.append(s)
        if age_spans:
            need = " ".join(x for x in (lo is not None and f"만 {lo}세 이상", hi is not None and f"만 {hi}세 이하") if x)
            if p.age is None:
                ask("age", "profile_incomplete", "나이", f"공고에 「{need}」 나이 조건이 있는데 내 프로필에 만 나이가 없어요.",
                    "만 나이가 어떻게 되나요? " + _ASK_PROFILE, _uniq(age_spans)[:2])
            elif (lo is not None and p.age < lo) or (hi is not None and p.age > hi):
                return (f"「{need}」만 지원할 수 있어요. 내 만 나이는 {p.age}세예요.", _uniq(age_spans)[:2]), [], []

        # 프로필에 칸이 없는 필수 자격. 충족했다고 보지 않는다
        if (where := hit(_STARTUP)) and _PERSONAL_DIVISION.search(text):
            where = [s for s in where if not _COMPANY_DIVISION.search(s["text"])]
        if where:
            ask("startup", "profile_incomplete", "창업 여부", "창업 기업(업력) 조건이 있는데 창업했는지 알 수 없어요.",
                "창업했거나 창업을 준비하고 있나요?", where)
        if where := hit(_COURSE_ANY):
            m = _COURSE.search(_LABEL.sub("", where[0]["text"]))
            what = f"「{m[1]}」" if m else "정해진 교육"
            ask("course", "profile_incomplete", "교육 이수", f"{what}{_eul(what)} 이수해야 지원할 수 있어요.", f"{what}{_eul(what)} 이수했나요?", where)
        if where := hit(_DEBUT):
            ask("debut", "profile_incomplete", "등단 여부", "등단하지 않은 사람만 지원할 수 있어요.", "등단한 적이 있나요?", where)

        # 팀. 지원할 때부터 팀이 있어야 하면 묻고, 혼자도 낼 수 있으면 알림의 준비 목록에 넣는다
        team = hit(_TEAM_REQ)
        if no_team := hit(_TEAM_NO):
            extra.append(("혼자 신청하기 · 팀으로는 낼 수 없어요", no_team[0]))
        elif team and not _SOLO_OK.search(text):
            ask("team", "other", "팀 구성", "지원할 때부터 팀이 있어야 하는 공고예요.", "함께 나갈 팀원이 있나요?", team)
        elif mates := [s for s in conds if "팀" in s["text"]]:
            extra.append(("팀으로 낼지 혼자 낼지 정하기", mates[0]))

        # 선착순. 자리가 남았는지 알 수 없다
        if where := [s for s in spans if _FIRST_COME.search(s["text"])]:
            ask("first_come", "other", "남은 자리",
                "선착순으로 마감하는 공고라 자리가 남았는지 알 수 없어요. 접수할 수 있는지 먼저 확인해 보세요.",
                "공고 페이지에서 아직 접수할 수 있는지 확인해 보셨나요?", where[:1], "other")

        unknown.sort(key=lambda u: _ORDER.index(u["key"]))
        return None, unknown, extra

    @staticmethod
    def _eligibility(text: str, p: Profile, period: Optional[Period]) -> tuple[Optional[bool], str, str]:
        """(지원 가능 여부, 사유 코드, 설명). 판단할 수 없으면 None."""
        if not text:
            return None, "eligibility_not_stated", "공고에 지원 자격이 적혀 있지 않아요."
        grad = p.degree != "학부"
        major = re.search(r"([가-힣]+?)(?:학과|학)?\s*전공자만", text)
        if major and major[1] not in p.major:
            return False, "major_mismatch", f"{major[1]} 전공자만 지원할 수 있어요."
        if p.status == "휴학" and re.search(r"휴학생[^,/]*(불가|제외)", text):
            return False, "ineligible", "휴학생은 지원할 수 없어요."
        if grad and re.search(r"학부\s*재학생만|학부생만", text):
            return False, "ineligible", "학부 재학생만 지원할 수 있어요."
        if not grad and (re.search(r"대학원생만", text) or (_GRAD_ONLY.search(text) and not _UNDERGRAD_OK.search(text))):
            return False, "ineligible", "대학원생만 지원할 수 있어요."
        if "누구나" in text or re.search(r"졸업\s*예정자[^,/]*(포함|가능)", text):
            return True, "all_match", "공고의 지원 자격에 내 학적이 포함돼요."
        if "재학생" in text and period:
            if p.expected_graduation is None:
                return None, "profile_incomplete", "활동 기간에도 재학 중인지 확인하려면 졸업 예정 시기가 필요해요."
            y, m = map(int, p.expected_graduation.split("-"))
            if period.end > date(y, m, monthrange(y, m)[1]):
                why = (
                    "지원할 때는 재학생이지만 활동 기간은 졸업 이후예요. "
                    "졸업 예정자도 참여할 수 있는지는 공고에 나와 있지 않아요."
                )
                return None, "eligibility_unclear", why
        if grad and "대학원" not in text:
            return None, "eligibility_unclear", "대학원생도 지원할 수 있는지 공고에 나와 있지 않아요."
        if p.status == "휴학" and "휴학" not in text:
            return None, "eligibility_unclear", "휴학생도 지원할 수 있는지 공고에 나와 있지 않아요."
        return True, "all_match", "공고의 지원 자격에 내 학적이 포함돼요."

    @staticmethod
    def _draft(notice: dict, elig: list[dict], p: Profile, period: Optional[Period]) -> InquiryDraft:
        me = f"{p.degree} {p.status} 중" if p.status in ("재학", "휴학") else f"{p.degree} {p.status}"
        if p.expected_graduation:
            y, m = p.expected_graduation.split("-")
            me += f"이며 {y}년 {int(m)}월 졸업 예정"
        quote = f"공고에는 「{elig[0]['text']}」{ro(elig[0]['text'])} 안내되어 있습니다. " if elig else "공고에서 지원 자격을 찾지 못했습니다. "
        when = ""
        if period:
            a, b = period.start, period.end
            when = f"활동 기간({a.year}년 {a.month}월 {a.day}일 ~ {b.year}년 {b.month}월 {b.day}일)을 고려할 때 "
        return InquiryDraft(
            subject=f"[문의] {notice['title']} 지원 자격 확인",
            body=(
                f"안녕하세요. {notice['title']} 공고를 보고 문의드립니다.\n\n"
                f"저는 현재 {me}입니다. {quote}{when}저도 지원할 수 있는지 확인 부탁드립니다.\n\n"
                "감사합니다."
            ),
        )
